"""The interface's derived figures (registry keys ``derived.*``), for the pilot farm and for every farm.

Figures the dashboard needs but the pipeline does not produce directly, derived from existing results with no model,
scheduler or replay re-run (docs/ui/RESULTS_REVIEW.md, docs/ui/DECISIONS.md R08):
* yield secured, as a share of the expected yield;
* EvenField's margin over each comparison (positive when EvenField does better);
* the range of value per acre across the assumption runs (where they exist);
* water per month;
* the week's units watered before they stress (one served threshold, docs/farms/DECISIONS.md M05).
"""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from evenfield.registry import Assumptions, Registry

POLICIES = ("B0", "B1", "B2", "F", "B3", "B4", "B5", "oracle")
# the three comparisons the interface names, in its words
COMPARISONS = {
    "B2": "usual practice: flooding every unit whenever any part needs water, same well and weather",
    "F": "this farm's actual season, as estimated from radar-detected irrigation",
    "B3": "the v1 rule",
}


def _val(e: Any) -> float:
    return float(e.value if hasattr(e, "value") else e)


def served_threshold(a: Assumptions | None = None) -> float:
    """The chance at which a unit counts as watered before it stresses (assumption ``served_threshold``, M05)."""
    return float(_val((a or Assumptions())["served_threshold"]))


def derived_items(
    snap: dict[str, Any],
    lat: dict[str, Any] | None = None,
    series: dict[str, Any] | None = None,
    a: Assumptions | None = None,
    week_label: str = "pilot week",
) -> list[dict[str, Any]]:
    """The interface's derived figures, from the registry, the assumptions, the season series and the plans.

    ``lat`` is the latest registry entries (the pilot's by default, or a farm's merged with the shared model keys),
    ``series`` the season series. The value range is taken over the snapshot's sensitivity runs only, so entries of
    runs no longer in the analysis (the canal turn before M03) never count.
    """
    a = a or Assumptions()
    lat = lat if lat is not None else Registry().latest()
    ym = _val(a["expected_yield_maunds_per_acre"])
    season = {p: {m.split(".")[-1]: lat[m].value for m in lat if m.startswith(f"season.{p}.")} for p in POLICIES}
    season = {p: v for p, v in season.items() if v}  # a crop replays only some (rice: no v1 rule, no radar season)
    items: list[dict[str, Any]] = []
    # the farm's season and crop (the keys keep their wheat names, docs/crops/DECISIONS.md C04)
    season_name = str(snap.get("farm", {}).get("season") or "Rabi 2025-26")
    crop = str(snap.get("farm", {}).get("crop") or "wheat").lower()
    harvest = {"cotton": "seed cotton", "rice": "paddy"}.get(crop, crop)

    def add(key: str, value: Any, unit: str, description: str) -> None:
        items.append({"key": f"derived.{key}", "value": value, "unit": unit, "description": description})

    ys = {p: 1.0 - season[p]["wheat_loss_maunds_per_acre"] / ym for p in season}
    for p in season:
        add(
            f"yield_secured.{p}",
            round(ys[p], 6),
            "share",
            f"{season_name} replay, {p}: share of the expected {harvest} yield ({ym:g} maunds/acre) not lost to water"
            " stress",
        )

    b5 = season["B5"]
    for c, words in COMPARISONS.items():
        if c not in season:
            continue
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
            f"EvenField's value over {words}: energy saved plus {harvest} protected, per acre",
        )

    runs = [s[side]["value"] for s in snap.get("sensitivity", []) for side in ("low", "high")]
    if runs:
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

    if series is None:
        from evenfield.api.snapshot_v2 import SEASON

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
    on_time = served_threshold(a)
    add("week.units", len(units), "", "irrigation units on the farm")
    for vn in snap["plans"]:
        for p, plans in (("B5", snap["plans"]), ("B2", snap["plans_usual"])):
            sb = plans[vn]["served_before_stress"]
            add(
                f"week.units_on_time.{vn}.{p}",
                sum(1 for u in units if sb[u] >= on_time),
                "",
                f"{week_label}, {vn}, {p}: units at least {on_time:.0%} likely to be watered before they stress "
                "(assumption served_threshold)",
            )
    return items
