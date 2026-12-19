"""Results registry and assumptions file (v2, WP2)."""

from __future__ import annotations

import json
import shutil
import threading
from pathlib import Path

import numpy as np
import pytest

from evenfield.registry import Assumptions, Registry, load, write_sensitivity
from evenfield.registry.store import ASSUMPTIONS_PATH


@pytest.fixture
def reg(tmp_path: Path) -> Registry:
    return Registry(tmp_path / "registry.jsonl")


def test_record_get_latest_wins(reg: Registry) -> None:
    reg.record("pilot.test.value", 1.5, "mm", "first")
    reg.record("pilot.test.value", 2.5, "mm", "second")
    e = reg.get("pilot.test.value")
    assert e.value == 2.5 and e.description == "second" and e.unit == "mm"
    assert len(reg.entries()) == 2  # history kept
    assert e.git_sha and e.config_hash and e.timestamp.endswith("+05:00")


def test_skip_unchanged_and_interval(reg: Registry) -> None:
    reg.record("season.x.y", 3.0, "m3", "d", interval=(1, 5))
    reg.record("season.x.y", 3.0, "m3", "d", interval=(1, 5))
    assert len(reg.entries()) == 1
    assert reg.get("season.x.y").interval == [1.0, 5.0]


def test_numpy_values_and_lists(reg: Registry) -> None:
    reg.record("v1.by_lead.ssm.skill", np.array([0.1, 0.2]), "", "lists")
    reg.record("v1.model.parameters", np.int64(319549), "", "int")
    assert reg.value("v1.by_lead.ssm.skill") == [0.1, 0.2]
    assert reg.value("v1.model.parameters") == 319549


def test_rejects_bad_keys_and_non_finite(reg: Registry) -> None:
    with pytest.raises(ValueError):
        reg.record("NoDots", 1, "", "")
    with pytest.raises(ValueError):
        reg.record("a.b", float("nan"), "", "")


def test_lookup_and_export(reg: Registry, tmp_path: Path) -> None:
    reg.record_many(
        [
            {"key": "pilot.a.x", "value": 1, "unit": "", "description": ""},
            {"key": "pilot.a.y", "value": 2, "unit": "", "description": ""},
            {"key": "pilot.ab.z", "value": 3, "unit": "", "description": ""},
        ]
    )
    assert set(reg.lookup("pilot.a")) == {"pilot.a.x", "pilot.a.y"}  # prefix match is by whole segment
    out = reg.export(["pilot.a"], tmp_path / "x.json")
    assert json.loads((tmp_path / "x.json").read_text(encoding="utf-8")) == out
    with pytest.raises(KeyError):
        reg.get("pilot.missing")


def test_concurrent_appends_keep_whole_lines(reg: Registry) -> None:
    def work(i: int) -> None:
        reg.record_many(
            [{"key": f"t.k{i}.{j}", "value": j, "unit": "", "description": ""} for j in range(20)],
            skip_unchanged=False,
        )

    threads = [threading.Thread(target=work, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(reg.entries()) == 120  # every line parses


def test_assumptions_file_validates() -> None:
    items = load()
    a = Assumptions(items)
    assert a["pump_discharge_lps"] == pytest.approx(28.3)
    assert a["application_efficiency"] == pytest.approx(0.60)
    assert a["max_gross_mm_per_day"] == pytest.approx(75.0)
    for item in items.values():
        assert item.rationale and item.source and item.used_by


def test_assumption_overrides() -> None:
    a = Assumptions()
    b = a.with_overrides(pump_discharge_lps=15.0)
    assert b["pump_discharge_lps"] == 15.0 and a["pump_discharge_lps"] == pytest.approx(28.3)
    with pytest.raises(KeyError):
        a.with_overrides(not_an_assumption=1)


def test_write_sensitivity_edits_one_line(tmp_path: Path) -> None:
    path = tmp_path / "assumptions.yaml"
    shutil.copy(ASSUMPTIONS_PATH, path)
    before = path.read_text(encoding="utf-8").splitlines()
    write_sensitivity("lift_m", {"metric": "season.b5_vs_b2.rupees_per_acre", "low": 1.0, "high": 2.0}, path)
    after = path.read_text(encoding="utf-8").splitlines()
    changed = [i for i, (x, y) in enumerate(zip(before, after, strict=True)) if x != y]
    assert len(changed) == 1 and "season.b5_vs_b2.rupees_per_acre" in after[changed[0]]
    assert load(path)["lift_m"].sensitivity == {"metric": "season.b5_vs_b2.rupees_per_acre", "low": 1.0, "high": 2.0}
