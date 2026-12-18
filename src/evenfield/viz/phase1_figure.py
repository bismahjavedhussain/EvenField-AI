"""Phase 1 diagnostic figure: a dark, telemetry-grade multi-panel portrait of one field.

Design rules (validated with the dataviz palette validator on the #191919 surface):
* Sequential maps use one hue each, dark -> light (low values recede into the dark surface).
* Diverging maps use blue <-> red with a neutral gray (#383838) midpoint.
* Zone states use an ordinal one-hue "stress heat" ramp (Optimal #75442e < Emerging #cd632d <
  Severe #ffa156; validated: monotone L, single hue, light end >= 2:1). The Waterlogged/Salinity
  anomaly uses blue #338ced plus hatching (all-pairs CVD dE >= 15). Every zone is also labelled
  directly, so identity never rests on colour alone.
* No dual axes: the season time series is two stacked single-axis panels (unitless indices;
  mm/day water fluxes).
* Text uses ink tokens (#efefef / #9c9c9c), never series colours.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.gridspec import GridSpec, GridSpecFromSubplotSpec
from matplotlib.patches import FancyBboxPatch, PathPatch, Rectangle
from matplotlib.path import Path as MplPath
from rasterio import features as rio_features
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.ops import unary_union

if TYPE_CHECKING:
    from evenfield.physics.biophysical_engine import FieldDiagnosis

# ----------------------------------------------------------------------------- tokens (dark mode)
PAGE = "#0b0b0b"
SURFACE = "#191919"
CARD = "#141414"
INK = "#efefef"
INK2 = "#9c9c9c"
GRID = "#303030"
AXIS = "#474747"
BORDER = (1.0, 1.0, 1.0, 0.10)
SERIES = {"ndvi": "#00a888", "ndmi": "#e76624", "ssm": "#9887ef", "rain": "#338ced", "et0": "#d28e05"}
ZONE_COLORS = {"optimal": "#75442e", "emerging": "#cd632d", "severe": "#ffa156", "anomaly": "#338ced"}
BLUE_RAMP = [
    "#0e3d7e",
    "#0f4a96",
    "#1757ac",
    "#1b64be",
    "#2370cd",
    "#257de0",
    "#338ced",
    "#519ced",
    "#6aabf1",
    "#84b9f3",
    "#9dc8f7",
    "#b6d5f8",
    "#cce3fd",
]
FONT = ["Segoe UI", "DejaVu Sans"]


def _oklch_hex(lightness: float, chroma: float, hue: float) -> str:
    a, b = chroma * np.cos(np.radians(hue)), chroma * np.sin(np.radians(hue))
    l_ = lightness + 0.3963377774 * a + 0.2158037573 * b
    m_ = lightness - 0.1055613458 * a - 0.0638541728 * b
    s_ = lightness - 0.0894841775 * a - 1.2914855480 * b
    lc, mc, sc = l_**3, m_**3, s_**3
    rgb = np.clip(
        [
            4.0767416621 * lc - 3.3077115913 * mc + 0.2309699292 * sc,
            -1.2684380046 * lc + 2.6097574011 * mc - 0.3413193965 * sc,
            -0.0041960863 * lc - 0.7034186147 * mc + 1.7076147010 * sc,
        ],
        0,
        1,
    )
    srgb = np.where(rgb <= 0.0031308, 12.92 * rgb, 1.055 * np.power(rgb, 1 / 2.4) - 0.055)
    return "#" + "".join(f"{round(float(v) * 255):02x}" for v in srgb)


GREEN_RAMP = [_oklch_hex(lv, 0.03 + 0.11 * (1 - abs(lv - 0.62) / 0.4), 152) for lv in np.linspace(0.26, 0.92, 9)]
CMAP_GREEN = LinearSegmentedColormap.from_list("ef_green", GREEN_RAMP)
CMAP_BLUE = LinearSegmentedColormap.from_list("ef_blue", BLUE_RAMP)
CMAP_GRAY = LinearSegmentedColormap.from_list("ef_gray", ["#262626", "#efefef"])
CMAP_DIV = LinearSegmentedColormap.from_list("ef_div", ["#eb6263", "#a64b4c", "#383838", "#2a62a8", "#338ced"])


# ----------------------------------------------------------------------------- helpers
def _style() -> None:
    plt.rcParams.update(
        {
            "font.family": FONT,
            "font.size": 8.5,
            "text.color": INK,
            "axes.labelcolor": INK2,
            "axes.edgecolor": AXIS,
            "xtick.color": INK2,
            "ytick.color": INK2,
            "axes.facecolor": SURFACE,
            "figure.facecolor": PAGE,
            "savefig.facecolor": PAGE,
            "axes.titlecolor": INK,
            "axes.titlesize": 10,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "legend.frameon": False,
            "legend.fontsize": 7.5,
            "axes.grid": False,
        }
    )


def _halo(width: float = 2.6) -> list:
    return [pe.withStroke(linewidth=width, foreground=SURFACE)]


def _extent(diag: FieldDiagnosis) -> tuple[float, float, float, float]:
    a = diag.stack.geobox.affine
    h, w = diag.stack.geobox.shape
    return (a.c, a.c + w * a.a, a.f + h * a.e, a.f)


def _outline(ax, geom, color: str = INK, lw: float = 1.1) -> None:
    polys = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    for p in polys:
        x, y = p.exterior.xy
        ax.plot(x, y, color=color, lw=lw, solid_joinstyle="round")
        for ring in p.interiors:
            xi, yi = ring.xy
            ax.plot(xi, yi, color=color, lw=lw * 0.8)


def _crop(ax, diag: FieldDiagnosis, margin_m: float = 70.0) -> None:
    minx, miny, maxx, maxy = diag.stack.aoi.geometry_utm.bounds
    w, h = maxx - minx, maxy - miny
    side = max(w, h) / 2 + margin_m
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    ax.set_xlim(cx - side, cx + side)
    ax.set_ylim(cy - side, cy + side)


def _basemap(ax, diag: FieldDiagnosis, dim: float = 0.42) -> None:
    rgb = np.dstack([diag.layers[b].values for b in ("B04", "B03", "B02")])
    lum = _stretch(rgb, diag.stack.field_mask) @ np.array([0.2126, 0.7152, 0.0722])
    ax.imshow(lum * dim, cmap="gray", vmin=0, vmax=1, extent=_extent(diag), interpolation="nearest")


def _robust_limits(values: np.ndarray, mask: np.ndarray, lo: float = 2, hi: float = 98) -> tuple[float, float]:
    v = values[mask & np.isfinite(values)]
    if v.size < 5:
        v = values[np.isfinite(values)]
    if v.size == 0:
        return 0.0, 1.0
    a, b = np.percentile(v, [lo, hi])
    return (float(a), float(b)) if b > a else (float(a) - 1e-3, float(a) + 1e-3)


def _panel_frame(ax, title: str, subtitle: str) -> None:
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color(GRID)
        s.set_linewidth(0.6)
    ax.set_title(title, pad=16)
    ax.text(0.0, 1.012, subtitle, transform=ax.transAxes, fontsize=7.2, color=INK2, va="bottom", ha="left")


def _colorbar(fig, ax, mappable, label: str, ticks: list[float] | None = None) -> None:
    cax = ax.inset_axes([0.06, 0.045, 0.52, 0.035])
    cb = fig.colorbar(mappable, cax=cax, orientation="horizontal", ticks=ticks)
    cb.outline.set_edgecolor(GRID)
    cb.ax.tick_params(labelsize=6.5, colors=INK2, length=2, pad=1.5)
    cax.set_facecolor(SURFACE)
    cax.text(
        1.04,
        0.5,
        label,
        transform=cax.transAxes,
        fontsize=6.8,
        color=INK2,
        va="center",
        ha="left",
        path_effects=_halo(2.2),
    )


def _map_panel(
    fig,
    ax,
    diag: FieldDiagnosis,
    data: np.ndarray,
    cmap,
    vmin: float,
    vmax: float,
    title: str,
    subtitle: str,
    cbar_label: str,
    alpha: np.ndarray | None = None,
    ticks: list[float] | None = None,
) -> None:
    ext = _extent(diag)
    field = diag.stack.field_mask
    _basemap(ax, diag)
    inside = np.where(field, data, np.nan)
    im = ax.imshow(
        np.ma.masked_invalid(inside),
        cmap=cmap,
        vmin=vmin,
        vmax=vmax,
        extent=ext,
        interpolation="nearest",
        alpha=None if alpha is None else np.where(field, np.clip(alpha, 0, 1), 0),
    )
    _outline(ax, diag.stack.aoi.geometry_utm)
    _crop(ax, diag)
    _panel_frame(ax, title, subtitle)
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(vmin, vmax))
    _colorbar(fig, ax, sm if alpha is not None else im, cbar_label, ticks)


def _stretch(rgb: np.ndarray, mask: np.ndarray, gamma: float = 0.85) -> np.ndarray:
    out = np.zeros_like(rgb)
    for k in range(3):
        lo, hi = _robust_limits(rgb[..., k], np.ones(mask.shape, bool), 1, 99.5)
        out[..., k] = np.clip((rgb[..., k] - lo) / (hi - lo), 0, 1)
    return np.nan_to_num(out**gamma)


def _scalebar(ax, ext, length_m: float = 200.0) -> None:
    x0 = ext[0] + 0.06 * (ext[1] - ext[0])
    y0 = ext[2] + 0.07 * (ext[3] - ext[2])
    ax.add_patch(Rectangle((x0, y0), length_m, 0.008 * (ext[3] - ext[2]), color=INK, lw=0))
    ax.text(
        x0 + length_m / 2,
        y0 + 0.02 * (ext[3] - ext[2]),
        f"{length_m:.0f} m",
        ha="center",
        va="bottom",
        fontsize=7,
        color=INK,
        path_effects=_halo(),
    )
    xn, yn = ext[1] - 0.07 * (ext[1] - ext[0]), ext[3] - 0.16 * (ext[3] - ext[2])
    ax.annotate(
        "",
        xy=(xn, yn + 0.09 * (ext[3] - ext[2])),
        xytext=(xn, yn),
        arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 1.2},
    )
    ax.text(
        xn,
        yn + 0.105 * (ext[3] - ext[2]),
        "N",
        ha="center",
        va="bottom",
        fontsize=8,
        color=INK,
        weight="bold",
        path_effects=_halo(),
    )


def _zone_polygons(diag: FieldDiagnosis) -> dict[int, Polygon | MultiPolygon]:
    labels = diag.zoning.labels
    groups: dict[int, list] = {}
    for geom, val in rio_features.shapes(labels.astype(np.int32), mask=labels >= 0, transform=diag.stack.geobox.affine):
        groups.setdefault(int(val), []).append(shape(geom))
    field = diag.stack.aoi.geometry_utm
    return {z: unary_union(g).intersection(field) for z, g in groups.items()}


def _patch(geom, **kw) -> list[PathPatch]:
    patches = []
    for p in geom.geoms if isinstance(geom, MultiPolygon) else [geom]:
        if p.is_empty or not isinstance(p, Polygon):
            continue
        verts, codes = [], []
        for ring in [p.exterior, *p.interiors]:
            xy = np.asarray(ring.coords)
            verts.extend(xy.tolist())
            codes.extend([MplPath.MOVETO] + [MplPath.LINETO] * (len(xy) - 2) + [MplPath.CLOSEPOLY])
        patches.append(PathPatch(MplPath(verts, codes), **kw))
    return patches


# ----------------------------------------------------------------------------- panels
def _zone_map(fig, ax, diag: FieldDiagnosis) -> None:
    ext = _extent(diag)
    rgb = np.dstack([diag.layers[b].values for b in ("B04", "B03", "B02")])
    ax.imshow(_stretch(rgb, diag.stack.field_mask) * 0.35, extent=ext, interpolation="nearest")
    polys = _zone_polygons(diag)
    sem = {s.zone: s for s in diag.zoning.semantics}
    stats = {s.zone: s for s in diag.zoning.stats}
    for z, geom in polys.items():
        s = sem[z]
        hatch = "////" if s.label_key == "anomaly" else None
        for p in _patch(geom, facecolor=ZONE_COLORS[s.label_key], edgecolor=SURFACE, lw=1.4, hatch=hatch, alpha=0.95):
            ax.add_patch(p)
    _outline(ax, diag.stack.aoi.geometry_utm, lw=1.3)
    _crop(ax, diag)
    for z, geom in polys.items():
        s, st = sem[z], stats[z]
        main = max(geom.geoms, key=lambda g: g.area) if isinstance(geom, MultiPolygon) else geom
        pt = main.representative_point()
        ax.text(
            pt.x,
            pt.y,
            f"{s.zone_id}\n{st.area_acres:.1f} ac",
            ha="center",
            va="center",
            fontsize=7.6,
            color=INK,
            weight="semibold",
            path_effects=_halo(2.8),
        )
    handles = []
    seen = set()
    for s in sorted(diag.zoning.semantics, key=lambda r: r.zone_id):
        if s.label_key in seen:
            continue
        seen.add(s.label_key)
        handles.append(
            Rectangle(
                (0, 0),
                1,
                1,
                facecolor=ZONE_COLORS[s.label_key],
                edgecolor=SURFACE,
                hatch="////" if s.label_key == "anomaly" else None,
                label=s.label,
            )
        )
    ax.legend(
        handles=handles,
        loc="lower left",
        fontsize=6.8,
        handlelength=1.2,
        borderaxespad=0.4,
        labelcolor=INK,
        facecolor=SURFACE,
        framealpha=0.85,
        frameon=True,
        edgecolor=GRID,
    )
    k = diag.zoning.k
    _panel_frame(
        ax,
        "Sub-field management zones",
        f"FCM_S1 (spatially regularised fuzzy c-means), k = {k}; MMU {diag.config.mmu_ha} ha; in-season zones",
    )


FEATURE_LABELS = {
    "msavi2": "MSAVI2",
    "ndre": "NDRE",
    "ndmi_resid": "NDMI res.",
    "ndmi_resid_slope": "ΔNDMI res.",
    "ssm_now": "SSM now",
    "ssm_30d": "SSM 30 d",
    "vhvv_db": "VH/VV",
    "rvi": "RVI",
    "si_bare": "SI bare",
    "bi_bare": "BI bare",
}


def _signature(fig, ax, diag: FieldDiagnosis) -> None:
    feats = [f for f in diag.zoning.feature_names]
    sem = sorted(diag.zoning.semantics, key=lambda s: s.zone_id)
    stats = {s.zone: s for s in diag.zoning.stats}
    mat = np.array([[stats[s.zone].effect.get(f, np.nan) for f in feats] for s in sem])
    im = ax.imshow(mat, cmap=CMAP_DIV, vmin=-1.5, vmax=1.5, aspect="auto", interpolation="nearest")
    ax.set_xticks(np.arange(-0.5, mat.shape[1], 1), minor=True)
    ax.set_yticks(np.arange(-0.5, mat.shape[0], 1), minor=True)
    ax.grid(which="minor", color=SURFACE, lw=2.0)
    ax.tick_params(which="minor", length=0)
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            v = mat[i, j]
            if np.isfinite(v) and abs(v) >= 0.5:
                ax.text(j, i, f"{v:+.1f}", ha="center", va="center", fontsize=6.8, color=INK, path_effects=_halo(1.8))
    ax.set_xticks(range(len(feats)))
    ax.set_xticklabels([FEATURE_LABELS.get(f, f) for f in feats], rotation=55, ha="right", fontsize=7)
    ax.set_yticks(range(len(sem)))
    short = {"severe": "Severe", "emerging": "Emerging", "optimal": "Optimal", "anomaly": "Anomaly"}
    ax.set_yticklabels([f"{s.zone_id} {short[s.label_key]}" for s in sem], fontsize=7.4, color=INK)
    for i, s in enumerate(sem):
        ax.add_patch(
            Rectangle(
                (-0.5 - 0.30, i - 0.30),
                0.20,
                0.60,
                facecolor=ZONE_COLORS[s.label_key],
                clip_on=False,
                edgecolor=SURFACE,
                hatch="////" if s.label_key == "anomaly" else None,
                transform=ax.transData,
            )
        )
    ax.tick_params(length=0, pad=12)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title("Zone signature", pad=16)
    ax.text(
        0.0,
        1.012,
        "Cohen's d of each zone vs rest of field; |d| ≥ 0.5 annotated",
        transform=ax.transAxes,
        fontsize=7.2,
        color=INK2,
        va="bottom",
    )
    cax = ax.inset_axes([0.0, -0.62, 0.55, 0.045])
    cb = fig.colorbar(im, cax=cax, orientation="horizontal", ticks=[-1.5, -0.8, 0, 0.8, 1.5])
    cb.outline.set_edgecolor(GRID)
    cb.ax.tick_params(labelsize=6.5, colors=INK2, length=2)
    cax.text(1.04, 0.5, "effect size d", transform=cax.transAxes, fontsize=6.8, color=INK2, va="center")


def _timeseries(fig, spec, diag: FieldDiagnosis) -> None:
    gs = GridSpecFromSubplotSpec(2, 1, subplot_spec=spec, height_ratios=[2.2, 1.0], hspace=0.08)
    ax = fig.add_subplot(gs[0])
    axw = fig.add_subplot(gs[1], sharex=ax)
    T = diag.target_date
    t0 = T - pd.Timedelta(days=diag.config.optical_lookback_days + 10)
    t1 = T + pd.Timedelta(days=6)
    ots = diag.optical_ts.loc[t0:t1]
    used = ots[ots["used"]]
    rejected = ots[~ots["used"]]
    sm = diag.ndvi_smooth.loc[t0:T]
    for a in (ax, axw):
        a.set_facecolor(SURFACE)
        a.grid(axis="y", color=GRID, lw=0.5)
        for sp in ("top", "right"):
            a.spines[sp].set_visible(False)
    ph = diag.phenology
    if ph.peak is not None:
        ax.axvspan(ph.peak - pd.Timedelta(days=10), ph.peak + pd.Timedelta(days=10), color="#ffffff", alpha=0.05, lw=0)
        ax.text(
            ph.peak,
            0.985,
            "heading–anthesis",
            fontsize=6.5,
            color=INK2,
            ha="center",
            va="top",
            transform=ax.get_xaxis_transform(),
        )
    if ph.green_up is not None:
        ax.axvline(ph.green_up, color=INK2, lw=0.7, ls=":")
        ax.text(
            ph.green_up,
            0.985,
            " green-up",
            fontsize=6.5,
            color=INK2,
            ha="left",
            va="top",
            transform=ax.get_xaxis_transform(),
        )
    ax.plot(sm.index, sm.values, color=SERIES["ndvi"], lw=2.0, label="NDVI (Whittaker, field)")
    ax.scatter(used.index, used["ndvi_median"], s=16, color=SERIES["ndvi"], edgecolor=SURFACE, lw=0.8, zorder=3)
    ax.plot(used.index, used["ndmi_median"], color=SERIES["ndmi"], lw=1.2, alpha=0.9)
    ax.scatter(
        used.index,
        used["ndmi_median"],
        s=14,
        color=SERIES["ndmi"],
        edgecolor=SURFACE,
        lw=0.8,
        zorder=3,
        label="NDMI (clear scenes, field)",
    )
    sts = diag.sar_ts.loc[t0:t1]
    ax.plot(
        sts.index,
        sts["ssm_field"],
        color=SERIES["ssm"],
        lw=1.6,
        marker="o",
        ms=3.2,
        mec=SURFACE,
        mew=0.6,
        label="SAR relative SSM (3 tracks merged)",
    )
    ax.plot(sts.index, sts["tau2_field"], color=INK2, lw=1.0, ls=(0, (1.2, 1.8)), label="soil visibility τ² (WCM)")
    for t in rejected.index:
        ax.plot([t, t], [-0.18, -0.13], color=INK2, lw=1.0)
    ax.plot([], [], color=INK2, marker="|", ls="none", ms=7, mew=1.2, label="cloud/haze-rejected S2 date")
    cands = [e for e in diag.events if e.status == "candidate" and t0 <= e.date <= t1]
    for e in cands:
        ax.plot(e.date, 0.90, marker="v", ms=6.5, color=INK, mec=SURFACE, mew=0.8, zorder=4)
    if cands:
        ax.plot([], [], marker="v", ms=6, color=INK, ls="none", label="candidate wetting event (Bazzi rules)")
    for a in (ax, axw):
        a.axvline(T, color=INK, lw=1.0, ls="--")
    ax.text(T, 0.985, "analysis ", fontsize=6.5, color=INK, ha="right", va="top", transform=ax.get_xaxis_transform())
    ax.set_ylim(-0.2, 1.0)
    ax.set_ylabel("index (unitless)", fontsize=7.5)
    ends = []
    for name, series in (
        ("NDVI", sm),
        ("NDMI", used["ndmi_median"].dropna()),
        ("SSM", sts["ssm_field"].dropna()),
        ("τ²", sts["tau2_field"].dropna()),
    ):
        if len(series):
            ends.append([name, float(series.iloc[-1]), series.index[-1]])
    ends.sort(key=lambda e: e[1])
    for i in range(1, len(ends)):
        ends[i][1] = max(ends[i][1], ends[i - 1][1] + 0.075)
    for name, yv, _tv in ends:
        ax.text(t1 + pd.Timedelta(days=1), yv, name, fontsize=6.9, color=INK, va="center", ha="left", clip_on=False)
    plt.setp(ax.get_xticklabels(), visible=False)
    ax.set_title("Season trajectory: optical, radar and water flux", pad=16)
    ax.text(
        0.0,
        1.012,
        "Field medians, labelled at right · ticks = cloud/haze-rejected S2 dates · ▼ = candidate wetting event (Bazzi rules)",
        transform=ax.transAxes,
        fontsize=7.2,
        color=INK2,
        va="bottom",
    )
    w = diag.weather.loc[t0:t1] if len(diag.weather) else pd.DataFrame()
    if "precipitation_sum" in w:
        axw.bar(w.index, w["precipitation_sum"], width=0.8, color=SERIES["rain"], label="rain")
    if "et0_fao_evapotranspiration" in w:
        axw.plot(w.index, w["et0_fao_evapotranspiration"], color=SERIES["et0"], lw=1.6, label="ET₀ (FAO-56 PM)")
    axw.set_ylabel("mm / day", fontsize=7.5)
    axw.legend(loc="upper left", fontsize=6.6, labelcolor=INK, ncol=2)
    axw.set_xlim(t0, t1)
    axw.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
    plt.setp(axw.get_xticklabels(), fontsize=7)


def _sidebar(fig, ax, diag: FieldDiagnosis) -> None:
    ax.set_axis_off()
    ax.add_patch(
        FancyBboxPatch(
            (0.0, 0.0),
            1.0,
            1.0,
            boxstyle="round,pad=0.0,rounding_size=0.02",
            transform=ax.transAxes,
            facecolor=CARD,
            edgecolor=BORDER,
            lw=0.8,
        )
    )
    rep = diag.report()
    fld = rep["field"]
    ph = diag.phenology
    qa = diag.qa
    sar_meta = diag.sar_meta
    y = 0.975

    def head(text: str) -> None:
        nonlocal y
        y -= 0.012
        ax.text(0.06, y, text.upper(), transform=ax.transAxes, fontsize=7.0, color=INK2, weight="bold", va="top")
        ax.plot([0.06, 0.94], [y - 0.017, y - 0.017], transform=ax.transAxes, color=GRID, lw=0.6)
        y -= 0.027

    def row(k: str, v: str) -> None:
        nonlocal y
        ax.text(0.06, y, k, transform=ax.transAxes, fontsize=7.2, color=INK2, va="top")
        ax.text(0.94, y, v, transform=ax.transAxes, fontsize=7.2, color=INK, va="top", ha="right")
        y -= 0.0205

    head("Field")
    row("Farm", "Jaranwala pilot (wheat)" if "Jaranwala" in fld.get("name", "") else fld.get("name", "field"))
    row("District · command", f"{fld.get('district', '-')} · LCC")
    row("Area", f"{fld['area_acres']:.1f} ac · {fld['area_ha']:.2f} ha")
    lon, lat = diag.stack.aoi.centroid_lonlat
    row("Centroid", f"{lat:.4f}°N {lon:.4f}°E")
    row("Grid", f"EPSG:{fld['utm_epsg']} · 10 m snapped")
    head("Analysis")
    row("Date", diag.target_date.strftime("%d %b %Y"))
    tclear = qa["optical"]["target_date_scene_clear_fraction"]
    tcloud = None
    on_day = diag.optical_ts[diag.optical_ts.index.normalize() == diag.target_date]
    if len(on_day):
        tcloud = float(on_day["tile_cloud_pct"].iloc[0])
    row(
        "S2 on date",
        (
            f"clouded out ({tcloud:.0f}% tile cloud)"
            if tclear is not None and tclear < 0.2
            else ("clear" if tclear is not None else "no overpass")
        )
        if tcloud is not None or tclear is not None
        else "no overpass",
    )
    row("Optical anchor", f"{diag.anchor_date:%d %b} · {qa['anchor']['clear_fraction']:.0%} clear")
    row("Crop stage", ph.stage.split(" (")[0])
    if np.isfinite(ph.gdd_since_green_up):
        row("Since green-up", f"{ph.days_since_green_up:.0f} d · {ph.gdd_since_green_up:.0f} °C·d")
    head("Sensors")
    o = rep["provenance"]["s2"]
    row("Sentinel-2 L2A", f"{o['n_solar_days']} days · PB {o['baselines'][-1]}")
    for trk, info in sorted(sar_meta["tracks"].items(), key=lambda kv: kv[1]["incidence_deg"]):
        state = rep["provenance"]["s1"]["tracks"].get(trk, {}).get("orbit_state", "")[:1].upper()
        row(f"S1 track {trk}{state}", f"θ {info['incidence_deg']:.1f}° · n {info['n']}")
    row("Effective revisit", f"{sar_meta.get('effective_revisit_days') or float('nan'):.1f} d")
    row("Latest SAR", f"{qa['sar']['days_before_target']:.1f} d before")
    head("Physics")
    wcm = sar_meta["water_cloud_model"]
    row("WCM priors A · B", f"{wcm['A']:.4f} · {wcm['B']:.4f}")
    row("Soil visibility τ²", f"{qa['sar']['tau2_field_now']:.2f}" if qa["sar"]["tau2_field_now"] is not None else "-")
    beta = sar_meta["incidence_normalisation"].get("field_median_db_per_deg")
    row("Incidence slope β", f"{beta:+.3f} dB/°" if beta is not None else "-")
    row(
        "SSM-sensitive px",
        f"{qa['sar']['ssm_sensitive_fraction']:.0%}" if qa["sar"]["ssm_sensitive_fraction"] is not None else "-",
    )
    rho = qa["sar"].get("rain_response_spearman_rho")
    pval = qa["sar"].get("rain_response_p_value")
    row(
        "Rain → ΔSSM (Spearman)",
        f"ρ {rho:+.2f} · p {pval:.0e} · n {qa['sar']['rain_response_n_pairs']}"
        if rho is not None and pval is not None
        else "-",
    )
    r = qa["sar"].get("merge_agreement_r")
    row("Track-merge agreement", f"r {r:.2f}" if r is not None else "-")
    head("Zoning")
    met = diag.zoning.metrics.set_index("c")
    row(
        "k selected",
        f"{diag.zoning.k}  (FPI {met.loc[diag.zoning.k, 'fpi']:.3f} · NCE {met.loc[diag.zoning.k, 'nce']:.3f})",
    )
    row("Patches FCM → FCM_S1", f"{diag.zoning.fragments_plain} → {diag.zoning.fragments_spatial}")
    stats = {s.zone: s for s in diag.zoning.stats}
    for s in sorted(diag.zoning.semantics, key=lambda r: r.zone_id):
        st = stats[s.zone]
        ctx = diag.zoning.context.get(s.zone, {})
        ax.add_patch(
            Rectangle(
                (0.06, y - 0.013),
                0.028,
                0.012,
                transform=ax.transAxes,
                facecolor=ZONE_COLORS[s.label_key],
                edgecolor=SURFACE,
                hatch="////" if s.label_key == "anomaly" else None,
            )
        )
        ax.text(0.10, y, f"{s.zone_id} {s.label}", transform=ax.transAxes, fontsize=6.9, color=INK, va="top")
        ax.text(
            0.94,
            y,
            f"{st.area_acres:.1f} ac · {st.fraction:.0%}",
            transform=ax.transAxes,
            fontsize=6.9,
            color=INK,
            va="top",
            ha="right",
        )
        y -= 0.0185
        wet = (
            f"last wetting {ctx['days_since_wetting']:.0f} d ago"
            if ctx.get("days_since_wetting") is not None
            else "no wetting this season"
        )
        off = ctx.get("peak_offset_days")
        peak = f" · NDVI peak {off:+.0f} d" if off is not None else ""
        ax.text(0.10, y, wet + peak, transform=ax.transAxes, fontsize=6.3, color=INK2, va="top")
        y -= 0.0195
    head("Irrigation intelligence")
    season_c = [
        e
        for e in diag.events
        if e.status == "candidate" and e.date >= diag.target_date - pd.Timedelta(days=diag.config.optical_lookback_days)
    ]
    row("Candidate wetting events", f"{len(season_c)} this season")
    if season_c:
        row("Latest", f"{season_c[-1].date:%d %b} · ΔVV +{season_c[-1].delta_vv_db:.1f} dB")
    row("Wetting uniformity", f"DU_lq* {diag.du_lq:.2f}" if np.isfinite(diag.du_lq) else "insufficient events")
    ax.text(
        0.06,
        0.012,
        "* SAR analogue of low-quarter distribution\n  uniformity; not catch-can DU.",
        transform=ax.transAxes,
        fontsize=6.0,
        color=INK2,
        va="bottom",
    )


# ----------------------------------------------------------------------------- figure
def render_phase1_figure(diag: FieldDiagnosis, path: Path, dpi: int = 250) -> Path:
    _style()
    L = diag.layers
    field = diag.stack.field_mask
    fig = plt.figure(figsize=(24, 15.2))
    gs = GridSpec(
        3,
        5,
        figure=fig,
        width_ratios=[1, 1, 1, 1, 0.92],
        left=0.018,
        right=0.992,
        top=0.885,
        bottom=0.075,
        wspace=0.10,
        hspace=0.36,
    )
    ext = _extent(diag)
    # Row 1 ---------------------------------------------------------------------
    ax = fig.add_subplot(gs[0, 0])
    rgb = np.dstack([L[b].values for b in ("B04", "B03", "B02")])
    ax.imshow(_stretch(rgb, field), extent=ext, interpolation="nearest")
    _outline(ax, diag.stack.aoi.geometry_utm)
    _scalebar(ax, ext)
    _panel_frame(
        ax, "True colour", f"Sentinel-2 L2A anchor {diag.anchor_date:%d %b %Y} · B04/B03/B02 · BOA offset applied"
    )
    ax = fig.add_subplot(gs[0, 1])
    swir = (
        np.dstack(
            [
                np.clip((L[b].values - lo) / (hi - lo), 0, 1)
                for b, lo, hi in (("B12", 0.02, 0.32), ("B8A", 0.08, 0.50), ("B04", 0.01, 0.20))
            ]
        )
        ** 0.9
    )
    swir = np.nan_to_num(swir)
    lum = swir @ np.array([0.2126, 0.7152, 0.0722])
    swir = np.clip(lum[..., None] + 0.72 * (swir - lum[..., None]), 0, 1)
    ax.imshow(swir, extent=ext, interpolation="nearest")
    _outline(ax, diag.stack.aoi.geometry_utm)
    _crop(ax, diag, 180.0)
    _panel_frame(ax, "SWIR false colour", "B12/B8A/B04 · moisture and soil exposure contrast")
    v0, v1 = _robust_limits(L["savi"].values, field)
    _map_panel(
        fig,
        fig.add_subplot(gs[0, 2]),
        diag,
        L["savi"].values,
        CMAP_GREEN,
        v0,
        v1,
        "SAVI · soil-adjusted vigour",
        "1.5(NIR−R)/(NIR+R+0.5) · Huete 1988",
        "SAVI",
    )
    v0, v1 = _robust_limits(L["ndre"].values, field)
    _map_panel(
        fig,
        fig.add_subplot(gs[0, 3]),
        diag,
        L["ndre"].values,
        CMAP_GREEN,
        v0,
        v1,
        "NDRE · chlorophyll / N status",
        "(B8A−B05)/(B8A+B05) · 20 m red-edge",
        "NDRE",
    )
    # Row 2 ---------------------------------------------------------------------
    res = L["ndmi_resid"].values
    lim = max(abs(_robust_limits(res, field)[0]), abs(_robust_limits(res, field)[1]), 1e-3)
    med_ndmi = float(np.nanmedian(L["ndmi"].values[field]))
    _map_panel(
        fig,
        fig.add_subplot(gs[1, 0]),
        diag,
        res,
        CMAP_DIV,
        -lim,
        lim,
        "NDMI residual · canopy water",
        f"NDMI beyond biomass (MSAVI2 fit) · field NDMI {med_ndmi:.2f}",
        "drier ← → wetter",
    )
    v0, v1 = _robust_limits(L["vhvv_db"].values, field)
    _map_panel(
        fig,
        fig.add_subplot(gs[1, 1]),
        diag,
        L["vhvv_db"].values,
        CMAP_GRAY,
        v0,
        v1,
        "SAR VH/VV cross-pol ratio",
        f"Quegan–Yu + Lee filtered γ⁰ · RVI {np.nanmedian(L['rvi'].values[field]):.2f} (dual-pol)",
        "dB",
    )
    tau = L["tau2"].values
    alpha = 0.25 + 0.75 * np.clip(tau / 0.6, 0, 1)
    _map_panel(
        fig,
        fig.add_subplot(gs[1, 2]),
        diag,
        L["ssm_now"].values,
        CMAP_BLUE,
        0,
        1,
        "SAR relative soil moisture",
        f"WCM-corrected change detection · faded = low soil visibility (τ² {np.nanmedian(tau[field]):.2f}) · black = canopy-dominated",
        "SSM 0–1",
        alpha=alpha,
        ticks=[0, 0.5, 1],
    )
    wet = L["wetting_rel"].values
    if np.isfinite(wet[field]).any():
        _map_panel(
            fig,
            fig.add_subplot(gs[1, 3]),
            diag,
            wet,
            CMAP_DIV,
            0.5,
            1.5,
            "Irrigation wetting uniformity",
            f"SAR response to candidate wetting events ({diag.uniformity_scope}) · DU_lq* {diag.du_lq:.2f}",
            "under ← 1 → over",
            ticks=[0.5, 1.0, 1.5],
        )
    else:
        axu = fig.add_subplot(gs[1, 3])
        _panel_frame(axu, "Irrigation wetting uniformity", "no candidate wetting events detected")
    # Row 3 ---------------------------------------------------------------------
    _zone_map(fig, fig.add_subplot(gs[2, 0]), diag)
    _signature(fig, fig.add_subplot(gs[2, 1]), diag)
    _timeseries(fig, gs[2, 2:4], diag)
    _sidebar(fig, fig.add_subplot(gs[:, 4]), diag)
    # Header / footer ------------------------------------------------------------
    fld = diag.stack.aoi
    fig.text(0.018, 0.962, "EvenField AI", fontsize=19, weight="bold", color=INK, va="bottom")
    fig.text(
        0.104,
        0.9632,
        "Sub-field hydrological intelligence · Phase 1 multi-sensor diagnostic",
        fontsize=12.5,
        color=INK,
        va="bottom",
    )
    fig.text(
        0.018,
        0.935,
        f"{fld.name} · Jaranwala, Faisalabad (Lower Chenab Canal command) · {fld.area_acres:.1f} acres · "
        f"analysis {diag.target_date:%d %b %Y} · {diag.phenology.stage} · Sentinel-2 L2A + Sentinel-1 RTC (3 tracks) + "
        f"Open-Meteo",
        fontsize=9,
        color=INK2,
        va="bottom",
    )
    fig.text(
        0.018,
        0.012,
        "Contains modified Copernicus Sentinel data 2024–2026 · Sentinel-1 RTC: Microsoft Planetary Computer / "
        "Catalyst, CC BY 4.0 · Weather data by Open-Meteo.com (CC BY 4.0); ECMWF IFS, Copernicus C3S ERA5 · "
        "Zones are in-season; SSM is a relative index; wetting events are candidates, not confirmed irrigations.",
        fontsize=6.8,
        color=INK2,
        va="bottom",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path
