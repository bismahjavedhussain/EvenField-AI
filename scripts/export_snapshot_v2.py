"""Export the v2 command-centre bundle into frontend/public/demo (v2, WP7).

Writes ``snapshot.json`` (``evenfield.snapshot/2``) and its companion files: ``units.geojson``, ``killas.geojson``,
``season_series.json``, ``season_patches.json``, ``assumptions.json`` and the v2 map cards ``card_v2_{en,ur}.png``.
They are assembled from the registry and the WP3-WP6 outputs. The v1 document stays as ``snapshot_v1.json``,
which ``scripts/verify_phase4.py`` writes. The v2 advisories (text and SSML) also go to ``outputs/v2/``, and the
cards to ``docs/assets/``.

Before the snapshot is built, the figures the interface needs but the pipeline does not produce directly are derived
from existing results and recorded in the registry under ``derived.*`` keys (see ``docs/ui/RESULTS_REVIEW.md``):
yield secured as a share of expected yield, EvenField's margin over each comparison (positive when EvenField does
better), the range of value per acre across every assumption tested, water per month, and this week's units watered
before they stress. Nothing here re-runs a model, the scheduler or the replay.
"""

from __future__ import annotations

import json
import shutil
from collections import defaultdict
from typing import Any

from evenfield.api.snapshot_v2 import SEASON, build_snapshot_v2
from evenfield.core.config import PROJECT_ROOT
from evenfield.engine.cards import render_card_v2
from evenfield.registry import Assumptions, Registry

DEMO = PROJECT_ROOT / "frontend" / "public" / "demo"
OUT = PROJECT_ROOT / "outputs" / "v2"

POLICIES = ("B0", "B1", "B2", "F", "B3", "B4", "B5", "oracle")
# the three comparisons the interface names, in its words
COMPARISONS = {
    "B2": "usual practice: flooding every unit whenever any part needs water, same well and weather",
    "F": "this farm's actual season, as estimated from radar-detected irrigation",
    "B3": "the v1 rule",
}
ON_TIME = 0.5  # a unit counts as watered before it stresses when that is more likely than not


def _val(e: Any) -> float:
    return float(e.value if hasattr(e, "value") else e)


def derived_items(snap: dict[str, Any]) -> list[dict[str, Any]]:
    """The interface's derived figures, from the registry, the assumptions, the season series and the plans."""
    lat = Registry().latest()
    ym = _val(Assumptions()["expected_yield_maunds_per_acre"])
    season = {p: {m.split(".")[-1]: lat[m].value for m in lat if m.startswith(f"season.{p}.")} for p in POLICIES}
    items: list[dict[str, Any]] = []

    def add(key: str, value: Any, unit: str, description: str) -> None:
        items.append({"key": f"derived.{key}", "value": value, "unit": unit, "description": description})

    ys = {p: 1.0 - season[p]["wheat_loss_maunds_per_acre"] / ym for p in POLICIES}
    for p in POLICIES:
        add(
            f"yield_secured.{p}",
            round(ys[p], 6),
            "share",
            f"Rabi 2025-26 replay, {p}: share of the expected wheat yield ({ym:g} maunds/acre) not lost to water stress",
        )

    b5 = season["B5"]
    for c, words in COMPARISONS.items():
        o = season[c]
        margins = {
            "water_saved_m3": (o["water_m3"] - b5["water_m3"], "m3"),
            "water_saved_pct": (100 * (o["water_m3"] - b5["water_m3"]) / o["water_m3"], "%"),
            "diesel_saved_l": (o["fuel_l"] - b5["fuel_l"], "L"),
            "energy_saved_pkr": (o["energy_cost_pkr"] - b5["energy_cost_pkr"], "PKR"),
            "co2_avoided_kg": (o["co2_kg"] - b5["co2_kg"], "kg"),
            "wheat_protected_maunds_per_acre": (
                o["wheat_loss_maunds_per_acre"] - b5["wheat_loss_maunds_per_acre"],
                "maund/acre",
            ),
            "yield_secured_points": (100 * (ys["B5"] - ys[c]), "percentage points"),
            "stress_days_avoided": (o["stress_days"] - b5["stress_days"], "d"),
            "drainage_avoided_mm": (o["deep_percolation_mm"] - b5["deep_percolation_mm"], "mm"),
            "units_unstressed_days_points": (
                100 * (b5["days_all_units_served"] - o["days_all_units_served"]),
                "percentage points",
            ),
        }
        for m, (x, unit) in margins.items():
            add(
                f"vs.{c}.{m}",
                round(x, 4),
                unit,
                f"EvenField's margin over {words}: {m} (positive when EvenField does better)",
            )
        add(
            f"vs.{c}.value_pkr_per_acre",
            lat[f"season.b5_vs_{c.lower()}.rupees_per_acre"].value,
            "PKR/acre",
            f"EvenField's value over {words}: energy saved plus wheat protected, per acre",
        )

    runs = [
        lat[k].value
        for k in sorted(lat)
        if k.startswith("sensitivity.") and k.endswith(("low.rupees_per_acre", "high.rupees_per_acre"))
    ]
    add(
        "value_per_acre.range.min",
        min(runs),
        "PKR/acre",
        "lowest value per acre over usual practice across every assumption-range run",
    )
    add(
        "value_per_acre.range.max",
        max(runs),
        "PKR/acre",
        "highest value per acre over usual practice across every assumption-range run",
    )
    add(
        "value_per_acre.range.runs",
        len(runs),
        "",
        "number of assumption-range runs (each assumption at its low and its high end)",
    )

    series = json.loads((SEASON / "series.json").read_text(encoding="utf-8"))
    months: list[str] = []
    water: dict[str, dict[str, float]] = {p: defaultdict(float) for p in ("B2", "B5")}
    for p in ("B2", "B5"):
        s = series["policies"][p]
        for d, w in zip(s["date"], s["water_m3"], strict=True):
            m = d[:7]
            if m not in months:
                months.append(m)
            water[p][m] += w
    add("season.monthly.months", months, "", "calendar months of the Rabi 2025-26 replay, in order")
    for p in ("B2", "B5"):
        add(
            f"season.monthly.water_m3.{p}",
            [round(water[p][m], 1) for m in months],
            "m3",
            f"water applied per month, {p}",
        )
    add(
        "season.monthly.saving_m3",
        [round(water["B2"][m] - water["B5"][m], 1) for m in months],
        "m3",
        "water per month: usual practice minus EvenField (negative where EvenField applied more)",
    )

    units = [u["id"] for u in snap["units"]]
    add("week.units", len(units), "", "irrigation units on the farm")
    for vn in snap["plans"]:
        for p, plans in (("B5", snap["plans"]), ("B2", snap["plans_usual"])):
            sb = plans[vn]["served_before_stress"]
            add(
                f"week.units_on_time.{vn}.{p}",
                sum(1 for u in units if sb[u] >= ON_TIME),
                "",
                f"pilot week, {vn}, {p}: units more likely than not to be watered before they stress",
            )
    return items


def main() -> int:
    v1_path = DEMO / "snapshot_v1.json"
    if not v1_path.exists():  # first run on a v1 checkout: snapshot.json is still the v1 document
        v1 = json.loads((DEMO / "snapshot.json").read_text(encoding="utf-8"))
        if v1.get("schema") != "evenfield.snapshot/1":
            raise SystemExit("no v1 snapshot found: run scripts/verify_phase4.py first")
        shutil.copy(DEMO / "snapshot.json", v1_path)
    v1 = json.loads(v1_path.read_text(encoding="utf-8"))
    first, _ = build_snapshot_v2(v1, base="demo/")  # the plans the week figures need
    written = Registry().record_many(derived_items(first), run_id="derived-ui", config={"on_time": ON_TIME})
    print(f"derived figures: {len(written)} new or changed registry entries")
    snap, files = build_snapshot_v2(v1, base="demo/")
    (DEMO / "snapshot.json").write_text(json.dumps(snap, ensure_ascii=False, default=float), encoding="utf-8")
    for name, content in files.items():
        (DEMO / name).write_text(json.dumps(content, ensure_ascii=False, default=float), encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    for lang in ("en", "ur"):
        png = render_card_v2(snap["plans"]["diesel"], files["units.geojson"], files["killas.geojson"], lang)
        (DEMO / f"card_v2_{lang}.png").write_bytes(png)
        (PROJECT_ROOT / "docs" / "assets" / f"v2_card_{lang}.png").write_bytes(png)
        (OUT / f"advisory_{lang}.txt").write_text(snap["advisory"][lang], encoding="utf-8")
        (OUT / f"advisory_{lang}.ssml").write_text(snap["ssml"][lang], encoding="utf-8")
    sizes = {p.name: round(p.stat().st_size / 1024, 1) for p in sorted(DEMO.iterdir()) if p.is_file()}
    print(json.dumps(sizes, indent=1))
    print(snap["advisory"]["en"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
