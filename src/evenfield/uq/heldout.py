"""Held-out evaluation of the joint samples on Phase 2 dataset sites (v2, WP3).

* :func:`site_forecasts` runs a :class:`~evenfield.engine.field_forecast.FieldForecaster` (any checkpoints)
  on a dataset site for many anchor rows at once and returns conformalised depletion quantiles.
* :func:`pit_correlation` estimates the copula correlations: normal scores of the PIT of the reanalysis
  target under the model's lead-1 quantiles, correlated between patch pairs by distance.
* :func:`score_site` builds the joint samples for each anchor and scores the three couplings with the energy
  and variogram scores, chip by chip.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch
from scipy.stats import norm

from evenfield.decision.simulator import FieldInputs, load_field_inputs, surface_state
from evenfield.engine.field_forecast import CHIPS, FieldForecaster
from evenfield.models.tensor_store import DC, EPOCH, FC, Phase3Data, StoreConfig
from evenfield.uq import joint
from evenfield.uq.scores import energy_score, variogram_score, variogram_score_gpu

INTERIOR = 32


def tile_chips(a: np.ndarray, n_rows: int) -> np.ndarray:
    """(n_rows * 16, L, 8, 8, ...) chip outputs -> (n_rows, L, 32, 32, ...)."""
    per = a.reshape(n_rows, len(CHIPS), *a.shape[1:])
    out = np.zeros((n_rows, a.shape[1], INTERIOR, INTERIOR, *a.shape[4:]), dtype=np.float32)
    for k, (r0, c0) in enumerate(CHIPS):
        out[:, :, r0 : r0 + 8, c0 : c0 + 8] = per[:, k]
    return out


def tile_chips2(a: np.ndarray, n_rows: int) -> np.ndarray:
    per = a.reshape(n_rows, len(CHIPS), 8, 8)
    out = np.zeros((n_rows, INTERIOR, INTERIOR), dtype=np.float32)
    for k, (r0, c0) in enumerate(CHIPS):
        out[:, r0 : r0 + 8, c0 : c0 + 8] = per[:, k]
    return out


@torch.no_grad()
def site_forecasts(fcst: FieldForecaster, data: Phase3Data, rows: np.ndarray, batch_rows: int = 8) -> dict:
    """Forecast-mode depletion quantiles (n, 7, 32, 32, 7), conformalised, plus dr0 and TAW (n, 32, 32)."""
    dev = fcst.device
    qs, dr0s, taws = [], [], []
    for i in range(0, len(rows), batch_rows):
        rr = np.asarray(rows[i : i + batch_rows])
        r = torch.tensor(np.repeat(rr, len(CHIPS)), dtype=torch.long, device=dev)
        cr = torch.tensor([c[0] for c in CHIPS] * len(rr), device=dev)
        cc = torch.tensor([c[1] for c in CHIPS] * len(rr), device=dev)
        batch = data.gather(r, cr, cc)
        flag = torch.zeros(len(r), dtype=torch.bool, device=dev)
        outs = []
        with torch.autocast(dev.type, dtype=torch.bfloat16, enabled=dev.type == "cuda"):
            for model in fcst.models:
                outs.append(model(batch, plan=None, plan_given=flag))
        mean = {k: torch.stack([o[k].float() for o in outs]).mean(0).cpu().numpy() for k in ("q_dr", "dr0", "taw")}
        q = tile_chips(mean["q_dr"], len(rr))
        qs.append(np.stack([fcst._calibrate(q[j]) for j in range(len(rr))]))
        dr0s.append(tile_chips2(mean["dr0"], len(rr)))
        taws.append(tile_chips2(mean["taw"], len(rr)))
    return {"q": np.concatenate(qs), "dr0": np.concatenate(dr0s), "taw": np.concatenate(taws)}


@dataclass
class SiteData:
    site_id: str
    district: str
    data: Phase3Data
    inp: FieldInputs  # the 32 x 32 interior patches, row-major
    tensors: dict
    rows: np.ndarray  # anchor rows used
    t0_days: np.ndarray  # days since EPOCH of those rows


def load_site(site_id: str, forecaster: FieldForecaster, every: int = 5) -> SiteData:
    cfg = StoreConfig()
    data = Phase3Data(cfg, device=str(forecaster.device), sites=[site_id])
    data.normalizer = forecaster.normalizer
    tz = dict(np.load(cfg.tensor_dir / f"{site_id}.npz"))
    full = load_field_inputs(cfg.sites_dir / f"{site_id}.nc", cfg.tensor_dir / f"{site_id}.npz")
    pr0, pc0 = (int(v) for v in tz["patch_origin"])
    ny, nx = full.grid_shape
    rr, cc = np.meshgrid(np.arange(INTERIOR) + pr0, np.arange(INTERIOR) + pc0, indexing="ij")
    mask = np.zeros(ny * nx, dtype=bool)
    mask[(rr * nx + cc).ravel()] = True
    inp = full.subset(mask)  # the subset keeps row-major order of the interior
    day_t = tz["day_t"].astype(int)
    anchor_day = data.anchor_day.cpu().numpy().astype(int) if torch.is_tensor(data.anchor_day) else data.anchor_day
    ok = [i for i, d in enumerate(anchor_day) if d + 7 <= day_t[-1] and (d - day_t[0]) >= 31]
    rows = np.array(ok[::every], dtype=int)
    return SiteData(site_id, str(tz["district"]), data, inp, tz, rows, anchor_day[rows])


def targets(site: SiteData, t0_day: int) -> np.ndarray:
    """(7, 1024) reanalysis depletion at leads 1-7 for the interior patches."""
    i = int(np.where(site.tensors["day_t"] == t0_day)[0][0])
    return site.tensors["daily"][i + 1 : i + 8, :, :, DC["dr_det"]].astype(np.float64).reshape(7, -1)


def pit_normal_scores(q: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Normal scores of the PIT of y (P,) under quantiles q (P, 7), with linear tails, clipped to (0.005, 0.995)."""
    levels = np.linspace(0.005, 0.995, 199)
    grid = joint.quantile_function(q, levels)  # (P, 199)
    pit = np.array([np.interp(y[p], grid[p], levels, left=0.005, right=0.995) for p in range(len(y))])
    return norm.ppf(pit)


def pit_correlation(fcst: FieldForecaster, site_ids: list[str], every: int = 5, max_dist_m: float = 800.0) -> dict:
    """Correlation of lead-1 PIT normal scores between patch pairs, by separation distance (40 m patches)."""
    bins = np.array([40, 80, 120, 160, 200, 280, 400, 560, max_dist_m])
    yy, xx = np.meshgrid(np.arange(INTERIOR), np.arange(INTERIOR), indexing="ij")
    pos = np.stack([yy.ravel(), xx.ravel()], 1) * 40.0
    dist = np.sqrt(((pos[:, None] - pos[None]) ** 2).sum(-1))
    rng = np.random.default_rng(7)
    iu = np.triu_indices(len(pos), k=1)
    pick = rng.choice(len(iu[0]), size=60000, replace=False)
    pi, pj, pd_ = iu[0][pick], iu[1][pick], dist[iu][pick]
    sums = {b: [] for b in range(len(bins))}
    for sid in site_ids:
        site = load_site(sid, fcst, every)
        out = site_forecasts(fcst, site.data, site.rows)
        for k, d0 in enumerate(site.t0_days):
            y = targets(site, int(d0))[0]
            z = pit_normal_scores(out["q"][k, 0].reshape(-1, 7), y)
            for b in range(len(bins)):
                lo = 0.0 if b == 0 else bins[b - 1]
                sel = (pd_ > lo) & (pd_ <= bins[b])
                sums[b].append(np.stack([z[pi[sel]], z[pj[sel]]], 1))
    corr = {}
    for b in range(len(bins)):
        if sums[b]:
            zz = np.concatenate(sums[b])
            corr[float(bins[b])] = float(np.corrcoef(zz[:, 0], zz[:, 1])[0, 1])
    return corr


def score_site(
    fcst: FieldForecaster,
    site: SiteData,
    sampler,
    cfg: joint.SampleConfig,
    vs_p: float = 0.5,
) -> list[dict]:
    """Energy and variogram scores of the three couplings for every chip and anchor of one site."""
    out = site_forecasts(fcst, site.data, site.rows)
    unit_of = ((np.arange(INTERIOR)[:, None] // 4) * (INTERIOR // 4) + (np.arange(INTERIOR)[None, :] // 4)).ravel()
    rng = np.random.default_rng(cfg.seed)
    use_gpu = torch.cuda.is_available()
    rows = []
    for k, d0 in enumerate(site.t0_days):
        t0_idx = site.inp.day_index(EPOCH + pd.Timedelta(days=int(d0)))
        i = int(np.where(site.tensors["day_t"] == int(d0))[0][0])
        fc = np.stack(
            [site.tensors["forecast"][i + lead, lead - 1, [FC["et0_fc"], FC["precip_fc"]]] for lead in range(1, 8)]
        )
        q = out["q"][k].reshape(7, -1, 7)  # (7, 1024, 7)
        try:
            js = joint.draw(site.inp, t0_idx, fc, q[0], out["dr0"][k].ravel(), unit_of, sampler, cfg, int(d0))
        except ValueError:
            continue  # too few verified forecasts before this day for the weather sampler
        js = joint.run_physics(site.inp, js, surface_state(site.inp, t0_idx), {"none": None})
        cpl = {
            "ecc": joint.ecc(q, js.physics["none"]),
            "independent": joint.independent_coupling(q, cfg.n_samples, rng),
            "comonotone": joint.comonotone_coupling(q, cfg.n_samples),
        }
        y = targets(site, int(d0))  # (7, 1024)
        month = (EPOCH + pd.Timedelta(days=int(d0))).strftime("%Y-%m")
        for c, (r0, c0) in enumerate(CHIPS):
            idx = ((np.arange(8)[:, None] + r0) * INTERIOR + (np.arange(8)[None, :] + c0)).ravel()
            yv = y[:, idx].ravel()
            if not np.isfinite(yv).all():
                continue
            rec = {"site": site.site_id, "district": site.district, "month": month, "t0": int(d0), "chip": c}
            for name, xs in cpl.items():
                xv = xs[:, :, idx].reshape(cfg.n_samples, -1)
                rec[f"es_{name}"] = energy_score(xv, yv)
                vs = variogram_score_gpu(xv, yv, p=vs_p) if use_gpu else variogram_score(xv, yv, p=vs_p)
                rec[f"vs_{name}"] = vs
            rows.append(rec)
    return rows
