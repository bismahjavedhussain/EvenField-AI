"""The pilot week from 10 March 2026 (v2, WP5).

For each supply variant (diesel 24 h, grid 8 h/day, solar by archive irradiance; each with and without the
weekly canal turn):
* **Plans.** B0-B5 and the oracle.
* **Scoring.** The full FAO-56 simulator over 400 joint samples (expected values) and over the actual outcome
  (realised values: the weather that happened and the reanalysis state).
* **Farmer actions.** Unit, killas, source, clock times and hours per killa.

For the main (diesel) variant only:
* **Value of uncertainty.** EVPI (B5 against wait-and-see solutions) and VSS (B4's plan evaluated over the
  scenarios against B5).
* **The farmer's question.** Lighter irrigation everywhere first, or full refills one unit at a time.

For B2 and B5 in every variant, the network re-forecasts each patch with the plan as net infiltrated depth, and
the joint probabilities are coupled to those forecasts. Results go to the registry under ``pilot.*`` and to
``data/v2/pilot/``.
"""

from __future__ import annotations

import json
import sys
import time

import numpy as np
import pandas as pd

from evenfield.api.main import load_conformal
from evenfield.core.config import PROJECT_ROOT
from evenfield.decision import accounting as acc
from evenfield.decision import actions as act
from evenfield.decision import policies as pol
from evenfield.decision.capacity import build_supply
from evenfield.decision.farm import PILOT_ID, day_state_from_analysis, load_farm
from evenfield.decision.plan_inputs import farm_units, issue_time, season_etc
from evenfield.decision.scheduler import solve
from evenfield.decision.simulator import surface_state
from evenfield.engine.field_forecast import FieldForecaster
from evenfield.registry import Assumptions, Registry
from evenfield.uq import events as ev
from evenfield.uq import joint
from evenfield.uq.names import PROBABILITY_NAMES
from evenfield.uq.weather_samples import WeatherSampler, build_library

OUT = PROJECT_ROOT / "data" / "v2" / "pilot"
T0 = "2026-03-10"
MATURITY = "2026-04-10"
VARIANTS = [(e, c) for c in (False, True) for e in ("diesel", "grid", "solar")]
METRICS = {
    "wheat_loss_maunds_per_acre": "maund/acre",
    "wheat_loss_pkr_per_acre": "PKR/acre",
    "stress_days": "d",
    "water_applied_m3": "m3",
    "water_stored_m3": "m3",
    "water_lost_m3": "m3",
    "pump_hours": "h",
    "fuel_l": "L",
    "energy_kwh": "kWh",
    "energy_cost_pkr": "PKR",
    "co2_kg": "kg",
    "all_units_served": "",
    "end_depletion_mm": "mm",
}


def vname(energy: str, canal: bool) -> str:
    return f"{energy}_with_canal" if canal else energy


def to_grid(farm, values: np.ndarray) -> np.ndarray:
    """(L, P) patch values -> (L, 32, 32) model grid (zeros outside the field)."""
    out = np.zeros((values.shape[0], 32, 32), dtype=np.float32)
    out[:, farm.rc[:, 0], farm.rc[:, 1]] = values
    return out


def unit_band(samples: np.ndarray, js, fu) -> dict:
    """Per-unit depletion bands (5, 50, 95 %) by lead day from joint samples, with the unit's RAW and TAW."""
    um = np.stack([samples[..., fu.unit_of_patch == u].mean(-1) for u in range(fu.n_units)], -1)  # (M, 7, U)
    raw = np.stack([js.raw[..., fu.unit_of_patch == u].mean(-1) for u in range(fu.n_units)], -1)
    taw = np.stack([js.taw[..., fu.unit_of_patch == u].mean(-1) for u in range(fu.n_units)], -1)
    return {
        "p05": np.percentile(um, 5, axis=0).T,
        "p50": np.percentile(um, 50, axis=0).T,
        "p95": np.percentile(um, 95, axis=0).T,
        "raw": np.median(raw, 0).T,
        "taw": np.median(taw, 0).T,
    }


def saved_facts(results: dict) -> list[dict]:
    """Registry items read off a finished pilot run: the rain forecast and outcome by day, and B5's candidate costs
    and choice per variant (docs/v2/DECISIONS.md, D30). Also recorded from a saved run with --record-saved."""
    items: list[dict] = []
    w = results["weather"]
    for i in range(7):
        items.append(
            {
                "key": f"pilot.weather.forecast_rain_mm.d{i + 1}",
                "value": w["rain_mm"][i],
                "unit": "mm",
                "description": f"issued rain forecast for day {i + 1} (ECMWF as issued)",
                "interval": None,
            }
        )
        items.append(
            {
                "key": f"pilot.weather.actual_rain_mm.d{i + 1}",
                "value": w["actual_rain_mm"][i],
                "unit": "mm",
                "description": f"rain that fell on day {i + 1} (reanalysis forcing)",
                "interval": None,
            }
        )
    for vn, v in results["variants"].items():
        costs = v.get("b5_candidates_pkr") or {}
        for name, c in costs.items():
            items.append(
                {
                    "key": f"pilot.b5_candidates.{vn}.{name}",
                    "value": round(float(c), 0),
                    "unit": "PKR",
                    "description": f"{vn}: expected cost of B5 candidate {name} (simulator, farm-week)",
                    "interval": None,
                }
            )
        if costs:
            items.append(
                {
                    "key": f"pilot.b5_chosen.{vn}",
                    "value": v.get("b5_chosen") or min(costs, key=costs.get),
                    "unit": "",
                    "description": f"{vn}: the candidate B5 issued (lowest expected cost)",
                    "interval": None,
                }
            )
    return items


def main() -> int:
    if "--record-saved" in sys.argv:  # record the saved run's facts without re-running the week
        a = Assumptions()
        saved = json.loads((OUT / "pilot_week.json").read_text(encoding="utf-8"))
        facts = saved_facts(saved)
        Registry().record_many(facts, run_id=f"pilot-week-facts-{time.strftime('%Y%m%dT%H%M%S')}", config=a.as_config())
        print(f"recorded {len(facts)} registry items from the saved run")
        return 0
    t_start = time.perf_counter()
    a = Assumptions()
    theta = float(a["unit_stress_area_share"])  # one definition of a stressed unit (M02)
    reg = Registry()
    run_id = f"pilot-week-{time.strftime('%Y%m%dT%H%M%S')}"
    items: list[dict] = []

    def rec(key: str, value, unit: str, desc: str, interval=None) -> None:
        items.append({"key": key, "value": value, "unit": unit, "description": desc, "interval": interval})

    farm = load_farm()
    ds = day_state_from_analysis(farm, T0)
    fu = farm_units(farm, int(a["irrigation_units_k"]))
    etcs = season_etc(farm, str(a["emergence_date"]), MATURITY)
    rec("pilot.season_etc_mm", round(etcs, 1), "mm", "seasonal unstressed crop ET of the farm, sowing to maturity")
    sampler = WeatherSampler(build_library())
    de0 = surface_state(farm.inp, ds.t0_idx)
    cfg = joint.SampleConfig(
        n_samples=int(a["samples_display"]),
        rho_unit=float(a["within_unit_correlation"]),
        rho_farm=float(a["farm_correlation"]),
        taw_patch_noise_sd=float(a["taw_patch_noise_sd"]),
        p_range=tuple(a.meta("p_table_wheat").range),
        seed=2026,
    )
    js = joint.draw(
        farm.inp, ds.t0_idx, ds.forecast, ds.q["no_irrigation"][0], ds.dr0, fu.unit_of_patch, sampler, cfg, ds.issue_day
    )
    js = joint.run_physics(farm.inp, js, de0, {"none": None})
    s_opt = np.arange(int(a["scenarios_optimiser"]))  # optimiser scenarios: the first 100 of the 400

    # deterministic (B4) and truth (oracle, realised scoring) single-sample sets
    jd = joint.run_physics(
        farm.inp, pol.deterministic_samples(js, ds.forecast, ds.dr0, float(a["p_table_wheat"])), de0, {"none": None}
    )
    t = ds.t0_idx
    actual = np.stack([farm.inp.et0[t + 1 : t + 8], farm.inp.precip[t + 1 : t + 8]], axis=1)
    jt = pol.deterministic_samples(js, actual, farm.inp.dr_det[t], float(a["p_table_wheat"]))
    jt = joint.run_physics(farm.inp, jt, de0, {"none": None}, canopy="actual")
    lead_dates = [str((pd.Timestamp(T0) + pd.Timedelta(days=i)).date()) for i in range(1, 8)]
    sw = pd.read_csv(OUT.parents[1] / "v2" / "weather" / "pilot_hourly_shortwave.csv", index_col=0, parse_dates=True)
    shortwave = sw["shortwave_radiation"]

    results: dict = {"t0": T0, "issued": f"{T0}T06:00+05:00", "variants": {}, "meta": {}}
    fcst = FieldForecaster(conformal=load_conformal())
    from evenfield.api.service import FieldService  # the field record and AOI of the pilot

    svc = FieldService(forecaster=None)
    aoi = svc.aoi(PILOT_ID)
    patch_out: dict[str, dict] = {}
    for energy, canal in VARIANTS:
        vn = vname(energy, canal)
        sup = build_supply(energy, issue_time(T0), a, canal=canal, shortwave=shortwave)
        canal_lead = int(sup.day[np.argmax(sup.canal_m3h > 0)]) if canal and sup.canal_m3h.any() else None
        sched = {"B0": pol.empty_schedule(sup, fu.n_units)}
        sched["B1"], _ = pol.b1_calendar(T0, sup, fu, a)
        sched["B2"] = pol.b2_usual(pol.b2_trigger(js), sup, fu, a)
        sched["B3"], _v1 = pol.b3_v1_rule(
            ds.q["no_irrigation"],
            ds.dr0,
            ds.taw,
            ds.raw,
            lead_dates,
            sup,
            fu,
            a,
            max(canal_lead, 1) if canal_lead is not None else None,
        )
        sched["B4"], _ = pol.solve_policy(jd, np.array([0]), fu, sup, a, etcs, maturity=MATURITY)
        sched["B5"], _prob5, b5info = pol.b5_evenfield(js, s_opt, farm, fu, sup, a, etcs, de0, MATURITY)
        sched["oracle"], _ = pol.solve_policy(jt, np.array([0]), fu, sup, a, etcs, maturity=MATURITY)
        vres: dict = {
            "supply": {
                "energy": energy,
                "canal": canal,
                "pump_hours_available": float((sup.pump_m3h > 0).sum()),
                "canal_hours": float((sup.canal_m3h > 0).sum()),
                "rated_m3h": sup.rates.rated_m3h,
            },
            "policies": {},
        }
        for name, sc in sched.items():
            key = f"{vn}:{name}"
            exp = acc.score(key, sc, sup, fu, farm, js, a, etcs, de0)
            real = acc.score(key, sc, sup, fu, farm, jt, a, etcs, de0, canopy="actual")
            apps, _ = act.killa_applications(
                sc, sup, fu, float(a["min_gross_mm_per_irrigation"]), float(a["max_gross_mm_per_day"])
            )
            vres["policies"][name] = {
                "expected": exp,
                "realised": real,
                "actions": act.action_blocks(apps, sup, fu),
                "solver": {
                    "method": sc.method,
                    "status": sc.status,
                    "seconds": round(sc.solve_seconds, 1),
                    "gap": sc.mip_gap,
                    "parts": sc.parts,
                },
            }
            for m, unit in METRICS.items():
                rec(f"pilot.{vn}.{name}.{m}", exp[m], unit, f"pilot week, {vn} well, {name}: {m} (expected)")
                rec(f"pilot.{vn}.{name}.realised.{m}", real[m], unit, f"pilot week, {vn}, {name}: {m} (realised)")
            if name not in ("B2", "B5"):
                for d in (js, jt):
                    for store in (d.physics, d.etc, d.etp, d.deep_percolation, d.dp_day0):
                        store.pop(key, None)
        b2, b5 = vres["policies"]["B2"]["expected"], vres["policies"]["B5"]["expected"]
        diffs = {
            "water_m3": b2["water_applied_m3"] - b5["water_applied_m3"],
            "diesel_l": b2["fuel_l"] - b5["fuel_l"],
            "kwh": b2["energy_kwh"] - b5["energy_kwh"],
            "pkr": b2["energy_cost_pkr"] - b5["energy_cost_pkr"],
            "co2_kg": b2["co2_kg"] - b5["co2_kg"],
            "wheat_maunds_per_acre": b2["wheat_loss_maunds_per_acre"] - b5["wheat_loss_maunds_per_acre"],
            "wheat_pkr_per_acre": b2["wheat_loss_pkr_per_acre"] - b5["wheat_loss_pkr_per_acre"],
            "stress_days_avoided": b2["stress_days"] - b5["stress_days"],
            "end_depletion_mm": b5["end_depletion_mm"] - b2["end_depletion_mm"],
        }
        vres["b5_vs_b2"] = diffs
        for m, v in diffs.items():
            rec(
                f"pilot.{vn}.b5_vs_b2.{m}",
                round(float(v), 4),
                "",
                f"pilot week, {vn}: B2 minus B5 ({m}; positive favours B5)",
            )
            if vn == "diesel":
                rec(f"pilot.b5_vs_b2.{m}", round(float(v), 4), "", f"pilot week, diesel well: B2 minus B5 ({m})")
        rec(f"pilot.{vn}.B5.solve_seconds", round(b5info["milp_seconds"], 1), "s", "MILP solve time, 100 scenarios")
        rec(f"pilot.{vn}.B5.status", b5info["milp_status"], "", "MILP status")
        rec(f"pilot.{vn}.B5.chosen", b5info["chosen"], "", "candidate plan chosen by the full simulator")
        vres["b5_candidates_pkr"] = {k: round(v, 0) for k, v in b5info["candidate_costs_pkr"].items()}
        vres["b5_chosen"] = b5info["chosen"]

        # re-forecast each patch under B2 and B5 (net infiltrated depth; issue-day water folded into lead 1)
        for name in ("B2", "B5"):
            net, _, _ = acc.plan_net(sched[name], sup, fu, a)
            lead_net = net[1:].copy()
            lead_net[0] += net[0]
            fc = fcst.forecast(aoi, PILOT_ID, T0, plan_mm=to_grid(farm, lead_net))
            q = fc.dr_q["prescription"][:, farm.rc[:, 0], farm.rc[:, 1], :]
            coupled = joint.ecc(q, js.physics[f"{vn}:{name}"])
            summ = ev.summarise(coupled, js.raw, fu.unit_of_patch, theta=theta)
            patch_out[f"{vn}:{name}"] = {
                "median_dr": np.median(coupled, 0),
                "patch_p": summ.patch_stress_probability,
                "summary": summ,
                "unit_band": unit_band(coupled, js, fu),
                "gross_mm": np.round(sched[name].g, 1),
            }
        sched_none_coupled = joint.ecc(ds.q["no_irrigation"], js.physics["none"])
        if vn == "diesel":
            patch_out["B0"] = {
                "median_dr": np.median(sched_none_coupled, 0),
                "patch_p": ev.patch_stress_probability(sched_none_coupled, js.raw),
                "summary": ev.summarise(sched_none_coupled, js.raw, fu.unit_of_patch, theta=theta),
                "unit_band": unit_band(sched_none_coupled, js, fu),
                "gross_mm": np.zeros((fu.n_units, sup.n_days)),
            }
            # EVPI: wait-and-see over the optimiser scenarios; VSS: B4's plan over the same scenarios
            # all on one objective: surrogate loss + terminal value + energy, water price and switching
            ws = []
            for s_i in s_opt:
                ps = pol.schedule_problem(js, np.array([s_i]), fu, sup, a, etcs, maturity=MATURITY)
                sol = solve(ps)
                ws.append(float(pol.evaluate_surrogate(ps, sol.g, sol.x)[0]))
            milp = b5info["candidates"]["milp"]
            prob_all = pol.schedule_problem(js, s_opt, fu, sup, a, etcs, maturity=MATURITY)
            # the stochastic MILP may stop at its time limit, so the recourse value is the best surrogate cost among
            # every plan evaluated on the same scenarios (its candidates and B4's plan): an upper bound on the optimum
            evaluated = {**{f"B5 candidate {k}": v for k, v in b5info["candidates"].items()}, "B4": sched["B4"]}
            costs = {k: float(pol.evaluate_surrogate(prob_all, v.g, v.x).mean()) for k, v in evaluated.items()}
            best = min(costs, key=costs.get)
            rp = costs[best]
            eev = costs["B4"]
            ws_mean = float(np.mean(ws))
            rec(
                "pilot.evpi_pkr",
                round(rp - ws_mean, 0),
                "PKR",
                "expected value of perfect information, upper bound: best evaluated plan minus the wait-and-see mean",
            )
            rec(
                "pilot.vss_pkr",
                round(eev - rp, 0),
                "PKR",
                "value of the stochastic solution, lower bound: B4's plan minus the best evaluated plan (surrogate)",
            )
            rec("pilot.rp_best_plan", best, "", "the evaluated plan with the lowest surrogate cost over the scenarios")
            rec(
                "pilot.milp_excess_pkr",
                round(costs["B5 candidate milp"] - rp, 0),
                "PKR",
                "how far the stochastic MILP's own plan is above the best evaluated plan on its objective",
            )
            rec("pilot.milp_status", milp.status, "", "solver status of the stochastic MILP in the pilot week (diesel)")
            rec(
                "pilot.vss_wheat_maunds_per_acre",
                round(
                    vres["policies"]["B4"]["expected"]["wheat_loss_maunds_per_acre"] - b5["wheat_loss_maunds_per_acre"],
                    4,
                ),
                "maund/acre",
                "B4 minus B5 expected wheat loss in the full simulator",
            )
            acres_f = fu.unit_area_m2.sum() / 4046.8564224
            milp_sim = acc.score("gap:milp", milp, sup, fu, farm, js, a, etcs, de0)["wheat_loss_maunds_per_acre"]
            rec(
                "pilot.surrogate_gap_maunds_per_acre",
                round(milp.parts["expected_loss_maunds"] / acres_f - milp_sim, 4),
                "maund/acre",
                "MILP surrogate minus full-simulator expected loss for the stochastic MILP plan",
            )
            results["meta"] |= {"evpi_pkr": rp - ws_mean, "rp": rp, "ws": ws_mean, "eev": eev, "rp_costs": costs}
            # the farmer's question: lighter irrigation first, or full refills one unit at a time
            unit_risk = np.asarray(patch_out["B0"]["summary"].unit_stressed).max(0)
            urgency = list(np.argsort(-unit_risk))
            gmin, dmax = float(a["min_gross_mm_per_irrigation"]), float(a["max_gross_mm_per_day"])
            light = pol.sequential_schedule(
                sup, [(u, gmin) for u in urgency] + [(u, dmax - gmin) for u in urgency], fu, 0, "lighter first"
            )
            full = pol.sequential_schedule(sup, [(u, dmax) for u in urgency], fu, 0, "full refill")
            q_res = {}
            for nm, sc in (("lighter_first", light), ("full_refill", full)):
                q_res[nm] = acc.score(f"q:{nm}", sc, sup, fu, farm, js, a, etcs, de0)
                for m in ("wheat_loss_maunds_per_acre", "stress_days", "water_applied_m3", "energy_cost_pkr"):
                    rec(
                        f"pilot.{nm}.{m}", q_res[nm][m], METRICS[m], f"pilot week, diesel: {nm.replace('_', ' ')} ({m})"
                    )
            better = min(
                q_res,
                key=lambda k: (
                    q_res[k]["wheat_loss_maunds_per_acre"]
                    + q_res[k]["energy_cost_pkr"]
                    / float(a["wheat_price_pkr_per_maund"])
                    / (fu.unit_area_m2.sum() / 4046.8564224)
                ),
            )
            rec("pilot.light_vs_full.better", better, "", "lower expected wheat loss plus energy cost per acre")
            results["light_vs_full"] = {
                "lighter_first": q_res["lighter_first"],
                "full_refill": q_res["full_refill"],
                "better": better,
                "urgency_order": [fu.unit_ids[u] for u in urgency],
            }
        results["variants"][vn] = vres
        loss = {k: vres["policies"][k]["expected"]["wheat_loss_maunds_per_acre"] for k in ("B0", "B2", "B5")}
        print(
            f"{vn:18s} B5 {sched['B5'].status} {sched['B5'].solve_seconds:.0f}s | loss md/ac "
            + " ".join(f"{k} {v:.3f}" for k, v in loss.items())
            + f" | water B2 {b2['water_applied_m3']:.0f} B5 {b5['water_applied_m3']:.0f} m3"
            + f" | Rs B2 {b2['energy_cost_pkr']:.0f} B5 {b5['energy_cost_pkr']:.0f}",
            flush=True,
        )

    # named probabilities for the snapshot (diesel plans; B0 = forecast if un-irrigated)
    probs = []
    plan_labels = [("B0", "B0")] + [
        (f"{vname(e, c)}:{p}", p if vname(e, c) == "diesel" else f"{vname(e, c)}.{p}")
        for e, c in VARIANTS
        for p in ("B2", "B5")
    ]
    for plan_key, label in plan_labels:
        summ = patch_out[plan_key]["summary"]
        for li in range(7):
            for u, uid in enumerate(fu.unit_ids):
                for nm in ("unit_stressed", "unit_average_stressed", "any_patch_stressed"):
                    v = float(getattr(summ, nm)[li, u])
                    key = f"pilot.prob.{label}.{nm}.{uid}.d{li + 1}"
                    rec(key, round(v, 4), "", PROBABILITY_NAMES[nm]["en"] + f" ({label}, {uid}, day {li + 1})")
                    probs.append(
                        {
                            "name": nm,
                            "plan": label,
                            "unit_id": uid,
                            "lead_day": li + 1,
                            "value": round(v, 4),
                            "registry_key": key,
                        }
                    )
            for nm in ("share_of_field_stressed", "field_average_stressed"):
                v = float(getattr(summ, nm)[li])
                key = f"pilot.prob.{label}.{nm}.d{li + 1}"
                rec(key, round(v, 4), "", PROBABILITY_NAMES[nm]["en"] + f" ({label}, day {li + 1})")
                probs.append(
                    {
                        "name": nm,
                        "plan": label,
                        "unit_id": None,
                        "lead_day": li + 1,
                        "value": round(v, 4),
                        "registry_key": key,
                    }
                )
        for u, uid in enumerate(fu.unit_ids):
            dist = summ.days_until_first_stress[:, u]
            key = f"pilot.prob.{label}.days_until_first_stress.{uid}"
            rec(
                key,
                [round(float(x), 4) for x in dist],
                "",
                PROBABILITY_NAMES["days_until_first_stress"]["en"] + f" ({label}, {uid})",
            )
            probs.append(
                {
                    "name": "days_until_first_stress",
                    "plan": label,
                    "unit_id": uid,
                    "lead_day": None,
                    "value": [round(float(x), 4) for x in dist],
                    "registry_key": key,
                }
            )
        key = f"pilot.prob.{label}.expected_stress_days"
        rec(
            key,
            round(summ.expected_stress_days, 4),
            "d",
            PROBABILITY_NAMES["expected_stress_days"]["en"] + f" ({label})",
        )
        probs.append(
            {
                "name": "expected_stress_days",
                "plan": label,
                "unit_id": None,
                "lead_day": None,
                "value": round(summ.expected_stress_days, 4),
                "registry_key": key,
            }
        )
        # identity checks recorded alongside (they hold by construction)
        assert np.all(summ.any_patch_stressed >= summ.unit_average_stressed - 1e-12)
        assert np.all(summ.any_patch_stressed >= summ.unit_stressed - 1e-12)
        assert np.allclose(summ.share_of_field_stressed, summ.patch_stress_probability.mean(1))
    results["probabilities"] = probs
    results["water_balance"] = {
        k.replace(":", "__"): {kk: np.asarray(vv).round(1).tolist() for kk, vv in v["unit_band"].items()}
        | {"gross_mm": np.asarray(v["gross_mm"]).round(1).tolist()}
        for k, v in patch_out.items()
    }
    results["weather"] = {
        "et0_mm": ds.forecast[:, 0].round(2).tolist(),
        "rain_mm": ds.forecast[:, 1].round(1).tolist(),
        "p_rain_1mm": (js.weather[..., 1] >= 1.0).mean(0).round(3).tolist(),
        "rain_p05": np.percentile(js.weather[..., 1], 5, axis=0).round(1).tolist(),
        "rain_p95": np.percentile(js.weather[..., 1], 95, axis=0).round(1).tolist(),
        "actual_et0_mm": actual[:, 0].round(2).tolist(),
        "actual_rain_mm": actual[:, 1].round(1).tolist(),
        "source": "ECMWF IFS 0.25 deg as issued (Open-Meteo Previous Runs); samples: analog + Schaake shuffle",
    }
    for li in range(7):
        rec(
            f"pilot.weather.p_rain_1mm.d{li + 1}",
            round(float((js.weather[:, li, 1] >= 1.0).mean()), 4),
            "",
            f"chance of at least 1 mm of rain on day {li + 1} (joint weather samples)",
        )
    results["raw_mm_patch"] = np.median(js.raw, 0).round(1).tolist()
    results["meta"] |= {
        "n_samples": js.n_samples,
        "n_scenarios_optimiser": len(s_opt),
        "units": fu.unit_ids,
        "unit_acres": (fu.unit_area_m2 / 4046.8564224).round(2).tolist(),
        "weather": js.info["weather"],
        "season_etc_mm": etcs,
        "seconds": round(time.perf_counter() - t_start, 1),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pilot_week.json").write_text(json.dumps(results, default=float), encoding="utf-8")
    np.savez_compressed(
        OUT / "pilot_patches.npz",
        rc=farm.rc,
        unit_of_patch=fu.unit_of_patch,
        **{f"{k.replace(':', '__')}__median_dr": v["median_dr"] for k, v in patch_out.items()},
        **{f"{k.replace(':', '__')}__patch_p": v["patch_p"] for k, v in patch_out.items()},
    )
    items += saved_facts(results)
    reg.record_many(items, run_id=run_id, config=a.as_config())
    print(f"recorded {len(items)} registry items; {time.perf_counter() - t_start:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
