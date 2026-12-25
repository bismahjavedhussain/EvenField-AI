"""Held-out comparison of joint-sample couplings, as fixed in configs/v2/eval_coupling.yaml (v2, WP3).

1. Copula correlations: normal scores of the PIT of the reanalysis target under the primary model's lead-1
   quantiles, correlated by patch separation on the calibration districts (the primary model never trained on
   them). Writes ``uq.rho.*``.
2. Scores: on the test districts (Hafizabad, Sanghar), the deployed ensemble's calibrated marginals coupled by
   ECC, independently and comonotonically; energy and variogram scores per chip and anchor; paired differences
   with a block bootstrap over site x month. Writes ``uq.heldout.*`` and outputs/v2/uq/heldout_scores.csv.
"""

from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd
import yaml

from evenfield.api.main import load_conformal
from evenfield.core.config import PROJECT_ROOT
from evenfield.engine.field_forecast import DEFAULT_CHECKPOINT, FieldForecaster, default_checkpoints
from evenfield.registry import Registry
from evenfield.uq import heldout, joint
from evenfield.uq.weather_samples import WeatherSampler, build_library

CONFIG = PROJECT_ROOT / "configs" / "v2" / "eval_coupling.yaml"
OUT = PROJECT_ROOT / "outputs" / "v2" / "uq"
CAL_SITES = ["VIHA-01", "VIHA-02", "VIHA-03", "QAMB-01", "QAMB-02", "QAMB-03"]
TEST_SITES = ["HAFI-01", "HAFI-02", "HAFI-03", "SANG-01", "SANG-02", "SANG-03"]


def block_bootstrap(df: pd.DataFrame, col: str, n: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """Mean of ``col`` with a 95 % interval from resampling whole site x month blocks."""
    blocks = [g[col].to_numpy() for _, g in df.groupby(["site", "month"])]
    rng = np.random.default_rng(seed)
    means = []
    for _ in range(n):
        pick = rng.integers(0, len(blocks), len(blocks))
        vals = np.concatenate([blocks[i] for i in pick])
        means.append(vals.mean())
    return float(df[col].mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--every", type=int, default=5, help="use every n-th anchor day")
    ap.add_argument("--rho-every", type=int, default=10)
    args = ap.parse_args()
    cfg_doc = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    reg = Registry()
    run_id = f"eval-coupling-{time.strftime('%Y%m%dT%H%M%S')}"
    OUT.mkdir(parents=True, exist_ok=True)
    conformal = load_conformal()

    # ---- 1. copula correlations on the calibration districts (primary model, out of sample)
    t = time.perf_counter()
    primary = FieldForecaster(checkpoint=DEFAULT_CHECKPOINT, conformal=conformal)
    corr = heldout.pit_correlation(primary, CAL_SITES, every=args.rho_every)
    del primary
    dists = sorted(corr)
    within = [corr[d] for d in dists if d <= 160]  # pairs inside one ~200 m unit
    between = [corr[d] for d in dists if 280 <= d <= 560]  # pairs in different units of one farm
    rho_unit = float(np.clip(np.mean(within), 0.0, 0.99))
    rho_farm = float(np.clip(np.mean(between), 0.0, rho_unit))
    print(f"PIT correlation by distance (m): {json.dumps({int(k): round(v, 3) for k, v in corr.items()})}")
    print(f"rho_unit {rho_unit:.3f}  rho_farm {rho_farm:.3f}  ({time.perf_counter() - t:.0f} s)")
    reg.record_many(
        [
            {"key": "uq.rho.distance_m", "value": dists, "unit": "m", "description": "bin upper edges"},
            {"key": "uq.rho.by_distance", "value": [corr[d] for d in dists], "unit": "", "description": "PIT corr"},
            {"key": "uq.rho_unit", "value": rho_unit, "unit": "", "description": "copula correlation within a unit"},
            {"key": "uq.rho_farm", "value": rho_farm, "unit": "", "description": "copula correlation between units"},
        ],
        run_id=run_id,
        config=cfg_doc,
    )

    # ---- 2. scores on the test districts (deployed ensemble)
    jcfg = cfg_doc["joint_samples"]
    scfg = joint.SampleConfig(
        n_samples=int(jcfg["n_samples"]), rho_unit=rho_unit, rho_farm=rho_farm, seed=int(jcfg["seed"])
    )
    sampler = WeatherSampler(build_library())
    fcst = FieldForecaster(checkpoint=default_checkpoints(), conformal=conformal)
    rows = []
    for sid in TEST_SITES:
        t = time.perf_counter()
        site = heldout.load_site(sid, fcst, every=args.every)
        rows += heldout.score_site(fcst, site, sampler, scfg)
        print(f"{sid}: {len(site.rows)} anchors, {len(rows)} chip-anchors so far ({time.perf_counter() - t:.0f} s)")
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "heldout_scores.csv", index=False)
    items = [{"key": "uq.heldout.n_chip_anchors", "value": len(df), "unit": "", "description": "scored outcomes"}]
    summary = {}
    for score in ("es", "vs"):
        for c in cfg_doc["couplings"]:
            m, lo, hi = block_bootstrap(df, f"{score}_{c}")
            summary[f"{score}_{c}"] = m
            items.append(
                {
                    "key": f"uq.heldout.{score}.{c}",
                    "value": m,
                    "interval": [lo, hi],
                    "unit": "mm" if score == "es" else "mm^0.5 squared",
                    "description": f"mean {score.upper()} of the {c} coupling, held out",
                }
            )
        for ref in ("independent", "comonotone"):
            df[f"d_{score}_{ref}"] = df[f"{score}_ecc"] - df[f"{score}_{ref}"]
            m, lo, hi = block_bootstrap(df, f"d_{score}_{ref}")
            items.append(
                {
                    "key": f"uq.heldout.{score}_diff.ecc_minus_{ref}",
                    "value": m,
                    "interval": [lo, hi],
                    "unit": "",
                    "description": f"ECC minus {ref} {score.upper()} (negative favours ECC)",
                }
            )
        best = min(cfg_doc["couplings"], key=lambda c: summary[f"{score}_{c}"])
        items.append({"key": f"uq.heldout.{score}.best", "value": best, "unit": "", "description": "lowest score"})
    reg.record_many(items, run_id=run_id, config=cfg_doc)
    print(json.dumps({k: round(v, 3) for k, v in summary.items()}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
