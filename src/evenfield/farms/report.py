"""The season results of every farm that has been run, as Markdown for ``docs/farms/COVERAGE.md``.

The table sits between the ``farms:results`` markers and is read from each farm's own registry (and, for the pilot,
from the shared one), so the document cannot drift from the runs: ``--check`` fails when it is out of date.

python -m evenfield.farms report [--check]
"""

from __future__ import annotations

import statistics
from pathlib import Path
from typing import Any

from evenfield.core.config import PROJECT_ROOT
from evenfield.farms.catalogue import PILOT_ID, Catalogue
from evenfield.farms.context import FarmContext
from evenfield.farms.export import season_ready
from evenfield.registry import Assumptions, Registry

COVERAGE = PROJECT_ROOT / "docs" / "farms" / "COVERAGE.md"
START, END = "<!-- farms:results:start -->", "<!-- farms:results:end -->"


def _signed(x: float, digits: int = 0) -> str:
    s = f"{abs(x):,.{digits}f}"
    return s if round(x, digits) == 0 else ("+" if x > 0 else "−") + s


def rows() -> list[dict[str, Any]]:
    """One row per farm with a finished season replay, the pilot first. Only the pilot and the demonstration farms: the
    table goes into a committed document, and farms added in live mode stay local (docs/farms/DECISIONS.md, M20)."""
    out = []
    for f in Catalogue().list():
        if f.kind not in ("pilot", "demo"):
            continue
        if f.id == PILOT_ID:
            latest, units, wheat_like = Registry().latest(), int(Assumptions()["irrigation_units_k"]), True
        else:
            ctx = FarmContext(f)
            if ctx.kind == "pilot" or not season_ready(ctx):
                continue
            latest, units = ctx.registry().latest(), ctx.units_k()
            wheat_like = ctx.phenology().get("wheat_like")
        if "season.b5_vs_b2.water_m3" not in latest:
            continue

        def v(key: str, latest: dict = latest) -> float:
            return float(latest[key].value)

        out.append(
            {
                "id": f.id,
                "name": f.name.replace(" demonstration farm", "") + (" (pilot)" if f.id == PILOT_ID else ""),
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
                "wheat_like": wheat_like,
            }
        )
    return out


def markdown(rs: list[dict[str, Any]] | None = None) -> str:
    rs = rows() if rs is None else rs
    if not rs:
        return "No farm has a finished season replay yet (`python -m evenfield.farms run FARM --date auto`)."
    lines = [
        "Season replay of Rabi 2025-26 on a diesel well, EvenField against usual practice (a rule that floods every"
        " unit when any part of the farm nears its stress line). A positive difference means EvenField did better.",
        "",
        "| Farm | Acres | Units | Days | Water, usual practice (m³) | Water, EvenField (m³) | Water saved |"
        " Diesel saved (L) | Wheat (maunds/acre) | Value (Rs/acre) |",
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
            f" On the pilot, four paired sampling seeds gave from {float(shared[seeds[0]].value):.2f} to"
            f" {float(shared[seeds[1]].value):.2f} maunds per acre; each farm's replay uses one seed."
            if all(k in shared for k in seeds)
            else " Each farm's replay uses one sampling seed."
        )
        lines += [
            "",
            f"Across the {len(farms)} demonstration farms, EvenField used a median {statistics.median(w):.1f} % less"
            f" water than usual practice (from {min(w):.1f} % to {max(w):.1f} %), for a median value of"
            f" Rs {statistics.median(val):,.0f} per acre (from Rs {min(val):,.0f} to Rs {max(val):,.0f}). The wheat"
            f" difference ranges from {min(wh):.2f} to {max(wh):.2f} maunds per acre.{noise}",
        ]
    flagged = [r["name"] for r in rs if r["wheat_like"] is False]
    if flagged:
        lines += ["", f"Not wheat-like in their own NDVI (M14), so their figures assume wheat: {', '.join(flagged)}."]
    return "\n".join(lines)


def write(path: Path = COVERAGE, check: bool = False) -> bool:
    """Write the table between the markers; with ``check``, only report whether the file is current."""
    text = path.read_text(encoding="utf-8")
    i, j = text.index(START) + len(START), text.index(END)
    new = text[:i] + "\n" + markdown() + "\n" + text[j:]
    if check:
        return new == text
    path.write_text(new, encoding="utf-8")
    return True
