"""Phase 3 end-to-end verification.

Steps:
1. Build the patch-level tensor store from the Phase 2 cubes (cached).
2. Extract frozen Clay v1.5 embeddings (cached).
3. Run the automated ablation: train every variant, fit the baselines, conformalise on the calibration
   districts and evaluate on the never-seen test districts.
4. Render the Phase 3 figure and the calibration plot.
5. Print a PASS/FAIL table (non-zero exit code on failure).

Usage:
  python scripts/verify_phase3.py                      # full run (~1.5 h on an RTX 4050 Laptop GPU)
  python scripts/verify_phase3.py --reuse              # reuse trained checkpoints / cached baselines
  python scripts/verify_phase3.py --protocol spatiotemporal --variants pi_fusion
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rich.table import Table  # noqa: E402

from evenfield.core.logging import configure_logging, console  # noqa: E402
from evenfield.models.clay_encoder import CLAY_SHA256  # noqa: E402
from evenfield.models.tensor_store import StoreConfig, build_store  # noqa: E402
from evenfield.models.train_and_ablate import VARIANTS, ExperimentConfig, run  # noqa: E402


def checks_for(results: dict, clay_meta: dict | None) -> list[tuple[str, bool, str]]:
    V, B = results["variants"], results["baselines"]
    out: list[tuple[str, bool, str]] = []
    lk = results["leakage"]
    out.append(
        (
            "Leakage: causal histories/targets and site-disjoint splits",
            lk["batches_passing"] == lk["batches"]
            and lk["train_test_sites_disjoint"]
            and lk["cal_test_sites_disjoint"]
            and lk["train_cal_sites_disjoint"],
            f"{lk['batches_passing']}/{lk['batches']} audited batches; train/cal/test sites disjoint",
        )
    )
    if clay_meta is not None:
        out.append(
            (
                "Clay v1.5 encoder loaded strictly from the verified checkpoint",
                clay_meta.get("checkpoint_sha256") == CLAY_SHA256 and clay_meta.get("encoder_parameters_m", 0) > 300,
                f"{clay_meta.get('encoder_parameters_m')} M parameters; sha256 matches HF LFS; PCA 32-D explains "
                f"{100 * clay_meta.get('explained_variance_total', float('nan')):.1f} %",
            )
        )
    m = V.get("pi_fusion")
    if m is None:
        return out
    s, n, d = m["ssm"], m["ndmi"], m["dr"]
    covs = {t: m[t]["intervals"]["0.9"]["cqr"]["coverage"] for t in ("ssm", "ndmi", "dr")}
    cross = results.get("cross_conformal")
    if cross:  # the deployed intervals: cross-conformal over 8 districts, 4-model ensemble (the API loads these)
        dep = {t: cross["targets"][t]["intervals"]["0.9"]["cqr"]["coverage"] for t in ("ssm", "ndmi", "dr")}
        label = "Deployed (cross-conformal) 90 % intervals cover 85-95 % in never-seen districts"
    else:
        dep, label = covs, "CQR 90 % intervals cover 85-95 % in never-seen districts"
    out.append(
        (
            label,
            all(0.85 <= c <= 0.95 for c in dep.values()),
            " · ".join(f"{t} {c:.3f}" for t, c in dep.items())
            + " (single-fold CQR: "
            + " · ".join(f"{t} {c:.3f}" for t, c in covs.items())
            + ")",
        )
    )
    raw_err = np.mean(
        [abs(m[t]["intervals"][lv]["raw"]["coverage"] - float(lv)) for t in covs for lv in ("0.5", "0.8", "0.9")]
    )
    cqr_err = np.mean(
        [abs(m[t]["intervals"][lv]["cqr"]["coverage"] - float(lv)) for t in covs for lv in ("0.5", "0.8", "0.9")]
    )
    out.append(
        (
            "Calibration under district shift: raw heads vs single-fold CQR (reported, not gated)",
            True,
            f"mean |coverage - nominal| over 3 targets x 3 levels: raw {raw_err:.3f} -> single-fold CQR {cqr_err:.3f}",
        )
    )
    if cross:
        blind = cross.get("design_blind_cv", {})
        out.append(
            (
                "Design-blind cross-validation on districts never used for model choices (reported)",
                True,
                " · ".join(f"{k} {v['mean']:+.3f} ± {v['sd']:.3f}" for k, v in blind.items()),
            )
        )
    out.append(
        (
            "Physics-informed fusion beats persistence (SSM) and the FAO-56 rollout (Dr)",
            s["skill_vs_persistence"] > 0 and d["extra"]["skill_vs_fao56_rollout"] > 0,
            f"SSM skill {s['skill_vs_persistence']:+.3f} (RMSE {s['point']['rmse']:.3f} vs {s['persistence']['rmse']:.3f}); "
            f"Dr skill vs FAO-56 {d['extra']['skill_vs_fao56_rollout']:+.3f} (RMSE {d['point']['rmse']:.1f} mm vs "
            f"{d['extra']['fao56_rollout']['rmse']:.1f} mm); NDMI skill {n['skill_vs_persistence']:+.3f}",
        )
    )
    ladder = [
        k
        for k in ("optical", "optical_sar", "fusion_data", "pi_fusion", "pi_fusion_clay", "pi_fusion_noforecast")
        if k in V
    ]
    out.append(
        (
            "Ablation ladder evaluated (reported, not gated)",
            len(ladder) >= 3,
            " · ".join(f"{k} {V[k]['ssm']['skill_vs_persistence']:+.3f}" for k in ladder)
            + f" · GBM {B['gbm']['ssm'].get('skill_vs_persistence', float('nan')):+.3f} (SSM skill)",
        )
    )
    sc = m["scenario"]
    out.append(
        (
            "Counterfactual irrigation obeys the water balance (accounting error <= 5 mm)",
            sc["mean_water_accounting_error_mm"] <= 5.0,
            f"pi_fusion {sc['mean_water_accounting_error_mm']:.2f} mm"
            + (
                f" vs no physics loss {V['fusion_data']['scenario']['mean_water_accounting_error_mm']:.2f} mm"
                if "fusion_data" in V
                else ""
            ),
        )
    )
    out.append(
        (
            "Counterfactual direction: +75 mm lowers root-zone depletion where it can be refilled",
            sc["frac_dr_decreases_where_refillable"] >= 0.9,
            f"Dr decreases in {100 * sc['frac_dr_decreases_where_refillable']:.1f} % of refillable patches; "
            f"mean ΔDr day 1 {sc['mean_delta_dr_lead1_mm']:.1f} mm, day 7 {sc['mean_delta_dr_lead7_mm']:.1f} mm",
        )
    )
    out.append(
        (
            "Surface SSM response to the +75 mm counterfactual (reported: wet or densely covered soil cannot show a rise)",
            True,
            f"SSM rises in {100 * sc['frac_ssm_increases']:.1f} % of patches; mean ΔSSM day 1 {sc['mean_delta_ssm_lead1']:+.3f}",
        )
    )
    w = m.get("wcm", {})
    out.append(
        (
            "Learned Water Cloud parameters stay physical (reported)",
            0 < w.get("A", -1) < 0.5 and 0 < w.get("B", -1) < 2.0,
            f"A {w.get('A', float('nan')):.4f} (prior 0.0950) · B {w.get('B', float('nan')):.4f} (prior 0.5513)",
        )
    )
    sp = m.get("spatial", {})
    out.append(
        (
            "Residual spatial dependence quantified (reported, not gated)",
            sp.get("residual_pairs", 0) >= 5,
            f"SSM-residual e-folding {sp.get('residual_correlation_length_km', float('nan')):.0f} km raw / "
            f"{sp.get('residual_correlation_length_km_regional_removed', float('nan')):.0f} km regional removed "
            f"({sp.get('residual_pairs', 0)} site pairs)",
        )
    )
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Phase 3 verification")
    ap.add_argument("--reuse", action="store_true", help="reuse checkpoints, baselines and saved per-variant metrics")
    ap.add_argument("--reevaluate", action="store_true", help="with --reuse: recompute metrics from the checkpoints")
    ap.add_argument("--steps", type=int, default=ExperimentConfig.steps)
    ap.add_argument("--protocol", default="spatial", choices=["spatial", "spatiotemporal"])
    ap.add_argument("--variants", default="all")
    args = ap.parse_args()
    configure_logging()
    t0 = time.perf_counter()
    cfg = StoreConfig()
    if len(list(cfg.tensor_dir.glob("*.npz"))) < 30:
        build_store(cfg)
    clay_dir = cfg.out_dir / "clay"
    variants = tuple(VARIANTS) if args.variants == "all" else tuple(args.variants.split(","))
    if any(VARIANTS[v]["model"].get("use_clay") for v in variants) and not (clay_dir / "pca.json").exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "extract_clay_embeddings.py")], check=True)
    clay_meta = (
        json.loads((clay_dir / "pca.json").read_text(encoding="utf-8")) if (clay_dir / "pca.json").exists() else None
    )

    exp = ExperimentConfig(
        variants=variants,
        protocol=args.protocol,
        steps=args.steps,
        reuse=args.reuse,
        reuse_metrics=args.reuse and not args.reevaluate,
    )
    results = run(exp)  # also writes the ablation table and renders both figures
    fig = exp.out_dir / f"phase3_diagnostic_{exp.tag()}.png"
    cal = exp.out_dir / f"phase3_calibration_{exp.tag()}.png"
    if args.protocol == "spatial":
        (ROOT / "docs" / "assets").mkdir(parents=True, exist_ok=True)
        shutil.copy(fig, ROOT / "docs" / "assets" / "phase3_diagnostic.png")
        shutil.copy(cal, ROOT / "docs" / "assets" / "phase3_calibration.png")

    cross = exp.run_dir / exp.tag() / "crossfit" / "metrics.json"
    if cross.exists():
        results["cross_conformal"] = json.loads(cross.read_text(encoding="utf-8"))
    checks = checks_for(results, clay_meta)
    table = Table(title=f"Phase 3 checks ({args.protocol})", show_lines=False)
    table.add_column("check")
    table.add_column("result", justify="center")
    table.add_column("evidence")
    for name, ok, ev in checks:
        table.add_row(name, "[green]PASS[/green]" if ok else "[red]FAIL[/red]", ev)
    console.print(table)
    console.print(f"figure   {fig}\ncalib    {cal}")
    ok = all(c[1] for c in checks)
    if ok and args.protocol == "spatial":  # v2: the headline numbers go to the results registry
        from evenfield.registry.v1_backfill import record_phase3

        console.print(f"registry: {record_phase3()} v1 phase-3 entries appended (unchanged values are skipped)")
    console.print(("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED") + f" · {time.perf_counter() - t0:.0f} s")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
