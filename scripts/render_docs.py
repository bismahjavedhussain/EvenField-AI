"""Render the v2 documents from their templates, taking every number from the results registry.

Templates (docs/v2/*_template.md) hold placeholders:

* ``{{key}}`` or ``{{key|fmt}}``: the latest registry value of ``key``;
* ``{{ci:key|fmt}}``: its interval, as ``[lo, hi]``;
* ``{{a:name}}`` or ``{{a:name|fmt}}``: a default from configs/assumptions.yaml; ``{{a:name|range}}`` its range;
* ``{{table:name}}``: a generated table (assumptions, policies, pilot_variants, scenarios, sensitivity, keys).

Formats: int, f0-f3, pct (a fraction as %), pct1, pkr, signed_f1, signed_f2, signed_int, abs_ versions of int,
f1, f2, f3 and pkr (for "x less" phrasing), and lessmore (the word "less" for a positive saving, "more" otherwise).
An unresolved key stops the run with a list of what is missing.

Outputs: docs/TECHNICAL_PAPER_V2.md, the v2 section of README.md and the v2 addendum of docs/MODEL_CARD.md
(between ``<!-- v2:start -->`` and ``<!-- v2:end -->``), and docs/v2/REPORT.md. ``--check`` renders in memory and
fails if a file on disk differs, so a stale document is caught.

Usage::

    python scripts/render_docs.py [--check]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evenfield.registry import Assumptions, Registry  # noqa: E402

V2 = ROOT / "docs" / "v2"
START, END = "<!-- v2:start -->", "<!-- v2:end -->"
PLACEHOLDER = re.compile(r"\{\{\s*(?:(a|ci|table):)?([A-Za-z0-9_.\-]+)\s*(?:\|\s*([a-z_0-9]+)\s*)?\}\}")
POLICIES = ["B0", "B1", "B2", "F", "B3", "B4", "B5", "oracle"]
POLICY_NAMES = {
    "B0": "B0 no irrigation",
    "B1": "B1 calendar",
    "B2": "B2 usual practice",
    "F": "F observed practice (radar-detected dates)",
    "B3": "B3 v1 rule",
    "B4": "B4 deterministic plan",
    "B5": "**B5 EvenField**",
    "oracle": "oracle (knows the weather and soil)",
}
VARIANTS = ["diesel", "diesel_with_canal", "grid", "grid_with_canal", "solar", "solar_with_canal"]
SENSITIVITY = {
    "pump_discharge_lps": "Pump discharge (L/s)",
    "application_efficiency": "Storage efficiency",
    "within_unit_correlation": "Within-unit correlation",
    "expected_yield_maunds_per_acre": "Expected yield (maunds/acre)",
    "groundwater_price_pkr_per_m3": "Groundwater price (Rs/m³)",
}  # the canal turn is a scenario (S11, S12), not a sensitivity end (docs/farms/DECISIONS.md M03)
SCENARIOS = {
    "S04": "No Sentinel-2 in December and January",
    "S08": "Grid supply 8 hours a day all season",
    "S10": "Diesel price up 25 %",
    "S11": "A weekly canal turn of 1.5 hours",
    "S12": "A weekly canal turn of 12 hours",
}


def fmt_value(v, f: str | None) -> str:
    if f == "lessmore":  # a saving (positive) reads "less", a negative saving "more"
        return "less" if v > 0 else "more"
    if f == "cheaperdearer":  # the other policy against EvenField: a positive value favours EvenField
        return "dearer" if v > 0 else "cheaper"
    if f == "lowerhigher":  # a difference "x minus y": negative means x is lower
        return "lower" if v < 0 else "higher"
    if f == "underover":  # an estimate minus the reference: negative means an underestimate
        return "under" if v < 0 else "over"
    if f in (None, "raw") or isinstance(v, str):
        if isinstance(v, float):
            return f"{v:,.4g}" if abs(v) < 1e4 else f"{v:,.0f}"
        return str(v)
    neg = v < 0
    sign = "−" if neg else ""
    a = abs(v)
    base = f.removeprefix("abs_").removeprefix("signed_")
    out = {
        "int": f"{a:,.0f}",
        "f0": f"{a:,.0f}",
        "f1": f"{a:,.1f}",
        "f2": f"{a:,.2f}",
        "f3": f"{a:,.3f}",
        "pct": f"{100 * a:,.0f} %",
        "pct1": f"{100 * a:,.1f} %",
        "pkr": f"Rs {a:,.0f}",
    }.get(base)
    if out is None:
        raise KeyError(f"unknown format {f!r}")
    if f.startswith("abs_"):
        return out
    if f.startswith("signed_"):
        return ("+" if v > 0 else sign) + out
    return sign + out


class Renderer:
    def __init__(self) -> None:
        self.reg = Registry().latest()
        self.a = Assumptions()
        self.used: dict[str, object] = {}
        self.missing: list[str] = []

    # ------------------------------------------------------------------ values
    def value(self, key: str, f: str | None) -> str:
        e = self.reg.get(key)
        if e is None:
            self.missing.append(key)
            return f"⟦{key}⟧"
        self.used[key] = e
        return fmt_value(e.value, f)

    def interval(self, key: str, f: str | None) -> str:
        e = self.reg.get(key)
        if e is None or not e.interval:
            self.missing.append(f"ci:{key}")
            return f"⟦ci:{key}⟧"
        self.used[key] = e
        lo, hi = e.interval
        return f"[{fmt_value(lo, f)}, {fmt_value(hi, f)}]"

    def assumption(self, name: str, f: str | None) -> str:
        item = self.a.items_.get(name)
        if item is None:
            self.missing.append(f"a:{name}")
            return f"⟦a:{name}⟧"
        if f == "range":
            return "–" if not item.range else f"{item.range[0]:g}–{item.range[1]:g}"
        v = item.value
        return fmt_value(v, f) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)

    # ------------------------------------------------------------------ tables
    def _v(self, key: str, f: str) -> str:
        return self.value(key, f) if key in self.reg else "–"

    def table(self, name: str) -> str:
        if name == "assumption_count":
            return str(len(self.a.items_))
        if name == "assumptions":
            rows = ["| Assumption | Value | Range | Source |", "|---|---|---|---|"]
            for n, it in self.a.items_.items():
                v = it.value if not isinstance(it.value, list) else ", ".join(map(str, it.value))
                rng = "" if not it.range else f"{it.range[0]:g}–{it.range[1]:g}"
                src = str(it.source).replace("|", "/")
                rows.append(f"| `{n}` | {v} | {rng} | {src} |")
            return "\n".join(rows)
        if name == "policies":
            rows = [
                "| Policy | Water (m³) | Pump hours | Energy (Rs) | Wheat at risk (maunds/acre) | Field stress-days "
                "| Days with no unit stressed | Deep percolation (mm) |",
                "|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
            for p in POLICIES:
                k = f"season.{p}."
                rows.append(
                    f"| {POLICY_NAMES[p]} | {self._v(k + 'water_m3', 'int')} | {self._v(k + 'pump_hours', 'int')} "
                    f"| {self._v(k + 'energy_cost_pkr', 'int')} | {self._v(k + 'wheat_loss_maunds_per_acre', 'f3')} "
                    f"| {self._v(k + 'stress_days', 'f1')} | {self._v(k + 'days_all_units_served', 'pct')} "
                    f"| {self._v(k + 'deep_percolation_mm', 'f1')} |"
                )
            return "\n".join(rows)
        if name == "pilot_policies":
            rows = [
                "| Policy | Expected wheat loss (maunds/acre) | Water (m³) | Energy (Rs) | Field stress-days "
                "| Realised wheat loss (maunds/acre) |",
                "|---|---:|---:|---:|---:|---:|",
            ]
            for p in [q for q in POLICIES if q != "F"]:  # the observed practice has no pilot-week run
                k = f"pilot.diesel.{p}."
                rows.append(
                    f"| {POLICY_NAMES[p]} | {self._v(k + 'wheat_loss_maunds_per_acre', 'f3')} "
                    f"| {self._v(k + 'water_applied_m3', 'int')} | {self._v(k + 'energy_cost_pkr', 'int')} "
                    f"| {self._v(k + 'stress_days', 'f2')} | {self._v(k + 'realised.wheat_loss_maunds_per_acre', 'f3')} |"
                )
            return "\n".join(rows)
        if name == "pilot_variants":
            rows = [
                "| Well and canal | Usual practice: water (m³), energy (Rs), wheat at risk | EvenField: water (m³), "
                "energy (Rs), wheat at risk |",
                "|---|---|---|",
            ]
            for vn in VARIANTS:
                cells = []
                for p in ("B2", "B5"):
                    k = f"pilot.{vn}.{p}."
                    cells.append(
                        f"{self._v(k + 'water_applied_m3', 'int')} · {self._v(k + 'energy_cost_pkr', 'pkr')} · "
                        f"{self._v(k + 'wheat_loss_maunds_per_acre', 'f3')}"
                    )
                rows.append(f"| {vn.replace('_with_canal', ' + canal turn')} | {cells[0]} | {cells[1]} |")
            return "\n".join(rows)
        if name == "scenarios":
            rows = [
                "| Scenario | Value (Rs/acre) | Water saved (m³) | Wheat protected (maunds/acre) "
                "| Days with no unit stressed: EvenField / usual practice |",
                "|---|---:|---:|---:|---:|",
                f"| Main replay (diesel) | {self._v('season.b5_vs_b2.rupees_per_acre', 'int')} "
                f"| {self._v('season.b5_vs_b2.water_m3', 'int')} | {self._v('season.b5_vs_b2.wheat_maunds_per_acre', 'f3')} "
                f"| {self._v('season.b5_vs_b2.days_all_units_served_b5', 'pct')} / "
                f"{self._v('season.b5_vs_b2.days_all_units_served_b2', 'pct')} |",
            ]
            for sid, desc in SCENARIOS.items():
                k = f"scenario.{sid}."
                rows.append(
                    f"| {sid}: {desc} | {self._v(k + 'b5_vs_b2.rupees_per_acre', 'int')} "
                    f"| {self._v(k + 'b5_vs_b2.water_m3', 'int')} | {self._v(k + 'b5_vs_b2.wheat_maunds_per_acre', 'f3')} "
                    f"| {self._v(k + 'b5_days_all_units_served', 'pct')} / {self._v(k + 'b2_days_all_units_served', 'pct')} |"
                )
            return "\n".join(rows)
        if name == "sensitivity":
            rows = [
                "| Assumption | Low end | High end | Value at low (Rs/acre) | Value at high (Rs/acre) |",
                "|---|---:|---:|---:|---:|",
            ]
            for a, label in SENSITIVITY.items():  # the settings the runs actually used, from the registry
                rows.append(
                    f"| {label} | {self._v(f'sensitivity.{a}.low.setting', 'raw')} "
                    f"| {self._v(f'sensitivity.{a}.high.setting', 'raw')} "
                    f"| {self._v(f'sensitivity.{a}.low.rupees_per_acre', 'int')} "
                    f"| {self._v(f'sensitivity.{a}.high.rupees_per_acre', 'int')} |"
                )
            return "\n".join(rows)
        if name == "keys":
            rows = ["| Registry key | Value | Unit | Run |", "|---|---|---|---|"]
            for k in sorted(self.used):
                e = self.used[k]
                v = e.value if not isinstance(e.value, list) else f"list of {len(e.value)}"
                rows.append(f"| `{k}` | {fmt_value(v, None)} | {e.unit} | {e.run_id} |")
            return "\n".join(rows)
        self.missing.append(f"table:{name}")
        return f"⟦table:{name}⟧"

    # ------------------------------------------------------------------ rendering
    def render(self, text: str) -> str:
        def sub(m: re.Match) -> str:
            kind, key, f = m.group(1), m.group(2), m.group(3)
            if kind == "a":
                return self.assumption(key, f)
            if kind == "ci":
                return self.interval(key, f)
            if kind == "table":
                return "{{table:keys}}" if key == "keys" else self.table(key)
            return self.value(key, f)

        out = PLACEHOLDER.sub(sub, text)
        return out.replace("{{table:keys}}", self.table("keys")) if "{{table:keys}}" in out else out


def splice(doc: str, block: str, before: str | None) -> str:
    """Put ``block`` between the v2 markers, inserting the markers before ``before`` (or at the end) if absent."""
    block = f"{START}\n{block.strip()}\n{END}"
    if START in doc and END in doc:
        return doc[: doc.index(START)] + block + doc[doc.index(END) + len(END) :]
    if before and before in doc:
        i = doc.index(before)
        return doc[:i] + block + "\n\n" + doc[i:]
    return doc.rstrip() + "\n\n" + block + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="fail if a rendered document differs from the file on disk")
    args = ap.parse_args()
    header = (
        "<!-- Rendered by scripts/render_docs.py from {src} and results/registry.jsonl; edit the template, "
        "not this file. -->\n\n"
    )
    outputs: dict[Path, str] = {}
    r = Renderer()
    outputs[ROOT / "docs" / "TECHNICAL_PAPER_V2.md"] = header.format(src="docs/v2/paper_template.md") + r.render(
        (V2 / "paper_template.md").read_text(encoding="utf-8")
    )
    if (V2 / "report_template.md").exists():
        rr = Renderer()
        outputs[V2 / "REPORT.md"] = header.format(src="docs/v2/report_template.md") + rr.render(
            (V2 / "report_template.md").read_text(encoding="utf-8")
        )
        r.missing += rr.missing
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    rm = Renderer()
    outputs[ROOT / "README.md"] = splice(
        readme, rm.render((V2 / "readme_v2_template.md").read_text(encoding="utf-8")), "## Repository layout"
    )
    card = (ROOT / "docs" / "MODEL_CARD.md").read_text(encoding="utf-8")
    rc = Renderer()
    outputs[ROOT / "docs" / "MODEL_CARD.md"] = splice(
        card, rc.render((V2 / "model_card_v2_template.md").read_text(encoding="utf-8")), None
    )
    missing = sorted(set(r.missing + rm.missing + rc.missing))
    if missing:
        print("unresolved placeholders:\n  " + "\n  ".join(missing))
        return 1
    stale = []
    for path, text in outputs.items():
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if args.check:
            if old != text:
                stale.append(path.relative_to(ROOT).as_posix())
        elif old != text:
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT).as_posix()}")
    if stale:
        print("stale (run scripts/render_docs.py):\n  " + "\n  ".join(stale))
        return 1
    print(
        f"{len(outputs)} documents {'checked' if args.check else 'rendered'}; {len(r.used)} registry keys in the paper"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
