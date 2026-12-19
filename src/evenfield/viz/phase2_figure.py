"""Phase 2 diagnostic figure: dataset geography, physics validation, crop composition, water balance.

Same dark tokens and rules as Phase 1:
* Fold identity is encoded by marker shape plus direct labels (no 5-colour map palette, which cannot
  pass all-pairs CVD separation). Test sites use the single blue accent.
* No dual axes. Crop categories use the validated categorical order (adjacent-pair safe for stacked bars).
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import xarray as xr
from matplotlib.gridspec import GridSpec
from shapely.geometry import MultiPolygon, shape

from evenfield.physics.fao56_evapotranspiration import CROPS, kc_curve
from evenfield.viz.phase1_figure import AXIS, GRID, INK, INK2, PAGE, SERIES, SURFACE, _style

FOLD_MARKERS = {0: "o", 1: "s", 2: "^", 3: "D"}
CROP_COLORS = {
    "wheat": "#338ced",
    "cotton": "#e76624",
    "rice": "#00a888",
    "maize": "#d28e05",
    "other": "#474747",
    "perennial": "#6b6b6b",
}


def _frame(ax, title: str, subtitle: str) -> None:
    ax.set_facecolor(SURFACE)
    ax.set_title(title, pad=16, loc="left", fontsize=10, weight="bold", color=INK)
    ax.text(0.0, 1.012, subtitle, transform=ax.transAxes, fontsize=7.2, color=INK2, va="bottom")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(colors=INK2, labelsize=7)


def _district_outlines(ax, districts_geojson: Path, names: set[str]) -> None:
    gj = json.loads(districts_geojson.read_text(encoding="utf-8"))
    for f in gj["features"]:
        g = shape(f["geometry"])
        polys = g.geoms if isinstance(g, MultiPolygon) else [g]
        inside = f["properties"]["shapeName"] in names
        for p in polys:
            x, y = p.exterior.xy
            ax.plot(x, y, color=INK2 if inside else GRID, lw=0.7 if inside else 0.35, zorder=1)


def render_phase2_figure(manifest: dict, out_path: Path, districts_geojson: Path, root: Path) -> Path:
    _style()
    sites = pd.DataFrame(manifest["sites"])
    folds = manifest["folds"]
    fig = plt.figure(figsize=(24, 13.8))
    gs = GridSpec(2, 4, figure=fig, left=0.035, right=0.985, top=0.86, bottom=0.105, wspace=0.22, hspace=0.45)

    # A. geography and folds ------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 0])
    _district_outlines(ax, districts_geojson, set(sites["district"]))
    for row in sites.itertuples():
        f = folds["site_fold"].get(row.site_id, -9)
        if f == -1:
            ax.scatter(row.lon, row.lat, s=46, marker="*", color=SERIES["rain"], edgecolor=SURFACE, lw=0.6, zorder=4)
        else:
            ax.scatter(
                row.lon,
                row.lat,
                s=26,
                marker=FOLD_MARKERS.get(f, "o"),
                facecolor="none",
                edgecolor=INK,
                lw=1.0,
                zorder=3,
            )
    cents = sites.groupby("district")[["lon", "lat"]].mean().sort_values("lat")
    placed: list[tuple[float, float]] = []
    for d, row in cents.iterrows():
        f = folds["district_fold"].get(d)
        tag = "TEST" if f == -1 else f"fold {f}"
        crowded = any(abs(row.lon - x) < 0.9 and abs(row.lat - y) < 0.45 for x, y in placed)
        dx, ha = (-0.18, "right") if crowded else (0.18, "left")
        ax.text(
            row.lon + dx,
            row.lat,
            f"{d}\n{tag}",
            fontsize=6.4,
            ha=ha,
            va="center",
            color=SERIES["rain"] if f == -1 else INK,
        )
        placed.append((row.lon, row.lat))
    ax.set_xlim(sites["lon"].min() - 1.0, sites["lon"].max() + 1.6)
    ax.set_ylim(sites["lat"].min() - 0.8, sites["lat"].max() + 0.8)
    ax.set_aspect("equal")
    dg = folds["diagnostics"]
    _frame(
        ax,
        "Sites and spatial blocks",
        f"{len(sites)} WorldCover-sampled chips · 10 districts · test = ★ "
        f"({', '.join(folds['test_districts'])}) · min train–test {dg['min_train_test_km']} km",
    )

    # B. ET0 validation -------------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 1])
    ours, om = [], []
    for s in manifest["sites"]:
        with xr.open_dataset(root / s["path"], group="daily_site", engine="h5netcdf") as d:
            ours.append(d["et0"].values)
            om.append(d["et0_open_meteo"].values)
    a, b = np.concatenate(ours), np.concatenate(om)
    ok = np.isfinite(a) & np.isfinite(b)
    hb = ax.hexbin(b[ok], a[ok], gridsize=45, cmap="Blues", mincnt=1, bins="log", linewidths=0)
    lim = [0, max(np.nanmax(a[ok]), np.nanmax(b[ok])) * 1.03]
    ax.plot(lim, lim, color=INK2, lw=1.0, ls="--")
    r = np.corrcoef(a[ok], b[ok])[0, 1]
    bias = float(np.mean(a[ok] - b[ok]))
    rmse = float(np.sqrt(np.mean((a[ok] - b[ok]) ** 2)))
    ax.text(
        0.04,
        0.95,
        f"r = {r:.3f}\nbias = {bias:+.2f} mm/d\nRMSE = {rmse:.2f} mm/d\nn = {ok.sum():,} site-days",
        transform=ax.transAxes,
        va="top",
        fontsize=7.6,
        color=INK,
    )
    ax.set_xlabel("Open-Meteo ET₀ (mm/day)", fontsize=7.5)
    ax.set_ylabel("EvenField FAO-56 ET₀ (mm/day)", fontsize=7.5)
    hb.set_edgecolor("none")
    _frame(ax, "Reference ET validation", "Our Penman–Monteith (Eq. 6) vs Open-Meteo's FAO-56 ET₀, all sites")

    # C. forecast skill by lead -------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 2])
    errs = {lead: [] for lead in range(1, 8)}
    for s in manifest["sites"]:
        with (
            xr.open_dataset(root / s["path"], group="forecast", engine="h5netcdf") as fc,
            xr.open_dataset(root / s["path"], group="daily_site", engine="h5netcdf") as d,
        ):
            truth = d["et0"].to_series()
            for lead in fc.lead.values:
                e = fc["et0_fc"].sel(lead=lead).to_series() - truth.reindex(fc["day"].values).to_numpy()
                errs[int(lead)].append(e.dropna().to_numpy())
    leads = np.arange(1, 8)
    rm = [float(np.sqrt(np.mean(np.concatenate(errs[lead]) ** 2))) if errs[lead] else np.nan for lead in leads]
    bi = [float(np.mean(np.concatenate(errs[lead]))) if errs[lead] else np.nan for lead in leads]
    ax.plot(leads, rm, color=SERIES["et0"], lw=2, marker="o", ms=5)
    for x, y in zip(leads, rm, strict=True):
        ax.text(x, y + 0.03, f"{y:.2f}", ha="center", fontsize=6.6, color=INK)
    ax.set_xlabel("forecast lead (days)", fontsize=7.5)
    ax.set_ylabel("ET₀ forecast RMSE (mm/day)", fontsize=7.5)
    ax.set_ylim(0, max(rm) * 1.3)
    ax.grid(axis="y", color=GRID, lw=0.5)
    ax.text(
        0.04,
        0.95,
        f"bias lead-1 {bi[0]:+.2f} · lead-7 {bi[-1]:+.2f} mm/d",
        transform=ax.transAxes,
        va="top",
        fontsize=7.2,
        color=INK2,
    )
    _frame(
        ax,
        "As-issued forecast uncertainty",
        "ECMWF IFS archived runs (Previous Runs API) vs FAO-56 ET₀ from reanalysis",
    )

    # D. spatial autocorrelation ------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 3])
    sa = manifest["spatial_autocorrelation"]
    pairs = np.array(sa.get("pairs") or [[np.nan, np.nan]])
    ax.scatter(pairs[:, 0], pairs[:, 1], s=10, color=SERIES["ssm"], alpha=0.75, edgecolor="none")
    L = sa.get("ssm_anomaly_correlation_length_km")
    if L and np.isfinite(L):
        xx = np.linspace(0, np.nanmax(pairs[:, 0]), 200)
        scale = np.nanmax(pairs[:, 1]) if np.isfinite(np.nanmax(pairs[:, 1])) else 1.0
        ax.plot(xx, min(scale, 1.0) * np.exp(-xx / L), color=INK, lw=1.4)
        ax.axvline(L, color=INK2, lw=0.8, ls=":")
        ax.text(
            L, 0.98, f" e-folding {L:.0f} km", transform=ax.get_xaxis_transform(), fontsize=6.8, color=INK2, va="top"
        )
    ax.axvline(dg["min_train_test_km"], color=SERIES["rain"], lw=1.2, ls="--")
    ax.text(
        dg["min_train_test_km"],
        0.06,
        f" min train–test {dg['min_train_test_km']} km",
        transform=ax.get_xaxis_transform(),
        fontsize=6.8,
        color=SERIES["rain"],
    )
    ax.set_xlabel("distance between sites (km)", fontsize=7.5)
    ax.set_ylabel("correlation of SSM anomalies", fontsize=7.5)
    ax.grid(color=GRID, lw=0.4)
    _frame(
        ax,
        "Spatial dependence vs block size",
        "Site-pair correlation of SAR soil-moisture anomalies after removing the shared regional signal",
    )

    # E. crop composition -------------------------------------------------------------------
    ax = fig.add_subplot(gs[1, 0])
    order = list(dict.fromkeys(sites.sort_values(["province", "district"])["district"]))
    seasons = ["rabi-2024", "kharif-2025"]
    width, gap = 0.38, 0.04
    for si, season in enumerate(seasons):
        bottoms = np.zeros(len(order))
        for crop in ("wheat", "cotton", "rice", "maize", "perennial", "other"):
            vals = np.array(
                [
                    np.mean([s["crop_share"][season].get(crop, 0) for s in manifest["sites"] if s["district"] == d])
                    for d in order
                ]
            )
            ax.bar(
                np.arange(len(order)) + (si - 0.5) * (width + gap),
                vals,
                width,
                bottom=bottoms,
                color=CROP_COLORS[crop],
                edgecolor=SURFACE,
                lw=1.0,
                label=crop if si == 0 else None,
            )
            bottoms += vals
    ax.set_xticks(np.arange(len(order)))
    ax.set_xticklabels(order, rotation=40, ha="right", fontsize=6.8)
    ax.set_ylabel("share of chip pixels", fontsize=7.5)
    ax.set_ylim(0, 1.0)
    ax.legend(fontsize=6.4, ncol=3, loc="upper left", bbox_to_anchor=(0, 1.0), labelcolor=INK)
    _frame(
        ax,
        "Crop typing by district",
        "left bar Rabi 2024-25 · right bar Kharif 2025 · phenology + S1 flood + Xiao signal",
    )

    # F. Kcb satellite vs FAO table ----------------------------------------------------------
    ax = fig.add_subplot(gs[1, 1])
    demo = manifest["sites"][0]
    with xr.open_dataset(root / demo["path"], group="daily_patch", engine="h5netcdf") as dp:
        days = pd.DatetimeIndex(dp.day.values)
        kcb = dp["kcb"].astype("float32").values
        code = dp["crop_code"].values
    sel = (days >= "2024-10-15") & (days <= "2025-05-10")
    wheat_cols = (code[sel] == 1).mean(axis=0) > 0.9
    med = np.nanmedian(np.where(wheat_cols[None], kcb[sel], np.nan), axis=(1, 2))
    q1, q3 = (np.nanpercentile(np.where(wheat_cols[None], kcb[sel], np.nan), q, axis=(1, 2)) for q in (25, 75))
    ax.fill_between(days[sel], q1, q3, color=SERIES["rain"], alpha=0.25, lw=0)
    ax.plot(days[sel], med, color=SERIES["rain"], lw=2.0)
    sow = (days[sel] >= "2024-10-25") & (days[sel] <= "2024-12-20")
    planting = days[sel][sow][int(np.nanargmin(med[sow]))] if np.isfinite(med[sow]).any() else days[sel][0]
    tab = kc_curve(CROPS["wheat"], planting, days[sel], basal=True)
    ax.plot(days[sel], tab, color=INK2, lw=1.2, ls="--")
    ax.text(
        days[sel][-1], float(med[np.isfinite(med)][-1]), " satellite Kcb (A&P)", fontsize=6.8, color=INK, va="center"
    )
    ax.text(
        0.02,
        0.93,
        "dashed: FAO-56 Table 17 wheat Kcb curve\n(Table 11 Pakistan stage lengths)",
        transform=ax.transAxes,
        fontsize=6.8,
        color=INK2,
        va="top",
    )
    ax.set_ylabel("basal crop coefficient Kcb", fontsize=7.5)
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%b"))
    ax.grid(axis="y", color=GRID, lw=0.4)
    _frame(ax, f"Wheat Kcb, {demo['site_id']}", "Median and IQR over wheat patches, Rabi 2024-25")

    # G. water balance story -----------------------------------------------------------------
    ax = fig.add_subplot(gs[1, 2:4])
    with (
        xr.open_dataset(root / demo["path"], group="daily_patch", engine="h5netcdf") as dp,
        xr.open_dataset(root / demo["path"], group="daily_site", engine="h5netcdf") as ds,
    ):
        days = pd.DatetimeIndex(dp.day.values)
        sel = (days >= "2024-10-25") & (days <= "2025-04-25")
        cols = (dp["crop_code"].values[sel] == 1).mean(axis=0) > 0.9
        pick = lambda v: np.nanmedian(np.where(cols[None], dp[v].astype("float32").values[sel], np.nan), axis=(1, 2))  # noqa: E731
        dr_rain, dr_det, taw = pick("dr_rain"), pick("dr_det"), pick("taw")
        ev = dp["irr_event"].values[sel][:, cols].mean(axis=1)
        rain = ds["precip"].values[sel]
    raw = 0.55 * taw
    ax.fill_between(days[sel], raw, taw, color="#ffffff", alpha=0.05, lw=0)
    ax.plot(days[sel], taw, color=INK2, lw=0.8, ls=":")
    ax.plot(days[sel], raw, color=INK2, lw=0.8, ls="--")
    ax.plot(days[sel], dr_rain, color=SERIES["ndmi"], lw=1.8)
    ax.plot(days[sel], dr_det, color=SERIES["ndvi"], lw=1.8)
    big = ev >= 0.10
    ax.scatter(days[sel][big], np.full(big.sum(), -3.0), marker="v", s=30, color=INK, zorder=4, clip_on=False)
    ax.bar(days[sel], -rain, width=1, color=SERIES["rain"], alpha=0.8, bottom=-10)
    ax.invert_yaxis()
    ends = [
        [float(dr_rain[np.isfinite(dr_rain)][-1]), "rain-only (unirrigated) depletion"],
        [float(dr_det[np.isfinite(dr_det)][-1]), "with SAR-detected irrigation"],
        [float(taw[np.isfinite(taw)][-1]), "TAW (wilting point)"],
        [float(raw[np.isfinite(raw)][-1]), "RAW ≈ 0.55·TAW (stress onset)"],
    ]
    ends.sort(key=lambda e: e[0])
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 9.0)
    for y, txt in ends:
        ax.text(days[sel][-1] + pd.Timedelta(days=2), y, txt, fontsize=6.8, color=INK, va="center")
    ax.set_ylabel("root-zone depletion Dr (mm, deeper = drier)", fontsize=7.5)
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
    ax.grid(axis="y", color=GRID, lw=0.4)
    ax.set_xlim(days[sel][0], days[sel][-1] + pd.Timedelta(days=48))
    _frame(
        ax,
        "FAO-56 dual-Kc root-zone balance (wheat patches)",
        "▼ candidate irrigation (≥10% of wheat patches, SAR Bazzi rule) · bars = rain (mm) · depletion beyond RAW = water stress",
    )

    n_anchor = sum(s["n_anchors"] for s in manifest["sites"])
    chips = (128 // 32) ** 2
    fig.text(0.035, 0.955, "EvenField AI", fontsize=19, weight="bold", color=INK, va="bottom")
    fig.text(
        0.122,
        0.9565,
        "Phase 2 · physics-informed, leakage-free spatiotemporal dataset",
        fontsize=12.5,
        color=INK,
        va="bottom",
    )
    fig.text(
        0.035,
        0.925,
        f"{len(sites)} sites · {sites['district'].nunique()} districts (Punjab + Sindh) · {n_anchor:,} site-anchors × {chips} chips "
        f"≈ {n_anchor * chips:,} samples · calibration {manifest['time_design']['calibration'][0]}→{manifest['time_design']['calibration'][1]} · "
        f"dataset {manifest['time_design']['dataset'][0]}→{manifest['time_design']['dataset'][1]} · 7-day as-issued ECMWF forecasts",
        fontsize=9,
        color=INK2,
        va="bottom",
    )
    fig.text(
        0.035,
        0.015,
        "Contains modified Copernicus Sentinel data 2023–2026 · S1 RTC: Microsoft Planetary Computer/Catalyst CC BY 4.0 · "
        "Weather: Open-Meteo.com (CC BY 4.0; ECMWF IFS, C3S ERA5) · SoilGrids & ESA WorldCover (CC BY 4.0) · geoBoundaries "
        "(public domain) · FAO-56 (Allen et al. 1998)",
        fontsize=6.8,
        color=INK2,
        va="bottom",
    )
    _ = AXIS, PAGE
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    return out_path
