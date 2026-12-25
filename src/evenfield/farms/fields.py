"""Demonstration farms on real field outlines (QA of 25 Dec 2026; docs/farms/DECISIONS.md, M26).

The first sixteen demonstration farms are rectangles placed on the crop inside a data site (``evenfield.farms.demo``).
These farms instead sit on field outlines predicted from Sentinel-2 by Fields of The World (Global Data, 2nd Edition,
2025; CC BY 4.0): ``configs/farms/ftw_fields_2025.geojson`` holds the outlines found inside every data site and in four
boxes outside them (KP, Balochistan, Potohar), extracted once from the per-UTM-zone GeoParquet with a bounding-box
query. The outlines are model predictions of field units, not cadastral parcels, and are not validated in Pakistan;
coverage there is sparse (no outline at all in some sites, none over 4 acres in Sindh).

A farm is a holding of adjacent outlines: starting from each outline, its nearest neighbours within ``GAP_M`` (a
watercourse or a field ridge) are added until the holding reaches the farm's size, and the union is closed over those
gaps into one polygon. On a data site a holding counts when at least ``CROP_MIN_SHARE`` of its 40 m patches are the
crop on the crop map and have the crop's NDVI shape, with no patch inside a farm already placed or within two patches
of the site's edge. Outside the data sites there is no crop map: the largest holding in the size range is taken, and
the farm's own NDVI, downloaded with its data, is checked by the pipeline's phenology stage.

The boundaries are real field outlines; the farm itself (its well, its management, its season) is simulated, and every
page says so. Usage: ``python -m evenfield.farms demo --fields``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import numpy as np
from shapely import contains_xy
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import unary_union

from evenfield.core.config import PROJECT_ROOT
from evenfield.core.geometry import utm_epsg_for
from evenfield.core.projection import reproject
from evenfield.farms.catalogue import DEMO_FARMS, sites
from evenfield.farms.demo import CROP_MIN_SHARE, MARGIN, _probe, crop_mask, crop_shaped, occupied

FTW_FIELDS = PROJECT_ROOT / "configs" / "farms" / "ftw_fields_2025.geojson"
ACRE_M2 = 4046.8564224
GAP_M = 12.0  # outlines this close belong to one holding (a watercourse, a ridge, a field path)
FTW_NOTE = "Fields of The World 2025 (Taylor Geospatial, Microsoft AI for Good), CC BY 4.0"


@dataclass(frozen=True)
class Spec:
    """One farm to place: where (a data site or an outside box), its crop, size range, pump and water."""

    id: str
    name: str
    name_ur: str
    district: str
    district_ur: str
    province: str
    box: str  # a data site id ("HAFI-03") or an outside box ("DIKHAN_W")
    acres: tuple[float, float]
    crop: str = "wheat"
    energy: str = "diesel"  # the farm's own pump: diesel, grid or solar
    water: str = "well"  # "well", or "rain-fed" (barani: no well or canal; the plans show what a well would change)
    gap_m: float = GAP_M  # how far apart outlines can be and still form one holding
    why: str = ""


SPECS: tuple[Spec, ...] = (
    # small farms: most Pakistani farms are under 12.5 acres
    Spec(
        "hafizabad-small-demo",
        "Hafizabad small demonstration farm",
        "حافظ آباد چھوٹا نمائشی فارم",
        "Hafizabad",
        "حافظ آباد",
        "Punjab",
        "HAFI-03",
        (5, 12),
        why="small",
    ),
    Spec(
        "vihari-small-demo",
        "Vihari small demonstration farm",
        "وہاڑی چھوٹا نمائشی فارم",
        "Vihari",
        "وہاڑی",
        "Punjab",
        "VIHA-03",
        (5, 9),
        why="small",
    ),
    Spec(
        "bahawalnagar-small-demo",
        "Bahawalnagar small demonstration farm",
        "بہاولنگر چھوٹا نمائشی فارم",
        "Bahawalnagar",
        "بہاولنگر",
        "Punjab",
        "BAHA-02",
        (5, 12),
        why="small",
    ),
    # the farm's own pump on grid or solar power
    Spec(
        "hafizabad-solar-demo",
        "Hafizabad solar-pump demonstration farm",
        "حافظ آباد سولر پمپ نمائشی فارم",
        "Hafizabad",
        "حافظ آباد",
        "Punjab",
        "HAFI-02",
        (9, 14),
        energy="solar",
        why="solar",
    ),
    Spec(
        "sheikhupura-grid-demo",
        "Sheikhupura grid-pump demonstration farm",
        "شیخوپورہ بجلی پمپ نمائشی فارم",
        "Sheikhupura",
        "شیخوپورہ",
        "Punjab",
        "SHEI-02",
        (13, 40),
        energy="grid",
        why="grid",
    ),
    # Sindh: the outlines there are small (none over 4 acres), so these farms are small too; Sanghar's outlines are
    # mostly neither wheat nor cotton, so both are in Qambar Shahdadkot
    Spec(
        "qambar-shahdadkot-small-demo",
        "Qambar Shahdadkot small demonstration farm",
        "قمبر شہدادکوٹ چھوٹا نمائشی فارم",
        "Qambar Shahdadkot",
        "قمبر شہدادکوٹ",
        "Sindh",
        "QAMB-03",
        (2.5, 6),
        gap_m=40.0,
        why="sindh",
    ),
    Spec(
        "qambar-shahdadkot-solar-demo",
        "Qambar Shahdadkot solar-pump demonstration farm",
        "قمبر شہدادکوٹ سولر پمپ نمائشی فارم",
        "Qambar Shahdadkot",
        "قمبر شہدادکوٹ",
        "Sindh",
        "QAMB-01",
        (2.5, 6),
        energy="solar",
        gap_m=25.0,
        why="sindh",
    ),
    # outside the ten districts the model was trained and tested in: data downloaded per farm
    Spec(
        "dera-ismail-khan-demo",
        "Dera Ismail Khan demonstration farm",
        "ڈیرہ اسماعیل خان نمائشی فارم",
        "Dera Ismail Khan",
        "ڈیرہ اسماعیل خان",
        "Khyber Pakhtunkhwa",
        "DIKHAN_W",
        (4, 14),
        why="outside",
    ),
    Spec(
        "nasirabad-demo",
        "Nasirabad demonstration farm",
        "نصیر آباد نمائشی فارم",
        "Nasirabad",
        "نصیر آباد",
        "Balochistan",
        "NASIRABAD_W",
        (4, 14),
        why="outside",
    ),
    Spec(
        "chakwal-barani-demo",
        "Chakwal barani demonstration farm",
        "چکوال بارانی نمائشی فارم",
        "Chakwal",
        "چکوال",
        "Punjab",
        "CHAKWAL2_W",
        (3, 10),
        water="rain-fed",
        why="outside",
    ),
)


def outlines(box: str) -> list[tuple[Polygon, str]]:
    """The FTW outlines extracted for a box, as (WGS84 polygon, FTW id)."""
    fc = json.loads(FTW_FIELDS.read_text(encoding="utf-8"))
    out = []
    for f in fc["features"]:
        if f["properties"]["box"] != box:
            continue
        g = shape(f["geometry"])
        parts = list(g.geoms) if g.geom_type == "MultiPolygon" else [g]
        out += [(p, f["properties"]["ftw_id"]) for p in parts if p.is_valid and p.area > 0]
    return out


def holdings(
    polys_utm: list[Polygon], lo_m2: float, hi_m2: float, gap_m: float = GAP_M
) -> list[tuple[Polygon, list[int]]]:
    """Holdings of adjacent outlines between lo and hi square metres, one grown from each outline.

    From each seed the nearest outline within ``gap_m`` of the holding so far is added until the holding reaches lo; a
    holding that would pass hi stops before. The union is closed over the gaps (buffered out and back by gap/2) and
    kept only when it is one polygon. Duplicates (the same set of outlines) are dropped."""
    seen: set[frozenset[int]] = set()
    out: list[tuple[Polygon, list[int]]] = []
    for s in range(len(polys_utm)):
        members = [s]
        area = polys_utm[s].area
        while area < lo_m2:
            cur = unary_union([polys_utm[i] for i in members])
            near = sorted(
                (cur.distance(p), i) for i, p in enumerate(polys_utm) if i not in members and cur.distance(p) <= gap_m
            )
            if not near:
                break
            nxt = near[0][1]
            if area + polys_utm[nxt].area > hi_m2:
                break
            members.append(nxt)
            area += polys_utm[nxt].area
        key = frozenset(members)
        if key in seen or not (lo_m2 <= area <= hi_m2):
            continue
        seen.add(key)
        g = (
            unary_union([polys_utm[i] for i in members])
            .buffer(gap_m / 2, join_style="mitre")
            .buffer(-gap_m / 2, join_style="mitre")
        )
        if g.geom_type == "Polygon" and g.is_valid:
            out.append((Polygon(g.exterior).simplify(1.0), sorted(members)))
    return out


def _patch_mask(s: dict[str, Any], geom_utm: Polygon) -> np.ndarray:
    """(32, 32) bool: the site's 40 m patches whose centre falls inside the polygon (site UTM)."""
    tf = _probe(s).patch_transform()
    cols, rows = np.meshgrid(np.arange(32) + 0.5, np.arange(32) + 0.5)
    xs, ys = tf * (cols, rows)
    return contains_xy(geom_utm, xs, ys)


def choose(spec: Spec, taken: list[dict[str, Any]]) -> tuple[Polygon, dict[str, Any]] | None:
    """The best holding for a spec (WGS84 polygon, facts about it), or None when no outline fits."""
    raw = outlines(spec.box)
    if not raw:
        return None
    site = next((s for s in sites() if s["site_id"] == spec.box), None)
    lon, lat = raw[0][0].representative_point().coords[0]
    epsg = int(site["utm_epsg"]) if site else utm_epsg_for(lon, lat)
    polys = [reproject(p, 4326, epsg) for p, _ in raw]
    lo, hi = spec.acres[0] * ACRE_M2, spec.acres[1] * ACRE_M2
    cands = holdings(polys, lo, hi, spec.gap_m)
    best: tuple[float, float, Polygon, list[int], float | None] | None = None
    for g, members in cands:
        share = None
        if site is not None:
            m = _patch_mask(site, g)
            if m.sum() < 4:
                continue
            inner = np.zeros((32, 32), dtype=bool)
            inner[MARGIN : 32 - MARGIN, MARGIN : 32 - MARGIN] = True
            if (m & ~inner).any() or (m & occupied(site, taken)).any():
                continue
            ok = crop_mask(site["site_id"], spec.crop) & crop_shaped(site["site_id"], spec.crop)
            share = float((ok & m).sum() / m.sum())
            if share < CROP_MIN_SHARE:
                continue
        # on a data site the most crop-like holding, then the larger; outside, the larger
        key = ((share or 0.0), g.area) if site is not None else (0.0, g.area)
        if best is None or key > (best[0], best[1]):
            best = (key[0], g.area, g, members, share)
    if best is None:
        return None
    _, area, g, members, share = best
    ids = [raw[i][1] for i in members]
    return reproject(g, epsg, 4326), {"acres": round(area / ACRE_M2, 1), "crop_share": share, "ftw_ids": ids}


def feature(spec: Spec, geom: Polygon, facts: dict[str, Any]) -> dict[str, Any]:
    """The demonstration farm's GeoJSON feature (configs/farms/demo_farms.geojson)."""
    site = spec.box if any(s["site_id"] == spec.box for s in sites()) else None
    gj = json.loads(json.dumps(mapping(geom)))
    gj["coordinates"] = [[[round(x, 7), round(y, 7)] for x, y in ring] for ring in gj["coordinates"]]
    props: dict[str, Any] = {
        "id": spec.id,
        "name": spec.name,
        "name_ur": spec.name_ur,
        "district": spec.district,
        "district_ur": spec.district_ur,
        "province": spec.province,
        "crop": spec.crop,
        "profile": {"energy": spec.energy, "water": spec.water},
        "created": datetime.now(UTC).date().isoformat(),
        "outline": {"source": FTW_NOTE, "ftw_ids": facts["ftw_ids"], "acres": facts["acres"]},
        "note": (
            f"Simulated farm on real field outlines ({FTW_NOTE})"
            + (" inside a data site" if site else ", outside the ten districts the model was trained and tested in")
            + "; its well and management are simulated."
        ),
    }
    if site:
        props["site_id"] = site
        props["crop_share"] = round(facts["crop_share"], 3)
    return {"type": "Feature", "geometry": gj, "properties": props}


def place_fields(specs: tuple[Spec, ...] = SPECS) -> list[dict[str, Any]]:
    """Place every spec's farm, clear of the farms already in the config and of each other."""
    taken = json.loads(DEMO_FARMS.read_text(encoding="utf-8"))["features"] if DEMO_FARMS.exists() else []
    taken = [f for f in taken if f["properties"]["id"] not in {s.id for s in specs}]
    feats: list[dict[str, Any]] = []
    for spec in specs:
        got = choose(spec, taken + feats)
        if got is None:
            print(f"{spec.id:32s} no holding of {spec.acres[0]}-{spec.acres[1]} acres in {spec.box}")
            continue
        geom, facts = got
        feats.append(feature(spec, geom, facts))
        share = f" {spec.crop} {facts['crop_share']:.0%}" if facts["crop_share"] is not None else ""
        print(f"{spec.id:32s} {spec.box:12s} {facts['acres']:5.1f} acres from {len(facts['ftw_ids'])} outlines{share}")
    return feats


def main() -> int:
    """Place the field-outline farms and merge them into the config: every other farm is kept, and a farm placed
    where it already was keeps the date it was first placed."""
    old = json.loads(DEMO_FARMS.read_text(encoding="utf-8"))["features"] if DEMO_FARMS.exists() else []
    ids = {s.id for s in SPECS}
    keep = [f for f in old if f["properties"]["id"] not in ids]
    before = {f["properties"]["id"]: f for f in old}
    feats = place_fields()
    for f in feats:
        prev = before.get(f["properties"]["id"])
        if prev is not None and prev["geometry"] == f["geometry"]:
            f["properties"]["created"] = prev["properties"].get("created", f["properties"]["created"])
    DEMO_FARMS.write_text(
        json.dumps({"type": "FeatureCollection", "features": keep + feats}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(f"{len(feats)} field-outline farms ({len(keep) + len(feats)} in all) -> {DEMO_FARMS}")
    return 0
