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


def on_outlines(f) -> bool:
    """A farm placed on real field outlines (evenfield.farms.fields), not a window on the crop map."""
    return "Fields of The World" in (f.note or "")


def test_catalogue_seeds_the_pilot_and_the_demonstration_farms() -> None:
    cat = Catalogue()
    assert PILOT_ID in cat.farms
    farms = demo_farms()
    windows = [f for f in farms if not on_outlines(f)]
    assert len({(f.district, f.crop) for f in windows}) == len(windows)  # one window farm per district and crop
    for f in windows:
        assert f.source["kind"] == "site"
        assert 15.0 <= f.acres <= 55.0
    # the field-outline farms (QA of 25 Dec 2026): small farms included, some outside the data sites
    for f in [f for f in farms if on_outlines(f)]:
        assert 2.0 <= f.acres <= 40.0
        assert f.source["kind"] in ("site", "field")


def test_a_farm_inside_a_site_reads_that_site() -> None:
    for f in demo_farms():
        s = site_for(f.boundary)
        if f.source["kind"] == "field":  # outside the 30 data sites: its own downloaded record
            assert s is None
            continue
        assert s is not None and s["site_id"] == f.source["site_id"]
    far = {
        "type": "Polygon",
        "coordinates": [[[70.0, 25.0], [70.003, 25.0], [70.003, 25.003], [70.0, 25.003], [70.0, 25.0]]],
    }
    assert site_for(far) is None  # outside every site: its data would be downloaded


def test_each_site_is_read_in_its_cube_s_own_zone() -> None:
    """The sites file records each district's UTM zone; VIHA-02, west of 72° E, was built in zone 42, so a farm there
    landed about 580 km east until the zone came from the site's own centre (docs/crops/DECISIONS.md C09)."""
    import h5py
    from shapely.geometry import Point

    from evenfield.core.projection import reproject
    from evenfield.farms.catalogue import sites

    checked = 0
    for s in sites():
        nc = PROJECT_ROOT / "data" / "phase2" / "sites" / f"{s['site_id']}.nc"
        if not nc.exists():
            continue
        with h5py.File(nc, "r") as f:
            x, y = f["optical"]["x"][:], f["optical"]["y"][:]
        c = reproject(Point(s["lon"], s["lat"]), 4326, int(s["utm_epsg"]))
        assert x.min() <= c.x <= x.max() and y.min() <= c.y <= y.max(), s["site_id"]
        checked += 1
    if not checked:
        pytest.skip("no local site cubes")
    assert next(s for s in sites() if s["site_id"] == "VIHA-02")["utm_epsg"] == 32642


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


def test_crop_profiles_set_their_own_planner_numbers() -> None:
    """configs/crops.yaml (docs/crops/DECISIONS.md C03, C04): wheat overrides nothing, so its results do not move;
    cotton and maize set their own Ky, yield, price, calendar and p, each with a range, rationale and source."""
    from evenfield.decision.plan_inputs import p_range
    from evenfield.farms.crops import profile, profiles
    from evenfield.registry import Assumptions

    a = Assumptions()
    assert set(profiles()) == {"wheat", "cotton", "maize", "rice"}
    assert profile("wheat").assumption_overrides("Punjab") == {}
    assert p_range(a) == (0.5, 0.6)
    for name in ("cotton", "maize", "rice"):
        p = profile(name)
        assert p.start < p.peak_window[0] < p.peak_window[1] <= p.end
        for province in ("Punjab", "Sindh"):
            over, notes = p.assumption_overrides(province), p.assumption_notes(province)
            assert set(over) <= set(a.items_) and set(notes) == set(over)
            for k, n in notes.items():
                assert n["source"] and n["rationale"], k
                if n["range"] is not None:
                    assert n["range"][0] <= over[k] <= n["range"][1], k
    cotton = profile("cotton")
    yields = {pr: cotton.assumption_overrides(pr)["expected_yield_maunds_per_acre"] for pr in ("Punjab", "Sindh")}
    assert yields["Sindh"] > yields["Punjab"]
    assert p_range(a.with_overrides(**cotton.assumption_overrides("Punjab"))) == (0.6, 0.7)  # FAO-56: cotton 0.65


def test_cotton_and_autumn_maize_have_their_own_ndvi_shapes() -> None:
    """Cotton is young in May and green in early July; autumn maize is bare in July and harvested by late November
    (docs/crops/DECISIONS.md C05), on synthetic clear-sky NDVI over Kharif 2025."""
    import numpy as np
    import pandas as pd

    from evenfield.farms.crops import crop_like

    dates = pd.date_range("2025-04-01", "2025-11-30", freq="5D")
    doy = (dates - pd.Timestamp("2025-04-01")).days.to_numpy(float)
    cotton = 0.15 + 0.67 * np.exp(-(((doy - 183) / 80) ** 2))  # peak about 1 October
    maize = 0.12 + 0.73 * np.exp(-(((doy - 168) / 30) ** 2))  # sown late July, peak mid-September
    cloudy = cotton.copy()
    cloudy[(dates.month == 7)] = np.nan  # no clear scene in July: not confirmed
    nd = np.stack([cotton, maize, cloudy], axis=1)
    assert crop_like("cotton", dates, nd).tolist() == [True, False, False]
    assert crop_like("maize", dates, nd).tolist() == [False, True, False]


def test_placing_one_crop_keeps_the_other_crops_farms(tmp_path, monkeypatch) -> None:
    from evenfield.farms import demo

    def feat(fid: str, crop: str | None = None) -> dict:
        return {
            "type": "Feature",
            "geometry": None,
            "properties": {"id": fid, "site_id": "S"} | ({"crop": crop} if crop else {}),
        }

    path = tmp_path / "demo_farms.geojson"
    path.write_text(
        json.dumps({"type": "FeatureCollection", "features": [feat("a-demo"), feat("a-cotton-demo", "cotton")]})
    )
    monkeypatch.setattr(demo, "DEMO_FARMS", path)
    monkeypatch.setattr(demo, "place_crop", lambda crop, taken: [feat(f"b-{crop}-demo", crop)])
    assert demo.main(["--crop", "cotton"]) == 0
    ids = [f["properties"]["id"] for f in json.loads(path.read_text())["features"]]
    assert ids == ["a-demo", "b-cotton-demo"]  # the wheat farm kept, the cotton farms replaced


def test_a_farm_added_in_live_mode_keeps_its_crop() -> None:
    from pydantic import ValidationError

    from evenfield.api.farms_api import FarmIn

    g = {"type": "Polygon", "coordinates": [[[73.0, 31.0], [73.003, 31.0], [73.003, 31.003], [73.0, 31.0]]]}
    assert FarmIn(name="x", boundary=g).crop == "wheat"
    assert FarmIn(name="x", boundary=g, crop="cotton").crop == "cotton"
    assert FarmIn(name="x", boundary=g, crop="rice").crop == "rice"
    with pytest.raises(ValidationError):
        FarmIn(name="x", boundary=g, crop="barley")  # no barley profile


def test_every_crop_s_demonstration_farms_look_like_their_crop() -> None:
    import pandas as pd

    from evenfield.farms.context import FarmContext

    farms = [f for f in demo_farms() if f.crop != "wheat"]
    if not farms:
        pytest.skip("no cotton or maize demonstration farms (python -m evenfield.farms demo --crop cotton)")
    for f in farms:
        ctx = FarmContext(f)
        if not ctx.has_data():
            pytest.skip("no local site data")
        ph = ctx.phenology()
        assert ph["crop"] == f.crop and ph["season"] == ctx.crop.season_name
        assert ph["reliable"] and ph["crop_like"] is True
        # a farm placed on the crop map needs most of its patches classed as the crop; a surveyed field rests on the
        # survey and its own NDVI test instead, and the rule-based crop map can disagree on one field (M28)
        if not f.survey:
            assert ph["crop_share"] >= 0.75
        dates = [pd.Timestamp(ph[k]) for k in ("sowing_date", "emergence_date", "peak_date", "maturity_date")]
        # transplanted rice is in the field from its transplanting: sowing and emergence are the same day (C11)
        assert ctx.crop.start <= dates[0] <= dates[1] < dates[2] < dates[3] <= ctx.crop.end
        assert (dates[0] == dates[1]) == (f.crop == "rice")
        a = ctx.assumptions()
        for k, v in ctx.crop.assumption_overrides(f.province).items():
            assert a[k] == v, k


def test_a_crop_farm_document_names_its_crop_and_season() -> None:
    from evenfield.farms.crops import profile

    docs = [(f, sorted((STATIC / f.id).glob("????-??-??.json"))) for f in demo_farms()]
    docs = [(f, files[0]) for f, files in docs if files]
    if not any(f.crop != "wheat" for f, _ in docs):
        pytest.skip("no cotton or maize documents yet (python -m evenfield.farms export)")
    for f, path in docs:
        doc = json.loads(path.read_text(encoding="utf-8"))
        p = profile(f.crop)
        assert doc["farm"]["crop"].lower() == f.crop
        assert doc["farm"]["season"] == doc["season"]["season"] == p.season_name
        rows = {r["name"]: r for r in json.loads((STATIC / f.id / "assumptions.json").read_text(encoding="utf-8"))}
        for k, v in p.assumption_overrides(f.province).items():
            assert rows[k]["value"] == v, k
            assert rows[k]["source"] == p.assumption_notes(f.province)[k]["source"], k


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


def test_a_moved_field_farm_downloads_its_record_again(tmp_path, monkeypatch) -> None:
    """A farm outside the data sites keeps a record downloaded for its boundary's box: when the boundary moves, the
    record is of the wrong place (a replaced surveyed-field farm read 0 patches inside its new boundary), so it goes."""
    from evenfield.farms import context as fc
    from evenfield.farms.catalogue import Farm

    g = {"type": "Polygon", "coordinates": [[[73.0, 31.0], [73.003, 31.0], [73.003, 31.003], [73.0, 31.0]]]}
    farm = Farm(
        id="f", name="f", district="d", province="Punjab", boundary=g, source={"kind": "field", "field_id": "f"}
    )
    monkeypatch.setattr(fc, "FARMS_DIR", tmp_path / "farms")
    monkeypatch.setattr(fc, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(fc, "FIELDS_DIR", tmp_path / "fields")
    monkeypatch.setattr(fc, "PROJECT_ROOT", tmp_path)
    record = tmp_path / "fields" / "f"
    record.mkdir(parents=True)
    (record / "manifest.json").write_text("{}", encoding="utf-8")
    assert not fc.FarmContext(farm).ensure_fresh()  # first sight: the record is the farm's own, kept
    assert record.exists()
    assert not fc.FarmContext(farm).ensure_fresh()  # same boundary: kept
    moved = dict(g, coordinates=[[[73.01, 31.0], [73.013, 31.0], [73.013, 31.003], [73.01, 31.0]]])
    assert fc.FarmContext(Farm(**{**farm.__dict__, "boundary": moved})).ensure_fresh()
    assert not record.exists()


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


def test_outlines_close_into_one_holding() -> None:
    """Two fields 8 m apart (a watercourse) are one holding; a third 60 m away is not (evenfield.farms.fields)."""
    from shapely.geometry import box

    from evenfield.farms.fields import ACRE_M2, holdings

    a, b, far = box(0, 0, 60, 60), box(68, 0, 128, 60), box(190, 0, 250, 60)
    got = holdings([a, b, far], 1.5 * ACRE_M2, 2.5 * ACRE_M2, gap_m=12.0)
    assert got and all(g.geom_type == "Polygon" for g, _ in got)
    assert {tuple(m) for _, m in got} == {(0, 1)}  # a and b together; the far field alone is too small
    g = got[0][0]
    assert g.area >= a.area + b.area  # the gap between them is closed


def test_a_farm_outside_the_ten_districts_is_flagged() -> None:
    from evenfield.farms.export import outside_tested_districts

    assert not outside_tested_districts("Sheikhupura") and not outside_tested_districts("Sheikhpura")
    assert not outside_tested_districts("Qambar Shahdadkot")
    for d in ("Dera Ismail Khan", "Nasirabad", "Chakwal"):
        assert outside_tested_districts(d)


def test_season_water_as_a_depth() -> None:
    from evenfield.decision.season_summary import ACRE_M2, with_depth

    tot = {"B2": {"water_m3": {"value": 40468.564224, "registry_key": "season.B2.water_m3", "unit": "m3"}}, "B0": {}}
    with_depth(tot, 10 * ACRE_M2)  # 40,469 m3 over 10 acres is 1,000 mm
    assert tot["B2"]["water_mm"]["value"] == 1000.0 and tot["B2"]["water_mm"]["registry_key"] is None
    assert "water_mm" not in tot["B0"]


def test_the_field_outline_farms_sit_on_their_outlines() -> None:
    """Each field-outline farm's boundary covers the FTW outlines it was built from (but for 1 m of simplification),
    and adds little beyond the gaps it closes."""
    from shapely.geometry import shape
    from shapely.ops import unary_union

    from evenfield.farms.catalogue import DEMO_FARMS
    from evenfield.farms.fields import FTW_FIELDS

    feats = [
        f
        for f in json.loads(DEMO_FARMS.read_text(encoding="utf-8"))["features"]
        if "outline" in f["properties"] and "survey" not in f["properties"]  # surveyed farms: the next test
    ]
    if not feats:
        pytest.skip("no field-outline farms (python -m evenfield.farms demo --fields)")
    outlines = {
        f["properties"]["ftw_id"]: shape(f["geometry"])
        for f in json.loads(FTW_FIELDS.read_text(encoding="utf-8"))["features"]
    }
    for f in feats:
        farm = shape(f["geometry"])
        parts = unary_union([outlines[i] for i in f["properties"]["outline"]["ftw_ids"]])
        # every outline is inside the farm, but for the corners the 1 m simplification trims
        assert parts.difference(farm).area <= 0.02 * parts.area
        assert farm.area <= parts.area * 1.35  # the closed gaps add little


def test_the_surveyed_field_farms_start_from_the_surveyed_field() -> None:
    """Each surveyed-field farm (M28) covers the outlines it was grown from, the survey's point lies in it or within
    20 m, its crop is the one the survey recorded, it is inside the ten tested districts, and its note names the survey
    and the outline model."""
    from shapely.geometry import Point, shape
    from shapely.ops import unary_union

    from evenfield.core.projection import reproject
    from evenfield.farms.catalogue import DEMO_FARMS
    from evenfield.farms.export import outside_tested_districts
    from evenfield.farms.surveyed import SPECS, SURVEY_FIELDS

    feats = [f for f in json.loads(DEMO_FARMS.read_text(encoding="utf-8"))["features"] if "survey" in f["properties"]]
    if not feats:
        pytest.skip("no surveyed-field farms (python -m evenfield.farms demo --survey)")
    fields = {
        f["properties"]["field_id"]: shape(f["geometry"])
        for f in json.loads(SURVEY_FIELDS.read_text(encoding="utf-8"))["features"]
        if f["properties"]["role"] == "field"
    }
    crop_of = {"Wheat": "wheat", "Cotton": "cotton", "Rice": "rice", "Maize (Corn)": "maize"}
    ids = {s.id for s in SPECS}
    for f in feats:
        p = f["properties"]
        s = p["survey"]
        assert p["id"] in ids
        assert crop_of[s["crop"]] == p["crop"]
        assert not outside_tested_districts(p["district"])
        assert "Crop Reporting Service" in p["note"] and "Fields of The World" in p["note"]
        farm = shape(f["geometry"])
        lon, lat = s["point"]
        epsg = 32600 + int((lon + 180) // 6) + 1
        farm_m = reproject(farm, 4326, epsg)
        assert farm_m.distance(reproject(Point(lon, lat), 4326, epsg)) <= 21.0
        assert 3.0 * 4046.86 <= farm_m.area <= 15.5 * 4046.86
        parts = unary_union([fields[i] for i in p["outline"]["ftw_ids"]])
        assert parts.difference(farm).area <= 0.02 * parts.area
        assert farm.area <= parts.area * 1.35


def test_only_the_surveyed_farms_carry_a_survey_record() -> None:
    """The farm list marks a farm "surveyed field" from its survey record: every other farm has none (null), not an
    empty record, which the dashboard would read as one (it once labelled all 39 demonstration farms surveyed)."""
    index = STATIC / "index.json"
    if not index.exists():
        pytest.skip("no static farm list (python -m evenfield.farms export)")
    farms = json.loads(index.read_text(encoding="utf-8"))["farms"]
    surveyed = [f for f in farms if f.get("survey")]
    assert all(f["id"].endswith("-survey-demo") and f["survey"]["season"] for f in surveyed)
    assert all(f.get("survey") is None for f in farms if not f["id"].endswith("-survey-demo"))
