"""Offline tests for Phase 4: prescription engine, advisories, cards, heatmaps, schemas, WhatsApp and the API."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import xml.dom.minidom
from pathlib import Path

import numpy as np
import pytest
from affine import Affine
from fastapi.testclient import TestClient
from PIL import Image, features
from shapely.geometry import box, mapping, shape

from evenfield.api.heatmap import DEPLETION_SCHEME, raster_to_geojson
from evenfield.api.main import create_app
from evenfield.api.schemas import FieldIn, PrescriptionRequest, validate_field_geojson
from evenfield.api.service import FieldService, pump_profile
from evenfield.api.whatsapp import (
    WhatsAppClient,
    WhatsAppSettings,
    buttons_payload,
    parse_incoming,
    verify_signature,
    verify_subscription,
)
from evenfield.core.geometry import FieldAOI
from evenfield.core.projection import reproject
from evenfield.engine.advisory import advisory_ssml, advisory_text
from evenfield.engine.cards import render_card
from evenfield.engine.field_forecast import FieldForecast
from evenfield.engine.prescription_engine import (
    ACRE_M2,
    CUSEC_LPS,
    EmissionFactors,
    Policy,
    Prices,
    PumpProfile,
    ZoneForecast,
    diesel_l_per_h_for_hp,
    energy_for_volume,
    exceedance_probability,
    prescribe_field,
)

ROOT = Path(__file__).resolve().parents[1]
PILOT = json.loads((ROOT / "configs" / "aoi" / "punjab_pilot_farm.geojson").read_text(encoding="utf-8"))
DATES = [f"2026-03-{d:02d}" for d in range(11, 18)]


def zone(
    zid: str,
    label: str,
    acres: float,
    dr0: float,
    rate: float,
    taw: float = 135.0,
    raw: float = 74.0,
    ssm: float | None = None,
) -> ZoneForecast:
    med = dr0 + rate * np.arange(1, 8)
    q = np.stack([med + d * np.sqrt(np.arange(1, 8)) for d in (-12, -8, -4, 0, 4, 8, 12)], 1)
    return ZoneForecast(
        zid,
        label,
        acres,
        taw,
        raw,
        dr0,
        np.clip(q, 0, taw),
        ssm_median=None if ssm is None else np.full(7, ssm),
        lead_dates=DATES,
    )


# ----------------------------------------------------------------------------------- engine maths
def test_exceedance_probability_reads_the_quantile_function():
    q = np.array([10, 20, 30, 40, 50, 60, 70], float)  # at taus 0.05 .. 0.95
    assert exceedance_probability(q, 40) == pytest.approx(0.5)
    assert exceedance_probability(q, 5) == pytest.approx(0.95)
    assert exceedance_probability(q, 99) == pytest.approx(0.05)
    assert exceedance_probability(q, 45) == pytest.approx(1 - 0.625)


def test_pump_physics_and_units():
    p = PumpProfile(energy="grid", discharge_lps=CUSEC_LPS, lift_m=12.0)
    assert p.m3_per_h() == pytest.approx(101.94, rel=1e-3)  # 1 cusec-hour ~ 1 acre-inch (102.8 m3)
    assert p.water_power_kw() == pytest.approx(9.80665 * 0.0283168 * 12.0, rel=1e-4)
    e = energy_for_volume(p.m3_per_h(), p, Prices(), EmissionFactors())
    assert e["pump_hours"] == pytest.approx(1.0)
    assert e["energy_kwh"] == pytest.approx(p.water_power_kw() / 0.35, rel=1e-6)
    assert e["cost_pkr"] == pytest.approx(e["energy_kwh"] * 28.90, rel=1e-6)
    assert diesel_l_per_h_for_hp(12) == pytest.approx(1.6) and diesel_l_per_h_for_hp(16) == pytest.approx(2.1)


def test_prescription_targets_only_the_dry_zone_and_counts_whole_field_baseline():
    zones = [zone("Z1", "A", 12.82, 66.0, 4.6), zone("Z2", "B", 21.65, 44.0, 4.2), zone("Z3", "C", 9.93, 18.0, 3.9)]
    plan = prescribe_field("pilot", "2026-03-10", zones, PumpProfile(energy="diesel"))
    a = next(z for z in plan.zones if z.zone_id == "Z1")
    assert a.irrigate and a.irrigate_by_lead == 2 and a.deficit_mm == pytest.approx(75.2, abs=0.05)
    # a full refill needs 75.2 / 0.60 = 125 mm gross; one flood is capped at the recommended 75 mm (45 mm net)
    assert a.gross_mm == pytest.approx(75.0) and a.net_mm == pytest.approx(45.0)
    assert a.litres_per_acre == pytest.approx(round(75 * ACRE_M2, -1))
    assert any("refills 45 of the 75 mm deficit" in n for n in a.notes)
    assert sum(z.irrigate for z in plan.zones) == 1
    whole_field = 75.0 / 1000 * 44.4 * ACRE_M2
    assert plan.totals["baseline_volume_m3"] == pytest.approx(whole_field, rel=1e-3)
    assert plan.totals["saved_m3"] == pytest.approx(whole_field - a.volume_m3, rel=1e-3)


def test_uncapped_policy_refills_to_field_capacity_through_the_application_efficiency():
    z = zone("Z1", "A", 12.82, 66.0, 4.6)
    a = prescribe_field("pilot", "2026-03-10", [z], policy=Policy(max_gross_mm=200.0)).zones[0]
    assert a.gross_mm == pytest.approx(125.0)  # 75.2 mm deficit / 0.60, in 5 mm steps
    # the stored depth never exceeds the deficit and falls short of it by less than one 5 mm gross step
    assert a.net_mm <= a.deficit_mm < a.net_mm + 0.60 * 5.0
    assert a.saved_m3 < 0 and any("deeper than the usual 75 mm" in n for n in a.notes)


def test_reported_figures_multiply_out_exactly():
    zones = [
        zone("Z1", "A", 12.8234, 70.0, 5.1),
        zone("Z2", "B", 21.6511, 52.0, 4.4),
        zone("Z3", "C", 9.9277, 20.0, 1.0),
    ]
    for energy in ("diesel", "grid"):
        plan = prescribe_field("pilot", "2026-03-10", zones, PumpProfile(energy=energy))
        m3h, prices = plan.assumptions["pump"]["m3_per_h"], plan.prices
        for z in plan.zones:
            assert z.litres_per_acre == pytest.approx(round(z.gross_mm * ACRE_M2, -1))
            assert z.volume_m3 == pytest.approx(round(z.gross_mm / 1000 * z.area_acres * ACRE_M2, 1))
            assert z.pump_hours == pytest.approx(z.volume_m3 / m3h, abs=0.006)
            assert z.saved_m3 == pytest.approx(z.baseline_volume_m3 - z.volume_m3, abs=1e-6)
            if energy == "diesel":
                assert z.energy_cost_pkr == round(z.fuel_l * prices["diesel_pkr_per_l"])
            else:
                assert z.energy_cost_pkr == round(z.energy_kwh * prices["grid_pkr_per_kwh"])


def test_pumping_capacity_flags_a_plan_one_well_cannot_deliver_in_time():
    big = [zone("Z1", "A", 30.0, 80.0, 5.0), zone("Z2", "B", 25.0, 90.0, 5.0)]  # both due on day 1
    plan = prescribe_field("f", "2026-03-10", big, PumpProfile(energy="diesel"))
    assert [z.label for z in plan.zones] == ["B", "A"]  # equal urgency: the deeper deficit goes first
    assert not plan.capacity["feasible"] and plan.capacity["start_with"] == "B"
    assert plan.capacity["pump_hours"] > plan.capacity["hours_available"] == 24.0
    assert "start today with zone B" in advisory_text(plan, "en")
    small = prescribe_field("f", "2026-03-10", [zone("Z1", "A", 2.0, 80.0, 5.0)])
    assert small.capacity["feasible"] and "start today" not in advisory_text(small, "en")


def test_guardrails_waterlogging_canal_and_solar():
    wet = zone("Z1", "A", 5.0, 10.0, 12.0, ssm=0.9)  # wet now, stress later in the week
    assert not prescribe_field("f", "2026-03-10", [wet]).zones[0].irrigate
    dry = zone("Z1", "A", 5.0, 70.0, 5.0)
    canal = prescribe_field("f", "2026-03-10", [dry], canal_turn_lead=1).zones[0]
    assert canal.source == "canal" and canal.pump_hours == 0 and canal.energy_cost_pkr == 0
    solar = prescribe_field("f", "2026-03-10", [dry], PumpProfile(energy="solar"))
    assert solar.zones[0].energy_cost_pkr == 0 and any("solar" in n for n in solar.zones[0].notes)


# ----------------------------------------------------------------------------------- advisories and cards
def test_advisory_text_and_ssml_in_both_languages():
    plan = prescribe_field(
        "Jaranwala", "2026-03-10", [zone("Z1", "A", 12.8, 66.0, 4.6), zone("Z2", "B", 21.6, 20.0, 3.0)]
    )
    en, ur = advisory_text(plan, "en"), advisory_text(plan, "ur")
    assert "irrigate by Thursday 12" in en and "75 mm" in en and "no irrigation needed" in en
    assert "The deficit is 75 mm: the rest follows on a later turn" in en and "باقی پانی اگلی باری پر" in ur
    assert "پانی دیں" in ur and "ملی میٹر" in ur and "جمعرات" in ur
    doc = xml.dom.minidom.parseString(advisory_ssml(plan, "ur"))
    assert doc.documentElement.getAttribute("xml:lang") == "ur-PK"


def test_card_renders_urdu_with_complex_layout():
    assert features.check("raqm"), "Pillow must be built with libraqm for Urdu shaping"
    aoi = FieldAOI.from_geojson(PILOT)
    g = aoi.geometry
    x0, y0, x1, y1 = g.bounds
    halves = [g.intersection(box(x0, y0, (x0 + x1) / 2, y1)), g.intersection(box((x0 + x1) / 2, y0, x1, y1))]
    zones_fc = {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "geometry": mapping(h), "properties": {"zone_id": f"Z{i + 1}"}}
            for i, h in enumerate(halves)
        ],
    }
    plan = prescribe_field(
        "Jaranwala", "2026-03-10", [zone("Z1", "A", 22.0, 66.0, 4.6), zone("Z2", "B", 22.4, 20.0, 3.0)]
    )
    import io

    for lang in ("ur", "en"):
        img = Image.open(io.BytesIO(render_card(plan, zones_fc, lang)))
        assert img.size == (1080, 1350)


# ----------------------------------------------------------------------------------- heatmap and schemas
def test_raster_to_geojson_polygonises_and_clips():
    vals = np.full((10, 10), 0.3)
    vals[:, 5:] = 1.1  # right half stressed
    tr = Affine(40, 0, 343000, 0, -40, 3445000)
    field_utm = box(343000, 3444600, 343400, 3445000)
    hm = raster_to_geojson(vals, tr, 32643, DEPLETION_SCHEME, field_geom_utm=field_utm)
    assert hm.n_polygons == 2 and set(hm.classes_present) == {"comfortable", "stressed"}
    areas = sorted(f["properties"]["area_acres"] for f in hm.geojson["features"])
    assert areas[0] == pytest.approx(areas[1], rel=1e-6)
    lon, lat = hm.geojson["features"][0]["geometry"]["coordinates"][0][0]
    assert 72 < lon < 74 and 30 < lat < 32  # reprojected to WGS84


def test_geojson_validation_rejects_bad_boundaries():
    good = validate_field_geojson(PILOT)
    assert good.area > 0
    with pytest.raises(ValueError, match="closed"):
        validate_field_geojson(
            {"type": "Polygon", "coordinates": [[[73, 31], [73.01, 31], [73.01, 31.01], [73, 31.01]]]}
        )
    with pytest.raises(ValueError, match="outside"):
        validate_field_geojson(mapping(box(10, 10, 10.01, 10.01)))
    with pytest.raises(ValueError, match="exactly one"):
        validate_field_geojson({"type": "FeatureCollection", "features": []})


def test_pump_profile_estimates_discharge_from_power():
    req = PrescriptionRequest(pump={"energy": "diesel", "engine_hp": 15, "lift_m": 15})
    p = pump_profile(req)
    assert 25 < p.discharge_lps < 35 and p.diesel_l_per_h == pytest.approx(diesel_l_per_h_for_hp(15))


# ----------------------------------------------------------------------------------- WhatsApp
def test_webhook_handshake_and_signature():
    s = WhatsAppSettings(verify_token="tok", app_secret="sec")
    assert verify_subscription("subscribe", "tok", "123", s) == "123"
    assert verify_subscription("subscribe", "bad", "123", s) is None
    body = b'{"entry": []}'
    sig = "sha256=" + hmac.new(b"sec", body, hashlib.sha256).hexdigest()
    assert verify_signature(body, sig, s) and not verify_signature(body + b" ", sig, s)
    assert not verify_signature(body, None, s)


def test_parse_incoming_text_and_button():
    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": "923001234567",
                                    "id": "m1",
                                    "type": "text",
                                    "text": {"body": " مشورہ "},
                                    "timestamp": "1700000000",
                                },
                                {
                                    "from": "923001234567",
                                    "id": "m2",
                                    "type": "interactive",
                                    "interactive": {
                                        "type": "button_reply",
                                        "button_reply": {"id": "confirm", "title": "Irrigated"},
                                    },
                                },
                            ]
                        }
                    }
                ]
            }
        ]
    }
    msgs = parse_incoming(payload)
    assert (
        [m.kind for m in msgs] == ["text", "interactive"] and msgs[0].text == "مشورہ" and msgs[1].button_id == "confirm"
    )


def test_button_payload_limits_and_dry_run():
    p = buttons_payload("923001234567", "x", [("a", "A very long button title indeed")])
    assert len(p["interactive"]["action"]["buttons"][0]["reply"]["title"]) == 20
    with pytest.raises(ValueError):
        buttons_payload("1", "x", [("a", "1"), ("b", "2"), ("c", "3"), ("d", "4")])
    import asyncio

    res = asyncio.run(WhatsAppClient(WhatsAppSettings()).send_text("923001234567", "hello"))
    assert res["dry_run"] and res["payload"]["text"]["body"] == "hello"


# ----------------------------------------------------------------------------------- API end to end (stubbed model)
class StubForecaster:
    """Synthetic but geometrically real forecasts over the field's own patch grid."""

    def prepare(self, aoi, field_id, district, province):
        return Path("stub.npz")

    def forecast(self, aoi, field_id, t0, plan_mm=None):
        c = aoi.geometry_utm.centroid
        tr = Affine(40.0, 0.0, c.x - 640.0, 0.0, -40.0, c.y + 640.0)
        cols, rows = np.meshgrid(np.arange(32) + 0.5, np.arange(32) + 0.5)
        xs, ys = tr @ (cols, rows)
        from shapely import contains_xy

        inside = contains_xy(aoi.geometry_utm, xs, ys)
        taw = np.full((32, 32), 130.0, np.float32)
        dr0 = (40.0 + 30.0 * (cols / 32.0)).astype(np.float32)  # drier to the east
        med = dr0[None] + 4.5 * np.arange(1, 8)[:, None, None]
        q = np.stack([med + d * np.sqrt(np.arange(1, 8))[:, None, None] for d in (-12, -8, -4, 0, 4, 8, 12)], -1)
        dr_q = {"no_irrigation": np.clip(q, 0, 130), "forecast": np.clip(q - 3, 0, 130)}
        if plan_mm is not None:
            dr_q["prescription"] = np.clip(q - np.cumsum(plan_mm, axis=0)[..., None] * 0.6, 0, 130)
        ssm = np.full((7, 32, 32, 7), 0.4, np.float32)
        dates = [f"2026-03-{d:02d}" for d in range(11, 18)]
        return FieldForecast(
            field_id,
            t0,
            dates,
            aoi.utm_epsg,
            tr,
            inside,
            taw,
            0.55 * taw,
            dr0,
            dr_q,
            ssm,
            ssm * 0.0,
            meta={"quantiles": [0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95]},
        )


class StubZoner:
    def zones(self, aoi, t0):
        g = aoi.geometry
        x0, y0, x1, y1 = g.bounds
        parts = [g.intersection(box(x0, y0, (x0 + x1) / 2, y1)), g.intersection(box((x0 + x1) / 2, y0, x1, y1))]
        return {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": mapping(p),
                    "properties": {
                        "zone_id": f"Z{i + 1}",
                        "area_acres": reproject(p, 4326, aoi.utm_epsg).area / ACRE_M2,
                    },
                }
                for i, p in enumerate(parts)
            ],
        }


@pytest.fixture()
def client(tmp_path):
    svc = FieldService(StubForecaster(), StubZoner(), data_dir=tmp_path)
    wa = WhatsAppClient(WhatsAppSettings(app_secret="sec"))
    with TestClient(create_app(service=svc, whatsapp=wa)) as c:
        yield c


def test_api_end_to_end(client):
    assert client.get("/health").json()["model_loaded"] is True
    # the command centre in live mode calls from its own origin: CORS must allow it, and only it
    ok = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert (
        "access-control-allow-origin" not in client.get("/health", headers={"Origin": "https://evil.example"}).headers
    )
    r = client.post(
        "/v1/fields", json={"name": "Jaranwala pilot", "boundary": PILOT, "crop": "wheat", "district": "Faisalabad"}
    )
    assert r.status_code == 201, r.text
    fid = r.json()["field_id"]
    assert 40 < r.json()["area_acres"] < 50
    bad = client.post("/v1/fields", json={"name": "x", "boundary": {"type": "Point", "coordinates": [73, 31]}})
    assert bad.status_code == 422

    job = client.post(f"/v1/fields/{fid}/analyses", json={"date": "2026-03-10"}).json()
    for _ in range(100):
        st = client.get(f"/v1/jobs/{job['job_id']}").json()
        if st["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert st["status"] == "done", st

    fc = client.get(f"/v1/fields/{fid}/forecast").json()
    assert len(fc["zones"]) == 2 and len(fc["zones"][0]["stress_probability"]) == 7
    hm = client.get(f"/v1/fields/{fid}/heatmap", params={"layer": "depletion", "lead": 5}).json()
    assert hm["type"] == "FeatureCollection" and hm["features"]
    sp = client.get(f"/v1/fields/{fid}/heatmap", params={"layer": "stress", "lead": 7}).json()
    assert all(0 <= f["properties"]["mean_value"] <= 1 for f in sp["features"])

    rx = client.post(f"/v1/fields/{fid}/prescription", json={"pump": {"energy": "grid"}, "risk": "balanced"}).json()
    assert rx["plan"]["totals"]["area_acres"] > 40 and "ur" in rx["advisory"]
    assert set(rx["scenarios"]["zones"]["Z2"]) >= {"no_irrigation", "raw_mm"}
    if any(z["irrigate"] for z in rx["plan"]["zones"]):
        assert "prescription" in rx["scenarios"]["zones"][rx["plan"]["zones"][0]["zone_id"]]

    txt = client.post(f"/v1/fields/{fid}/advisory", params={"lang": "ur"}, json={})
    en_body = client.post(f"/v1/fields/{fid}/advisory", json={"language": "en"})  # body language, no ?lang
    assert en_body.status_code == 200 and en_body.text.startswith("EvenField irrigation advice")
    assert txt.status_code == 200 and "حصہ" in txt.text
    ssml = client.post(f"/v1/fields/{fid}/advisory", params={"lang": "en", "format": "ssml"}, json={})
    assert ssml.headers["content-type"].startswith("application/ssml+xml")
    png = client.post(f"/v1/fields/{fid}/card.png", params={"lang": "ur"}, json={})
    assert png.headers["content-type"] == "image/png" and png.content[:4] == b"\x89PNG"

    sent = client.post(f"/v1/fields/{fid}/whatsapp", json={"to": "923001234567", "language": "ur"}).json()
    assert sent["sent"] == 3 and all(x.get("dry_run") for x in sent["results"])

    assert client.post("/v1/farmers", json={"phone": "923001234567", "field_id": fid}).status_code == 201
    body = json.dumps(
        {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {"from": "923001234567", "id": "m1", "type": "text", "text": {"body": "advice"}}
                                ]
                            }
                        }
                    ]
                }
            ]
        }
    ).encode()
    sig = "sha256=" + hmac.new(b"sec", body, hashlib.sha256).hexdigest()
    ok = client.post("/v1/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": sig})
    assert ok.status_code == 200 and ok.json()["received"] == 1
    assert (
        client.post("/v1/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=00"}).status_code
        == 403
    )
    assert client.get(f"/v1/fields/{fid}x").status_code == 404

    snap = client.get(f"/v1/fields/{fid}/snapshot").json()
    assert (
        snap["schema"] == "evenfield.snapshot/1"
        and snap["patches"]
        and set(snap["plans"]) == {"diesel", "grid", "solar"}
    )
    # the v2 document, asked for as the command centre does (the query string carries "2"): accepted, then 409 until the
    # v2 pipeline has run for this field; any other schema is rejected
    assert client.get(f"/v1/fields/{fid}/snapshot", params={"schema": "2"}).status_code in (200, 409)
    assert client.get(f"/v1/fields/{fid}/snapshot", params={"schema": "3"}).status_code == 422
    cell = snap["patches"][0]
    assert len(cell["scen"]["no_irrigation"]["ratio"]) == 7 and len(cell["poly"]) == 5
    assert {f["properties"]["label"] for f in snap["zones"]["features"]} == {"A", "B"}


def test_webhook_verification_endpoint(client, monkeypatch):
    monkeypatch.setenv("EVENFIELD_WHATSAPP_VERIFY_TOKEN", "tok")
    ok = client.get(
        "/v1/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "tok", "hub.challenge": "42"}
    )
    assert ok.status_code == 200 and ok.text == "42"
    bad = client.get(
        "/v1/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "no", "hub.challenge": "42"}
    )
    assert bad.status_code == 403


def test_field_in_schema_normalises_feature():
    f = FieldIn(name="x", boundary=PILOT)
    assert f.boundary["type"] == "Feature" and shape(f.boundary["geometry"]).is_valid
