"""The week plan of one farm from an issue date: usual practice (B2) and EvenField (B5) for every supply option.

The pilot's ``scripts/run_pilot_week.py`` also scores the other policies, the value of information and the lighter-
first question for its one date. A farm's week keeps what the dashboard shows, for any date in its season:

* **State.** The deployed ensemble (4 fold models, cross-conformal) forecasts the farm's patches on the issue date.
* **Samples.** 400 joint samples of weather, initial depletion and soil (the first 100 drive the optimiser).
* **Plans.** For diesel, grid and solar, each with and without the weekly canal turn: B2 floods every unit once any
  part reaches its stress line; B5 is the stochastic MILP checked by the full simulator.
* **Scoring and actions.** Each plan is scored over the 400 samples, and its farmer actions are listed (unit,
  killas, source, clock times, hours per killa).
* **Coupled forecasts.** The network re-forecasts each patch under B2 and B5, and the samples are coupled to those
  forecasts for the named probabilities (one definition of a stressed unit, M02).

Outputs: ``data/farms/<id>/weeks/<t0>.json`` and ``<t0>_patches.npz``, and registry keys ``week.<t0>.*`` in the
farm's registry.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable

import numpy as np
import pandas as pd

from evenfield.decision import accounting as acc
from evenfield.decision import actions as act
from evenfield.decision import policies as pol
from evenfield.decision.capacity import build_supply
from evenfield.decision.farm import day_state_from_forecast
from evenfield.decision.plan_inputs import issue_time, p_range, season_etc
from evenfield.decision.simulator import surface_state
from evenfield.farms.context import FarmContext
from evenfield.uq import events as ev
from evenfield.uq import joint
from evenfield.uq.names import PROBABILITY_NAMES
from evenfield.uq.weather_samples import WeatherSampler, build_library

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
    out = np.zeros((values.shape[0], 32, 32), dtype=np.float32)
    out[:, farm.rc[:, 0], farm.rc[:, 1]] = values
    return out


def season_dates(ctx: FarmContext) -> tuple[str, str]:
    """The issue dates a week can be planned for: from emergence to the last date water is still given."""
    ph = ctx.phenology()
    a = ctx.assumptions()
    last = pd.Timestamp(ph["maturity_date"]) - pd.Timedelta(days=int(a["irrigation_cutoff_days_before_maturity"]) + 7)
    return ph["emergence_date"], str(last.date())


def auto_dates(ctx: FarmContext) -> list[str]:
    """Three issue dates across the farm's season: three weeks after emergence (around the first watering), the middle
    of the window, and the last date water is still given."""
    first, last = (pd.Timestamp(d) for d in season_dates(ctx))
    early = min(first + pd.Timedelta(days=21), last)
    mid = early + (last - early) / 2
    return sorted({str(d.date()) for d in (early, mid.normalize(), last)})


def paddy_state(ctx: FarmContext, t0: str) -> np.ndarray:
    """(P,) a paddy's water level at the end of ``t0`` in EvenField's own replayed field (docs/crops/DECISIONS.md
    C10): the model learned soils at or below field capacity and has no view of standing water, which the farmer sees."""
    run = json.loads((ctx.root / "season" / "runs" / "B5.json").read_text(encoding="utf-8"))["policies"]["B5"]
    dates = [d["date"] for d in run["days"]]
    i = max((j for j, d in enumerate(dates) if d <= t0), default=0)
    return np.asarray(run["dr"][i], dtype=float)


def run_week(ctx: FarmContext, t0: str, log: Callable[[str], None] = print) -> dict:
    t_start = time.perf_counter()
    a = ctx.assumptions()
    theta = float(a["unit_stress_area_share"])
    farm, fu = ctx.static, ctx.units()
    ph = ctx.phenology()
    maturity = ph["maturity_date"]
    first, last = season_dates(ctx)
    if not first <= t0 <= last:
        raise ValueError(f"{t0} is outside {ctx.farm.name}'s planning season ({first} to {last})")
    etcs = season_etc(farm, str(a["emergence_date"]), maturity)
    fcst = ctx.forecaster("deployed")  # one ensemble for the state and the plan re-forecasts
    aoi = ctx.aoi()
    fc = fcst.forecast(aoi, ctx.data_id, t0)
    t0 = fc.t0  # the latest issue date with a forecast on or before the date asked for
    ds = day_state_from_forecast(farm, fc)
    prefix = f"week.{t0}"
    items: list[dict] = []

    def rec(key: str, value, unit: str, desc: str) -> None:
        items.append({"key": key, "value": value, "unit": unit, "description": desc, "interval": None})

    sampler = WeatherSampler(build_library())
    de0 = surface_state(farm.inp, ds.t0_idx)
    cfg = joint.SampleConfig(
        n_samples=int(a["samples_display"]),
        rho_unit=float(a["within_unit_correlation"]),
        rho_farm=float(a["farm_correlation"]),
        taw_patch_noise_sd=float(a["taw_patch_noise_sd"]),
        p_range=p_range(a),
        seed=2026,
    )
    paddy = ctx.paddy_config()
    plan_farm = farm
    js_b2 = None
    if paddy:  # the replayed field's water level, read to obs_sd_mm; the plans see safe AWD's line (C10)
        from dataclasses import replace

        from scipy.stats import norm

        plan_farm = replace(farm, inp=ctx.planner_inputs())
        dr_state = paddy_state(ctx, t0)
        cap = plan_farm.inp.state_cap(ds.t0_idx)
        dr_state = np.clip(dr_state, 0.0, 0.999 * cap)
        q1 = np.repeat((float(paddy["obs_sd_mm"]) * norm.ppf(joint.TAUS))[None, :], farm.n_patch, axis=0)
        de0 = np.where(dr_state < farm.inp.params["pond_mm"][ds.t0_idx], 0.0, de0)
        js = joint.draw(
            plan_farm.inp, ds.t0_idx, ds.forecast, q1, dr_state, fu.unit_of_patch, sampler, cfg, ds.issue_day
        )
        js = joint.run_physics(plan_farm.inp, js, de0, {"none": None})
        js_b2 = joint.draw(farm.inp, ds.t0_idx, ds.forecast, q1, dr_state, fu.unit_of_patch, sampler, cfg, ds.issue_day)
        js_b2 = joint.run_physics(farm.inp, js_b2, de0, {"none": None})
        b2_line = farm.inp.params["pond_mm"][min(ds.t0_idx + 1, len(farm.inp.days) - 1)] - float(paddy["trigger_mm"])
    else:
        js = joint.draw(
            farm.inp,
            ds.t0_idx,
            ds.forecast,
            ds.q["no_irrigation"][0],
            ds.dr0,
            fu.unit_of_patch,
            sampler,
            cfg,
            ds.issue_day,
        )
        js = joint.run_physics(farm.inp, js, de0, {"none": None})
    s_opt = np.arange(int(a["scenarios_optimiser"]))
    shortwave = ctx.shortwave()
    results: dict = {"t0": t0, "issued": f"{t0}T06:00+05:00", "variants": {}, "meta": {}}
    patch_out: dict[str, dict] = {}
    for energy, canal in VARIANTS:
        vn = vname(energy, canal)
        sup = build_supply(energy, issue_time(t0), a, canal=canal, shortwave=shortwave)
        trig = pol.b2_trigger(js_b2, line=b2_line) if paddy else pol.b2_trigger(js)
        sched = {"B2": pol.b2_usual(trig, sup, fu, a)}
        # on a paddy, the replay's candidates: no plan without the end-of-week value, which lets units pass safe AWD's
        # line at the week's end (C10)
        sched["B5"], _p5, b5info = pol.b5_evenfield(
            js, s_opt, plan_farm, fu, sup, a, etcs, de0, maturity, include_no_terminal=not paddy
        )
        vres: dict = {
            "supply": {
                "energy": energy,
                "canal": canal,
                "pump_hours_available": float((sup.pump_m3h > 0).sum()),
                "canal_hours": float((sup.canal_m3h > 0).sum()),
                "rated_m3h": sup.rates.rated_m3h,
            },
            "policies": {},
            "b5_candidates_pkr": {k: round(v, 0) for k, v in b5info["candidate_costs_pkr"].items()},
            "b5_chosen": b5info["chosen"],
        }
        for name in ("B2", "B5"):
            sc = sched[name]
            exp = acc.score(f"{vn}:{name}", sc, sup, fu, plan_farm, js, a, etcs, de0)
            apps, _ = act.killa_applications(
                sc, sup, fu, float(a["min_gross_mm_per_irrigation"]), float(a["max_gross_mm_per_day"])
            )
            vres["policies"][name] = {
                "expected": exp,
                "actions": act.action_blocks(apps, sup, fu),
                "solver": {"method": sc.method, "status": sc.status, "seconds": round(sc.solve_seconds, 1)},
            }
            for m, unit in METRICS.items():
                rec(f"{prefix}.{vn}.{name}.{m}", exp[m], unit, f"{ctx.farm.name}, week from {t0}, {vn}, {name}: {m}")
        b2, b5 = vres["policies"]["B2"]["expected"], vres["policies"]["B5"]["expected"]
        for m, v in {
            "water_m3": b2["water_applied_m3"] - b5["water_applied_m3"],
            "pkr": b2["energy_cost_pkr"] - b5["energy_cost_pkr"],
            "wheat_maunds_per_acre": b2["wheat_loss_maunds_per_acre"] - b5["wheat_loss_maunds_per_acre"],
            "stress_days_avoided": b2["stress_days"] - b5["stress_days"],
        }.items():
            rec(f"{prefix}.{vn}.b5_vs_b2.{m}", round(float(v), 4), "", f"week from {t0}, {vn}: B2 minus B5 ({m})")
        rec(f"{prefix}.{vn}.B5.chosen", b5info["chosen"], "", "candidate plan chosen by the full simulator")
        # re-forecast every patch under B2 and B5 (net infiltrated depth; issue-day water folded into lead 1)
        for name in ("B2", "B5"):
            if paddy:  # no network re-forecast of standing water: the simulator's own samples (C10)
                coupled = js.physics[f"{vn}:{name}"]
            else:
                net, _, _ = acc.plan_net(sched[name], sup, fu, a)
                lead_net = net[1:].copy()
                lead_net[0] += net[0]
                pf = fcst.forecast(aoi, ctx.data_id, t0, plan_mm=to_grid(farm, lead_net))
                q = pf.dr_q["prescription"][:, farm.rc[:, 0], farm.rc[:, 1], :]
                coupled = joint.ecc(q, js.physics[f"{vn}:{name}"])
            summ = ev.summarise(coupled, js.raw, fu.unit_of_patch, theta=theta)
            patch_out[f"{vn}:{name}"] = {
                "median_dr": np.median(coupled, 0),
                "patch_p": summ.patch_stress_probability,
                "summary": summ,
            }
        results["variants"][vn] = vres
        log(
            f"{ctx.farm.id} {t0} {vn:18s} B5 {sched['B5'].status} | water B2 {b2['water_applied_m3']:.0f} "
            f"B5 {b5['water_applied_m3']:.0f} m3 | Rs B2 {b2['energy_cost_pkr']:.0f} B5 {b5['energy_cost_pkr']:.0f}"
        )
    none_coupled = js.physics["none"] if paddy else joint.ecc(ds.q["no_irrigation"], js.physics["none"])
    patch_out["B0"] = {
        "median_dr": np.median(none_coupled, 0),
        "patch_p": ev.patch_stress_probability(none_coupled, js.raw),
        "summary": ev.summarise(none_coupled, js.raw, fu.unit_of_patch, theta=theta),
    }

    probs = []
    labels = [("B0", "B0")] + [
        (f"{vname(e, c)}:{p}", p if vname(e, c) == "diesel" else f"{vname(e, c)}.{p}")
        for e, c in VARIANTS
        for p in ("B2", "B5")
    ]
    for plan_key, label in labels:
        summ = patch_out[plan_key]["summary"]
        assert np.all(summ.any_patch_stressed >= summ.unit_stressed - 1e-12)
        for li in range(7):
            for u, uid in enumerate(fu.unit_ids):
                for nm in ("unit_stressed", "unit_average_stressed", "any_patch_stressed"):
                    v = round(float(getattr(summ, nm)[li, u]), 4)
                    key = f"{prefix}.prob.{label}.{nm}.{uid}.d{li + 1}"
                    rec(key, v, "", PROBABILITY_NAMES[nm]["en"] + f" ({label}, {uid}, day {li + 1})")
                    probs.append(
                        {"name": nm, "plan": label, "unit_id": uid, "lead_day": li + 1, "value": v, "registry_key": key}
                    )
            for nm in ("share_of_field_stressed", "field_average_stressed"):
                v = round(float(getattr(summ, nm)[li]), 4)
                key = f"{prefix}.prob.{label}.{nm}.d{li + 1}"
                rec(key, v, "", PROBABILITY_NAMES[nm]["en"] + f" ({label}, day {li + 1})")
                probs.append(
                    {"name": nm, "plan": label, "unit_id": None, "lead_day": li + 1, "value": v, "registry_key": key}
                )
        for u, uid in enumerate(fu.unit_ids):
            dist = [round(float(x), 4) for x in summ.days_until_first_stress[:, u]]
            key = f"{prefix}.prob.{label}.days_until_first_stress.{uid}"
            rec(key, dist, "", PROBABILITY_NAMES["days_until_first_stress"]["en"] + f" ({label}, {uid})")
            probs.append(
                {
                    "name": "days_until_first_stress",
                    "plan": label,
                    "unit_id": uid,
                    "lead_day": None,
                    "value": dist,
                    "registry_key": key,
                }
            )
    results["probabilities"] = probs
    results["raw_mm_patch"] = np.median(js.raw, 0).round(1).tolist()
    results["dr0"] = np.round(dr_state if paddy else ds.dr0, 1).tolist()
    results["taw"] = np.round(plan_farm.inp.state_cap(ds.t0_idx) if paddy else ds.taw, 1).tolist()
    results["meta"] = {
        "n_samples": js.n_samples,
        "n_scenarios_optimiser": len(s_opt),
        "units": fu.unit_ids,
        "unit_acres": (fu.unit_area_m2 / 4046.8564224).round(2).tolist(),
        "season_etc_mm": etcs,
        "model": ds.source,
        "seconds": round(time.perf_counter() - t_start, 1),
    }
    out = ctx.root / "weeks"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{t0}.json").write_text(json.dumps(results, default=float), encoding="utf-8")
    np.savez_compressed(
        out / f"{t0}_patches.npz",
        rc=farm.rc,
        unit_of_patch=fu.unit_of_patch,
        **{f"{k.replace(':', '__')}__median_dr": v["median_dr"] for k, v in patch_out.items()},
        **{f"{k.replace(':', '__')}__patch_p": v["patch_p"] for k, v in patch_out.items()},
    )
    ctx.registry().record_many(items, run_id=f"farm-week-{ctx.farm.id}-{t0}", config=a.as_config())
    log(f"{ctx.farm.id} week {t0}: {len(items)} registry items in {time.perf_counter() - t_start:.0f} s")
    return results
