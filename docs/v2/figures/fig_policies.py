"""Figure: every policy over the Rabi 2025-26 replay on the same diesel well, as small multiples (water applied,
energy cost, wheat at risk, field stress-days), EvenField highlighted. Values from the registry (season.*) and
written to docs/assets/v2_fig_policies.png."""

from __future__ import annotations

from common import ASSETS, GRID, INK, INK2, POLICY_COLORS, POLICY_NAMES, SURFACE, _style, registry
from matplotlib import pyplot as plt

ORDER = ["B0", "B1", "B2", "F", "B3", "B4", "B5", "oracle"]
METRICS = [
    ("water_m3", "water applied (m³)", "{:,.0f}"),
    ("energy_cost_pkr", "energy cost (Rs)", "{:,.0f}"),
    ("wheat_loss_maunds_per_acre", "wheat at risk (maunds/acre)", "{:.2f}"),
    ("stress_days", "field stress-days", "{:.1f}"),
]


def main() -> None:
    _style()
    reg = registry()
    fig, axes = plt.subplots(1, 4, figsize=(15, 3.6), facecolor=SURFACE, sharey=True)
    for ax, (m, title, f) in zip(axes, METRICS, strict=True):
        vals = [reg[f"season.{p}.{m}"].value for p in ORDER]
        y = range(len(ORDER))[::-1]
        ax.barh(list(y), vals, color=[POLICY_COLORS[p] for p in ORDER], height=0.62)
        xmax = max(vals) or 1.0
        for yi, v, p in zip(y, vals, ORDER, strict=True):
            ax.text(
                v + 0.015 * xmax,
                yi,
                f.format(v),
                va="center",
                fontsize=8.5,
                color=INK,
                fontweight="bold" if p == "B5" else "normal",
            )
        ax.set_xlim(0, xmax * 1.32)
        ax.set_title(title, color=INK, fontsize=10, loc="left")
        ax.set_facecolor(SURFACE)
        ax.grid(axis="x", color=GRID, lw=0.6)
        ax.tick_params(axis="x", colors=INK2, labelsize=8)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    axes[0].set_yticks(list(range(len(ORDER))[::-1]))
    axes[0].set_yticklabels([POLICY_NAMES[p] for p in ORDER], color=INK, fontsize=9)
    for lab in axes[0].get_yticklabels():
        if lab.get_text().startswith("B5"):
            lab.set_fontweight("bold")
    fig.suptitle("Rabi 2025-26 replay, diesel well, 129 decision days", color=INK, fontsize=12, x=0.01, ha="left")
    fig.tight_layout()
    out = ASSETS / "v2_fig_policies.png"
    fig.savefig(out, dpi=150, bbox_inches="tight", facecolor=SURFACE)
    print(out)


if __name__ == "__main__":
    main()
