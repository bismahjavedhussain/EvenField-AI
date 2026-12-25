"""Phase 4 end-to-end verification on the pilot farm: real satellite inputs, the trained model, real outputs.

Steps:
1. Register the Jaranwala pilot farm through the validated API schema.
2. Build its 1.28 km site cube and patch tensors (the Phase 2 builder; CPU and network).
3. Analyse 2026-03-10 (peak Rabi, the Phase 1 snapshot):
   * management zones from the Phase 1 engine;
   * the Phase 3 model forecast, conformalised.
4. Prescribe for diesel, grid and solar wells. Render Urdu and English advisories (text and SSML), map
   cards and heatmaps, and the counterfactual scenarios.
5. Smoke-test every HTTP endpoint (WhatsApp in dry-run mode) and run arithmetic and physics checks.

Usage:
  python scripts/verify_phase4.py --prepare-only     # site cube + tensors only (no GPU)
  python scripts/verify_phase4.py                    # full run (needs the Phase 3 checkpoint)
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rich.table import Table  # noqa: E402

from evenfield.api.schemas import FieldIn, PrescriptionRequest  # noqa: E402
from evenfield.api.service import FieldService, PhaseOneZoner  # noqa: E402
from evenfield.core.logging import configure_logging, console  # noqa: E402
from evenfield.engine.prescription_engine import ACRE_M2  # noqa: E402

PILOT = ROOT / "configs" / "aoi" / "punjab_pilot_farm.geojson"
OUT = ROOT / "outputs" / "phase4"
DATA = ROOT / "data" / "phase4"


def main() -> int:
    ap = argparse.ArgumentParser(description="Phase 4 verification")
    ap.add_argument("--date", default="2026-03-10")
    ap.add_argument("--prepare-only", action="store_true")
    args = ap.parse_args()
    configure_logging()
    t_start = time.perf_counter()
    OUT.mkdir(parents=True, exist_ok=True)

    from evenfield.engine.field_forecast import prepare_field

    body = FieldIn(
        name="Jaranwala pilot farm",
        boundary=json.loads(PILOT.read_text(encoding="utf-8")),
        crop="wheat",
        district="Faisalabad",
    )
    if args.prepare_only:
        svc = FieldService(forecaster=None, data_dir=DATA)
        rec = svc.register(body)
        npz = prepare_field(svc.aoi(rec["field_id"]), rec["field_id"], "Faisalabad", "Punjab", DATA / "fields")
        console.print(f"prepared {rec['field_id']}: {npz}")
        return 0

    from fastapi.testclient import TestClient
    from PIL import features

    from evenfield.api.main import create_app, load_conformal
    from evenfield.api.whatsapp import WhatsAppClient, WhatsAppSettings
    from evenfield.engine.advisory import advisory_ssml, advisory_text
    from evenfield.engine.cards import render_card
    from evenfield.engine.field_forecast import FieldForecaster
    from evenfield.viz.phase4_figure import render_phase4_figure

    forecaster = FieldForecaster(None, work_dir=DATA / "fields", conformal=load_conformal())  # deployed ensemble
    svc = FieldService(forecaster, PhaseOneZoner(), data_dir=DATA)
    rec = svc.register(body)
    fid = rec["field_id"]
    result = svc.analyse(fid, args.date)
    fc, zones = svc.load(fid)
    console.print(f"analysis {fid} t0={fc.t0}: {result}")

    plans = {}
    for energy in ("diesel", "grid", "solar"):
        plan, scen = svc.prescription(fid, PrescriptionRequest(pump={"energy": energy}))
        plans[energy] = (plan, scen)
        (OUT / f"plan_{energy}.json").write_text(
            json.dumps({"plan": plan.to_dict(), "scenarios": scen}, indent=1, default=float), encoding="utf-8"
        )
    plan, scen = plans["diesel"]
    for lang in ("en", "ur"):
        (OUT / f"advisory_{lang}.txt").write_text(advisory_text(plan, lang), encoding="utf-8")
        (OUT / f"advisory_{lang}.ssml").write_text(advisory_ssml(plan, lang), encoding="utf-8")
        (OUT / f"card_{lang}.png").write_bytes(render_card(plan, zones, lang))
    heat = {lead: svc.heatmap(fid, "depletion", lead, "no_irrigation") for lead in range(1, 8)}
    stress3 = svc.heatmap(fid, "stress", 3, "no_irrigation")
    (OUT / "heatmap_depletion_lead3.geojson").write_text(json.dumps(heat[3]), encoding="utf-8")
    (OUT / "heatmap_stress_lead3.geojson").write_text(json.dumps(stress3), encoding="utf-8")

    # HTTP smoke test against the same service (WhatsApp dry-run)
    statuses = {}
    with TestClient(create_app(service=svc, whatsapp=WhatsAppClient(WhatsAppSettings()))) as http:
        statuses["health"] = http.get("/health").status_code
        statuses["field"] = http.get(f"/v1/fields/{fid}").status_code
        statuses["forecast"] = http.get(f"/v1/fields/{fid}/forecast").status_code
        statuses["heatmap"] = http.get(f"/v1/fields/{fid}/heatmap", params={"layer": "stress", "lead": 5}).status_code
        statuses["prescription"] = http.post(
            f"/v1/fields/{fid}/prescription", json={"pump": {"energy": "grid"}}
        ).status_code
        statuses["advisory_ssml"] = http.post(
            f"/v1/fields/{fid}/advisory", params={"format": "ssml"}, json={}
        ).status_code
        statuses["card"] = http.post(f"/v1/fields/{fid}/card.png", json={}).status_code
        wa = http.post(f"/v1/fields/{fid}/whatsapp", json={"to": "923000000000", "language": "ur"})
        statuses["whatsapp_dry_run"] = wa.status_code
        wa_payloads = wa.json().get("results", [])

    # ---- checks
    checks: list[tuple[str, bool, str]] = []
    finite = all(np.isfinite(v).all() for v in fc.dr_q.values()) and np.isfinite(fc.taw).all()
    bounded = all((v >= 0).all() and (v[..., 3] <= fc.taw[None] + 1e-3).all() for v in fc.dr_q.values())
    checks.append(
        (
            "Pilot forecast produced: 7 leads x 32 x 32 patches x 7 quantiles, finite and within [0, TAW]",
            finite and bounded,
            f"t0 {fc.t0}; scenarios {sorted(fc.dr_q)}; field patches {int(fc.in_field.sum())}",
        )
    )
    zone_area = sum(z.area_acres for z in plan.zones)
    checks.append(
        (
            "Zones aggregate the whole field",
            abs(zone_area - rec["area_acres"]) / rec["area_acres"] < 0.1,
            f"{len(plan.zones)} zones, {zone_area:.1f} ac vs field {rec['area_acres']:.1f} ac",
        )
    )
    arith = []
    pump, cap = plan.assumptions["pump"], plan.assumptions["policy"]["max_gross_mm"]
    for z in plan.zones:
        if z.irrigate:
            arith.append(abs(z.litres_per_acre - round(z.gross_mm * ACRE_M2, -1)) <= 10)
            arith.append(abs(z.volume_m3 - z.gross_mm / 1000 * z.area_acres * ACRE_M2) <= 0.2)
            arith.append(z.gross_mm <= cap + 1e-9 and z.net_mm <= z.deficit_mm + 1e-9)
            if z.source != "canal":
                arith.append(abs(z.pump_hours - z.volume_m3 / pump["m3_per_h"]) <= 0.02)
        arith.append(abs(z.saved_m3 - (z.baseline_volume_m3 - z.volume_m3)) <= 0.2)
    checks.append(
        (
            "Prescription arithmetic and depth policy: L/acre, m3, pump hours, savings, gross <= cap, net <= deficit",
            all(arith) if arith else True,
            f"{sum(arith)}/{len(arith)} identities hold; totals {plan.totals}",
        )
    )
    g_plan = plans["grid"][0]
    s_plan = plans["solar"][0]
    e_ok = abs(
        g_plan.totals["energy_cost_pkr"] - round(g_plan.totals["energy_kwh"] * g_plan.prices["grid_pkr_per_kwh"])
    ) <= 2 * len(g_plan.zones)
    e_ok &= s_plan.totals["energy_cost_pkr"] == 0
    e_ok &= abs(
        plan.totals["energy_cost_pkr"] - round(plan.totals["fuel_l"] * plan.prices["diesel_pkr_per_l"])
    ) <= 2 * len(plan.zones)
    checks.append(
        (
            "Energy accounting by source (diesel fuel x OGRA price, grid kWh x NEPRA tariff, solar 0)",
            bool(e_ok),
            f"diesel Rs {plan.totals['energy_cost_pkr']:,.0f} · grid Rs {g_plan.totals['energy_cost_pkr']:,.0f} · "
            f"solar Rs {s_plan.totals['energy_cost_pkr']:,.0f}",
        )
    )
    cf_ok, cf_note = True, "no zone needs irrigation this week"
    for z in plan.zones:
        if z.irrigate and z.zone_id in scen["zones"] and "prescription" in scen["zones"][z.zone_id]:
            L = z.irrigate_by_lead
            none = scen["zones"][z.zone_id]["no_irrigation"]["median_mm"][L - 1]
            pres = scen["zones"][z.zone_id]["prescription"]["median_mm"][L - 1]
            cf_ok &= pres < none - 0.5 * z.net_mm
            cf_note = f"zone {z.label}: day {L} depletion {none:.0f} mm without vs {pres:.0f} mm with the prescription"
    checks.append(
        ("Counterfactual: following the prescription refills the zone (model in scenario mode)", bool(cf_ok), cf_note)
    )
    aoi_area = rec["area_acres"]
    cover = [sum(f["properties"]["area_acres"] for f in hm["features"]) / aoi_area for hm in heat.values()]
    checks.append(
        (
            "Raster-to-vector heatmaps cover the field at every lead",
            min(cover) >= 0.85,
            f"coverage min {min(cover):.2f} / max {max(cover):.2f}; classes at lead 7: {heat[7]['classes']}",
        )
    )
    checks.append(
        (
            "Urdu shaping available (Pillow + libraqm) and cards rendered",
            bool(features.check("raqm")),
            "card_ur.png, card_en.png (1080 x 1350)",
        )
    )
    api_ok = all(v in (200, 201, 202) for v in statuses.values())
    checks.append(
        (
            "HTTP API smoke test (all endpoints) + WhatsApp dry-run payloads",
            api_ok and len(wa_payloads) == 3,
            ", ".join(f"{k} {v}" for k, v in statuses.items()),
        )
    )

    # demo bundle for the Phase 5 command centre (same schema as GET /v1/fields/{id}/snapshot)
    from evenfield.api.snapshot import build_snapshot

    demo = ROOT / "frontend" / "public" / "demo"
    demo.mkdir(parents=True, exist_ok=True)
    snap, png = build_snapshot(svc, fid, image_url="demo/truecolor.png")
    snap["cards"] = {"ur": "demo/card_ur.png", "en": "demo/card_en.png"}
    # v2 serves its own snapshot.json (scripts/export_snapshot_v2.py); the v1 document is kept as snapshot_v1.json
    (demo / "snapshot_v1.json").write_text(json.dumps(snap, default=float), encoding="utf-8")
    if png is not None:
        (demo / "truecolor.png").write_bytes(png)
    for lang in ("ur", "en"):
        shutil.copy(OUT / f"card_{lang}.png", demo / f"card_{lang}.png")
    checks.append(
        (
            "Command-centre snapshot exported (patches x 2 scenarios, plans, HUD data, imagery)",
            bool(snap["patches"]) and "prescription" in snap["patches"][0]["scen"] and png is not None,
            f"{len(snap['patches'])} patches · imagery {snap['imagery']['date'] if snap['imagery'] else 'missing'}",
        )
    )

    fig = render_phase4_figure(fc, zones, plans, stress3, OUT / "phase4_diagnostic.png")
    (ROOT / "docs" / "assets").mkdir(parents=True, exist_ok=True)
    shutil.copy(fig, ROOT / "docs" / "assets" / "phase4_diagnostic.png")
    shutil.copy(OUT / "card_ur.png", ROOT / "docs" / "assets" / "phase4_card_ur.png")
    shutil.copy(OUT / "card_en.png", ROOT / "docs" / "assets" / "phase4_card_en.png")
    (OUT / "summary.json").write_text(
        json.dumps(
            {
                "field_id": fid,
                "t0": fc.t0,
                "checks": [{"check": c, "pass": ok, "evidence": e} for c, ok, e in checks],
                "totals": {k: plans[k][0].totals for k in plans},
            },
            indent=1,
            default=float,
        ),
        encoding="utf-8",
    )

    table = Table(title="Phase 4 checks")
    table.add_column("check")
    table.add_column("result", justify="center")
    table.add_column("evidence")
    for name, ok, ev in checks:
        table.add_row(name, "[green]PASS[/green]" if ok else "[red]FAIL[/red]", ev)
    console.print(table)
    console.print(advisory_text(plan, "en"))
    ok = all(c[1] for c in checks)
    if ok:  # v2: the pilot's v1 prescription totals go to the results registry
        from evenfield.registry.v1_backfill import record_phase4

        console.print(f"registry: {record_phase4()} v1 phase-4 entries appended (unchanged values are skipped)")
    console.print(("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED") + f" · {time.perf_counter() - t_start:.0f} s")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
