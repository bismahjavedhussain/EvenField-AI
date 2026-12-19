"""Stress events and their probabilities, computed from one joint sample set of root-zone depletion.

Input: ``dr`` with shape (M samples, L lead days, P patches) in mm, from :mod:`evenfield.uq.joint`; ``raw`` per
patch (P,), per lead and patch (L, P) or per sample (M, L, P), the readily available water that marks the stress line (FAO-56:
Ks < 1 once Dr > RAW); patch areas (P,), used as weights; and ``unit_of`` (P,), the irrigation unit of each
patch. RAW does not depend on the irrigation plan (see docs/v2/DECISIONS.md, D08), so adding water can only
lower depletion and the probabilities below can only fall.

Every probability is a plain frequency over the M samples, so the identities between them hold exactly:
* ``any_patch_stressed >= unit_average_stressed`` (an area-weighted average exceeds RAW only if some patch does);
* the expected ``share_of_field_stressed`` equals the area-weighted mean of the patch probabilities;
* the first-stress CDF never decreases with the lead day.

Names follow :mod:`evenfield.uq.names`; the snapshot and the API use the same names.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def _raw(raw: np.ndarray, shape: tuple[int, int, int]) -> np.ndarray:
    """RAW given per patch (P,), per lead and patch (L, P) or per sample, lead and patch (M, L, P),
    broadcast to the sample shape (M, L, P)."""
    r = np.asarray(raw, dtype=float)
    if r.ndim == 1:
        r = r[None, None, :]
    elif r.ndim == 2:
        r = r[None]
    return np.broadcast_to(r, shape)


def _weights(area: np.ndarray | None, n_patch: int) -> np.ndarray:
    a = np.ones(n_patch) if area is None else np.asarray(area, dtype=float)
    if a.shape != (n_patch,) or np.any(a <= 0):
        raise ValueError("areas must be positive, one per patch")
    return a


def patch_exceeds(dr: np.ndarray, raw: np.ndarray) -> np.ndarray:
    """(M, L, P) bool: patch depletion above its RAW."""
    dr = np.asarray(dr, dtype=float)
    return dr > _raw(raw, dr.shape)


def patch_stress_probability(dr: np.ndarray, raw: np.ndarray) -> np.ndarray:
    """(L, P): P(patch Dr > RAW)."""
    return patch_exceeds(dr, raw).mean(axis=0)


def unit_average_exceeds(
    dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray, area: np.ndarray | None = None
) -> np.ndarray:
    """(M, L, U) bool: the unit's area-weighted mean depletion above its area-weighted mean RAW.

    Equivalent to sum_p a_p (Dr_p - RAW_p) > 0 over the unit's patches.
    """
    dr = np.asarray(dr, dtype=float)
    n_patch = dr.shape[2]
    a = _weights(area, n_patch)
    unit_of = np.asarray(unit_of, dtype=int)
    n_unit = int(unit_of.max()) + 1
    excess = (dr - _raw(raw, dr.shape)) * a[None, None, :]  # (M, L, P)
    one_hot = np.zeros((n_patch, n_unit))
    one_hot[np.arange(n_patch), unit_of] = 1.0
    return excess @ one_hot > 0.0


def unit_average_stressed(
    dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray, area: np.ndarray | None = None
) -> np.ndarray:
    """(L, U): P(unit-average Dr > unit-average RAW)."""
    return unit_average_exceeds(dr, raw, unit_of, area).mean(axis=0)


def any_patch_exceeds(dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray) -> np.ndarray:
    """(M, L, U) bool: at least one patch of the unit above its RAW."""
    ex = patch_exceeds(dr, raw)
    unit_of = np.asarray(unit_of, dtype=int)
    n_unit = int(unit_of.max()) + 1
    return np.stack([ex[..., unit_of == u].any(axis=-1) for u in range(n_unit)], axis=-1)


def any_patch_stressed(dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray) -> np.ndarray:
    """(L, U): P(any patch of the unit has Dr > RAW)."""
    return any_patch_exceeds(dr, raw, unit_of).mean(axis=0)


def share_stressed_samples(dr: np.ndarray, raw: np.ndarray, area: np.ndarray | None = None) -> np.ndarray:
    """(M, L): area share of the field above RAW in each sample."""
    dr = np.asarray(dr, dtype=float)
    a = _weights(area, dr.shape[2])
    return patch_exceeds(dr, raw) @ a / a.sum()


def share_of_field_stressed(dr: np.ndarray, raw: np.ndarray, area: np.ndarray | None = None) -> np.ndarray:
    """(L,): expected area share of the field above RAW (equals the area-weighted mean patch probability)."""
    return share_stressed_samples(dr, raw, area).mean(axis=0)


def first_stress_lead(exceeds: np.ndarray) -> np.ndarray:
    """(M, U) first lead day (1-based) with the event true; L + 1 when it never happens within the horizon."""
    ex = np.asarray(exceeds, dtype=bool)  # (M, L, U)
    n_lead = ex.shape[1]
    hit = ex.any(axis=1)
    first = ex.argmax(axis=1) + 1
    return np.where(hit, first, n_lead + 1)


def days_until_first_stress(
    dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray, area: np.ndarray | None = None
) -> np.ndarray:
    """(L + 1, U) distribution of the first lead day on which the unit average exceeds RAW.

    Row t-1 (t = 1..L) is P(first stress on day t); the last row is P(no stress within the horizon).
    """
    first = first_stress_lead(unit_average_exceeds(dr, raw, unit_of, area))
    n_lead = np.asarray(dr).shape[1]
    n_unit = first.shape[1]
    out = np.zeros((n_lead + 1, n_unit))
    for t in range(1, n_lead + 2):
        out[t - 1] = (first == t).mean(axis=0)
    return out


def first_stress_cdf(dist: np.ndarray) -> np.ndarray:
    """(L, U) P(first stress on or before day t), from :func:`days_until_first_stress`."""
    return np.cumsum(np.asarray(dist)[:-1], axis=0)


def expected_stress_days(dr: np.ndarray, raw: np.ndarray, area: np.ndarray | None = None) -> float:
    """Field-equivalent stress-days over the horizon: E[sum over days of the stressed area share]."""
    return float(share_stressed_samples(dr, raw, area).sum(axis=1).mean())


@dataclass
class EventSummary:
    """All named probabilities for one farm, plan and sample set (arrays are plain lists in the snapshot)."""

    unit_average_stressed: np.ndarray  # (L, U)
    any_patch_stressed: np.ndarray  # (L, U)
    share_of_field_stressed: np.ndarray  # (L,)
    days_until_first_stress: np.ndarray  # (L + 1, U)
    expected_stress_days: float
    patch_stress_probability: np.ndarray  # (L, P)
    field_average_stressed: np.ndarray  # (L,)
    n_samples: int


def summarise(dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray, area: np.ndarray | None = None) -> EventSummary:
    dr = np.asarray(dr, dtype=float)
    whole = np.zeros(dr.shape[2], dtype=int)
    return EventSummary(
        unit_average_stressed=unit_average_stressed(dr, raw, unit_of, area),
        any_patch_stressed=any_patch_stressed(dr, raw, unit_of),
        share_of_field_stressed=share_of_field_stressed(dr, raw, area),
        days_until_first_stress=days_until_first_stress(dr, raw, unit_of, area),
        expected_stress_days=expected_stress_days(dr, raw, area),
        patch_stress_probability=patch_stress_probability(dr, raw),
        field_average_stressed=unit_average_stressed(dr, raw, whole, area)[:, 0],
        n_samples=int(dr.shape[0]),
    )
