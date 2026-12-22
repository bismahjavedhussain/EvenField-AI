"""Farms (docs/farms): the catalogue, a farm's patches on its site grid, its phenology and units, and the farm
documents' agreement with the farm registry. Tests that need the local site data skip without it."""

from __future__ import annotations

import json
import math

import pytest

from evenfield.api.schemas import SnapshotV2
from evenfield.core.config import PROJECT_ROOT
from evenfield.farms.catalogue import PILOT_ID, Catalogue, new_farm_id, site_for

STATIC = PROJECT_ROOT / "frontend" / "public" / "farms"


def demo_farms():
    farms = [f for f in Catalogue().list() if f.kind == "demo"]
    if not farms:
        pytest.skip("no demonstration farms (python -m evenfield.farms demo)")
    return farms


def test_catalogue_seeds_the_pilot_and_the_demonstration_farms() -> None:
    cat = Catalogue()
    assert PILOT_ID in cat.farms
    farms = demo_farms()
    assert len({f.district for f in farms}) == len(farms)  # one per district
    for f in farms:
        assert f.source["kind"] == "site"
        assert 20.0 <= f.acres <= 55.0


def test_a_farm_inside_a_site_reads_that_site() -> None:
    for f in demo_farms():
        s = site_for(f.boundary)
        assert s is not None and s["site_id"] == f.source["site_id"]
    far = {
        "type": "Polygon",
        "coordinates": [[[70.0, 25.0], [70.003, 25.0], [70.003, 25.003], [70.0, 25.003], [70.0, 25.0]]],
    }
    assert site_for(far) is None  # outside every site: its data would be downloaded


def test_farm_ids_are_stable_and_readable() -> None:
    g = {"type": "Polygon", "coordinates": [[[73.0, 31.0], [73.003, 31.0], [73.003, 31.003], [73.0, 31.0]]]}
    assert new_farm_id("My Farm 2", g) == new_farm_id("My Farm 2", g)
    assert new_farm_id("My Farm 2", g).startswith("my-farm-2-")


def test_wheat_has_a_february_canopy_and_no_april_regreening() -> None:
    """Wheat against potato then spring maize (docs/farms/DECISIONS.md, M14), on synthetic clear-sky NDVI."""
    import numpy as np
    import pandas as pd

    from evenfield.farms.context import is_wheat_like, wheat_shape

    dates = pd.date_range("2025-11-01", "2026-04-15", freq="5D")
    doy = (dates - pd.Timestamp("2025-11-01")).days.to_numpy(float)
    wheat = 0.2 + 0.65 * np.exp(-(((doy - 115) / 40) ** 2))  # peak late February, senescing through April
    potato = 0.2 + 0.6 * np.exp(-(((doy - 70) / 25) ** 2)) + np.where(doy > 150, (doy - 150) * 0.03, 0.0)
    cloudy = wheat.copy()
    cloudy[(dates.month == 2)] = np.nan  # no clear scene in February: not confirmed
    nd = np.stack([wheat, potato, cloudy], axis=1)
    feb, regreen = wheat_shape(dates, nd)
    assert is_wheat_like(feb, regreen).tolist() == [True, False, False]
    assert regreen[1] > 0.2 >= regreen[0]
    assert np.isnan(feb[2])


def test_a_moved_boundary_sets_earlier_results_aside(tmp_path, monkeypatch) -> None:
    from evenfield.farms import context as fc
    from evenfield.farms.catalogue import Farm

    g = {"type": "Polygon", "coordinates": [[[73.0, 31.0], [73.003, 31.0], [73.003, 31.003], [73.0, 31.0]]]}
    farm = Farm(id="t", name="t", district="d", province="Punjab", boundary=g, source={"kind": "site", "site_id": "X"})
    monkeypatch.setattr(fc, "FARMS_DIR", tmp_path / "farms")
    monkeypatch.setattr(fc, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(fc, "PROJECT_ROOT", tmp_path)
    ctx = fc.FarmContext(farm)
    assert not ctx.ensure_fresh()  # first sight: nothing to clear
    (ctx.root / "phenology.json").write_text("{}", encoding="utf-8")
    ctx.registry_path.parent.mkdir(parents=True)
    ctx.registry_path.write_text("{}\n", encoding="utf-8")
    assert not fc.FarmContext(farm).ensure_fresh()  # same boundary: kept
    assert (ctx.root / "phenology.json").exists()
    moved = dict(g, coordinates=[[[73.01, 31.0], [73.013, 31.0], [73.013, 31.003], [73.01, 31.0]]])
    ctx2 = fc.FarmContext(Farm(**{**farm.__dict__, "boundary": moved}))
    assert ctx2.ensure_fresh()
    assert not (ctx2.root / "phenology.json").exists()
    assert not ctx2.registry_path.exists()
    assert len(list(ctx2.registry_path.parent.glob("registry.before-*.jsonl"))) == 1


def test_a_demonstration_farm_has_its_patches_season_and_units() -> None:
    from evenfield.decision import killas as kl
    from evenfield.farms.context import FarmContext

    farm = next((f for f in demo_farms() if f.id == "hafizabad-demo"), None)
    if farm is None:
        pytest.skip("no Hafizabad demonstration farm")
    ctx = FarmContext(farm)
    if not ctx.has_data():
        pytest.skip("no local site data")
    assert ctx.static.n_patch == 64  # an 8 x 8 patch murabba
    ph = ctx.phenology()
    assert ph["reliable"]
    assert ph["sowing_date"] < ph["emergence_date"] < ph["peak_date"] < ph["maturity_date"]
    fu = ctx.units()
    assert fu.n_units == ctx.units_k()
    assert set(fu.unit_of_patch) == set(range(fu.n_units))  # every unit has patches
    assert math.isclose(fu.unit_area_m2.sum() / kl.ACRE_M2, farm.acres, rel_tol=0.02)


def keyed(node):
    if isinstance(node, dict):
        if node.get("registry_key") and "value" in node:
            yield node["value"], node["registry_key"]
        for v in node.values():
            yield from keyed(v)
    elif isinstance(node, list):
        for v in node:
            yield from keyed(v)


def same(a, b) -> bool:
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
    return a == b


def test_every_farm_document_matches_its_registry() -> None:
    from evenfield.farms.context import FarmContext
    from evenfield.farms.export import FarmKeys

    docs = sorted(p for p in STATIC.glob("*/????-??-??.json")) if STATIC.exists() else []
    if not docs:
        pytest.skip("no exported farm documents (python -m evenfield.farms export)")
    cat = Catalogue()
    for path in docs:
        snap = json.loads(path.read_text(encoding="utf-8"))
        SnapshotV2.model_validate(snap)
        latest = FarmKeys(FarmContext(cat.get(path.parent.name))).latest
        found = list(keyed(snap))
        assert len(found) > 100
        bad = [(k, v) for v, k in found if k not in latest or not same(v, latest[k].value)]
        assert not bad, f"{path.parent.name}/{path.name}: {len(bad)} values differ from the registry, e.g. {bad[:3]}"
        # a farm document never takes a season, week or derived number from the pilot's registry
        assert all(k.startswith(("v1.", "uq.", "season.", "week.", "derived.")) for _, k in found)


def test_the_static_farm_list_points_at_existing_documents() -> None:
    idx = STATIC / "index.json"
    if not idx.exists():
        pytest.skip("no static farm list")
    data = json.loads(idx.read_text(encoding="utf-8"))
    for f in data["farms"]:
        assert f["status"] == "ready" and f["dates"]
        if f["kind"] != "pilot":
            for d in f["dates"]:
                assert (PROJECT_ROOT / "frontend" / "public" / f["snapshot"].replace("{date}", d)).exists()


def test_the_coverage_results_table_is_current() -> None:
    """docs/farms/COVERAGE.md's results table matches the farm registries (python -m evenfield.farms report)."""
    from evenfield.farms.report import rows, write

    if not [r for r in rows() if r["id"] != PILOT_ID]:
        pytest.skip("no farm has a finished season replay")
    assert write(check=True), "run: python -m evenfield.farms report"


def test_a_run_from_the_browser_leaves_the_demo_build_alone(monkeypatch) -> None:
    """A farm run through the API is served from its registry; the static export (frontend/public/farms and its
    index.json) stays the demo build's, so a farm added in live mode never lands in the shipped demo."""
    import evenfield.farms.pipeline as pipeline
    from evenfield.api import farms_api

    seen: dict = {}
    monkeypatch.setattr(pipeline, "run_farms", lambda *args, **kwargs: seen.update(kwargs))
    job = farms_api.FarmJob(job_id="j", farm_id="any-farm-000000", dates=["2026-03-10"])
    farms_api._run(job, season=True)
    assert job.status == "done" and seen.get("export") is False


def test_only_a_farm_added_in_live_mode_can_be_removed(tmp_path, monkeypatch) -> None:
    """Removing a farm takes it out of the catalogue with its local data and results; the pilot and the demonstration
    farms cannot be removed, since their results are part of the repository."""
    from evenfield.farms import catalogue as cat

    monkeypatch.setattr(cat, "FARMS_DIR", tmp_path / "farms")
    monkeypatch.setattr(cat, "RESULTS_DIR", tmp_path / "results")
    c = cat.Catalogue(tmp_path / "catalogue.json")
    g = {"type": "Polygon", "coordinates": [[[73.0, 31.0], [73.003, 31.0], [73.003, 31.003], [73.0, 31.0]]]}
    farm = c.add(
        cat.Farm(id="mine-000000", name="Mine", district="d", province="Punjab", boundary=g, source={}, kind="user")
    )
    for folder in (tmp_path / "farms" / farm.id, tmp_path / "results" / farm.id):
        folder.mkdir(parents=True)
        (folder / "registry.jsonl").write_text("{}\n", encoding="utf-8")
    c.remove(farm.id)
    assert farm.id not in cat.Catalogue(tmp_path / "catalogue.json").farms
    assert not (tmp_path / "farms" / farm.id).exists() and not (tmp_path / "results" / farm.id).exists()
    with pytest.raises(PermissionError):
        c.remove(PILOT_ID)
    with pytest.raises(KeyError):
        c.remove("no-such-farm")
