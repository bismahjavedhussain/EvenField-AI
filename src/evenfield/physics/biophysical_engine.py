"""Biophysical engine: from a co-registered multi-sensor stack to a sub-field diagnosis.

Steps:
1. Optical indices per date (NDVI, NDMI, NDRE, SAVI, MSAVI2, SI, BI) under the QA mask.
2. Optical state at the analysis date. The anchor is the latest scene with >= 80% clear field;
   remaining gaps are backfilled per pixel from earlier clear scenes (<= 21 days), with a pixel-age map.
3. NDMI residual (canopy water beyond what biomass explains) and its 45-day per-pixel trend.
4. Satellite phenology (Whittaker smoothing, green-up, peak, stage, GDD).
5. Bare-soil date selection for the salinity-risk indices.
6. SAR chain per track: Quegan-Yu, then Lee, then gamma0 -> sigma0, then the Water Cloud Model
   with tau^2 confidence. Then per-pixel incidence normalisation to 40 deg, track merge, and
   change-detection SSM. A per-track SSM is also computed as an internal consistency check.
7. Irrigation intelligence: Bazzi-rule candidate wetting events, a wetting-uniformity map and a
   DU_lq analogue.
8. FCM_S1 zoning with FPI/NCE model selection, minimum mapping unit, semantic labels and vector zones.
"""

from __future__ import annotations

import json
import time
import warnings
from dataclasses import asdict, dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import rasterio
import xarray as xr
from scipy.stats import spearmanr

from evenfield.core.logging import get_logger
from evenfield.ingestion.multisensor_fetcher import S2_REFLECTANCE_BANDS, MultiSensorStack
from evenfield.ingestion.weather import OpenMeteoProvider, WeatherProvider
from evenfield.physics import spatial_zoning as zoning
from evenfield.physics.phenology import Phenology, extract_phenology, whittaker_smooth
from evenfield.physics.sar_physics import (
    WaterCloudParams,
    WettingEvent,
    change_detection_ssm,
    cross_pol_ratio_db,
    detect_wetting_events,
    du_lq_analogue,
    dual_pol_rvi,
    estimate_enl,
    estimate_incidence_slope,
    gamma0_to_sigma0,
    lee_filter,
    nan_uniform_filter,
    normalize_incidence,
    quegan_yu_filter,
    relative_wetting_map,
    to_db,
    water_cloud_inversion,
)
from evenfield.physics.spectral_indices import INDEX_SPECS, compute_all

log = get_logger(__name__)

ZONE_FEATURES: tuple[str, ...] = (
    "msavi2",
    "ndre",
    "ndmi_resid",
    "ndmi_resid_slope",
    "ssm_now",
    "ssm_30d",
    "vhvv_db",
    "rvi",
    "si_bare",
    "bi_bare",
)


@dataclass(frozen=True)
class EngineConfig:
    optical_lookback_days: int = 150
    anchor_min_clear: float = 0.8
    series_min_clear: float = 0.5
    backfill_days: int = 21
    slope_window_days: int = 45
    ssm_mean_days: int = 30
    sar_state_days: int = 12
    quegan_window: int = 7
    lee_window: int = 5
    wcm: WaterCloudParams = field(default_factory=WaterCloudParams)
    theta_ref_deg: float = 40.0
    cd_p_dry: float = 10.0
    cd_p_wet: float = 90.0
    cd_min_sensitivity_db: float = 1.2
    cd_min_obs: int = 20
    event_delta_db: float = 1.0
    event_regional_db: float = 1.0
    rain_window_days: int = 3
    rain_threshold_mm: float = 2.0
    soil_visible_tau2: float = 0.5
    phenology_offset_days: int = 7
    bare_soil_ndvi: float = 0.2
    zone_candidates: tuple[int, ...] = (3, 4)
    zone_eval: tuple[int, ...] = (2, 3, 4, 5)
    fcm_m: float = 1.5
    fcm_alpha: float = 1.0
    fcm_n_init: int = 8
    seed: int = 0
    mmu_ha: float = 0.25
    gdd_base_c: float = 0.0
    whittaker_lambda: float = 300.0


@dataclass
class ZoningOutcome:
    labels: np.ndarray
    k: int
    k_reason: str
    metrics: pd.DataFrame
    stats: list[zoning.ZoneStats]
    semantics: list[zoning.ZoneLabel]
    homogeneous: bool
    feature_names: list[str]
    explained_variance: list[float]
    imputed_fraction: dict[str, float]
    context: dict[int, dict[str, Any]]
    fragments_plain: int
    fragments_spatial: int
    geojson: dict[str, Any]


@dataclass
class FieldDiagnosis:
    stack: MultiSensorStack
    config: EngineConfig
    target_date: pd.Timestamp
    anchor_date: pd.Timestamp
    bare_soil_date: pd.Timestamp | None
    layers: xr.Dataset
    optical_ts: pd.DataFrame
    sar_ts: pd.DataFrame
    weather: pd.DataFrame
    ndvi_smooth: pd.Series
    phenology: Phenology
    events: list[WettingEvent]
    uniformity_scope: str
    du_lq: float
    zoning: ZoningOutcome
    sar_meta: dict[str, Any]
    qa: dict[str, Any]
    timings: dict[str, float]

    # ------------------------------------------------------------------ outputs
    def report(self) -> dict[str, Any]:
        z = self.zoning
        aoi = self.stack.aoi
        return {
            "product": "EvenField AI - Phase 1 sub-field diagnosis",
            "field": aoi.to_feature()["properties"],
            "target_date": self.target_date.strftime("%Y-%m-%d"),
            "anchor_optical_date": self.anchor_date.strftime("%Y-%m-%d"),
            "bare_soil_date": self.bare_soil_date.strftime("%Y-%m-%d") if self.bare_soil_date is not None else None,
            "phenology": self.phenology.to_dict(),
            "zones": {
                "k": z.k,
                "selection": z.k_reason,
                "homogeneous": z.homogeneous,
                "features": z.feature_names,
                "pca_explained_variance": z.explained_variance,
                "fragments_plain_fcm": z.fragments_plain,
                "fragments_fcm_s1": z.fragments_spatial,
                "model_selection": z.metrics.round(5).to_dict(orient="records"),
                "zones": [
                    {
                        **s.to_dict(),
                        "context": z.context.get(s.zone, {}),
                        **{
                            "area_ha": round(st.area_ha, 3),
                            "area_acres": round(st.area_acres, 2),
                            "fraction": round(st.fraction, 4),
                            "mean": {k: _r(v) for k, v in st.mean.items()},
                            "effect_size_d": {k: _r(v) for k, v in st.effect.items()},
                        },
                    }
                    for s in z.semantics
                    for st in z.stats
                    if st.zone == s.zone
                ],
            },
            "sar": self.sar_meta,
            "irrigation": {
                "candidate_events": [e.to_dict() for e in self.events if e.status == "candidate"],
                "rejected_events": [e.to_dict() for e in self.events if e.status != "candidate"],
                "uniformity_scope": self.uniformity_scope,
                "du_lq_analogue": _r(self.du_lq),
                "note": "Candidate wetting events (Bazzi et al. 2020 rules); not confirmed irrigations. "
                "DU_lq analogue on SAR wetting response, not infiltrated depth.",
            },
            "qa": self.qa,
            "provenance": self.stack.provenance,
            "engine_config": _jsonable(asdict(self.config)),
            "timings_s": {k: round(v, 2) for k, v in self.timings.items()},
            "index_definitions": {k: asdict(v) for k, v in INDEX_SPECS.items()},
        }

    def write_outputs(self, out_dir: Path, prefix: str = "phase1") -> dict[str, Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        paths = {
            "geotiff": out_dir / f"{prefix}_indices.tif",
            "zones": out_dir / f"{prefix}_zones.geojson",
            "report": out_dir / f"{prefix}_report.json",
            "optical_ts": out_dir / f"{prefix}_timeseries_optical.csv",
            "sar_ts": out_dir / f"{prefix}_timeseries_sar.csv",
        }
        names = [v for v in self.layers.data_vars if self.layers[v].dtype.kind == "f"]
        gb = self.stack.geobox
        with rasterio.open(
            paths["geotiff"],
            "w",
            driver="GTiff",
            width=gb.shape[1],
            height=gb.shape[0],
            count=len(names),
            dtype="float32",
            crs=str(gb.crs),
            transform=gb.affine,
            nodata=np.nan,
            compress="deflate",
            predictor=3,
            tiled=True,
            blockxsize=256,
            blockysize=256,
        ) as dst:
            for i, name in enumerate(names, start=1):
                dst.write(self.layers[name].values.astype("float32"), i)
                dst.set_band_description(i, name)
                dst.update_tags(i, **{k: str(v) for k, v in self.layers[name].attrs.items()})
            dst.update_tags(
                target_date=self.target_date.strftime("%Y-%m-%d"),
                anchor_date=self.anchor_date.strftime("%Y-%m-%d"),
                attribution="Contains modified Copernicus Sentinel data 2024-2026; S1 RTC Microsoft Planetary Computer/Catalyst CC BY 4.0",
            )
        paths["zones"].write_text(json.dumps(self.zoning.geojson, indent=1), encoding="utf-8")
        paths["report"].write_text(json.dumps(_jsonable(self.report()), indent=2), encoding="utf-8")
        self.optical_ts.to_csv(paths["optical_ts"], index_label="date")
        self.sar_ts.to_csv(paths["sar_ts"], index_label="time")
        return paths


def _r(v: Any, nd: int = 4) -> Any:
    return round(float(v), nd) if isinstance(v, int | float | np.floating) and np.isfinite(v) else None


def _jsonable(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating | float):
        return float(obj) if np.isfinite(obj) else None
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, pd.Timestamp):
        return obj.isoformat()
    return obj


def _nanmedian(a: np.ndarray) -> float:
    a = a[np.isfinite(a)]
    return float(np.median(a)) if a.size else float("nan")


def _per_pixel_interp(t_obs: np.ndarray, cube: np.ndarray, t_query: np.ndarray) -> np.ndarray:
    """Linear interpolation in time, per pixel, over each pixel's valid observations (nearest beyond ends)."""
    out = np.full((len(t_query), *cube.shape[1:]), np.nan, dtype=np.float32)
    flat = cube.reshape(cube.shape[0], -1)
    res = out.reshape(len(t_query), -1)
    for j in range(flat.shape[1]):
        ok = np.isfinite(flat[:, j])
        if ok.sum() >= 2:
            res[:, j] = np.interp(t_query, t_obs[ok], flat[ok, j])
        elif ok.sum() == 1:
            res[:, j] = flat[ok, j][0]
    return out


def _per_pixel_slope(t_days: np.ndarray, cube: np.ndarray, min_obs: int = 3) -> np.ndarray:
    """OLS slope per pixel along time (units per day), ignoring NaNs."""
    y = cube.astype(np.float64)
    ok = np.isfinite(y)
    n = ok.sum(axis=0)
    t = np.where(ok, t_days[:, None, None], np.nan)
    with np.errstate(invalid="ignore", divide="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        tm = np.nanmean(t, axis=0)
        ym = np.nanmean(np.where(ok, y, np.nan), axis=0)
        cov = np.nansum((t - tm) * (y - ym), axis=0)
        var = np.nansum((t - tm) ** 2, axis=0)
        slope = cov / var
    slope[(n < min_obs) | (var <= 0)] = np.nan
    return slope.astype(np.float32)


def _ndmi_residual(ndmi: np.ndarray, msavi: np.ndarray, mask: np.ndarray, min_px: int = 50) -> np.ndarray:
    """Residual of NDMI after an OLS fit on MSAVI2 across field pixels (canopy water beyond biomass)."""
    sel = mask & np.isfinite(ndmi) & np.isfinite(msavi)
    out = np.full(ndmi.shape, np.nan, dtype=np.float32)
    if sel.sum() < min_px:
        return out
    b, a = np.polyfit(msavi[sel].astype(np.float64), ndmi[sel].astype(np.float64), 1)
    ok = np.isfinite(ndmi) & np.isfinite(msavi)
    out[ok] = (ndmi[ok] - (a + b * msavi[ok])).astype(np.float32)
    return out


class BiophysicalEngine:
    """Runs the full Phase 1 physics and zoning chain on a :class:`MultiSensorStack`."""

    def __init__(self, config: EngineConfig | None = None, weather: WeatherProvider | None = None) -> None:
        self.config = config or EngineConfig()
        self.weather = weather

    # ================================================================== main entry
    def run(self, stack: MultiSensorStack) -> FieldDiagnosis:
        cfg = self.config
        timings: dict[str, float] = {}
        t0 = time.perf_counter()
        T = stack.target_date.normalize()
        t_end = T + pd.Timedelta(hours=23, minutes=59)
        interior, field_mask = stack.interior_mask, stack.field_mask
        opt = stack.optical
        times_o = pd.DatetimeIndex(opt.time.values)
        in_hist = times_o <= t_end
        opt = opt.isel(time=np.where(in_hist)[0])
        times_o = pd.DatetimeIndex(opt.time.values)
        valid = opt["valid"].values
        clear = opt["clear_fraction"].values.astype(float)
        bands = {b: np.where(valid, opt[b].values, np.nan).astype(np.float32) for b in S2_REFLECTANCE_BANDS}
        idx = compute_all(bands)
        timings["indices"] = time.perf_counter() - t0

        # ---------------------------------------------------------- optical time series
        ts_rows = []
        for i in range(len(times_o)):
            row = {
                "clear_fraction": clear[i],
                "field_coverage": float(opt["field_coverage"].values[i]),
                "haze_scene": bool(opt["haze_scene"].values[i]),
                "baseline": float(opt["baseline"].values[i]),
                "platform": str(opt["platform"].values[i]),
                "tile_cloud_pct": float(opt["tile_cloud_pct"].values[i]),
            }
            for k in ("ndvi", "ndmi", "ndre", "savi", "msavi2"):
                row[f"{k}_median"] = _nanmedian(idx[k][i][interior]) if clear[i] > 0 else float("nan")
            row["used"] = bool(clear[i] >= cfg.series_min_clear)
            ts_rows.append(row)
        optical_ts = pd.DataFrame(ts_rows, index=times_o)

        # ---------------------------------------------------------- anchor + state at T
        t1 = time.perf_counter()
        window_start = T - pd.Timedelta(days=cfg.optical_lookback_days)
        in_window = (times_o >= window_start) & (times_o <= t_end)
        cand = np.where(in_window & (clear >= cfg.anchor_min_clear))[0]
        anchor_flag = "clear anchor"
        if cand.size == 0:
            near = np.where(in_window & (times_o >= T - pd.Timedelta(days=cfg.backfill_days)))[0]
            if near.size == 0:
                raise RuntimeError("no Sentinel-2 observation in the analysis window")
            cand = near[[int(np.argmax(clear[near]))]]
            anchor_flag = f"no >= {cfg.anchor_min_clear:.0%} clear scene; best available used"
        a_i = int(cand[-1])
        anchor = times_o[a_i]
        fill_order = [i for i in range(a_i, -1, -1) if times_o[i] >= anchor - pd.Timedelta(days=cfg.backfill_days)]
        state: dict[str, np.ndarray] = {}
        age = np.full(field_mask.shape, np.nan, dtype=np.float32)
        layer_sources = {**idx, **{b: bands[b] for b in ("B02", "B03", "B04", "B8A", "B11", "B12")}}
        for name, cube in layer_sources.items():
            st = np.full(field_mask.shape, np.nan, dtype=np.float32)
            for i in fill_order:
                need = ~np.isfinite(st) & np.isfinite(cube[i])
                st[need] = cube[i][need]
                if name == "ndvi":
                    age[need] = float((T - times_o[i]).days)
            state[name] = st
        state["ndmi_resid"] = _ndmi_residual(state["ndmi"], state["msavi2"], interior)
        resid_cube = np.stack(
            [
                _ndmi_residual(idx["ndmi"][i], idx["msavi2"][i], interior)
                if clear[i] >= cfg.series_min_clear
                else np.full(field_mask.shape, np.nan, dtype=np.float32)
                for i in range(len(times_o))
            ]
        )
        sl_sel = np.where(
            (times_o >= T - pd.Timedelta(days=cfg.slope_window_days))
            & (times_o <= t_end)
            & (clear >= cfg.series_min_clear)
        )[0]
        t_days = ((times_o[sl_sel] - T) / pd.Timedelta(days=1)).to_numpy()
        state["ndmi_resid_slope"] = (_per_pixel_slope(t_days, resid_cube[sl_sel]) * 10.0).astype(np.float32)
        timings["optical_state"] = time.perf_counter() - t1

        # ---------------------------------------------------------- weather
        t2 = time.perf_counter()
        lon, lat = stack.aoi.centroid_lonlat
        sar = stack.sar.isel(time=np.where(pd.DatetimeIndex(stack.sar.time.values) <= t_end)[0])
        times_s = pd.DatetimeIndex(sar.time.values)
        w_start = min(times_o.min(), times_s.min()).normalize()
        weather = pd.DataFrame()
        try:
            provider = self.weather or OpenMeteoProvider()
            weather = provider.daily(lat, lon, w_start.date(), T.date())
        except Exception as exc:
            log.warning("weather unavailable (%s); rain screening and GDD disabled", exc)
        rain = weather["precipitation_sum"] if "precipitation_sum" in weather else pd.Series(dtype=float)
        timings["weather"] = time.perf_counter() - t2

        # ---------------------------------------------------------- phenology
        used = optical_ts[(optical_ts["used"]) & np.isfinite(optical_ts["ndvi_median"])]
        smooth = whittaker_smooth(used.index, used["ndvi_median"].to_numpy(), lam=cfg.whittaker_lambda, grid_end=T)
        phen = extract_phenology(
            smooth,
            T,
            weather.get("temperature_2m_max"),
            weather.get("temperature_2m_min"),
            gdd_base_c=cfg.gdd_base_c,
            season_start=window_start,
        )

        # ---------------------------------------------------------- bare-soil date for salinity
        bare_pool = optical_ts[
            (optical_ts.index >= window_start)
            & (optical_ts.index <= t_end)
            & (optical_ts["clear_fraction"] >= cfg.anchor_min_clear)
        ]
        bare_date = None
        bare_note = "no clear scene in window"
        if len(bare_pool):
            bare = bare_pool[bare_pool["ndvi_median"] < cfg.bare_soil_ndvi]
            if phen.green_up is not None and len(bare[bare.index <= phen.green_up]):
                bare = bare[bare.index <= phen.green_up]
            if len(bare):
                bare_date = bare.index[-1]
                bare_note = f"field-median NDVI {bare.loc[bare_date, 'ndvi_median']:.3f} < {cfg.bare_soil_ndvi}"
            else:
                bare_date = bare_pool["ndvi_median"].idxmin()
                bare_note = f"no bare date; least-vegetated clear date used (NDVI {bare_pool.loc[bare_date, 'ndvi_median']:.3f})"
        if bare_date is not None:
            bi = int(np.where(times_o == bare_date)[0][0])
            state["si_bare"] = idx["si"][bi].copy()
            state["bi_bare"] = idx["bi"][bi].copy()
        else:
            state["si_bare"] = np.full(field_mask.shape, np.nan, dtype=np.float32)
            state["bi_bare"] = np.full(field_mask.shape, np.nan, dtype=np.float32)

        # ---------------------------------------------------------- SAR chain
        t3 = time.perf_counter()
        sar_out = self._sar_chain(sar, times_s, times_o, idx["ndvi"], interior, stack.context_mask, T, rain)
        state.update(sar_out["state"])
        timings["sar_chain"] = time.perf_counter() - t3

        # ---------------------------------------------------------- zoning
        t4 = time.perf_counter()
        ctx_inputs = {
            "times_o": times_o,
            "ndvi": idx["ndvi"],
            "clear": clear,
            "field_peak": phen.peak,
            "window_start": window_start,
            "weather": weather,
            "T": T,
            **sar_out["cubes"],
        }
        z = self._zoning(state, stack, sar_out["tau2_field_now"], ctx_inputs)
        timings["zoning"] = time.perf_counter() - t4

        # ---------------------------------------------------------- QA and layers
        events: list[WettingEvent] = sar_out["events"]
        recent_wet = [
            e
            for e in events
            if e.status in ("candidate", "rain") and pd.Timedelta(0) <= (anchor - e.date) <= pd.Timedelta(days=2)
        ]
        rain_before_anchor = (
            float(rain.loc[anchor.normalize() - pd.Timedelta(days=2) : anchor.normalize()].sum())
            if len(rain)
            else float("nan")
        )
        qa = {
            "anchor": {
                "date": anchor.strftime("%Y-%m-%d"),
                "clear_fraction": round(float(clear[a_i]), 4),
                "status": anchor_flag,
                "pixel_age_days_max": _r(np.nanmax(age[field_mask])) if np.isfinite(age[field_mask]).any() else None,
                "wet_soil_ndre_bias_risk": bool(
                    recent_wet or (np.isfinite(rain_before_anchor) and rain_before_anchor >= cfg.rain_threshold_mm)
                ),
                "rain_mm_2d_before": _r(rain_before_anchor),
            },
            "optical": {
                "scenes_in_window": int(in_window.sum()),
                "clear_scenes_in_window": int((in_window & (clear >= cfg.anchor_min_clear)).sum()),
                "haze_flagged_scenes": int(opt["haze_scene"].values.sum()),
                "target_date_scene_clear_fraction": _r(clear[times_o.normalize() == T][0])
                if (times_o.normalize() == T).any()
                else None,
            },
            "bare_soil": {"date": bare_date.strftime("%Y-%m-%d") if bare_date is not None else None, "note": bare_note},
            "sar": sar_out["qa"],
            "zoning": {"homogeneous": z.homogeneous, "imputed_fraction": z.imputed_fraction},
        }
        layers = self._layers(state, age, z.labels, field_mask, interior, stack)
        timings["total"] = time.perf_counter() - t0
        return FieldDiagnosis(
            stack=stack,
            config=cfg,
            target_date=T,
            anchor_date=anchor,
            bare_soil_date=bare_date,
            layers=layers,
            optical_ts=optical_ts,
            sar_ts=sar_out["sar_ts"],
            weather=weather,
            ndvi_smooth=smooth,
            phenology=phen,
            events=events,
            uniformity_scope=sar_out["uniformity_scope"],
            du_lq=sar_out["du_lq"],
            zoning=z,
            sar_meta=sar_out["meta"],
            qa=qa,
            timings=timings,
        )

    # ================================================================== SAR
    def _sar_chain(
        self,
        sar: xr.Dataset,
        times_s: pd.DatetimeIndex,
        times_o: pd.DatetimeIndex,
        ndvi_cube: np.ndarray,
        interior: np.ndarray,
        context: np.ndarray,
        T: pd.Timestamp,
        rain: pd.Series,
    ) -> dict[str, Any]:
        cfg = self.config
        tracks = sar["track"].values.astype(int)
        theta = sar["incidence_deg"].values.astype(float)
        vv = sar["vv"].values.astype(np.float32)
        vh = sar["vh"].values.astype(np.float32)
        n_t = len(times_s)
        t_obs = ((times_o - T) / pd.Timedelta(days=1)).to_numpy()
        t_q = ((times_s - T) / pd.Timedelta(days=1)).to_numpy()
        ndvi_s = _per_pixel_interp(t_obs, ndvi_cube, t_q)
        # np.interp holds the nearest observation beyond the optical record's ends, keeping WCM defined.
        vv_f = np.full_like(vv, np.nan)
        vh_f = np.full_like(vh, np.nan)
        soil_db = np.full_like(vv, np.nan)
        tau2 = np.full_like(vv, np.nan)
        in_dom = np.zeros(vv.shape, dtype=bool)
        track_info: dict[str, Any] = {}
        track_mean_db: dict[int, np.ndarray] = {}
        for trk in np.unique(tracks):
            sel = np.where(tracks == trk)[0]
            q_vv = quegan_yu_filter(vv[sel], cfg.quegan_window)
            q_vh = quegan_yu_filter(vh[sel], cfg.quegan_window)
            enl_samples = [
                estimate_enl(q_vv[i], mask=interior | context) for i in range(0, len(sel), max(1, len(sel) // 8))
            ]
            enl = float(np.nanmedian(enl_samples)) if np.isfinite(enl_samples).any() else 4.4
            enl = float(np.clip(enl, 4.4, 4.4 * len(sel)))
            for j, i in enumerate(sel):
                vv_f[i] = lee_filter(q_vv[j], cfg.lee_window, enl)
                vh_f[i] = lee_filter(q_vh[j], cfg.lee_window, enl)
            th = float(theta[sel][0])
            wcm = water_cloud_inversion(gamma0_to_sigma0(vv_f[sel], th), ndvi_s[sel], th, cfg.wcm)
            soil_db[sel] = to_db(wcm.sigma0_soil)
            tau2[sel] = wcm.tau2
            in_dom[sel] = wcm.in_domain
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                track_mean_db[int(trk)] = np.nanmean(soil_db[sel], axis=0)
            track_info[str(int(trk))] = {
                "incidence_deg": round(th, 2),
                "n": len(sel),
                "enl_after_temporal_filter": round(enl, 1),
                "wcm_in_domain": bool(cfg.wcm.theta_min_deg <= th <= cfg.wcm.theta_max_deg),
                "wcm_unrecoverable_fraction": _r(
                    np.mean(~np.isfinite(soil_db[sel][:, interior]) & np.isfinite(vv[sel][:, interior]))
                ),
            }
        # ---- incidence normalisation and merge
        uniq = sorted(track_mean_db)
        if len(uniq) >= 2:
            slope = estimate_incidence_slope(
                [track_mean_db[t] for t in uniq], [float(theta[tracks == t][0]) for t in uniq], mask=interior
            )
            beta = slope.beta
            beta_meta = {
                "field_median_db_per_deg": _r(slope.field_median),
                "theta_span_deg": round(slope.theta_span_deg, 2),
                "method": "per-pixel OLS of temporal-mean soil backscatter vs incidence across tracks (smoothed, bounded)",
            }
        else:
            beta = np.zeros(vv.shape[1:], dtype=np.float32)
            beta_meta = {"field_median_db_per_deg": None, "method": "single track: no normalisation needed"}
        soil40 = np.stack(
            [normalize_incidence(soil_db[i], float(theta[i]), beta, cfg.theta_ref_deg) for i in range(n_t)]
        )
        cd = change_detection_ssm(soil40, cfg.cd_p_dry, cfg.cd_p_wet, cfg.cd_min_sensitivity_db, cfg.cd_min_obs)
        ssm = cd.ssm
        # ---- per-track change detection as an internal consistency check
        ssm_track = np.full_like(ssm, np.nan)
        for trk in uniq:
            sel = np.where(tracks == trk)[0]
            ssm_track[sel] = change_detection_ssm(
                soil_db[sel],
                cfg.cd_p_dry,
                cfg.cd_p_wet,
                cfg.cd_min_sensitivity_db,
                min(cfg.cd_min_obs, max(8, len(sel) // 2)),
            ).ssm
        f_merged = np.array([_nanmedian(ssm[i][interior]) for i in range(n_t)])
        f_track = np.array([_nanmedian(ssm_track[i][interior]) for i in range(n_t)])
        both = np.isfinite(f_merged) & np.isfinite(f_track)
        consistency = float(np.corrcoef(f_merged[both], f_track[both])[0, 1]) if both.sum() > 5 else float("nan")

        # ---- time series
        vv_db_f = to_db(gamma0_to_sigma0(vv_f, theta[:, None, None]))
        field_vv = np.array([_nanmedian(vv_db_f[i][interior]) for i in range(n_t)])
        regional_vv = np.array([_nanmedian(vv_db_f[i][context]) for i in range(n_t)])
        tau2_field = np.array([_nanmedian(tau2[i][interior]) for i in range(n_t)])
        sar_ts = pd.DataFrame(
            {
                "track": tracks,
                "orbit_state": sar["orbit_state"].values.astype(str),
                "incidence_deg": theta,
                "vv_db_field": field_vv,
                "vv_db_regional": regional_vv,
                "vh_db_field": [_nanmedian(to_db(gamma0_to_sigma0(vh_f[i], theta[i]))[interior]) for i in range(n_t)],
                "soil_db40_field": [_nanmedian(soil40[i][interior]) for i in range(n_t)],
                "ssm_field": f_merged,
                "ssm_track_cd_field": f_track,
                "tau2_field": tau2_field,
                "ndvi_interp_field": [_nanmedian(ndvi_s[i][interior]) for i in range(n_t)],
            },
            index=times_s,
        )

        # ---- state at T
        past = np.where(times_s <= T + pd.Timedelta(hours=23, minutes=59))[0]
        latest = int(past[-1])
        state_sel = np.where(
            (times_s >= T - pd.Timedelta(days=cfg.sar_state_days)) & (times_s <= T + pd.Timedelta(hours=23, minutes=59))
        )[0]
        mean_sel = np.where(
            (times_s >= T - pd.Timedelta(days=cfg.ssm_mean_days)) & (times_s <= T + pd.Timedelta(hours=23, minutes=59))
        )[0]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            vv_state = np.nanmean(vv_f[state_sel], axis=0)
            vh_state = np.nanmean(vh_f[state_sel], axis=0)
            ssm_30 = np.nanmean(ssm[mean_sel], axis=0)
        season_start = T - pd.Timedelta(days=cfg.optical_lookback_days)
        vis_sel = np.where(
            (times_s >= season_start)
            & (times_s <= T + pd.Timedelta(hours=23, minutes=59))
            & (tau2_field >= cfg.soil_visible_tau2)
        )[0]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            ssm_visible = np.nanmean(ssm[vis_sel], axis=0) if vis_sel.size else np.full(ssm.shape[1:], np.nan)
        state = {
            "ssm_now": ssm[latest].astype(np.float32),
            "ssm_visible": ssm_visible.astype(np.float32),
            "ssm_30d": ssm_30.astype(np.float32),
            "vhvv_db": cross_pol_ratio_db(vv_state, vh_state),
            "rvi": dual_pol_rvi(vv_state, vh_state),
            "tau2": tau2[latest].astype(np.float32),
            "vv_db": to_db(gamma0_to_sigma0(vv_state, float(theta[latest]))),
            "ssm_sensitivity_db": cd.sensitivity_db.astype(np.float32),
            "beta_db_per_deg": beta.astype(np.float32),
        }

        # ---- irrigation intelligence
        events = detect_wetting_events(
            times_s,
            tracks,
            field_vv,
            regional_vv,
            rain if len(rain) else pd.Series(dtype=float),
            tau2_field,
            cfg.event_delta_db,
            cfg.event_regional_db,
            cfg.rain_window_days,
            cfg.rain_threshold_mm,
        )
        if not len(rain):
            for e in events:
                if e.status == "candidate":
                    e.status = "candidate-unscreened"
        cands = [e for e in events if e.status == "candidate"]
        season = [e for e in cands if e.date >= season_start]
        scope = "current season"
        use = season
        if len(season) < 2:
            use, scope = cands, "full SAR history (fewer than 2 current-season candidates)"
        responses, weights, du_vals = [], [], []
        for e in use:
            ia = int(np.where((times_s == e.prev_date) & (tracks == e.track))[0][0])
            ib = int(np.where((times_s == e.date) & (tracks == e.track))[0][0])
            with np.errstate(invalid="ignore", divide="ignore"):
                resp = (soil40[ib] - soil40[ia]) / np.where(cd.sensitive, cd.sensitivity_db, np.nan)
            responses.append(resp)
            w = e.confidence if np.isfinite(e.confidence) else 0.5
            weights.append(w)
            du_vals.append((du_lq_analogue(resp[interior]), w))
        if responses:
            wetting = relative_wetting_map(np.stack(responses), np.asarray(weights), interior)
            # Season-integrated uniformity: over several rotations every block receives water, so the
            # low-quarter ratio of the (3x3-smoothed) integrated response reflects chronic under-supply.
            du = du_lq_analogue(nan_uniform_filter(wetting, 3)[interior])
            du_event_median = float(np.nanmedian([d for d, _ in du_vals])) if du_vals else float("nan")
        else:
            wetting = np.full(interior.shape, np.nan, dtype=np.float32)
            du = float("nan")
            du_event_median = float("nan")
            scope = "no candidate wetting events"
        state["wetting_rel"] = wetting

        # Independent physical check: does SSM rise with rain between same-track acquisitions?
        d_ssm, rain_int = [], []
        if len(rain):
            rn = rain.copy()
            rn.index = pd.to_datetime(rn.index).normalize()
            for trk in uniq:
                idx_t = np.where(tracks == trk)[0]
                for a, b in pairwise(idx_t):
                    if np.isfinite(f_merged[a]) and np.isfinite(f_merged[b]):
                        d_ssm.append(f_merged[b] - f_merged[a])
                        rain_int.append(
                            float(rn.loc[times_s[a].normalize() + pd.Timedelta(days=1) : times_s[b].normalize()].sum())
                        )
        if len(d_ssm) > 10 and np.ptp(rain_int) > 0:
            rho, pval = spearmanr(rain_int, d_ssm)
        else:
            rho, pval = float("nan"), float("nan")
        qa = {
            "latest_acquisition": times_s[latest].strftime("%Y-%m-%d %H:%M"),
            "days_before_target": round(
                float((T + pd.Timedelta(hours=12) - times_s[latest]) / pd.Timedelta(days=1)), 2
            ),
            "acquisitions_in_30d": len(mean_sel),
            "ssm_sensitive_fraction": _r(np.mean(cd.sensitive[interior])),
            "wcm_in_domain_fraction_now": _r(np.mean(in_dom[latest][interior])),
            "tau2_field_now": _r(tau2_field[latest]),
            "merge_agreement_r": _r(consistency),
            "rain_response_spearman_rho": _r(rho),
            "rain_response_p_value": _r(pval, 6),
            "rain_response_n_pairs": len(d_ssm),
            "soil_visible_acquisitions_this_season": int(vis_sel.size),
            "du_lq_event_median": _r(du_event_median),
        }
        meta = {
            "source": sar.attrs.get("sar_source", "sentinel-1"),
            "tracks": track_info,
            "incidence_normalisation": {**beta_meta, "theta_ref_deg": cfg.theta_ref_deg},
            "water_cloud_model": _jsonable(asdict(cfg.wcm)),
            "change_detection": {
                "p_dry": cfg.cd_p_dry,
                "p_wet": cfg.cd_p_wet,
                "min_sensitivity_db": cfg.cd_min_sensitivity_db,
                "n_merged_acquisitions": int(n_t),
                "history": [times_s.min().strftime("%Y-%m-%d"), times_s.max().strftime("%Y-%m-%d")],
            },
            "effective_revisit_days": round(
                float(np.median(np.diff(times_s.normalize().unique()) / pd.Timedelta(days=1))), 2
            )
            if n_t > 2
            else None,
        }
        cubes = {
            "vv_db": vv_db_f,
            "tau2": tau2,
            "times": times_s,
            "tracks": tracks,
            "regional_vv": regional_vv,
            "rain": rain,
        }
        return {
            "state": state,
            "sar_ts": sar_ts,
            "events": events,
            "du_lq": du,
            "uniformity_scope": scope,
            "cubes": cubes,
            "tau2_field_now": float(tau2_field[latest]) if np.isfinite(tau2_field[latest]) else float("nan"),
            "qa": qa,
            "meta": meta,
        }

    # ================================================================== zoning
    def _zone_context(self, labels: np.ndarray, interior: np.ndarray, ci: dict[str, Any]) -> dict[int, dict[str, Any]]:
        """Per-zone phenology offset (vs field NDVI peak) and recency of the last SAR-detected wetting."""
        cfg = self.config
        T, times_o, times_s = ci["T"], ci["times_o"], ci["times"]
        out: dict[int, dict[str, Any]] = {}
        season = (
            (times_o >= ci["window_start"])
            & (times_o <= T + pd.Timedelta(hours=23, minutes=59))
            & (ci["clear"] >= cfg.series_min_clear)
        )
        for z in [int(v) for v in np.unique(labels) if v >= 0]:
            sel = (labels == z) & interior
            ctx: dict[str, Any] = {"season_wetting_checked": True}
            series = np.array([_nanmedian(ci["ndvi"][i][sel]) for i in np.where(season)[0]])
            try:
                sm = whittaker_smooth(times_o[season], series, lam=cfg.whittaker_lambda, grid_end=T)
                zp = extract_phenology(sm, T, season_start=ci["window_start"])
                if zp.peak is not None and ci["field_peak"] is not None:
                    ctx["peak_offset_days"] = float((zp.peak - ci["field_peak"]).days)
                    ctx["zone_peak"] = zp.peak.strftime("%Y-%m-%d")
            except ValueError:
                pass
            zone_vv = np.array([_nanmedian(ci["vv_db"][i][sel]) for i in range(len(times_s))])
            zone_tau = np.array([_nanmedian(ci["tau2"][i][sel]) for i in range(len(times_s))])
            evs = detect_wetting_events(
                times_s,
                ci["tracks"],
                zone_vv,
                ci["regional_vv"],
                ci["rain"] if len(ci["rain"]) else pd.Series(dtype=float),
                zone_tau,
                cfg.event_delta_db,
                cfg.event_regional_db,
                cfg.rain_window_days,
                cfg.rain_threshold_mm,
            )
            season_ev = [
                e
                for e in evs
                if e.status == "candidate" and ci["window_start"] <= e.date <= T + pd.Timedelta(hours=23, minutes=59)
            ]
            if season_ev:
                last = season_ev[-1]
                ctx["last_wetting"] = last.date.strftime("%d %b")
                ctx["days_since_wetting"] = float((T + pd.Timedelta(hours=12) - last.date) / pd.Timedelta(days=1))
                ctx["season_wetting_events"] = len(season_ev)
                after = (times_s > last.date) & (times_s <= T + pd.Timedelta(hours=23, minutes=59))
                tau_after = zone_tau[after]
                ctx["detection_weak_since"] = bool(tau_after.size and np.nanmean(tau_after) < cfg.soil_visible_tau2)
            else:
                ctx["season_wetting_events"] = 0
            out[z] = ctx
        return out

    def _zoning(
        self, state: dict[str, np.ndarray], stack: MultiSensorStack, sar_conf: float, ctx_inputs: dict[str, Any]
    ) -> ZoningOutcome:
        cfg = self.config
        interior, field_mask = stack.interior_mask, stack.field_mask
        rows, cols = np.where(interior)
        names = [f for f in ZONE_FEATURES if f in state and np.isfinite(state[f][interior]).mean() >= 0.5]
        x = np.column_stack([state[f][rows, cols] for f in names])
        std = zoning.robust_standardize(x)
        wh = zoning.pca_whiten(std.z, 0.95)
        xbar = zoning.neighbourhood_mean(wh.w, rows, cols, interior.shape, 3)
        results: dict[int, zoning.FCMResult] = {}
        met_rows = []
        for c in cfg.zone_eval:
            res = zoning.fcm_s1(wh.w, xbar, c, cfg.fcm_m, cfg.fcm_alpha, n_init=cfg.fcm_n_init, seed=cfg.seed)
            results[c] = res
            img = np.full(interior.shape, -1, dtype=np.int32)
            img[rows, cols] = res.labels
            met_rows.append(
                {
                    "c": c,
                    "fpi": res.fpi,
                    "nce": res.nce,
                    "objective": res.objective,
                    "iterations": res.n_iter,
                    "converged": res.converged,
                    "silhouette": zoning.silhouette(wh.w, res.labels, seed=cfg.seed),
                    "fragments": zoning.zone_fragmentation(img),
                }
            )
        k, reason = zoning.choose_zone_count(results, cfg.zone_candidates)
        best = results[k]
        plain = zoning.fcm_s1(wh.w, wh.w, k, cfg.fcm_m, 0.0, n_init=cfg.fcm_n_init, seed=cfg.seed)
        img_plain = np.full(interior.shape, -1, dtype=np.int32)
        img_plain[rows, cols] = plain.labels
        lab = np.full(interior.shape, -1, dtype=np.int32)
        lab[rows, cols] = best.labels
        frag_spatial = zoning.zone_fragmentation(lab)
        mmu_px = max(1, round(cfg.mmu_ha * 1e4 / stack.pixel_area_m2))
        lab = zoning.enforce_min_mapping_unit(lab, mmu_px)
        lab = zoning.relabel_consecutive(lab)
        extras = {
            "ndvi",
            "ndmi",
            "ndmi_resid",
            "msavi2",
            "ndre",
            "tau2",
            "wetting_rel",
            "si_bare",
            "bi_bare",
            "ssm_now",
            "ssm_30d",
            "ssm_visible",
            "ndmi_resid_slope",
        }
        raw = {f: state[f] for f in set(names) | extras if f in state}
        lab_interior = np.where(interior, lab, -1)
        stats = zoning.zone_statistics(lab_interior, raw, stack.pixel_area_m2)
        context = self._zone_context(lab, interior, ctx_inputs)
        semantics, homogeneous = zoning.label_zones(stats, sar_conf, context)
        full = zoning.fill_to_mask(lab, field_mask)
        # areas reported on the full field (interior statistics, full-field extent)
        for st in stats:
            n_full = int((full == st.zone).sum())
            st.area_ha = n_full * stack.pixel_area_m2 / 1e4
            st.area_acres = n_full * stack.pixel_area_m2 / 4046.8564224
            st.fraction = n_full / max(int((full >= 0).sum()), 1)
        props = {}
        for s in semantics:
            st = next(t for t in stats if t.zone == s.zone)
            props[s.zone] = {
                "zone_id": s.zone_id,
                "label": s.label,
                "label_key": s.label_key,
                "diagnosis": s.diagnosis,
                **{f"ctx_{k2}": v for k2, v in context.get(s.zone, {}).items()},
                "confidence": s.confidence,
                "area_ha": round(st.area_ha, 3),
                "area_acres": round(st.area_acres, 2),
                "fraction": round(st.fraction, 4),
                **{f"mean_{k2}": _r(v) for k2, v in st.mean.items()},
                **{f"d_{k2}": _r(v, 3) for k2, v in st.effect.items()},
            }
        geojson = zoning.vectorize_zones(
            full, stack.geobox.affine, stack.aoi.geometry_utm, stack.aoi.utm_to_wgs84, props
        )
        return ZoningOutcome(
            labels=full,
            k=k,
            k_reason=reason,
            metrics=pd.DataFrame(met_rows),
            stats=stats,
            semantics=semantics,
            homogeneous=homogeneous,
            feature_names=names,
            explained_variance=[round(float(v), 4) for v in wh.explained_ratio],
            imputed_fraction={n: round(float(f), 4) for n, f in zip(names, std.imputed_fraction, strict=True)},
            context=context,
            fragments_plain=zoning.zone_fragmentation(img_plain),
            fragments_spatial=frag_spatial,
            geojson=geojson,
        )

    # ================================================================== layers
    @staticmethod
    def _layers(
        state: dict[str, np.ndarray],
        age: np.ndarray,
        labels: np.ndarray,
        field_mask: np.ndarray,
        interior: np.ndarray,
        stack: MultiSensorStack,
    ) -> xr.Dataset:
        gb = stack.geobox
        ys = gb.affine.f + (np.arange(gb.shape[0]) + 0.5) * gb.affine.e
        xs = gb.affine.c + (np.arange(gb.shape[1]) + 0.5) * gb.affine.a
        order = [
            "B04",
            "B03",
            "B02",
            "B8A",
            "B11",
            "B12",
            "ndvi",
            "ndmi",
            "ndre",
            "savi",
            "msavi2",
            "ndmi_resid",
            "ndmi_resid_slope",
            "si_bare",
            "bi_bare",
            "ssm_now",
            "ssm_30d",
            "ssm_visible",
            "vhvv_db",
            "rvi",
            "vv_db",
            "tau2",
            "wetting_rel",
            "ssm_sensitivity_db",
            "beta_db_per_deg",
        ]
        units = {
            "ndmi_resid_slope": "per 10 days",
            "vhvv_db": "dB",
            "vv_db": "dB (sigma0, filtered)",
            "ssm_sensitivity_db": "dB",
            "beta_db_per_deg": "dB/deg",
            "tau2": "two-way canopy transmissivity (0-1)",
            "wetting_rel": "relative wetting response (1 = field mean)",
            "ssm_now": "relative SSM (0-1)",
            "ssm_30d": "relative SSM (0-1)",
        }
        data = {n: (("y", "x"), state[n].astype(np.float32), {"units": units.get(n, "1")}) for n in order if n in state}
        data["pixel_age_days"] = (("y", "x"), age.astype(np.float32), {"units": "days"})
        data["zone"] = (("y", "x"), np.where(labels >= 0, labels, np.nan).astype(np.float32), {"units": "zone index"})
        data["field_mask"] = (("y", "x"), field_mask)
        data["interior_mask"] = (("y", "x"), interior)
        ds = xr.Dataset({k: xr.Variable(*v) for k, v in data.items()}, coords={"y": ys, "x": xs})
        ds.attrs["crs"] = str(gb.crs)
        return ds
