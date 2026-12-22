"""Demonstration farms: one per district, placed on wheat inside a Phase 2 site (docs/farms/DECISIONS.md, M07).

For every district, each of its three sites is searched for the rectangle of 40 m patches with the highest share of
wheat patches: the crop map's most frequent class from 15 January to 15 March 2026 is wheat, and the patch's own NDVI
looks like wheat (``wheat_shaped``). The second test is needed because the crop rule's harvest check (low NDVI from
mid-April to mid-May) cannot run for Rabi 2025-26, whose data end on 15 April 2026, so potato followed by spring maize,
common in Okara and Sahiwal, passes as wheat (docs/farms/DECISIONS.md, M14).
Farms alternate between one murabba (8 x 8 patches, about 25 acres) and two (8 x 16, about 50 acres), kept two
patches inside the site's edge. The boundaries are placed, not surveyed: no real holding is implied. The satellite,
weather and soil data under them are real. Output: ``configs/farms/demo_farms.geojson``.

Usage: python -m evenfield.farms.demo
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import numpy as np
import pandas as pd
from shapely.geometry import Polygon, mapping

from evenfield.core.projection import reproject
from evenfield.farms.catalogue import DEMO_FARMS, Farm, sites
from evenfield.farms.context import FarmContext, is_wheat_like, wheat_shape
from evenfield.models.channels import EPOCH

MARGIN = 2  # patches kept clear of the site's edge
SHAPES = [(8, 8), (8, 16)]  # rows x columns of patches: one murabba, two murabbas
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


def main() -> int:
    feats = place()
    DEMO_FARMS.parent.mkdir(parents=True, exist_ok=True)
    DEMO_FARMS.write_text(
        json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"{len(feats)} demonstration farms -> {DEMO_FARMS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
