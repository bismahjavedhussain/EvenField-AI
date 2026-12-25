"""The season replay of one farm in its crop's season: model states, every policy, outputs and registry keys.

The same replay as the pilot's ``scripts/run_season.py`` main run, for any farm in the catalogue:

1. **Model states.** The holdout-in-time model of the farm's crop (``configs/crops.yaml``: wheat's was trained before
   October 2025, the Kharif crops' before May 2025) runs on every decision day of the farm's season. Its output
   covers the whole 32 x 32 site grid and is cached per data source (``data/farms/sources/<id>/``), so farms drawn in
   the same site share it.
2. **Replays**, in worker processes: the rules (B0, B1, B2, B3 and the farm's own radar-detected season F), the
   deterministic plan and perfect foresight (B4, oracle), and EvenField (B5). They re-plan daily with 100 scenarios on
   the farm's well, from its own emergence to its maturity (:mod:`evenfield.farms.context`).
3. **Outputs** under ``data/farms/<id>/season/``: daily series for B2 and B5, per-patch playback, totals. Registry keys
   ``season.*`` go to the farm's registry, ``results/farms/<id>/registry.jsonl``.

Scenarios and sensitivity runs stay with the pilot farm, where they are reported.
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import os
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from evenfield.decision.season_summary import ACRE_M2, TOTAL_KEYS, VALUE_KEYS, series, value_vs_b2
from evenfield.farms.catalogue import FARMS_DIR, Catalogue
from evenfield.farms.context import FarmContext

GROUPS = (  # label, policies, policies whose per-patch Dr/RAW is recorded for playback
    ("rules", ("B0", "B1", "B2", "B3", "F"), ("B2",)),
    ("B4_oracle", ("B4", "oracle"), ()),
    ("B5", ("B5",), ("B5",)),
)
N_SCEN = 100  # as the pilot's main run


def groups(ctx: FarmContext) -> list[tuple[str, tuple[str, ...], tuple[str, ...]]]:
    """The replay groups with only the policies the farm's crop replays (a paddy has no v1 rule or radar season)."""
    allowed = set(ctx.crop.policies) if ctx.crop.policies else None
    out = []
    for lab, pols, rec in GROUPS:
        keep = tuple(p for p in pols if allowed is None or p in allowed)
        if keep:
            out.append((lab, keep, tuple(r for r in rec if r in keep)))
    return out


def source_dir(ctx: FarmContext) -> Path:
    return FARMS_DIR / "sources" / ctx.data_id


def model_states(ctx: FarmContext, start: str, end: str, log: Callable[[str], None] = print) -> Path:
    """The holdout-in-time model on every decision day, for the farm's whole site grid; cached per data source."""
    # wheat's states keep their first name; a crop replayed by another holdout model gets its own file
    run = "" if ctx.crop.name == "wheat" else f"_{ctx.crop.holdout_run}"
    path = source_dir(ctx) / f"states_holdout{run}_{start}_{end}.npz"
    if path.exists():
        return path
    fc_model = ctx.forecaster("holdout")
    aoi = ctx.aoi()
    days, q, dr0, taw, raw, fcast = [], [], [], [], [], []
    t = time.perf_counter()
    static = ctx.static
    for day in pd.date_range(start, end):
        d = str(day.date())
        fc = fc_model.forecast(aoi, ctx.data_id, d)
        if fc.t0 != d:
            continue
        days.append(d)
        q.append(fc.dr_q["no_irrigation"].astype(np.float16))
        dr0.append(fc.dr0)
        taw.append(fc.taw)
        raw.append(fc.raw)
        fcast.append(static.forecast_as_issued(d))
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        days=np.array(days),
        q=np.array(q),
        dr0=np.array(dr0),
        taw=np.array(taw),
        raw=np.array(raw),
        forecast=np.array(fcast),
    )
    log(f"model states for {ctx.data_id}: {len(days)} days in {time.perf_counter() - t:.0f} s")
    return path


def load_states(path: Path, farm, source: str) -> dict:
    """The farm's patches out of the site-grid states, as the replay's day states."""
    from evenfield.decision.farm import DayState
    from evenfield.models.channels import EPOCH

    z = np.load(path)
    r, c = farm.rc[:, 0], farm.rc[:, 1]
    out = {}
    for i, d in enumerate(z["days"]):
        d = str(d)
        out[d] = DayState(
            t0=d,
            t0_idx=farm.inp.day_index(d),
            issue_day=(pd.Timestamp(d) - EPOCH).days,
            forecast=z["forecast"][i],
            q={"no_irrigation": z["q"][i][:, r, c, :].astype(np.float32)},
            dr0=z["dr0"][i][r, c],
            taw=z["taw"][i][r, c],
            raw=z["raw"][i][r, c],
            source=source,
        )
    return out


def job(spec: dict) -> dict:
    """One replay of one farm in a worker process; writes and returns its daily records and totals."""
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    from evenfield.decision import replay as rp
    from evenfield.decision.plan_inputs import season_etc
    from evenfield.uq.weather_samples import WeatherSampler, build_library

    t = time.perf_counter()
    ctx = FarmContext(Catalogue().get(spec["farm_id"]))
    farm, fu, a = ctx.static, ctx.units(), ctx.assumptions()
    ph = ctx.phenology()
    etcs = season_etc(farm, str(a["emergence_date"]), ph["maturity_date"])
    cfg = rp.ReplayConfig(
        label=spec["label"],
        start=ph["replay_start"],
        end=ph["replay_end"],
        cadence=1,
        energy=ctx.energy,
        canal=False,
        policies=tuple(spec["policies"]),
        n_scen=N_SCEN,
        maturity=ph["maturity_date"],
        record_patches=tuple(spec["record"]),
        seed=2026,
        paddy=ctx.paddy_config(),
    )
    res = rp.run_replay(
        farm,
        fu,
        load_states(Path(spec["states"]), farm, ctx.crop.holdout_label),
        a,
        cfg,
        WeatherSampler(build_library()),
        etcs,
        planner_inp=ctx.planner_inputs(),
        shortwave=ctx.shortwave(),
        log=lambda m: print(f"[{ctx.farm.id}] {m}", flush=True),
    )
    rates = rp.energy_rates(cfg.energy, a)
    out = {"spec": spec, "seconds": round(time.perf_counter() - t, 1), "b5_chosen": res["b5_chosen"], "policies": {}}
    for p, st in res["states"].items():
        out["policies"][p] = {"days": st.days, "totals": rp.totals(st, rates, fu)}
        if p in cfg.record_patches:
            out["policies"][p]["patches"] = np.array(st.patches).round(3).tolist()
            if st.dr_log:  # a paddy's water level per patch and day, for its week plans
                out["policies"][p]["dr"] = np.array(st.dr_log).round(2).tolist()
    out["acres"] = float(farm.patch_areas_m2().sum() / ACRE_M2)
    out["units"] = fu.unit_ids
    runs = ctx.root / "season" / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / f"{spec['label']}.json").write_text(json.dumps(out), encoding="utf-8")
    return {"label": spec["label"], "seconds": out["seconds"]}


def season_jobs(ctx: FarmContext, log: Callable[[str], None] = print) -> list[dict]:
    """Prepare the farm (units, weather, model states) and return its replay jobs (to run here or in a pool)."""
    ph = ctx.phenology()
    ctx.units()
    ctx.shortwave()
    states = model_states(ctx, ph["replay_start"], ph["replay_end"], log)
    return [
        {"farm_id": ctx.farm.id, "label": lab, "policies": list(pols), "record": list(rec), "states": str(states)}
        for lab, pols, rec in groups(ctx)
    ]


def run_jobs(jobs: list[dict], workers: int = 3, log: Callable[[str], None] = print) -> None:
    """Run replay jobs (of one farm or many) in a process pool, longest first."""
    order = sorted(jobs, key=lambda j: 0 if "B5" in j["policies"] else 1)
    with cf.ProcessPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(job, j): f"{j['farm_id']}:{j['label']}" for j in order}
        for f in cf.as_completed(futs):
            r = f.result()
            log(f"replay {futs[f]} done in {r['seconds']:.0f} s")


def outputs(ctx: FarmContext) -> int:
    """Series, patch playback and totals of the farm's season, and its ``season.*`` registry keys."""
    from evenfield.decision.capacity import pump_rates

    a = ctx.assumptions()
    price = float(a["wheat_price_pkr_per_maund"])
    runs_dir = ctx.root / "season" / "runs"
    runs = [json.loads((runs_dir / f"{lab}.json").read_text(encoding="utf-8")) for lab, _, _ in groups(ctx)]
    acres = runs[0]["acres"]
    pol: dict = {}
    for r in runs:
        pol |= r["policies"]
    totals = {p: v["totals"] for p, v in pol.items()}
    items: list[dict] = []

    def rec(key, value, unit, desc):
        items.append({"key": key, "value": value, "unit": unit, "description": desc, "interval": None})

    name, season_name = ctx.farm.name, ctx.crop.season_name
    for p, t in totals.items():
        for k, unit in TOTAL_KEYS.items():
            if k in t:
                rec(f"season.{p}.{k}", t[k], unit, f"{name}, {season_name} replay, {ctx.energy} well, {p}: {k}")
    val = value_vs_b2(totals["B2"], totals["B5"], acres, price)
    for k, unit in VALUE_KEYS.items():
        rec(f"season.b5_vs_b2.{k}", val[k], unit, f"{name}: EvenField (B5) against usual practice (B2), {k}")
    for p in ("F", "B1", "B3", "B4", "oracle"):
        if p not in totals:  # a crop that does not replay it (rice: no v1 rule, no radar season)
            continue
        vp = value_vs_b2(totals[p], totals["B5"], acres, price)
        for k in ("rupees_per_acre", "water_m3", "wheat_maunds_per_acre", "energy_pkr", "stress_days_avoided"):
            rec(f"season.b5_vs_{p.lower()}.{k}", vp[k], VALUE_KEYS[k], f"{name}: EvenField (B5) against {p}, {k}")
    chosen = Counter(next(r for r in runs if r["spec"]["label"] == "B5")["b5_chosen"].values())
    n_days = max(sum(chosen.values()), 1)
    for nm, cnt in chosen.items():
        rec(f"season.b5_chosen.{nm}", round(cnt / n_days, 4), "", f"share of decision days B5 chose the {nm} plan")
    rec("season.n_days", n_days, "d", "decision days replayed (daily re-planning)")
    rec("season.acres", round(acres, 2), "acre", "farm area in the replay")

    rates = pump_rates(ctx.energy, a)
    area_m2 = acres * ACRE_M2
    s2, s5 = series(pol["B2"]["days"], rates, area_m2), series(pol["B5"]["days"], rates, area_m2)
    season = ctx.root / "season"
    (season / "series.json").write_text(
        json.dumps(
            {
                "season": season_name,
                "crop": ctx.crop.name,
                "units": runs[0]["units"],
                "acres": round(acres, 2),
                "energy": ctx.energy,
                "policies": {"B2": s2, "B5": s5},
                "kpi_cumulative": {
                    "water_saved_m3": np.round(np.array(s2["cum_water_m3"]) - np.array(s5["cum_water_m3"]), 1).tolist()
                },
                "cost_by_well": {ctx.energy: {"source": "main", "B2": s2["cum_pkr"], "B5": s5["cum_pkr"]}},
            }
        ),
        encoding="utf-8",
    )
    (season / "patches.json").write_text(
        json.dumps({"dates": s5["date"], "dr_over_raw": {"B2": pol["B2"]["patches"], "B5": pol["B5"]["patches"]}}),
        encoding="utf-8",
    )
    (season / "totals.json").write_text(
        json.dumps({"main": totals, "b5_vs_b2": val, "b5_chosen": dict(chosen)}), encoding="utf-8"
    )
    written = ctx.registry().record_many(
        items, run_id=f"farm-season-{ctx.farm.id}-{time.strftime('%Y%m%dT%H%M%S')}", config=a.as_config()
    )
    return len(written)


def run_season(ctx: FarmContext, workers: int = 3, log: Callable[[str], None] = print) -> int:
    run_jobs(season_jobs(ctx, log), workers, log)
    return outputs(ctx)
