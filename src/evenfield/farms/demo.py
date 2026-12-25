"""Demonstration farms: one per district, placed on a crop inside a Phase 2 site (docs/farms/DECISIONS.md, M07;
docs/crops/DECISIONS.md, C05).

For every district, each of its three sites is searched for the rectangle of 40 m patches with the highest share of
wheat patches: the crop map's most frequent class from 15 January to 15 March 2026 is wheat, and the patch's own NDVI
looks like wheat (``wheat_shaped``). The second test is needed because the crop rule's harvest check (low NDVI from
mid-April to mid-May) cannot run for Rabi 2025-26, whose data end on 15 April 2026, so potato followed by spring maize,
common in Okara and Sahiwal, passes as wheat (docs/farms/DECISIONS.md, M14).
Farms alternate between one murabba (8 x 8 patches, about 25 acres) and two (8 x 16, about 50 acres), kept two
patches inside the site's edge. The boundaries are placed, not surveyed: no real holding is implied. The satellite,
weather and soil data under them are real. Output: ``configs/farms/demo_farms.geojson``.

Cotton and autumn maize farms (Kharif 2025) are placed the same way, where the crop is common: a patch counts when the
crop map's most frequent class in the crop's peak window is the crop and its own NDVI has the crop's shape
(``evenfield.farms.crops.crop_like``). A district gets a farm of one murabba (8 x 8 patches), or of three quarters of
one (6 x 8, about 19 acres) where no murabba is crop enough, when at least 75 % of the window is the crop, clear of the
farms already placed. Maize farms are in Punjab only: maize is negligible in Sindh (C01).

Rice farms (Kharif 2025) are placed the same way but only in the three rice districts among the ten: the crop map's rice
rule also fires on flood-irrigated and flooded fields across Punjab in 2025 (C11).

Usage: python -m evenfield.farms.demo [--crop wheat|cotton|maize|rice]
(a crop's farms replace that crop's earlier entries; the other crops' farms are kept)
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime

import numpy as np
import pandas as pd
from shapely import contains_xy
from shapely.geometry import Polygon, mapping, shape

from evenfield.core.projection import reproject
from evenfield.farms.catalogue import DEMO_FARMS, Farm, sites
from evenfield.farms.context import FarmContext, is_wheat_like, wheat_shape
from evenfield.farms.crops import crop_like, profile
from evenfield.models.channels import EPOCH

MARGIN = 2  # patches kept clear of the site's edge
SHAPES = [(8, 8), (8, 16)]  # rows x columns of patches: one murabba, two murabbas
CROP_SHAPES = [(8, 8), (6, 8), (8, 6)]  # cotton and maize: one murabba, else three quarters of one
CROP_MIN_SHARE = 0.75  # share of the window that must be the crop
CROP_PROVINCES = {
    "cotton": ("Punjab", "Sindh"),
    "maize": ("Punjab",),
    "rice": ("Punjab", "Sindh"),
}
CROP_DISTRICTS = {"rice": ("Hafizabad", "Sheikhpura", "Qambar Shahdadkot")}  # the rice belts among the ten (C11)
CROP_UR = {"wheat": "گندم", "cotton": "کپاس", "maize": "مکئی", "rice": "دھان"}
DISTRICT_NAMES = {  # display spelling and Urdu
    "Faisalabad": ("Faisalabad", "فیصل آباد"),
    "Sargodha": ("Sargodha", "سرگودھا"),
    "Okara": ("Okara", "اوکاڑہ"),
    "Sahiwal": ("Sahiwal", "ساہیوال"),
    "Sheikhpura": ("Sheikhupura", "شیخوپورہ"),
    "Hafizabad": ("Hafizabad", "حافظ آباد"),
    "Vihari": ("Vihari", "وہاڑی"),
    "Bahawalnagar": ("Bahawalnagar", "بہاولنگر"),
    "Sanghar": ("Sanghar", "سانگھڑ"),
    "Qambar Shahdadkot": ("Qambar Shahdadkot", "قمبر شہدادکوٹ"),
}


def wheat_mask(site_id: str) -> np.ndarray:
    """(32, 32) bool: patches whose most frequent crop class from 15 Jan to 15 Mar 2026 is wheat."""
    from evenfield.models.channels import StoreConfig

    z = np.load(StoreConfig().tensor_dir / f"{site_id}.npz")
    day = z["day_t"]
    sel = (day >= (pd.Timestamp("2026-01-15") - EPOCH).days) & (day <= (pd.Timestamp("2026-03-15") - EPOCH).days)
    crop = z["crop"][sel]  # (T, 32, 32)
    counts = np.stack([(crop == k).sum(0) for k in range(6)], 0)
    return counts.argmax(0) == 1


def wheat_shaped(site_id: str) -> np.ndarray:
    """(32, 32) bool: the patch's clear-sky NDVI has a full canopy in February and no second green-up in April."""
    from evenfield.models.channels import OC, StoreConfig

    z = np.load(StoreConfig().tensor_dir / f"{site_id}.npz")
    t = EPOCH + pd.to_timedelta(np.round(z["opt_t"]).astype(int), unit="D")
    opt = z["opt"]
    nd = np.where(opt[..., OC["valid_frac"]] >= 0.5, opt[..., OC["ndvi"]], np.nan)
    return is_wheat_like(*wheat_shape(pd.DatetimeIndex(t), nd))


def best_window(mask: np.ndarray, rows: int, cols: int) -> tuple[float, int, int]:
    """The rows x cols window with the highest wheat share; ties go to the window nearest the site's centre."""
    n = mask.shape[0]
    cands = [
        (
            float(mask[r0 : r0 + rows, c0 : c0 + cols].mean()),
            -abs(r0 + rows / 2 - n / 2) - abs(c0 + cols / 2 - n / 2),
            r0,
            c0,
        )
        for r0 in range(MARGIN, n - MARGIN - rows + 1)
        for c0 in range(MARGIN, n - MARGIN - cols + 1)
    ]
    share, _, r0, c0 = max(cands)
    return share, r0, c0


def place() -> list[dict]:
    by_district: dict[str, list[dict]] = {}
    for s in sites():
        by_district.setdefault(s["district"], []).append(s)
    feats = []
    for i, (district, ss) in enumerate(
        sorted(by_district.items(), key=lambda x: (x[1][0]["province"] != "Punjab", x[0]))
    ):
        rows, cols = SHAPES[i % 2]
        cands = []
        for s in ss:
            m = wheat_mask(s["site_id"]) & wheat_shaped(s["site_id"])
            for rr, cc in ((rows, cols), (cols, rows)) if rows != cols else ((rows, cols),):
                share, r0, c0 = best_window(m, rr, cc)
                cands.append((share, s, r0, c0, rr, cc))
        share, s, r0, c0, rr, cc = max(cands, key=lambda x: x[0])
        # the window's corners through the site's patch grid (UTM), shrunk by a metre, to WGS84
        probe = Farm(
            id="probe",
            name="probe",
            district=district,
            province=s["province"],
            boundary=mapping(Polygon([(s["lon"], s["lat"]), (s["lon"] + 1e-4, s["lat"]), (s["lon"], s["lat"] + 1e-4)])),
            source={"kind": "site", "site_id": s["site_id"]},
        )
        tf = FarmContext(probe).patch_transform()
        x0, y0 = tf * (c0, r0)
        x1, y1 = tf * (c0 + cc, r0 + rr)
        poly = Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]).buffer(-1.0, join_style="mitre")
        geom = reproject(poly, int(s["utm_epsg"]), 4326)
        name, name_ur = DISTRICT_NAMES.get(district, (district, district))
        feats.append(
            {
                "type": "Feature",
                "geometry": json.loads(json.dumps(mapping(geom))),
                "properties": {
                    "id": f"{name.lower().replace(' ', '-')}-demo",
                    "name": f"{name} demonstration farm",
                    "name_ur": f"{name_ur} نمائشی فارم",
                    "district": name,
                    "district_ur": name_ur,
                    "province": s["province"],
                    "site_id": s["site_id"],
                    "patches": [rr, cc],
                    "wheat_share": round(share, 3),
                    "profile": {"energy": "diesel"},
                    "created": datetime.now(UTC).date().isoformat(),
                    "note": "Demonstration farm: boundary placed on wheat inside the data site, not a surveyed holding.",
                },
            }
        )
        print(f"{district:20s} {s['site_id']}  {rr}x{cc} patches  wheat {share:.0%}")
    return feats


def _tensors(site_id: str):
    from evenfield.models.channels import StoreConfig

    return np.load(StoreConfig().tensor_dir / f"{site_id}.npz")


def crop_mask(site_id: str, crop: str) -> np.ndarray:
    """(32, 32) bool: patches whose most frequent crop class in the crop's peak window is the crop."""
    p = profile(crop)
    z = _tensors(site_id)
    day = z["day_t"]
    a, b = ((d - EPOCH).days for d in p.peak_window)
    cm = z["crop"][(day >= a) & (day <= b)]
    counts = np.stack([(cm == k).sum(0) for k in range(6)], 0)
    return counts.argmax(0) == p.crop_code


def crop_shaped(site_id: str, crop: str) -> np.ndarray:
    """(32, 32) bool: the patch's clear-sky NDVI has the crop's shape this season."""
    from evenfield.models.channels import OC

    z = _tensors(site_id)
    t = EPOCH + pd.to_timedelta(np.round(z["opt_t"]).astype(int), unit="D")
    opt = z["opt"]
    nd = np.where(opt[..., OC["valid_frac"]] >= 0.5, opt[..., OC["ndvi"]], np.nan)
    return crop_like(crop, pd.DatetimeIndex(t), nd)


def _probe(s: dict) -> FarmContext:
    return FarmContext(
        Farm(
            id="probe",
            name="probe",
            district=s["district"],
            province=s["province"],
            boundary=mapping(Polygon([(s["lon"], s["lat"]), (s["lon"] + 1e-4, s["lat"]), (s["lon"], s["lat"] + 1e-4)])),
            source={"kind": "site", "site_id": s["site_id"]},
        )
    )


def occupied(s: dict, feats: list[dict]) -> np.ndarray:
    """(32, 32) bool: the site's patches inside a farm already placed there."""
    out = np.zeros((32, 32), dtype=bool)
    mine = [f for f in feats if f["properties"].get("site_id") == s["site_id"]]  # outside farms have none
    if not mine:
        return out
    tf = _probe(s).patch_transform()
    cols, rows = np.meshgrid(np.arange(32) + 0.5, np.arange(32) + 0.5)
    xs, ys = tf * (cols, rows)
    for f in mine:
        out |= contains_xy(reproject(shape(f["geometry"]), 4326, int(s["utm_epsg"])), xs, ys)
    return out


def window_polygon(s: dict, r0: int, c0: int, rows: int, cols: int) -> dict:
    """The window's corners through the site's patch grid (UTM), shrunk by a metre, as a WGS84 GeoJSON geometry."""
    tf = _probe(s).patch_transform()
    x0, y0 = tf * (c0, r0)
    x1, y1 = tf * (c0 + cols, r0 + rows)
    poly = Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]).buffer(-1.0, join_style="mitre")
    return json.loads(json.dumps(mapping(reproject(poly, int(s["utm_epsg"]), 4326))))


def place_crop(crop: str, taken: list[dict]) -> list[dict]:
    """Cotton or maize farms: per district, the largest window (one murabba, else three quarters) whose crop share is
    at least CROP_MIN_SHARE, the highest share first, clear of the farms in ``taken``."""
    by_district: dict[str, list[dict]] = {}
    for s in sites():
        if s["province"] in CROP_PROVINCES[crop] and s["district"] in CROP_DISTRICTS.get(crop, (s["district"],)):
            by_district.setdefault(s["district"], []).append(s)
    feats: list[dict] = []
    for district, ss in sorted(by_district.items(), key=lambda x: (x[1][0]["province"] != "Punjab", x[0])):
        cands = []
        for s in ss:
            m = crop_mask(s["site_id"], crop) & crop_shaped(s["site_id"], crop) & ~occupied(s, taken + feats)
            for rr, cc in CROP_SHAPES:
                share, r0, c0 = best_window(m, rr, cc)
                cands.append((rr * cc, share, s, r0, c0, rr, cc))
        ok = [c for c in cands if c[1] >= CROP_MIN_SHARE]
        if not ok:
            best = max(cands, key=lambda c: c[1])
            print(
                f"{district:20s} no {crop} farm: best window {best[5]}x{best[6]} on {best[2]['site_id']} {best[1]:.0%}"
            )
            continue
        _, share, s, r0, c0, rr, cc = max(ok, key=lambda c: (c[0], c[1]))
        name, name_ur = DISTRICT_NAMES.get(district, (district, district))
        feats.append(
            {
                "type": "Feature",
                "geometry": window_polygon(s, r0, c0, rr, cc),
                "properties": {
                    "id": f"{name.lower().replace(' ', '-')}-{crop}-demo",
                    "name": f"{name} {crop} demonstration farm",
                    "name_ur": f"{name_ur} {CROP_UR[crop]} نمائشی فارم",
                    "district": name,
                    "district_ur": name_ur,
                    "province": s["province"],
                    "site_id": s["site_id"],
                    "crop": crop,
                    "patches": [rr, cc],
                    "crop_share": round(share, 3),
                    "profile": {"energy": "diesel"},
                    "created": datetime.now(UTC).date().isoformat(),
                    "note": f"Demonstration farm: boundary placed on {crop} inside the data site, not a surveyed holding.",
                },
            }
        )
        print(f"{district:20s} {s['site_id']}  {rr}x{cc} patches  {crop} {share:.0%}")
    return feats


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--crop", default="wheat", choices=["wheat", "cotton", "maize", "rice"])
    args = ap.parse_args(argv)
    old = json.loads(DEMO_FARMS.read_text(encoding="utf-8"))["features"] if DEMO_FARMS.exists() else []
    keep = [f for f in old if f["properties"].get("crop", "wheat") != args.crop]
    feats = place() if args.crop == "wheat" else place_crop(args.crop, keep)
    before = {f["properties"]["id"]: f for f in old}
    for f in feats:  # a farm placed where it already was keeps the date it was first placed
        prev = before.get(f["properties"]["id"])
        if prev is not None and prev["geometry"] == f["geometry"]:
            f["properties"]["created"] = prev["properties"].get("created", f["properties"]["created"])
    DEMO_FARMS.parent.mkdir(parents=True, exist_ok=True)
    DEMO_FARMS.write_text(
        json.dumps({"type": "FeatureCollection", "features": keep + feats}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(f"{len(feats)} {args.crop} demonstration farms ({len(keep) + len(feats)} in all) -> {DEMO_FARMS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
