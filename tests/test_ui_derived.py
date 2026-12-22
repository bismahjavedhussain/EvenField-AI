"""The interface's derived figures (registry keys derived.*, exported in snapshot["derived"]).

They must agree with the results they are derived from, and the headline claims the interface makes (fixed in
docs/ui/DECISIONS.md from docs/ui/RESULTS_REVIEW.md) must still hold. If a backend re-run turns one of those
claims around, this test fails, so the interface never states a claim the results no longer support.
"""

from __future__ import annotations

import json
import math

import pytest

from evenfield.core.config import PROJECT_ROOT
from evenfield.registry import Assumptions

DEMO = PROJECT_ROOT / "frontend" / "public" / "demo"
POLICIES = ("B0", "B1", "B2", "F", "B3", "B4", "B5", "oracle")


def load() -> dict:
    path = DEMO / "snapshot.json"
    if not path.exists():
        pytest.skip("no exported snapshot")
    snap = json.loads(path.read_text(encoding="utf-8"))
    if not snap.get("derived"):
        pytest.skip("snapshot has no derived figures yet (run scripts/export_snapshot_v2.py)")
    return snap


def v(node: dict) -> float:
    return node["value"]


def test_yield_secured_is_one_minus_loss_over_expected_yield() -> None:
    snap = load()
    a = Assumptions()["expected_yield_maunds_per_acre"]
    ym = float(getattr(a, "value", a))
    for p in POLICIES:
        loss = v(snap["season"]["totals"][p]["wheat_loss_maunds_per_acre"])
        assert math.isclose(v(snap["derived"]["yield_secured"][p]), 1 - loss / ym, abs_tol=1e-6)


def test_margins_are_comparison_minus_evenfield() -> None:
    snap = load()
    tot = snap["season"]["totals"]
    for c in ("B2", "F", "B3"):
        m = snap["derived"]["vs"][c]
        assert math.isclose(v(m["water_saved_m3"]), v(tot[c]["water_m3"]) - v(tot["B5"]["water_m3"]), abs_tol=1e-3)
        assert math.isclose(
            v(m["wheat_protected_maunds_per_acre"]),
            v(tot[c]["wheat_loss_maunds_per_acre"]) - v(tot["B5"]["wheat_loss_maunds_per_acre"]),
            abs_tol=1e-4,
        )
        assert math.isclose(
            v(m["stress_days_avoided"]), v(tot[c]["stress_days"]) - v(tot["B5"]["stress_days"]), abs_tol=1e-3
        )


def test_monthly_water_adds_up_to_the_season_totals() -> None:
    snap = load()
    mon = snap["derived"]["season"]["monthly"]
    for p in ("B2", "B5"):
        assert math.isclose(sum(v(mon["water_m3"][p])), v(snap["season"]["totals"][p]["water_m3"]), rel_tol=1e-3)
    saving = [a - b for a, b in zip(v(mon["water_m3"]["B2"]), v(mon["water_m3"]["B5"]), strict=True)]
    assert all(math.isclose(x, y, abs_tol=0.2) for x, y in zip(saving, v(mon["saving_m3"]), strict=True))


THRESHOLD = float(Assumptions()["served_threshold"])  # one served threshold (docs/farms/DECISIONS.md, M05)


def test_units_on_time_follow_the_plans() -> None:
    snap = load()
    units = [u["id"] for u in snap["units"]]
    for vn, plans in snap["derived"]["week"]["units_on_time"].items():
        for p, src in (("B5", snap["plans"]), ("B2", snap["plans_usual"])):
            sb = src[vn]["served_before_stress"]
            assert v(plans[p]) == sum(1 for u in units if sb[u] >= THRESHOLD)


def test_headline_claims_still_hold() -> None:
    """The claims the interface's headlines make (DECISIONS.md, H01-H08)."""
    d = load()["derived"]
    vs_b2, vs_f, vs_b3 = d["vs"]["B2"], d["vs"]["F"], d["vs"]["B3"]
    # against flooding whenever any part needs water
    assert v(vs_b2["water_saved_m3"]) > 0 and v(vs_b2["water_saved_pct"]) > 0
    assert v(vs_b2["diesel_saved_l"]) > 0 and v(vs_b2["energy_saved_pkr"]) > 0
    assert v(vs_b2["co2_avoided_kg"]) > 0
    assert v(vs_b2["value_pkr_per_acre"]) > 0
    # value per acre stays positive across every assumption tested
    assert v(d["value_per_acre"]["range"]["min"]) > 0
    # against this farm's actual season
    assert v(vs_f["wheat_protected_maunds_per_acre"]) > 0 and v(vs_f["yield_secured_points"]) > 0
    # against the v1 rule: less wheat at risk (the frontier arrow). Since the end-of-season look-ahead (farms M16)
    # EvenField waters before the irrigation cut-off and uses more water than the v1 rule, so the arrow is a trade
    assert v(vs_b3["wheat_protected_maunds_per_acre"]) > 0
    # yield secured is reported as a level, and it held
    assert v(d["yield_secured"]["B5"]) > 0.99
