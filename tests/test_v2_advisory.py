"""v2 advisories and map cards: hours per killa, clock times and canal turns, in English and Urdu (WP7)."""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET

from PIL import Image

from evenfield.engine.advisory import advisory_ssml_v2, advisory_text_v2, killa_span, when_label
from evenfield.engine.cards import render_card_v2

PLAN = {
    "field_name": "Test farm",
    "issued": "2026-03-10T06:00+05:00",
    "energy": "diesel",
    "actions": [
        {
            "unit_id": "U1",
            "killas": ["M1-01", "M1-02"],
            "killa_labels": ["1/1", "1/2"],
            "source": "tube_well",
            "start": "2026-03-10T06:00+05:00",
            "end": "2026-03-10T12:00+05:00",
            "hours": 6.0,
            "hours_per_killa": 3.0,
            "gross_mm": 75.0,
            "volume_m3": 611.0,
            "day": 0,
        },
        {
            "unit_id": "U2",
            "killas": ["M1-03"],
            "killa_labels": ["1/3"],
            "source": "canal",
            "start": "2026-03-11T22:00+05:00",
            "end": "2026-03-12T01:00+05:00",
            "hours": 3.0,
            "hours_per_killa": 1.5,
            "gross_mm": 75.0,
            "volume_m3": 611.0,
            "day": 1,
        },
    ],
    "totals": {"pump_hours": 6.0, "fuel_l": 12.6, "energy_cost_pkr": 3956.0},
    "next_canal_turn": "2026-03-18T22:00+05:00",
    "usual": {"pump_hours": 135.0, "energy_cost_pkr": 89019.0},
    "stress_by_unit": {"U1": 0.12, "U2": 0.4},
    "stress_day_label": {"en": "Fri 13", "ur": "جمعہ 13"},
}
UNITS = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {"unit_id": "U1"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [[73.467, 31.224], [73.469, 31.225], [73.47, 31.223], [73.468, 31.222], [73.467, 31.224]]
                ],
            },
        },
        {
            "type": "Feature",
            "properties": {"unit_id": "U2"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [[73.47, 31.223], [73.469, 31.225], [73.471, 31.226], [73.472, 31.224], [73.47, 31.223]]
                ],
            },
        },
    ],
}


def test_english_plan_text() -> None:
    t = advisory_text_v2(PLAN, "en")
    assert "U1 · killas 1/1, 1/2: tube well Tue 10, 06:00 → Tue 10, 12:00, about 3 h per full killa (75 mm, 3 in)." in t
    assert "Canal turn Wed 11, 22:00 → Thu 12, 01:00: use it first, on U2." in t
    assert "Next canal turn: Wed 18, 22:00." in t
    assert "Usual practice: 135 h, Rs 89,019." in t
    assert "Chance of crop water stress this week if you follow the plan: U1 12%, U2 40%." in t
    assert "half an inch of rain" in t  # the stop rule for heavy rain or wind


def test_urdu_plan_text_and_ssml() -> None:
    t = advisory_text_v2(PLAN, "ur")
    assert "پورے کلے کو تقریباً 3 گھنٹے (3 انچ)" in t and "نہری باری" in t and "اگلی نہری باری" in t
    assert "آدھ انچ" in t
    for lang in ("ur", "en"):
        root = ET.fromstring(advisory_ssml_v2(PLAN, lang))
        assert root.tag.endswith("speak") and root.attrib["{http://www.w3.org/XML/1998/namespace}lang"].endswith("-PK")


def test_killa_span_and_times() -> None:
    assert killa_span(["1/1", "1/2"], "en") == "1/1, 1/2"
    assert killa_span([f"1/{i}" for i in range(1, 9)], "en") == "1/1, 1/2, 1/3 … 1/8 (8)"
    assert when_label("2026-03-10T06:00+05:00", "en") == "Tue 10, 06:00"


def test_card_renders_both_languages() -> None:
    for lang in ("en", "ur"):
        im = Image.open(io.BytesIO(render_card_v2(PLAN, UNITS, {"features": []}, lang)))
        assert im.size == (1080, 1350)


def test_merge_actions_joins_back_to_back_runs_of_one_unit_and_source():
    from evenfield.decision.actions import merge_actions

    def act(unit, source, start, end, hours, vol, killa):
        return {
            "unit_id": unit,
            "killas": [killa],
            "killa_labels": [killa],
            "source": source,
            "start": start,
            "end": end,
            "hours": hours,
            "hours_per_killa": 1.5,
            "gross_mm": 75.0,
            "volume_m3": vol,
            "day": 1,
        }

    acts = [
        act("U1", "tube_well", "2026-03-11T22:00+05:00", "2026-03-12T06:00+05:00", 8.0, 815.0, "1/1"),
        act("U1", "canal", "2026-03-11T22:00+05:00", "2026-03-11T23:00+05:00", 1.0, 203.8, "1/1"),
        act("U1", "canal", "2026-03-11T23:00+05:00", "2026-03-12T00:00+05:00", 1.0, 203.8, "1/2"),
        act("U1", "canal", "2026-03-12T00:00+05:00", "2026-03-12T01:00+05:00", 1.0, 203.8, "1/2"),
        act("U2", "canal", "2026-03-12T01:00+05:00", "2026-03-12T02:00+05:00", 1.0, 203.8, "1/3"),
    ]
    out = merge_actions(acts)
    canal_u1 = [a for a in out if a["unit_id"] == "U1" and a["source"] == "canal"]
    assert len(out) == 3 and len(canal_u1) == 1
    c = canal_u1[0]
    assert (c["start"], c["end"], c["hours"]) == ("2026-03-11T22:00+05:00", "2026-03-12T01:00+05:00", 3.0)
    assert abs(c["volume_m3"] - 611.4) < 1e-6 and c["killa_labels"] == ["1/1", "1/2"]
    assert merge_actions(out) == out  # idempotent
    assert abs(sum(a["volume_m3"] for a in out) - sum(a["volume_m3"] for a in acts)) < 1e-6


def test_night_runs_are_marked() -> None:
    night = {**PLAN["actions"][0], "start": "2026-03-10T22:00+05:00", "end": "2026-03-11T04:00+05:00", "hours": 6.0}
    assert "(night)" in advisory_text_v2({**PLAN, "actions": [night]}, "en")
    assert "(رات)" in advisory_text_v2({**PLAN, "actions": [night]}, "ur")
    long_run = {**night, "start": "2026-03-10T18:00+05:00", "end": "2026-03-12T09:00+05:00", "hours": 39.0}
    assert "(day and night)" in advisory_text_v2({**PLAN, "actions": [long_run]}, "en")
