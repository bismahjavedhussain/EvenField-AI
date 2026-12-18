"""Phase 1 end-to-end verification: multi-sensor fetch -> physics -> zoning -> artefacts -> figure.

Runs the complete pipeline on a real farm polygon and finishes with a PASS/FAIL table.
The exit code is non-zero if any check fails.

    python scripts/verify_phase1.py                      # pilot farm, 2026-03-10
    python scripts/verify_phase1.py --date 2026-02-20    # any analysis date
    python scripts/verify_phase1.py --s1-source grd      # force the GRD calibration fallback
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
from rich.panel import Panel
from rich.table import Table

from evenfield.core.config import PROJECT_ROOT, get_settings
from evenfield.core.geometry import FieldAOI
from evenfield.core.logging import configure_logging, console
from evenfield.ingestion.multisensor_fetcher import S2_REFLECTANCE_BANDS, FetchConfig, MultiSensorFetcher
from evenfield.physics.biophysical_engine import BiophysicalEngine, EngineConfig, FieldDiagnosis
from evenfield.viz.phase1_figure import render_phase1_figure


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--aoi", type=Path, default=PROJECT_ROOT / "configs" / "aoi" / "punjab_pilot_farm.geojson")
    p.add_argument("--date", default="2026-03-10", help="analysis date (YYYY-MM-DD)")
    p.add_argument("--optical-lookback", type=int, default=150, help="optical analysis window in days")
    p.add_argument("--sar-history-days", type=int, default=730, help="SAR change-detection history in days")
    p.add_argument("--s1-source", choices=["auto", "rtc", "grd"], default="auto")
    p.add_argument("--no-cache", action="store_true", help="refetch imagery even if a cached stack exists")
    p.add_argument("--out", type=Path, default=None, help="output directory (default: settings.output_dir)")
    return p.parse_args()


def run_checks(diag: FieldDiagnosis, args: argparse.Namespace, paths: dict[str, Path]) -> list[tuple[str, bool, str]]:
    stack, cfg, L = diag.stack, diag.config, diag.layers
    field = stack.field_mask
    checks: list[tuple[str, bool, str]] = []

    n_clear = diag.qa["optical"]["clear_scenes_in_window"]
    checks.append(("≥3 clear Sentinel-2 scenes in the analysis window", n_clear >= 3, f"{n_clear} scenes ≥80% clear"))

    years = args.sar_history_days / 365.25
    per_track = {k: v["n"] for k, v in diag.sar_meta["tracks"].items()}
    ok = bool(per_track) and all(n / years >= 20 for n in per_track.values())
    checks.append(
        (
            "≥20 Sentinel-1 acquisitions per track per year",
            ok,
            ", ".join(f"{k}: {n / years:.0f}/yr" for k, n in per_track.items()),
        )
    )

    methods = {v.get("incidence_method") for v in stack.provenance["s1"]["tracks"].values()}
    checks.append(
        (
            "Incidence angle from GRD annotation for every track",
            methods == {"GRD annotation geolocation grid"},
            "; ".join(f"{k}: {v['incidence_deg']}°" for k, v in stack.provenance["s1"]["tracks"].items()),
        )
    )

    bare = diag.qa["bare_soil"]
    checks.append(
        (
            "Bare-soil date found for salinity risk",
            bare["date"] is not None and "<" in bare["note"],
            f"{bare['date']} ({bare['note']})",
        )
    )

    ph = diag.phenology
    checks.append(
        (
            "Phenology peak detected",
            ph.peak is not None and ph.amplitude >= 0.15,
            f"green-up {ph.green_up:%d %b}, peak {ph.peak:%d %b}, stage '{ph.stage}'"
            if ph.peak is not None and ph.green_up is not None
            else "n/a",
        )
    )

    opt = stack.optical
    v = np.concatenate([opt[b].values[opt["valid"].values] for b in S2_REFLECTANCE_BANDS])
    p1, p99 = np.percentile(v, [1, 99])
    checks.append(
        (
            "Reflectance physically plausible (BOA offset applied)",
            p1 >= 0.0 and p99 <= 1.0,
            f"valid-pixel p1={p1:.3f}, p99={p99:.3f}",
        )
    )

    rng_ok = True
    notes = []
    for name, lo, hi in (("ndvi", -1, 1), ("ndmi", -1, 1), ("ndre", -1, 1), ("ssm_now", 0, 1), ("tau2", 0, 1)):
        a = L[name].values[field]
        a = a[np.isfinite(a)]
        good = a.size > 0 and a.min() >= lo - 1e-6 and a.max() <= hi + 1e-6
        rng_ok &= good
        notes.append(f"{name} [{a.min():.2f},{a.max():.2f}]" if a.size else f"{name} empty")
    checks.append(("Index and SAR layers within physical ranges", rng_ok, "; ".join(notes)))

    cov = float(np.isfinite(L["ndvi"].values[field]).mean())
    cov_ssm = float(np.isfinite(L["ssm_now"].values[field]).mean())
    checks.append(
        ("Optical field coverage ≥95% at the analysis date", cov >= 0.95, f"optical {cov:.1%}; SAR SSM {cov_ssm:.1%}")
    )

    z = diag.zoning
    mmu_px = max(1, round(cfg.mmu_ha * 1e4 / stack.pixel_area_m2))
    sizes = [int((z.labels == s.zone).sum()) for s in z.stats]
    checks.append(
        (
            "k ∈ {3,4} and every zone ≥ minimum mapping unit",
            z.k in (3, 4) and min(sizes) >= mmu_px,
            f"k={z.k}; zone sizes {sizes} px (MMU {mmu_px} px)",
        )
    )

    same = np.array_equal(opt.x.values, stack.sar.x.values) and np.array_equal(opt.y.values, stack.sar.y.values)
    checks.append(
        ("Sentinel-1 and Sentinel-2 on one identical grid", same, f"{opt.sizes['y']}×{opt.sizes['x']} @ 10 m")
    )

    checks.append(
        (
            "Spatial regularisation reduces fragmentation",
            z.fragments_spatial <= z.fragments_plain,
            f"patches: plain FCM {z.fragments_plain} → FCM_S1 {z.fragments_spatial}",
        )
    )

    files_ok = all(p.exists() and p.stat().st_size > 0 for p in paths.values())
    checks.append(("All artefacts written", files_ok, ", ".join(p.name for p in paths.values())))
    return checks


def main() -> int:
    args = parse_args()
    configure_logging()
    settings = get_settings()
    out = args.out or settings.output_dir
    console.print(
        Panel.fit(
            "[bold]EvenField AI[/] · Phase 1 verification\nmulti-sensor ingestion → biophysics → sub-field zones",
            border_style="grey50",
        )
    )
    t0 = time.perf_counter()

    aoi = FieldAOI.from_geojson(args.aoi)
    console.print(
        f"[grey62]field[/] {aoi.name} · {aoi.area_acres:.1f} acres ({aoi.area_ha:.2f} ha) · "
        f"centroid {aoi.centroid_lonlat[1]:.4f}N {aoi.centroid_lonlat[0]:.4f}E · EPSG:{aoi.utm_epsg}"
    )

    fetch_cfg = FetchConfig(
        optical_lookback_days=args.optical_lookback, history_days=args.sar_history_days, s1_source=args.s1_source
    )
    with console.status("fetching Sentinel-2 + Sentinel-1 stacks from Planetary Computer ..."):
        stack = MultiSensorFetcher(settings, fetch_cfg).fetch(aoi, args.date, use_cache=not args.no_cache)

    with console.status("running biophysical engine (indices, phenology, SAR physics, zoning) ..."):
        diag = BiophysicalEngine(EngineConfig(optical_lookback_days=args.optical_lookback)).run(stack)

    paths = diag.write_outputs(out)
    with console.status("rendering diagnostic figure ..."):
        paths["figure"] = render_phase1_figure(diag, out / "phase1_diagnostic.png")

    zt = Table(title="Sub-field zones", header_style="bold", border_style="grey35")
    for col in ("zone", "label", "acres", "share", "confidence", "diagnosis"):
        zt.add_column(col, overflow="fold")
    stats = {s.zone: s for s in diag.zoning.stats}
    for s in sorted(diag.zoning.semantics, key=lambda r: r.zone_id):
        st = stats[s.zone]
        zt.add_row(s.zone_id, s.label, f"{st.area_acres:.1f}", f"{st.fraction:.0%}", s.confidence, s.diagnosis)
    console.print(zt)
    console.print(f"[grey62]zoning[/] k={diag.zoning.k} · {diag.zoning.k_reason}")
    console.print(f"[grey62]phenology[/] {diag.phenology.stage} ({diag.phenology.stage_detail})")
    cands = [e for e in diag.events if e.status == "candidate"]
    console.print(
        f"[grey62]irrigation[/] {len(cands)} candidate wetting events in SAR history; DU_lq analogue "
        f"{diag.du_lq:.2f} ({diag.uniformity_scope})"
        if np.isfinite(diag.du_lq)
        else f"[grey62]irrigation[/] {len(cands)} candidate wetting events; uniformity: {diag.uniformity_scope}"
    )

    checks = run_checks(diag, args, paths)
    table = Table(title="Phase 1 checks", header_style="bold", border_style="grey35")
    table.add_column("check")
    table.add_column("result", justify="center")
    table.add_column("evidence", overflow="fold")
    for name, ok, note in checks:
        table.add_row(name, "[green]PASS[/]" if ok else "[red]FAIL[/]", note)
    console.print(table)
    for k, p in paths.items():
        console.print(f"[grey62]{k:>10}[/] {p}")
    n_fail = sum(not ok for _, ok, _ in checks)
    console.print(
        f"\n{'[green]ALL CHECKS PASSED' if n_fail == 0 else f'[red]{n_fail} CHECK(S) FAILED'}[/] · "
        f"total {time.perf_counter() - t0:.1f} s"
    )
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
