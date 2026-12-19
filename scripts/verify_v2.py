"""Verify EvenField v2 end to end (WP11), from the cached pipeline outputs. Each step prints PASS or FAIL.

1. units: ``scripts/build_units.py`` regenerates the killa grid and irrigation units byte for byte;
2. simulator: replaying the farmer's radar-detected irrigation reproduces the FAO-56 reanalysis over the season
   window (recorded as ``replay.check.*``);
3. snapshot: the v2 snapshot, its companion files and the advisories are rebuilt from the registry and the cached
   pilot and season outputs, validated against the pydantic schema, and must match the committed demo copy;
4. plans: every action of every pilot variant runs only in hours its source can deliver, no two actions of one
   source overlap, and no killa gets more than the daily cap;
5. season: the season series and totals exist and agree with the registry;
6. tests: the v2 test modules;
7. documents: the rendered paper, README section, model-card addendum and report are in sync with the registry;
8. interface: ``npm run typecheck`` and ``npm run build`` (skip with ``--no-ui``).

Usage::

    python scripts/verify_v2.py [--no-ui]
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evenfield.registry import Assumptions, Registry  # noqa: E402

PY = sys.executable
DEMO = ROOT / "frontend" / "public" / "demo"
PILOT = ROOT / "data" / "v2" / "pilot"
SEASON = ROOT / "data" / "v2" / "season"
AOI = ROOT / "configs" / "aoi"
VOLATILE = {"generated", "git_sha"}  # snapshot fields that change on every export


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(cmd: list[str], cwd: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", shell=False)


# ---------------------------------------------------------------------------------------------------- steps
def step_units() -> str:
    files = [AOI / "pilot_killas.geojson", *sorted(AOI.glob("pilot_units_k*.geojson"))]
    before = {f.name: sha(f) for f in files}
    r = run([PY, "scripts/build_units.py"])
    if r.returncode:
        raise AssertionError(r.stdout[-800:] + r.stderr[-800:])
    after = {f.name: sha(f) for f in files}
    changed = [n for n in before if before[n] != after[n]]
    assert not changed, f"regenerated files differ: {changed}"
    return f"{len(files)} unit files regenerated identically"


def step_simulator() -> str:
    """The replay's own path: its starting state and its daily truth step, driven by the farmer's detected irrigation
    at the reanalysis depth, must reproduce the reanalysis day by day over the season."""
    from evenfield.decision.farm import load_farm
    from evenfield.decision.replay import PolicyState, truth_step
    from evenfield.decision.simulator import surface_state

    farm = load_farm()
    inp = farm.inp
    start = inp.day_index("2025-12-01")
    end = inp.day_index("2026-04-08") + 1
    st = PolicyState("check", inp.dr_det[start].copy(), surface_state(inp, start), inp.zr_from_taw(inp.taw_det[start]))
    sim = []
    for t in range(start + 1, end):
        truth_step(inp, t, st, np.where(np.asarray(inp.events[t], bool), 75.0, 0.0))  # reanalysis event depth (net)
        sim.append(st.dr.copy())
    diff = np.abs(np.asarray(sim) - inp.dr_det[start + 1 : end])
    mean, mx = float(diff.mean()), float(diff.max())
    Registry().record_many(
        [
            {
                "key": "replay.check.mean_abs_mm",
                "value": round(mean, 4),
                "unit": "mm",
                "description": "the replay's daily truth step driven by detected irrigation against the FAO-56 "
                "reanalysis, season window, mean absolute difference over farm patches and days",
                "interval": None,
            },
            {
                "key": "replay.check.max_abs_mm",
                "value": round(mx, 3),
                "unit": "mm",
                "description": "the same comparison, largest absolute difference",
                "interval": None,
            },
            {
                "key": "replay.check.patch_days",
                "value": int(diff.size),
                "unit": "",
                "description": "patch-days compared in the simulator check",
                "interval": None,
            },
        ],
        run_id=f"verify-v2-{time.strftime('%Y%m%dT%H%M%S')}",
        config=Assumptions().as_config(),
    )
    assert mean < 0.05 and mx < 5.0, f"simulator departs from the reanalysis: mean {mean:.3f} mm, max {mx:.2f} mm"
    return f"mean |diff| {mean:.4f} mm, max {mx:.2f} mm over {diff.size:,} patch-days"


def step_snapshot() -> str:
    from evenfield.api.schemas import SnapshotV2
    from evenfield.api.snapshot_v2 import build_snapshot_v2

    v1 = json.loads((DEMO / "snapshot_v1.json").read_text(encoding="utf-8"))
    snap, files = build_snapshot_v2(v1, base="demo/")
    SnapshotV2.model_validate(snap)
    committed = json.loads((DEMO / "snapshot.json").read_text(encoding="utf-8"))
    fresh = json.loads(json.dumps(snap, ensure_ascii=False, default=float))
    diff = sorted(k for k in set(fresh) | set(committed) if k not in VOLATILE and fresh.get(k) != committed.get(k))
    assert not diff, f"the committed demo snapshot is stale in {diff}: run scripts/export_snapshot_v2.py"
    for name, content in files.items():
        disk = json.loads((DEMO / name).read_text(encoding="utf-8"))
        assert json.loads(json.dumps(content, default=float)) == disk, f"{name} is stale"
    n_keys = sum(1 for _ in _keyed(snap))
    return f"schema valid, {len(files)} companion files and {n_keys} registry-keyed values match the demo copy"


def _keyed(o):
    if isinstance(o, dict):
        if "registry_key" in o and "value" in o:
            yield o
        for v in o.values():
            yield from _keyed(v)
    elif isinstance(o, list):
        for v in o:
            yield from _keyed(v)


def step_plans() -> str:
    from evenfield.decision.actions import merge_actions
    from evenfield.decision.capacity import build_supply
    from evenfield.decision.plan_inputs import issue_time

    a = Assumptions()
    pw = json.loads((PILOT / "pilot_week.json").read_text(encoding="utf-8"))
    sw = pd.read_csv(ROOT / "data" / "v2" / "weather" / "pilot_hourly_shortwave.csv", index_col=0, parse_dates=True)
    t0 = pd.Timestamp(pw["t0"])
    n_actions = 0
    for vn, v in pw["variants"].items():
        sup = build_supply(
            v["supply"]["energy"],
            issue_time(t0),
            a,
            canal=bool(v["supply"]["canal"]),
            shortwave=sw["shortwave_radiation"],
        )
        hours = pd.DatetimeIndex(sup.hours)
        cap = {"tube_well": np.asarray(sup.pump_m3h), "canal": np.asarray(sup.canal_m3h)}
        for pol, p in v["policies"].items():
            acts = merge_actions(p["actions"])
            n_actions += len(acts)
            for src in ("tube_well", "canal"):
                spans = sorted((x["start"], x["end"]) for x in acts if x["source"] == src)
                for (s0, e0), (s1, _) in itertools.pairwise(spans):
                    assert s1 >= e0, f"{vn} {pol}: overlapping {src} runs {s0}-{e0} and {s1}"
            for x in acts:
                h0 = hours.get_loc(pd.Timestamp(x["start"][:16]))
                h1 = hours.get_loc(pd.Timestamp(x["end"][:16]) - pd.Timedelta(hours=1))
                used = cap[x["source"]][h0 : h1 + 1]
                assert (used > 0).sum() >= x["hours"] - 1e-9, f"{vn} {pol}: {x['source']} run outside supply {x}"
                assert x["gross_mm"] <= float(a["max_gross_mm_per_day"]) + 1.0, f"{vn} {pol}: depth over cap {x}"
    return f"{n_actions} actions in {len(pw['variants'])} variants within supply, no overlaps, depth within cap"


def step_season() -> str:
    reg = Registry().latest()
    series = json.loads((SEASON / "series.json").read_text(encoding="utf-8"))
    totals = json.loads((SEASON / "totals.json").read_text(encoding="utf-8"))
    n = len(series["policies"]["B5"]["date"])
    assert n == reg["season.n_days"].value, f"series has {n} days, registry {reg['season.n_days'].value}"
    checked = 0
    for p, t in totals["main"].items():
        for m in ("water_m3", "energy_cost_pkr", "wheat_loss_maunds_per_acre", "stress_days"):
            assert abs(reg[f"season.{p}.{m}"].value - t[m]) < 1e-6, f"season.{p}.{m} differs from totals.json"
            checked += 1
    patches = json.loads((SEASON / "patches.json").read_text(encoding="utf-8"))
    assert len(patches["dr_over_raw"]["B5"]) == n
    return f"{n} days, {checked} season totals agree with the registry"


def step_tests() -> str:
    mods = [
        "tests/test_v2_snapshot.py",
        "tests/test_v2_advisory.py",
        "tests/test_scheduler.py",
        "tests/test_uq_events.py",
        "tests/test_killas.py",
        "tests/test_registry.py",
    ]
    r = run([PY, "-m", "pytest", "-q", *mods])
    tail = (r.stdout or "").strip().splitlines()[-1:] or [""]
    assert r.returncode == 0, r.stdout[-1500:]
    return tail[0]


def step_docs() -> str:
    r = run([PY, "scripts/render_docs.py", "--check"])
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-500:]
    return r.stdout.strip().splitlines()[-1]


def step_ui() -> str:
    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    for script in ("typecheck", "build"):
        r = run([npm, "run", script], cwd=ROOT / "frontend")
        assert r.returncode == 0, f"npm run {script} failed:\n{(r.stdout + r.stderr)[-1500:]}"
    return "typecheck and build pass"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--no-ui", action="store_true", help="skip npm typecheck and build")
    args = ap.parse_args()
    steps = [
        ("units", step_units),
        ("simulator", step_simulator),
        ("snapshot", step_snapshot),
        ("plans", step_plans),
        ("season", step_season),
        ("tests", step_tests),
        ("documents", step_docs),
    ]
    if not args.no_ui:
        steps.append(("interface", step_ui))
    failed = 0
    for name, fn in steps:
        t = time.perf_counter()
        try:
            msg = fn()
            print(f"PASS {name:<10} {time.perf_counter() - t:6.1f} s  {msg}", flush=True)
        except Exception as e:  # report every step, then fail
            failed += 1
            print(f"FAIL {name:<10} {time.perf_counter() - t:6.1f} s  {type(e).__name__}: {e}", flush=True)
    print("verify_v2:", "all checks passed" if not failed else f"{failed} step(s) failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
