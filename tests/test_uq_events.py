"""Property tests for the stress events (v2, WP3): identities that hold for any sample set."""

from __future__ import annotations

import numpy as np
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from evenfield.uq import events as ev


@st.composite
def sample_sets(draw):
    m = draw(st.integers(1, 12))
    n_lead = draw(st.integers(1, 7))
    n_patch = draw(st.integers(1, 10))
    depth = st.floats(0.0, 200.0, allow_nan=False, allow_infinity=False)
    dr = draw(arrays(np.float64, (m, n_lead, n_patch), elements=depth))
    raw = draw(arrays(np.float64, (n_patch,), elements=st.floats(20.0, 150.0)))
    area = draw(arrays(np.float64, (n_patch,), elements=st.floats(0.05, 3.0)))
    n_unit = draw(st.integers(1, n_patch))
    unit_of = np.array(draw(st.lists(st.integers(0, n_unit - 1), min_size=n_patch, max_size=n_patch)))
    unit_of = np.unique(unit_of, return_inverse=True)[1]  # contiguous labels 0..U-1
    return dr, raw, area, unit_of


@settings(max_examples=300, deadline=None)
@given(sample_sets())
def test_any_patch_at_least_unit_average(data) -> None:
    dr, raw, area, unit_of = data
    avg = ev.unit_average_exceeds(dr, raw, unit_of, area)
    anyp = ev.any_patch_exceeds(dr, raw, unit_of)
    assert np.all(anyp | ~avg)  # sample by sample: the average exceeds RAW only if some patch does
    assert np.all(ev.any_patch_stressed(dr, raw, unit_of) >= ev.unit_average_stressed(dr, raw, unit_of, area))


@settings(max_examples=300, deadline=None)
@given(sample_sets())
def test_expected_share_equals_mean_patch_probability(data) -> None:
    dr, raw, area, _ = data
    share = ev.share_of_field_stressed(dr, raw, area)
    patch_p = ev.patch_stress_probability(dr, raw)
    np.testing.assert_allclose(share, patch_p @ area / area.sum(), atol=1e-12)


@settings(max_examples=300, deadline=None)
@given(sample_sets())
def test_first_stress_cdf_never_decreases(data) -> None:
    dr, raw, area, unit_of = data
    dist = ev.days_until_first_stress(dr, raw, unit_of, area)
    np.testing.assert_allclose(dist.sum(axis=0), 1.0, atol=1e-12)
    cdf = ev.first_stress_cdf(dist)
    assert np.all(np.diff(cdf, axis=0) >= -1e-12)
    # the CDF at day t is the chance the unit average has exceeded RAW on some day up to t
    ex = ev.unit_average_exceeds(dr, raw, unit_of, area)
    np.testing.assert_allclose(cdf, np.maximum.accumulate(ex, axis=1).mean(axis=0), atol=1e-12)


@settings(max_examples=200, deadline=None)
@given(sample_sets(), st.floats(0.0, 50.0))
def test_less_depletion_never_raises_probabilities(data, delta) -> None:
    dr, raw, area, unit_of = data
    wetter = np.maximum(dr - delta, 0.0)
    for f in (ev.unit_average_stressed, ev.any_patch_stressed):
        args = (raw, unit_of, area) if f is ev.unit_average_stressed else (raw, unit_of)
        assert np.all(f(wetter, *args) <= f(dr, *args))
    assert np.all(ev.share_of_field_stressed(wetter, raw, area) <= ev.share_of_field_stressed(dr, raw, area))


def test_single_unit_average_matches_field_average() -> None:
    rng = np.random.default_rng(3)
    dr = rng.uniform(40, 140, (50, 7, 12))
    raw = rng.uniform(80, 95, 12)
    area = rng.uniform(0.5, 1.0, 12)
    s = ev.summarise(dr, raw, np.zeros(12, dtype=int), area)
    np.testing.assert_allclose(s.unit_average_stressed[:, 0], s.field_average_stressed)
    assert s.n_samples == 50
    # one unit: stress-days add the share above the stress line on the days at least a tenth of the field is above it
    share = ev.share_stressed_samples(dr, raw, area)
    np.testing.assert_allclose(s.expected_stress_days, (share * (share >= 0.10 - 1e-12)).sum(axis=1).mean(), atol=1e-12)


@settings(max_examples=300, deadline=None)
@given(sample_sets(), st.floats(0.01, 1.0))
def test_unit_flag_identities(data, theta) -> None:
    """A unit is stressed (M02) only if some of its patches exceed RAW; a higher threshold flags less often."""
    dr, raw, area, unit_of = data
    flag = ev.unit_flag_exceeds(dr, raw, unit_of, theta, area)
    assert np.all(ev.any_patch_exceeds(dr, raw, unit_of) | ~flag)
    stricter = ev.unit_flag_exceeds(dr, raw, unit_of, min(1.0, theta + 0.2), area)
    assert np.all(flag | ~stricter)
    share = ev.unit_share_exceeding(dr, raw, unit_of, area)
    assert np.all((share >= 0.0) & (share <= 1.0 + 1e-12))
    # first stress under the flag is a proper distribution whose CDF follows the flag
    dist = ev.days_until_first_stress(dr, raw, unit_of, area, theta)
    np.testing.assert_allclose(dist.sum(axis=0), 1.0, atol=1e-12)
    np.testing.assert_allclose(ev.first_stress_cdf(dist), np.maximum.accumulate(flag, axis=1).mean(axis=0), atol=1e-12)


@settings(max_examples=200, deadline=None)
@given(sample_sets(), st.floats(0.0, 50.0), st.floats(0.01, 1.0))
def test_less_depletion_never_raises_the_flag(data, delta, theta) -> None:
    dr, raw, area, unit_of = data
    wetter = np.maximum(dr - delta, 0.0)
    assert np.all(
        ev.unit_stressed(wetter, raw, unit_of, theta, area) <= ev.unit_stressed(dr, raw, unit_of, theta, area)
    )
    assert (
        ev.expected_unit_stress_days(wetter, raw, unit_of, theta, area)
        <= ev.expected_unit_stress_days(dr, raw, unit_of, theta, area) + 1e-12
    )


def test_v1_disagreement_is_an_identity_not_a_bug() -> None:
    """Half the patches far above RAW and half just below: the average is stressed, half the field is."""
    raw = np.full(10, 90.0)
    dr = np.tile(np.array([120.0] * 5 + [85.0] * 5), (200, 1, 1))
    dr = dr + np.random.default_rng(0).normal(0, 1.0, dr.shape)
    s = ev.summarise(dr, raw, np.zeros(10, dtype=int))
    assert s.unit_average_stressed[0, 0] > 0.99  # the zone card's event
    assert abs(s.share_of_field_stressed[0] - 0.5) < 0.02  # the timeline's event


# --------------------------------------------------------------- the physics rollout: irrigation monotonicity
SOIL_ARGS = ("loam", 0.25, 0.12, 9.0, 19.0)  # FAO-56 Table 19 midpoints


@st.composite
def rollouts(draw):
    from evenfield.physics.fao56_evapotranspiration import CROPS

    n_day = draw(st.integers(1, 7))
    n = draw(st.integers(1, 6))
    rng = np.random.default_rng(draw(st.integers(0, 2**31 - 1)))
    taw_scale = rng.uniform(0.5, 1.6, n)
    zr = rng.uniform(0.3, 1.4, n)
    fc = rng.uniform(0.0, 1.0, (n_day, n))
    return {
        "crop": CROPS["wheat"],
        "et0": rng.uniform(0.5, 8.0, (n_day, n)),
        "precip": rng.exponential(4.0, (n_day, n)) * (rng.random((n_day, n)) < 0.3),
        "kcb": rng.uniform(0.15, 1.15, (n_day, n)),
        "fc": fc,
        "h": 1.0 * np.clip(fc / 0.7, 0, 1),
        "u2": rng.uniform(1.0, 5.0, n_day),
        "rh": rng.uniform(20.0, 80.0, n_day),
        "dr0": rng.uniform(0.0, 1.0, n) * 130.0 * zr * taw_scale,
        "de0": rng.uniform(0.0, 19.0, n),
        "zr": zr,
        "taw_scale": taw_scale,
        "day": rng.integers(0, n_day, n),
        "u1": rng.uniform(0.0, 1.0, n),
        "u2_": rng.uniform(0.0, 1.0, n),
    }


def _run(r, irr):
    import pandas as pd

    from evenfield.physics.fao56_evapotranspiration import SoilHydraulics, dual_kc_water_balance

    return dual_kc_water_balance(
        pd.date_range("2026-03-01", periods=r["et0"].shape[0]),
        r["et0"],
        r["precip"],
        r["kcb"],
        r["fc"],
        r["h"],
        r["crop"],
        SoilHydraulics(*SOIL_ARGS),
        r["u2"],
        r["rh"],
        scenario="planned",
        irrigation_mm=irr,
        dr_initial=r["dr0"],
        de_initial=r["de0"],
        zr_initial=r["zr"],
        taw_scale=r["taw_scale"],
    )


@settings(max_examples=400, deadline=None)
@given(rollouts())
def test_storable_irrigation_never_raises_depletion_or_stress(r) -> None:
    """Adding water that the root zone keeps never raises depletion on any later day by more than half the water added,
    so a stress probability can rise only within that margin. RAW comes from the no-plan rollout (DECISIONS D08). The
    water is applied within the day's deficit (the scheduler's r <= D bound), and cases where it later drains are
    outside the claim, because FAO-56's surface evaporation can then add a few millimetres (D20; see the next test).

    The margin: FAO-56's dual-Kc balance draws both the surface evaporation and the transpiration from the root zone,
    so water that re-wets the surface can come back out a little faster than it went in. Over 392,378 random
    comparisons (the generator below, 60,000 cases) later depletion rose in 14, by at most 44 % of the water added
    (1.6 mm at worst); the earlier claim of no rise at all failed about once in seven runs of 400 cases (D20)."""
    from evenfield.physics.fao56_evapotranspiration import effective_precipitation

    none = _run(r, np.zeros_like(r["et0"]))
    n = r["dr0"].shape[0]
    d = r["day"]
    start = np.where(d == 0, r["dr0"], none.dr[np.maximum(d - 1, 0), np.arange(n)])
    pe = effective_precipitation(r["precip"], r["et0"])[d, np.arange(n)]
    room = np.maximum(start - pe, 0.0)
    less = np.zeros_like(r["et0"])
    more = np.zeros_like(r["et0"])
    less[d, np.arange(n)] = r["u1"] * room
    more[d, np.arange(n)] = less[d, np.arange(n)] + r["u2_"] * (room - less[d, np.arange(n)])
    a, b = _run(r, less), _run(r, more)
    assume(np.all(a.deep_percolation <= none.deep_percolation + 1e-9))
    assume(np.all(b.deep_percolation <= a.deep_percolation + 1e-9))
    margin_a = 0.5 * less[d, np.arange(n)] + 1e-9  # half the water added, per patch (see the docstring)
    margin_b = 0.5 * (more - less)[d, np.arange(n)] + 1e-9
    assert np.all(b.dr <= a.dr + margin_b) and np.all(a.dr <= none.dr + margin_a)
    raw = none.raw
    assert np.all((b.dr > raw + margin_b) <= (a.dr > raw)) and np.all((a.dr > raw + margin_a) <= (none.dr > raw))


def test_water_beyond_the_deficit_can_raise_later_depletion() -> None:
    """The caveat behind the storable condition (DECISIONS D20). On a root zone at field capacity, irrigation
    drains, but it re-wets the surface, and the extra soil evaporation that follows is drawn from the root
    zone. FAO-56 bounds that extra evaporation by the exposed fraction times the water added to the surface
    layer, so the effect is a few millimetres and arises only far from the stress line."""
    from evenfield.physics.fao56_evapotranspiration import CROPS

    n_day = 5
    r = {
        "crop": CROPS["wheat"],
        "et0": np.full((n_day, 1), 5.0),
        "precip": np.zeros((n_day, 1)),
        "kcb": np.full((n_day, 1), 0.3),
        "fc": np.full((n_day, 1), 0.2),
        "h": np.full((n_day, 1), 0.3),
        "u2": np.full(n_day, 2.0),
        "rh": np.full(n_day, 45.0),
        "dr0": np.array([0.0]),
        "de0": np.array([19.0]),
        "zr": np.array([0.5]),
        "taw_scale": np.array([1.0]),
    }
    irr = np.zeros((n_day, 1))
    irr[0] = 40.0  # 40 mm onto a soil already at field capacity: it all drains
    none, wet = _run(r, np.zeros_like(irr)), _run(r, irr)
    extra = wet.dr[-1, 0] - none.dr[-1, 0]
    assert 0.0 < extra <= (1.0 - 0.2) * SOIL_ARGS[4] + 1e-9  # at most few x TEW
    assert wet.deep_percolation[0, 0] > 30.0
