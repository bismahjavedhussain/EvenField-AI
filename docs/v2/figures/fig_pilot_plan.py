"""Figure: the pilot week's hour-by-hour plans (issued Tue 10 Mar 2026, 06:00 local time) as Gantt charts, one row per
irrigation unit: usual practice and EvenField on the diesel well, and EvenField on the 8-hour grid well with the canal
turn. Reads data/v2/pilot/pilot_week.json and writes docs/assets/v2_fig_pilot_plan.png."""

from __future__ import annotations

import json

import pandas as pd
from common import ASSETS, CANAL, GRID, INK, INK2, ROOT, SURFACE, UNIT_COLORS, WATER, _style
from matplotlib import pyplot as plt

from evenfield.decision.actions import merge_actions

PANELS = [
    ("diesel", "B2", "Usual practice, diesel well: flood every unit head to tail"),
    ("diesel", "B5", "EvenField, diesel well"),
    ("grid_with_canal", "B5", "EvenField, grid well (8 h from 22:00) with the Wednesday canal turn"),
]


def main() -> None:
    _style()
    pw = json.loads((ROOT / "data" / "v2" / "pilot" / "pilot_week.json").read_text(encoding="utf-8"))
    issued = pd.Timestamp(pw["issued"][:16])
    units = sorted(
        {a["unit_id"] for v in pw["variants"].values() for p in v["policies"].values() for a in p["actions"]}
    )
    fig, axes = plt.subplots(len(PANELS), 1, figsize=(13, 2.0 * len(PANELS) + 0.6), facecolor=SURFACE, sharex=True)
    for ax, (vn, pol, title) in zip(axes, PANELS, strict=True):
        acts = merge_actions(pw["variants"][vn]["policies"][pol]["actions"])
        # tube-well runs first, canal water on top as a slimmer bar: a unit can take both in the same hours
        for a in sorted(acts, key=lambda a: a["source"] == "canal"):
            h0 = (pd.Timestamp(a["start"][:16]) - issued).total_seconds() / 3600
            h1 = (pd.Timestamp(a["end"][:16]) - issued).total_seconds() / 3600
            row = len(units) - 1 - units.index(a["unit_id"])
            canal = a["source"] == "canal"
            ax.barh(
                row + (0.16 if canal else 0),
                h1 - h0,
                left=h0,
                height=0.28 if canal else 0.6,
                color=CANAL if canal else WATER,
                edgecolor=SURFACE if canal else "none",
                lw=0.8,
            )
            if h1 - h0 >= 10:
                ax.text(h0 + 0.8, row, f"{a['hours_per_killa']:g} h/killa", va="center", fontsize=7.5, color="#0b0b0b")
        ax.set_yticks(range(len(units)))
        ax.set_yticklabels(units[::-1], fontsize=9)
        for lab, u in zip(ax.get_yticklabels(), units[::-1], strict=True):
            lab.set_color(UNIT_COLORS[units.index(u) % 4])
            lab.set_fontweight("bold")
        ax.set_title(title, color=INK, fontsize=10, loc="left")
        ax.set_facecolor(SURFACE)
        for d in range(0, 8):
            h = (issued.normalize() + pd.Timedelta(days=d) - issued).total_seconds() / 3600
            if 0 <= h <= 168:
                ax.axvline(h, color=GRID, lw=0.6)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    ticks = [(issued.normalize() + pd.Timedelta(days=d) - issued).total_seconds() / 3600 for d in range(1, 8)]
    axes[-1].set_xticks(ticks)
    axes[-1].set_xticklabels([(issued.normalize() + pd.Timedelta(days=d)).strftime("%a %d") for d in range(1, 8)])
    axes[-1].set_xlim(0, 168)
    axes[-1].set_xlabel("local time (UTC+5) from the issue time, Tue 10 Mar 2026 06:00", color=INK2)
    handles = [plt.Rectangle((0, 0), 1, 1, color=WATER), plt.Rectangle((0, 0), 1, 1, color=CANAL)]
    fig.legend(handles, ["tube well", "canal turn"], loc="upper right", frameon=False, labelcolor=INK, ncol=2)
    fig.tight_layout()
    out = ASSETS / "v2_fig_pilot_plan.png"
    fig.savefig(out, dpi=150, bbox_inches="tight", facecolor=SURFACE)
    print(out)


if __name__ == "__main__":
    main()
