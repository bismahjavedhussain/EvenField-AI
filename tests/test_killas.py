"""Killa grid and irrigation units (v2, WP4)."""

from __future__ import annotations

import json

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon, box, shape

from evenfield.core.config import PROJECT_ROOT
from evenfield.decision import killas as kl

AOI = PROJECT_ROOT / "configs" / "aoi"


def synthetic_farm(angle: float = 35.0) -> Polygon:
    """Two murabbas (1,100 x 1,980 ft) rotated like the pilot, with a 2 x 2 killa parcel excluded."""
    outer = box(0, 0, 335.28, 603.50)
    hole = box(120, 250, 254, 371)
    farm = Polygon(outer.exterior.coords, [hole.exterior.coords])
    return affinity.rotate(farm, angle, origin=(0, 0))


def test_grid_conserves_area_and_merges_slivers() -> None:
    farm = synthetic_farm()
    grid = kl.killa_grid(farm)
    assert abs(sum(k.area_m2 for k in grid) - farm.area) < 1.0
    assert all(k.acres >= 0.1 for k in grid)
    full = [k for k in grid if k.acres > 0.95 * k.full_area_m2 / kl.ACRE_M2]
    assert abs(np.mean([k.full_area_m2 for k in full]) / kl.ACRE_M2 - 1.0) < 0.01  # one-acre killas
    assert len({k.id for k in grid}) == len(grid)
    assert [k.head_rank for k in grid] == list(range(len(grid)))


def test_a_square_farm_takes_its_north_west_corner_as_the_inlet() -> None:
    """Two corners of an axis-aligned farm tie for north; rounding must not decide which is the inlet (M24)."""
    for eps in (1e-9, -1e-9, 0.0):  # the north-east corner a hair above, below, or level with the north-west one
        farm = Polygon([(0.0, 0.0), (320.0, 0.0), (320.0, 320.0 + eps), (0.0, 320.0)])
        o, _, _ = kl.grid_frame(farm, "north")
        assert tuple(np.round(o, 6)) == (0.0, 320.0)
        o, _, _ = kl.grid_frame(farm, "east")
        assert tuple(np.round(o, 3)) == (320.0, 320.0)
    tilted = affinity.rotate(box(0, 0, 320, 160), 20, origin=(0, 0))  # one clear northern corner: unchanged
    c = np.asarray(tilted.minimum_rotated_rectangle.exterior.coords)[:4]
    o, _, _ = kl.grid_frame(tilted, "north")
    assert np.allclose(o, c[np.argmax(c[:, 1])])


def test_units_contiguous_balanced_and_cover_every_killa() -> None:
    farm = synthetic_farm()
    grid = kl.killa_grid(farm)
    adj = kl.rook_adjacency(grid)
    rng = np.random.default_rng(1)
    feats = rng.normal(size=(len(grid), 3))
    areas = np.array([k.area_m2 for k in grid])
    for k in (2, 3, 4):
        lab = kl.relabel_head_to_tail(
            kl.balance_units(kl.irrigation_units(grid, feats, k, adj), areas, feats, adj), grid
        )
        assert set(lab.tolist()) == set(range(k))
        assert kl.is_contiguous(lab, adj)
        unit_area = np.array([areas[lab == u].sum() for u in range(k)])
        assert np.all(np.abs(unit_area / unit_area.mean() - 1.0) <= 0.25 + 1e-9)
        assert lab[int(np.argmin([g.head_rank for g in grid]))] == 0  # U1 starts at the inlet


def test_patch_weights_sum_to_one_inside_the_field() -> None:
    farm = synthetic_farm()
    grid = kl.killa_grid(farm)
    xmin, ymin, xmax, ymax = farm.bounds
    patches = [box(x, y, x + 40, y + 40) for x in np.arange(xmin, xmax, 40) for y in np.arange(ymin, ymax, 40)]
    w = kl.patch_killa_weights(patches, grid, farm)
    inside = np.array([p.intersection(farm).area > 0 for p in patches])
    np.testing.assert_allclose(w[inside].sum(1), 1.0, atol=1e-9)
    assert np.all(w[~inside] == 0)


def test_committed_pilot_units() -> None:
    killas = json.loads((AOI / "pilot_killas.geojson").read_text(encoding="utf-8"))["features"]
    field = json.loads((PROJECT_ROOT / "configs" / "aoi" / "punjab_pilot_farm.geojson").read_text(encoding="utf-8"))[
        "features"
    ][0]
    assert abs(sum(k["properties"]["acres"] for k in killas) - 44.39) < 0.05
    ids = {k["properties"]["killa_id"] for k in killas}
    for k in (1, 2, 3, 4):
        units = json.loads((AOI / f"pilot_units_k{k}.geojson").read_text(encoding="utf-8"))["features"]
        assert len(units) == k
        members = [kid for u in units for kid in u["properties"]["killas"]]
        assert sorted(members) == sorted(ids)  # every killa in exactly one unit
        for u in units:
            assert shape(u["geometry"]).geom_type == "Polygon"
            assert shape(u["geometry"]).within(shape(field["geometry"]).buffer(1e-4))
