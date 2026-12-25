"""The joint sample set: weather, initial depletion and soil parameters drawn together, rolled out through
FAO-56, and coupled to the calibrated ST-FusionNet marginals by ensemble copula coupling (ECC).

The draws for one farm and issue day t0:
1. **Weather.** M whole 7-day weather samples (ET0, rain) for the forecast issued at t0
   (:mod:`evenfield.uq.weather_samples`). One sample is shared by every patch, because the farm lies inside
   one forecast grid cell.
2. **Initial depletion.** A Gaussian copula with a farm factor, a factor per irrigation unit and patch
   noise: z = sqrt(rho_f) Z_farm + sqrt(rho_u - rho_f) Z_unit + sqrt(1 - rho_u) e, so that patches of one unit
   correlate at rho_u and patches of different units at rho_f. Ranks Phi(z) are mapped through each patch's
   calibrated lead-0 quantiles: the conformalised no-irrigation lead-1 quantiles shifted onto the model's
   state estimate dr0 (docs/v2/DECISIONS.md, D07).
3. **Soil and crop.** A farm-level TAW scale from the FAO-56 Table 19 prior with patch noise, and the
   depletion fraction p drawn uniformly over its range.
4. **Physics.** Each draw is rolled out with the FAO-56 dual-Kc balance, with and without a plan. The canopy
   is held at its t0 state: the information available when the plan is made.
5. **Coupling (ECC; Schefzik, Thorarinsdottir & Gneiting 2013, Stat. Sci. 28:616).** At each patch and lead,
   the M calibrated model quantile samples are reordered to follow the rank order of the physics ensemble.
   The marginals stay the model's calibrated ones; the dependence across patches, leads and the weather
   comes from physics.

The stress line (RAW) of each sample is taken from its no-plan rollout, so it does not depend on the plan
(D08). Every named probability is computed from these samples by :mod:`evenfield.uq.events`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.stats import norm

from evenfield.decision.simulator import (
    FieldInputs,
    RolloutInputs,
    repeat_samples,
    rollout,
    taw_scale_prior,
    tile_patches,
)
from evenfield.models.channels import QUANTILES

TAUS = np.asarray(QUANTILES, dtype=float)


@dataclass
class SampleConfig:
    n_samples: int = 400
    rho_unit: float = 0.8
    rho_farm: float = 0.0
    taw_patch_noise_sd: float = 0.05
    p_range: tuple[float, float] = (0.50, 0.60)
    seed: int = 0


def quantile_function(q: np.ndarray, levels: np.ndarray, taus: np.ndarray = TAUS) -> np.ndarray:
    """Evaluate monotone quantiles q (..., K) at probability ``levels`` (M,) -> (..., M).

    Between the outermost quantiles: linear interpolation of the quantile function. Beyond them: linear
    extrapolation with the slope of the outermost pair (the tails are not resolved by 7 quantiles), clipped at 0.
    """
    q = np.maximum.accumulate(np.asarray(q, dtype=float), axis=-1)
    lv = np.asarray(levels, dtype=float)
    flat = q.reshape(-1, q.shape[-1])
    out = np.empty((flat.shape[0], lv.size))
    lo_slope = (flat[:, 1] - flat[:, 0]) / (taus[1] - taus[0])
    hi_slope = (flat[:, -1] - flat[:, -2]) / (taus[-1] - taus[-2])
    inner = (lv >= taus[0]) & (lv <= taus[-1])
    for i in range(flat.shape[0]):
        out[i, inner] = np.interp(lv[inner], taus, flat[i])
    below, above = lv < taus[0], lv > taus[-1]
    out[:, below] = flat[:, :1] - lo_slope[:, None] * (taus[0] - lv[below])[None]
    out[:, above] = flat[:, -1:] + hi_slope[:, None] * (lv[above] - taus[-1])[None]
    return np.maximum(out, 0.0).reshape(*q.shape[:-1], lv.size)


def lead0_quantiles(q_lead1: np.ndarray, dr0: np.ndarray) -> np.ndarray:
    """(P, 7) lead-0 quantiles: the calibrated no-irrigation lead-1 quantiles shifted so the median equals dr0."""
    q = np.asarray(q_lead1, dtype=float)
    return np.maximum(q - (q[..., 3] - np.asarray(dr0, dtype=float))[..., None], 0.0)


def copula_normals(
    unit_of: np.ndarray, n: int, rho_unit: float, rho_farm: float, rng: np.random.Generator
) -> np.ndarray:
    """(n, P) standard normals with corr rho_unit within a unit and rho_farm between units."""
    unit_of = np.asarray(unit_of, dtype=int)
    if not 0.0 <= rho_farm <= rho_unit <= 1.0:
        raise ValueError("need 0 <= rho_farm <= rho_unit <= 1")
    n_unit = int(unit_of.max()) + 1
    z_farm = rng.standard_normal((n, 1))
    z_unit = rng.standard_normal((n, n_unit))[:, unit_of]
    eps = rng.standard_normal((n, len(unit_of)))
    return np.sqrt(rho_farm) * z_farm + np.sqrt(rho_unit - rho_farm) * z_unit + np.sqrt(1.0 - rho_unit) * eps


@dataclass
class JointSamples:
    """One joint sample set for a farm and issue day (M samples, H lead days, P patches)."""

    t0: int
    weather: np.ndarray  # (M, H, 2) ET0, rain
    dr0: np.ndarray  # (M, P)
    taw_scale: np.ndarray  # (M, P)
    p_table: np.ndarray  # (M,)
    raw: np.ndarray  # (M, H, P) stress line from the no-plan rollout
    taw: np.ndarray  # (M, H, P)
    physics: dict[str, np.ndarray] = field(default_factory=dict)  # plan -> (M, H, P) depletion
    etc: dict[str, np.ndarray] = field(default_factory=dict)  # plan -> (M, H, P) actual ET
    etp: dict[str, np.ndarray] = field(default_factory=dict)  # plan -> (M, H, P) unstressed ET
    deep_percolation: dict[str, np.ndarray] = field(default_factory=dict)
    dp_day0: dict[str, np.ndarray] = field(default_factory=dict)  # plan -> (M, P) issue-day water beyond the deficit
    coupled: dict[str, np.ndarray] = field(default_factory=dict)  # plan -> (M, H, P) ECC depletion
    info: dict = field(default_factory=dict)

    @property
    def n_samples(self) -> int:
        return self.weather.shape[0]


def draw(
    inp: FieldInputs,
    t0: int,
    forecast: np.ndarray,
    q_lead1: np.ndarray,
    dr0_model: np.ndarray,
    unit_of: np.ndarray,
    sampler,
    cfg: SampleConfig,
    issue_day: int,
) -> JointSamples:
    """Draw weather, initial depletion and soil parameters for the patches of ``inp`` (already subset)."""
    rng = np.random.default_rng(cfg.seed)
    m, n_patch = cfg.n_samples, inp.n_patch
    weather, winfo = sampler.sample(issue_day, forecast, m, rng)
    scale = taw_scale_prior(inp.texture, m, rng)[:, None] * np.exp(
        cfg.taw_patch_noise_sd * rng.standard_normal((m, n_patch))
    )
    p_table = rng.uniform(cfg.p_range[0], cfg.p_range[1], m)
    z = copula_normals(unit_of, m, cfg.rho_unit, cfg.rho_farm, rng)
    q0 = lead0_quantiles(q_lead1, dr0_model)  # (P, 7)
    u = norm.cdf(z)
    dr0 = np.empty((m, n_patch))
    for p in range(n_patch):
        dr0[:, p] = quantile_function(q0[p], u[:, p])
    taw0 = inp.state_cap(t0, scale)  # the reanalysis TAW, or a paddy's whole store from a full pond
    dr0 = np.clip(dr0, 0.0, 0.999 * taw0)
    return JointSamples(
        t0=t0,
        weather=weather,
        dr0=dr0,
        taw_scale=scale,
        p_table=p_table,
        raw=np.empty(0),
        taw=np.empty(0),
        info={"weather": winfo, "rho_unit": cfg.rho_unit, "rho_farm": cfg.rho_farm, "seed": cfg.seed},
    )


def run_physics(
    inp: FieldInputs,
    js: JointSamples,
    de0: np.ndarray,
    plans: dict[str, np.ndarray | None],
    canopy: str = "persist",
) -> JointSamples:
    """Roll every draw out for each plan (``None`` = no irrigation).

    Plans are net depths in mm/day: (H, P) for lead days 1..H, or (H + 1, P) when row 0 is water applied on the
    issue day. That row lowers the starting depletion; any part beyond the deficit drains.
    """
    m, n_h, _ = js.weather.shape
    n_patch = inp.n_patch
    zr0 = inp.zr_from_taw(inp.taw_det[js.t0])
    base = {
        "et0": repeat_samples(js.weather[..., 0].T, n_patch),  # (H, M * P)
        "precip": repeat_samples(js.weather[..., 1].T, n_patch),
        "dr0": js.dr0.ravel(),
        "de0": tile_patches(np.asarray(de0, dtype=float), m),
        "zr0": tile_patches(zr0, m),
        "taw_scale": js.taw_scale.ravel(),
        "p_table": repeat_samples(js.p_table, n_patch),
    }
    order = sorted(plans, key=lambda k: k != "none")  # the no-plan rollout first: it defines RAW
    for name in order:
        plan = None if plans[name] is None else np.asarray(plans[name], dtype=float)
        inputs = dict(base)
        dp0 = np.zeros(m * n_patch)
        if plan is not None and plan.shape[0] == n_h + 1:  # row 0 is water applied on the issue day itself
            day0 = tile_patches(plan[0], m)
            dp0 = np.maximum(day0 - base["dr0"], 0.0)  # beyond the deficit: drains
            inputs["dr0"] = np.maximum(base["dr0"] - day0, 0.0)
            plan = plan[1:]
        irr = np.zeros((n_h, m * n_patch)) if plan is None else tile_patches(plan, m)
        wb = rollout(inp, js.t0, RolloutInputs(irrigation_net_mm=irr, **inputs), m, canopy=canopy)

        def shape(a: np.ndarray) -> np.ndarray:
            return np.asarray(a).reshape(n_h, m, n_patch).transpose(1, 0, 2)

        js.physics[name] = shape(wb.dr)
        js.etc[name] = shape(wb.etc_adj)
        js.etp[name] = shape(wb.etc_pot)
        js.deep_percolation[name] = shape(wb.deep_percolation)
        js.dp_day0[name] = dp0.reshape(m, n_patch)
        if name == "none":
            js.raw, js.taw = shape(wb.raw), shape(wb.taw)
            if inp.is_paddy:  # a paddy's seepage and percolation, for the optimiser's daily loss (C10)
                rate = tile_patches(np.asarray(inp.params["sp_mm"][js.t0], dtype=float), m)
                js.info["paddy_sp"] = shape(np.minimum(wb.deep_percolation, rate[None, :]))
                js.info["paddy_pond"] = np.asarray(inp.params["pond_mm"][js.t0], dtype=float)  # (P,)
    return js


def ecc(model_q: np.ndarray, physics: np.ndarray) -> np.ndarray:
    """Ensemble copula coupling: reorder model quantile samples (H, P, 7) by the ranks of physics (M, H, P)."""
    m = physics.shape[0]
    levels = (np.arange(1, m + 1) - 0.5) / m
    qs = quantile_function(model_q, levels)  # (H, P, M), ascending in the last axis
    ranks = np.argsort(np.argsort(physics, axis=0, kind="stable"), axis=0)  # (M, H, P)
    h_idx, p_idx = np.meshgrid(np.arange(physics.shape[1]), np.arange(physics.shape[2]), indexing="ij")
    return qs[h_idx[None], p_idx[None], ranks]


def independent_coupling(model_q: np.ndarray, m: int, rng: np.random.Generator) -> np.ndarray:
    """Reference coupling: model quantile samples permuted independently at each patch and lead."""
    levels = (np.arange(1, m + 1) - 0.5) / m
    qs = quantile_function(model_q, levels)  # (H, P, M)
    perm = rng.permuted(np.broadcast_to(np.arange(m), qs.shape).copy(), axis=-1)
    return np.take_along_axis(qs, perm, axis=-1).transpose(2, 0, 1)


def comonotone_coupling(model_q: np.ndarray, m: int) -> np.ndarray:
    """Reference coupling: every patch and lead at the same quantile level in each sample (fully correlated)."""
    levels = (np.arange(1, m + 1) - 0.5) / m
    return quantile_function(model_q, levels).transpose(2, 0, 1)
