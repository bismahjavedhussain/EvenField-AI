"""Offline tests for the Phase 3 model components (synthetic tensors, CPU, a few seconds)."""

from __future__ import annotations

import math

import numpy as np
import pytest
import torch

from evenfield.models.conformal import CQRCalibrator, ResidualConformal, conformal_quantile, interval_score
from evenfield.models.st_fusion_net import (
    QUANTILES,
    ContinuousTimeEncoding,
    LearnableWaterCloud,
    LossWeights,
    ModelConfig,
    STFusionNet,
    compute_losses,
    fao56_rollout,
    latest_age,
    latest_valid,
    monotone_quantiles,
    pinball_loss,
    water_balance_terms,
)
from evenfield.models.tensor_store import (
    DAILY_CHANNELS,
    FORECAST_CHANNELS,
    OPT_CHANNELS,
    SAR_CHANNELS,
    STATIC_CHANNELS,
    WEATHER_CHANNELS,
    Normalizer,
    _block_nanmean,
    _robust_stats,
)


# ----------------------------------------------------------------------------------- conformal
def test_conformal_quantile_finite_sample_rank():
    s = np.arange(1, 20, dtype=float)  # n = 19 -> ceil(0.9 * 20) = 18th smallest
    assert conformal_quantile(s, 0.1) == 18.0
    assert math.isinf(conformal_quantile(np.arange(5.0), 0.1))  # too few points for 90 %


def test_cqr_reaches_nominal_coverage_on_exchangeable_data():
    rng = np.random.default_rng(0)
    n = 20_000
    x = rng.uniform(0, 1, 2 * n)
    y = np.sin(6 * x) + rng.normal(0, 0.1 + 0.4 * x, 2 * n)  # heteroscedastic
    # deliberately mis-calibrated quantiles (too narrow, constant width)
    med = np.sin(6 * x)
    q = np.stack([med + d for d in (-0.15, -0.1, -0.05, 0.0, 0.05, 0.1, 0.15)], axis=1)
    g = np.zeros(2 * n, int)
    cal = CQRCalibrator().fit(q[:n], y[:n], g[:n])
    lo, hi = cal.interval(q[n:], g[n:], 0.9)
    cov = np.mean((y[n:] >= lo) & (y[n:] <= hi))
    assert 0.89 <= cov <= 0.91
    raw = np.mean((y[n:] >= q[n:, 0]) & (y[n:] <= q[n:, 6]))
    assert raw < 0.6  # the raw interval was badly under-covering


def test_mondrian_groups_calibrate_separately():
    rng = np.random.default_rng(1)
    g = np.repeat([1, 7], 5000)
    y = np.where(g == 1, rng.normal(0, 0.1, g.size), rng.normal(0, 1.0, g.size))
    q = np.zeros((g.size, len(QUANTILES)))
    cal = CQRCalibrator().fit(q, y, g)
    assert cal.offsets[0.9][7] > 5 * cal.offsets[0.9][1]
    rc = ResidualConformal().fit(np.zeros_like(y), y, g)
    assert rc.offsets[0.9][7] > 5 * rc.offsets[0.9][1]


def test_interval_score_penalises_misses():
    y = np.array([0.0, 2.0])
    s = interval_score(np.array([-1.0, -1.0]), np.array([1.0, 1.0]), y, 0.9)
    assert s[0] == pytest.approx(2.0)
    assert s[1] == pytest.approx(2.0 + 20.0 * 1.0)


# ----------------------------------------------------------------------------------- building blocks
def test_monotone_quantiles_never_cross():
    raw = torch.randn(1000, 6) * 5
    med = torch.randn(1000)
    q = monotone_quantiles(raw, med, 0.1)
    assert q.shape == (1000, 7)
    assert torch.all(q[:, 1:] >= q[:, :-1])
    assert torch.allclose(q[:, 3], med)


def test_pinball_loss_minimised_at_true_quantile():
    rng = np.random.default_rng(2)
    y = torch.tensor(rng.normal(0, 1, 50_000), dtype=torch.float32)
    taus = torch.tensor([0.9])
    losses = {
        c: float(pinball_loss(torch.full((y.numel(), 1), c), y, torch.ones_like(y, dtype=torch.bool), taus))
        for c in (0.8, 1.2816, 1.8)
    }
    assert losses[1.2816] < losses[0.8] and losses[1.2816] < losses[1.8]


def test_time_encoding_is_continuous():
    enc = ContinuousTimeEncoding(8, 16)
    dt = torch.tensor([3.0, 3.001])
    out = enc(dt, torch.tensor([100.0, 100.0]))
    assert torch.allclose(out[0], out[1], atol=1e-2)


def test_water_cloud_layer_matches_hand_calculation():
    wcm = LearnableWaterCloud().requires_grad_(False)
    vv_db, ndvi, inc = torch.tensor([-10.0]), torch.tensor([0.5]), torch.tensor([35.0])
    soil_db, tau2 = wcm(vv_db, ndvi, inc)
    c = math.cos(math.radians(35.0))
    t2 = math.exp(-2 * 0.5513 * 0.5 / c)
    soil = (10 ** (-1.0) - 0.0950 * 0.5 * c * (1 - t2)) / t2
    assert float(tau2) == pytest.approx(t2, rel=1e-4)
    assert float(soil_db) == pytest.approx(10 * math.log10(soil), abs=1e-3)
    # V = 0 is the identity
    s0, t0 = wcm(vv_db, torch.tensor([0.0]), inc)
    assert float(t0) == pytest.approx(1.0) and float(s0) == pytest.approx(-10.0, abs=1e-4)


def test_latest_valid_and_age():
    vals = torch.tensor([1.0, 2.0, 3.0]).view(1, 3, 1, 1)
    mask = torch.tensor([True, True, False]).view(1, 3, 1, 1)
    assert float(latest_valid(vals, mask)) == 2.0
    dt = torch.tensor([[30.0, 12.0, 1.0]])
    assert float(latest_age(dt, mask)) == 12.0
    assert torch.isnan(latest_valid(vals, torch.zeros_like(mask)))


# ----------------------------------------------------------------------------------- FAO-56 rollout
def _rollout(**kw):
    m = 4
    base = dict(
        dr0=torch.full((m,), 30.0),
        de0=torch.full((m,), 9.0),
        taw=torch.full((m,), 150.0),
        kcb=torch.full((m,), 1.1),
        fc=torch.full((m,), 0.9),
        p_table=torch.full((m,), 0.55),
        rew=torch.full((m,), 9.0),
        tew=torch.full((m,), 19.0),
        et0=torch.full((m, 7), 5.0),
        precip=torch.zeros(m, 7),
        irr=torch.zeros(m, 7),
    )
    base.update(kw)
    return fao56_rollout(**base), base


def test_rollout_closes_the_water_balance():
    out, inp = _rollout(
        irr=torch.tensor([[75.0, 0, 0, 0, 0, 0, 0]] * 4), precip=torch.tensor([[0, 0, 12.0, 0, 0, 0, 0]] * 4)
    )
    dr = torch.cat([inp["dr0"][:, None], out["dr"]], 1)
    pe = torch.where(inp["precip"] >= 0.2 * inp["et0"], inp["precip"], torch.zeros_like(inp["precip"]))
    resid = dr[:, 1:] - dr[:, :-1] - (out["eta"] + out["dp"] - pe - inp["irr"])
    assert torch.allclose(resid, torch.zeros_like(resid), atol=1e-4)
    assert float(out["dp"][0, 0]) == pytest.approx(75.0 - 30.0 - float(out["eta"][0, 0]), abs=1e-3)  # excess drains


def test_rollout_stress_reduces_et_beyond_raw():
    out, _ = _rollout(dr0=torch.full((4,), 140.0))
    assert torch.all(out["ks"][:, 0] < 0.3)
    assert torch.all(out["eta"][:, 0] < 0.5 * 1.1 * 5.0)
    assert torch.all(out["dr"] <= 150.0 + 1e-4)


# ----------------------------------------------------------------------------------- network
def _normalizer() -> Normalizer:
    n = Normalizer()
    for key, chans in (
        ("opt", OPT_CHANNELS),
        ("sar", SAR_CHANNELS),
        ("daily", DAILY_CHANNELS),
        ("weather", WEATHER_CHANNELS),
        ("forecast", FORECAST_CHANNELS),
        ("static", STATIC_CHANNELS),
    ):
        n.stats[key] = ([0.0] * len(chans), [1.0] * len(chans))
    n.stats["sar_inc"] = ([38.0], [5.0])
    return n


def _batch(b: int = 2, p: int = 8, L: int = 7, no: int = 5, ns: int = 6, d: int = 21) -> dict[str, torch.Tensor]:
    g = torch.Generator().manual_seed(0)
    r = lambda *s: torch.rand(*s, generator=g)  # noqa: E731
    state = r(b, p, p, len(DAILY_CHANNELS))
    state[..., DAILY_CHANNELS.index("taw")] = 150.0
    state[..., DAILY_CHANNELS.index("dr_det")] = 40.0
    static = torch.tensor([[0.25, 0.12, 130.0, 9.0, 19.0, 30.0, 45.0, 25.0, 31.0, 73.0]]).repeat(b, 1)
    return {
        "opt_x": r(b, no, p, p, len(OPT_CHANNELS)),
        "opt_clear": r(b, no),
        "opt_dt": r(b, no) * 60,
        "opt_doy": r(b, no) * 365,
        "opt_mask": r(b, no, p, p) > 0.3,
        "sar_x": r(b, ns, p, p, len(SAR_CHANNELS)) - torch.tensor([12.0, 18.0, 0, 0, 12.0, 0]),
        "sar_dt": r(b, ns) * 60,
        "sar_doy": r(b, ns) * 365,
        "sar_track": torch.randint(0, 3, (b, ns), generator=g),
        "sar_inc": 33 + 12 * r(b, ns),
        "sar_ndvi": r(b, ns, p, p),
        "sar_mask": r(b, ns, p, p) > 0.2,
        "daily_x": r(b, d, p, p, len(DAILY_CHANNELS)),
        "weather_hist": r(b, d, len(WEATHER_CHANNELS)) * 5,
        "daily_dt": torch.arange(d, 0, -1).float().expand(b, d) - 0.5,
        "daily_doy": r(b, d) * 365,
        "state": state,
        "crop0": torch.ones(b, p, p, dtype=torch.long),
        "static": static,
        "forecast": r(b, L, len(FORECAST_CHANNELS)) * 5,
        "weather_future": r(b, L, len(WEATHER_CHANNELS)) * 5,
        "lead_doy": r(b, L) * 365,
        "y_ssm": torch.where(r(b, L, p, p) > 0.7, r(b, L, p, p), torch.full((b, L, p, p), float("nan"))),
        "y_ndmi": torch.where(r(b, L, p, p) > 0.8, r(b, L, p, p) * 0.1, torch.full((b, L, p, p), float("nan"))),
        "y_dr": r(b, L, p, p) * 100,
        "y_irr": torch.zeros(b, L, p, p),
        "y_etc": r(b, L, p, p) * 5,
        "y_dp": torch.zeros(b, L, p, p),
    }


@pytest.mark.parametrize(
    "overrides",
    [
        {},
        {"use_sar": False, "use_physics_inputs": False, "physics_prior": False},
        {"use_physics_inputs": False, "physics_prior": False},
        {"use_forecast": False},
        {"dr_head": "residual"},
        {"dr_head": "residual", "dr_median_decoupled": True},
    ],
)
def test_network_shapes_and_backward(overrides):
    torch.manual_seed(0)
    model = STFusionNet(ModelConfig(d_model=32, n_heads=4, **overrides), _normalizer())
    batch = _batch()
    out = model(batch, plan=batch["y_irr"], plan_given=torch.tensor([True, False]))
    assert out["q_ssm"].shape == (2, 7, 8, 8, 7)
    assert torch.all(out["q_dr"][..., 1:] >= out["q_dr"][..., :-1] - 1e-5)
    assert torch.all(out["q_dr"] >= 0) and torch.all(out["q_dr"] <= out["taw"][:, None, :, :, None] + 1e-4)
    losses = compute_losses(out, batch, LossWeights(), model.taus)
    losses["total"].backward()
    assert all(torch.isfinite(v) for v in losses.values())


def test_physics_prior_init_is_dominated_by_fao56_rollout():
    """With zero-initialised heads the gated median is 0.88 x rollout + 0.12 x TAW/2, so training starts near the physics."""
    torch.manual_seed(0)
    model = STFusionNet(ModelConfig(d_model=32), _normalizer()).eval()
    batch = _batch()
    out = model(batch)
    g = torch.sigmoid(torch.tensor(2.0))
    expected = g * out["prior_dr"] + (1 - g) * 0.5 * out["taw"][:, None]
    assert torch.allclose(out["q_dr"][..., 3], expected, atol=0.05)


def test_residual_is_zero_for_a_consistent_trajectory():
    b, L, p = 1, 7, 2
    dr0 = torch.full((b, p, p), 50.0)
    eta = torch.full((b, L, p, p), 4.0)
    dr = dr0[:, None] + torch.cumsum(eta, 1)
    q = dr[..., None].expand(b, L, p, p, 7)
    out = {
        "q_dr": q,
        "dr0": dr0,
        "eta": eta,
        "dp": torch.zeros_like(eta),
        "cr": torch.zeros_like(eta),
        "irr_hat": torch.zeros_like(eta),
        "plan": torch.zeros_like(eta),
        "plan_flag": torch.ones_like(eta),
        "et0": torch.full((b, L), 5.0),
        "precip": torch.zeros(b, L),
        "taw": torch.full((b, p, p), 200.0),
        "p0": torch.full((b, p, p), 0.55),
        "kcb0": torch.full((b, p, p), 0.8),
        "fc0": torch.full((b, p, p), 0.8),
    }
    terms = water_balance_terms(out)
    assert torch.allclose(terms["residual"], torch.zeros_like(eta), atol=1e-5)
    assert torch.all(terms["et_violation"] == 0)


# ----------------------------------------------------------------------------------- tensor store helpers
def test_block_nanmean_and_robust_stats():
    a = np.arange(64, dtype=np.float32).reshape(1, 8, 8)
    a[0, 0, 0] = np.nan
    m = _block_nanmean(a, 0, 0, 2, 4)
    assert m.shape == (1, 2, 2)
    assert m[0, 0, 0] == pytest.approx(np.nanmean(a[0, :4, :4]))
    med, sc = _robust_stats(np.random.default_rng(0).normal(5, 2, (100_000, 1)))
    assert med[0] == pytest.approx(5, abs=0.05) and sc[0] == pytest.approx(2, rel=0.03)


# ----------------------------------------------------------------------------------- evaluation utilities
def test_cqr_falls_back_to_pooled_offset_for_unseen_group():
    rng = np.random.default_rng(3)
    y = rng.normal(0, 1, 4000)
    q = np.zeros((4000, len(QUANTILES)))
    cal = CQRCalibrator().fit(q, y, np.ones(4000, int))
    lo, hi = cal.interval(np.zeros((3, len(QUANTILES))), np.array([1, 5, 9]), 0.9)  # groups 5 and 9 unseen
    assert np.all(np.isfinite(lo)) and np.all(np.isfinite(hi))
    assert hi[1] == pytest.approx(cal.pooled[0.9])


def test_paired_bootstrap_detects_a_better_model(tmp_path):
    from evenfield.models.train_and_ablate import paired_bootstrap

    rng = np.random.default_rng(4)
    n = 6000
    y = rng.normal(0, 1, n)
    common = {}
    for t in ("ssm", "ndmi", "dr"):
        common[f"{t}_y"] = y
        common[f"{t}_persist"] = y + rng.normal(0, 1.0, n)
        common[f"{t}_cluster"] = np.repeat(np.arange(n // 50), 50)
    common["dr_prior"] = y + rng.normal(0, 1.0, n)
    np.savez(tmp_path / "test_common.npz", **common)
    for name, noise in (("pi_fusion", 0.5), ("optical", 0.9)):
        (tmp_path / name).mkdir()
        med = y + rng.normal(0, noise, n)
        np.savez(tmp_path / name / "test_medians.npz", ssm_med=med, ndmi_med=med, dr_med=med)
    res = paired_bootstrap(tmp_path, ["pi_fusion", "optical"], n_boot=300)
    lo, _ = res["ssm"]["optical"]["ci95"]
    assert res["ssm"]["optical"]["delta_skill"] > 0 and lo > 0  # the better model wins, significantly
    assert res["ssm"]["_clusters"] == n // 50


def test_residual_dr_head_starts_at_the_fao56_rollout():
    torch.manual_seed(0)
    model = STFusionNet(ModelConfig(d_model=32, dr_head="residual"), _normalizer()).eval()
    out = model(_batch())
    assert torch.allclose(out["q_dr"][..., 3], out["prior_dr"].clamp(min=0.0), atol=1e-3)
