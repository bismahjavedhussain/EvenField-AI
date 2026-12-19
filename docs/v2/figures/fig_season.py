"""Figure: the Rabi 2025-26 season replay. Farm-average root-zone depletion under usual practice (B2) and EvenField
(B5) against the stress line (RAW), with rain bars on top and each policy's irrigation days on two lanes below.
Reads data/v2/season/series.json (scripts/season_outputs.py) and writes docs/assets/v2_fig_season.png."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from common import ASSETS, GREY, GRID, INK, INK2, RAIN, RAW_LINE, ROOT, SAVINGS, SURFACE, WATER, _style
from matplotlib import dates as mdates
from matplotlib import pyplot as plt


def main() -> None:
    _style()
    s = json.loads((ROOT / "data" / "v2" / "season" / "series.json").read_text(encoding="utf-8"))
    b2, b5 = s["policies"]["B2"], s["policies"]["B5"]
    t = pd.to_datetime(b5["date"])

    fig = plt.figure(figsize=(13, 5.4), facecolor=SURFACE)
    gs = fig.add_gridspec(3, 1, height_ratios=[1.0, 5.0, 0.9], hspace=0.08)
    ax_r, ax, ax_l = fig.add_subplot(gs[0]), fig.add_subplot(gs[1]), fig.add_subplot(gs[2])
    for a in (ax_r, ax, ax_l):
        a.set_facecolor(SURFACE)
        for sp in ("top", "right"):
            a.spines[sp].set_visible(False)

    # rain (mm/day)
    ax_r.bar(t, b5["rain_mm"], width=0.8, color=RAIN)
    ax_r.set_ylabel("rain\n(mm)", color=INK2, fontsize=9)
    ax_r.tick_params(labelbottom=False)

    # depletion
    ax.plot(t, b2["dr_mean"], color=GREY, lw=1.6, label="usual practice (B2)")
    ax.plot(t, b5["dr_mean"], color=SAVINGS, lw=2.0, label="EvenField (B5)")
    ax.plot(t, b5["raw_mean"], color=RAW_LINE, lw=1.3, ls=(0, (4, 3)), label="stress line (RAW)")
    ax.set_ylabel("farm-average depletion (mm)", color=INK2)
    ax.set_ylim(0, max(max(b5["raw_mean"]), max(b2["dr_mean"]), max(b5["dr_mean"])) * 1.08)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.tick_params(labelbottom=False)
    ax.legend(loc="upper left", frameon=False, labelcolor=INK, fontsize=9)

    # irrigation lanes: one row per policy, shade by farm-average depth
    for row, (lab, pol, col) in enumerate((("B2", b2, GREY), ("B5", b5, WATER))):
        mm = np.asarray(pol["irrigation_mm"])
        for day, v in zip(t, mm, strict=True):
            if v > 0:
                ax_l.add_patch(
                    plt.Rectangle(
                        (mdates.date2num(day) - 0.4, 1 - row - 0.35),
                        0.8,
                        0.7,
                        color=col,
                        alpha=0.35 + 0.65 * v / mm.max(),
                    )
                )
        ax_l.text(mdates.date2num(t[0]) - 2, 1 - row, lab, color=INK2, ha="right", va="center", fontsize=9)
    ax_l.set_ylim(-0.6, 1.6)
    ax_l.set_yticks([])
    ax_l.spines["left"].set_visible(False)
    for a in (ax_r, ax, ax_l):
        a.set_xlim(mdates.date2num(t[0]) - 1, mdates.date2num(t[-1]) + 1)
    ax_l.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax_l.set_xlabel("irrigation days (shade: farm-average depth)", color=INK2, fontsize=9)
    fig.suptitle(
        "Rabi 2025-26 replay, diesel well: usual practice against EvenField", color=INK, fontsize=12, x=0.01, ha="left"
    )
    out = ASSETS / "v2_fig_season.png"
    fig.savefig(out, dpi=150, bbox_inches="tight", facecolor=SURFACE)
    print(out)


if __name__ == "__main__":
    main()
