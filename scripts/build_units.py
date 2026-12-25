"""Killa grid and irrigation units of the pilot farm (v2, WP4).

Writes, from the farm outline, the v1 analysis and the Phase 1 index rasters:
* ``configs/aoi/pilot_killas.geojson``: every killa with its id, area, head-to-tail rank, v1 zone shares,
  TAW, salinity indices and wetting uniformity;
* ``configs/aoi/pilot_units_k{1..4}.geojson``: contiguous irrigation units with their killa lists, areas and
  the share of each v1 zone they contain;
* ``data/v2/pilot/patch_killa_weights.npz``: the overlap of every 40 m model patch with every killa;
* registry entries ``units.*``.
"""

from __future__ import annotations

import json

import numpy as np
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

from evenfield.core.config import PROJECT_ROOT
from evenfield.core.projection import reproject
from evenfield.decision import killas as kl
from evenfield.decision.farm import load_farm
from evenfield.registry import Assumptions, Registry

AOI = PROJECT_ROOT / "configs" / "aoi"
OUT = PROJECT_ROOT / "data" / "v2" / "pilot"
ZONES = PROJECT_ROOT / "data" / "phase4" / "fields" / "jaranwala-pilot-farm-0618b68018" / "zones_2026-03-10.geojson"
INDICES = PROJECT_ROOT / "outputs" / "phase1_indices.tif"
LETTERS = "ABCDEFGH"


def to_wgs84(geom, epsg: int) -> dict:
    return mapping(reproject(geom, epsg, 4326))


def main() -> int:
    a = Assumptions()
    farm = load_farm()
    epsg = farm.utm_epsg
    outline = json.loads((AOI / "punjab_pilot_farm.geojson").read_text(encoding="utf-8"))["features"][0]["geometry"]
    farm_utm = reproject(shape(outline), 4326, epsg)
    grid = kl.killa_grid(farm_utm, n_short=5, n_long=10, inlet=str(a["inlet_corner"]))
    total_ac = sum(k.acres for k in grid)
    cell_ac = np.mean([k.full_area_m2 for k in grid]) / kl.ACRE_M2

    zfeat = sorted(
        json.loads(ZONES.read_text(encoding="utf-8"))["features"], key=lambda f: str(f["properties"]["zone_id"])
    )
    zones = [(LETTERS[i], reproject(shape(f["geometry"]), 4326, epsg)) for i, f in enumerate(zfeat)]
    shares = kl.zone_shares(grid, zones)
    patches = farm.patch_polygons()
    w = kl.patch_killa_weights(patches, grid, farm_utm)
    taw_patch = farm.inp.taw_det[farm.inp.day_index("2026-03-10")]
    taw_k = (w.T @ taw_patch) / np.maximum(w.sum(0), 1e-9)
    rast = kl.raster_means(grid, str(INDICES), ["si_bare", "bi_bare", "wetting_rel"])
    # TAW in physical units (10 mm counts as one), the two correlated salinity indices as one, the radar
    # wetting response, and the v1 zone shares
    features = np.column_stack(
        [
            (taw_k - taw_k.mean()) / 10.0,
            0.5 * kl.standardise(rast["si_bare"]),
            0.5 * kl.standardise(rast["bi_bare"]),
            kl.standardise(rast["wetting_rel"]),
            shares,
        ]
    )
    adj = kl.rook_adjacency(grid)
    areas = np.array([k.area_m2 for k in grid])
    units = {
        k: kl.relabel_head_to_tail(
            kl.balance_units(kl.irrigation_units(grid, features, k, adj), areas, features, adj), grid
        )
        for k in (1, 2, 3, 4)
    }

    kfeats = []
    for i, k in enumerate(grid):
        kfeats.append(
            {
                "type": "Feature",
                "geometry": to_wgs84(k.geom, epsg),
                "properties": {
                    "killa_id": k.id,
                    "label": k.label,
                    "murabba": k.murabba,
                    "number": k.number,
                    "head_rank": k.head_rank,
                    "acres": round(k.acres, 3),
                    "partial": bool(k.acres < 0.95 * cell_ac),
                    "zone_v1": LETTERS[int(np.argmax(shares[i]))],
                    "zone_shares": {z: round(float(s), 3) for (z, _), s in zip(zones, shares[i], strict=True)},
                    "taw_mm": round(float(taw_k[i]), 1),
                    "si_bare": round(float(rast["si_bare"][i]), 4),
                    "bi_bare": round(float(rast["bi_bare"][i]), 4),
                    "wetting_rel": round(float(rast["wetting_rel"][i]), 3),
                    **{f"unit_k{kk}": f"U{int(units[kk][i]) + 1}" for kk in units},
                },
            }
        )
    (AOI / "pilot_killas.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": kfeats}), encoding="utf-8"
    )

    items = [
        {"key": "units.killas.n", "value": len(grid), "unit": "", "description": "killas on the pilot farm"},
        {
            "key": "units.killas.total_acres",
            "value": round(total_ac, 2),
            "unit": "acre",
            "description": "sum of killa areas",
        },
        {
            "key": "units.killas.cell_acres",
            "value": round(float(cell_ac), 3),
            "unit": "acre",
            "description": "uncut killa",
        },
        {
            "key": "units.killas.partial",
            "value": int(sum(k.acres < 0.95 * cell_ac for k in grid)),
            "unit": "",
            "description": "killas cut by the farm boundary or the excluded parcel",
        },
    ]
    for kk, lab in units.items():
        assert kl.is_contiguous(lab, adj), f"k={kk} units are not contiguous"
        feats = []
        for u in range(kk):
            idx = np.where(lab == u)[0]
            # a 5 cm mitred buffer closes the floating-point seams between killa cells
            geom = unary_union([grid[i].geom.buffer(0.05, join_style="mitre") for i in idx]).buffer(
                -0.05, join_style="mitre"
            )
            area = sum(grid[i].area_m2 for i in idx)
            zsh = (shares[idx] * np.array([grid[i].area_m2 for i in idx])[:, None]).sum(0) / area
            feats.append(
                {
                    "type": "Feature",
                    "geometry": to_wgs84(geom, epsg),
                    "properties": {
                        "unit_id": f"U{u + 1}",
                        "killas": [grid[i].id for i in sorted(idx, key=lambda i: grid[i].head_rank)],
                        "killa_labels": [grid[i].label for i in sorted(idx, key=lambda i: grid[i].head_rank)],
                        "acres": round(area / kl.ACRE_M2, 2),
                        "zone_shares": {z: round(float(s), 3) for (z, _), s in zip(zones, zsh, strict=True)},
                        "head_rank": int(min(grid[i].head_rank for i in idx)),
                    },
                }
            )
            items.append(
                {
                    "key": f"units.k{kk}.U{u + 1}.acres",
                    "value": round(area / kl.ACRE_M2, 2),
                    "unit": "acre",
                    "description": f"irrigation unit U{u + 1} of {kk}",
                }
            )
            items.append(
                {
                    "key": f"units.k{kk}.U{u + 1}.n_killas",
                    "value": len(idx),
                    "unit": "",
                    "description": f"killas in unit U{u + 1} of {kk}",
                }
            )
        (AOI / f"pilot_units_k{kk}.geojson").write_text(
            json.dumps({"type": "FeatureCollection", "properties": {"k": kk}, "features": feats}), encoding="utf-8"
        )
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        OUT / "patch_killa_weights.npz",
        weights=w,
        killa_ids=np.array([k.id for k in grid]),
        rc=farm.rc,
        **{f"unit_k{kk}": lab for kk, lab in units.items()},
    )
    Registry().record_many(items, run_id="build-units")
    print(f"{len(grid)} killas, {total_ac:.2f} acres (uncut killa {cell_ac:.3f} ac)")
    for kk, lab in units.items():
        print(
            f"k={kk}:",
            [
                (f"U{u + 1}", int((lab == u).sum()), round(sum(grid[i].acres for i in np.where(lab == u)[0]), 2))
                for u in range(kk)
            ],
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
