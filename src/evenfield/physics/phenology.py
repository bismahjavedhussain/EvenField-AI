"""Satellite crop phenology from irregular Sentinel-2 NDVI observations.

The field (or zone) NDVI curve is reconstructed on a daily grid with a Whittaker smoother
(penalised least squares on second differences). Observation weights handle uneven revisit gaps.
Upper-envelope reweighting is applied because residual haze and cloud bias NDVI low, never high.

Extracted metrics:
* green-up: first date the smoothed curve exceeds base + 20% of the seasonal amplitude
* peak: the seasonal maximum (for wheat, roughly heading to anthesis)
* post-peak decline rate (NDVI per day)
* stage at the analysis date
* growing degree-days since green-up, sum(max(0, (Tmax + Tmin)/2 - Tbase)) with Tbase = 0 C for
  wheat (the averaging method reviewed by McMaster & Wilhelm 1997, Agric. For. Meteorol. 87:291-300)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.sparse.linalg import spsolve


def whittaker_smooth(
    dates: pd.DatetimeIndex | np.ndarray,
    values: np.ndarray,
    lam: float = 300.0,
    upper_envelope_iters: int = 3,
    grid_start: pd.Timestamp | None = None,
    grid_end: pd.Timestamp | None = None,
) -> pd.Series:
    """Daily Whittaker-smoothed series from irregular observations.

    Solves (W + lam * D'D) z = W y, where W holds observation weights on the daily grid (0 for
    days without data) and D is the second-difference operator. With upper-envelope reweighting,
    observations below the current fit are down-weighted (cloud and haze contamination).
    """
    t = pd.to_datetime(np.asarray(dates))
    y = np.asarray(values, dtype=np.float64)
    ok = np.isfinite(y)
    t, y = t[ok], y[ok]
    if len(y) < 4:
        raise ValueError("need at least 4 valid observations to smooth a phenology curve")
    start = (grid_start or t.min()).normalize()
    end = (grid_end or t.max()).normalize()
    grid = pd.date_range(start, end, freq="D")
    n = len(grid)
    obs_idx = ((t.normalize() - start) / pd.Timedelta(days=1)).astype(int)
    inside = (obs_idx >= 0) & (obs_idx < n)
    obs_idx, y = obs_idx[inside], y[inside]
    # Average same-day duplicates.
    yy = np.zeros(n)
    ww = np.zeros(n)
    np.add.at(yy, obs_idx, y)
    np.add.at(ww, obs_idx, 1.0)
    has = ww > 0
    yy[has] /= ww[has]
    w = has.astype(np.float64)
    d = sparse.diags([1.0, -2.0, 1.0], [0, 1, 2], shape=(n - 2, n), format="csc")
    penalty = lam * (d.T @ d)
    z = np.zeros(n)
    for it in range(max(1, upper_envelope_iters + 1)):
        weights = sparse.diags(w, 0, format="csc")
        z = spsolve((weights + penalty).tocsc(), w * yy)
        if it == upper_envelope_iters:
            break
        resid = yy - z
        w = np.where(has, np.where(resid < 0, 0.5, 1.0), 0.0)
    return pd.Series(z, index=grid, name="ndvi_smooth")


@dataclass
class Phenology:
    green_up: pd.Timestamp | None
    peak: pd.Timestamp | None
    peak_ndvi: float
    base_ndvi: float
    amplitude: float
    decline_rate_per_day: float
    stage: str
    stage_detail: str
    days_since_green_up: float
    gdd_since_green_up: float
    peak_is_record_end: bool

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("green_up", "peak"):
            d[k] = d[k].strftime("%Y-%m-%d") if d[k] is not None else None
        return d


def growing_degree_days(tmax: pd.Series, tmin: pd.Series, base_c: float = 0.0) -> pd.Series:
    """Daily GDD with the averaging method: max(0, (Tmax + Tmin)/2 - Tbase)."""
    return ((tmax + tmin) / 2.0 - base_c).clip(lower=0.0)


def extract_phenology(
    smooth: pd.Series,
    target_date: pd.Timestamp,
    tmax: pd.Series | None = None,
    tmin: pd.Series | None = None,
    green_up_fraction: float = 0.2,
    peak_window_days: int = 10,
    gdd_base_c: float = 0.0,
    season_start: pd.Timestamp | None = None,
) -> Phenology:
    """Phenology of the season that contains ``target_date``, from a daily smoothed NDVI series."""
    target = pd.Timestamp(target_date).normalize()
    s = smooth.loc[:target] if season_start is None else smooth.loc[season_start:target]
    if len(s) < 10:
        raise ValueError("smoothed series too short before the target date")
    # Largest rise (trough -> later peak) in the window: robust to a still-green previous crop at the
    # start of the window (e.g. kharif cotton/rice in October before Rabi wheat).
    run_min = s.cummin()
    rise = s - run_min
    peak_date = rise.idxmax()
    peak_val = float(s.loc[peak_date])
    pre = s.loc[:peak_date]
    base_val = float(pre.min())
    base_date = pre.idxmin()
    amplitude = peak_val - base_val
    green_up = None
    if amplitude > 0.1:
        thr = base_val + green_up_fraction * amplitude
        rising = s.loc[base_date:peak_date]
        above = rising[rising >= thr]
        green_up = above.index[0] if len(above) else None
    record_end = s.index[-1]
    peak_is_end = (record_end - peak_date) <= pd.Timedelta(days=2)
    post = smooth.loc[peak_date:target]
    decline = float("nan")
    if len(post) > 7:
        span = min(15, len(post) - 1)
        decline = float((post.iloc[span] - post.iloc[0]) / span)
    slope_now = float(s.iloc[-1] - s.iloc[-6]) / 5.0 if len(s) > 6 else float("nan")
    days_from_peak = (target - peak_date).days
    if amplitude < 0.15:
        stage, detail = "low-vigour / fallow", "seasonal NDVI amplitude < 0.15"
    elif peak_is_end and slope_now > 0.002:
        stage, detail = "vegetative (rising canopy)", "NDVI still rising at the analysis date"
    elif abs(days_from_peak) <= peak_window_days:
        stage, detail = "peak canopy (heading-anthesis)", f"{days_from_peak:+d} d from NDVI peak"
    elif days_from_peak > peak_window_days:
        stage, detail = "grain fill / senescence", f"{days_from_peak} d after NDVI peak"
    else:
        stage, detail = "vegetative (tillering-booting)", f"{-days_from_peak} d before NDVI peak"
    gdd = float("nan")
    days_since = float("nan")
    if green_up is not None:
        days_since = float((target - green_up).days)
        if tmax is not None and tmin is not None:
            daily = growing_degree_days(tmax, tmin, gdd_base_c)
            daily.index = pd.to_datetime(daily.index).normalize()
            gdd = float(daily.loc[green_up:target].sum())
    return Phenology(
        green_up=green_up,
        peak=peak_date,
        peak_ndvi=peak_val,
        base_ndvi=base_val,
        amplitude=amplitude,
        decline_rate_per_day=decline,
        stage=stage,
        stage_detail=detail,
        days_since_green_up=days_since,
        gdd_since_green_up=gdd,
        peak_is_record_end=bool(peak_is_end),
    )
