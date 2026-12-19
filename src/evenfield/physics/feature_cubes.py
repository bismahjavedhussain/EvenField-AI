"""Reusable per-date feature cubes: the SAR soil-moisture chain, shared by diagnosis and dataset building.

The same physics runs in two modes:

* **Diagnostic (Phase 1):** ``reference=None, causal=False``. Uses the full record: two-sided NDVI
  interpolation, Quegan texture over all dates, change-detection references over all dates. Best
  for describing a past or present field state.
* **Leakage-free (Phase 2 datasets):** ``reference=<calibration-period mask>, causal=True``. NDVI is
  as-of (the last observation carried forward). Quegan texture, incidence slope beta and dry/wet
  references come only from the calibration period. No future observation influences any feature
  at time t.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np
import pandas as pd
import xarray as xr

from evenfield.physics.sar_physics import (
    ChangeDetection,
    WaterCloudParams,
    change_detection_ssm,
    estimate_enl,
    estimate_incidence_slope,
    gamma0_to_sigma0,
    lee_filter,
    normalize_incidence,
    quegan_yu_filter,
    to_db,
    water_cloud_inversion,
)


class SARChainConfig(Protocol):
    quegan_window: int
    lee_window: int
    wcm: WaterCloudParams
    theta_ref_deg: float
    cd_p_dry: float
    cd_p_wet: float
    cd_min_sensitivity_db: float
    cd_min_obs: int


def per_pixel_interp(t_obs: np.ndarray, cube: np.ndarray, t_query: np.ndarray, causal: bool = False) -> np.ndarray:
    """Per-pixel temporal interpolation over each pixel's valid observations.

    ``causal=False``: linear interpolation, holding the nearest value beyond the record ends.
    ``causal=True``: as-of value (last valid observation at or before each query time); NaN before
    the first observation.
    """
    out = np.full((len(t_query), *cube.shape[1:]), np.nan, dtype=np.float32)
    flat = cube.reshape(cube.shape[0], -1)
    res = out.reshape(len(t_query), -1)
    for j in range(flat.shape[1]):
        ok = np.isfinite(flat[:, j])
        if not ok.any():
            continue
        to, vo = t_obs[ok], flat[ok, j]
        if causal:
            idx = np.searchsorted(to, t_query, side="right") - 1
            good = idx >= 0
            res[good, j] = vo[idx[good]]
        elif ok.sum() >= 2:
            res[:, j] = np.interp(t_query, to, vo)
        else:
            res[:, j] = vo[0]
    return out


@dataclass
class SARFeatureCubes:
    times: pd.DatetimeIndex
    tracks: np.ndarray
    theta: np.ndarray  # per acquisition (deg)
    vv_f: np.ndarray  # filtered gamma0 VV, linear
    vh_f: np.ndarray  # filtered gamma0 VH, linear
    vv_db_sigma: np.ndarray  # filtered sigma0 VV in dB (Bazzi-rule input)
    soil_db: np.ndarray  # WCM soil sigma0 (dB) at the track's own incidence
    soil40: np.ndarray  # soil sigma0 normalised to theta_ref (dB)
    ssm: np.ndarray  # relative SSM in [0, 1]
    tau2: np.ndarray  # two-way canopy transmissivity
    in_domain: np.ndarray
    ndvi_at_sar: np.ndarray
    beta: np.ndarray
    beta_meta: dict[str, Any]
    cd: ChangeDetection
    track_info: dict[str, Any] = field(default_factory=dict)
    reference: np.ndarray | None = None


def sar_feature_cubes(
    sar: xr.Dataset,
    times_o: pd.DatetimeIndex,
    ndvi_cube: np.ndarray,
    interior: np.ndarray,
    context: np.ndarray,
    origin: pd.Timestamp,
    cfg: SARChainConfig,
    reference: np.ndarray | None = None,
    causal: bool = False,
) -> SARFeatureCubes:
    """Per-track filtering, then WCM, incidence normalisation, merge and change detection."""
    times_s = pd.DatetimeIndex(sar.time.values)
    tracks = sar["track"].values.astype(int)
    theta = sar["incidence_deg"].values.astype(float)
    vv = sar["vv"].values.astype(np.float32)
    vh = sar["vh"].values.astype(np.float32)
    n_t = len(times_s)
    ref = None if reference is None else np.asarray(reference, dtype=bool)
    t_obs = ((times_o - origin) / pd.Timedelta(days=1)).to_numpy()
    t_q = ((times_s - origin) / pd.Timedelta(days=1)).to_numpy()
    ndvi_s = per_pixel_interp(t_obs, ndvi_cube, t_q, causal=causal)
    vv_f = np.full_like(vv, np.nan)
    vh_f = np.full_like(vh, np.nan)
    soil_db = np.full_like(vv, np.nan)
    tau2 = np.full_like(vv, np.nan)
    in_dom = np.zeros(vv.shape, dtype=bool)
    track_info: dict[str, Any] = {}
    track_mean_db: dict[int, np.ndarray] = {}
    for trk in np.unique(tracks):
        sel = np.where(tracks == trk)[0]
        ref_t = None if ref is None else ref[sel]
        if ref_t is not None and ref_t.sum() < 5:
            ref_t = None  # too few calibration images on this track: fall back to all its dates
        q_vv = quegan_yu_filter(vv[sel], cfg.quegan_window, reference=ref_t)
        q_vh = quegan_yu_filter(vh[sel], cfg.quegan_window, reference=ref_t)
        samples = [estimate_enl(q_vv[i], mask=interior | context) for i in range(0, len(sel), max(1, len(sel) // 8))]
        enl = float(np.nanmedian(samples)) if np.isfinite(samples).any() else 4.4
        enl = float(np.clip(enl, 4.4, 4.4 * len(sel)))
        for j, i in enumerate(sel):
            vv_f[i] = lee_filter(q_vv[j], cfg.lee_window, enl)
            vh_f[i] = lee_filter(q_vh[j], cfg.lee_window, enl)
        th = float(theta[sel][0])
        wcm = water_cloud_inversion(gamma0_to_sigma0(vv_f[sel], th), ndvi_s[sel], th, cfg.wcm)
        soil_db[sel] = to_db(wcm.sigma0_soil)
        tau2[sel] = wcm.tau2
        in_dom[sel] = wcm.in_domain
        mean_sel = sel if ref_t is None else sel[ref_t]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            track_mean_db[int(trk)] = np.nanmean(soil_db[mean_sel], axis=0)
        unrec = np.mean(~np.isfinite(soil_db[sel][:, interior]) & np.isfinite(vv[sel][:, interior]))
        track_info[str(int(trk))] = {
            "incidence_deg": round(th, 2),
            "n": len(sel),
            "n_reference": len(mean_sel),
            "enl_after_temporal_filter": round(enl, 1),
            "wcm_in_domain": bool(cfg.wcm.theta_min_deg <= th <= cfg.wcm.theta_max_deg),
            "wcm_unrecoverable_fraction": round(float(unrec), 4) if np.isfinite(unrec) else None,
        }
    uniq = sorted(track_mean_db)
    if len(uniq) >= 2:
        slope = estimate_incidence_slope(
            [track_mean_db[t] for t in uniq], [float(theta[tracks == t][0]) for t in uniq], mask=interior
        )
        beta = slope.beta
        beta_meta = {
            "field_median_db_per_deg": round(slope.field_median, 4) if np.isfinite(slope.field_median) else None,
            "theta_span_deg": round(slope.theta_span_deg, 2),
            "fallback_prior_used": slope.fallback_used,
            "method": "per-pixel OLS of temporal-mean soil backscatter vs incidence across tracks (smoothed, bounded); "
            "prior slope where the incidence span cannot resolve it",
            "estimated_on": "calibration period" if ref is not None else "full record",
        }
    else:
        beta = np.zeros(vv.shape[1:], dtype=np.float32)
        beta_meta = {"field_median_db_per_deg": None, "method": "single track: no normalisation needed"}
    soil40 = np.stack([normalize_incidence(soil_db[i], float(theta[i]), beta, cfg.theta_ref_deg) for i in range(n_t)])
    cd = change_detection_ssm(
        soil40, cfg.cd_p_dry, cfg.cd_p_wet, cfg.cd_min_sensitivity_db, cfg.cd_min_obs, reference=ref
    )
    vv_db_sigma = to_db(gamma0_to_sigma0(vv_f, theta[:, None, None]))
    return SARFeatureCubes(
        times=times_s,
        tracks=tracks,
        theta=theta,
        vv_f=vv_f,
        vh_f=vh_f,
        vv_db_sigma=vv_db_sigma,
        soil_db=soil_db,
        soil40=soil40,
        ssm=cd.ssm,
        tau2=tau2,
        in_domain=in_dom,
        ndvi_at_sar=ndvi_s,
        beta=beta,
        beta_meta=beta_meta,
        cd=cd,
        track_info=track_info,
        reference=ref,
    )


def ndmi_residual(ndmi: np.ndarray, msavi: np.ndarray, mask: np.ndarray, min_px: int = 50) -> np.ndarray:
    """NDMI minus its OLS prediction from MSAVI2 over ``mask`` pixels: canopy water beyond biomass."""
    sel = mask & np.isfinite(ndmi) & np.isfinite(msavi)
    out = np.full(ndmi.shape, np.nan, dtype=np.float32)
    if sel.sum() < min_px:
        return out
    b, a = np.polyfit(msavi[sel].astype(np.float64), ndmi[sel].astype(np.float64), 1)
    ok = np.isfinite(ndmi) & np.isfinite(msavi)
    out[ok] = (ndmi[ok] - (a + b * msavi[ok])).astype(np.float32)
    return out
