"""Phase 4 figure: stress map, counterfactual trajectories, water and energy economics for the pilot farm.

Same dark tokens as Phases 1-3. Zones keep fixed identity colours (validated categorical order). The two
scenarios are told apart by line style plus direct labels, never by colour alone. Water and money are
drawn as separate panels, with no dual axes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.gridspec import GridSpec
from matplotlib.patches import Polygon as MplPolygon
from shapely.geometry import shape

from evenfield.core.projection import reproject
from evenfield.viz.phase1_figure import GRID, INK, INK2, SURFACE, _style

ZONE_COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05"]  # validated categorical order (Phase 1 palette)
STRESS_RAMP = ["#3a2a20", "#75442e", "#cd632d", "#ffa156"]  # ordinal: unlikely -> very likely
ACCENT = "#338ced"
NEUTRAL = "#6b6b6b"


def _frame(ax, title: str, subtitle: str) -> None:
    ax.set_facecolor(SURFACE)
    ax.set_title(title, pad=16, loc="left", fontsize=10, weight="bold", color=INK)
    ax.text(0.0, 1.012, subtitle, transform=ax.transAxes, fontsize=7.0, color=INK2, va="bottom")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(colors=INK2, labelsize=7)


def render_phase4_figure(
    fc: Any, zones: dict[str, Any], plans: dict[str, Any], stress: dict[str, Any], out_path: Path
) -> Path:
    _style()
    plan, scen = plans["diesel"]
    fig = plt.figure(figsize=(22, 7.6))
    gs = GridSpec(
        1,
        4,
        figure=fig,
        left=0.04,
        right=0.985,
        top=0.80,
        bottom=0.12,
        wspace=0.32,
        width_ratios=[1.15, 1.25, 1.0, 1.0],
    )

    # A. stress probability map ------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 0])
    order = ["unlikely", "possible", "likely", "very likely"]
    for f in stress.get("features", []):
        g = reproject(shape(f["geometry"]), 4326, fc.utm_epsg)
        k = order.index(f["properties"]["class"]) if f["properties"]["class"] in order else 0
        for p in g.geoms if g.geom_type == "MultiPolygon" else [g]:
            ax.add_patch(
                MplPolygon(
                    np.asarray(p.exterior.coords), closed=True, facecolor=STRESS_RAMP[k], edgecolor=SURFACE, lw=1.2
                )
            )
    for i, f in enumerate(sorted(zones.get("features", []), key=lambda f: str(f["properties"].get("zone_id")))):
        g = reproject(shape(f["geometry"]), 4326, fc.utm_epsg)
        for p in g.geoms if g.geom_type == "MultiPolygon" else [g]:
            ax.plot(*np.asarray(p.exterior.coords).T, color=INK, lw=0.9)
        c = g.representative_point()
        ax.text(c.x, c.y, "ABCDEFGH"[i], color=INK, fontsize=11, weight="bold", ha="center", va="center")
    ax.set_aspect("equal")
    ax.autoscale_view()
    ax.set_xticks([])
    ax.set_yticks([])
    present = [c for c in order if any(f["properties"]["class"] == c for f in stress.get("features", []))]
    for j, c in enumerate(present):
        ax.text(0.02, 0.04 + 0.06 * j, f"■ {c}", transform=ax.transAxes, color=STRESS_RAMP[order.index(c)], fontsize=8)
    _frame(
        ax,
        f"A · Chance of crop water stress on {fc.lead_dates[2]}",
        "P(depletion > RAW), conformalised quantiles · no irrigation · letters = management zones",
    )

    # B. counterfactual trajectories ---------------------------------------------------------
    ax = fig.add_subplot(gs[0, 1])
    leads = np.arange(1, len(fc.lead_dates) + 1)
    label_y = []
    for i, z in enumerate(sorted(plan.zones, key=lambda z: z.label)):
        s = scen["zones"].get(z.zone_id)
        if not s:
            continue
        col = ZONE_COLORS[i % len(ZONE_COLORS)]
        none = s["no_irrigation"]
        ax.fill_between(leads, none["p05_mm"], none["p95_mm"], color=col, alpha=0.10, lw=0)
        ax.plot(leads, none["median_mm"], color=col, lw=2.0, marker="o", ms=3.5)
        if "prescription" in s and z.irrigate:
            ax.plot(leads, s["prescription"]["median_mm"], color=col, lw=1.6, ls="--", marker="o", ms=3.5, mfc="none")
        ax.axhline(s["raw_mm"], color=col, lw=0.7, ls=":")
        label_y.append(
            (none["median_mm"][-1], f"zone {z.label}" + (" (dashed: with prescription)" if z.irrigate else ""), col)
        )
    for y_, lab, col in label_y:
        ax.text(leads[-1] + 0.15, y_, lab, color=col, fontsize=7.2, va="center")
    ax.set_xlim(0.7, len(leads) + 3.3)
    ax.set_xticks(leads, [d[5:] for d in fc.lead_dates], fontsize=7)
    ax.set_ylabel("root-zone depletion Dr (mm)", fontsize=7.5)
    _frame(
        ax,
        "B · Un-irrigated vs following the prescription",
        "model in scenario mode · band = 5–95 % (no irrigation) · dotted = RAW (stress threshold)",
    )

    # C. water per event ----------------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 2])
    zs = sorted(plan.zones, key=lambda z: z.label)
    y = np.arange(len(zs))[::-1]
    ax.barh(y + 0.18, [z.baseline_volume_m3 for z in zs], height=0.34, color=NEUTRAL, edgecolor=SURFACE, lw=2)
    ax.barh(y - 0.18, [z.volume_m3 for z in zs], height=0.34, color=ACCENT, edgecolor=SURFACE, lw=2)
    for yi, z in zip(y, zs, strict=True):
        ax.text(z.baseline_volume_m3, yi + 0.18, f" {z.baseline_volume_m3:,.0f}", va="center", fontsize=7, color=INK2)
        ax.text(z.volume_m3, yi - 0.18, f" {z.volume_m3:,.0f}", va="center", fontsize=7, color=INK)
    ax.set_yticks(y, [f"zone {z.label} ({z.area_acres:g} ac)" for z in zs], fontsize=7.5)
    ax.set_xlabel("water this week (m³)", fontsize=7.5)
    t = plan.totals
    _frame(
        ax,
        "C · Water: prescription vs usual flood",
        f"blue = EvenField · grey = uniform 75 mm flood · saved {t['saved_m3']:,.0f} m³ this week",
    )

    # D. energy cost by source --------------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 3])
    srcs = [s for s in ("diesel", "grid", "solar") if s in plans]
    x = np.arange(len(srcs))
    base = [plans[s][0].totals["baseline_cost_pkr"] for s in srcs]
    pres = [plans[s][0].totals["energy_cost_pkr"] for s in srcs]
    ax.bar(x - 0.18, base, width=0.34, color=NEUTRAL, edgecolor=SURFACE, lw=2)
    ax.bar(x + 0.18, pres, width=0.34, color=ACCENT, edgecolor=SURFACE, lw=2)
    for xi, b, p in zip(x, base, pres, strict=True):
        ax.text(xi - 0.18, b, f"{b:,.0f}", ha="center", va="bottom", fontsize=7, color=INK2)
        ax.text(xi + 0.18, p, f"{p:,.0f}", ha="center", va="bottom", fontsize=7, color=INK)
    ax.set_xticks(x, [f"{s} well" for s in srcs], fontsize=7.5)
    ax.set_ylabel("marginal energy cost this week (PKR)", fontsize=7.5)
    ax.axhline(0, color=GRID, lw=0.8)
    _frame(
        ax,
        "D · Energy cost by well type",
        f"diesel Rs {plan.prices['diesel_pkr_per_l']:.0f}/L (OGRA) · grid Rs {plan.prices['grid_pkr_per_kwh']:.2f}/kWh (NEPRA) · solar: free at the margin",
    )

    fig.text(0.04, 0.93, "EvenField AI", fontsize=19, weight="bold", color=INK, va="bottom")
    fig.text(
        0.115,
        0.932,
        f"Phase 4 · prescriptions for the Jaranwala pilot farm, issued {fc.t0}",
        fontsize=12.5,
        color=INK,
        va="bottom",
    )
    fig.text(
        0.04,
        0.875,
        f"{plan.totals['area_acres']:g} acres · {len(plan.zones)} zones · zones to irrigate this week: "
        f"{plan.totals['zones_to_irrigate']} · pump hours {plan.totals['pump_hours']:.1f} · diesel {plan.totals['fuel_l']:.0f} L · "
        f"CO₂ avoided {plan.totals['saved_co2_kg']:,.0f} kg (diesel) vs a uniform 75 mm flood",
        fontsize=9,
        color=INK2,
        va="bottom",
    )
    fig.text(
        0.04,
        0.025,
        "Contains modified Copernicus Sentinel data 2023–2026 · S1 RTC: Microsoft Planetary Computer/Catalyst CC BY 4.0 · "
        "Weather: Open-Meteo.com (CC BY 4.0) · FAO-56 (Allen et al. 1998)",
        fontsize=6.8,
        color=INK2,
        va="bottom",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    return out_path
