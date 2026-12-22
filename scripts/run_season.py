"""Rolling replay of Rabi 2025-26 at the pilot farm, with scenarios and a sensitivity analysis (v2, WP6).

1. **Model states.** The holdout-in-time model (trained before October 2025) gives a state estimate and
   calibrated quantiles for every decision day, cached under ``data/v2/season``. This is repeated on the S04
   record (no Sentinel-2 in December and January).
2. **Replays**, run in parallel worker processes (CPU):
   - main: every policy, diesel well, daily re-planning, 100 scenarios;
   - S04 (no Sentinel-2 in Dec-Jan), S08 (grid, 8 h a day), S10 (diesel price +25 %), and S11 and S12 (a weekly
     canal turn of 1.5 h and of 12 h; docs/farms/DECISIONS.md, M03): B2 and B5, as main;
   - sensitivity: B2 and B5 at each assumption's low and high end, at the main run's settings (daily re-planning,
     100 scenarios), compared with the main run itself (M04).
3. **Outputs**: ``data/v2/season/{series,patches,totals}.json`` and the registry keys ``season.*``,
   ``scenario.*`` and ``sensitivity.*``. Sensitivity results are written back into ``configs/assumptions.yaml``.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from evenfield.core.config import PROJECT_ROOT

OUT = PROJECT_ROOT / "data" / "v2" / "season"
ST_RUN = PROJECT_ROOT / "data" / "phase3" / "runs" / "spatiotemporal_seed0" / "pi_fusion"
SENSITIVITY = {
    "pump_discharge_lps": {"low": {"pump_discharge_lps": 15.0}, "high": {"pump_discharge_lps": 40.0}},
    "application_efficiency": {"low": {"application_efficiency": 0.45}, "high": {"application_efficiency": 0.75}},
    "within_unit_correlation": {"low": {"within_unit_correlation": 0.5}, "high": {"within_unit_correlation": 0.95}},
    "expected_yield_maunds_per_acre": {
        "low": {"expected_yield_maunds_per_acre": 33.9},
        "high": {"expected_yield_maunds_per_acre": 45.0},
    },
    "groundwater_price_pkr_per_m3": {
        "low": {"groundwater_price_pkr_per_m3": 2.5},
        "high": {"groundwater_price_pkr_per_m3": 10.0},
    },
}


def st_conformal() -> dict:
    m = json.loads((ST_RUN / "metrics.json").read_text(encoding="utf-8"))
    return m["dr"]["cqr"]["offsets"]


def model_states(label: str, work_dir: Path | None, start: str, end: str, log=print) -> Path:
    """Run the holdout-in-time model on every decision day; cache quantiles, state, TAW, RAW and forecasts."""
    path = OUT / f"states_{label}.npz"
    if path.exists():
        return path
    from evenfield.api.service import FieldService
    from evenfield.decision.farm import PILOT_ID, day_state_from_forecast, load_farm
    from evenfield.engine.field_forecast import FieldForecaster

    farm = load_farm()
    kw = {"work_dir": work_dir} if work_dir is not None else {}
    fc_model = FieldForecaster(checkpoint=[ST_RUN / "model.pt"], conformal=st_conformal(), **kw)
    aoi = FieldService(forecaster=None).aoi(PILOT_ID)
    days, q, dr0, taw, raw, fcast = [], [], [], [], [], []
    t = time.perf_counter()
    for day in pd.date_range(start, end):
        fc = fc_model.forecast(aoi, PILOT_ID, str(day.date()))
        if fc.t0 != str(day.date()):
            continue
        ds = day_state_from_forecast(farm, fc)
        days.append(ds.t0)
        q.append(ds.q["no_irrigation"])
        dr0.append(ds.dr0)
        taw.append(ds.taw)
        raw.append(ds.raw)
        fcast.append(ds.forecast)
    np.savez_compressed(
        path,
        days=np.array(days),
        q=np.array(q),
        dr0=np.array(dr0),
        taw=np.array(taw),
        raw=np.array(raw),
        forecast=np.array(fcast),
    )
    log(f"model states [{label}]: {len(days)} days in {time.perf_counter() - t:.0f} s")
    return path


def load_states(path: Path, farm) -> dict:
    from evenfield.decision.farm import DayState
    from evenfield.models.tensor_store import EPOCH

    z = np.load(path)
    out = {}
    for i, d in enumerate(z["days"]):
        d = str(d)
        out[d] = DayState(
            t0=d,
            t0_idx=farm.inp.day_index(d),
            issue_day=(pd.Timestamp(d) - EPOCH).days,
            forecast=z["forecast"][i],
            q={"no_irrigation": z["q"][i]},
            dr0=z["dr0"][i],
            taw=z["taw"][i],
            raw=z["raw"][i],
            source="holdout-in-time model (trained before Oct 2025)",
        )
    return out


def job(spec: dict) -> dict:
    """One replay in a worker process; returns daily records, totals and (for B2, B5) per-patch Dr/RAW."""
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    from evenfield.decision import replay as rp
    from evenfield.decision.farm import load_farm
    from evenfield.decision.plan_inputs import farm_units, season_etc
    from evenfield.registry import Assumptions
    from evenfield.uq.weather_samples import WeatherSampler, build_library

    t = time.perf_counter()
    overrides = {k: v for k, v in spec.get("overrides", {}).items() if not k.startswith("_")}
    a = Assumptions().with_overrides(**overrides)
    farm = load_farm()
    fu = farm_units(farm, int(a["irrigation_units_k"]))
    etcs = season_etc(farm, str(a["emergence_date"]), spec["maturity"])
    states = load_states(Path(spec["states"]), farm)
    planner_inp = None
    if spec.get("planner") == "S04":
        from evenfield.decision.scenarios import make_s04

        _, planner_inp = make_s04(farm)
    sw = pd.read_csv(
        PROJECT_ROOT / "data" / "v2" / "weather" / "pilot_hourly_shortwave.csv", index_col=0, parse_dates=True
    )
    cfg = rp.ReplayConfig(
        label=spec["label"],
        start=spec["start"],
        end=spec["end"],
        cadence=spec["cadence"],
        energy=spec["energy"],
        canal=bool(spec.get("canal") or spec.get("overrides", {}).get("_canal")),
        policies=tuple(spec["policies"]),
        n_scen=spec["n_scen"],
        maturity=spec["maturity"],
        record_patches=tuple(spec.get("record_patches", ())),
        seed=int(spec.get("seed", 2026)),
    )
    res = rp.run_replay(
        farm,
        fu,
        states,
        a,
        cfg,
        WeatherSampler(build_library()),
        etcs,
        planner_inp=planner_inp,
        shortwave=sw["shortwave_radiation"],
        log=lambda m: print(m, flush=True),
    )
    rates = rp.energy_rates(cfg.energy, a)
    out = {"spec": spec, "seconds": round(time.perf_counter() - t, 1), "b5_chosen": res["b5_chosen"], "policies": {}}
    for p, st in res["states"].items():
        out["policies"][p] = {"days": st.days, "totals": rp.totals(st, rates, fu)}
        if p in cfg.record_patches:
            out["policies"][p]["patches"] = np.array(st.patches).round(3).tolist()
    out["acres"] = float(farm.patch_areas_m2().sum() / 4046.8564224)
    out["units"] = fu.unit_ids
    return out


def value_vs_b2(r: dict, price: float) -> dict:
    """Season value of B5 against usual practice (B2), same well and weather."""
    b2, b5 = r["policies"]["B2"]["totals"], r["policies"]["B5"]["totals"]
    acres = r["acres"]
    wheat = b2["wheat_loss_maunds_per_acre"] - b5["wheat_loss_maunds_per_acre"]
    energy = b2["energy_cost_pkr"] - b5["energy_cost_pkr"]
    return {
        "water_m3": b2["water_m3"] - b5["water_m3"],
        "water_pct": 100.0 * (b2["water_m3"] - b5["water_m3"]) / max(b2["water_m3"], 1e-9),
        "diesel_l": b2["fuel_l"] - b5["fuel_l"],
        "energy_pkr": energy,
        "co2_kg": b2["co2_kg"] - b5["co2_kg"],
        "wheat_maunds_per_acre": wheat,
        "wheat_pkr_per_acre": wheat * price,
        "stress_days_avoided": b2["stress_days"] - b5["stress_days"],
        "days_all_units_served_b5": b5["days_all_units_served"],
        "days_all_units_served_b2": b2["days_all_units_served"],
        "rupees_per_acre": wheat * price + energy / acres,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--smoke", action="store_true", help="a few days and few scenarios, to test the pipeline")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--only", nargs="*", default=None, help="job labels to run")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    start, end, maturity = "2025-12-01", "2026-04-08", "2026-04-10"
    if args.smoke:
        start, end = "2026-02-20", "2026-02-24"
    from evenfield.decision.farm import load_farm
    from evenfield.decision.scenarios import make_s04

    farm = load_farm()
    base_states = model_states("base" if not args.smoke else "smoke", None, start, end)
    s04_work, _ = make_s04(farm)
    s04_states = model_states("S04" if not args.smoke else "smoke_S04", s04_work, start, end)
    n_main = 20 if args.smoke else 100
    common = {"start": start, "end": end, "maturity": maturity, "states": str(base_states), "energy": "diesel"}
    jobs = [
        {**common, "label": "main_B5", "policies": ["B5"], "cadence": 1, "n_scen": n_main, "record_patches": ["B5"]},
        {
            **common,
            "label": "main_rules",
            "policies": ["B0", "B1", "B2", "B3", "F"],
            "cadence": 1,
            "n_scen": n_main,
            "record_patches": ["B2"],
        },
        {**common, "label": "main_B4_oracle", "policies": ["B4", "oracle"], "cadence": 1, "n_scen": n_main},
        {
            **common,
            "label": "S04",
            "policies": ["B2", "B5"],
            "cadence": 1,
            "n_scen": n_main,
            "states": str(s04_states),
            "planner": "S04",
        },
        {**common, "label": "S08", "policies": ["B2", "B5"], "cadence": 1, "n_scen": n_main, "energy": "grid"},
        {
            **common,
            "label": "S10",
            "policies": ["B2", "B5"],
            "cadence": 1,
            "n_scen": n_main,
            "overrides": {"diesel_price_pkr_per_l": 314.0 * 1.25},
        },
        # the canal turn is a scenario, not a sensitivity end: the main run has none (M03)
        {
            **common,
            "label": "S11",
            "policies": ["B2", "B5"],
            "cadence": 1,
            "n_scen": n_main,
            "canal": True,
            "overrides": {"canal_turn_hours": 1.5},
        },
        {
            **common,
            "label": "S12",
            "policies": ["B2", "B5"],
            "cadence": 1,
            "n_scen": n_main,
            "canal": True,
            "overrides": {"canal_turn_hours": 12.0},
        },
    ]
    # sampling seeds: usual practice alone (cheap) at ten seeds, EvenField at three, paired by seed (common random
    # numbers), to put a range on the season comparison
    for k in range(1, 11):
        jobs.append(
            {
                **common,
                "label": f"seed{k}_B2",
                "policies": ["B2"],
                "cadence": 1,
                "n_scen": n_main,
                "seed": 2026 + 1000 * k,
            }
        )
    for k in range(1, 4):
        jobs.append(
            {
                **common,
                "label": f"seed{k}_B5",
                "policies": ["B5"],
                "cadence": 1,
                "n_scen": n_main,
                "seed": 2026 + 1000 * k,
            }
        )
    for name, ends in SENSITIVITY.items():
        for side, ov in ends.items():
            jobs.append(
                {
                    **common,
                    "label": f"sens_{name}_{side}",
                    "policies": ["B2", "B5"],
                    "cadence": 1,  # the main run's settings (M04)
                    "n_scen": n_main,
                    "overrides": ov,
                }
            )
    if args.only:
        jobs = [j for j in jobs if j["label"] in args.only]
    results: dict[str, dict] = {}
    t = time.perf_counter()
    with cf.ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(job, j): j["label"] for j in jobs}
        for f in cf.as_completed(futs):
            lab = futs[f]
            try:
                results[lab] = f.result()
                (OUT / "runs").mkdir(exist_ok=True)
                (OUT / "runs" / f"{lab}{'_smoke' if args.smoke else ''}.json").write_text(
                    json.dumps(results[lab]), encoding="utf-8"
                )
                print(
                    f"done {lab} in {results[lab]['seconds']:.0f} s ({time.perf_counter() - t:.0f} s elapsed)",
                    flush=True,
                )
            except Exception as exc:  # keep the other jobs running; the failure is reported
                print(f"FAILED {lab}: {exc!r}", flush=True)
    if args.smoke:
        for lab, r in results.items():
            print(
                lab,
                {
                    p: (v["totals"]["water_m3"], v["totals"]["wheat_loss_maunds_per_acre"])
                    for p, v in r["policies"].items()
                },
            )
        return 0
    print("runs saved; write the season outputs with scripts/season_outputs.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
