"""Daily weather from a swappable provider (default: Open-Meteo).

Open-Meteo's archive "best match" blends ECMWF IFS (no delay) with ERA5 / ERA5-Land (about 5-day
delay). Its forecast endpoint covers up to 16 days. ``et0_fao_evapotranspiration`` is FAO-56
Penman-Monteith reference ET. The free API is licensed for non-commercial use only; commercial use
needs a subscription key and the ``customer-`` hosts, both set through ``EvenFieldSettings``.
Requests with more than 10 variables (or longer than 2 weeks) count as fractional extra calls, so
variables are split into groups of at most 10.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Protocol

import httpx
import pandas as pd
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from evenfield.core.config import EvenFieldSettings, get_settings
from evenfield.core.logging import get_logger

log = get_logger(__name__)

DEFAULT_DAILY_VARIABLES: tuple[str, ...] = (
    "precipitation_sum",
    "et0_fao_evapotranspiration",
    "temperature_2m_max",
    "temperature_2m_min",
    "relative_humidity_2m_mean",
    "shortwave_radiation_sum",
    "wind_speed_10m_max",
    "vapour_pressure_deficit_max",
)
MAX_VARIABLES_PER_CALL = 10
# Daily inputs for the FAO-56 Penman-Monteith implementation, plus Open-Meteo's own ET0 for cross-checking.
FAO56_DAILY_VARIABLES: tuple[str, ...] = (
    "temperature_2m_max",
    "temperature_2m_min",
    "relative_humidity_2m_max",
    "relative_humidity_2m_min",
    "dew_point_2m_mean",
    "wind_speed_10m_mean",
    "shortwave_radiation_sum",
    "precipitation_sum",
    "et0_fao_evapotranspiration",
    "vapour_pressure_deficit_max",
)
FORECAST_CHUNK_DAYS = 60  # light requests; never abandon one (abandoned requests keep running server-side)
PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
FORECAST_HOURLY_BASE: tuple[str, ...] = (
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "wind_speed_10m",
    "shortwave_radiation",
    "precipitation",
)
FORECAST_HORIZON_DAYS = 16
ATTRIBUTION = "Weather data by Open-Meteo.com (CC BY 4.0); ECMWF IFS, Copernicus C3S ERA5/ERA5-Land"


class WeatherProvider(Protocol):
    name: str
    attribution: str

    def daily(
        self, lat: float, lon: float, start: date, end: date, variables: Sequence[str] = DEFAULT_DAILY_VARIABLES
    ) -> pd.DataFrame: ...


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (429, 500, 502, 503, 504)
    return isinstance(exc, httpx.TransportError)


class OpenMeteoProvider:
    """Open-Meteo archive + forecast client with on-disk caching of settled history."""

    name = "open-meteo"
    attribution = ATTRIBUTION

    def __init__(self, settings: EvenFieldSettings | None = None, cache_dir: Path | None = None) -> None:
        self.settings = settings or get_settings()
        self.cache_dir = (cache_dir or self.settings.cache_dir) / "weather"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._client = httpx.Client(timeout=self.settings.http_timeout_s, headers={"User-Agent": "evenfield-ai/0.1"})

    def close(self) -> None:
        self._client.close()

    # ------------------------------------------------------------------ public API
    def daily(
        self, lat: float, lon: float, start: date, end: date, variables: Sequence[str] = DEFAULT_DAILY_VARIABLES
    ) -> pd.DataFrame:
        """Daily series indexed by local date (timezone resolved from the coordinates)."""
        start, end = pd.Timestamp(start).date(), pd.Timestamp(end).date()
        if end < start:
            raise ValueError("end must not precede start")
        today = datetime.now().date()
        frames: list[pd.DataFrame] = []
        archive_end = min(end, today - timedelta(days=1))
        if start <= archive_end:
            frames.append(self._fetch(self.settings.open_meteo_archive_url, lat, lon, start, archive_end, variables))
        if end >= today:
            f_start = max(start, today)
            f_end = min(end, today + timedelta(days=FORECAST_HORIZON_DAYS - 1))
            frames.append(self._fetch(self.settings.open_meteo_forecast_url, lat, lon, f_start, f_end, variables))
        df = pd.concat(frames).sort_index()
        df = df[~df.index.duplicated(keep="first")]
        df.attrs.update(provider=self.name, attribution=self.attribution)
        return df

    def forecast_leads(
        self, lat: float, lon: float, start: date, end: date, leads: int = 7, model: str = "ecmwf_ifs025"
    ) -> pd.DataFrame:
        """Archived forecasts as issued L days before each valid date (Open-Meteo Previous Runs API).

        Returns a daily frame indexed by *valid* date with MultiIndex columns ``(lead, variable)``.
        Variables are FAO-56 daily inputs aggregated from the hourly forecast: ``tmax``, ``tmin``,
        ``rh_max``, ``rh_min``, ``tdew_mean``, ``u10_mean`` (m/s), ``rs_mj`` (MJ m-2 d-1), ``precip``.
        For an anchor date t0, the forecast for day t0 + L is ``frame.loc[t0 + L, L]``. It was issued
        L days earlier, so it contains no information from after t0: a leakage-free future input.
        The model is pinned to ECMWF IFS 0.25 deg (archived complete for leads 1-7 since Feb 2024) rather
        than the best-match blend. Anchor information cutoff is the end of local day t0.
        """
        start, end = pd.Timestamp(start).date(), pd.Timestamp(end).date()
        windows = []
        w0 = start
        while w0 <= end:  # bounded request size: the archive assembles previous runs server-side
            w1 = min(w0 + timedelta(days=FORECAST_CHUNK_DAYS - 1), end)
            windows.append((w0, w1))
            w0 = w1 + timedelta(days=1)
        frames = {}
        for lead in range(1, leads + 1):
            names = [f"{v}_previous_day{lead}" for v in FORECAST_HOURLY_BASE]
            parts = []
            for a, b in windows:
                params: dict[str, str | float] = {
                    "latitude": round(lat, 4),
                    "longitude": round(lon, 4),
                    "start_date": a.isoformat(),
                    "end_date": b.isoformat(),
                    "hourly": ",".join(names),
                    "timezone": "auto",
                    "wind_speed_unit": "ms",
                    "models": model,
                }
                if self.settings.open_meteo_api_key is not None:
                    params["apikey"] = self.settings.open_meteo_api_key.get_secret_value()
                key = hashlib.sha1(
                    json.dumps(
                        [PREVIOUS_RUNS_URL, {k: v for k, v in params.items() if k != "apikey"}],
                        sort_keys=True,
                        default=str,
                    ).encode()
                ).hexdigest()[:20]
                cache_file = self.cache_dir / f"prev_{key}.json"
                settled = b <= datetime.now().date() - timedelta(days=10)
                if settled and cache_file.exists():
                    payload = json.loads(cache_file.read_text(encoding="utf-8"))
                else:
                    payload = self._get(PREVIOUS_RUNS_URL, params, timeout=300.0)
                    if settled:
                        cache_file.write_text(json.dumps(payload), encoding="utf-8")
                hourly = payload.get("hourly") or {}
                if "time" not in hourly:
                    raise RuntimeError(f"Previous Runs API returned no hourly data: {payload.get('reason', payload)}")
                parts.append(
                    pd.DataFrame(
                        {
                            k.replace(f"_previous_day{lead}", "").replace(f"_{model}", ""): v
                            for k, v in hourly.items()
                            if k != "time"
                        },
                        index=pd.to_datetime(hourly["time"]),
                    ).apply(pd.to_numeric, errors="coerce")
                )
            h = pd.concat(parts).sort_index()
            h = h[~h.index.duplicated(keep="first")]
            day = h.index.normalize()
            g = h.groupby(day)
            daily = pd.DataFrame(
                {
                    "tmax": g["temperature_2m"].max(min_count=18),
                    "tmin": g["temperature_2m"].min(min_count=18),
                    "rh_max": g["relative_humidity_2m"].max(min_count=18),
                    "rh_min": g["relative_humidity_2m"].min(min_count=18),
                    "tdew_mean": g["dew_point_2m"].mean(),
                    "u10_mean": g["wind_speed_10m"].mean(),
                    "rs_mj": g["shortwave_radiation"].sum(min_count=18) * 3600.0 / 1e6,
                    "precip": g["precipitation"].sum(min_count=18),
                }
            )
            frames[lead] = daily
        out = pd.concat(frames, axis=1, names=["lead", "variable"])
        out.index.name = "valid_date"
        out.attrs.update(provider=self.name, source=PREVIOUS_RUNS_URL, attribution=self.attribution)
        return out

    # ------------------------------------------------------------------ internals
    def hourly_archive(
        self, lat: float, lon: float, start: date, end: date, variables: Sequence[str] = ("shortwave_radiation",)
    ) -> pd.DataFrame:
        """Hourly archive series in local time (Open-Meteo resolves the timezone), cached once settled.

        v2 uses it for solar-pump capacity: hourly shortwave radiation in W/m^2, the mean of the preceding hour.
        """
        params: dict[str, str | float] = {
            "latitude": round(lat, 4),
            "longitude": round(lon, 4),
            "start_date": pd.Timestamp(start).date().isoformat(),
            "end_date": pd.Timestamp(end).date().isoformat(),
            "hourly": ",".join(variables),
            "timezone": "auto",
        }
        url = self.settings.open_meteo_archive_url
        key = hashlib.sha1(json.dumps([url, params], sort_keys=True).encode()).hexdigest()[:20]
        cache_file = self.cache_dir / f"hourly_{key}.json"
        if cache_file.exists():
            payload = json.loads(cache_file.read_text(encoding="utf-8"))
        else:
            if self.settings.open_meteo_api_key is not None:
                params = params | {"apikey": self.settings.open_meteo_api_key.get_secret_value()}
            payload = self._get(url, params)
            if pd.Timestamp(end).date() <= datetime.now().date() - timedelta(days=10):
                cache_file.write_text(json.dumps(payload), encoding="utf-8")
        hourly = payload.get("hourly") or {}
        if "time" not in hourly:
            raise RuntimeError(f"Open-Meteo returned no hourly data: {payload.get('reason', payload)}")
        df = pd.DataFrame({k: v for k, v in hourly.items() if k != "time"}, index=pd.to_datetime(hourly["time"]))
        df.index.name = "time"
        df.attrs.update(units=payload.get("hourly_units", {}), timezone=payload.get("timezone"))
        return df.apply(pd.to_numeric, errors="coerce")

    def _fetch(
        self, url: str, lat: float, lon: float, start: date, end: date, variables: Sequence[str]
    ) -> pd.DataFrame:
        groups = [
            list(variables[i : i + MAX_VARIABLES_PER_CALL]) for i in range(0, len(variables), MAX_VARIABLES_PER_CALL)
        ]
        parts = [self._fetch_group(url, lat, lon, start, end, g) for g in groups]
        df = pd.concat(parts, axis=1)
        return df.loc[:, ~df.columns.duplicated()]

    def _fetch_group(
        self, url: str, lat: float, lon: float, start: date, end: date, variables: list[str]
    ) -> pd.DataFrame:
        params: dict[str, str | float] = {
            "latitude": round(lat, 4),
            "longitude": round(lon, 4),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": ",".join(variables),
            "timezone": "auto",
            "wind_speed_unit": "ms",
        }
        if self.settings.open_meteo_api_key is not None:
            params["apikey"] = self.settings.open_meteo_api_key.get_secret_value()
        settled = end <= datetime.now().date() - timedelta(days=10) and "forecast" not in url
        key = hashlib.sha1(
            json.dumps([url, {k: v for k, v in params.items() if k != "apikey"}], sort_keys=True).encode()
        ).hexdigest()[:20]
        cache_file = self.cache_dir / f"{key}.json"
        if settled and cache_file.exists():
            payload = json.loads(cache_file.read_text(encoding="utf-8"))
        else:
            payload = self._get(url, params)
            if settled:
                cache_file.write_text(json.dumps(payload), encoding="utf-8")
        daily = payload.get("daily") or {}
        if "time" not in daily:
            raise RuntimeError(f"Open-Meteo returned no daily data: {payload.get('reason', payload)}")
        df = pd.DataFrame({k: v for k, v in daily.items() if k != "time"}, index=pd.to_datetime(daily["time"]))
        df.index.name = "date"
        df = df.apply(pd.to_numeric, errors="coerce")
        df.attrs.update(
            units=payload.get("daily_units", {}),
            elevation=payload.get("elevation"),
            grid_lat=payload.get("latitude"),
            grid_lon=payload.get("longitude"),
            timezone=payload.get("timezone"),
        )
        return df

    @retry(
        retry=retry_if_exception(_retryable),
        stop=stop_after_attempt(8),
        wait=wait_exponential(multiplier=4, min=15, max=120),
        reraise=True,
    )
    def _get(self, url: str, params: dict, timeout: float | None = None) -> dict:
        response = self._client.get(url, params=params, timeout=timeout or self.settings.http_timeout_s)
        response.raise_for_status()
        return response.json()
