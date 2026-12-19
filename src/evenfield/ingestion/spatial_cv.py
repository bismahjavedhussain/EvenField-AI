"""Spatial block cross-validation with district blocks, plus quantitative leakage diagnostics.

Random K-fold on spatially autocorrelated data inflates skill, because neighbouring samples are not
independent (Roberts et al. 2017, Ecography; Ploton et al. 2020, Nature Communications). The
remedies used here:

* **Strict geographic holdout:** whole districts are held out as the test set (one Punjab, one Sindh).
* **Spatial block CV:** the remaining districts are grouped into K geographically coherent folds
  (k-means on district centroids, then balanced with a Hungarian assignment), so validation blocks
  are contiguous regions and never interleave with training sites.
* **Diagnostics:** minimum train-to-test distance, compared with the e-folding length of the
  inter-site correlation of SAR soil-moisture anomalies. Block separation should exceed the range
  over which targets co-vary (block size >= autocorrelation range; Valavi et al. 2019, blockCV).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit, linear_sum_assignment
from sklearn.cluster import KMeans

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lon1: np.ndarray, lat1: np.ndarray, lon2: np.ndarray, lat2: np.ndarray) -> np.ndarray:
    lon1, lat1, lon2, lat2 = (np.radians(np.asarray(v, float)) for v in (lon1, lat1, lon2, lat2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))


@dataclass
class FoldPlan:
    test_districts: tuple[str, ...]
    district_fold: dict[str, int]  # -1 = test
    site_fold: dict[str, int]
    diagnostics: dict[str, Any] = field(default_factory=dict)

    def split(self, fold: int) -> tuple[list[str], list[str]]:
        """(train_sites, validation_sites) for a CV fold; test sites are never in either."""
        val = [s for s, f in self.site_fold.items() if f == fold]
        train = [s for s, f in self.site_fold.items() if f >= 0 and f != fold]
        return train, val

    @property
    def test_sites(self) -> list[str]:
        return [s for s, f in self.site_fold.items() if f == -1]


def plan_folds(
    sites: pd.DataFrame, test_districts: tuple[str, ...] = ("Hafizabad", "Sanghar"), n_folds: int = 4, seed: int = 0
) -> FoldPlan:
    """Assign districts to a test block and to K balanced, geographically coherent CV folds.

    ``sites`` needs columns site_id, district, lon, lat.
    """
    cent = sites.groupby("district")[["lon", "lat"]].mean()
    missing = [d for d in test_districts if d not in cent.index]
    if missing:
        raise ValueError(f"test districts not present: {missing}")
    pool = cent.drop(index=list(test_districts))
    lat0 = np.radians(pool["lat"].mean())
    xy = np.column_stack([pool["lon"] * np.cos(lat0) * 111.32, pool["lat"] * 110.57])
    km = KMeans(n_clusters=n_folds, n_init=20, random_state=seed).fit(xy)
    slots = int(np.ceil(len(pool) / n_folds))
    centers = np.repeat(km.cluster_centers_, slots, axis=0)
    cost = ((xy[:, None, :] - centers[None]) ** 2).sum(-1)
    rows, cols = linear_sum_assignment(cost)
    district_fold = {d: -1 for d in test_districts}
    for r, c in zip(rows, cols, strict=True):
        district_fold[pool.index[r]] = int(c // slots)
    site_fold = {row.site_id: district_fold[row.district] for row in sites.itertuples()}
    plan = FoldPlan(tuple(test_districts), district_fold, site_fold)
    plan.diagnostics = separation_diagnostics(plan, sites)
    return plan


def separation_diagnostics(plan: FoldPlan, sites: pd.DataFrame) -> dict[str, Any]:
    s = sites.set_index("site_id")

    def min_dist(a: list[str], b: list[str]) -> float:
        if not a or not b:
            return float("nan")
        d = haversine_km(
            s.loc[a, "lon"].to_numpy()[:, None],
            s.loc[a, "lat"].to_numpy()[:, None],
            s.loc[b, "lon"].to_numpy()[None, :],
            s.loc[b, "lat"].to_numpy()[None, :],
        )
        return float(d.min())

    train_all = [x for x, f in plan.site_fold.items() if f >= 0]
    folds = sorted({f for f in plan.site_fold.values() if f >= 0})
    per_fold = {}
    for f in folds:
        tr, va = plan.split(f)
        per_fold[str(f)] = {
            "validation_districts": sorted({s.loc[v, "district"] for v in va}),
            "n_val_sites": len(va),
            "min_train_val_km": round(min_dist(tr, va), 1),
        }
    return {
        "min_train_test_km": round(min_dist(train_all, plan.test_sites), 1),
        "folds": per_fold,
        "n_sites": {"train_cv": len(train_all), "test": len(plan.test_sites)},
        "no_site_in_two_blocks": len(set(plan.site_fold)) == len(plan.site_fold),
    }


def correlation_length_km(
    series: dict[str, pd.Series], coords: pd.DataFrame, min_overlap: int = 20, remove_common: bool = False
) -> dict[str, Any]:
    """Fit r(d) = exp(-d / L) to pairwise correlations of site-level anomaly series; returns L (km).

    ``series`` holds daily or acquisition-level site medians (anomalies are taken per site). With
    ``remove_common`` the cross-site mean at each date is subtracted first.
    """
    ids = [k for k in series if k in coords.index]
    if remove_common and ids:
        # Remove the regional signal shared by all sites (seasonal cycle, synoptic rain) so that the
        # remaining co-variation reflects local spatial dependence, a residual-like proxy.
        frame = pd.concat({k: series[k] for k in ids}, axis=1)
        frame = frame.sub(frame.mean(axis=1), axis=0)
        series = {k: frame[k].dropna() for k in ids}
    pairs = []
    for i, a in enumerate(ids):
        sa = series[a] - series[a].mean()
        for b in ids[i + 1 :]:
            sb = series[b] - series[b].mean()
            joined = pd.concat([sa, sb], axis=1, join="inner").dropna()
            if len(joined) < min_overlap:
                continue
            r = float(np.corrcoef(joined.iloc[:, 0], joined.iloc[:, 1])[0, 1])
            d = float(
                haversine_km(coords.loc[a, "lon"], coords.loc[a, "lat"], coords.loc[b, "lon"], coords.loc[b, "lat"])
            )
            pairs.append((d, r))
    if len(pairs) < 5:
        return {"length_km": float("nan"), "pairs": pairs}
    d, r = np.array(pairs).T
    try:
        (scale, length), _ = curve_fit(
            lambda x, a, length: a * np.exp(-x / length), d, r, p0=(0.8, 100.0), bounds=([0.0, 1.0], [1.0, 5000.0])
        )
    except RuntimeError:
        scale, length = float("nan"), float("nan")
    return {
        "length_km": float(length),
        "nugget_scale": float(scale),
        "pairs": [(round(a, 1), round(b, 3)) for a, b in pairs],
    }
