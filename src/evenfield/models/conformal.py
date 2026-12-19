"""Split-conformal calibration: Conformalized Quantile Regression and residual conformal intervals.

CQR (Romano, Patterson & Candès 2019) takes lower/upper quantile predictions q_lo, q_hi and, on a
calibration set disjoint from training, the conformity scores

    E_i = max(q_lo(X_i) - Y_i, Y_i - q_hi(X_i)).

With Q the ⌈(1 - α)(n₂ + 1)⌉-th smallest score of the n₂ calibration points, the interval
[q_lo - Q, q_hi + Q] has marginal coverage ≥ 1 - α under exchangeability.

Scores are computed per group (lead day x target). This is the group-balanced, or Mondrian,
construction (Vovk et al. 2005, ch. 4; Angelopoulos & Bates 2023, §4.1). Coverage then holds
within each lead, so the 7-day-ahead intervals are not borrowing calibration from easier 1-day
cases.

Exchangeability caveat: the calibration districts are geographically separate from training and
test, which mimics deployment in a new district. Samples within a district are still spatially and
temporally dependent, so the guarantee is approximate (Barber et al. 2023 bound the coverage gap).
Empirical test coverage is therefore always reported next to the nominal level.

``ResidualConformal`` is the classical absolute-residual split conformal interval ŷ ± Q. Baselines
without quantile outputs (persistence, FAO-56 rollout) get it, so every method is compared at the
same nominal coverage.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from evenfield.models.st_fusion_net import QUANTILES

# nominal central coverage -> (lower, upper) quantile indices into QUANTILES
LEVELS: dict[float, tuple[int, int]] = {0.50: (2, 4), 0.80: (1, 5), 0.90: (0, 6)}


def conformal_quantile(scores: np.ndarray, alpha: float) -> float:
    """⌈(1-α)(n+1)⌉-th smallest score; +inf when the calibration set is too small for the level."""
    s = np.sort(np.asarray(scores, dtype=np.float64)[np.isfinite(scores)])
    n = s.size
    k = int(np.ceil((1.0 - alpha) * (n + 1)))
    if n == 0 or k > n:
        return float("inf")
    return float(s[k - 1])


@dataclass
class CQRCalibrator:
    """Per-group CQR offsets for each nominal level in ``LEVELS``."""

    offsets: dict[float, dict[int, float]] = field(default_factory=dict)
    pooled: dict[float, float] = field(default_factory=dict)
    n_cal: dict[int, int] = field(default_factory=dict)

    def fit(self, q: np.ndarray, y: np.ndarray, group: np.ndarray) -> CQRCalibrator:
        """``q`` (n, 7) quantile predictions, ``y`` (n,) targets, ``group`` (n,) int group ids."""
        assert q.shape[1] == len(QUANTILES)
        for level, (lo, hi) in LEVELS.items():
            scores = np.maximum(q[:, lo] - y, y - q[:, hi])
            self.offsets[level] = {
                int(g): conformal_quantile(scores[group == g], 1.0 - level) for g in np.unique(group)
            }
            self.pooled[level] = conformal_quantile(scores, 1.0 - level)
        self.n_cal = {int(g): int((group == g).sum()) for g in np.unique(group)}
        return self

    def offset_for(self, group: np.ndarray, level: float) -> np.ndarray:
        """Group offset; a group absent from (or too small in) calibration falls back to the pooled one."""
        table = self.offsets[level]
        return np.array(
            [table[int(g)] if np.isfinite(table.get(int(g), np.inf)) else self.pooled[level] for g in group]
        )

    def interval(self, q: np.ndarray, group: np.ndarray, level: float) -> tuple[np.ndarray, np.ndarray]:
        lo, hi = LEVELS[level]
        off = self.offset_for(group, level)
        return q[:, lo] - off, q[:, hi] + off

    def to_json(self) -> dict:
        return {
            "offsets": {str(k): {str(g): v for g, v in d.items()} for k, d in self.offsets.items()},
            "pooled": {str(k): v for k, v in self.pooled.items()},
            "n_cal": {str(g): n for g, n in self.n_cal.items()},
        }


@dataclass
class ResidualConformal:
    """Absolute-residual split conformal intervals ŷ ± Q per group and level."""

    offsets: dict[float, dict[int, float]] = field(default_factory=dict)
    pooled: dict[float, float] = field(default_factory=dict)

    def fit(self, yhat: np.ndarray, y: np.ndarray, group: np.ndarray) -> ResidualConformal:
        r = np.abs(y - yhat)
        for level in LEVELS:
            self.offsets[level] = {int(g): conformal_quantile(r[group == g], 1.0 - level) for g in np.unique(group)}
            self.pooled[level] = conformal_quantile(r, 1.0 - level)
        return self

    def interval(self, yhat: np.ndarray, group: np.ndarray, level: float) -> tuple[np.ndarray, np.ndarray]:
        t = self.offsets[level]
        off = np.array([t[int(g)] if np.isfinite(t.get(int(g), np.inf)) else self.pooled[level] for g in group])
        return yhat - off, yhat + off


def interval_score(lo: np.ndarray, hi: np.ndarray, y: np.ndarray, level: float) -> np.ndarray:
    """Negatively oriented interval score (Gneiting & Raftery 2007, Eq. 43; after Winkler 1972)."""
    a = 1.0 - level
    return (hi - lo) + (2.0 / a) * np.maximum(lo - y, 0.0) + (2.0 / a) * np.maximum(y - hi, 0.0)


def coverage_report(lo: np.ndarray, hi: np.ndarray, y: np.ndarray, level: float) -> dict[str, float]:
    inside = (y >= lo) & (y <= hi)
    return {
        "nominal": level,
        "coverage": float(inside.mean()) if y.size else float("nan"),
        "width": float(np.mean(hi - lo)) if y.size else float("nan"),
        "interval_score": float(np.mean(interval_score(lo, hi, y, level))) if y.size else float("nan"),
        "n": int(y.size),
    }
