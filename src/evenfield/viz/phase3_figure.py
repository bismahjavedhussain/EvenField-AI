"""Phase 3 figures: ablation, calibration, physics consistency and spatial generalisation.

Uses the same dark tokens and rules as Phases 1-2:
* single-hue bars, with the blue accent reserved for the physics-informed model;
* targets keep their Phase 1 series colours (SSM violet, NDMI orange; root-zone depletion amber,
  the ET colour);
* no dual axes; direct labels for at most 4 lines.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.gridspec import GridSpec

from evenfield.viz.phase1_figure import GRID, INK, INK2, SERIES, SURFACE, _style

ACCENT = SERIES["rain"]
NEUTRAL = "#6b6b6b"
NEUTRAL_LIGHT = "#8f8f8f"
TARGET_COLORS = {"ssm": SERIES["ssm"], "ndmi": SERIES["ndmi"], "dr": SERIES["et0"]}
TARGET_NAMES = {"ssm": "S1 surface soil moisture", "ndmi": "S2 NDMI residual", "dr": "Root-zone depletion"}
SHORT = {
    "optical": "Optical only",
    "optical_sar": "Optical + SAR",
    "fusion_data": "+ FAO-56 inputs, no physics loss",
    "pi_fusion": "Physics-informed fusion",
    "pi_fusion_clay": "PI fusion + Clay v1.5",
    "pi_fusion_noforecast": "PI fusion, no forecast",
}
LADDER = ("optical", "optical_sar", "fusion_data", "pi_fusion", "pi_fusion_clay", "pi_fusion_noforecast")


def _frame(ax, title: str, subtitle: str) -> None:
    ax.set_facecolor(SURFACE)
    ax.set_title(title, pad=16, loc="left", fontsize=10, weight="bold", color=INK)
    ax.text(0.0, 1.012, subtitle, transform=ax.transAxes, fontsize=7.0, color=INK2, va="bottom")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(colors=INK2, labelsize=7)


def _hbars(ax, labels: list[str], values: list[float], highlight: set[int], fmt: str, xlabel: str) -> None:
    y = np.arange(len(labels))[::-1]
    colors = [ACCENT if i in highlight else NEUTRAL for i in range(len(labels))]
    vals = np.nan_to_num(np.array(values, dtype=float))
    ax.barh(y, vals, height=0.62, color=colors, edgecolor=SURFACE, linewidth=2)
    span = max(np.abs(vals).max(), 1e-9)
    for yi, v, raw in zip(y, vals, values, strict=True):
        txt = "n/a" if raw is None or not np.isfinite(raw) else fmt.format(raw)
        ax.text(
            v + (0.02 * span if v >= 0 else -0.02 * span),
            yi,
            txt,
            va="center",
            ha="left" if v >= 0 else "right",
            fontsize=7,
            color=INK,
        )
    ax.set_yticks(y, labels, fontsize=7.2)
    ax.axvline(0, color=GRID, lw=0.8)
    ax.set_xlabel(xlabel, fontsize=7.5)
    lo, hi = min(0.0, vals.min()), max(0.0, vals.max())
    pad = 0.28 * (hi - lo if hi > lo else 1.0)
    ax.set_xlim(lo - (pad if lo < 0 else 0.02 * pad), hi + pad)


def _declutter(ys: list[float], gap: float) -> list[float]:
    """Spread label positions so neighbours are at least ``gap`` apart (order preserved)."""
    order = np.argsort(ys)
    out = np.array(ys, dtype=float)
    for i in range(1, len(order)):
        a, b = order[i - 1], order[i]
        if out[b] - out[a] < gap:
            out[b] = out[a] + gap
    return out.tolist()


def _site_ids(results: dict[str, Any]) -> list[str]:
    if "site_ids" in results:
        return list(results["site_ids"])
    s = results["sites"]
    return sorted(set(s["train"]) | set(s["cal"]) | set(s["test"]))  # tensor-store order (sorted file names)


def _parameters(results: dict[str, Any], run_dir: Path, name: str) -> int:
    v = results["variants"].get(name, {})
    if v.get("parameters"):
        return int(v["parameters"])
    f = run_dir / name / "metrics.json"
    if f.exists():
        return int(json.loads(f.read_text(encoding="utf-8")).get("history", {}).get("parameters", 0))
    return 0


def _get(d: dict, *keys, default=float("nan")):
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            return default
        d = d[k]
    return d


def render_phase3_figure(results: dict[str, Any], run_dir: Path, out_path: Path) -> Path:
    _style()
    V = results["variants"]
    B = results["baselines"]
    present = [k for k in LADDER if k in V]
    fig = plt.figure(figsize=(24, 19.5))
    gs = GridSpec(3, 4, figure=fig, left=0.085, right=0.985, top=0.895, bottom=0.07, wspace=0.46, hspace=0.52)

    # A. SSM skill ladder ------------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 0])
    labels = ["Quantile GBM (29 features)"] + [SHORT[k] for k in present]
    vals = [_get(B, "gbm", "ssm", "skill_vs_persistence")] + [V[k]["ssm"]["skill_vs_persistence"] for k in present]
    hi = {1 + present.index("pi_fusion")} if "pi_fusion" in present else set()
    _hbars(ax, labels, vals, hi, "{:+.3f}", "MSE skill vs persistence (higher is better)")
    _frame(
        ax,
        "A · Ablation: S1 soil-moisture forecast skill",
        "test districts Hafizabad + Sanghar · leads 1–7 pooled · median forecast",
    )

    # B. root-zone depletion RMSE ladder ---------------------------------------------------------
    ax = fig.add_subplot(gs[0, 1])
    labels = ["State persistence", "FAO-56 rollout (forecast)", "Quantile GBM"] + [SHORT[k] for k in present]
    vals = [
        _get(B, "persistence", "dr", "point", "rmse"),
        _get(B, "fao56_rollout", "dr", "point", "rmse"),
        _get(B, "gbm", "dr", "point", "rmse"),
    ] + [V[k]["dr"]["point"]["rmse"] for k in present]
    hi = {3 + present.index("pi_fusion")} if "pi_fusion" in present else set()
    _hbars(ax, labels, vals, hi, "{:.1f}", "RMSE vs FAO-56 reanalysis (mm, lower is better)")
    _frame(
        ax,
        "B · Root-zone depletion forecast (7 days)",
        "reference: FAO-56 dual-Kc driven by observed weather + SAR-detected irrigation",
    )

    # C. SSM skill by lead -------------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 2])
    lines = [k for k in ("optical", "optical_sar", "fusion_data", "pi_fusion") if k in V]
    ends, labs = [], []
    for k in lines:
        by = V[k]["ssm"]["by_lead"]
        leads = sorted(int(x) for x in by)
        sk = [by[str(L)]["skill_vs_persistence"] for L in leads]
        color = ACCENT if k == "pi_fusion" else (NEUTRAL_LIGHT if k == "fusion_data" else NEUTRAL)
        ls = "-" if k in ("pi_fusion", "optical_sar") else "--"
        ax.plot(leads, sk, color=color, lw=2.0, ls=ls, marker="o", ms=4)
        ends.append(sk[-1])
        labs.append(SHORT[k])
    if ends:
        span = max(ax.get_ylim()[1] - ax.get_ylim()[0], 1e-6)
        for y_, lab in zip(_declutter(ends, 0.06 * span), labs, strict=True):
            ax.text(7.15, y_, lab, color=INK, fontsize=6.8, va="center")
    ax.axhline(0, color=GRID, lw=0.8)
    ax.set_xlim(0.7, 10.2)
    ax.set_xticks(range(1, 8))
    ax.set_xlabel("lead (days after t0)", fontsize=7.5)
    ax.set_ylabel("MSE skill vs persistence", fontsize=7.5)
    _frame(ax, "C · Skill by lead day (SSM)", "persistence = last valid SAR observation of the patch")

    # D. reliability -------------------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 3])
    main = V.get("pi_fusion") or V[present[-1]]
    ax.plot([0.45, 0.95], [0.45, 0.95], color=GRID, lw=1.0)
    ends = []
    for t, mk in (("ssm", "o"), ("ndmi", "s"), ("dr", "D")):
        rel = main[t]["reliability"]
        nom = [r["nominal"] for r in rel]
        ax.plot(nom, [r["raw"] for r in rel], color=TARGET_COLORS[t], lw=1.0, ls="--", marker=mk, ms=5, mfc="none")
        ax.plot(nom, [r["cqr"] for r in rel], color=TARGET_COLORS[t], lw=2.0, marker=mk, ms=5)
        ends.append(rel[-1]["cqr"])
    for y_, t in zip(_declutter(ends, 0.035), ("ssm", "ndmi", "dr"), strict=True):
        ax.text(0.955, y_, TARGET_NAMES[t], color=INK, fontsize=6.6, va="center")
    ax.set_xlim(0.45, 1.13)
    ax.set_ylim(0.3, 1.0)
    ax.set_xticks([0.5, 0.8, 0.9])
    ax.set_xlabel("nominal central coverage", fontsize=7.5)
    ax.set_ylabel("empirical coverage, test districts", fontsize=7.5)
    _frame(
        ax,
        "D · Calibration: quantile heads → CQR",
        "hollow dashed = raw quantiles · filled = conformalised (fold-1 districts) · diagonal = ideal",
    )

    # E. 90 % coverage by lead ------------------------------------------------------------------
    ax = fig.add_subplot(gs[1, 0])
    ends, labs = [], []
    for t in ("ssm", "ndmi", "dr"):
        by = main[t]["by_lead"]
        leads = sorted(int(x) for x in by)
        cov = [by[str(L)]["cqr90"]["coverage"] for L in leads]
        ax.plot(leads, cov, color=TARGET_COLORS[t], lw=2.0, marker="o", ms=4)
        ends.append(cov[-1])
        labs.append((TARGET_NAMES[t], INK))
    raw = [main["ssm"]["by_lead"][str(L)]["raw90"]["coverage"] for L in leads]
    ax.plot(leads, raw, color=TARGET_COLORS["ssm"], lw=1.0, ls="--", marker="o", ms=4, mfc="none")
    ends.append(raw[-1])
    labs.append(("SSM raw quantiles", INK2))
    for y_, (lab, col) in zip(_declutter(ends, 0.018), labs, strict=True):
        ax.text(7.15, y_, lab, color=col, fontsize=6.6, va="center")
    ax.axhline(0.9, color=INK2, lw=0.8, ls=":")
    ax.set_xlim(0.7, 10.0)
    ax.set_ylim(min(0.6, min(raw) - 0.03), 1.0)
    ax.set_xticks(range(1, 8))
    ax.set_xlabel("lead (days)", fontsize=7.5)
    ax.set_ylabel("coverage of 90 % interval", fontsize=7.5)
    _frame(ax, "E · 90 % interval coverage by lead", "Mondrian CQR: one conformal offset per lead day and target")

    # F. coverage by district and crop ---------------------------------------------------------
    ax = fig.add_subplot(gs[1, 1])
    rows_ = []
    for t in ("ssm", "ndmi", "dr"):
        for d, m in main[t]["cqr90_by_district"].items():
            rows_.append((f"{TARGET_NAMES[t].split()[0]} · {d}", m["coverage"], t))
        for c, m in main[t]["cqr90_by_crop"].items():
            rows_.append((f"{TARGET_NAMES[t].split()[0]} · {c}", m["coverage"], t))
    ylab = [r[0] for r in rows_]
    yy = np.arange(len(rows_))[::-1]
    for yi, (_, cov, t) in zip(yy, rows_, strict=True):
        ax.plot([0.9, cov], [yi, yi], color=GRID, lw=1.0)
        ax.scatter(cov, yi, s=26, color=TARGET_COLORS[t], zorder=3)
        ax.text(
            cov + 0.006 if cov >= 0.9 else cov - 0.006,
            yi,
            f"{cov:.2f}",
            va="center",
            ha="left" if cov >= 0.9 else "right",
            fontsize=6.2,
            color=INK,
        )
    ax.axvline(0.9, color=INK2, lw=0.8, ls=":")
    ax.set_yticks(yy, ylab, fontsize=6.4)
    covs = [r[1] for r in rows_]
    ax.set_xlim(min(0.75, min(covs) - 0.04), max(1.0, max(covs) + 0.04))
    ax.set_xlabel("CQR 90 % coverage", fontsize=7.5)
    _frame(ax, "F · Conditional coverage (district, crop)", "group coverage is not guaranteed; reported, not tuned")

    # G. site time series: observed vs forecast SSM ----------------------------------------------
    ax = fig.add_subplot(gs[1, 2:4])
    sample = run_dir / "pi_fusion" / "preds_test_sample.npz"
    if sample.exists():
        z = np.load(sample)
        cqr = json.loads(str(z["cqr_ssm"]))
        lead_pick = 3
        off90 = float(cqr["offsets"]["0.9"][str(lead_pick)])
        df = pd.DataFrame(
            {
                "site": z["ssm_site"].astype(int),
                "day": (z["ssm_t0"] + z["ssm_lead"]).astype(int),
                "lead": z["ssm_lead"].astype(int),
                "y": z["ssm_y"],
                "med": z["ssm_q"][:, 3],
                "lo": z["ssm_q"][:, 0] - off90,
                "hi": z["ssm_q"][:, 6] + off90,
                "persist": z["ssm_persist"],
            }
        )
        df = df[df["lead"] == lead_pick]
        site = df["site"].value_counts().index[0]
        g = df[df["site"] == site].groupby("day").mean(numeric_only=True)
        dates = pd.Timestamp("2023-01-01") + pd.to_timedelta(g.index, unit="D")
        ax.fill_between(
            dates, g["lo"].clip(-0.05, 1.05), g["hi"].clip(-0.05, 1.05), color=SERIES["ssm"], alpha=0.18, lw=0
        )
        ax.plot(dates, g["med"], color=SERIES["ssm"], lw=1.6)
        ax.scatter(dates, g["y"], s=9, color=INK, zorder=3)
        ax.plot(dates, g["persist"], color=NEUTRAL, lw=0.9, ls="--")
        names = _site_ids(results)
        sid = names[site] if site < len(names) else str(site)
        ax.set_ylim(-0.05, 1.05)
        ax.set_ylabel("relative SSM (patch mean over chips)", fontsize=7.5)
        ax.text(dates[-1], g["med"].iloc[-1], "  forecast median", color=SERIES["ssm"], fontsize=6.8, va="center")
        ax.text(
            dates[0],
            1.0,
            "● observed S1 SSM   ─ forecast median   ░ CQR 90 %   -- persistence",
            color=INK2,
            fontsize=6.8,
            va="top",
        )
        _frame(
            ax,
            f"G · Held-out site {sid}: {lead_pick}-day-ahead SSM forecasts vs Sentinel-1",
            "site mean over sampled 40 m patches per target date · never seen in training or calibration",
        )
    else:
        ax.axis("off")

    # H. counterfactual irrigation ------------------------------------------------------------------
    ax = fig.add_subplot(gs[2, 0])
    ex = main.get("scenario_example") or {}
    if ex:
        leads = np.arange(1, 8)
        for key, color, lab in (
            ("no_irrigation", SERIES["et0"], "no irrigation"),
            ("irrigated_75mm_day1", ACCENT, "+75 mm on day 1"),
        ):
            q = np.array(ex[key]["q_dr"])
            ax.fill_between(leads, q[:, 0], q[:, 6], color=color, alpha=0.18, lw=0)
            ax.plot(leads, q[:, 3], color=color, lw=2.0, marker="o", ms=4)
            ax.plot(leads, ex[key]["prior_dr"], color=color, lw=1.0, ls="--")
            ax.text(7.15, q[-1, 3], lab, color=INK, fontsize=6.8, va="center")
        ax.axhline(ex["raw_mm"], color=INK2, lw=0.8, ls=":")
        ax.text(1.0, ex["raw_mm"], " RAW (stress threshold)", color=INK2, fontsize=6.4, va="bottom")
        ax.axhline(ex["taw_mm"], color=GRID, lw=0.8)
        ax.set_xlim(0.7, 9.6)
        ax.set_xticks(range(1, 8))
        ax.set_ylim(0, ex["taw_mm"] * 1.05)
        ax.set_xlabel("lead (days)", fontsize=7.5)
        ax.set_ylabel("root-zone depletion Dr (mm)", fontsize=7.5)
        _frame(
            ax,
            "H · Counterfactual: the same patch, two plans",
            f"held-out wheat patch {ex['site']}, t0 {ex['t0']} · band = raw 5–95 % · dashed = FAO-56 prior",
        )
    else:
        ax.axis("off")

    # I. physical consistency ---------------------------------------------------------------------
    ax = fig.add_subplot(gs[2, 1])
    labels = [SHORT[k] for k in present]
    vals = [V[k]["scenario"]["mean_water_accounting_error_mm"] for k in present]
    hi = {present.index("pi_fusion")} if "pi_fusion" in present else set()
    _hbars(ax, labels, vals, hi, "{:.1f} mm", "water-accounting error of a +75 mm counterfactual (mm, lower is better)")
    _frame(
        ax,
        "I · Do counterfactuals obey the water balance?",
        "|−ΔDr − (75 − ΔDP − ΔET)| on day 1, 1,536 held-out patches",
    )

    # J. spatial generalisation ---------------------------------------------------------------------
    ax = fig.add_subplot(gs[2, 2])
    sp = main.get("spatial", {})
    test_sites = set(results["sites"]["test"])
    pts = sorted(sp.get("sites", {}).items(), key=lambda kv: kv[1]["nearest_training_km"])
    for sid, m in pts:
        is_test = sid in test_sites
        ax.scatter(
            m["nearest_training_km"],
            m["ssm_skill_vs_persistence"],
            s=34,
            marker="*" if is_test else "o",
            color=ACCENT if is_test else "none",
            edgecolor=ACCENT if is_test else INK,
            lw=1.0,
            zorder=3,
        )
    for cluster in (pts[: len(pts) // 2], pts[len(pts) // 2 :]):  # Punjab and Sindh groups sit far apart in x
        ys = [m["ssm_skill_vs_persistence"] for _, m in cluster]
        span = max((max(ys) - min(ys)) if ys else 0.0, 0.05)
        far = bool(cluster) and cluster[0][1]["nearest_training_km"] > 300
        for (sid, m), y_ in zip(cluster, _declutter(ys, 0.09 * span), strict=True):
            x_ = m["nearest_training_km"] + (-14 if far else 12)
            ax.text(x_, y_, sid, fontsize=6.2, color=INK2, va="center", ha="right" if far else "left")
    ax.axhline(0, color=GRID, lw=0.8)
    ax.set_xlabel("distance to nearest training site (km)", fontsize=7.5)
    ax.set_ylabel("SSM skill vs persistence", fontsize=7.5)
    L = sp.get("residual_correlation_length_km_regional_removed")
    Lraw = sp.get("residual_correlation_length_km")
    sub = "★ test · ○ calibration districts"
    if L is not None and np.isfinite(L) and Lraw is not None and np.isfinite(Lraw):
        sub += f" · residual e-folding {Lraw:.0f} km raw, {L:.0f} km regional removed"
    _frame(ax, "J · Skill vs distance from training data", sub)

    # K. information value of weather ------------------------------------------------------------------
    ax = fig.add_subplot(gs[2, 3])
    rows_k = []
    if "pi_fusion_noforecast" in V:
        rows_k.append(("no forecast (trailing mean)", V["pi_fusion_noforecast"]["dr"]["point"]["rmse"]))
    if "pi_fusion" in V:
        rows_k.append(("ECMWF forecast as issued", V["pi_fusion"]["dr"]["point"]["rmse"]))
        pw = _get(V["pi_fusion"], "perfect_weather", "dr", "rmse")
        rows_k.append(("perfect weather (observed)", pw))
    _hbars(
        ax,
        [r[0] for r in rows_k],
        [r[1] for r in rows_k],
        {1} if len(rows_k) > 1 else set(),
        "{:.2f} mm",
        "root-zone depletion RMSE (mm)",
    )
    _frame(
        ax,
        "K · What the weather forecast is worth",
        "same physics-informed architecture; perfect weather = upper bound",
    )

    # header / footer -----------------------------------------------------------------------------------
    pm = V.get("pi_fusion", {})
    wcm = pm.get("wcm", {})
    fig.text(0.06, 0.955, "EvenField AI", fontsize=19, weight="bold", color=INK, va="bottom")
    fig.text(
        0.147,
        0.9565,
        "Phase 3 · physics-informed spatiotemporal fusion transformer with conformal intervals",
        fontsize=12.5,
        color=INK,
        va="bottom",
    )
    sm = pm.get("summary", {})
    fig.text(
        0.06,
        0.93,
        f"Train 18 sites (6 districts) · calibrate fold 1 (Qambar Shahdadkot, Vihari) · test Hafizabad + Sanghar (never seen) · "
        f"{_parameters(results, run_dir, 'pi_fusion'):,} parameters · SSM 90 % CQR coverage {sm.get('ssm_cov90', float('nan')):.3f} · "
        f"learned WCM A={wcm.get('A', float('nan')):.4f} (prior 0.0950), B={wcm.get('B', float('nan')):.4f} (prior 0.5513) · "
        f"leakage audit {results['leakage']['batches_passing']}/{results['leakage']['batches']}",
        fontsize=9,
        color=INK2,
        va="bottom",
    )
    fig.text(
        0.06,
        0.015,
        "Contains modified Copernicus Sentinel data 2023–2026 · S1 RTC: Microsoft Planetary Computer/Catalyst CC BY 4.0 · Weather: Open-Meteo.com "
        "(CC BY 4.0; ECMWF IFS, C3S ERA5) · Clay v1.5 (Apache-2.0) · FAO-56 (Allen et al. 1998) · CQR (Romano et al. 2019)",
        fontsize=6.8,
        color=INK2,
        va="bottom",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    return out_path


def render_calibration_plot(results: dict[str, Any], out_path: Path) -> Path:
    """Stand-alone publication calibration figure: reliability and 90 % coverage by lead for all variants."""
    _style()
    V = results["variants"]
    present = [k for k in LADDER if k in V]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
    fig.subplots_adjust(left=0.06, right=0.84, top=0.80, bottom=0.14, wspace=0.42)
    for ax, t in zip(axes, ("ssm", "ndmi", "dr"), strict=True):
        ax.plot([0.45, 0.95], [0.45, 0.95], color=GRID, lw=1.0)
        for k in present:
            rel = V[k][t]["reliability"]
            nom = [r["nominal"] for r in rel]
            color = ACCENT if k == "pi_fusion" else NEUTRAL
            ax.plot(nom, [r["cqr"] for r in rel], color=color, lw=2.0 if k == "pi_fusion" else 1.0, marker="o", ms=3.5)
            ax.plot(nom, [r["raw"] for r in rel], color=color, lw=0.8, ls="--", marker="o", ms=3.5, mfc="none")
        ax.set_xlim(0.45, 0.95)
        ax.set_ylim(0.3, 1.0)
        ax.set_xticks([0.5, 0.8, 0.9])
        ax.set_xlabel("nominal coverage", fontsize=8)
        ax.set_ylabel("empirical coverage", fontsize=8)
        _frame(ax, TARGET_NAMES[t], "solid = CQR · dashed = raw quantiles")
    axes[-1].text(
        1.04,
        0.9,
        "blue = physics-informed fusion\ngrey = ablations",
        transform=axes[-1].transAxes,
        color=INK,
        fontsize=7.5,
        va="top",
    )
    fig.suptitle(
        "Calibration on held-out districts (Hafizabad + Sanghar)",
        x=0.06,
        ha="left",
        color=INK,
        fontsize=12,
        weight="bold",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    return out_path
