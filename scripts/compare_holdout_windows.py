"""Score the spatial-protocol model on the spatiotemporal test window.

The spatiotemporal holdout (``train_and_ablate --protocol spatiotemporal``) tests on Rabi 2025-26 in the test
districts with every training and calibration target before 2025-10-01. Its skill mixes two effects: an unseen
season and a harder (dense-canopy) test window. This script scores the spatial-protocol model, which trained on all
seasons in other districts, on exactly the same test cells (CQR calibrated on its own fold-1 calibration rows), so
the cost of an unseen season can be read on a like-for-like basis.

    python scripts/compare_holdout_windows.py

Writes ``outputs/phase3/same_window_spatial_model.json``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from evenfield.models.tensor_store import Phase3Data, StoreConfig
from evenfield.models.train_and_ablate import (
    MAIN,
    ExperimentConfig,
    _load_model,
    dr_extra,
    evaluate_quantiles,
    make_splits,
    predict,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    exp_sp = ExperimentConfig(protocol="spatial")
    exp_st = ExperimentConfig(protocol="spatiotemporal")
    ckpt = exp_sp.run_dir / exp_sp.tag() / MAIN / "model.pt"
    st_path = exp_st.out_dir / f"metrics_{exp_st.tag()}.json"
    if not ckpt.exists() or not st_path.exists():
        print(f"needs {ckpt} and {st_path}: run the spatial ablation and the spatiotemporal holdout first")
        return 1
    data = Phase3Data(StoreConfig(), device="cuda")
    rows_sp, rows_st = make_splits(data, exp_sp), make_splits(data, exp_st)
    data.fit_normalizer(data.sites_where(list(exp_sp.train_folds)))
    model, _ = _load_model(ckpt, data)
    pc = predict(model, data, rows_sp["cal"], exp_sp)
    pt = predict(model, data, rows_st["test"], exp_st)
    st = json.loads(st_path.read_text(encoding="utf-8"))["variants"][MAIN]
    out: dict = {"spatial_model_on_spatiotemporal_test": {}, "spatiotemporal_model": {}, "splits": {}}
    for t in ("ssm", "ndmi", "dr"):
        m = evaluate_quantiles(pc[t], pt[t], data.site_ids, data.districts)
        out["spatial_model_on_spatiotemporal_test"][t] = {
            "rmse": m["point"]["rmse"],
            "skill_vs_persistence": m["skill_vs_persistence"],
            "cqr90_coverage": m["intervals"]["0.9"]["cqr"]["coverage"],
            "n": len(pt[t]["y"]),
        }
        out["spatiotemporal_model"][t] = {
            "rmse": st[t]["point"]["rmse"],
            "skill_vs_persistence": st[t]["skill_vs_persistence"],
            "cqr90_coverage": st[t]["intervals"]["0.9"]["cqr"]["coverage"],
            "n": int(st[t]["point"]["n"]),
        }
        if out["spatial_model_on_spatiotemporal_test"][t]["n"] != out["spatiotemporal_model"][t]["n"]:
            print(f"{t}: test cells differ between the two evaluations")
            return 1
    out["spatial_model_on_spatiotemporal_test"]["dr"]["skill_vs_fao56"] = dr_extra(pc["dr"], pt["dr"])[
        "skill_vs_fao56_rollout"
    ]
    out["spatiotemporal_model"]["dr"]["skill_vs_fao56"] = st["dr"]["extra"]["skill_vs_fao56_rollout"]
    out["splits"] = {
        "spatial_train": len(rows_sp["train"]),
        "spatiotemporal_train": len(rows_st["train"]),
        "test": len(rows_st["test"]),
    }
    path = exp_st.out_dir / "same_window_spatial_model.json"
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    for name, res in (
        ("spatial model", out["spatial_model_on_spatiotemporal_test"]),
        ("spatiotemporal model", out["spatiotemporal_model"]),
    ):
        print(
            f"{name:22s} SSM skill {res['ssm']['skill_vs_persistence']:+.3f} · NDMI skill "
            f"{res['ndmi']['skill_vs_persistence']:+.3f} · Dr skill vs FAO-56 {res['dr']['skill_vs_fao56']:+.3f} · "
            f"90 % coverage {res['ssm']['cqr90_coverage']:.3f} / {res['ndmi']['cqr90_coverage']:.3f} / "
            f"{res['dr']['cqr90_coverage']:.3f}"
        )
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
