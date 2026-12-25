"""The season results of every farm that has been run, as Markdown for ``docs/farms/COVERAGE.md``.

The tables sit between the ``farms:results`` markers, one section per crop and season, and are read from each farm's
own registry (and, for the pilot, from the shared one), so the document cannot drift from the runs: ``--check`` fails
when it is out of date.

python -m evenfield.farms report [--check]
"""

from __future__ import annotations

import statistics
from pathlib import Path
from typing import Any

from evenfield.core.config import PROJECT_ROOT
from evenfield.farms.catalogue import PILOT_ID, Catalogue
from evenfield.farms.context import FarmContext
from evenfield.farms.crops import profile, profiles
from evenfield.farms.export import season_ready
from evenfield.registry import Assumptions, Registry

COVERAGE = PROJECT_ROOT / "docs" / "farms" / "COVERAGE.md"
START, END = "<!-- farms:results:start -->", "<!-- farms:results:end -->"
YIELD_WORD = {"wheat": "Wheat", "cotton": "Seed cotton", "maize": "Maize", "rice": "Paddy"}


def _signed(x: float, digits: int = 0) -> str:
    s = f"{abs(x):,.{digits}f}"
    return s if round(x, digits) == 0 else ("+" if x > 0 else "−") + s


def _less(x: float) -> str:
    """Water saved as words: "4.1 % less", or "6.9 % more" when EvenField used more."""
    return f"{x:.1f} % less" if x >= 0 else f"{-x:.1f} % more"


def rows() -> list[dict[str, Any]]:
    """One row per farm with a finished season replay, the pilot first. Only the pilot and the demonstration farms: the
    table goes into a committed document, and farms added in live mode stay local (docs/farms/DECISIONS.md, M20)."""
    out = []
    for f in Catalogue().list():
        if f.kind not in ("pilot", "demo"):
            continue
        if f.id == PILOT_ID:
            latest, units, crop_like = Registry().latest(), int(Assumptions()["irrigation_units_k"]), True
        else:
            ctx = FarmContext(f)
            if ctx.kind == "pilot" or not season_ready(ctx):
                continue
            latest, units = ctx.registry().latest(), ctx.units_k()
            crop_like = ctx.phenology().get("crop_like")
        if "season.b5_vs_b2.water_m3" not in latest:
            continue

        def v(key: str, latest: dict = latest) -> float:
            return float(latest[key].value)

        out.append(
            {
                "id": f.id,
                "name": f.name.replace(f" {f.crop} demonstration farm", "").replace(" demonstration farm", "")
                + (" (pilot)" if f.id == PILOT_ID else ""),
                "crop": f.crop,
                "acres": v("season.acres") if "season.acres" in latest else f.acres,
                "units": units,
                "days": int(v("season.n_days")),
                "b2_water": v("season.B2.water_m3"),
                "b5_water": v("season.B5.water_m3"),
                "water_pct": v("season.b5_vs_b2.water_pct"),
                "diesel_l": v("season.b5_vs_b2.diesel_l"),
                "wheat": v("season.b5_vs_b2.wheat_maunds_per_acre"),
                "value": v("season.b5_vs_b2.rupees_per_acre"),
                "served_b2": v("season.b5_vs_b2.days_all_units_served_b2"),
                "served_b5": v("season.b5_vs_b2.days_all_units_served_b5"),
                "stress_b2": v("season.B2.stress_days"),
                "stress_b5": v("season.B5.stress_days"),
                "crop_like": crop_like,
            }
        )
    return out


def markdown(rs: list[dict[str, Any]] | None = None) -> str:
    rs = rows() if rs is None else rs
    if not rs:
        return "No farm has a finished season replay yet (`python -m evenfield.farms run FARM --date auto`)."
    lines: list[str] = []
    for crop in (c for c in profiles() if any(r["crop"] == c for r in rs)):
        lines += [""] if lines else []
        lines += _section(crop, [r for r in rs if r["crop"] == crop])
    return "\n".join(lines)


def _section(crop: str, rs: list[dict[str, Any]]) -> list[str]:
    p = profile(crop)
    word = YIELD_WORD.get(crop, crop.capitalize())
    usual = (
        "continuous flooding: every unit is flooded again as soon as the standing water has gone anywhere; EvenField"
        " plans safe alternate wetting and drying, docs/crops/DECISIONS.md C10"
        if p.paddy is not None
        else "a rule that floods every unit when any part of the farm nears its stress line"
    )
    lines = [
        f"### {crop.capitalize()}, {p.season_name}",
        "",
        f"Season replay of {p.season_name} on a diesel well, EvenField against usual practice ({usual}). A positive"
        " difference means EvenField did better.",
        "",
        "| Farm | Acres | Units | Days | Water, usual practice (m³) | Water, EvenField (m³) | Water saved |"
        f" Diesel saved (L) | {word} (maunds/acre) | Value (Rs/acre) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rs:
        lines.append(
            f"| {r['name']} | {r['acres']:.1f} | {r['units']} | {r['days']} | {r['b2_water']:,.0f} |"
            f" {r['b5_water']:,.0f} | {_signed(r['water_pct'], 1)} % | {_signed(r['diesel_l'])} |"
            f" {_signed(r['wheat'], 2)} | {_signed(r['value'])} |"
        )
    lines += [
        "",
        "Days with no unit stressed, and stress-days (the farm's area above its stress line, counted in stressed"
        " units, summed over days):",
        "",
        "| Farm | Days with no unit stressed: usual practice | EvenField | Stress-days: usual practice | EvenField |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in rs:
        lines.append(
            f"| {r['name']} | {100 * r['served_b2']:.0f} % | {100 * r['served_b5']:.0f} % |"
            f" {r['stress_b2']:.1f} | {r['stress_b5']:.1f} |"
        )
    farms = [r for r in rs if r["id"] != PILOT_ID]
    if len(farms) >= 2:
        w = [r["water_pct"] for r in farms]
        val = [r["value"] for r in farms]
        wh = [r["wheat"] for r in farms]
        shared = Registry().latest()
        seeds = [f"season.seeds.b5_vs_b2.wheat_maunds_per_acre.{m}" for m in ("min", "max")]
        noise = (
            f" On the pilot, four paired sampling seeds gave from {_signed(float(shared[seeds[0]].value), 2)} to"
            f" {_signed(float(shared[seeds[1]].value), 2)} maunds per acre; each farm's replay uses one seed."
            if crop == "wheat" and all(k in shared for k in seeds)
            else " Each farm's replay uses one sampling seed."
        )
        if len(farms) == 2:  # two farms: both figures, not a median
            a, b = farms
            water = (
                f"{a['water_pct']:.1f} % and {b['water_pct']:.1f} % less"
                if min(a["water_pct"], b["water_pct"]) >= 0
                else f"{_less(a['water_pct'])} and {_less(b['water_pct'])}"
            )
            summary = (
                f"On the two {crop} demonstration farms ({a['name']} and {b['name']}), EvenField used {water} water"
                f" than usual practice, for a value of Rs {a['value']:,.0f} and Rs {b['value']:,.0f} per acre. The"
                f" {word.lower()} difference was {_signed(a['wheat'], 2)} and {_signed(b['wheat'], 2)} maunds per acre."
            )
        else:
            span = (
                f"from {min(w):.1f} % to {max(w):.1f} %" if min(w) >= 0 else f"from {_less(min(w))} to {_less(max(w))}"
            )
            summary = (
                f"Across the {len(farms)} {crop} demonstration farms, EvenField used a median"
                f" {_less(statistics.median(w))} water than usual practice ({span}), for a median value of"
                f" Rs {statistics.median(val):,.0f} per acre (from Rs {min(val):,.0f} to Rs {max(val):,.0f}). The"
                f" {word.lower()} difference ranges from {_signed(min(wh), 2)} to {_signed(max(wh), 2)} maunds per acre."
            )
        lines += ["", summary + noise]
    flagged = [r["name"] for r in rs if r["crop_like"] is False]
    if flagged:
        ref = "M14" if crop == "wheat" else "docs/crops/DECISIONS.md C05"
        lines += [
            "",
            f"Not {crop}-like in their own NDVI ({ref}), so their figures assume {crop}: {', '.join(flagged)}.",
        ]
    return lines


def write(path: Path = COVERAGE, check: bool = False) -> bool:
    """Write the table between the markers; with ``check``, only report whether the file is current."""
    text = path.read_text(encoding="utf-8")
    i, j = text.index(START) + len(START), text.index(END)
    new = text[:i] + "\n" + markdown() + "\n" + text[j:]
    if check:
        return new == text
    path.write_text(new, encoding="utf-8")
    return True
