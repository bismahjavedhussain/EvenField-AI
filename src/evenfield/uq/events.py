"""Stress events and their probabilities, computed from one joint sample set of root-zone depletion.

Input: ``dr`` with shape (M samples, L lead days, P patches) in mm, from :mod:`evenfield.uq.joint`; ``raw`` per
patch (P,), per lead and patch (L, P) or per sample (M, L, P), the readily available water that marks the stress line (FAO-56:
Ks < 1 once Dr > RAW); patch areas (P,), used as weights; and ``unit_of`` (P,), the irrigation unit of each
patch. RAW does not depend on the irrigation plan (see docs/v2/DECISIONS.md, D08), so adding water can only
lower depletion and the probabilities below can only fall.

Every probability is a plain frequency over the M samples, so the identities between them hold exactly:
* ``any_patch_stressed >= unit_average_stressed`` (an area-weighted average exceeds RAW only if some patch does);
* ``any_patch_stressed >= unit_stressed`` (a unit is flagged only if some of its patches exceed RAW), and
  ``unit_stressed`` falls as its area share threshold rises;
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


def unit_share_exceeding(
    dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray, area: np.ndarray | None = None
) -> np.ndarray:
    """(M, L, U): the share of each unit's area whose depletion is above its RAW."""
    dr = np.asarray(dr, dtype=float)
    n_patch = dr.shape[2]
    a = _weights(area, n_patch)
    unit_of = np.asarray(unit_of, dtype=int)
    n_unit = int(unit_of.max()) + 1
    one_hot = np.zeros((n_patch, n_unit))
    one_hot[np.arange(n_patch), unit_of] = 1.0
    unit_area = a @ one_hot  # (U,)
    return (patch_exceeds(dr, raw) * a[None, None, :]) @ one_hot / unit_area


def unit_flag_exceeds(
    dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray, theta: float, area: np.ndarray | None = None
) -> np.ndarray:
    """(M, L, U) bool: the unit is stressed, that is, at least ``theta`` of its area is above its RAW.

    The one definition of a stressed unit used by the season replay and the week accounting
    (docs/farms/DECISIONS.md, M02); ``theta`` is the assumption ``unit_stress_area_share``.
    """
    if not 0.0 < theta <= 1.0:
        raise ValueError("theta must be in (0, 1]")
    return unit_share_exceeding(dr, raw, unit_of, area) >= theta - 1e-12


def unit_stressed(
    dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray, theta: float, area: np.ndarray | None = None
) -> np.ndarray:
    """(L, U): P(at least ``theta`` of the unit's area is above its RAW)."""
    return unit_flag_exceeds(dr, raw, unit_of, theta, area).mean(axis=0)


def expected_unit_stress_days(
    dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray, theta: float, area: np.ndarray | None = None
) -> float:
    """Stress-days over the horizon: E[sum over days of the farm's area above its stress line, counted in units that
    are stressed (at least ``theta`` of their area above it)]. Zero on a day when no unit is stressed."""
    dr = np.asarray(dr, dtype=float)
    a = _weights(area, dr.shape[2])
    unit_of = np.asarray(unit_of, dtype=int)
    n_unit = int(unit_of.max()) + 1
    unit_area_share = np.array([a[unit_of == u].sum() for u in range(n_unit)]) / a.sum()
    share = unit_share_exceeding(dr, raw, unit_of, area)  # (M, L, U)
    flagged = share >= theta - 1e-12
    return float((share * flagged * unit_area_share).sum(axis=(1, 2)).mean())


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
    dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray, area: np.ndarray | None = None, theta: float | None = None
) -> np.ndarray:
    """(L + 1, U) distribution of the first lead day on which the unit is stressed: flagged at ``theta`` when given
    (the definition used everywhere since M02), otherwise its average depletion above its average RAW.

    Row t-1 (t = 1..L) is P(first stress on day t); the last row is P(no stress within the horizon).
    """
    ex = (
        unit_flag_exceeds(dr, raw, unit_of, theta, area)
        if theta is not None
        else unit_average_exceeds(dr, raw, unit_of, area)
    )
    first = first_stress_lead(ex)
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
    unit_stressed: np.ndarray  # (L, U), at least theta of the unit's area above its RAW
    any_patch_stressed: np.ndarray  # (L, U)
    share_of_field_stressed: np.ndarray  # (L,)
    days_until_first_stress: np.ndarray  # (L + 1, U)
    expected_stress_days: float  # unit-flag stress-days (M02)
    patch_stress_probability: np.ndarray  # (L, P)
    field_average_stressed: np.ndarray  # (L,)
    n_samples: int


def summarise(
    dr: np.ndarray, raw: np.ndarray, unit_of: np.ndarray, area: np.ndarray | None = None, theta: float = 0.10
) -> EventSummary:
    dr = np.asarray(dr, dtype=float)
    whole = np.zeros(dr.shape[2], dtype=int)
    return EventSummary(
        unit_average_stressed=unit_average_stressed(dr, raw, unit_of, area),
        unit_stressed=unit_stressed(dr, raw, unit_of, theta, area),
        any_patch_stressed=any_patch_stressed(dr, raw, unit_of),
        share_of_field_stressed=share_of_field_stressed(dr, raw, area),
        days_until_first_stress=days_until_first_stress(dr, raw, unit_of, area, theta),
        expected_stress_days=expected_unit_stress_days(dr, raw, unit_of, theta, area),
        patch_stress_probability=patch_stress_probability(dr, raw),
        field_average_stressed=unit_average_stressed(dr, raw, whole, area)[:, 0],
        n_samples=int(dr.shape[0]),
    )
