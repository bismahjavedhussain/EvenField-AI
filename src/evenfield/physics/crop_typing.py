"""Per-pixel, per-season crop typing from optical phenology and the SAR rice flood signature.

The rule-based labeller uses published Punjab/Sindh crop calendars (see docs/PROBLEM_AND_CLAIMS.md).
It labels each pixel for each season so the FAO-56 physics can use crop-specific parameters:

* Rabi: **wheat** is bare at sowing (Oct-Dec), dense canopy around heading (late Jan-Mar), and
  senescent at harvest (mid Apr-mid May, when observed). Spring **maize**: bare Jan-Mar, peak Apr-May.
* Calendars: cotton sown Apr-May in Punjab (AARI) and Mar-Jun in Sindh (API); basmati transplanted
  in the first half of July (TDAP); autumn maize sown 15 Jul-15 Aug and spring maize 21 Jan-28 Feb
  (Punjab Agriculture Dept); wheat sown 1-20 Nov (AARI).
* Kharif: **rice** shows a transplanting flood (Sentinel-1 VH below -19 dB in Jun-Aug; Punjab
  paddies -18 to -21 dB, Waleed et al. 2022), then a VH rise of at least 2.5 dB (Nguyen & Wagner 2017)
  and a canopy peak (Aug-Oct). Where a clear optical scene exists, the Xiao et al. (2005) optical flood
  signal (LSWI + 0.05 >= NDVI at low cover) is also required. **Cotton**: emerges May-early Jul, long season (>= 140 d),
  peak Aug-mid Oct. Autumn **maize**: emerges mid Jul-early Sep, short season (70-130 d), peak Sep-mid Nov.
* **Perennial** (sugarcane, orchards): green most of the year. Everything else is **other**.

These labels are retrospective (they use the whole season) and serve as a static crop attribute,
which a farmer would also supply at inference time. They are never used as prediction targets.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.signal import savgol_filter


def _nanreduce(fn, a: np.ndarray) -> np.ndarray:
    """Axis-0 NaN reduction where all-NaN columns (no observation in the window) yield NaN silently.

    NaN compares False against every threshold, so such patches stay unclassified by design.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return fn(a, axis=0)


CROP_CODES = {"other": 0, "wheat": 1, "cotton": 2, "rice": 3, "maize": 4, "perennial": 5}
CODE_NAMES = {v: k for k, v in CROP_CODES.items()}


@dataclass(frozen=True)
class CropTypingConfig:
    bare_ndvi: float = 0.35
    canopy_ndvi_wheat: float = 0.60
    canopy_ndvi_kharif: float = 0.55
    harvest_ndvi: float = 0.45
    emergence_ndvi: float = 0.30
    rice_flood_vh_db: float = -19.0  # Punjab flooding VH -18 to -21 dB (Waleed et al. 2022)
    rice_rise_db: float = 2.5  # VH rise after transplanting (Nguyen & Wagner 2017)
    perennial_ndvi: float = 0.45
    perennial_fraction: float = 0.75
    savgol_window_days: int = 31


def daily_ndvi(times: pd.DatetimeIndex, ndvi: np.ndarray, days: pd.DatetimeIndex, window: int = 31) -> np.ndarray:
    """Per-pixel daily NDVI: linear interpolation over valid observations, then Savitzky-Golay smoothing.

    ``ndvi`` is (T, ...) with NaN for invalid observations; returns (D, ...) float32.
    """
    t_obs = ((times - days[0]) / pd.Timedelta(days=1)).to_numpy()
    t_day = np.arange(len(days), dtype=float)
    flat = ndvi.reshape(ndvi.shape[0], -1)
    out = np.full((len(days), flat.shape[1]), np.nan, dtype=np.float32)
    for j in range(flat.shape[1]):
        ok = np.isfinite(flat[:, j])
        if ok.sum() >= 3:
            out[:, j] = np.interp(t_day, t_obs[ok], flat[ok, j])
    good = np.isfinite(out).all(axis=0)
    if good.any() and len(days) > window:
        out[:, good] = savgol_filter(out[:, good], window_length=window, polyorder=2, axis=0)
    return out.reshape((len(days), *ndvi.shape[1:]))


def _window(days: pd.DatetimeIndex, start: str, end: str) -> np.ndarray:
    return (days >= pd.Timestamp(start)) & (days <= pd.Timestamp(end))


def _first_crossing(series: np.ndarray, mask: np.ndarray, thr: float, days: pd.DatetimeIndex) -> np.ndarray:
    """Day index of the first day within ``mask`` where series exceeds ``thr`` (-1 if never)."""
    sub = np.where(mask[:, None], series, -np.inf)
    above = sub > thr
    idx = np.argmax(above, axis=0)
    idx[~above.any(axis=0)] = -1
    return idx


def classify_rabi(
    nd: np.ndarray, days: pd.DatetimeIndex, season_year: int, cfg: CropTypingConfig = CropTypingConfig()
) -> np.ndarray:
    """Rabi labels for the season sown in ``season_year`` (Oct ``y`` to May ``y+1``); ``nd`` is (D, N)."""
    y, y1 = season_year, season_year + 1
    lab = np.zeros(nd.shape[1], dtype=np.int8)
    sow = _window(days, f"{y}-10-20", f"{y}-12-20")
    peak = _window(days, f"{y1}-01-25", f"{y1}-03-31")
    harvest = _window(days, f"{y1}-04-15", f"{y1}-05-15")
    if sow.any() and peak.any():
        bare = _nanreduce(np.nanmin, nd[sow]) < cfg.bare_ndvi
        canopy = _nanreduce(np.nanmax, nd[peak]) > cfg.canopy_ndvi_wheat
        senesced = _nanreduce(np.nanmin, nd[harvest]) < cfg.harvest_ndvi if harvest.sum() >= 10 else np.ones_like(bare)
        lab[bare & canopy & senesced] = CROP_CODES["wheat"]
    s_sow = _window(days, f"{y1}-01-20", f"{y1}-03-10")
    s_peak = _window(days, f"{y1}-04-01", f"{y1}-05-31")
    if s_sow.any() and s_peak.sum() >= 20:
        spring = (_nanreduce(np.nanmin, nd[s_sow]) < cfg.bare_ndvi) & (
            _nanreduce(np.nanmax, nd[s_peak]) > cfg.canopy_ndvi_wheat
        )
        lab[(lab == 0) & spring] = CROP_CODES["maize"]
    return lab


def optical_flood_signal(
    ndvi_obs: np.ndarray, lswi_obs: np.ndarray, offset: float = 0.05, max_ndvi: float = 0.4
) -> np.ndarray:
    """Paddy flooding/transplanting signal LSWI + 0.05 >= vegetation index at low cover (Xiao et al. 2005, RSE 95:480).

    LSWI = (NIR - SWIR1)/(NIR + SWIR1) is the NDMI band combination. NDVI stands in for EVI, which is the
    stricter choice at low cover. Inputs are (T, N) with NaN for invalid observations; returns (T, N) bool.
    """
    ok = np.isfinite(ndvi_obs) & np.isfinite(lswi_obs)
    return ok & (lswi_obs + offset >= ndvi_obs) & (ndvi_obs < max_ndvi)


def classify_kharif(
    nd: np.ndarray,
    days: pd.DatetimeIndex,
    vh_db: np.ndarray,
    vh_times: pd.DatetimeIndex,
    season_year: int,
    cfg: CropTypingConfig = CropTypingConfig(),
    opt_times: pd.DatetimeIndex | None = None,
    ndvi_obs: np.ndarray | None = None,
    lswi_obs: np.ndarray | None = None,
) -> np.ndarray:
    """Kharif labels for ``season_year`` (Apr-Dec); ``vh_db`` is (T_sar, N) filtered VH in dB.

    Rice needs flood evidence. If a clear optical observation exists in the transplanting window
    (20 Jun-20 Aug), the Xiao optical flood signal must be present, because bare dry fallow soil also
    shows very low VH. Only without clear optical data (monsoon cloud) is the SAR rule used alone.
    """
    y = season_year
    n = nd.shape[1]
    lab = np.zeros(n, dtype=np.int8)
    year = _window(days, f"{y}-05-01", f"{y + 1}-04-30")
    if year.sum() > 300:
        green = (nd[year] > cfg.perennial_ndvi).mean(axis=0)
        lab[green >= cfg.perennial_fraction] = CROP_CODES["perennial"]
    flood_w = (vh_times >= pd.Timestamp(f"{y}-06-15")) & (vh_times <= pd.Timestamp(f"{y}-08-25"))
    peak_rice = _window(days, f"{y}-08-15", f"{y}-10-25")
    rise_w = (vh_times >= pd.Timestamp(f"{y}-07-15")) & (vh_times <= pd.Timestamp(f"{y}-10-15"))
    if flood_w.any() and peak_rice.any() and rise_w.any():
        vh_min = _nanreduce(np.nanmin, vh_db[flood_w])
        flooded = vh_min < cfg.rice_flood_vh_db
        rises = (_nanreduce(np.nanmax, vh_db[rise_w]) - vh_min) >= cfg.rice_rise_db  # rejects permanent water
        canopy = _nanreduce(np.nanmax, nd[peak_rice]) > cfg.canopy_ndvi_kharif
        flood_ok = np.ones(n, dtype=bool)
        if opt_times is not None and ndvi_obs is not None and lswi_obs is not None:
            ow = (opt_times >= pd.Timestamp(f"{y}-06-20")) & (opt_times <= pd.Timestamp(f"{y}-08-20"))
            if ow.any():
                has_clear = np.isfinite(ndvi_obs[ow]).any(axis=0)
                optical_flood = optical_flood_signal(ndvi_obs[ow], lswi_obs[ow]).any(axis=0)
                flood_ok = np.where(has_clear, optical_flood, True)
        lab[(lab == 0) & flooded & rises & canopy & flood_ok] = CROP_CODES["rice"]
    season = _window(days, f"{y}-04-15", f"{y}-12-15")
    emerge = _first_crossing(nd, season, cfg.emergence_ndvi, days)
    length = ((nd > cfg.emergence_ndvi) & season[:, None]).sum(axis=0)
    emerge_date = np.where(emerge >= 0, emerge, 0)
    em = days[emerge_date]
    cot_em = (emerge >= 0) & (em >= pd.Timestamp(f"{y}-04-10")) & (em <= pd.Timestamp(f"{y}-07-15"))
    cot_peak = _window(days, f"{y}-08-01", f"{y}-10-15")
    cotton = cot_em & (length >= 140) & (_nanreduce(np.nanmax, nd[cot_peak]) > cfg.canopy_ndvi_kharif)
    lab[(lab == 0) & cotton] = CROP_CODES["cotton"]
    mz_em = (emerge >= 0) & (em >= pd.Timestamp(f"{y}-07-20")) & (em <= pd.Timestamp(f"{y}-09-15"))
    mz_peak = _window(days, f"{y}-09-01", f"{y}-11-15")
    maize = mz_em & (length >= 70) & (length <= 130) & (_nanreduce(np.nanmax, nd[mz_peak]) > cfg.canopy_ndvi_wheat)
    lab[(lab == 0) & maize] = CROP_CODES["maize"]
    return lab


def season_of(day: pd.Timestamp) -> tuple[str, int]:
    """Season key for a date: Rabi runs Oct-Apr (labelled by sowing year), Kharif May-Sep."""
    if day.month >= 10:
        return "rabi", day.year
    if day.month <= 4:
        return "rabi", day.year - 1
    return "kharif", day.year
