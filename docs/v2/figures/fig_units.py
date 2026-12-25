"""Figure: the pilot farm's killa grid and its irrigation units for k = 1 to 4, over the farm's own
Sentinel-2 scene (5 Mar 2026). Reads configs/aoi/pilot_killas.geojson and pilot_units_k*.geojson and writes
docs/assets/v2_units.png."""

from __future__ import annotations

import json

import numpy as np
import xarray as xr
from common import ASSETS, INK, INK2, ROOT, SURFACE, UNIT_COLORS, _style
from matplotlib import pyplot as plt
from matplotlib.patches import Polygon as MplPolygon
from PIL import Image
from shapely.geometry import shape

from evenfield.api.snapshot import find_stack
from evenfield.core.projection import reproject

FIELD = ROOT / "data" / "phase4" / "fields" / "jaranwala-pilot-farm-0618b68018"
EPSG = 32643


def polys(geom):
    g = reproject(shape(geom), 4326, EPSG)
    return list(g.geoms) if g.geom_type == "MultiPolygon" else [g]


def main() -> None:
    _style()
    killas = json.loads((ROOT / "configs" / "aoi" / "pilot_killas.geojson").read_text(encoding="utf-8"))["features"]
    farm = json.loads((ROOT / "configs" / "aoi" / "punjab_pilot_farm.geojson").read_text(encoding="utf-8"))
    outline = polys(farm["features"][0]["geometry"])
    img = np.asarray(Image.open(FIELD / "truecolor.png")).astype(float) / 255.0
    stack = find_stack(FIELD / "sites" / f"{FIELD.name}.nc", ROOT / "data" / "cache")
    with xr.open_dataset(stack, group="optical", engine="h5netcdf") as s:
        xs, ys = s.x.values, s.y.values
    half = (xs[1] - xs[0]) / 2
    extent = (xs[0] - half, xs[-1] + half, ys[-1] - half, ys[0] + half)
    xmin, ymin, xmax, ymax = outline[0].buffer(60).bounds

    fig, axes = plt.subplots(1, 4, figsize=(16, 5.2), facecolor=SURFACE)
    for ax, k in zip(axes, (1, 2, 3, 4), strict=True):
        units = json.loads((ROOT / "configs" / "aoi" / f"pilot_units_k{k}.geojson").read_text(encoding="utf-8"))
        ax.imshow(img * 0.55, extent=extent, origin="upper", interpolation="bilinear")
        for u, f in enumerate(units["features"]):
            for p in polys(f["geometry"]):
                ax.add_patch(
                    MplPolygon(
                        np.asarray(p.exterior.coords),
                        closed=True,
                        facecolor=UNIT_COLORS[u],
                        alpha=0.42,
                        edgecolor="none",
                    )
                )
                ax.add_patch(
                    MplPolygon(np.asarray(p.exterior.coords), closed=True, fill=False, edgecolor=UNIT_COLORS[u], lw=2.0)
                )
            c = reproject(shape(f["geometry"]), 4326, EPSG).representative_point()
            pr = f["properties"]
            ax.text(
                c.x,
                c.y,
                f"{pr['unit_id']}\n{pr['acres']:.1f} ac",
                ha="center",
                va="center",
                fontsize=8.5,
                color=INK,
                weight="bold",
                bbox={"boxstyle": "round,pad=0.25", "fc": SURFACE, "ec": "none", "alpha": 0.8},
            )
        for kf in killas:
            for p in polys(kf["geometry"]):
                ax.plot(*p.exterior.xy, color="#ffffff", lw=0.45, alpha=0.55)
        for p in outline:
            ax.plot(*p.exterior.xy, color="#ffffff", lw=1.6)
            for r in p.interiors:
                ax.plot(*r.xy, color="#ffffff", lw=1.2, ls=(0, (3, 2)))
        inlet = max(np.asarray(outline[0].exterior.coords)[:4], key=lambda c: c[1])
        ax.plot(*inlet, marker="v", color="#ffffff", ms=8)
        ax.annotate("inlet", inlet, xytext=(6, 4), textcoords="offset points", fontsize=7, color=INK2)
        ax.plot([xmin + 30, xmin + 130], [ymin + 25] * 2, color="#ffffff", lw=2)
        ax.text(xmin + 80, ymin + 35, "100 m", color=INK2, fontsize=7, ha="center")
        ax.set_xlim(xmin, xmax)
        ax.set_ylim(ymin, ymax)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.set_title(
            f"k = {k} irrigation unit{'s' if k > 1 else ''}", color=INK, fontsize=10, loc="left", weight="bold"
        )
    fig.suptitle(
        "Jaranwala pilot farm: 48 killas (one acre each, two canal-colony murabbas) and contiguous irrigation units",
        color=INK,
        fontsize=11.5,
        x=0.01,
        ha="left",
        weight="bold",
    )
    fig.text(
        0.01,
        0.015,
        "Units: connectivity-constrained Ward clustering of TAW, bare-soil salinity (SI, BI), radar wetting "
        "uniformity and v1 zone shares, balanced to within 25 % of equal area; numbered head to tail from the inlet. "
        "Background: Sentinel-2 L2A, 5 Mar 2026 (contains modified Copernicus Sentinel data 2026). Dashed: excluded parcel.",
        color=INK2,
        fontsize=7.2,
    )
    fig.subplots_adjust(left=0.01, right=0.99, top=0.86, bottom=0.07, wspace=0.03)
    ASSETS.mkdir(parents=True, exist_ok=True)
    fig.savefig(ASSETS / "v2_units.png", dpi=160, facecolor=SURFACE)
    print(ASSETS / "v2_units.png")


if __name__ == "__main__":
    main()
