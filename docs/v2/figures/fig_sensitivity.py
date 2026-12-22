"""Figure: robustness of EvenField's season value (energy saved plus wheat protected against usual practice, Rs per
acre). Left: each assumption at the low and high end of its range (sensitivity.*), against the main run; right: the
scenarios against their own usual-practice runs (scenario.*) and the main replay (season.*). Canal turns are scenarios
(S11, S12), not an assumption range (docs/farms/DECISIONS.md). Writes docs/assets/v2_fig_sensitivity.png."""

from __future__ import annotations

from common import ASSETS, COST, GRID, INK, INK2, SAVINGS, SURFACE, WATER, _style, registry
from matplotlib import pyplot as plt

NAMES = {
    "pump_discharge_lps": "pump discharge (L/s)",
    "application_efficiency": "storage efficiency",
    "within_unit_correlation": "within-unit correlation",
    "expected_yield_maunds_per_acre": "expected yield (maunds/acre)",
    "groundwater_price_pkr_per_m3": "groundwater price (Rs/m³)",
}
LOW, HIGH = "#7fb6e0", "#e9a23b"


def main() -> None:
    _style()
    reg = registry()
    base = reg["sensitivity.base.rupees_per_acre"].value
    rows = []
    for a, name in NAMES.items():
        lo, hi = reg[f"sensitivity.{a}.low.rupees_per_acre"].value, reg[f"sensitivity.{a}.high.rupees_per_acre"].value
        rows.append((name, lo, hi))
    rows.sort(key=lambda r: abs(r[2] - r[1]))

    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(14, 4.2), facecolor=SURFACE, gridspec_kw={"width_ratios": [1.5, 1]})
    for i, (_name, lo, hi) in enumerate(rows):
        ax.barh(i + 0.17, lo - base, left=base, height=0.32, color=LOW)
        ax.barh(i - 0.17, hi - base, left=base, height=0.32, color=HIGH)
        ax.text(max(lo, base) + 60, i + 0.17, f"Rs {lo:,.0f}", va="center", fontsize=8, color=INK)
        ax.text(max(hi, base) + 60, i - 0.17, f"Rs {hi:,.0f}", va="center", fontsize=8, color=INK)
    ax.axvline(base, color=INK2, ls=(0, (3, 3)), lw=1)
    ax.text(base, -0.85, f"main run Rs {base:,.0f}", color=INK2, fontsize=8.5, ha="center", va="top")
    ax.set_ylim(-1.2, len(rows) - 0.4)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows], color=INK, fontsize=9)
    ax.set_xlabel("EvenField's season value (Rs per acre)", color=INK2)
    ax.set_title("Assumption at the low (blue) and high (orange) end of its range", color=INK, fontsize=10, loc="left")

    labels = [
        "main replay",
        "S04 no winter Sentinel-2",
        "S08 8-hour grid",
        "S10 diesel +25 %",
        "S11 canal turn 1.5 h/week",
        "S12 canal turn 12 h/week",
    ]
    vals = [reg["season.b5_vs_b2.rupees_per_acre"].value] + [
        reg[f"scenario.{s}.b5_vs_b2.rupees_per_acre"].value for s in ("S04", "S08", "S10", "S11", "S12")
    ]
    cols = [SAVINGS, "#9887ef", WATER, COST, "#7fb6e0", "#4f8fc0"]
    y = list(range(len(vals)))[::-1]
    ax2.barh(y, vals, color=cols, height=0.6)
    for yi, v in zip(y, vals, strict=True):
        ax2.text(v + 60, yi, f"Rs {v:,.0f}", va="center", fontsize=8.5, color=INK)
    ax2.set_yticks(y)
    ax2.set_yticklabels(labels, color=INK, fontsize=9)
    ax2.set_xlim(0, max(vals) * 1.3)
    ax2.set_xlabel("EvenField's season value (Rs per acre)", color=INK2)
    ax2.set_title("Scenarios, each against its own usual-practice run", color=INK, fontsize=10, loc="left")
    for a in (ax, ax2):
        a.set_facecolor(SURFACE)
        a.grid(axis="x", color=GRID, lw=0.6)
        a.tick_params(axis="x", colors=INK2, labelsize=8)
        for sp in ("top", "right"):
            a.spines[sp].set_visible(False)
    fig.tight_layout()
    out = ASSETS / "v2_fig_sensitivity.png"
    fig.savefig(out, dpi=150, bbox_inches="tight", facecolor=SURFACE)
    print(out)


if __name__ == "__main__":
    main()
