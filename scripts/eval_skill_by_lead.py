"""Depletion forecast skill by lead day against both references (docs/farms/DECISIONS.md, M06).

The deployed ensemble's by-lead skill was recorded under ``v1.by_lead.<target>.skill``, which measured skill
against persistence (tomorrow's depletion equals today's), while the only FAO-56 reference recorded was the
whole-ensemble figure. This script re-creates the cross-fitted test predictions exactly as
``train_and_ablate.cross_conformal`` does (the same four fold models, fold normalisers and test rows, with quantile
averaging), checks that the persistence skill by lead reproduces the recorded values, and adds the skill against the
FAO-56 rollout by lead. It writes registry keys that name their reference:

* ``v1.by_lead.<target>.skill_vs_persistence`` for surface moisture, canopy water and root-zone depletion;
* ``v1.by_lead.dr.skill_vs_fao56`` for root-zone depletion.

Usage: python scripts/eval_skill_by_lead.py   (GPU, a few minutes)
"""

from __future__ import annotations

import json
import time

import numpy as np
import torch

from evenfield.core.config import PROJECT_ROOT
from evenfield.models.tensor_store import Phase3Data, StoreConfig
from evenfield.models.train_and_ablate import MAIN, ExperimentConfig, _load_model, predict, skill
from evenfield.registry import Assumptions, Registry

TARGET_NAME = {"ssm": "surface soil moisture", "ndmi": "canopy water (NDMI)", "dr": "root-zone depletion"}


def main() -> int:
    t0 = time.perf_counter()
    exp = ExperimentConfig(reuse=True)
    base = exp.run_dir / exp.tag()
    recorded = json.loads((base / "crossfit" / "metrics.json").read_text(encoding="utf-8"))
    data = Phase3Data(StoreConfig(), device="cuda", clay_dir=None)
    test_rows = data.anchor_rows(data.sites_where([-1]), frac=exp.eval_frac, seed=3)
    q_test: dict[str, list[np.ndarray]] = {t: [] for t in ("ssm", "ndmi", "dr")}
    ref = None
    for f in (0, 1, 2, 3):
        train_sites = data.sites_where([g for g in (0, 1, 2, 3) if g != f])
        data.fit_normalizer(train_sites)
        ckpt = base / "crossfit" / f"fold{f}" / MAIN / "model.pt"
        if not ckpt.exists():  # the primary model holds out fold 1 (train_and_ablate.cross_conformal)
            ckpt = base / MAIN / "model.pt"
        model, _ = _load_model(ckpt, data)
        pt = predict(model, data, test_rows, exp)
        for t in q_test:  # only the median is scored: the mean of the folds' medians is the averaged median
            q_test[t].append(pt[t]["q"][:, 3].copy())
        if ref is None:
            ref = {t: {k: v for k, v in pt[t].items() if k != "q"} for t in pt}
        del model, pt
        torch.cuda.empty_cache()
        print(f"fold {f}: {ckpt.relative_to(PROJECT_ROOT)}", flush=True)
    assert ref is not None
    items: list[dict] = []
    out: dict[str, dict] = {}
    for t in ("ssm", "ndmi", "dr"):
        med = np.mean(np.stack(q_test[t]), axis=0)  # quantile averaging across the four fold models (median)
        y, lead, persist = ref[t]["y"], ref[t]["lead"], ref[t]["persist"]
        leads = sorted(int(v) for v in np.unique(lead))
        vs_p = [skill(med[lead == L], persist[lead == L], y[lead == L]) for L in leads]
        saved = [recorded["targets"][t]["by_lead"][str(L)]["skill_vs_persistence"] for L in leads]
        gap = float(np.nanmax(np.abs(np.array(vs_p) - np.array(saved))))
        if gap > 5e-3:
            raise SystemExit(f"{t}: by-lead persistence skill does not reproduce the recorded values (gap {gap:.4f})")
        out[t] = {"leads": leads, "skill_vs_persistence": vs_p, "recorded_vs_persistence": saved}
        items.append(
            {
                "key": f"v1.by_lead.{t}.skill_vs_persistence",
                "value": [round(v, 4) for v in saved],
                "unit": "",
                "description": f"deployed ensemble, never-seen districts: {TARGET_NAME[t]} skill by lead day (1-7) "
                "against persistence (tomorrow equals today)",
                "interval": None,
            }
        )
        if t == "dr":
            prior = ref[t]["prior"]
            vs_f = [skill(med[lead == L], prior[lead == L], y[lead == L]) for L in leads]
            out[t]["skill_vs_fao56"] = vs_f
            items.append(
                {
                    "key": "v1.by_lead.dr.skill_vs_fao56",
                    "value": [round(v, 4) for v in vs_f],
                    "unit": "",
                    "description": "deployed ensemble, never-seen districts: root-zone depletion skill by lead day "
                    "(1-7) against the FAO-56 rollout",
                    "interval": None,
                }
            )
            overall = skill(med, prior, y)
            out[t]["overall_vs_fao56"] = overall
            print(
                f"dr overall vs FAO-56: {overall:.4f} (recorded {recorded['targets']['dr']['extra']['skill_vs_fao56_rollout']:.4f})"
            )
    written = Registry().record_many(
        items,
        run_id=f"skill-by-lead-{time.strftime('%Y%m%dT%H%M%S')}",
        config=Assumptions().as_config() | {"script": "eval_skill_by_lead"},
    )
    print(json.dumps(out, indent=1, default=float))
    print(f"{len(written)} registry entries written in {time.perf_counter() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
