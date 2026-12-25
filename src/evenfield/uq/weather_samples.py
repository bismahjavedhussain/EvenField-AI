"""Weather samples for one issue date, from past as-issued forecasts and the weather that followed them.

**The library.** It is built from the Phase 3 site tensors of the training districts:
* ``forecast[valid day, lead - 1, var]`` is the ECMWF IFS forecast issued ``lead`` days earlier
  (Open-Meteo Previous Runs);
* ``weather[valid day, var]`` is what happened (Open-Meteo archive).

For issue day t0 the trajectory is F[L] = forecast[t0 + L, L - 1] and A[L] = weather[t0 + L], for L = 1..7.

**Sampling a new forecast F\\*.** Every step uses only trajectories fully verified before the issue day
(t0_lib + 7 < t0) and within +/- 45 days of its day of year; the window widens if too few qualify.
1. **ET0: whole-trajectory analogs.** The ``k`` past trajectories with the closest forecast (ET0 shape and
   square-root rain) supply whole 7-day error trajectories, added to F\\*'s ET0 and clipped at zero. That
   keeps the day-to-day correlation of ET0 errors.
2. **Rain: binned by forecast size, then shuffled.**
   - Additive rain errors break down when the analogs had their rain on a different day: a dry analog can
     never remove forecast rain. Instead, each lead draws what actually fell after past forecasts of a
     similar amount, in the same forecast-size bin, at that lead or a neighbouring one. In the training
     districts, forecasts of at least 5 mm verified with at least 1 mm of rain on the same day only
     70-81 % of the time, at about 70 % of the forecast amount.
   - The draws are then reordered lead by lead to follow the rank order of the actual rain in the same
     whole trajectories chosen in step 1. This is the Schaake shuffle (Clark et al. 2004,
     J. Hydrometeorol. 5:243). Each sample therefore inherits a real trajectory's day-to-day pattern and
     its rain-ET0 pairing, while its amounts are matched to the forecast's size.

A farm of about 44 acres lies inside one forecast grid cell, so one weather sample applies to every patch.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from evenfield.core.config import PROJECT_ROOT
from evenfield.models.tensor_store import EPOCH, FC, WC

LEADS = 7
RAIN_FC_BINS_MM = (0.2, 1.0, 5.0, 15.0)  # forecast amount on one day: none | trace | light | moderate | heavy
TENSOR_DIR = PROJECT_ROOT / "data" / "phase3" / "tensors"
MANIFEST = PROJECT_ROOT / "data" / "phase2" / "manifest.json"


def training_sites(manifest: Path = MANIFEST, folds: tuple[int, ...] = (0, 2, 3)) -> list[tuple[str, str]]:
    """(site_id, district) of the training folds; the calibration fold (1) and test districts (-1) are excluded."""
    m = json.loads(Path(manifest).read_text(encoding="utf-8"))
    fold = m["folds"]["site_fold"]
    return [(s["site_id"], s["district"]) for s in m["sites"] if fold.get(s["site_id"]) in folds]


@dataclass
class ErrorLibrary:
    """Past trajectories: issue day, district, forecast (N, L, 2: et0, rain) and actual - forecast."""

    issue_day: np.ndarray
    district: np.ndarray
    forecast: np.ndarray
    error: np.ndarray

    @property
    def actual(self) -> np.ndarray:
        return np.maximum(self.forecast + self.error, 0.0)

    @property
    def doy(self) -> np.ndarray:
        return (pd.to_datetime(EPOCH) + pd.to_timedelta(self.issue_day, unit="D")).dayofyear.to_numpy()


def trajectories(npz: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(issue days, forecasts, actuals) of every complete 7-day trajectory in one site's tensors."""
    z = np.load(npz)
    day_t, fc, wx = z["day_t"].astype(int), z["forecast"], z["weather"]
    f_idx = [FC["et0_fc"], FC["precip_fc"]]
    a_idx = [WC["et0"], WC["precip"]]
    days, fs, acts = [], [], []
    for i in range(len(day_t) - LEADS):
        rows = np.arange(i + 1, i + LEADS + 1)
        if not np.all(np.diff(day_t[[i, *rows]]) == 1):  # contiguous daily rows only
            continue
        f = fc[rows, np.arange(LEADS)][:, f_idx]
        a = wx[rows][:, a_idx]
        if np.isfinite(f).all() and np.isfinite(a).all():
            days.append(day_t[i])
            fs.append(f)
            acts.append(a)
    return np.array(days), np.array(fs, dtype=float), np.array(acts, dtype=float)


def build_library(sites: list[tuple[str, str]] | None = None, tensor_dir: Path = TENSOR_DIR) -> ErrorLibrary:
    """One trajectory set per training district. The district's sites share one forecast, and the first site's
    archive weather stands for the district, so the same weather is not counted three times."""
    sites = training_sites() if sites is None else sites
    seen: set[str] = set()
    parts = []
    for sid, district in sites:
        path = Path(tensor_dir) / f"{sid}.npz"
        if district in seen or not path.exists():
            continue
        days, f, a = trajectories(path)
        parts.append((days, np.full(len(days), district), f, a - f))
        seen.add(district)
    if not parts:
        raise FileNotFoundError(f"no training-site tensors in {tensor_dir}")
    return ErrorLibrary(*(np.concatenate([p[i] for p in parts]) for i in range(4)))


def rain_bin(mm: np.ndarray | float) -> np.ndarray:
    return np.digitize(np.asarray(mm, dtype=float), RAIN_FC_BINS_MM)


def schaake_order(values: np.ndarray, template: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Reorder ``values`` (n,) to follow the rank order of ``template`` (n,); ties broken at random."""
    order = np.lexsort((rng.random(len(template)), template))  # ascending template, random among ties
    out = np.empty_like(values)
    out[order] = np.sort(values)
    return out


@dataclass
class WeatherSampler:
    library: ErrorLibrary
    doy_window: int = 45
    min_pool: int = 150
    k: int = 40
    min_pairs: int = 25

    def __post_init__(self) -> None:
        self._doy = self.library.doy
        self._et0_sd = float(np.std(self.library.forecast[..., 0])) or 1.0
        self._actual = self.library.actual

    def pool(self, issue_day: int) -> tuple[np.ndarray, int]:
        """Causal library indices within the seasonal window, widened until ``min_pool`` qualify."""
        causal = self.library.issue_day + LEADS < issue_day
        target = (EPOCH + pd.Timedelta(days=int(issue_day))).dayofyear
        gap = np.abs(self._doy - target)
        gap = np.minimum(gap, 366 - gap)
        for window in (self.doy_window, 60, 90, 120, 183):
            idx = np.where(causal & (gap <= window))[0]
            if len(idx) >= self.min_pool:
                return idx, window
        return np.where(causal)[0], 183

    def _analogs(self, idx: np.ndarray, forecast: np.ndarray) -> np.ndarray:
        lib = self.library.forecast[idx]
        d_rain = np.abs(np.sqrt(lib[..., 1]) - np.sqrt(np.maximum(forecast[None, :, 1], 0.0))).sum(axis=1)
        d_et0 = np.abs(lib[..., 0] - forecast[None, :, 0]).sum(axis=1) / self._et0_sd
        return idx[np.argsort(d_rain + d_et0, kind="stable")[: min(self.k, len(idx))]]

    def _rain_pairs(self, idx: np.ndarray, lead: int, amount: float) -> np.ndarray:
        """Actual rain after forecasts in the same size bin, at this lead or a neighbouring one."""
        b = rain_bin(amount)
        for spread in (1, 2, LEADS):
            leads = [lead + d for d in range(-spread, spread + 1) if 0 <= lead + d < LEADS]
            f = self.library.forecast[idx][:, leads, 1].ravel()
            a = self._actual[idx][:, leads, 1].ravel()
            sel = rain_bin(f) == b
            if sel.sum() >= self.min_pairs:
                return a[sel]
        return self._actual[idx][:, lead, 1]

    def sample(self, issue_day: int, forecast: np.ndarray, n: int, rng: np.random.Generator) -> tuple[np.ndarray, dict]:
        """(n, L, 2) weather samples (ET0, rain in mm/day) for a forecast (L, 2) issued on ``issue_day``."""
        forecast = np.asarray(forecast, dtype=float)
        idx, window = self.pool(issue_day)
        if len(idx) < self.min_pairs:
            raise ValueError(f"only {len(idx)} verified forecast trajectories before day {issue_day}")
        analogs = self._analogs(idx, forecast)
        pick = rng.choice(analogs, size=n, replace=True)
        out = np.empty((n, LEADS, 2))
        out[..., 0] = np.maximum(forecast[None, :, 0] + self.library.error[pick][..., 0], 0.0)
        template = self._actual[pick][..., 1]
        for lead in range(LEADS):
            pairs = self._rain_pairs(idx, lead, forecast[lead, 1])
            draws = rng.choice(pairs, size=n, replace=True)
            out[:, lead, 1] = schaake_order(draws, template[:, lead], rng)
        info = {"doy_window": window, "pool": len(idx), "analogs": len(analogs)}
        return out, info | {"library_size": len(self.library.issue_day)}
