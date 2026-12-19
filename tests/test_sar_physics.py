"""SAR physics: speckle filtering, Water Cloud Model, incidence normalisation, change detection, events."""

import numpy as np
import pandas as pd
import pytest

from evenfield.physics import sar_physics as sp


def _speckle(rng, shape, looks):
    return rng.gamma(shape=looks, scale=1.0 / looks, size=shape)


def test_db_roundtrip_and_nonpositive_is_nan():
    x = np.array([1e-3, 0.05, 1.0])
    assert np.allclose(sp.from_db(sp.to_db(x)), x, rtol=1e-5)
    assert np.isnan(sp.to_db(np.array([0.0, -1.0]))).all()


def test_quegan_yu_preserves_mean_and_raises_enl(rng):
    t, y, x = 40, 48, 48
    refl = np.full((y, x), 0.05)
    refl[:, 24:] = 0.10
    stack = (refl[None] * _speckle(rng, (t, y, x), 4.4)).astype("float32")
    out = sp.quegan_yu_filter(stack, window=7)
    assert np.nanmean(out) == pytest.approx(np.nanmean(stack), rel=0.03)
    region = (slice(None), slice(4, 44), slice(2, 20))
    enl_in = np.mean(stack[region]) ** 2 / np.var(stack[region])
    enl_out = np.nanmean(out[region]) ** 2 / np.nanvar(out[region])
    assert enl_in == pytest.approx(4.4, rel=0.15)
    assert enl_out > 5 * enl_in


def test_quegan_yu_keeps_missing_data_missing(rng):
    stack = (0.05 * _speckle(rng, (10, 16, 16), 4.4)).astype("float32")
    stack[3, 5, 5] = np.nan
    assert np.isnan(sp.quegan_yu_filter(stack)[3, 5, 5])


def test_lee_filter_reduces_variance_and_keeps_mean(rng):
    img = (0.08 * _speckle(rng, (64, 64), 4.4)).astype("float32")
    out = sp.lee_filter(img, window=5, enl=4.4)
    assert np.var(out) < 0.5 * np.var(img)
    assert np.mean(out) == pytest.approx(np.mean(img), rel=0.02)


def test_estimate_enl_recovers_number_of_looks(rng):
    img = (0.06 * _speckle(rng, (128, 128), 4.4)).astype("float32")
    assert sp.estimate_enl(img, window=9, quantile=0.5) == pytest.approx(4.4, rel=0.35)


def test_gamma0_sigma0_conversion():
    assert sp.gamma0_to_sigma0(np.array([0.1]), 60.0)[0] == pytest.approx(0.05, rel=1e-6)
    assert sp.sigma0_to_gamma0(np.array([0.05]), 60.0)[0] == pytest.approx(0.1, rel=1e-6)


def test_water_cloud_without_vegetation_is_identity():
    s0 = np.array([0.03, 0.08], dtype="float32")
    res = sp.water_cloud_inversion(s0, np.zeros(2), 35.0)
    assert np.allclose(res.sigma0_soil, s0)
    assert np.allclose(res.tau2, 1.0)


def test_water_cloud_matches_hand_calculation_at_baghdadi_priors():
    p = sp.WaterCloudParams()
    assert (p.A, p.B) == (0.0950, 0.5513)
    theta, v, s0 = 35.99, 0.6, 0.06
    cos_t = np.cos(np.radians(theta))
    tau2 = np.exp(-2 * p.B * v / cos_t)
    veg = p.A * v * cos_t * (1 - tau2)
    res = sp.water_cloud_inversion(np.array([s0]), np.array([v]), theta, p)
    assert res.tau2[0] == pytest.approx(tau2, rel=1e-5)
    assert res.sigma0_soil[0] == pytest.approx((s0 - veg) / tau2, rel=1e-5)
    assert bool(res.in_domain[0])


def test_water_cloud_validity_domain_is_flagged():
    steep = sp.water_cloud_inversion(np.array([0.06, 0.06]), np.array([0.5, 0.85]), 44.71)
    assert not steep.in_domain.any()
    dense = sp.water_cloud_inversion(np.array([0.06]), np.array([0.85]), 33.19)
    assert not bool(dense.in_domain[0])


def test_water_cloud_unrecoverable_when_canopy_explains_signal():
    res = sp.water_cloud_inversion(np.array([0.01]), np.array([0.9]), 30.0)
    assert bool(res.unrecoverable[0]) and np.isnan(res.sigma0_soil[0])


def test_incidence_slope_recovery_and_normalisation(rng):
    thetas = [33.19, 35.99, 44.71]
    beta_true = -0.15
    base = rng.normal(-12.0, 0.8, (30, 30))
    means = [base + beta_true * (t - 40.0) + rng.normal(0, 0.05, (30, 30)) for t in thetas]
    slope = sp.estimate_incidence_slope(means, thetas, smooth_px=3)
    assert slope.field_median == pytest.approx(beta_true, abs=0.02)
    normed = np.stack([sp.normalize_incidence(m, t, slope.beta) for m, t in zip(means, thetas, strict=True)])
    assert float(np.nanstd(normed, axis=0).mean()) < 0.15


def test_incidence_slope_respects_physical_bounds():
    means = [np.full((5, 5), -10.0), np.full((5, 5), -2.0)]
    assert sp.estimate_incidence_slope(means, [30.0, 45.0], smooth_px=1).field_median == 0.0


def test_change_detection_bounds_and_sensitivity_mask(rng):
    t = 60
    series = np.empty((t, 2, 2), dtype="float32")
    series[:, 0, 0] = np.linspace(-16, -8, t)
    series[:, 0, 1] = -12 + rng.normal(0, 0.2, t)
    series[:, 1, :] = rng.uniform(-15, -9, (t, 2))
    cd = sp.change_detection_ssm(series)
    v = cd.ssm[np.isfinite(cd.ssm)]
    assert v.min() >= 0.0 and v.max() <= 1.0
    assert np.isnan(cd.ssm[:, 0, 1]).all() and not cd.sensitive[0, 1]
    assert cd.ssm[0, 0, 0] == 0.0 and cd.ssm[-1, 0, 0] == 1.0


def test_change_detection_requires_minimum_history():
    short = np.linspace(-16, -8, 10, dtype="float32")[:, None, None]
    assert np.isnan(sp.change_detection_ssm(short, min_obs=20).ssm).all()


def test_polarimetric_ratios_and_unclipped_rvi():
    assert sp.cross_pol_ratio_db(np.array([1.0]), np.array([0.2]))[0] == pytest.approx(10 * np.log10(0.2), rel=1e-5)
    assert sp.dual_pol_rvi(np.array([1.0]), np.array([0.2]))[0] == pytest.approx(0.8 / 1.2, rel=1e-6)
    assert sp.dual_pol_rvi(np.array([0.1]), np.array([0.1]))[0] == pytest.approx(2.0, rel=1e-6)


def test_wetting_events_classified_by_rain_and_regional_response():
    times = pd.date_range("2026-01-01", periods=8, freq="12D")
    tracks = np.full(8, 100)
    field = np.array([-12, -12, -10, -12, -10, -12, -10, -12], dtype=float)
    regional = np.array([-12, -12, -12, -12, -12, -12, -10, -12], dtype=float)
    rain = pd.Series(0.0, index=pd.date_range("2025-12-25", "2026-04-30"))
    rain.loc[times[4] - pd.Timedelta(days=1)] = 12.0
    ev = sp.detect_wetting_events(times, tracks, field, regional, rain, np.full(8, 0.7))
    status = {e.date: e.status for e in ev}
    assert status[times[2]] == "candidate"
    assert status[times[4]] == "rain"
    assert status[times[6]] == "regional-wetting"
    assert all(abs(e.confidence - 0.7) < 1e-9 for e in ev)


def test_wetting_events_merge_across_tracks():
    t = pd.to_datetime(["2026-01-01", "2026-01-13", "2026-01-02", "2026-01-14"])
    tracks = np.array([100, 100, 173, 173])
    field = np.array([-12.0, -10.0, -12.0, -10.5])
    ev = sp.detect_wetting_events(t, tracks, field, np.full(4, -12.0), pd.Series(dtype=float), np.full(4, 0.6))
    assert len(ev) == 1
    assert ev[0].tracks == [100, 173] and ev[0].delta_vv_db == pytest.approx(2.0)


def test_du_lq_analogue():
    assert sp.du_lq_analogue(np.ones(100)) == pytest.approx(1.0)
    r = np.array([1, 1, 1, 1, 1, 1, 1, 5], dtype=float)
    assert sp.du_lq_analogue(r) == pytest.approx(1.0 / 1.5)


def test_relative_wetting_map_uniform_response_is_one():
    resp = np.ones((3, 4, 4))
    out = sp.relative_wetting_map(resp, np.array([1.0, 0.5, 0.2]), np.ones((4, 4), bool))
    assert np.allclose(out, 1.0)


def test_incidence_slope_falls_back_to_prior_when_tracks_share_an_angle():
    from evenfield.physics.sar_physics import BETA_PRIOR_DB_PER_DEG, estimate_incidence_slope

    rng = np.random.default_rng(5)
    a = rng.normal(-12.0, 0.3, (20, 20)).astype(np.float32)
    b = (a - 0.05 + rng.normal(0, 0.1, (20, 20))).astype(np.float32)
    slope = estimate_incidence_slope([a, b], [35.87, 35.39])  # 0.48 deg apart: unresolvable
    assert slope.fallback_used
    assert np.all(np.isfinite(slope.beta))
    assert np.allclose(slope.beta, BETA_PRIOR_DB_PER_DEG)
    wide = estimate_incidence_slope([a, a - 1.2], [33.0, 45.0])  # 12 deg apart: resolvable (-0.1 dB/deg)
    assert not wide.fallback_used and abs(wide.field_median + 0.1) < 0.01
