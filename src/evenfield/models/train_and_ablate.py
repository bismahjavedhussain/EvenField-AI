"""Automated training, ablation and evaluation of ST-FusionNet (Phase 3).

Evaluation protocol
-------------------
* **spatial** (primary):
  - train on CV folds 0, 2 and 3 (18 sites, 6 districts);
  - calibrate the conformal intervals on fold 1 (Qambar Shahdadkot, Sindh, and Vihari, Punjab);
  - test on the held-out districts Hafizabad and Sanghar (fold -1), never seen in any way.
* **spatiotemporal** (stricter):
  - train and calibrate on anchors whose targets end before 2025-10-01;
  - test on Rabi 2025-26 in the held-out districts: a new place *and* a future season.

There is no early stopping. Every model trains for the same fixed cosine schedule and the final weights
are evaluated, so the calibration fold is used only for conformal calibration (no selection bias).

Variants (the spec's Optical-only vs Optical+SAR vs Physics-Informed Fusion ladder, plus
isolations):

| key | streams | FAO-56 inputs | physics loss + prior |
|---|---|---|---|
| optical | S2 | - | - |
| optical_sar | S2 + S1 (learnable WCM) | - | - |
| fusion_data | S2 + S1 | yes | - |
| pi_fusion | S2 + S1 | yes | yes |
| pi_fusion_clay | S2 (+ frozen Clay v1.5) + S1 | yes | yes |
| pi_fusion_noforecast | as pi_fusion; lead weather = trailing observed mean | yes | yes |

Baselines:
* persistence (last observation; last FAO-56 state);
* the FAO-56 rollout under the forecast;
* quantile gradient boosting on 29 engineered features, with the same inputs and FAO-56 prior.
All are conformalised the same way.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from sklearn.ensemble import HistGradientBoostingRegressor

from evenfield.core.config import PROJECT_ROOT
from evenfield.core.logging import configure_logging, get_logger
from evenfield.ingestion.spatial_cv import correlation_length_km, haversine_km
from evenfield.models.conformal import LEVELS, CQRCalibrator, ResidualConformal, conformal_quantile, coverage_report
from evenfield.models.st_fusion_net import (
    EVENT_DEPTH_MM,
    P_TABLE_BY_CODE,
    LossWeights,
    ModelConfig,
    STFusionNet,
    compute_losses,
    effective_rain,
    latest_age,
    latest_valid,
    prior_rollout,
    water_balance_terms,
)
from evenfield.models.tensor_store import DC, OC, SC, Phase3Data, StoreConfig, audit_batch

log = get_logger(__name__)

VARIANTS: dict[str, dict[str, Any]] = {
    "optical": {
        "label": "Optical only (S2)",
        "model": {"use_sar": False, "use_physics_inputs": False, "physics_prior": False},
        "physics": 0.0,
    },
    "optical_sar": {
        "label": "Optical + SAR",
        "model": {"use_physics_inputs": False, "physics_prior": False},
        "physics": 0.0,
    },
    "fusion_data": {
        "label": "Optical + SAR + FAO-56 inputs, no physics loss",
        "model": {"physics_prior": False},
        "physics": 0.0,
    },
    "pi_fusion": {"label": "Physics-informed fusion", "model": {}, "physics": 1.0},
    "pi_fusion_clay": {"label": "Physics-informed fusion + Clay v1.5", "model": {"use_clay": True}, "physics": 1.0},
    "pi_fusion_noforecast": {
        "label": "Physics-informed fusion, no forecast",
        "model": {"use_forecast": False},
        "physics": 1.0,
    },
}
MAIN = "pi_fusion"
CHIPS = [(r, c) for r in (0, 8, 16, 24) for c in (0, 8, 16, 24)]
CROP_NAMES = {0: "other", 1: "wheat", 2: "cotton", 3: "rice", 4: "maize", 5: "perennial"}


@dataclass
class ExperimentConfig:
    variants: tuple[str, ...] = tuple(VARIANTS)
    protocol: str = "spatial"
    train_folds: tuple[int, ...] = (0, 2, 3)
    cal_folds: tuple[int, ...] = (1,)
    test_folds: tuple[int, ...] = (-1,)
    temporal_split: str = "2025-10-01"
    steps: int = 3000
    batch: int = 96
    lr: float = 2e-3
    weight_decay: float = 0.02
    warmup: int = 150
    plan_prob: float = 0.35
    val_every: int = 500
    seed: int = 0
    eval_frac: float = 0.5
    anchors_per_eval_batch: int = 12
    gbm_rows: int = 300_000
    run_dir: Path = PROJECT_ROOT / "data" / "phase3" / "runs"
    out_dir: Path = PROJECT_ROOT / "outputs" / "phase3"
    clay_dir: Path = PROJECT_ROOT / "data" / "phase3" / "clay"
    reuse: bool = False
    model_overrides: dict[str, Any] = field(default_factory=dict)  # applied to every variant (e.g. d_model)
    name: str = ""  # optional run-name suffix, keeps exploratory runs apart from the reported ones
    baselines: bool = True  # False: skip the tabular baselines (models still report persistence / FAO-56 skill)
    reuse_metrics: bool = False  # with ``reuse``: load a variant's saved metrics instead of re-evaluating it

    def tag(self) -> str:
        return f"{self.protocol}_seed{self.seed}" + (f"_{self.name}" if self.name else "")


# =============================================================================== splits
def make_splits(data: Phase3Data, exp: ExperimentConfig) -> dict[str, torch.Tensor]:
    tr, ca, te = (data.sites_where(list(f)) for f in (exp.train_folds, exp.cal_folds, exp.test_folds))
    if exp.protocol == "spatial":
        return {
            "train": data.anchor_rows(tr),
            "val": data.anchor_rows(ca, frac=0.15, seed=1),
            "cal": data.anchor_rows(ca, frac=exp.eval_frac, seed=2),
            "test": data.anchor_rows(te, frac=exp.eval_frac, seed=3),
            "gbm": data.anchor_rows(tr, frac=1 / 6, seed=4),
        }
    if exp.protocol == "spatiotemporal":
        guard = (pd.Timestamp(exp.temporal_split) - pd.Timedelta(days=data.cfg.lead_days)).strftime("%Y-%m-%d")
        return {
            "train": data.anchor_rows(tr, end=guard),
            "val": data.anchor_rows(ca, end=guard, frac=0.15, seed=1),
            "cal": data.anchor_rows(ca, end=guard, frac=exp.eval_frac, seed=2),
            "test": data.anchor_rows(te, start=exp.temporal_split, frac=exp.eval_frac, seed=3),
            "gbm": data.anchor_rows(tr, end=guard, frac=1 / 6, seed=4),
        }
    raise ValueError(f"unknown protocol {exp.protocol}")


# =============================================================================== training
def _fixed_batches(data: Phase3Data, rows: torch.Tensor, b: int, n: int, seed: int) -> list[tuple[torch.Tensor, ...]]:
    g = torch.Generator(device=data.device).manual_seed(seed)
    hi = data.cfg.interior_patches - data.cfg.chip_patches + 1
    out = []
    for _ in range(n):
        idx = rows[torch.randint(len(rows), (b,), device=data.device, generator=g)]
        out.append((idx, *(torch.randint(0, hi, (b,), device=data.device, generator=g) for _ in range(2))))
    return out


@torch.no_grad()
def _val_losses(model: STFusionNet, data: Phase3Data, batches, w: LossWeights) -> dict[str, float]:
    model.eval()
    acc: dict[str, float] = defaultdict(float)
    for idx, cr, cc in batches:
        batch = data.gather(idx, cr, cc)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            out = model(batch)  # forecast mode: no irrigation plan
        for k, v in compute_losses(out, batch, w, model.taus).items():
            acc[k] += float(v) / len(batches)
    model.train()
    return dict(acc)


def build_model(
    name: str, data: Phase3Data, overrides: dict[str, Any] | None = None
) -> tuple[STFusionNet, LossWeights]:
    spec = VARIANTS[name]
    model = STFusionNet(ModelConfig(**(spec["model"] | (overrides or {}))), data.normalizer).to(data.device)
    w = LossWeights(physics=spec["physics"], cr_l1=0.05 if spec["physics"] > 0 else 0.0)
    return model, w


def train_variant(
    name: str, data: Phase3Data, rows: dict[str, torch.Tensor], exp: ExperimentConfig
) -> tuple[STFusionNet, dict[str, Any]]:
    torch.manual_seed(exp.seed)  # all numpy randomness below uses seeded Generators
    model, w = build_model(name, data, exp.model_overrides)
    decay, no_decay = [], []
    for n_, p in model.named_parameters():
        if not p.requires_grad:
            continue
        flat = p.ndim < 2 or n_.endswith(("_raw", "omega", "phase", "state_query", "pos2d")) or "emb" in n_
        (no_decay if flat else decay).append(p)
    opt = torch.optim.AdamW(
        [{"params": decay, "weight_decay": exp.weight_decay}, {"params": no_decay, "weight_decay": 0.0}],
        lr=exp.lr,
        betas=(0.9, 0.98),
    )

    def lr_at(step: int) -> float:
        warm = min(1.0, (step + 1) / exp.warmup)
        return warm * (0.02 + 0.98 * 0.5 * (1.0 + math.cos(math.pi * step / exp.steps)))

    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_at)
    g = torch.Generator(device=data.device).manual_seed(exp.seed)
    hi = data.cfg.interior_patches - data.cfg.chip_patches + 1
    val_batches = _fixed_batches(data, rows["val"], exp.batch, 12, seed=123)
    hist: dict[str, list] = {"step": [], "train": [], "val": [], "wcm": []}
    running: dict[str, torch.Tensor] = {}
    n_run = 0
    t_start = time.perf_counter()
    model.train()
    for step in range(exp.steps):
        idx = rows["train"][torch.randint(len(rows["train"]), (exp.batch,), device=data.device, generator=g)]
        cr = torch.randint(0, hi, (exp.batch,), device=data.device, generator=g)
        cc = torch.randint(0, hi, (exp.batch,), device=data.device, generator=g)
        batch = data.gather(idx, cr, cc)
        given = torch.rand(exp.batch, device=data.device, generator=g) < exp.plan_prob
        with torch.autocast("cuda", dtype=torch.bfloat16):
            out = model(batch, plan=batch["y_irr"], plan_given=given)
        losses = compute_losses(out, batch, w, model.taus)
        opt.zero_grad(set_to_none=True)
        losses["total"].backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        for k, v in losses.items():
            running[k] = running.get(k, 0.0) + v.detach()
        n_run += 1
        if (step + 1) % exp.val_every == 0 or step + 1 == exp.steps:
            tr = {k: float(v) / n_run for k, v in running.items()}
            running, n_run = {}, 0
            val = _val_losses(model, data, val_batches, w)
            wcm = (model.wcm.A.item(), model.wcm.B.item()) if model.cfg.use_sar else None
            hist["step"].append(step + 1)
            hist["train"].append(tr)
            hist["val"].append(val)
            hist["wcm"].append(wcm)
            log.info(
                "%s step %d/%d  train %.4f  val ssm %.4f ndmi %.4f dr %.4f  resid %.4f  %s  %.0f s",
                name,
                step + 1,
                exp.steps,
                tr["total"],
                val["ssm"],
                val["ndmi"],
                val["dr"],
                val["residual"],
                f"WCM A={wcm[0]:.4f} B={wcm[1]:.4f}" if wcm else "",
                time.perf_counter() - t_start,
            )
    hist["seconds"] = round(time.perf_counter() - t_start, 1)
    hist["parameters"] = int(sum(p.numel() for p in model.parameters()))
    return model, hist


# =============================================================================== prediction
def _mode_inputs(batch: dict[str, torch.Tensor], mode: str):
    zeros = torch.zeros_like(batch["y_irr"])
    b = zeros.shape[0]
    no = torch.zeros(b, dtype=torch.bool, device=zeros.device)
    if mode == "forecast":
        return zeros, no, "forecast"
    if mode == "perfect_weather":
        return zeros, no, "perfect"
    if mode == "oracle_plan":
        return batch["y_irr"], ~no, "forecast"
    if mode == "no_irrigation":
        return zeros, ~no, "forecast"
    raise ValueError(mode)


def _cells(
    batch: dict[str, torch.Tensor], cr: torch.Tensor, cc: torch.Tensor, p: int, lead: int
) -> dict[str, torch.Tensor]:
    dev = cr.device
    ar = torch.arange(p, device=dev)
    return {
        "lead": torch.arange(1, lead + 1, device=dev)[None, :, None, None],
        "site": batch["site"][:, None, None, None],
        "crop": batch["crop0"][:, None],
        "t0": batch["t0_day"][:, None, None, None],
        "pr": (cr[:, None] + ar)[:, None, :, None],
        "pc": (cc[:, None] + ar)[:, None, None, :],
    }


def _add(store: dict[str, list], y: torch.Tensor, q: torch.Tensor, cells: dict, extra: dict[str, torch.Tensor]) -> None:
    m = torch.isfinite(y)
    if not m.any():
        return
    store["y"].append(y[m].cpu().numpy())
    store["q"].append(q[m].float().cpu().numpy())
    for k, v in cells.items():
        store[k].append(v.expand_as(y)[m].cpu().numpy())
    for k, v in extra.items():
        store[k].append(v.expand_as(y)[m].float().cpu().numpy())


@torch.no_grad()
def predict(
    model: STFusionNet,
    data: Phase3Data,
    rows: torch.Tensor,
    exp: ExperimentConfig,
    mode: str = "forecast",
    dr_keep: int = 2,
) -> dict[str, Any]:
    """Quantile predictions on every observed target cell (Dr on a 1/dr_keep² patch subsample)."""
    model.eval()
    dev = data.device
    p, lead = data.cfg.chip_patches, data.cfg.lead_days
    cr_all = torch.tensor([c[0] for c in CHIPS], device=dev)
    cc_all = torch.tensor([c[1] for c in CHIPS], device=dev)
    stores = {t: defaultdict(list) for t in ("ssm", "ndmi", "dr")}
    phys: dict[str, float] = defaultdict(float)
    cr_site: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for i in range(0, len(rows), exp.anchors_per_eval_batch):
        r = rows[i : i + exp.anchors_per_eval_batch]
        cr, cc = cr_all.repeat(len(r)), cc_all.repeat(len(r))
        batch = data.gather(r.repeat_interleave(len(CHIPS)), cr, cc)
        plan, given, weather = _mode_inputs(batch, mode)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            out = model(batch, plan=plan, plan_given=given, weather=weather)
        cells = _cells(batch, cr, cc, p, lead)
        ssm_last = latest_valid(batch["sar_x"][..., SC["ssm"]], batch["sar_mask"])[:, None]
        ndmi_last = latest_valid(batch["opt_x"][..., OC["ndmi_resid"]], batch["opt_mask"])[:, None]
        _add(stores["ssm"], batch["y_ssm"], out["q_ssm"], cells, {"persist": ssm_last})
        _add(stores["ndmi"], batch["y_ndmi"], out["q_ndmi"], cells, {"persist": ndmi_last})
        keep = ((cells["pr"] % dr_keep) == 0) & ((cells["pc"] % dr_keep) == 0)
        y_dr = torch.where(keep.expand_as(batch["y_dr"]), batch["y_dr"], torch.nan)
        _add(
            stores["dr"],
            y_dr,
            out["q_dr"],
            cells,
            {
                "persist": batch["state"][..., DC["dr_det"]][:, None],
                "prior": out["prior_dr"],
                "taw": out["taw"][:, None],
                "irr": batch["y_irr"],
            },
        )
        # physics diagnostics over all cells
        terms = water_balance_terms(out)
        n = terms["residual"].numel()
        phys["n"] += n
        phys["abs_residual"] += float(terms["residual"].abs().sum())
        phys["sq_residual"] += float(terms["residual"].pow(2).sum())
        phys["et_violation"] += float(terms["et_violation"].sum())
        phys["dp_law_abs"] += float(terms["dp_law"].abs().sum())
        med = out["q_dr"][..., 3]
        prev = torch.cat([out["dr0"][:, None], med[:, :-1]], dim=1)
        delta = med - prev
        kcb = out["kcb0"][:, None]
        kc_max = torch.maximum(torch.full_like(kcb, 1.2), kcb + 0.05)
        et0 = out["et0"][:, :, None, None]
        phys["impossible_depletion"] += float(torch.relu(delta - kc_max * et0).sum())
        pe = effective_rain(out["precip"], out["et0"])[:, :, None, None]
        phys["unexplained_refill"] += float(torch.relu(-delta - pe - plan - out["cr"]).sum())
        for s in torch.unique(batch["site"]).tolist():
            sel = batch["site"] == s
            cr_site[int(s)][0] += float(out["cr"][sel].sum())
            cr_site[int(s)][1] += float(out["cr"][sel].numel())
    res: dict[str, Any] = {t: {k: np.concatenate(v) for k, v in st.items()} for t, st in stores.items()}
    nn_ = max(phys["n"], 1.0)
    res["physics"] = {
        "mean_abs_residual_mm": phys["abs_residual"] / nn_,
        "rms_residual_mm": math.sqrt(phys["sq_residual"] / nn_),
        "mean_et_violation_mm": phys["et_violation"] / nn_,
        "mean_abs_dp_law_mm": phys["dp_law_abs"] / nn_,
        "impossible_depletion_mm": phys["impossible_depletion"] / nn_,
        "unexplained_refill_mm": phys["unexplained_refill"] / nn_,
        "cells": int(phys["n"]),
    }
    res["capillary_rise_by_site"] = {data.site_ids[s]: v[0] / max(v[1], 1) for s, v in cr_site.items()}
    return res


@torch.no_grad()
def scenario_response(
    model: STFusionNet, data: Phase3Data, rows: torch.Tensor, n_batches: int = 24
) -> dict[str, float]:
    """Counterfactual test: +75 mm irrigation on lead day 1 vs none, everything else identical.

    For a physically consistent model:
    * the irrigated median depletion is lower;
    * the difference is the applied water minus the extra drainage and the extra ET it enables
      (water accounting);
    * surface SSM rises.
    """
    model.eval()
    dev = data.device
    g = torch.Generator(device=dev).manual_seed(7)
    acc: dict[str, list[torch.Tensor]] = defaultdict(list)
    for _ in range(n_batches):
        idx = rows[torch.randint(len(rows), (64,), device=dev, generator=g)]
        cr = torch.randint(0, 25, (64,), device=dev, generator=g)
        cc = torch.randint(0, 25, (64,), device=dev, generator=g)
        batch = data.gather(idx, cr, cc)
        given = torch.ones(64, dtype=torch.bool, device=dev)
        none = torch.zeros_like(batch["y_irr"])
        irr = none.clone()
        irr[:, 0] = EVENT_DEPTH_MM
        with torch.autocast("cuda", dtype=torch.bfloat16):
            o0 = model(batch, plan=none, plan_given=given)
            o1 = model(batch, plan=irr, plan_given=given)
        d_dr = o1["q_dr"][..., 3] - o0["q_dr"][..., 3]  # (B, L, P, P)
        applied = EVENT_DEPTH_MM - (o1["dp"] - o0["dp"])[:, 0] - (o1["eta"] - o0["eta"])[:, 0]
        room = o0["dr0"]  # depletion that the irrigation can refill on day 1 (plus that day's ET)
        acc["d_dr1"].append(d_dr[:, 0])
        acc["d_dr7"].append(d_dr[:, -1])
        acc["accounting_err"].append((-d_dr[:, 0] - applied).abs())
        acc["d_ssm1"].append(o1["q_ssm"][:, 0, ..., 3] - o0["q_ssm"][:, 0, ..., 3])
        acc["room"].append(room)
    cat = {k: torch.cat([t.flatten() for t in v]).float() for k, v in acc.items()}
    refillable = cat["room"] > 5.0
    return {
        "mean_delta_dr_lead1_mm": float(cat["d_dr1"].mean()),
        "mean_delta_dr_lead7_mm": float(cat["d_dr7"].mean()),
        "frac_dr_decreases_where_refillable": float((cat["d_dr1"][refillable] < -1.0).float().mean()),
        "mean_water_accounting_error_mm": float(cat["accounting_err"].mean()),
        "mean_delta_ssm_lead1": float(cat["d_ssm1"].mean()),
        "frac_ssm_increases": float((cat["d_ssm1"] > 0).float().mean()),
    }


@torch.no_grad()
def scenario_example(model: STFusionNet, data: Phase3Data, rows: torch.Tensor) -> dict[str, Any]:
    """One held-out wheat patch in Rabi, depleted beyond RAW at t0: no irrigation vs +75 mm on day 1."""
    model.eval()
    dev = data.device
    day = data.anchor_day[rows.cpu().numpy()]
    months = (pd.Timestamp("2023-01-01") + pd.to_timedelta(day, unit="D")).month
    cand = rows[torch.from_numpy(np.isin(months, [1, 2, 3])).to(dev)]
    best: tuple[float, Any] | None = None
    for i in range(0, min(len(cand), 600), 50):
        r = cand[i : i + 50]
        z = torch.zeros(len(r), dtype=torch.long, device=dev)
        for off in (0, 8, 16, 24):
            batch = data.gather(r, z + off, z + off)
            st = batch["state"]
            taw = st[..., DC["taw"]].clamp_min(1.0)
            rel = st[..., DC["dr_det"]] / taw
            # a typical stressed wheat patch: developed root zone, depleted past RAW but not to wilting
            ok = (batch["crop0"] == 1) & (st[..., DC["ponded"]] < 0.5) & (taw > 80.0) & (rel > 0.45) & (rel < 0.9)
            if ok.any():
                closeness = -(rel - 0.65).abs()
                score = float(closeness[ok].max())
                if best is None or score > best[0]:
                    k = int(torch.nonzero(ok.flatten())[torch.argmax(closeness.flatten()[ok.flatten()])])
                    b_i, rem = divmod(k, ok.shape[1] * ok.shape[2])
                    best = (score, (r[b_i : b_i + 1], off, divmod(rem, ok.shape[2])))
    if best is None:
        return {}
    row, off, (pi, pj) = best[1]
    z = torch.zeros(1, dtype=torch.long, device=dev)
    batch = data.gather(row, z + off, z + off)
    given = torch.ones(1, dtype=torch.bool, device=dev)
    none = torch.zeros_like(batch["y_irr"])
    irr = none.clone()
    irr[:, 0] = EVENT_DEPTH_MM
    with torch.autocast("cuda", dtype=torch.bfloat16):
        o0 = model(batch, plan=none, plan_given=given)
        o1 = model(batch, plan=irr, plan_given=given)
    pick = lambda t: t[0, :, pi, pj].float().cpu().numpy().tolist()  # noqa: E731
    st = batch["state"][0, pi, pj]
    t0 = pd.Timestamp("2023-01-01") + pd.Timedelta(days=float(batch["t0_day"][0]))
    return {
        "site": data.site_ids[int(batch["site"][0])],
        "t0": str(t0.date()),
        "taw_mm": float(st[DC["taw"]]),
        "raw_mm": float(o0["p0"][0, pi, pj] * st[DC["taw"]]),
        "dr0_state_mm": float(st[DC["dr_det"]]),
        "dr0_model_mm": float(o0["dr0"][0, pi, pj]),
        "no_irrigation": {"q_dr": pick(o0["q_dr"]), "q_ssm": pick(o0["q_ssm"]), "prior_dr": pick(o0["prior_dr"])},
        "irrigated_75mm_day1": {"q_dr": pick(o1["q_dr"]), "q_ssm": pick(o1["q_ssm"]), "prior_dr": pick(o1["prior_dr"])},
        "observed_dr_reanalysis": pick(batch["y_dr"]),
        "forecast_et0": batch["forecast"][0, :, 0].cpu().numpy().tolist(),
        "forecast_precip": batch["forecast"][0, :, 2].cpu().numpy().tolist(),
    }


# =============================================================================== tabular baseline
TAB_FEATURES = (
    "ssm_last",
    "ssm_age",
    "ssm_mean",
    "tau2_last",
    "vv_last",
    "vh_last",
    "ndmi_last",
    "ndmi_age",
    "ndvi_last",
    "dr_rel0",
    "ks0",
    "kcb0",
    "fc0",
    "taw0",
    "crop0",
    "ponded0",
    "taw_per_m",
    "sand",
    "clay",
    "lead",
    "cum_et0",
    "cum_precip",
    "precip_l",
    "vpd_l",
    "tmax_l",
    "prior_dr_rel",
    "prior_ks",
    "doy_sin",
    "doy_cos",
)


def tabular_features(batch: dict[str, torch.Tensor], p: int, lead: int, p_by_crop: torch.Tensor) -> torch.Tensor:
    """(B, L, P, P, F) engineered features with the same information as ST-FusionNet (NaN = missing)."""
    b = batch["state"].shape[0]
    sar, sm = batch["sar_x"], batch["sar_mask"]
    opt, om = batch["opt_x"], batch["opt_mask"]
    ssm_sum = torch.where(sm, sar[..., SC["ssm"]], 0.0).sum(1)
    ssm_mean = ssm_sum / sm.sum(1).clamp_min(1)
    ssm_mean = torch.where(sm.any(1), ssm_mean, torch.nan)
    st = batch["state"]
    taw0 = st[..., DC["taw"]].clamp_min(1.0)
    per_patch = [
        latest_valid(sar[..., SC["ssm"]], sm),
        latest_age(batch["sar_dt"], sm),
        ssm_mean,
        latest_valid(sar[..., SC["tau2"]], sm),
        latest_valid(sar[..., SC["vv_db"]], sm),
        latest_valid(sar[..., SC["vh_db"]], sm),
        latest_valid(opt[..., OC["ndmi_resid"]], om),
        latest_age(batch["opt_dt"], om),
        latest_valid(opt[..., OC["ndvi"]], om),
        (st[..., DC["dr_det"]] / taw0).clamp(0, 1),
        st[..., DC["ks_det"]],
        st[..., DC["kcb"]],
        st[..., DC["fc"]],
        taw0,
        batch["crop0"].float(),
        st[..., DC["ponded"]],
    ]
    static = batch["static"]
    per_site = [static[:, 2], static[:, 5], static[:, 7]]
    fc = batch["forecast"]
    wx = fc  # forecast-channel order: et0, vpd, precip, tmax, tmin
    zeros = torch.zeros(b * p * p, lead, device=fc.device)
    prior = prior_rollout(batch, wx, zeros, p, p_by_crop, use_sar_init=True)
    to_blpp = lambda t: t.reshape(b, p, p, lead).permute(0, 3, 1, 2)  # noqa: E731
    lead_feats = [
        torch.arange(1, lead + 1, device=fc.device, dtype=torch.float32)[None, :].expand(b, lead),
        fc[..., 0].cumsum(1),
        fc[..., 2].cumsum(1),
        fc[..., 2],
        fc[..., 1],
        fc[..., 3],
    ]
    doy = 2 * math.pi * batch["lead_doy"] / 365.25
    cols = []
    for t in per_patch:
        cols.append(t[:, None].expand(b, lead, p, p))
    for t in per_site:
        cols.append(t[:, None, None, None].expand(b, lead, p, p))
    for t in lead_feats:
        cols.append(t[:, :, None, None].expand(b, lead, p, p))
    cols.append(to_blpp(prior["dr"] / prior["taw"][:, None]))
    cols.append(to_blpp(prior["ks"]))
    cols.append(doy.sin()[:, :, None, None].expand(b, lead, p, p))
    cols.append(doy.cos()[:, :, None, None].expand(b, lead, p, p))
    return torch.stack(cols, dim=-1)


@torch.no_grad()
def collect_tabular(data: Phase3Data, rows: torch.Tensor, exp: ExperimentConfig, dr_keep: int = 2) -> dict[str, Any]:
    dev = data.device
    p, lead = data.cfg.chip_patches, data.cfg.lead_days
    p_by_crop = torch.tensor(P_TABLE_BY_CODE, device=dev)
    cr_all = torch.tensor([c[0] for c in CHIPS], device=dev)
    cc_all = torch.tensor([c[1] for c in CHIPS], device=dev)
    stores = {t: defaultdict(list) for t in ("ssm", "ndmi", "dr")}
    for i in range(0, len(rows), exp.anchors_per_eval_batch):
        r = rows[i : i + exp.anchors_per_eval_batch]
        cr, cc = cr_all.repeat(len(r)), cc_all.repeat(len(r))
        batch = data.gather(r.repeat_interleave(len(CHIPS)), cr, cc)
        X = tabular_features(batch, p, lead, p_by_crop)
        cells = _cells(batch, cr, cc, p, lead)
        keep = ((cells["pr"] % dr_keep) == 0) & ((cells["pc"] % dr_keep) == 0)
        taw = batch["state"][..., DC["taw"]].clamp_min(1.0)[:, None]
        for t, y in (
            ("ssm", batch["y_ssm"]),
            ("ndmi", batch["y_ndmi"]),
            ("dr", torch.where(keep.expand_as(batch["y_dr"]), batch["y_dr"], torch.nan)),
        ):
            m = torch.isfinite(y)
            if not m.any():
                continue
            stores[t]["X"].append(X[m].cpu().numpy())
            stores[t]["y"].append(y[m].cpu().numpy())
            stores[t]["taw"].append(taw.expand_as(y)[m].cpu().numpy())
            for k, v in cells.items():
                stores[t][k].append(v.expand_as(y)[m].cpu().numpy())
    return {t: {k: np.concatenate(v) for k, v in st.items()} for t, st in stores.items()}


def gbm_baseline(train: dict, cal: dict, test: dict, exp: ExperimentConfig) -> dict[str, dict[str, np.ndarray]]:
    """Quantile HistGradientBoosting (q05, q50, q95) per target; Dr is modelled relative to TAW."""
    rng = np.random.default_rng(exp.seed)
    crop_idx = TAB_FEATURES.index("crop0")
    out: dict[str, dict[str, np.ndarray]] = {}
    for t in ("ssm", "ndmi", "dr"):
        X, y = train[t]["X"], train[t]["y"]
        scale = train[t]["taw"] if t == "dr" else np.ones_like(y)
        sel = rng.choice(len(y), min(exp.gbm_rows, len(y)), replace=False)
        preds_cal, preds_test = [], []
        for q in (0.05, 0.5, 0.95):
            m = HistGradientBoostingRegressor(
                loss="quantile",
                quantile=q,
                max_iter=250,
                learning_rate=0.08,
                max_leaf_nodes=63,
                min_samples_leaf=100,
                categorical_features=[crop_idx],
                random_state=exp.seed,
            )
            m.fit(X[sel], (y / scale)[sel])
            preds_cal.append(m.predict(cal[t]["X"]) * (cal[t]["taw"] if t == "dr" else 1.0))
            preds_test.append(m.predict(test[t]["X"]) * (test[t]["taw"] if t == "dr" else 1.0))
        qc, qt = np.sort(np.stack(preds_cal, 1), 1), np.sort(np.stack(preds_test, 1), 1)  # enforce non-crossing
        out[t] = {"q_cal": qc, "q_test": qt}
        log.info("GBM baseline %s: %d training rows", t, len(sel))
    return out


# =============================================================================== metrics
def point_metrics(pred: np.ndarray, y: np.ndarray) -> dict[str, float]:
    ok = np.isfinite(pred) & np.isfinite(y)
    if ok.sum() < 3:
        return {"rmse": float("nan"), "mae": float("nan"), "bias": float("nan"), "r": float("nan"), "n": int(ok.sum())}
    e = pred[ok] - y[ok]
    r = float(np.corrcoef(pred[ok], y[ok])[0, 1]) if np.std(pred[ok]) > 0 and np.std(y[ok]) > 0 else float("nan")
    return {
        "rmse": float(np.sqrt(np.mean(e**2))),
        "mae": float(np.mean(np.abs(e))),
        "bias": float(np.mean(e)),
        "r": r,
        "n": int(ok.sum()),
    }


def skill(pred: np.ndarray, ref: np.ndarray, y: np.ndarray) -> float:
    """MSE skill score 1 - MSE(model)/MSE(reference) on cells where both exist."""
    ok = np.isfinite(pred) & np.isfinite(ref) & np.isfinite(y)
    if ok.sum() < 3:
        return float("nan")
    mse_ref = np.mean((ref[ok] - y[ok]) ** 2)
    return float(1.0 - np.mean((pred[ok] - y[ok]) ** 2) / mse_ref) if mse_ref > 0 else float("nan")


def evaluate_quantiles(cal: dict, test: dict, site_names: list[str], districts: list[str]) -> dict[str, Any]:
    """Point, interval and calibration metrics for a 7-quantile forecaster (CQR fitted on ``cal``)."""
    cqr = CQRCalibrator().fit(cal["q"], cal["y"], cal["lead"])
    y, q, lead = test["y"], test["q"], test["lead"]
    med = q[:, 3]
    res: dict[str, Any] = {
        "point": point_metrics(med, y),
        "persistence": point_metrics(test["persist"], y),
        "skill_vs_persistence": skill(med, test["persist"], y),
        "persistence_available": float(np.isfinite(test["persist"]).mean()),
        "intervals": {},
        "by_lead": {},
        "cqr90_by_crop": {},
        "cqr90_by_district": {},
        "reliability": [],
        "cqr": cqr.to_json(),
    }
    for level, (lo, hi) in LEVELS.items():
        cl, ch = cqr.interval(q, lead, level)
        raw = coverage_report(q[:, lo], q[:, hi], y, level)
        con = coverage_report(cl, ch, y, level)
        res["intervals"][str(level)] = {"raw": raw, "cqr": con}
        res["reliability"].append({"nominal": level, "raw": raw["coverage"], "cqr": con["coverage"]})
    cl90, ch90 = cqr.interval(q, lead, 0.90)
    for L in np.unique(lead):
        s = lead == L
        res["by_lead"][int(L)] = {
            "point": point_metrics(med[s], y[s]),
            "skill_vs_persistence": skill(med[s], test["persist"][s], y[s]),
            "raw90": coverage_report(q[s, 0], q[s, 6], y[s], 0.9),
            "cqr90": coverage_report(cl90[s], ch90[s], y[s], 0.9),
        }
    for c in np.unique(test["crop"]):
        s = test["crop"] == c
        if s.sum() >= 200:
            res["cqr90_by_crop"][CROP_NAMES.get(int(c), str(c))] = coverage_report(cl90[s], ch90[s], y[s], 0.9) | {
                "rmse": point_metrics(med[s], y[s])["rmse"]
            }
    site_district = np.array(districts)[test["site"].astype(int)]
    for d in np.unique(site_district):
        s = site_district == d
        res["cqr90_by_district"][str(d)] = coverage_report(cl90[s], ch90[s], y[s], 0.9) | {
            "rmse": point_metrics(med[s], y[s])["rmse"],
            "skill_vs_persistence": skill(med[s], test["persist"][s], y[s]),
        }
    # persistence with residual-conformal intervals (fair interval baseline)
    ok_c, ok_t = np.isfinite(cal["persist"]), np.isfinite(test["persist"])
    rc = ResidualConformal().fit(cal["persist"][ok_c], cal["y"][ok_c], cal["lead"][ok_c])
    pl, ph = rc.interval(test["persist"][ok_t], test["lead"][ok_t], 0.9)
    res["persistence_cqr90"] = coverage_report(pl, ph, y[ok_t], 0.9)
    return res


def evaluate_point_interval(qc: np.ndarray, qt: np.ndarray, cal: dict, test: dict) -> dict[str, Any]:
    """Metrics for a 3-quantile baseline (q05, q50, q95) with CQR at 90 %."""
    scores = np.maximum(qc[:, 0] - cal["y"], cal["y"] - qc[:, 2])
    off = {int(L): conformal_quantile(scores[cal["lead"] == L], 0.10) for L in np.unique(cal["lead"])}
    pooled = conformal_quantile(scores, 0.10)
    o = np.array([off[int(L)] if np.isfinite(off.get(int(L), np.inf)) else pooled for L in test["lead"]])
    lo, hi = qt[:, 0] - o, qt[:, 2] + o
    return {
        "point": point_metrics(qt[:, 1], test["y"]),
        "raw90": coverage_report(qt[:, 0], qt[:, 2], test["y"], 0.9),
        "cqr90": coverage_report(lo, hi, test["y"], 0.9),
        "skill_vs_persistence": float("nan"),
    }


def spatial_diagnostics(data: Phase3Data, preds_cal: dict, preds_test: dict, train_sites: list[int]) -> dict[str, Any]:
    """Skill vs distance to the nearest training site and the e-folding length of SSM residuals."""
    lat, lon = data.raw_static[:, 8], data.raw_static[:, 9]
    out: dict[str, Any] = {"sites": {}}
    series: dict[str, pd.Series] = {}
    for preds in (preds_cal, preds_test):
        s = preds["ssm"]
        med = s["q"][:, 3]
        for site in np.unique(s["site"]).astype(int):
            sel = s["site"] == site
            d_km = float(min(haversine_km(lon[site], lat[site], lon[t], lat[t]) for t in train_sites))
            out["sites"][data.site_ids[site]] = {
                "district": data.districts[site],
                "nearest_training_km": round(d_km, 1),
                "ssm_skill_vs_persistence": skill(med[sel], s["persist"][sel], s["y"][sel]),
                "ssm_rmse": point_metrics(med[sel], s["y"][sel])["rmse"],
                "n": int(sel.sum()),
            }
            day = (s["t0"][sel] + s["lead"][sel]).astype(int)
            resid = pd.Series(s["y"][sel] - med[sel]).groupby(day).mean()
            series[data.site_ids[site]] = resid
    coords = pd.DataFrame({"lat": lat, "lon": lon}, index=data.site_ids)
    raw = correlation_length_km(series, coords, min_overlap=15)
    common = correlation_length_km(series, coords, min_overlap=15, remove_common=True)
    out["residual_correlation_length_km"] = raw.get("length_km")
    out["residual_correlation_length_km_regional_removed"] = common.get("length_km")
    out["residual_pairs"] = len(raw.get("pairs", []))
    return out


def dr_extra(cal: dict, test: dict) -> dict[str, Any]:
    """Dr-specific comparisons: the FAO-56 rollout and persistence of the FAO-56 state."""
    y, med = test["y"], test["q"][:, 3]
    irrigated = test["irr"] > 0
    return {
        "fao56_rollout": point_metrics(test["prior"], y),
        "skill_vs_fao56_rollout": skill(med, test["prior"], y),
        "skill_vs_state_persistence": skill(med, test["persist"], y),
        "irrigated_windows": {
            "frac": float(irrigated.mean()),
            "model_rmse": point_metrics(med[irrigated], y[irrigated])["rmse"],
            "fao56_rmse": point_metrics(test["prior"][irrigated], y[irrigated])["rmse"],
        },
    }


def _cluster_ids(store: dict[str, np.ndarray]) -> np.ndarray:
    """Bootstrap clusters: site x calendar week of t0 (keeps spatial and temporal dependence inside a cluster)."""
    return store["site"].astype(np.int64) * 10_000 + (store["t0"] // 7).astype(np.int64)


def paired_bootstrap(run_dir: Path, variants: list[str], ref: str = MAIN, n_boot: int = 1000, seed: int = 0) -> dict:
    """95 % cluster-bootstrap intervals of skill differences between ``ref`` and every other variant.

    All variants are scored on identical test cells, so differences are paired. Clusters are
    (site, week) blocks, resampled with replacement (Efron & Tibshirani 1993, block bootstrap).
    """
    common = np.load(run_dir / "test_common.npz")
    meds = {
        v: np.load(run_dir / v / "test_medians.npz") for v in variants if (run_dir / v / "test_medians.npz").exists()
    }
    if ref not in meds:
        return {}
    rng = np.random.default_rng(seed)
    out: dict[str, Any] = {}
    for tgt, refname in (("ssm", "persist"), ("ndmi", "persist"), ("dr", "prior")):
        y, base, cl = common[f"{tgt}_y"], common[f"{tgt}_{refname}"], common[f"{tgt}_cluster"]
        if any(len(m[f"{tgt}_med"]) != len(y) for m in meds.values()):
            raise ValueError(f"{tgt}: stale test_common.npz (cell count differs); delete it and re-run evaluation")
        ok = np.isfinite(y) & np.isfinite(base)
        uniq, inv = np.unique(cl[ok], return_inverse=True)
        k = len(uniq)
        sse_base = np.bincount(inv, (base[ok] - y[ok]) ** 2, minlength=k)
        sse = {v: np.bincount(inv, (m[f"{tgt}_med"][ok] - y[ok]) ** 2, minlength=k) for v, m in meds.items()}
        w = rng.multinomial(k, np.full(k, 1.0 / k), size=n_boot).astype(np.float64)  # (n_boot, k)
        base_b = w @ sse_base
        skill_b = {v: 1.0 - (w @ e) / base_b for v, e in sse.items()}
        res = {}
        for v in meds:
            if v == ref:
                continue
            d = skill_b[ref] - skill_b[v]
            res[v] = {
                "delta_skill": float(np.mean(d)),
                "ci95": [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))],
            }
        res["_skill_ci95"] = {
            v: [float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))] for v, b in skill_b.items()
        }
        res["_clusters"] = int(k)
        out[tgt] = res
    return out


# =============================================================================== orchestration
def _save_model(path: Path, model: STFusionNet, data: Phase3Data, name: str, hist: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "variant": name,
            "config": model.cfg.to_dict(),
            "state_dict": model.state_dict(),
            "normalizer": data.normalizer.to_json(),
            "history": hist,
        },
        path,
    )


def _load_model(path: Path, data: Phase3Data) -> tuple[STFusionNet, dict]:
    ck = torch.load(path, map_location=data.device, weights_only=False)
    model = STFusionNet(ModelConfig(**ck["config"]), data.normalizer).to(data.device)
    model.load_state_dict(ck["state_dict"])
    return model, ck["history"]


def _summarise(metrics: dict[str, Any]) -> dict[str, float]:
    s, n, d = metrics["ssm"], metrics["ndmi"], metrics["dr"]
    row = {
        "ssm_rmse": s["point"]["rmse"],
        "ssm_r": s["point"]["r"],
        "ssm_skill": s["skill_vs_persistence"],
        "ssm_cov90": s["intervals"]["0.9"]["cqr"]["coverage"],
        "ssm_width90": s["intervals"]["0.9"]["cqr"]["width"],
        "ssm_is90": s["intervals"]["0.9"]["cqr"]["interval_score"],
        "ndmi_rmse": n["point"]["rmse"],
        "ndmi_skill": n["skill_vs_persistence"],
        "ndmi_cov90": n["intervals"]["0.9"]["cqr"]["coverage"],
        "dr_rmse": d["point"]["rmse"],
        "dr_skill_vs_fao56": d["extra"]["skill_vs_fao56_rollout"],
        "dr_cov90": d["intervals"]["0.9"]["cqr"]["coverage"],
        "impossible_depletion_mm": metrics["physics"]["impossible_depletion_mm"],
        "abs_residual_mm": metrics["physics"]["mean_abs_residual_mm"],
        "scenario_accounting_mm": metrics["scenario"]["mean_water_accounting_error_mm"],
        "scenario_ssm_up": metrics["scenario"]["frac_ssm_increases"],
    }
    return {k: (round(v, 4) if isinstance(v, float) and np.isfinite(v) else v) for k, v in row.items()}


def run_variant(name: str, data: Phase3Data, rows: dict, exp: ExperimentConfig) -> dict[str, Any]:
    run = exp.run_dir / exp.tag() / name
    ckpt = run / "model.pt"
    if exp.reuse and exp.reuse_metrics and (run / "metrics.json").exists() and ckpt.exists():
        log.info("%s: reusing saved metrics", name)
        return json.loads((run / "metrics.json").read_text(encoding="utf-8"))
    if exp.reuse and ckpt.exists():
        model, hist = _load_model(ckpt, data)
        log.info("%s: reusing %s", name, ckpt)
    else:
        model, hist = train_variant(name, data, rows, exp)
        _save_model(ckpt, model, data, name, hist)
    t = time.perf_counter()
    pc = predict(model, data, rows["cal"], exp)
    pt = predict(model, data, rows["test"], exp)
    metrics: dict[str, Any] = {
        "variant": name,
        "label": VARIANTS[name]["label"],
        "history": hist,
        "parameters": hist.get("parameters"),
        "train_seconds": hist.get("seconds"),
    }
    for tgt in ("ssm", "ndmi", "dr"):
        metrics[tgt] = evaluate_quantiles(pc[tgt], pt[tgt], data.site_ids, data.districts)
    metrics["dr"]["extra"] = dr_extra(pc["dr"], pt["dr"])
    metrics["physics"] = pt["physics"]
    metrics["capillary_rise_by_site"] = pt["capillary_rise_by_site"]
    metrics["scenario"] = scenario_response(model, data, rows["test"])
    plan_pred = predict(model, data, rows["test"], exp, mode="oracle_plan")
    metrics["physics_oracle_plan"] = plan_pred["physics"]
    metrics["oracle_plan_ssm"] = point_metrics(plan_pred["ssm"]["q"][:, 3], plan_pred["ssm"]["y"])
    # scenario accuracy: depletion when the irrigation plan is known (the Phase 4 prescription setting)
    metrics["oracle_plan_dr"] = {
        "model": point_metrics(plan_pred["dr"]["q"][:, 3], plan_pred["dr"]["y"]),
        "fao56_rollout_with_plan": point_metrics(plan_pred["dr"]["prior"], plan_pred["dr"]["y"]),
        "skill_vs_rollout_with_plan": skill(plan_pred["dr"]["q"][:, 3], plan_pred["dr"]["prior"], plan_pred["dr"]["y"]),
    }
    metrics["cal_point"] = {t: point_metrics(pc[t]["q"][:, 3], pc[t]["y"]) for t in ("ssm", "ndmi", "dr")}
    metrics["cal_dr_skill_vs_fao56"] = skill(pc["dr"]["q"][:, 3], pc["dr"]["prior"], pc["dr"]["y"])
    if model.cfg.use_sar:
        metrics["wcm"] = {"A": model.wcm.A.item(), "B": model.wcm.B.item(), "A_prior": 0.0950, "B_prior": 0.5513}
    if name == MAIN:
        pw = predict(model, data, rows["test"], exp, mode="perfect_weather")
        metrics["perfect_weather"] = {
            "ssm": point_metrics(pw["ssm"]["q"][:, 3], pw["ssm"]["y"]),
            "dr": point_metrics(pw["dr"]["q"][:, 3], pw["dr"]["y"]),
            "ndmi": point_metrics(pw["ndmi"]["q"][:, 3], pw["ndmi"]["y"]),
        }
        metrics["spatial"] = spatial_diagnostics(data, pc, pt, data.sites_where(list(exp.train_folds)))
        metrics["scenario_example"] = scenario_example(model, data, rows["test"])
        idx = np.random.default_rng(0).choice(len(pt["ssm"]["y"]), min(400_000, len(pt["ssm"]["y"])), replace=False)
        np.savez_compressed(
            run / "preds_test_sample.npz",
            **{f"ssm_{k}": v[idx] for k, v in pt["ssm"].items()},
            **{f"ndmi_{k}": v for k, v in pt["ndmi"].items()},
            **{f"dr_{k}": v[:400_000] for k, v in pt["dr"].items()},
            cqr_ssm=np.array(json.dumps(metrics["ssm"]["cqr"])),
        )
    np.savez_compressed(
        run / "test_medians.npz",
        ssm_med=pt["ssm"]["q"][:, 3].astype(np.float32),
        ndmi_med=pt["ndmi"]["q"][:, 3].astype(np.float32),
        dr_med=pt["dr"]["q"][:, 3].astype(np.float32),
    )
    common = exp.run_dir / exp.tag() / "test_common.npz"
    if not common.exists():
        np.savez_compressed(
            common,
            **{f"{t}_y": pt[t]["y"] for t in ("ssm", "ndmi", "dr")},
            **{f"{t}_persist": pt[t]["persist"] for t in ("ssm", "ndmi", "dr")},
            dr_prior=pt["dr"]["prior"],
            **{f"{t}_cluster": _cluster_ids(pt[t]) for t in ("ssm", "ndmi", "dr")},
        )
    metrics["summary"] = _summarise(metrics)
    metrics["eval_seconds"] = round(time.perf_counter() - t, 1)
    (run / "metrics.json").write_text(json.dumps(metrics, indent=1, default=float), encoding="utf-8")
    log.info("%s summary: %s", name, metrics["summary"])
    del model
    torch.cuda.empty_cache()
    return metrics


def run_baselines(data: Phase3Data, rows: dict, exp: ExperimentConfig) -> dict[str, Any]:
    run = exp.run_dir / exp.tag() / "baselines"
    path = run / "metrics.json"
    if exp.reuse and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    t = time.perf_counter()
    tr = collect_tabular(data, rows["gbm"], exp)
    ca = collect_tabular(data, rows["cal"], exp)
    te = collect_tabular(data, rows["test"], exp)
    gbm = gbm_baseline(tr, ca, te, exp)
    out: dict[str, Any] = {"gbm": {}, "persistence": {}, "fao56_rollout": {}}
    for tgt in ("ssm", "ndmi", "dr"):
        out["gbm"][tgt] = evaluate_point_interval(gbm[tgt]["q_cal"], gbm[tgt]["q_test"], ca[tgt], te[tgt])
    # persistence (last observation / last FAO-56 state) and the FAO-56 rollout, residual-conformal at 90 %
    pers_idx = {"ssm": TAB_FEATURES.index("ssm_last"), "ndmi": TAB_FEATURES.index("ndmi_last")}
    for tgt, j in pers_idx.items():
        pc, pt = ca[tgt]["X"][:, j], te[tgt]["X"][:, j]
        okc, okt = np.isfinite(pc), np.isfinite(pt)
        rc = ResidualConformal().fit(pc[okc], ca[tgt]["y"][okc], ca[tgt]["lead"][okc])
        lo, hi = rc.interval(pt[okt], te[tgt]["lead"][okt], 0.9)
        out["persistence"][tgt] = {
            "point": point_metrics(pt, te[tgt]["y"]),
            "cqr90": coverage_report(lo, hi, te[tgt]["y"][okt], 0.9),
            "available": float(okt.mean()),
        }
        out["gbm"][tgt]["skill_vs_persistence"] = skill(gbm[tgt]["q_test"][:, 1], pt, te[tgt]["y"])
    j_dr, j_prior = TAB_FEATURES.index("dr_rel0"), TAB_FEATURES.index("prior_dr_rel")
    for name, j in (("persistence", j_dr), ("fao56_rollout", j_prior)):
        pc, pt = ca["dr"]["X"][:, j] * ca["dr"]["taw"], te["dr"]["X"][:, j] * te["dr"]["taw"]
        rc = ResidualConformal().fit(pc, ca["dr"]["y"], ca["dr"]["lead"])
        lo, hi = rc.interval(pt, te["dr"]["lead"], 0.9)
        out[name]["dr"] = {
            "point": point_metrics(pt, te["dr"]["y"]),
            "cqr90": coverage_report(lo, hi, te["dr"]["y"], 0.9),
        }
    out["gbm"]["dr"]["skill_vs_fao56"] = skill(
        gbm["dr"]["q_test"][:, 1], te["dr"]["X"][:, j_prior] * te["dr"]["taw"], te["dr"]["y"]
    )
    out["seconds"] = round(time.perf_counter() - t, 1)
    run.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    log.info("baselines done in %.0f s", out["seconds"])
    return out


def ablation_table(results: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Publication table (Markdown) and rows (CSV) of the ablation ladder and baselines."""
    V, B = results["variants"], results["baselines"]
    pb = results.get("paired_bootstrap", {})

    def f(x: Any, nd: int = 3, signed: bool = False) -> str:
        if x is None or (isinstance(x, float) and not np.isfinite(x)):
            return "–"
        return f"{x:+.{nd}f}" if signed else f"{x:.{nd}f}"

    def ci(tgt: str, v: str) -> str:
        c = pb.get(tgt, {}).get("_skill_ci95", {}).get(v)
        return f" [{c[0]:+.3f}, {c[1]:+.3f}]" if c else ""

    rows: list[dict[str, Any]] = []
    rows.append(
        {
            "model": "Persistence (last observation / FAO-56 state)",
            "ssm_rmse": B["persistence"]["ssm"]["point"]["rmse"],
            "ssm_skill": 0.0,
            "ndmi_rmse": B["persistence"]["ndmi"]["point"]["rmse"],
            "ndmi_skill": 0.0,
            "dr_rmse": B["persistence"]["dr"]["point"]["rmse"],
            "dr_skill_fao": None,
            "cov_ssm": B["persistence"]["ssm"]["cqr90"]["coverage"],
            "cov_ndmi": B["persistence"]["ndmi"]["cqr90"]["coverage"],
            "cov_dr": B["persistence"]["dr"]["cqr90"]["coverage"],
            "is_ssm": B["persistence"]["ssm"]["cqr90"]["interval_score"],
            "accounting": None,
            "params": 0,
        }
    )
    rows.append(
        {
            "model": "FAO-56 dual-Kc rollout under the forecast",
            "ssm_rmse": None,
            "ssm_skill": None,
            "ndmi_rmse": None,
            "ndmi_skill": None,
            "dr_rmse": B["fao56_rollout"]["dr"]["point"]["rmse"],
            "dr_skill_fao": 0.0,
            "cov_ssm": None,
            "cov_ndmi": None,
            "cov_dr": B["fao56_rollout"]["dr"]["cqr90"]["coverage"],
            "is_ssm": None,
            "accounting": 0.0,
            "params": 0,
        }
    )
    g = B["gbm"]
    rows.append(
        {
            "model": "Quantile gradient boosting (29 features)",
            "ssm_rmse": g["ssm"]["point"]["rmse"],
            "ssm_skill": g["ssm"].get("skill_vs_persistence"),
            "ndmi_rmse": g["ndmi"]["point"]["rmse"],
            "ndmi_skill": g["ndmi"].get("skill_vs_persistence"),
            "dr_rmse": g["dr"]["point"]["rmse"],
            "dr_skill_fao": g["dr"].get("skill_vs_fao56"),
            "cov_ssm": g["ssm"]["cqr90"]["coverage"],
            "cov_ndmi": g["ndmi"]["cqr90"]["coverage"],
            "cov_dr": g["dr"]["cqr90"]["coverage"],
            "is_ssm": g["ssm"]["cqr90"]["interval_score"],
            "accounting": None,
            "params": None,
        }
    )
    for k in VARIANTS:
        if k not in V:
            continue
        m = V[k]
        rows.append(
            {
                "model": VARIANTS[k]["label"],
                "key": k,
                "ssm_rmse": m["ssm"]["point"]["rmse"],
                "ssm_skill": m["ssm"]["skill_vs_persistence"],
                "ndmi_rmse": m["ndmi"]["point"]["rmse"],
                "ndmi_skill": m["ndmi"]["skill_vs_persistence"],
                "dr_rmse": m["dr"]["point"]["rmse"],
                "dr_skill_fao": m["dr"]["extra"]["skill_vs_fao56_rollout"],
                "cov_ssm": m["ssm"]["intervals"]["0.9"]["cqr"]["coverage"],
                "cov_ndmi": m["ndmi"]["intervals"]["0.9"]["cqr"]["coverage"],
                "cov_dr": m["dr"]["intervals"]["0.9"]["cqr"]["coverage"],
                "is_ssm": m["ssm"]["intervals"]["0.9"]["cqr"]["interval_score"],
                "accounting": m["scenario"]["mean_water_accounting_error_mm"],
                "params": m.get("parameters") or m.get("history", {}).get("parameters"),
            }
        )
    head = (
        "| Model | SSM RMSE | SSM skill vs persistence [95 % CI] | NDMI-res. RMSE | NDMI skill | Dr RMSE (mm) | "
        "Dr skill vs FAO-56 | 90 % CQR coverage SSM / NDMI / Dr | SSM interval score | Counterfactual accounting (mm) |\n"
        "|---|---|---|---|---|---|---|---|---|---|\n"
    )
    body = ""
    for r in rows:
        k = r.get("key")
        cov = " / ".join(f(r[c]) for c in ("cov_ssm", "cov_ndmi", "cov_dr"))
        body += (
            f"| {r['model']} | {f(r['ssm_rmse'])} | {f(r['ssm_skill'], signed=True)}{ci('ssm', k) if k else ''} | "
            f"{f(r['ndmi_rmse'], 4)} | {f(r['ndmi_skill'], signed=True)} | {f(r['dr_rmse'], 1)} | "
            f"{f(r['dr_skill_fao'], signed=True)} | {cov} | {f(r['is_ssm'])} | {f(r['accounting'], 2)} |\n"
        )
    return head + body, rows


def cross_conformal(exp: ExperimentConfig, variant: str = MAIN) -> dict[str, Any]:
    """Cross-fitted conformal calibration over all 8 non-test districts, with a 4-model ensemble.

    Single-fold CQR calibrates on two districts, which are not exchangeable with two other districts. Here:
    * one model is trained per CV fold, each on the other three folds (18 sites);
    * each model predicts its own held-out fold, giving out-of-fold (OOF) conformity scores;
    * pooled, these scores cover 8 districts for calibration;
    * test quantiles are averaged across the 4 models (quantile averaging keeps them monotone);
    * the pooled OOF offsets are added per lead day (cross-conformal, Vovk 2015; CV+ of Barber et al. 2021).
    The OOF metrics on folds 0, 2 and 3 are also a design-blind cross-validation: those districts were never
    used to evaluate any modelling choice.
    """
    clay = exp.clay_dir if VARIANTS[variant]["model"].get("use_clay") else None
    data = Phase3Data(StoreConfig(), device="cuda", clay_dir=clay)
    test_rows = data.anchor_rows(data.sites_where([-1]), frac=exp.eval_frac, seed=3)
    base = exp.run_dir / exp.tag()
    oof: dict[str, dict[str, list]] = {t: defaultdict(list) for t in ("ssm", "ndmi", "dr")}
    q_test: dict[str, list[np.ndarray]] = {t: [] for t in ("ssm", "ndmi", "dr")}
    ref_test: dict[str, Any] = {}
    folds_out: dict[str, Any] = {}
    for f in (0, 1, 2, 3):
        train_sites = data.sites_where([g for g in (0, 1, 2, 3) if g != f])
        fold_sites = data.sites_where([f])
        data.fit_normalizer(train_sites)
        rows = {
            "train": data.anchor_rows(train_sites),
            "val": data.anchor_rows(fold_sites, frac=0.15, seed=1),
        }
        ckpt = base / "crossfit" / f"fold{f}" / variant / "model.pt"
        main_ckpt = base / variant / "model.pt"
        if f == 1 and not ckpt.exists() and main_ckpt.exists() and tuple(exp.train_folds) == (0, 2, 3):
            saved = torch.load(main_ckpt, map_location="cpu", weights_only=False)["config"]
            wanted = ModelConfig(**(VARIANTS[variant]["model"] | exp.model_overrides)).to_dict()
            if ModelConfig(**saved).to_dict() == wanted:  # primary model: holds out fold 1, trains on 0, 2, 3
                ckpt = main_ckpt
        if (exp.reuse and ckpt.exists()) or ckpt == main_ckpt:
            model, hist = _load_model(ckpt, data)
        else:
            model, hist = train_variant(variant, data, rows, exp)
            _save_model(ckpt, model, data, variant, hist)
        po = predict(model, data, data.anchor_rows(fold_sites, frac=exp.eval_frac, seed=2), exp)
        pt = predict(model, data, test_rows, exp)
        for t in ("ssm", "ndmi", "dr"):
            for k in ("q", "y", "lead", "persist"):
                oof[t][k].append(po[t][k])
            if t == "dr":
                oof[t]["prior"].append(po[t]["prior"])
            q_test[t].append(pt[t]["q"])
        if not ref_test:
            ref_test = pt
        folds_out[str(f)] = {
            "districts": sorted({data.districts[i] for i in fold_sites}),
            "design_blind": f != 1,
            "ssm_skill_vs_persistence": skill(po["ssm"]["q"][:, 3], po["ssm"]["persist"], po["ssm"]["y"]),
            "ndmi_skill_vs_persistence": skill(po["ndmi"]["q"][:, 3], po["ndmi"]["persist"], po["ndmi"]["y"]),
            "dr_skill_vs_fao56": skill(po["dr"]["q"][:, 3], po["dr"]["prior"], po["dr"]["y"]),
            "ssm_rmse": point_metrics(po["ssm"]["q"][:, 3], po["ssm"]["y"])["rmse"],
            "dr_rmse": point_metrics(po["dr"]["q"][:, 3], po["dr"]["y"])["rmse"],
            "test_ssm_skill": skill(pt["ssm"]["q"][:, 3], pt["ssm"]["persist"], pt["ssm"]["y"]),
        }
        log.info("cross-fit fold %d: %s", f, folds_out[str(f)])
        del model
        torch.cuda.empty_cache()
    out: dict[str, Any] = {"variant": variant, "folds": folds_out, "targets": {}}
    for t in ("ssm", "ndmi", "dr"):
        cal = {k: np.concatenate(v) for k, v in oof[t].items()}
        qe = np.mean(np.stack(q_test[t]), axis=0)  # quantile averaging across the 4 fold models
        test = {k: ref_test[t][k] for k in ("y", "lead", "persist", "crop", "site")} | {"q": qe}
        res = evaluate_quantiles(cal, test, data.site_ids, data.districts)
        # the deployed configuration: the primary single model (fold 1) with the pooled cross-conformal offsets
        single = {k: ref_test[t][k] for k in ("y", "lead", "persist", "crop", "site")} | {"q": q_test[t][1]}
        res_single = evaluate_quantiles(cal, single, data.site_ids, data.districts)
        res["deployed_single_model"] = {
            "intervals": res_single["intervals"],
            "skill_vs_persistence": res_single["skill_vs_persistence"],
            "point": res_single["point"],
        }
        if t == "dr":
            res["extra"] = {
                "skill_vs_fao56_rollout": skill(qe[:, 3], ref_test["dr"]["prior"], test["y"]),
                "fao56_rollout": point_metrics(ref_test["dr"]["prior"], test["y"]),
            }
        res["n_calibration"] = len(cal["y"])
        out["targets"][t] = res
    blind = [v for v in folds_out.values() if v["design_blind"]]
    out["design_blind_cv"] = {
        k: {"mean": float(np.mean([b[k] for b in blind])), "sd": float(np.std([b[k] for b in blind], ddof=1))}
        for k in ("ssm_skill_vs_persistence", "ndmi_skill_vs_persistence", "dr_skill_vs_fao56")
    }
    path = base / "crossfit" / "metrics.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    log.info("cross-conformal: %s", {t: out["targets"][t]["intervals"]["0.9"] for t in out["targets"]})
    return out


def leakage_audit(data: Phase3Data, rows: dict, n: int = 50) -> dict[str, Any]:
    """Causality on gathered tensors plus split disjointness."""
    flags = []
    g = torch.Generator(device=data.device).manual_seed(11)
    for _ in range(n):
        idx = rows["test"][torch.randint(len(rows["test"]), (8,), device=data.device, generator=g)]
        z = torch.zeros(8, dtype=torch.long, device=data.device)
        flags.append(all(audit_batch(data.gather(idx, z, z), data, idx).values()))
    sites = {k: set(data.anchor_site[v].tolist()) for k, v in rows.items()}
    return {
        "batches_passing": int(sum(flags)),
        "batches": n,
        "train_test_sites_disjoint": not (sites["train"] & sites["test"]),
        "train_cal_sites_disjoint": not (sites["train"] & sites["cal"]),
        "cal_test_sites_disjoint": not (sites["cal"] & sites["test"]),
    }


def run(exp: ExperimentConfig) -> dict[str, Any]:
    exp.out_dir.mkdir(parents=True, exist_ok=True)
    clay = exp.clay_dir if any(VARIANTS[v]["model"].get("use_clay") for v in exp.variants) else None
    data = Phase3Data(StoreConfig(), device="cuda", clay_dir=clay)
    rows = make_splits(data, exp)
    data.fit_normalizer(data.sites_where(list(exp.train_folds)))
    results: dict[str, Any] = {
        "protocol": exp.protocol,
        "experiment": {k: (str(v) if isinstance(v, Path) else v) for k, v in asdict(exp).items()},
        "splits": {k: len(v) for k, v in rows.items()},
        "sites": {
            "train": [data.site_ids[i] for i in data.sites_where(list(exp.train_folds))],
            "cal": [data.site_ids[i] for i in data.sites_where(list(exp.cal_folds))],
            "test": [data.site_ids[i] for i in data.sites_where(list(exp.test_folds))],
        },
        "leakage": leakage_audit(data, rows),
        "site_ids": data.site_ids,
        "districts": data.districts,
        "variants": {},
    }
    log.info("splits %s | leakage %s", results["splits"], results["leakage"])
    if exp.baselines:
        results["baselines"] = run_baselines(data, rows, exp)
    for name in exp.variants:
        results["variants"][name] = run_variant(name, data, rows, exp)
    done = [v for v in VARIANTS if (exp.run_dir / exp.tag() / v / "metrics.json").exists()]
    for v in done:  # include variants evaluated in earlier invocations (e.g. a separate Clay run)
        if v not in results["variants"]:
            results["variants"][v] = json.loads(
                (exp.run_dir / exp.tag() / v / "metrics.json").read_text(encoding="utf-8")
            )
    results["paired_bootstrap"] = paired_bootstrap(exp.run_dir / exp.tag(), done)
    out = exp.out_dir / f"metrics_{exp.tag()}.json"
    slim = json.loads(json.dumps(results, default=float))
    for v in slim["variants"].values():
        v.pop("history", None)
    out.write_text(json.dumps(slim, indent=1), encoding="utf-8")
    if "baselines" in slim:
        md, table_rows = ablation_table(slim)
        (exp.out_dir / f"ablation_{exp.tag()}.md").write_text(md, encoding="utf-8")
        pd.DataFrame(table_rows).to_csv(exp.out_dir / f"ablation_{exp.tag()}.csv", index=False)
        from evenfield.viz.phase3_figure import render_calibration_plot, render_phase3_figure

        render_phase3_figure(slim, exp.run_dir / exp.tag(), exp.out_dir / f"phase3_diagnostic_{exp.tag()}.png")
        render_calibration_plot(slim, exp.out_dir / f"phase3_calibration_{exp.tag()}.png")
    log.info("wrote %s", out)
    return slim


def main() -> int:
    ap = argparse.ArgumentParser(description="Train, ablate and evaluate ST-FusionNet (Phase 3)")
    ap.add_argument("--variants", default="all", help="comma-separated keys or 'all'")
    ap.add_argument("--protocol", default="spatial", choices=["spatial", "spatiotemporal"])
    ap.add_argument("--steps", type=int, default=ExperimentConfig.steps)
    ap.add_argument("--batch", type=int, default=ExperimentConfig.batch)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--reuse", action="store_true", help="reuse trained checkpoints and cached baselines")
    ap.add_argument("--d-model", type=int, default=ModelConfig.d_model)
    ap.add_argument("--dr-head", default=ModelConfig.dr_head, choices=["gated", "residual"])
    ap.add_argument("--dr-decoupled", action="store_true", help="Dr median trained only by the tau = 0.5 loss")
    ap.add_argument("--name", default="", help="run-name suffix for exploratory runs")
    ap.add_argument("--test-fold", type=int, default=-1, help="-1 = held-out districts; 0-3 = design-blind CV fold")
    ap.add_argument("--cal-fold", type=int, default=1)
    ap.add_argument("--no-baselines", action="store_true")
    ap.add_argument(
        "--temporal-split",
        default=ExperimentConfig.temporal_split,
        help="spatiotemporal protocol: every training and calibration target precedes this date (YYYY-MM-DD)",
    )
    ap.add_argument(
        "--cross-conformal", action="store_true", help="cross-fit 4 fold models and calibrate on 8 districts"
    )
    args = ap.parse_args()
    configure_logging()
    variants = tuple(VARIANTS) if args.variants == "all" else tuple(args.variants.split(","))
    exp = ExperimentConfig(
        variants=variants,
        protocol=args.protocol,
        steps=args.steps,
        batch=args.batch,
        seed=args.seed,
        reuse=args.reuse,
        model_overrides={"d_model": args.d_model, "dr_head": args.dr_head, "dr_median_decoupled": args.dr_decoupled},
        name=args.name,
        test_folds=(args.test_fold,),
        cal_folds=(args.cal_fold,),
        train_folds=tuple(f for f in (0, 1, 2, 3) if f not in (args.test_fold, args.cal_fold)),
        baselines=not args.no_baselines,
        temporal_split=args.temporal_split,
    )
    if args.cross_conformal:
        cross_conformal(exp, variants[0])
    else:
        run(exp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
