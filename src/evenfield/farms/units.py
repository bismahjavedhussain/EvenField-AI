"""Killas and irrigation units for any farm (the pilot's are built by ``scripts/build_units.py``).

The killa grid follows the farm's minimum rotated rectangle, with as many killas along each side as the canal-colony
killa (36 x 40 karam) fits; slivers merge into a neighbour (:func:`evenfield.decision.killas.killa_grid`). Units are
contiguous groups of killas from spatially constrained Ward clustering, on two properties every site carries in its
tensors: the soil's total available water (TAW, at the NDVI peak) and the crop's vigour (mean NDVI over the four
weeks before the peak). The pilot also used Phase 1 salinity indices and its v1 zones, which exist only there.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

from evenfield.core.projection import reproject
from evenfield.decision import killas as kl
from evenfield.decision.plan_inputs import FarmUnits
from evenfield.models.channels import EPOCH, OC


def _wgs84(geom, epsg: int) -> dict:
    return mapping(reproject(geom, epsg, 4326))


def build_units(ctx) -> dict:
    """Write ``killas.geojson``, ``units.geojson`` and ``patch_killa_weights.npz`` for the farm; returns a summary."""
    farm, static, a = ctx.farm, ctx.static, ctx.assumptions()
    epsg = ctx.utm_epsg
    geom = reproject(shape(farm.boundary), 4326, epsg)
    rect = geom.minimum_rotated_rectangle
    c = np.asarray(rect.exterior.coords)[:4]
    sides = sorted([float(np.linalg.norm(c[1] - c[0])), float(np.linalg.norm(c[2] - c[1]))])
    n_short = max(1, round(sides[0] / float(a["killa_width_m"])))
    n_long = max(1, round(sides[1] / float(a["killa_length_m"])))
    grid = kl.killa_grid(geom, n_short=n_short, n_long=n_long, inlet=str(a["inlet_corner"]))
    patches = static.patch_polygons()
    w = kl.patch_killa_weights(patches, grid, geom)  # (P, K)

    ph = ctx.phenology()
    t_peak = static.inp.day_index(ph["peak_date"])
    taw_patch = static.inp.taw_det[t_peak]
    z = np.load(static.tensors)
    r, cc = static.rc[:, 0], static.rc[:, 1]
    dates = EPOCH + pd.to_timedelta(np.round(z["opt_t"]).astype(int), unit="D")
    peak = pd.Timestamp(ph["peak_date"])
    win = (dates >= peak - pd.Timedelta(days=28)) & (dates <= peak)
    opt = z["opt"][win][:, r, cc, :].astype(float)
    ndvi = np.where(opt[..., OC["valid_frac"]] >= 0.5, opt[..., OC["ndvi"]], np.nan)
    with np.errstate(all="ignore"):
        ndvi_patch = np.nanmean(ndvi, axis=0) if len(ndvi) else np.full(len(r), np.nan)
    ndvi_patch = np.where(
        np.isfinite(ndvi_patch), ndvi_patch, np.nanmean(ndvi_patch) if np.isfinite(ndvi_patch).any() else 0.5
    )

    wk = np.maximum(w.sum(0), 1e-9)
    taw_k = (w.T @ taw_patch) / wk
    ndvi_k = (w.T @ ndvi_patch) / wk
    # TAW in physical units (10 mm counts as one) and NDVI standardised, as the pilot's TAW feature
    features = np.column_stack([(taw_k - taw_k.mean()) / 10.0, kl.standardise(ndvi_k)])
    adj = kl.rook_adjacency(grid)
    areas = np.array([k.area_m2 for k in grid])
    k_units = int(min(ctx.units_k(), len(grid)))
    lab = kl.relabel_head_to_tail(
        kl.balance_units(kl.irrigation_units(grid, features, k_units, adj), areas, features, adj), grid
    )
    assert kl.is_contiguous(lab, adj), "units are not contiguous"

    cell_ac = float(np.mean([k.full_area_m2 for k in grid]) / kl.ACRE_M2)
    kfeats = [
        {
            "type": "Feature",
            "geometry": _wgs84(k.geom, epsg),
            "properties": {
                "killa_id": k.id,
                "label": k.label,
                "murabba": k.murabba,
                "number": k.number,
                "head_rank": k.head_rank,
                "acres": round(k.acres, 3),
                "partial": bool(k.acres < 0.95 * cell_ac),
                "taw_mm": round(float(taw_k[i]), 1),
                "ndvi_peak": round(float(ndvi_k[i]), 3),
                "unit": f"U{int(lab[i]) + 1}",
            },
        }
        for i, k in enumerate(grid)
    ]
    ufeats = []
    for u in range(k_units):
        idx = np.where(lab == u)[0]
        g = unary_union([grid[i].geom.buffer(0.05, join_style="mitre") for i in idx]).buffer(-0.05, join_style="mitre")
        order = sorted(idx, key=lambda i: grid[i].head_rank)
        ufeats.append(
            {
                "type": "Feature",
                "geometry": _wgs84(g, epsg),
                "properties": {
                    "unit_id": f"U{u + 1}",
                    "killas": [grid[i].id for i in order],
                    "killa_labels": [grid[i].label for i in order],
                    "acres": round(float(areas[idx].sum()) / kl.ACRE_M2, 2),
                    "zone_shares": {},
                    "head_rank": int(min(grid[i].head_rank for i in idx)),
                },
            }
        )
    ctx.root.mkdir(parents=True, exist_ok=True)
    (ctx.root / "killas.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": kfeats}), encoding="utf-8"
    )
    (ctx.root / "units.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "properties": {"k": k_units}, "features": ufeats}), encoding="utf-8"
    )
    np.savez_compressed(
        ctx.root / "patch_killa_weights.npz",
        weights=w,
        killa_ids=np.array([k.id for k in grid]),
        rc=static.rc,
        unit=lab,
    )
    return {
        "killas": len(grid),
        "grid": [n_long, n_short],
        "units": k_units,
        "acres": round(float(areas.sum()) / kl.ACRE_M2, 2),
        "unit_acres": [f["properties"]["acres"] for f in ufeats],
    }


def load_units(ctx) -> FarmUnits:
    """The farm's units in the planner's form (:class:`~evenfield.decision.plan_inputs.FarmUnits`)."""
    killas = json.loads((ctx.root / "killas.geojson").read_text(encoding="utf-8"))["features"]
    units = json.loads((ctx.root / "units.geojson").read_text(encoding="utf-8"))["features"]
    wz = np.load(ctx.root / "patch_killa_weights.npz")
    assert np.array_equal(wz["rc"], ctx.static.rc), "patch order differs from the weights file; rebuild the units"
    kid = [str(x) for x in wz["killa_ids"]]
    props = {f["properties"]["killa_id"]: f["properties"] for f in killas}
    uid = [f["properties"]["unit_id"] for f in units]
    killa_unit = np.array([uid.index(props[i]["unit"]) for i in kid])
    w = wz["weights"]
    unit_share = np.stack([w[:, killa_unit == u].sum(1) for u in range(len(uid))], 1)
    order = [
        sorted([i for i in range(len(kid)) if killa_unit[i] == u], key=lambda i: props[kid[i]]["head_rank"])
        for u in range(len(uid))
    ]
    return FarmUnits(
        k=len(uid),
        unit_ids=uid,
        unit_area_m2=np.array([f["properties"]["acres"] * kl.ACRE_M2 for f in units]),
        unit_of_patch=unit_share.argmax(1),
        killa_ids=kid,
        killa_area_m2=np.array([props[i]["acres"] * kl.ACRE_M2 for i in kid]),
        killa_unit=killa_unit,
        killa_order=order,
        killa_labels=[props[i]["label"] for i in kid],
        weights=w,
    )
