"""Leakage-free multi-district dataset: irregular Sentinel-2 + Sentinel-1 sequences fused with daily FAO-56 physics.

One NetCDF cube is written per site (``data/phase2/sites/<site>.nc``, groups below), plus a manifest
with spatial-block folds and leakage diagnostics. A sample is (site, chip, anchor date t0). The
Phase 3 loader cuts history windows (t <= t0), forecast inputs (issued <= t0) and targets (t0 < t <= t0 + 7 d)
from these cubes on the fly, so overlapping windows never duplicate data on disk.

Groups:
* ``optical``: (t_opt, y, x) at 10 m. NDVI, NDMI, NDRE, MSAVI2, NDMI residual, validity mask.
* ``sar``: (t_sar, y, x) at 10 m. Filtered sigma0 VV/VH (dB), relative SSM, tau^2 and the
  incidence-normalised soil backscatter. Normalisation was fitted on the calibration year only.
* ``daily_patch``: (day, py, px) at 40 m. As-of NDVI, fraction cover, satellite Kcb, crop code, and
  FAO-56 dual-Kc water balance under ``rain-only`` and ``detected`` (SAR wetting events) scenarios.
* ``daily_site``: (day). FAO-56 ET0 (ours and Open-Meteo's), VPD, rain, temperatures, RHmin, u2.
* ``forecast``: (day, lead). Archived ECMWF IFS forecasts for valid ``day`` issued ``lead`` days earlier.
* ``static``: per-season crop maps and the chip mask. ``anchors``: candidate t0 dates.

Leakage controls: as-of (causal) NDVI everywhere in the features; SAR references and Quegan texture
from the calibration year; forecasts issued at or before t0; spatial district blocks plus a
season-wise temporal holdout.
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
import xarray as xr

from evenfield.core.config import PROJECT_ROOT, EvenFieldSettings, get_settings
from evenfield.core.geometry import FieldAOI
from evenfield.core.logging import get_logger
from evenfield.ingestion.dataset_config import (
    CALIBRATION_END,
    CALIBRATION_START,
    DATASET_END,
    DATASET_START,
    FORECAST_LEAD_DAYS,
    PHASE2_FETCH_CONFIG,
)
from evenfield.ingestion.multisensor_fetcher import S2_REFLECTANCE_BANDS, MultiSensorFetcher
from evenfield.ingestion.soil import soil_profile
from evenfield.ingestion.spatial_cv import correlation_length_km, plan_folds
from evenfield.ingestion.weather import FAO56_DAILY_VARIABLES, OpenMeteoProvider
from evenfield.physics.biophysical_engine import EngineConfig
from evenfield.physics.crop_typing import (
    CODE_NAMES,
    CROP_CODES,
    CropTypingConfig,
    classify_kharif,
    classify_rabi,
    daily_ndvi,
    season_of,
)
from evenfield.physics.fao56_evapotranspiration import (
    CROPS,
    actual_vapour_pressure,
    canopy_height,
    crop_parameter_arrays,
    density_coefficient_kcb,
    dual_kc_water_balance,
    et0_from_open_meteo,
    et0_penman_monteith,
    fraction_cover_from_ndvi,
    kcb_from_ndvi_regression,
    wind_at_2m,
)
from evenfield.physics.feature_cubes import ndmi_residual, per_pixel_interp, sar_feature_cubes
from evenfield.physics.sar_physics import gamma0_to_sigma0, to_db
from evenfield.physics.spectral_indices import compute_all

log = get_logger(__name__)

SCHEMA_VERSION = 1
SEASONS: tuple[tuple[str, int], ...] = (
    ("rabi", 2023),
    ("kharif", 2024),
    ("rabi", 2024),
    ("kharif", 2025),
    ("rabi", 2025),
)
CROPS_BY_CODE = {
    CROP_CODES["other"]: CROPS["generic"],
    CROP_CODES["wheat"]: CROPS["wheat"],
    CROP_CODES["cotton"]: CROPS["cotton"],
    CROP_CODES["rice"]: CROPS["rice"],
    CROP_CODES["maize"]: CROPS["maize"],
    CROP_CODES["perennial"]: CROPS["generic"],
}
RICE_PONDED_DAYS = 85  # standing water from transplanting until about 2 weeks before harvest (basmati ~100-120 d)


@dataclass(frozen=True)
class DatasetConfig:
    out_dir: Path = PROJECT_ROOT / "data" / "phase2"
    history_days: int = 60
    lead_days: int = FORECAST_LEAD_DAYS
    patch_px: int = 4
    chip_px: int = 32
    test_districts: tuple[str, ...] = ("Hafizabad", "Sanghar")
    n_folds: int = 4
    event_depth_mm: float = 75.0
    temporal_test_start: str = "2025-10-01"
    min_clear_for_residual: float = 0.3
    seed: int = 0


# =============================================================================== helpers
def patchify(arr: np.ndarray, p: int) -> np.ndarray:
    """NaN-mean over non-overlapping p x p blocks on the last two axes (dims cropped to multiples of p)."""
    *lead, y, x = arr.shape
    yy, xx = (y // p) * p, (x // p) * p
    a = arr[..., :yy, :xx].reshape(*lead, yy // p, p, xx // p, p)
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmean(a, axis=(-3, -1)).astype(np.float32)


def patch_mode(labels: np.ndarray, p: int) -> np.ndarray:
    y, x = labels.shape
    yy, xx = (y // p) * p, (x // p) * p
    blocks = labels[:yy, :xx].reshape(yy // p, p, xx // p, p).transpose(0, 2, 1, 3).reshape(yy // p, xx // p, p * p)
    n = int(labels.max()) + 1 if labels.size else 1
    counts = np.stack([(blocks == k).sum(-1) for k in range(n)], axis=-1)
    return counts.argmax(-1).astype(np.int8)


def patch_wetting_events(
    times_s: pd.DatetimeIndex,
    tracks: np.ndarray,
    vv_patch: np.ndarray,
    regional: np.ndarray,
    rain: pd.Series,
    days: pd.DatetimeIndex,
    delta_db: float = 1.0,
    regional_db: float = 1.0,
    rain_window: int = 3,
    rain_thr: float = 2.0,
) -> np.ndarray:
    """Bazzi-rule candidate wetting events per patch, placed on the acquisition day of the brightening."""
    ev = np.zeros((len(days), vv_patch.shape[1]), dtype=bool)
    r = rain.reindex(days).fillna(0.0).rolling(rain_window + 1, min_periods=1).sum().to_numpy()
    pos = pd.Series(np.arange(len(days)), index=days)
    for trk in np.unique(tracks):
        idx = np.where(tracks == trk)[0]
        idx = idx[np.argsort(times_s[idx])]
        for a, b in pairwise(idx):
            day = times_s[b].normalize()
            if day not in pos.index:
                continue
            di = int(pos[day])
            if r[di] >= rain_thr or (
                np.isfinite(regional[b] - regional[a]) and regional[b] - regional[a] >= regional_db
            ):
                continue
            ev[di] |= np.nan_to_num(vv_patch[b] - vv_patch[a], nan=-99) >= delta_db
    return ev


def forecast_et0(fc: pd.DataFrame, lat: float, z_m: float, leads: int) -> dict[str, pd.DataFrame]:
    """FAO-56 ET0 and VPD from archived daily-aggregated forecasts, per lead (columns) and valid day (rows)."""
    out: dict[str, dict[int, pd.Series]] = {"et0": {}, "vpd": {}, "precip": {}, "tmax": {}, "tmin": {}}
    for lead in range(1, leads + 1):
        d = fc[lead]
        ea = actual_vapour_pressure(
            d["tmax"].to_numpy(),
            d["tmin"].to_numpy(),
            rh_max=d["rh_max"].to_numpy(),
            rh_min=d["rh_min"].to_numpy(),
            tdew=d["tdew_mean"].to_numpy(),
        )
        comp = et0_penman_monteith(
            d["tmax"].to_numpy(),
            d["tmin"].to_numpy(),
            d["rs_mj"].to_numpy(),
            wind_at_2m(d["u10_mean"].to_numpy(), 10.0),
            ea,
            lat,
            d.index.dayofyear.to_numpy(),
            z_m,
        )
        out["et0"][lead] = pd.Series(comp.et0, index=d.index)
        out["vpd"][lead] = pd.Series(comp.vpd, index=d.index)
        out["precip"][lead] = d["precip"]
        out["tmax"][lead] = d["tmax"]
        out["tmin"][lead] = d["tmin"]
    return {k: pd.DataFrame(v) for k, v in out.items()}


def build_forecast_group(
    forecast: pd.DataFrame | None, lat: float, elev: float, fday: pd.DatetimeIndex, leads: int
) -> xr.Dataset:
    """Forecast group (day x lead); NaN-filled and flagged when archived forecasts are unavailable."""
    lead_idx = np.arange(1, leads + 1)
    names = ("et0", "vpd", "precip", "tmax", "tmin")
    if forecast is None:
        data = {f"{k}_fc": (("day", "lead"), np.full((len(fday), leads), np.nan, np.float32)) for k in names}
        status = "unavailable: archived forecasts not yet fetched (run scripts/verify_phase2.py --attach-forecasts)"
    else:
        fcv = forecast_et0(forecast, lat, elev, leads)
        data = {
            f"{k}_fc": (("day", "lead"), fcv[k].reindex(fday).reindex(columns=lead_idx).to_numpy(dtype=np.float32))
            for k in names
        }
        status = "available"
    return xr.Dataset(
        data,
        coords={"day": fday, "lead": lead_idx},
        attrs={
            "definition": "value for valid day `day` from the forecast issued `lead` days earlier (ECMWF IFS 0.25)",
            "status": status,
        },
    )


def attach_forecast(site_path: Path, forecast: pd.DataFrame, leads: int = FORECAST_LEAD_DAYS) -> None:
    """Replace a site cube's forecast group in place (used once archived forecasts are cached)."""
    import h5py

    props = json.loads(xr.open_dataset(site_path, group="meta", engine="h5netcdf").attrs["site"])
    with xr.open_dataset(site_path, group="forecast", engine="h5netcdf") as old:
        fday = pd.DatetimeIndex(old.day.values)
    summary = json.loads(xr.open_dataset(site_path, group="meta", engine="h5netcdf").attrs["summary"])
    elev = float(summary.get("et0_check", {}).get("elevation_m") or 180.0)
    grp = build_forecast_group(forecast, float(props["lat"]), elev, fday, leads).load()
    with h5py.File(site_path, "a") as h5:
        if "forecast" in h5:
            del h5["forecast"]
    grp.to_netcdf(
        site_path,
        group="forecast",
        mode="a",
        engine="h5netcdf",
        encoding={v: {"zlib": True, "complevel": 4} for v in grp.data_vars},
    )


# =============================================================================== builder
@dataclass
class SiteSummary:
    site_id: str
    district: str
    province: str
    lon: float
    lat: float
    path: str
    n_optical: int
    n_sar: int
    n_anchors: int
    anchors_with_s1_target: float
    anchors_with_s2_target: float
    anchors_with_any_target: float
    crop_share: dict[str, dict[str, float]]
    et0_check: dict[str, float]
    soil: dict[str, Any]
    kcb_crosscheck: dict[str, float]
    irrigation: dict[str, float]
    sar_reference: dict[str, Any]
    seconds: float
    extras: dict[str, Any] = field(default_factory=dict)


class DatasetBuilder:
    def __init__(
        self,
        cfg: DatasetConfig | None = None,
        engine_cfg: EngineConfig | None = None,
        crop_cfg: CropTypingConfig | None = None,
        settings: EvenFieldSettings | None = None,
    ) -> None:
        self.cfg = cfg or DatasetConfig()
        self.engine_cfg = engine_cfg or EngineConfig()
        self.crop_cfg = crop_cfg or CropTypingConfig()
        self.settings = settings or get_settings()
        self.weather = OpenMeteoProvider(self.settings)
        self.fetcher = MultiSensorFetcher(self.settings, PHASE2_FETCH_CONFIG)
        self._forecasts: dict[str, pd.DataFrame] = {}

    # ------------------------------------------------------------------ forecasts (per district)
    def district_forecast(self, district: str, lat: float, lon: float) -> pd.DataFrame:
        if district not in self._forecasts:
            start = (DATASET_START - pd.Timedelta(days=self.cfg.history_days)).date()
            self._forecasts[district] = self.weather.forecast_leads(
                lat, lon, start, DATASET_END.date(), self.cfg.lead_days
            )
        return self._forecasts[district]

    # ------------------------------------------------------------------ one site
    def build_site(self, feature: dict, forecast: pd.DataFrame | None) -> SiteSummary:
        t_start = time.perf_counter()
        cfg = self.cfg
        props = feature["properties"]
        sid = props["site_id"]
        aoi = FieldAOI.from_geojson(feature, name=sid)
        stack = self.fetcher.fetch(aoi, DATASET_END)
        lon, lat = aoi.centroid_lonlat
        chip, context = stack.field_mask, stack.context_mask
        opt = stack.optical
        times_o = pd.DatetimeIndex(opt.time.values)
        valid = opt["valid"].values
        clear = opt["clear_fraction"].values.astype(float)
        bands = {b: np.where(valid, opt[b].values, np.nan).astype(np.float32) for b in S2_REFLECTANCE_BANDS}
        idx = compute_all(bands)
        resid = np.stack(
            [
                ndmi_residual(idx["ndmi"][i], idx["msavi2"][i], chip)
                if clear[i] >= cfg.min_clear_for_residual
                else np.full(chip.shape, np.nan, dtype=np.float32)
                for i in range(len(times_o))
            ]
        )

        # ---- SAR, leakage-free: references and texture from the calibration year; as-of NDVI
        times_s = pd.DatetimeIndex(stack.sar.time.values)
        calib = (times_s >= CALIBRATION_START) & (times_s < CALIBRATION_END + pd.Timedelta(days=1))
        cubes = sar_feature_cubes(
            stack.sar, times_o, idx["ndvi"], chip, context, DATASET_START, self.engine_cfg, reference=calib, causal=True
        )
        vh_sigma_db = to_db(gamma0_to_sigma0(cubes.vh_f, cubes.theta[:, None, None]))

        # ---- weather and FAO-56 reference ET
        wx = self.weather.daily(lat, lon, CALIBRATION_START.date(), DATASET_END.date(), FAO56_DAILY_VARIABLES)
        elev = float(wx.attrs.get("elevation") or 180.0)
        days = pd.date_range(CALIBRATION_START, DATASET_END, freq="D")
        met = et0_from_open_meteo(wx, lat, elev).reindex(days).interpolate(limit=3)
        om_et0 = wx["et0_fao_evapotranspiration"].reindex(days)
        ok = met["et0"].notna() & om_et0.notna()
        diff = met["et0"][ok] - om_et0[ok]
        et0_check = {
            "r": float(np.corrcoef(met["et0"][ok], om_et0[ok])[0, 1]),
            "bias_mm": float(diff.mean()),
            "rmse_mm": float(np.sqrt((diff**2).mean())),
            "n_days": int(ok.sum()),
            "elevation_m": elev,
        }

        # ---- soil
        soil = soil_profile(lon, lat, self.settings)
        hyd = soil.hydraulics()

        # ---- crop typing (retrospective season labels)
        D = len(days)
        y_, x_ = chip.shape
        nd_retro = daily_ndvi(times_o, idx["ndvi"], days, self.crop_cfg.savgol_window_days).reshape(D, -1)
        vh_flat = vh_sigma_db.reshape(len(times_s), -1)
        crop_maps: dict[tuple[str, int], np.ndarray] = {}
        for kind, yr in SEASONS:
            lab = (
                classify_rabi(nd_retro, days, yr, self.crop_cfg)
                if kind == "rabi"
                else classify_kharif(
                    nd_retro,
                    days,
                    vh_flat,
                    times_s,
                    yr,
                    self.crop_cfg,
                    opt_times=times_o,
                    ndvi_obs=idx["ndvi"].reshape(len(times_o), -1),
                    lswi_obs=idx["ndmi"].reshape(len(times_o), -1),
                )
            )
            crop_maps[(kind, yr)] = lab.reshape(y_, x_)
        del nd_retro

        # ---- daily physics at 40 m patches (as-of NDVI -> fc -> Kcb -> dual-Kc balance)
        p = cfg.patch_px
        t_obs = ((times_o - DATASET_START) / pd.Timedelta(days=1)).to_numpy()
        t_day = ((days - DATASET_START) / pd.Timedelta(days=1)).to_numpy()
        asof = per_pixel_interp(t_obs, idx["ndvi"], t_day, causal=True)
        ndvi_p = patchify(asof, p)
        del asof
        py, px = ndvi_p.shape[1:]
        n_p = py * px
        ndvi_p = ndvi_p.reshape(D, n_p)
        fc = fraction_cover_from_ndvi(ndvi_p)
        crop_p = {k: patch_mode(v, p).ravel() for k, v in crop_maps.items()}
        season_keys = [season_of(d) for d in days]
        codes = np.stack([crop_p.get(k, np.zeros(n_p, np.int8)) for k in season_keys]).astype(np.int8)
        season_index = {k: i for i, k in enumerate(SEASONS)}
        season_id = np.repeat(np.array([season_index.get(k, -1) for k in season_keys])[:, None], n_p, axis=1)
        # Kharif crops stay in the field into Oct-Nov (basmati harvest, cotton picking): keep their label there.
        for kind, yr in SEASONS:
            if kind != "kharif":
                continue
            late = (days >= pd.Timestamp(f"{yr}-10-01")) & (days <= pd.Timestamp(f"{yr}-11-30"))
            kh = crop_p[(kind, yr)]
            still = np.isin(kh, [CROP_CODES["cotton"], CROP_CODES["rice"], CROP_CODES["maize"]])
            codes[np.ix_(late, still)] = kh[still]
            season_id[np.ix_(late, still)] = season_index[(kind, yr)]
        pa = crop_parameter_arrays(codes, CROPS_BY_CODE)
        h = canopy_height(fc, pa["h_max_m"])
        u2 = met["u2"].to_numpy()
        rh_min = met["rh_min"].to_numpy()
        kcb = density_coefficient_kcb(fc, h, CROPS["generic"], u2[:, None], rh_min[:, None])
        kcb[~np.isfinite(ndvi_p)] = np.nan
        vv_patch = patchify(cubes.vv_db_sigma, p).reshape(len(times_s), n_p)
        regional = np.array([np.nanmedian(cubes.vv_db_sigma[i][context]) for i in range(len(times_s))])
        events = patch_wetting_events(times_s, cubes.tracks, vv_patch, regional, met["precip"], days)
        ponded = np.zeros((D, n_p), dtype=bool)
        vh_patch = patchify(vh_sigma_db, p).reshape(len(times_s), n_p)
        for kind, yr in SEASONS:
            if kind != "kharif":
                continue
            w = (times_s >= pd.Timestamp(f"{yr}-06-15")) & (times_s <= pd.Timestamp(f"{yr}-08-25"))
            rice = crop_p[(kind, yr)] == CROP_CODES["rice"]
            if not w.any() or not rice.any():
                continue
            tw = times_s[w]
            sub = np.where(np.isfinite(vh_patch[w]), vh_patch[w], np.inf)
            t_min = tw[np.argmin(sub, axis=0)]
            for j in np.where(rice)[0]:
                d0 = int((t_min[j].normalize() - days[0]) / pd.Timedelta(days=1))
                ponded[max(d0, 0) : max(d0, 0) + RICE_PONDED_DAYS, j] = True
        et0 = met["et0"].to_numpy()
        precip = met["precip"].to_numpy()
        wb_rain = dual_kc_water_balance(
            days,
            et0,
            precip,
            kcb,
            fc,
            h,
            None,
            hyd,
            u2,
            rh_min,
            scenario="rain-only",
            param_arrays=pa,
            season_id=season_id,
        )
        wb_det = dual_kc_water_balance(
            days,
            et0,
            precip,
            kcb,
            fc,
            h,
            None,
            hyd,
            u2,
            rh_min,
            irrigation_events=events,
            scenario="detected",
            event_depth_mm=cfg.event_depth_mm,
            param_arrays=pa,
            ponded=ponded,
            season_id=season_id,
        )

        # ---- independent Kcb cross-check (published Kcb-NDVI regression) on wheat patch-days
        wheat = codes == CROP_CODES["wheat"]
        ref = kcb_from_ndvi_regression(ndvi_p, "wheat")
        sel = wheat & np.isfinite(kcb) & np.isfinite(ref)
        kcb_check = {"n": int(sel.sum())}
        if sel.sum() > 100:
            kcb_check.update(
                r=float(np.corrcoef(kcb[sel], ref[sel])[0, 1]),
                mean_ap=float(kcb[sel].mean()),
                mean_regression=float(ref[sel].mean()),
            )

        # ---- anchors and target availability
        lead = pd.Timedelta(days=cfg.lead_days)
        anchors = pd.date_range(DATASET_START, DATASET_END - lead, freq="D")  # daily advisories
        s1_days = times_s.normalize()
        s2_good = times_o[clear >= 0.5].normalize()
        s1_hit = np.array([((s1_days > a) & (s1_days <= a + lead)).any() for a in anchors])
        s2_hit = np.array([((s2_good > a) & (s2_good <= a + lead)).any() for a in anchors])
        has_s1, has_s2, has_any = float(s1_hit.mean()), float(s2_hit.mean()), float((s1_hit | s2_hit).mean())

        # ---- write the site cube
        keep = DATASET_START - pd.Timedelta(days=cfg.history_days)
        ko, ks_, kd = times_o >= keep, times_s >= keep, days >= keep
        ys = stack.geobox.affine.f + (np.arange(y_) + 0.5) * stack.geobox.affine.e
        xs = stack.geobox.affine.c + (np.arange(x_) + 0.5) * stack.geobox.affine.a
        f16 = lambda a: a.astype(np.float16)  # noqa: E731
        optical = xr.Dataset(
            {
                k: (("t_opt", "y", "x"), f16(v[ko]))
                for k, v in {
                    "ndvi": idx["ndvi"],
                    "ndmi": idx["ndmi"],
                    "ndre": idx["ndre"],
                    "msavi2": idx["msavi2"],
                    "ndmi_resid": resid,
                }.items()
            }
            | {"valid": (("t_opt", "y", "x"), valid[ko].astype(np.uint8))},
            coords={"t_opt": times_o[ko], "y": ys, "x": xs, "clear_fraction": ("t_opt", clear[ko].astype(np.float32))},
        )
        sar = xr.Dataset(
            {
                k: (("t_sar", "y", "x"), f16(v[ks_]))
                for k, v in {
                    "vv_db": cubes.vv_db_sigma,
                    "vh_db": vh_sigma_db,
                    "ssm": cubes.ssm,
                    "tau2": cubes.tau2,
                    "soil40_db": cubes.soil40,
                }.items()
            },
            coords={
                "t_sar": times_s[ks_],
                "y": ys,
                "x": xs,
                "track": ("t_sar", cubes.tracks[ks_].astype(np.int32)),
                "incidence_deg": ("t_sar", cubes.theta[ks_].astype(np.float32)),
            },
        )
        dp_ = lambda a: a[kd].reshape(int(kd.sum()), py, px)  # noqa: E731
        daily_patch = xr.Dataset(
            {
                "ndvi_asof": (("day", "py", "px"), f16(dp_(ndvi_p))),
                "fc": (("day", "py", "px"), f16(dp_(fc))),
                "kcb": (("day", "py", "px"), f16(dp_(kcb))),
                "crop_code": (("day", "py", "px"), dp_(codes)),
                "dr_rain": (("day", "py", "px"), dp_(wb_rain.dr).astype(np.float32)),
                "ks_rain": (("day", "py", "px"), f16(dp_(wb_rain.ks))),
                "etc_rain": (("day", "py", "px"), f16(dp_(wb_rain.etc_adj))),
                "dr_det": (("day", "py", "px"), dp_(wb_det.dr).astype(np.float32)),
                "ks_det": (("day", "py", "px"), f16(dp_(wb_det.ks))),
                "etc_det": (("day", "py", "px"), f16(dp_(wb_det.etc_adj))),
                "dp_det": (("day", "py", "px"), f16(dp_(wb_det.deep_percolation))),
                "irr_det": (("day", "py", "px"), f16(dp_(wb_det.irrigation))),
                "taw": (("day", "py", "px"), f16(dp_(wb_det.taw))),
                "irr_event": (("day", "py", "px"), dp_(events).astype(np.uint8)),
                "rezone_det": (("day", "py", "px"), f16(dp_(wb_det.rezone))),
                "ponded": (("day", "py", "px"), dp_(ponded).astype(np.uint8)),
            },
            coords={"day": days[kd]},
        )
        daily_site = xr.Dataset(
            {
                "et0": ("day", met["et0"].to_numpy()[kd]),
                "et0_open_meteo": ("day", om_et0.to_numpy()[kd]),
                "vpd": ("day", met["vpd"].to_numpy()[kd]),
                "precip": ("day", precip[kd]),
                "u2": ("day", u2[kd]),
                "rh_min": ("day", rh_min[kd]),
                "tmax": ("day", wx["temperature_2m_max"].reindex(days).to_numpy()[kd]),
                "tmin": ("day", wx["temperature_2m_min"].reindex(days).to_numpy()[kd]),
            },
            coords={"day": days[kd]},
        )
        fgroup = build_forecast_group(forecast, lat, elev, days[kd], cfg.lead_days)
        static = xr.Dataset(
            {
                "crop_map": (("season", "y", "x"), np.stack([crop_maps[s] for s in SEASONS]).astype(np.int8)),
                "chip_mask": (("y", "x"), chip.astype(np.uint8)),
            },
            coords={"season": [f"{k}-{y}" for k, y in SEASONS], "y": ys, "x": xs},
        )
        anchors_ds = xr.Dataset(coords={"t_anchor": anchors})
        share = {}
        for kind, yr in SEASONS:
            lab = crop_maps[(kind, yr)][chip]
            share[f"{kind}-{yr}"] = {CODE_NAMES[c]: round(float((lab == c).mean()), 4) for c in CODE_NAMES}
        season_mask = (days >= DATASET_START)[:, None] & np.ones((1, n_p), bool)
        irr_total = float(wb_det.irrigation[season_mask].sum())
        dp_total = float(wb_det.deep_percolation[season_mask].sum())
        summary = SiteSummary(
            site_id=sid,
            district=props["district"],
            province=props["province"],
            lon=lon,
            lat=lat,
            path=str((cfg.out_dir / "sites" / f"{sid}.nc").relative_to(PROJECT_ROOT)),
            n_optical=int(ko.sum()),
            n_sar=int(ks_.sum()),
            n_anchors=len(anchors),
            anchors_with_s1_target=round(float(has_s1), 4),
            anchors_with_s2_target=round(float(has_s2), 4),
            anchors_with_any_target=round(has_any, 4),
            crop_share=share,
            et0_check={k: round(v, 4) if isinstance(v, float) else v for k, v in et0_check.items()},
            soil=soil.to_dict(),
            kcb_crosscheck={k: round(v, 4) if isinstance(v, float) else v for k, v in kcb_check.items()},
            irrigation={
                "events_patch_days": int(events[days >= DATASET_START].sum()),
                "detected_irrigation_mm_per_patch": round(irr_total / n_p, 1),
                "deep_percolation_fraction": round(dp_total / irr_total, 4) if irr_total > 0 else None,
            },
            sar_reference={
                "calibration": [str(CALIBRATION_START.date()), str(CALIBRATION_END.date())],
                "n_reference_acquisitions": int(calib.sum()),
                "beta": cubes.beta_meta,
                "tracks": cubes.track_info,
            },
            seconds=round(time.perf_counter() - t_start, 1),
        )
        out = cfg.out_dir / "sites" / f"{sid}.nc"
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp.nc")
        meta = xr.Dataset(
            attrs={
                "schema_version": SCHEMA_VERSION,
                "site": json.dumps(props),
                "summary": json.dumps(asdict(summary), default=str),
                "attribution": "Contains modified Copernicus Sentinel data 2023-2026; Sentinel-1 RTC "
                "Microsoft Planetary Computer/Catalyst CC BY 4.0; weather Open-Meteo.com "
                "(CC BY 4.0, ECMWF IFS, C3S ERA5); SoilGrids (ISRIC, CC BY 4.0); "
                "ESA WorldCover 2021 (CC BY 4.0)",
            }
        )
        meta.to_netcdf(tmp, group="meta", mode="w", engine="h5netcdf")
        for name, ds in (
            ("optical", optical),
            ("sar", sar),
            ("daily_patch", daily_patch),
            ("daily_site", daily_site),
            ("forecast", fgroup),
            ("static", static),
            ("anchors", anchors_ds),
        ):
            enc = {v: {"zlib": True, "complevel": 4} for v in ds.data_vars}
            ds.to_netcdf(tmp, group=name, mode="a", engine="h5netcdf", encoding=enc)
        tmp.replace(out)
        summary.extras["file_mb"] = round(out.stat().st_size / 1e6, 1)
        log.info(
            "%s: %d anchors, ET0 r=%.3f, %.1f MB in %.0f s",
            sid,
            len(anchors),
            et0_check["r"],
            summary.extras["file_mb"],
            summary.seconds,
        )
        return summary

    # ------------------------------------------------------------------ all sites + manifest
    def build(self, sites_path: Path, only_cached: bool = True) -> dict[str, Any]:
        feats = json.loads(sites_path.read_text(encoding="utf-8"))["features"]
        df = pd.DataFrame([f["properties"] for f in feats])
        summaries: list[SiteSummary] = []
        failures: dict[str, str] = {}
        for feat in feats:
            pr = feat["properties"]
            sub = df[df["district"] == pr["district"]]
            try:
                try:
                    fc = self.district_forecast(pr["district"], float(sub["lat"].mean()), float(sub["lon"].mean()))
                except Exception as exc:  # weather API throttled: build now, attach forecasts later
                    log.warning(
                        "forecasts unavailable for %s (%s); writing a flagged NaN forecast group", pr["district"], exc
                    )
                    fc = None
                summaries.append(self.build_site(feat, fc))
            except Exception as exc:
                log.error("site %s failed: %s", pr["site_id"], exc)
                failures[pr["site_id"]] = f"{type(exc).__name__}: {exc}"
        return self.write_manifest(summaries, df, failures)

    def write_manifest(
        self, summaries: list[SiteSummary], sites: pd.DataFrame, failures: dict[str, str]
    ) -> dict[str, Any]:
        cfg = self.cfg
        built = sites[sites["site_id"].isin([s.site_id for s in summaries])]
        plan = plan_folds(built, cfg.test_districts, cfg.n_folds, cfg.seed)
        series = {}
        for s in summaries:
            with xr.open_dataset(PROJECT_ROOT / s.path, group="sar", engine="h5netcdf") as ds:
                ssm = ds["ssm"].astype("float32")
                t = pd.DatetimeIndex(ds["t_sar"].values)
                med = ssm.median(dim=("y", "x"), skipna=True).to_numpy()
            sr = pd.Series(med, index=t.normalize())
            series[s.site_id] = sr[~sr.index.duplicated()].loc[DATASET_START:]
        coords = built.set_index("site_id")[["lon", "lat"]]
        corr_raw = correlation_length_km(series, coords)
        corr = correlation_length_km(series, coords, remove_common=True)
        manifest = {
            "schema_version": SCHEMA_VERSION,
            "created_utc": pd.Timestamp.utcnow().isoformat(),
            "time_design": {
                "calibration": [str(CALIBRATION_START.date()), str(CALIBRATION_END.date())],
                "dataset": [str(DATASET_START.date()), str(DATASET_END.date())],
                "history_days": cfg.history_days,
                "lead_days": cfg.lead_days,
                "temporal_test_from": cfg.temporal_test_start,
                "anchor_information_cutoff": "end of local day t0",
            },
            "config": json.loads(json.dumps(asdict(cfg), default=str)),
            "folds": {
                "test_districts": list(plan.test_districts),
                "district_fold": plan.district_fold,
                "site_fold": plan.site_fold,
                "diagnostics": plan.diagnostics,
            },
            "spatial_autocorrelation": {
                "ssm_anomaly_correlation_length_km": corr.get("length_km"),
                "n_pairs": len(corr.get("pairs", [])),
                "pairs": corr.get("pairs", []),
                "raw_correlation_length_km": corr_raw.get("length_km"),
                "note": "SSM anomalies after removing the cross-site regional signal (shared seasonal and rain cycle); "
                "the raw length is dominated by that shared signal. A residual-like proxy (Roberts et al. 2017; "
                "Valavi et al. 2019); model-residual ranges follow in Phase 3",
            },
            "sites": [asdict(s) for s in summaries],
            "failures": failures,
        }
        cfg.out_dir.mkdir(parents=True, exist_ok=True)
        (cfg.out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, default=str), encoding="utf-8")
        return manifest


# =============================================================================== sample assembly + leakage audit
def assemble_sample(
    site_path: Path, anchor: pd.Timestamp, chip_yx: tuple[int, int], cfg: DatasetConfig | None = None
) -> dict[str, Any]:
    """Cut one training sample from a site cube; used by the leakage audit and the Phase 3 loader.

    Returns history sequences (t <= t0), forecast inputs (issued <= t0), physics state at t0, and
    targets (t0 < t <= t0 + lead) with their timestamps, so causality can be asserted.
    """
    cfg = cfg or DatasetConfig()
    t0 = pd.Timestamp(anchor).normalize()
    cutoff = t0 + pd.Timedelta(hours=23, minutes=59)
    h0 = t0 - pd.Timedelta(days=cfg.history_days)
    r0, c0 = chip_yx
    rs, cs = slice(r0, r0 + cfg.chip_px), slice(c0, c0 + cfg.chip_px)
    prs, pcs = (
        slice(r0 // cfg.patch_px, (r0 + cfg.chip_px) // cfg.patch_px),
        slice(c0 // cfg.patch_px, (c0 + cfg.chip_px) // cfg.patch_px),
    )
    with (
        xr.open_dataset(site_path, group="optical", engine="h5netcdf") as o,
        xr.open_dataset(site_path, group="sar", engine="h5netcdf") as s,
        xr.open_dataset(site_path, group="daily_patch", engine="h5netcdf") as dpch,
        xr.open_dataset(site_path, group="forecast", engine="h5netcdf") as fc,
    ):
        to, ts = pd.DatetimeIndex(o.t_opt.values), pd.DatetimeIndex(s.t_sar.values)
        ho = (to > h0) & (to <= cutoff)
        hs = (ts > h0) & (ts <= cutoff)
        fo = (to > cutoff) & (to <= cutoff + pd.Timedelta(days=cfg.lead_days))
        fs = (ts > cutoff) & (ts <= cutoff + pd.Timedelta(days=cfg.lead_days))
        sample = {
            "t0": t0,
            "hist_opt_times": to[ho],
            "hist_opt": o[["ndvi", "ndmi", "ndre", "msavi2", "ndmi_resid"]]
            .isel(t_opt=np.where(ho)[0], y=rs, x=cs)
            .load(),
            "hist_sar_times": ts[hs],
            "hist_sar": s[["vv_db", "vh_db", "ssm", "tau2"]].isel(t_sar=np.where(hs)[0], y=rs, x=cs).load(),
            "physics_t0": dpch[["dr_det", "ks_det", "kcb", "fc", "dr_rain", "ks_rain"]]
            .sel(day=t0)
            .isel(py=prs, px=pcs)
            .load(),
            "forecast_issue_dates": [t0 + pd.Timedelta(days=lead) - pd.Timedelta(days=lead) for lead in fc.lead.values],
            "forecast": fc.sel(day=[t0 + pd.Timedelta(days=int(lead)) for lead in fc.lead.values]).load(),
            "target_sar_times": ts[fs],
            "target_ssm": s["ssm"].isel(t_sar=np.where(fs)[0], y=rs, x=cs).load(),
            "target_opt_times": to[fo],
            "target_ndmi_resid": o["ndmi_resid"].isel(t_opt=np.where(fo)[0], y=rs, x=cs).load(),
            "target_ks_rain_t7": dpch["ks_rain"]
            .sel(day=t0 + pd.Timedelta(days=cfg.lead_days))
            .isel(py=prs, px=pcs)
            .load(),
        }
    return sample


def audit_sample(sample: dict[str, Any]) -> dict[str, bool]:
    """Causality checks for one assembled sample."""
    t0 = sample["t0"]
    cutoff = t0 + pd.Timedelta(hours=23, minutes=59)
    return {
        "history_optical_le_t0": bool((sample["hist_opt_times"] <= cutoff).all()),
        "history_sar_le_t0": bool((sample["hist_sar_times"] <= cutoff).all()),
        "forecasts_issued_le_t0": all(d <= t0 for d in sample["forecast_issue_dates"]),
        "targets_after_t0": bool(
            (sample["target_sar_times"] > cutoff).all() and (sample["target_opt_times"] > cutoff).all()
        ),
    }
