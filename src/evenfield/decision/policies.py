"""The irrigation policies compared in v2 (WP5), on the same pump, canal turn and information.

* **B0** does nothing.
* **B1** is the Punjab stage calendar: when an irrigation day (days after sowing) falls in the horizon, it
  floods every unit with 75 mm gross, head to tail.
* **B2** is usual practice: it floods every unit with 75 mm gross, head to tail, as soon as any part of the
  field needs water (any patch has P(Dr > RAW) >= 0.5 by the next day), on the same pump.
* **B3** is the v1 rule: :func:`~evenfield.engine.prescription_engine.prescribe_field` on unit forecasts
  (quantile-averaged), served in v1's urgency order.
* **B4** is a deterministic MILP on the forecast as issued, the median initial state and the prior-mean soil.
* **B5** is EvenField's stochastic MILP over the joint samples.
* **The oracle** knows the outcome (actual weather, the reanalysis state). It is used only for comparison.

In the sequential plans the pump and canal pour water into a queue of (unit, gross depth) in service order.
"""

from __future__ import annotations

from dataclasses import asdict

import numpy as np
import pandas as pd

from evenfield.decision.capacity import Supply
from evenfield.decision.plan_inputs import FarmUnits, schedule_problem, unit_mean
from evenfield.decision.scheduler import Schedule, ScheduleProblem, solve
from evenfield.engine.prescription_engine import (
    EmissionFactors,
    Policy,
    Prices,
    PumpProfile,
    ZoneForecast,
    prescribe_field,
)
from evenfield.registry.assumptions import Assumptions
from evenfield.uq.joint import JointSamples


def empty_schedule(supply: Supply, n_units: int) -> Schedule:
    n_h = supply.n_hours
    return Schedule(
        np.zeros((n_units, n_h)), np.zeros((n_units, n_h)), np.zeros((n_units, supply.n_days)), "rule", "no irrigation"
    )


def daily_depth(x: np.ndarray, y: np.ndarray, supply: Supply, area: np.ndarray) -> np.ndarray:
    g = np.zeros((x.shape[0], supply.n_days))
    for d in range(supply.n_days):
        sel = supply.day == d
        g[:, d] = (
            1000.0 * ((x[:, sel] * supply.pump_m3h[sel]).sum(1) + (y[:, sel] * supply.canal_m3h[sel]).sum(1)) / area
        )
    return g


def sequential_schedule(
    supply: Supply, queue: list[tuple[int, float]], fu: FarmUnits, start_hour: int = 0, method: str = "rule"
) -> Schedule:
    """Pump and canal serve the queue head until its volume (gross mm x unit area) is delivered."""
    n_u, n_h = fu.n_units, supply.n_hours
    x, y = np.zeros((n_u, n_h)), np.zeros((n_u, n_h))
    todo = [(u, mm * fu.unit_area_m2[u] / 1000.0) for u, mm in queue if mm > 0]
    for h in range(start_hour, n_h):
        if not todo:
            break
        u, vol = todo[0]
        if supply.canal_m3h[h] > 0:
            y[u, h] = 1.0
            vol -= supply.canal_m3h[h]
        if supply.pump_m3h[h] > 0 and vol > 1e-6:
            x[u, h] = 1.0
            vol -= supply.pump_m3h[h]
        todo[0] = (u, vol)
        if vol <= 1e-6:
            todo.pop(0)
    status = "queue served" if not todo else "queue not finished within the horizon"
    return Schedule(x, y, daily_depth(x, y, supply, fu.unit_area_m2), method, status)


def head_to_tail(fu: FarmUnits) -> list[int]:
    return list(range(fu.n_units))  # units are numbered head to tail from the inlet


def b1_calendar(
    t0: str, supply: Supply, fu: FarmUnits, a: Assumptions, done_rounds: set[int] | None = None
) -> tuple[Schedule, int | None]:
    """Flood every unit (75 mm) when a calendar irrigation falls in the horizon or is overdue."""
    sowing = pd.Timestamp(str(a["sowing_date"]))
    das0 = (pd.Timestamp(t0) - sowing).days
    done = done_rounds or set()
    depth = float(a["max_gross_mm_per_day"])
    for r, das in enumerate(a["b1_irrigation_days_after_sowing"]):
        if r in done:
            continue
        lag = das - das0
        if lag < -7:  # more than a week in the past: the farmer has already given that irrigation
            continue
        if lag <= supply.n_days - 1:  # due within the horizon, or overdue by up to a week
            first = int(np.argmax(supply.day >= max(lag, 0)))
            return sequential_schedule(supply, [(u, depth) for u in head_to_tail(fu)], fu, first, "calendar"), r
    return empty_schedule(supply, fu.n_units), None


def b2_trigger(js: JointSamples, horizon_day: int = 1, line: np.ndarray | None = None) -> bool:
    """Usual practice irrigates once any part of the field needs water: some patch with P(Dr > RAW) >= 0.5.

    ``line`` (P,) replaces the stress line: on a flooded paddy, usual practice (continuous flooding) floods again
    once the standing water falls to its trigger depth (docs/crops/DECISIONS.md C10)."""
    lim = js.raw[:, horizon_day - 1] if line is None else np.asarray(line, dtype=float)[None, :]
    p = (js.physics["none"][:, horizon_day - 1] > lim).mean(0)
    return bool(p.max() >= 0.5)


def b2_usual(trigger: bool, supply: Supply, fu: FarmUnits, a: Assumptions) -> Schedule:
    if not trigger:
        return empty_schedule(supply, fu.n_units)
    depth = float(a["max_gross_mm_per_day"])
    return sequential_schedule(supply, [(u, depth) for u in head_to_tail(fu)], fu, 0, "usual practice")


def b3_v1_rule(
    q_noirr: np.ndarray,
    dr0: np.ndarray,
    taw: np.ndarray,
    raw: np.ndarray,
    lead_dates: list[str],
    supply: Supply,
    fu: FarmUnits,
    a: Assumptions,
    canal_turn_lead: int | None,
) -> tuple[Schedule, dict]:
    """The v1 prescription engine on unit forecasts (v1's quantile averaging), in its urgency order."""
    zones = []
    for u in range(fu.n_units):
        sel = fu.unit_of_patch == u
        zones.append(
            ZoneForecast(
                zone_id=fu.unit_ids[u],
                label=fu.unit_ids[u],
                area_acres=float(fu.unit_area_m2[u] / 4046.8564224),
                taw_mm=float(taw[sel].mean()),
                raw_mm=float(raw[sel].mean()),
                dr0_mm=float(dr0[sel].mean()),
                dr_quantiles=q_noirr[:, sel].mean(axis=1),
                lead_dates=lead_dates,
            )
        )
    energy = supply.rates.energy
    pump = PumpProfile(
        energy=energy,
        discharge_lps=float(a["pump_discharge_lps"]),
        lift_m=float(a["lift_m"]),
        diesel_l_per_h=float(a["diesel_l_per_h"]),
    )
    prices = Prices(float(a["diesel_price_pkr_per_l"]), float(a["grid_tariff_pkr_per_kwh"]))
    policy = Policy(
        application_efficiency=float(a["application_efficiency"]), max_gross_mm=float(a["max_gross_mm_per_day"])
    )
    ef = EmissionFactors(float(a["diesel_kg_co2_per_l"]), float(a["grid_kg_co2_per_kwh"]))
    plan = prescribe_field("pilot", lead_dates[0], zones, pump, prices, policy, ef, canal_turn_lead)
    queue = [(fu.unit_ids.index(z.zone_id), z.gross_mm) for z in plan.zones if z.irrigate]
    sched = sequential_schedule(supply, queue, fu, 0, "v1 rule")
    return sched, {"zones": [asdict(z) for z in plan.zones], "capacity": plan.capacity}


def deterministic_samples(js_like: JointSamples, forecast: np.ndarray, dr0: np.ndarray, p_table: float) -> JointSamples:
    """One 'sample': the forecast as issued, the median initial state and the prior-mean soil (B4)."""
    n_p = dr0.shape[0]
    return JointSamples(
        t0=js_like.t0,
        weather=forecast[None].astype(float),
        dr0=dr0[None].astype(float),
        taw_scale=np.ones((1, n_p)),
        p_table=np.array([p_table]),
        raw=np.empty(0),
        taw=np.empty(0),
        info={"deterministic": True},
    )


def solve_policy(
    js: JointSamples, samples: np.ndarray, fu: FarmUnits, supply: Supply, a: Assumptions, etc_season: float, **kw
) -> tuple[Schedule, ScheduleProblem]:
    prob = schedule_problem(js, samples, fu, supply, a, etc_season, **kw)
    return solve(prob), prob


def evaluate_surrogate(prob: ScheduleProblem, g: np.ndarray, x: np.ndarray | None = None) -> np.ndarray:
    """(S,) MILP objective per scenario for fixed daily gross depths g (U, D): expected-loss term, plus the
    terminal value, plus (when the hourly pump schedule x is given) energy, water price and switching."""
    n_u, n_d = g.shape
    out = np.zeros(prob.n_scen)
    acres = prob.unit_acres
    groups = prob.group_dev is not None
    n_k = prob.group_dev.shape[1] if groups else 1
    for s in range(prob.n_scen):
        for u in range(n_u):
            d_prev = prob.d0[u, s]
            for d in range(n_d):
                with_et = d > 0 or prob.day0_et
                pre = d_prev + prob.etc[u, d, s] - prob.peff[u, d, s] if with_et else d_prev
                r = min(prob.eta * g[u, d], max(pre, 0.0))
                dd = max(pre - r, 0.0)
                for k in range(n_k):
                    dev = prob.group_dev[u, k, s] if groups else 0.0
                    raw = prob.group_raw[u, k, d, s] if groups else prob.raw[u, d, s]
                    share = prob.group_share[u, k] if groups else 1.0
                    out[s] += prob.price_wheat * acres[u] * share * prob.w[u, d, s] * max(dd + dev - raw, 0.0)
                d_prev = dd
            out[s] += prob.terminal_cost * acres[u] * d_prev
            for k in range(n_k if prob.n_tail else 0):  # after the horizon, to maturity (M16)
                dev = prob.group_dev[u, k, s] if groups else 0.0
                raw = prob.group_raw[u, k, n_d - 1, s] if groups else prob.raw[u, n_d - 1, s]
                share = prob.group_share[u, k] if groups else 1.0
                for days, mid in zip(prob.tail_days, prob.tail_mid, strict=True):
                    above = max(d_prev + dev + mid * prob.etc[u, n_d - 1, s] - raw, 0.0)
                    out[s] += prob.price_wheat * acres[u] * share * prob.w[u, n_d - 1, s] * days * above
    if x is not None:
        sup = prob.supply
        out += float((x * (sup.rates.cost_pkr_per_h + prob.groundwater_price * sup.pump_m3h)[None]).sum())
        starts = np.maximum(np.diff(np.concatenate([np.zeros((x.shape[0], 1)), x], axis=1), axis=1), 0)
        out += prob.switch_cost * float(starts.sum())
    return out


def unit_patch_means(a: np.ndarray, fu: FarmUnits) -> np.ndarray:
    return unit_mean(a, fu.unit_of_patch, fu.n_units)


def subset_samples(js: JointSamples, idx: np.ndarray) -> JointSamples:
    """The joint samples restricted to ``idx`` (no-plan rollout included, other plans dropped)."""
    sub = JointSamples(
        t0=js.t0,
        weather=js.weather[idx],
        dr0=js.dr0[idx],
        taw_scale=js.taw_scale[idx],
        p_table=js.p_table[idx],
        raw=js.raw[idx],
        taw=js.taw[idx],
        info=dict(js.info),
    )
    if "paddy_sp" in js.info:
        sub.info["paddy_sp"] = js.info["paddy_sp"][idx]
    for store_from, store_to in (
        (js.physics, sub.physics),
        (js.etc, sub.etc),
        (js.etp, sub.etp),
        (js.deep_percolation, sub.deep_percolation),
        (js.dp_day0, sub.dp_day0),
    ):
        if "none" in store_from:
            store_to["none"] = store_from["none"][idx]
    return sub


def candidate_plans(
    js_opt: JointSamples,
    prob: ScheduleProblem,
    fu: FarmUnits,
    supply: Supply,
    a: Assumptions,
    etc_season: float,
    maturity: str | None,
    include_no_terminal: bool = True,
) -> dict[str, Schedule]:
    """The plans B5 chooses between: the stochastic MILP (with and without the terminal value), full refills in
    urgency order, full refills of only the units likely to need water, and lighter irrigation first."""
    from evenfield.decision.scheduler import solve as solve_milp

    out = {"milp": solve_milp(prob)}
    if prob.terminal_cost > 0 and include_no_terminal:
        out["milp_no_terminal"] = solve_milp(
            schedule_problem(js_opt, np.arange(js_opt.n_samples), fu, supply, a, etc_season, maturity=None)
        )
    unit_risk = (js_opt.physics["none"].mean(1) > js_opt.raw.mean(1)).mean(0)  # (P,) mean exceedance share
    risk_u = np.array([unit_risk[fu.unit_of_patch == u].mean() for u in range(fu.n_units)])
    urgency = list(np.argsort(-risk_u))
    gmin, dmax = float(a["min_gross_mm_per_irrigation"]), float(a["max_gross_mm_per_day"])
    out["full_refill"] = sequential_schedule(supply, [(u, dmax) for u in urgency], fu, 0, "full refill")
    needed = [u for u in urgency if risk_u[u] >= 0.25]
    out["needed_units"] = sequential_schedule(supply, [(u, dmax) for u in needed], fu, 0, "units that need water")
    out["lighter_first"] = sequential_schedule(
        supply, [(u, gmin) for u in urgency] + [(u, dmax - gmin) for u in urgency], fu, 0, "lighter first"
    )
    if "paddy_pond" in js_opt.info:
        out["awd"] = awd_refill(js_opt, fu, supply, a)
    return out


AWD_LOOKAHEAD_DAYS = 3  # a unit likely past its line within this many days is refilled now (a refill takes ~a day)
AWD_REFILL_POND_MM = 50.0  # safe AWD floods again to about 5 cm of standing water (docs/crops/DECISIONS.md C10)


def awd_refill(js: JointSamples, fu: FarmUnits, supply: Supply, a: Assumptions) -> Schedule:
    """Safe AWD on a paddy, just in time: the units whose water is likely (P >= 0.5) to pass the planner's line within
    ``AWD_LOOKAHEAD_DAYS`` without water, soonest first, each flooded back to about 5 cm of standing water (at least
    the smallest even flood, at most one day's flood). Rain in the forecast delays the crossing, so it delays the flood.
    """
    k = min(AWD_LOOKAHEAD_DAYS, js.physics["none"].shape[1])
    xu = unit_patch_means(js.physics["none"][:, :k], fu)  # (S, k, U)
    lu = unit_patch_means(js.raw[:, :k], fu)
    past = xu > lu
    p_cross = past.any(axis=1).mean(0)  # (U,)
    first = np.where(past.any(axis=1), past.argmax(axis=1), k).mean(0)  # mean first lead past the line
    pond = unit_patch_means(np.asarray(js.info["paddy_pond"], dtype=float)[None], fu)[0]
    x_now = unit_patch_means(js.dr0, fu).mean(0)
    eta = float(a["application_efficiency"])
    gmin, dmax = float(a["min_gross_mm_per_irrigation"]), float(a["max_gross_mm_per_day"])
    due = sorted((u for u in range(fu.n_units) if p_cross[u] >= 0.5), key=lambda u: first[u])
    queue = [(u, float(np.clip((x_now[u] - (pond[u] - AWD_REFILL_POND_MM)) / eta, gmin, dmax))) for u in due]
    return sequential_schedule(supply, queue, fu, 0, "safe AWD refill")


def tail_loss_pkr(
    js: JointSamples, key: str, farm, a: Assumptions, etc_season: float, tail_days: np.ndarray, tail_mid: np.ndarray
) -> float:
    """Expected wheat value lost after the horizon, to maturity, from the simulated depletion left by plan ``key``:
    per patch, depletion grows by the last day's crop ET with no rain, against the last day's stress line (M16)."""
    if not len(tail_days):
        return 0.0
    end = js.physics[key][:, -1, :]  # (S, P) depletion at the end of the plan
    etc, raw, taw = js.etp["none"][:, -1, :], js.raw[:, -1, :], js.taw[:, -1, :]
    w = (
        float(a["ky_wheat_seasonal"])
        * float(a["expected_yield_maunds_per_acre"])
        * etc
        / (etc_season * np.maximum(taw - raw, 1.0))
    )
    above = sum(days * np.maximum(end + mid * etc - raw, 0.0) for days, mid in zip(tail_days, tail_mid, strict=True))
    patch_acres = farm.patch_areas_m2() / 4046.8564224
    return float(float(a["wheat_price_pkr_per_maund"]) * (w * above * patch_acres[None, :]).sum(1).mean())


def select_plan(
    candidates: dict[str, Schedule],
    js_opt: JointSamples,
    farm,
    fu: FarmUnits,
    supply: Supply,
    a: Assumptions,
    etc_season: float,
    de0: np.ndarray,
    terminal_cost: float,
    tail: tuple[np.ndarray, np.ndarray] | None = None,
    canopy: str = "persist",
) -> tuple[str, Schedule, dict[str, float]]:
    """Score each candidate with the full simulator on the optimiser's samples; the lowest expected cost wins.

    Cost (PKR) = wheat loss at the procurement price + energy (+ water price) + switching + terminal value of
    the depletion left at the end of the horizon + after the irrigation cut-off, the wheat lost from the end of the
    horizon to maturity (``tail``: block days and midpoints, M16).
    """
    from evenfield.decision import accounting as acc_mod

    price = float(a["wheat_price_pkr_per_maund"])
    acres = farm.patch_areas_m2().sum() / 4046.8564224
    tail_days, tail_mid = tail if tail is not None else (np.zeros(0), np.zeros(0))
    costs = {}
    for name, sc in candidates.items():
        key = f"cand:{name}"
        r = acc_mod.score(key, sc, supply, fu, farm, js_opt, a, etc_season, de0, canopy=canopy)
        after = tail_loss_pkr(js_opt, key, farm, a, etc_season, tail_days, tail_mid)
        starts = np.maximum(np.diff(np.concatenate([np.zeros((sc.x.shape[0], 1)), sc.x], 1), axis=1), 0).sum()
        water_price = float(a["groundwater_price_pkr_per_m3"]) * float((sc.x * supply.pump_m3h[None]).sum())
        costs[name] = (
            price * r["wheat_loss_maunds_per_acre"] * acres
            + r["energy_cost_pkr"]
            + water_price
            + float(a["switch_cost_pkr"]) * float(starts)
            + terminal_cost * acres * r["end_depletion_mm"]
            + after
        )
        for store in (js_opt.physics, js_opt.etc, js_opt.etp, js_opt.deep_percolation, js_opt.dp_day0):
            store.pop(key, None)
    best = min(costs, key=costs.get)
    chosen = candidates[best]
    chosen.method = f"{chosen.method} (chosen: {best})"
    return best, chosen, costs


def b5_evenfield(
    js: JointSamples,
    s_opt: np.ndarray,
    farm,
    fu: FarmUnits,
    supply: Supply,
    a: Assumptions,
    etc_season: float,
    de0: np.ndarray,
    maturity: str | None,
    include_no_terminal: bool = True,
    canopy: str = "persist",
) -> tuple[Schedule, ScheduleProblem, dict]:
    """EvenField's plan: the stochastic MILP proposes, the full simulator chooses (docs/v2/DECISIONS.md, D30).

    ``canopy`` "actual" scores the candidates on the field's own canopy (perfect foresight on a paddy, C10)."""
    js_opt = subset_samples(js, s_opt)
    prob = schedule_problem(js_opt, np.arange(len(s_opt)), fu, supply, a, etc_season, maturity=maturity)
    cands = candidate_plans(js_opt, prob, fu, supply, a, etc_season, maturity, include_no_terminal)
    tail = (prob.tail_days, prob.tail_mid) if prob.n_tail else None
    best, chosen, costs = select_plan(
        cands, js_opt, farm, fu, supply, a, etc_season, de0, prob.terminal_cost, tail, canopy=canopy
    )
    return (
        chosen,
        prob,
        {
            "chosen": best,
            "candidate_costs_pkr": costs,
            "milp_status": cands["milp"].status,
            "milp_seconds": cands["milp"].solve_seconds,
            "candidates": cands,
        },
    )
