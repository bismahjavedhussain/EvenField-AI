"""Phase 2 verification: build (or reuse) the leakage-free dataset, then audit physics, leakage and coverage.

python scripts/verify_phase2.py            # build every fetched site, write manifest, run checks and figure
python scripts/verify_phase2.py --reuse    # only re-audit an existing data/phase2/manifest.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr
from rich.table import Table

from evenfield.core.config import PROJECT_ROOT, get_settings
from evenfield.core.logging import configure_logging, console
from evenfield.ingestion.dataset_builder import DatasetBuilder, DatasetConfig, assemble_sample, audit_sample
from evenfield.physics import fao56_evapotranspiration as f56
from evenfield.viz.phase2_figure import render_phase2_figure


def run_checks(manifest: dict, cfg: DatasetConfig, rng: np.random.Generator) -> list[tuple[str, bool, str]]:
    sites = manifest["sites"]
    checks: list[tuple[str, bool, str]] = []
    checks.append(
        ("≥ 25 of 30 sites built", len(sites) >= 25, f"{len(sites)} built; failures: {list(manifest['failures'])}")
    )

    ea = f56.actual_vapour_pressure(
        np.array([21.5]), np.array([12.3]), rh_max=np.array([84.0]), rh_min=np.array([63.0])
    )
    ex18 = float(
        f56.et0_penman_monteith(
            np.array([21.5]), np.array([12.3]), np.array([22.07]), np.array([2.078]), ea, 50.8, np.array([187]), 100.0
        ).et0[0]
    )
    checks.append(("FAO-56 Example 18 reproduced (ET₀ 3.88 mm/d)", abs(ex18 - 3.88) < 0.02, f"ET₀ = {ex18:.3f}"))

    r = [s["et0_check"]["r"] for s in sites]
    b = [s["et0_check"]["bias_mm"] for s in sites]
    checks.append(
        (
            "ET₀ agrees with Open-Meteo at every site (r ≥ 0.95, |bias| ≤ 0.3)",
            min(r) >= 0.95 and max(map(abs, b)) <= 0.3,
            f"r min {min(r):.3f} / median {np.median(r):.3f}; bias range {min(b):+.2f}…{max(b):+.2f} mm/d",
        )
    )

    kc = [s["kcb_crosscheck"].get("r") for s in sites if s["kcb_crosscheck"].get("r") is not None]
    checks.append(
        (
            "Satellite Kcb tracks published Kcb–NDVI regression (median r ≥ 0.9)",
            bool(kc) and np.median(kc) >= 0.9,
            f"median r {np.median(kc):.3f} over {len(kc)} sites with wheat",
        )
    )

    # mass balance over the stored window for one site (detected scenario)
    s0 = sites[0]
    with (
        xr.open_dataset(PROJECT_ROOT / s0["path"], group="daily_patch", engine="h5netcdf") as dp,
        xr.open_dataset(PROJECT_ROOT / s0["path"], group="daily_site", engine="h5netcdf") as ds,
    ):
        pe = f56.effective_precipitation(ds["precip"].values, ds["et0"].values)
        irr = dp["irr_det"].astype("float64").values.reshape(len(pe), -1)
        etc = dp["etc_det"].astype("float64").values.reshape(len(pe), -1)
        dpc = dp["dp_det"].astype("float64").values.reshape(len(pe), -1)
        dr = dp["dr_det"].astype("float64").values.reshape(len(pe), -1)
        rz = dp["rezone_det"].astype("float64").values.reshape(len(pe), -1)
    res = pe[1:, None].sum(0) + irr[1:].sum(0) - etc[1:].sum(0) - dpc[1:].sum(0) + (dr[-1] - dr[0]) + rz[1:].sum(0)
    rel = np.nanmedian(np.abs(res)) / max(np.nanmedian(etc[1:].sum(0)), 1.0)
    checks.append(
        (
            "Water balance closes (median |residual| ≤ 2% of ETc)",
            rel <= 0.02,
            f"{s0['site_id']}: median |residual| {np.nanmedian(np.abs(res)):.1f} mm vs ΣETc {np.nanmedian(etc[1:].sum(0)):.0f} mm "
            "(float16 storage rounding included)",
        )
    )

    folds = manifest["folds"]
    test_ok = all(folds["site_fold"][s["site_id"]] == -1 for s in sites if s["district"] in folds["test_districts"])
    train_clean = all(
        folds["site_fold"][s["site_id"]] >= 0 for s in sites if s["district"] not in folds["test_districts"]
    )
    checks.append(
        (
            "Test districts fully held out; every site in exactly one block",
            test_ok and train_clean and folds["diagnostics"]["no_site_in_two_blocks"],
            f"test {folds['test_districts']}; folds {folds['diagnostics']['folds']}",
        )
    )

    corr = manifest["spatial_autocorrelation"]
    L = corr.get("ssm_anomaly_correlation_length_km")
    dmin = folds["diagnostics"]["min_train_test_km"]
    checks.append(
        (
            "Spatial dependence quantified (reported, not gated)",
            L is not None,
            f"SSM-anomaly e-folding {L:.0f} km after removing the regional signal "
            f"(raw {corr.get('raw_correlation_length_km') or float('nan'):.0f} km) from {corr['n_pairs']} pairs; "
            f"min train–test {dmin} km"
            if L is not None and np.isfinite(L)
            else "insufficient pairs",
        )
    )

    flags_all, n_audit = [], 0
    for _ in range(40):
        s = sites[int(rng.integers(len(sites)))]
        with xr.open_dataset(PROJECT_ROOT / s["path"], group="anchors", engine="h5netcdf") as a:
            anchors = pd.DatetimeIndex(a.t_anchor.values)
        if not len(anchors):
            continue
        t0 = anchors[int(rng.integers(len(anchors)))]
        r0 = int(rng.integers(0, 4)) * cfg.chip_px + 20
        c0 = int(rng.integers(0, 4)) * cfg.chip_px + 20
        flags = audit_sample(assemble_sample(PROJECT_ROOT / s["path"], t0, (r0, c0), cfg))
        flags_all.append(all(flags.values()))
        n_audit += 1
    checks.append(
        (
            "Temporal leakage audit on random samples",
            n_audit > 0 and all(flags_all),
            f"{sum(flags_all)}/{n_audit} samples: history ≤ t0, forecasts issued ≤ t0, targets > t0",
        )
    )

    cov_fc = []
    for s in sites:
        with xr.open_dataset(PROJECT_ROOT / s["path"], group="forecast", engine="h5netcdf") as fc:
            cov_fc.append(float(np.isfinite(fc["et0_fc"].values).mean()))
    checks.append(
        ("As-issued forecasts available (≥ 95% of day × lead)", min(cov_fc) >= 0.95, f"min {min(cov_fc):.1%}")
    )

    s1 = [s["anchors_with_s1_target"] for s in sites]
    s2 = [s["anchors_with_s2_target"] for s in sites]
    anyt = [s["anchors_with_any_target"] for s in sites]
    checks.append(
        (
            "Daily anchors: S1 target ≥ 60% (2-track sites) and S1-or-S2 target ≥ 85% at every site",
            min(s1) >= 0.6 and min(anyt) >= 0.85,
            f"S1 min {min(s1):.0%} / median {np.median(s1):.0%}; clear-S2 median {np.median(s2):.0%}; "
            f"any-target min {min(anyt):.0%}",
        )
    )

    # the radar target itself must exist: acquisitions alone do not guarantee a retrievable SSM
    ssm_fin = {}
    for s in sites:
        with (
            xr.open_dataset(PROJECT_ROOT / s["path"], group="sar", engine="h5netcdf") as sar,
            xr.open_dataset(PROJECT_ROOT / s["path"], group="static", engine="h5netcdf") as st,
        ):
            interior = st["chip_mask"].values.astype(bool)
            ssm_fin[s["site_id"]] = float(np.isfinite(sar["ssm"].values[:, interior].astype(np.float32)).mean())
    worst = min(ssm_fin, key=ssm_fin.get)
    checks.append(
        (
            "Relative SSM retrieved at every site (≥ 80 % of interior pixel-acquisitions)",
            min(ssm_fin.values()) >= 0.8,
            f"min {ssm_fin[worst]:.0%} ({worst}) / median {np.median(list(ssm_fin.values())):.0%}",
        )
    )

    punjab = [s["crop_share"]["rabi-2024"]["wheat"] for s in sites if s["province"] == "Punjab"]
    checks.append(
        (
            "Rabi crop typing plausible in Punjab (median wheat share ≥ 0.5)",
            np.median(punjab) >= 0.5,
            f"median wheat share {np.median(punjab):.0%} over {len(punjab)} Punjab sites",
        )
    )
    return checks


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sites", type=Path, default=PROJECT_ROOT / "configs" / "sites" / "phase2_sites.geojson")
    ap.add_argument("--reuse", action="store_true")
    ap.add_argument(
        "--attach-forecasts", action="store_true", help="fill forecast groups of existing cubes from cache/API"
    )
    args = ap.parse_args()
    configure_logging()
    cfg = DatasetConfig()
    t0 = time.perf_counter()
    mpath = cfg.out_dir / "manifest.json"
    manifest = (
        json.loads(mpath.read_text(encoding="utf-8"))
        if args.reuse and mpath.exists()
        else DatasetBuilder(cfg).build(args.sites)
    )
    if args.attach_forecasts:
        from evenfield.ingestion.dataset_builder import attach_forecast

        builder = DatasetBuilder(cfg)
        sites_df = pd.DataFrame(manifest["sites"])
        for s in manifest["sites"]:
            sub = sites_df[sites_df["district"] == s["district"]]
            fc = builder.district_forecast(s["district"], float(sub["lat"].mean()), float(sub["lon"].mean()))
            attach_forecast(PROJECT_ROOT / s["path"], fc, cfg.lead_days)
        console.print(f"attached forecasts to {len(manifest['sites'])} site cubes")
    fig = render_phase2_figure(
        manifest,
        get_settings().output_dir / "phase2_diagnostic.png",
        get_settings().cache_dir / "geoboundaries_PAK_ADM2.geojson",
        PROJECT_ROOT,
    )
    checks = run_checks(manifest, cfg, np.random.default_rng(7))
    table = Table(title="Phase 2 checks", header_style="bold", border_style="grey35")
    table.add_column("check")
    table.add_column("result", justify="center")
    table.add_column("evidence", overflow="fold")
    for name, ok, note in checks:
        table.add_row(name, "[green]PASS[/]" if ok else "[red]FAIL[/]", note)
    console.print(table)
    console.print(f"manifest {mpath}\nfigure   {fig}")
    n_fail = sum(not ok for _, ok, _ in checks)
    console.print(
        f"{'[green]ALL CHECKS PASSED' if n_fail == 0 else f'[red]{n_fail} CHECK(S) FAILED'}[/] · {time.perf_counter() - t0:.0f} s"
    )
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
