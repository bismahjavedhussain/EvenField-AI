"""Sentinel-1 C-band SAR physics for sub-field soil-moisture intelligence.

All filtering and averaging is done in linear power; conversion to dB comes last. The methods
and parameters below were verified against the cited sources (docs/PROBLEM_AND_CLAIMS.md):

* Multi-temporal speckle filter, J_i = (E[I_i]/M) * sum_j I_j / E[I_j]
  (Quegan & Yu 2001, IEEE TGRS 39(11):2373, doi:10.1109/36.964973).
* Lee MMSE filter, R = m + W (I - m), W = 1 - Cu^2 / CI^2, Cu^2 = 1/ENL
  (Lee 1980, doi:10.1109/TPAMI.1980.4766994). ENL = (mean/std)^2 over homogeneous areas.
* Water Cloud Model, sigma0 = A V cos(t) (1 - tau^2) + tau^2 sigma0_soil, tau^2 = exp(-2 B V / cos(t))
  (Attema & Ulaby 1978; NDVI-descriptor form and S1 VV priors A=0.0950, B=0.5513 from
  Baghdadi et al. 2017, doi:10.3390/rs9090969; valid for 18-40 deg incidence and NDVI < 0.8).
* Incidence normalisation to 40 deg, sigma0(40) = sigma0(t) - beta (t - 40), with beta estimated per
  pixel from multi-angle observations (Bauer-Marschallinger et al. 2019, doi:10.1109/TGRS.2018.2858004).
* Change-detection relative soil moisture from per-pixel dry/wet references (10th/90th percentiles)
  with a 1.2 dB sensitivity mask (Wagner et al. 1999; Bauer-Marschallinger et al. 2019).
* Dual-pol RVI = 4 VH / (VV + VH) (VV-VH form used by Nasirzadehdizaji et al. 2019; adapted from
  Kim & van Zyl's full-pol RVI); values can exceed 1, so it is never clipped.
* Irrigation-event candidates from VV increases of at least +1 dB without rain or regional wetting
  (decision rules of Bazzi et al. 2020, doi:10.3390/rs12091456).
"""

from __future__ import annotations

import warnings
from dataclasses import asdict, dataclass, field
from itertools import pairwise

import numpy as np
import pandas as pd
from scipy import ndimage

DB_FLOOR_LINEAR = 1e-6
S1_GRD_ENL = 4.4  # Sentinel-1 IW GRD-HR equivalent number of looks (ESA SentiWiki, S1 products)


# --------------------------------------------------------------------------- unit helpers
def to_db(linear: np.ndarray) -> np.ndarray:
    x = np.asarray(linear, dtype=np.float32)
    out = np.full(x.shape, np.nan, dtype=np.float32)
    ok = np.isfinite(x) & (x > 0)
    out[ok] = 10.0 * np.log10(np.maximum(x[ok], DB_FLOOR_LINEAR))
    return out


def from_db(db: np.ndarray) -> np.ndarray:
    return np.power(10.0, np.asarray(db, dtype=np.float32) / 10.0).astype(np.float32)


# --------------------------------------------------------------------------- NaN-aware windows
def nan_uniform_filter(img: np.ndarray, size: int) -> np.ndarray:
    """Local mean ignoring NaNs (normalized convolution). Works on 2-D or (T, Y, X) stacks."""
    arr = np.asarray(img, dtype=np.float64)
    valid = np.isfinite(arr)
    filled = np.where(valid, arr, 0.0)
    footprint = (size, size) if arr.ndim == 2 else (1, size, size)
    num = ndimage.uniform_filter(filled, size=footprint, mode="nearest")
    den = ndimage.uniform_filter(valid.astype(np.float64), size=footprint, mode="nearest")
    out = np.full(arr.shape, np.nan, dtype=np.float64)
    np.divide(num, den, out=out, where=den > 1e-9)
    return out.astype(np.float32)


def local_mean_var(img: np.ndarray, size: int) -> tuple[np.ndarray, np.ndarray]:
    mean = nan_uniform_filter(img, size).astype(np.float64)
    mean_sq = nan_uniform_filter(np.asarray(img, dtype=np.float64) ** 2, size).astype(np.float64)
    var = np.maximum(mean_sq - mean**2, 0.0)
    return mean.astype(np.float32), var.astype(np.float32)


# --------------------------------------------------------------------------- speckle filtering
def quegan_yu_filter(stack: np.ndarray, window: int = 7, reference: np.ndarray | None = None) -> np.ndarray:
    """Multi-temporal speckle filter for a single-geometry (single track) intensity stack.

    ``stack`` is (T, Y, X) linear intensity with NaN for missing data. Each output image keeps its
    own local mean E[I_i] and borrows texture from the temporal average of normalized intensities.
    It assumes spatial patterns are stable over time. With ``reference`` (boolean over T) the texture
    term is averaged over those dates only (e.g. a calibration year), so no future image enters any
    output: the causal, leakage-free variant used for training datasets.
    """
    data = np.asarray(stack, dtype=np.float32)
    if data.ndim != 3:
        raise ValueError("stack must be (T, Y, X)")
    local = nan_uniform_filter(data, window)
    ratio = np.full(data.shape, np.nan, dtype=np.float32)
    np.divide(data, local, out=ratio, where=np.isfinite(local) & (local > 0))
    use = ratio if reference is None else ratio[np.asarray(reference, dtype=bool)]
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mean_ratio = np.nanmean(use, axis=0)
    out = local * mean_ratio[None, :, :]
    out[~np.isfinite(data)] = np.nan
    return out.astype(np.float32)


def estimate_enl(img: np.ndarray, window: int = 7, quantile: float = 0.10, mask: np.ndarray | None = None) -> float:
    """Equivalent number of looks, (mean/std)^2, measured over the most homogeneous windows."""
    mean, var = local_mean_var(img, window)
    ok = np.isfinite(mean) & np.isfinite(var) & (mean > 0) & (var > 0)
    if mask is not None:
        ok &= mask
    if ok.sum() < 25:
        return float("nan")
    cv2 = var[ok] / mean[ok] ** 2
    thresh = np.quantile(cv2, quantile)
    homogeneous = cv2[cv2 <= thresh]
    return float(1.0 / np.median(homogeneous)) if homogeneous.size else float("nan")


def lee_filter(img: np.ndarray, window: int = 5, enl: float = S1_GRD_ENL) -> np.ndarray:
    """Adaptive Lee MMSE filter on linear intensity, with multiplicative speckle Cu^2 = 1/ENL."""
    x = np.asarray(img, dtype=np.float32)
    mean, var = local_mean_var(x, window)
    cu2 = 1.0 / max(float(enl), 1e-3)
    ci2 = np.full(x.shape, np.nan, dtype=np.float32)
    np.divide(var, mean**2, out=ci2, where=mean > 0)
    weight = np.clip(1.0 - cu2 / np.maximum(ci2, 1e-12), 0.0, 1.0)
    out = mean + weight * (x - mean)
    out[~np.isfinite(x)] = np.nan
    return out.astype(np.float32)


# --------------------------------------------------------------------------- geometry
def gamma0_to_sigma0(gamma0: np.ndarray, theta_deg: float | np.ndarray) -> np.ndarray:
    """sigma0 = gamma0 * cos(theta) on flat terrain (the terrain-flattening normalisation inverted)."""
    return (np.asarray(gamma0, dtype=np.float32) * np.cos(np.radians(theta_deg))).astype(np.float32)


def sigma0_to_gamma0(sigma0: np.ndarray, theta_deg: float | np.ndarray) -> np.ndarray:
    return (np.asarray(sigma0, dtype=np.float32) / np.cos(np.radians(theta_deg))).astype(np.float32)


# --------------------------------------------------------------------------- Water Cloud Model
@dataclass(frozen=True)
class WaterCloudParams:
    """Linear-unit WCM parameters with NDVI as the vegetation descriptor (V1 = V2 = NDVI)."""

    A: float = 0.0950
    B: float = 0.5513
    theta_min_deg: float = 18.0
    theta_max_deg: float = 40.0
    ndvi_max: float = 0.8
    source: str = "Baghdadi et al. 2017 (S1 VV, cereals; prior, not site-calibrated)"


BOUSBIH_2017_VV = WaterCloudParams(A=0.06, B=0.42, source="Bousbih et al. 2017 (S1 VV, cereals ~39-40 deg)")


@dataclass
class WaterCloudResult:
    sigma0_soil: np.ndarray  # linear, NaN where unrecoverable
    tau2: np.ndarray  # two-way canopy transmissivity = soil-visibility confidence in [0, 1]
    sigma0_veg: np.ndarray
    in_domain: np.ndarray  # inside the published validity domain of the parameters
    unrecoverable: np.ndarray  # canopy term explains >= 95% of the signal


def water_cloud_inversion(
    sigma0: np.ndarray,
    ndvi: np.ndarray,
    theta_deg: float | np.ndarray,
    params: WaterCloudParams = WaterCloudParams(),
) -> WaterCloudResult:
    """Remove canopy scattering and attenuation to estimate bare-soil backscatter."""
    s0 = np.asarray(sigma0, dtype=np.float32)
    v = np.clip(np.asarray(ndvi, dtype=np.float32), 0.0, 1.0)
    theta = np.asarray(theta_deg, dtype=np.float32)
    cos_t = np.cos(np.radians(theta))
    tau2 = np.exp(-2.0 * params.B * v / cos_t).astype(np.float32)
    veg = (params.A * v * cos_t * (1.0 - tau2)).astype(np.float32)
    soil_num = s0 - veg
    unrecoverable = ~(soil_num > 0.05 * s0)
    soil = np.full(s0.shape, np.nan, dtype=np.float32)
    ok = np.isfinite(soil_num) & ~unrecoverable & (tau2 > 1e-3)
    soil[ok] = soil_num[ok] / tau2[ok]
    in_domain = (theta >= params.theta_min_deg) & (theta <= params.theta_max_deg) & (v < params.ndvi_max)
    return WaterCloudResult(
        soil, tau2, veg, np.broadcast_to(in_domain, s0.shape).copy(), unrecoverable & np.isfinite(s0)
    )


# --------------------------------------------------------------------------- incidence normalisation
BETA_BOUNDS_DB_PER_DEG = (-0.35, 0.0)  # prior physical range for C-band backscatter slope over land
# Fallback slope when the tracks' incidence angles are too close to resolve beta (e.g. two tracks 0.5 deg apart):
# the Phase 1 pilot's measured field median (-0.1106 dB/deg, 3 tracks spanning 11.6 deg). With such a small span
# the choice barely matters: track-to-track offsets stay < 0.2 dB and the common shift to theta_ref cancels in
# change detection, whose dry/wet references are percentiles of the same normalised series.
BETA_PRIOR_DB_PER_DEG = -0.11


@dataclass
class IncidenceSlope:
    beta: np.ndarray  # dB / degree, per pixel (smoothed, bounded)
    field_median: float
    n_tracks: int
    theta_span_deg: float
    fallback_used: bool = False


def estimate_incidence_slope(
    track_mean_db: list[np.ndarray],
    track_theta_deg: list[float],
    smooth_px: int = 5,
    bounds: tuple[float, float] = BETA_BOUNDS_DB_PER_DEG,
    mask: np.ndarray | None = None,
    fallback_db_per_deg: float = BETA_PRIOR_DB_PER_DEG,
) -> IncidenceSlope:
    """Per-pixel OLS slope of temporal-mean backscatter (dB) against incidence across tracks.

    Tracks interleave within each 12-day cycle, so their temporal means sample the same seasons;
    their differences are then dominated by viewing geometry (the TU Wien multi-angle approach).
    """
    if len(track_mean_db) != len(track_theta_deg) or len(track_mean_db) < 2:
        raise ValueError("need temporal means for at least two tracks")
    m = np.stack([np.asarray(a, dtype=np.float64) for a in track_mean_db])
    th = np.asarray(track_theta_deg, dtype=np.float64)[:, None, None]
    valid = np.isfinite(m)
    count = valid.sum(axis=0)
    th_b = np.where(valid, th, np.nan)
    th_mean = np.nanmean(th_b, axis=0)
    m_mean = np.nanmean(np.where(valid, m, np.nan), axis=0)
    cov = np.nansum((th_b - th_mean) * (m - m_mean), axis=0)
    var = np.nansum((th_b - th_mean) ** 2, axis=0)
    beta = np.full(m.shape[1:], np.nan)
    ok = (count >= 2) & (var > 1.0)
    beta[ok] = cov[ok] / var[ok]
    beta = nan_uniform_filter(beta.astype(np.float32), smooth_px)
    beta = np.clip(beta, bounds[0], bounds[1]).astype(np.float32)
    sel = np.isfinite(beta) & (mask if mask is not None else True)
    field_median = float(np.nanmedian(beta[sel])) if np.any(sel) else float("nan")
    fallback = not np.isfinite(field_median)
    if fallback:  # incidence span too small to resolve the slope anywhere: use the prior slope
        field_median = fallback_db_per_deg
    beta = np.where(np.isfinite(beta), beta, field_median).astype(np.float32)
    return IncidenceSlope(
        beta, field_median, len(track_mean_db), float(np.ptp(np.asarray(track_theta_deg))), fallback_used=fallback
    )


def normalize_incidence(
    sigma_db: np.ndarray, theta_deg: float, beta: np.ndarray, theta_ref: float = 40.0
) -> np.ndarray:
    return (np.asarray(sigma_db, dtype=np.float32) - beta * (theta_deg - theta_ref)).astype(np.float32)


# --------------------------------------------------------------------------- change detection
@dataclass
class ChangeDetection:
    ssm: np.ndarray  # (T, Y, X) relative surface soil moisture in [0, 1]
    dry_db: np.ndarray
    wet_db: np.ndarray
    sensitivity_db: np.ndarray
    n_obs: np.ndarray
    sensitive: np.ndarray  # wet - dry >= threshold and enough observations


def change_detection_ssm(
    series_db: np.ndarray,
    p_dry: float = 10.0,
    p_wet: float = 90.0,
    min_sensitivity_db: float = 1.2,
    min_obs: int = 20,
    reference: np.ndarray | None = None,
) -> ChangeDetection:
    """Relative SSM = (sigma - dry) / (wet - dry), clipped to [0, 1], per pixel.

    With ``reference`` (boolean over T) the dry/wet references come from those dates only (a
    calibration period), so normalisation never uses information from the period being predicted.
    """
    s = np.asarray(series_db, dtype=np.float32)
    ref = s if reference is None else s[np.asarray(reference, dtype=bool)]
    n_obs = np.isfinite(ref).sum(axis=0)
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        dry = np.nanpercentile(ref, p_dry, axis=0).astype(np.float32)
        wet = np.nanpercentile(ref, p_wet, axis=0).astype(np.float32)
    sens = (wet - dry).astype(np.float32)
    sensitive = np.isfinite(sens) & (sens >= min_sensitivity_db) & (n_obs >= min_obs)
    ssm = np.full(s.shape, np.nan, dtype=np.float32)
    denom = np.where(sensitive, sens, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        ssm = np.clip((s - dry[None]) / denom[None], 0.0, 1.0).astype(np.float32)
    ssm[:, ~sensitive] = np.nan
    ssm[~np.isfinite(s)] = np.nan
    return ChangeDetection(ssm, dry, wet, sens, n_obs, sensitive)


# --------------------------------------------------------------------------- polarimetric ratios
def cross_pol_ratio_db(vv: np.ndarray, vh: np.ndarray) -> np.ndarray:
    vv32, vh32 = np.asarray(vv, dtype=np.float32), np.asarray(vh, dtype=np.float32)
    ratio = np.full(vv32.shape, np.nan, dtype=np.float32)
    np.divide(vh32, vv32, out=ratio, where=(vv32 > 0) & np.isfinite(vv32) & np.isfinite(vh32))
    return to_db(ratio)


def dual_pol_rvi(vv: np.ndarray, vh: np.ndarray) -> np.ndarray:
    vv32, vh32 = np.asarray(vv, dtype=np.float32), np.asarray(vh, dtype=np.float32)
    den = vv32 + vh32
    out = np.full(den.shape, np.nan, dtype=np.float32)
    np.divide(4.0 * vh32, den, out=out, where=(den > 0) & np.isfinite(den))
    return out


# --------------------------------------------------------------------------- irrigation intelligence
@dataclass
class WettingEvent:
    date: pd.Timestamp
    prev_date: pd.Timestamp
    track: int
    delta_vv_db: float
    regional_delta_db: float
    rain_mm_window: float
    confidence: float  # field-mean two-way transmissivity tau^2 at the event date
    status: str  # "candidate" | "rain" | "regional-wetting"
    tracks: list[int] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["date"] = self.date.strftime("%Y-%m-%d")
        d["prev_date"] = self.prev_date.strftime("%Y-%m-%d")
        return d


def detect_wetting_events(
    times: np.ndarray,
    tracks: np.ndarray,
    field_vv_db: np.ndarray,
    regional_vv_db: np.ndarray,
    rain_daily_mm: pd.Series,
    tau2_field: np.ndarray,
    delta_db: float = 1.0,
    regional_db: float = 1.0,
    rain_window_days: int = 3,
    rain_threshold_mm: float = 2.0,
    merge_days: int = 3,
) -> list[WettingEvent]:
    """Bazzi-style candidate wetting events between consecutive same-track acquisitions.

    An increase of field VV >= ``delta_db`` is a candidate. It is reclassified as ``rain`` if
    precipitation in the ``rain_window_days`` before the acquisition reaches ``rain_threshold_mm``,
    or as ``regional-wetting`` if the surrounding context brightened by >= ``regional_db`` as well.
    Candidates seen by several tracks within ``merge_days`` are merged.
    """
    t = pd.to_datetime(np.asarray(times))
    trk = np.asarray(tracks)
    rain = rain_daily_mm.copy()
    rain.index = pd.to_datetime(rain.index).normalize()
    raw: list[WettingEvent] = []
    for track in np.unique(trk):
        idx = np.where(trk == track)[0]
        idx = idx[np.argsort(t[idx])]
        for a, b in pairwise(idx):
            dv = float(field_vv_db[b] - field_vv_db[a])
            if not np.isfinite(dv) or dv < delta_db:
                continue
            dr = float(regional_vv_db[b] - regional_vv_db[a])
            day = t[b].normalize()
            window = rain.loc[day - pd.Timedelta(days=rain_window_days) : day]
            rain_mm = float(window.sum()) if len(window) else float("nan")
            if np.isfinite(rain_mm) and rain_mm >= rain_threshold_mm:
                status = "rain"
            elif np.isfinite(dr) and dr >= regional_db:
                status = "regional-wetting"
            else:
                status = "candidate"
            raw.append(
                WettingEvent(
                    date=t[b],
                    prev_date=t[a],
                    track=int(track),
                    delta_vv_db=dv,
                    regional_delta_db=dr,
                    rain_mm_window=rain_mm,
                    confidence=float(np.clip(tau2_field[b], 0.0, 1.0)) if np.isfinite(tau2_field[b]) else float("nan"),
                    status=status,
                    tracks=[int(track)],
                )
            )
    raw.sort(key=lambda e: e.date)
    merged: list[WettingEvent] = []
    for ev in raw:
        if merged and ev.status == merged[-1].status and (ev.date - merged[-1].date) <= pd.Timedelta(days=merge_days):
            keep = merged[-1]
            keep.tracks = sorted(set(keep.tracks) | {ev.track})
            if ev.delta_vv_db > keep.delta_vv_db:
                keep.delta_vv_db, keep.regional_delta_db = ev.delta_vv_db, ev.regional_delta_db
            continue
        merged.append(ev)
    return merged


def du_lq_analogue(response: np.ndarray) -> float:
    """Low-quarter mean / mean of a non-negative wetting response (DU_lq concept, Merriam & Keller 1978).

    An *analogue* of irrigation distribution uniformity on SAR wetting response, not infiltrated depth.
    """
    r = np.asarray(response, dtype=np.float64)
    r = np.clip(r[np.isfinite(r)], 0.0, None)
    if r.size < 8 or r.mean() <= 0:
        return float("nan")
    q25 = np.quantile(r, 0.25)
    low = r[r <= q25]
    return float(low.mean() / r.mean()) if low.size else float("nan")


def relative_wetting_map(responses: np.ndarray, weights: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Confidence-weighted mean of per-event wetting responses, each normalised by its field mean.

    1.0 means the pixel wets up like the field average; 0.5 means it receives half the response.
    """
    resp = np.clip(np.asarray(responses, dtype=np.float64), 0.0, None)
    w = np.asarray(weights, dtype=np.float64)
    acc = np.zeros(resp.shape[1:])
    wsum = np.zeros(resp.shape[1:])
    for e in range(resp.shape[0]):
        r = resp[e]
        field_mean = np.nanmean(r[mask]) if np.any(mask & np.isfinite(r)) else np.nan
        if not np.isfinite(field_mean) or field_mean <= 0 or not np.isfinite(w[e]) or w[e] <= 0:
            continue
        rel = r / field_mean
        ok = np.isfinite(rel)
        acc[ok] += w[e] * rel[ok]
        wsum[ok] += w[e]
    out = np.full(resp.shape[1:], np.nan, dtype=np.float32)
    np.divide(acc, wsum, out=out, where=wsum > 0, casting="unsafe")
    return out
