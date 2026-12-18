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

    # ------------------------------------------------------------------ internals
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
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, max=30),
        reraise=True,
    )
    def _get(self, url: str, params: dict) -> dict:
        response = self._client.get(url, params=params)
        response.raise_for_status()
        return response.json()
