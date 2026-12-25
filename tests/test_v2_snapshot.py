"""Snapshot v2 (WP7): the exported document validates, and every keyed number matches the results registry."""

from __future__ import annotations

import json
import math
from itertools import pairwise

import pytest

from evenfield.api.schemas import SnapshotV2
from evenfield.core.config import PROJECT_ROOT
from evenfield.registry import Registry

DEMO = PROJECT_ROOT / "frontend" / "public" / "demo" / "snapshot.json"


def load_v2() -> dict:
    if not DEMO.exists():
        pytest.skip("no exported snapshot")
    snap = json.loads(DEMO.read_text(encoding="utf-8"))
    if snap.get("schema") != "evenfield.snapshot/2":
        pytest.skip("demo snapshot is not v2 yet (run scripts/export_snapshot_v2.py)")
    return snap


def keyed(node, path="$"):
    """Yield (path, value, registry_key) for every object that carries a registry key."""
    if isinstance(node, dict):
        if "registry_key" in node and node.get("registry_key") and "value" in node:
            yield path, node["value"], node["registry_key"]
        for k, v in node.items():
            yield from keyed(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from keyed(v, f"{path}[{i}]")


def same(a, b) -> bool:
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
    return a == b


def test_snapshot_validates_against_the_model() -> None:
    SnapshotV2.model_validate(load_v2())


def test_every_keyed_number_matches_the_registry() -> None:
    snap = load_v2()
    latest = Registry().latest()
    found = list(keyed(snap))
    assert len(found) > 200  # the KPIs, plans, probabilities, scenarios, sensitivity and model credentials
    bad = [(p, v, k) for p, v, k in found if k not in latest or not same(v, latest[k].value)]
    assert not bad, f"{len(bad)} values differ from the registry, e.g. {bad[:3]}"


def test_probabilities_are_named_and_consistent() -> None:
    snap = load_v2()
    names = set(snap["probability_names"])
    assert {"unit_stressed", "unit_average_stressed", "share_of_field_stressed", "days_until_first_stress"} <= names
    by = {(p["name"], p["plan"], p["unit_id"], p["lead_day"]): p["value"] for p in snap["probabilities"]}
    units = [u["id"] for u in snap["units"]]
    for plan in ("B0", "B2", "B5"):
        for d in range(1, 8):
            for u in units:  # an average exceeds RAW, or a tenth of a unit does (M02), only if some patch does
                assert by[("any_patch_stressed", plan, u, d)] >= by[("unit_average_stressed", plan, u, d)] - 1e-12
                assert by[("any_patch_stressed", plan, u, d)] >= by[("unit_stressed", plan, u, d)] - 1e-12


def test_plans_respect_supply_constraints() -> None:
    snap = load_v2()
    for plans in (snap["plans"], snap["plans_usual"]):
        for v in plans.values():
            pumps = sorted((a["start"], a["end"]) for a in v["actions"] if a["source"] == "tube_well")
            for (_, e0), (s1, _) in pairwise(pumps):
                assert e0 <= s1  # one pump: no overlapping runs
            assert all(a["gross_mm"] <= 75.0 + 1e-9 for a in v["actions"])
