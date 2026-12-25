"""Rolling replay of a whole season at the pilot farm (v2, WP6).

On every decision day t (at 00:00 after the information cutoff of day t), each policy plans the next seven
days with only what was known then: the forecast issued on t, the joint samples, and its own state estimate.
The first day of the plan (or the first ``cadence`` days) is then executed under the weather that actually
happened.

**Truth (docs/v2/DECISIONS.md, D05).** Each policy carries its own state: the FAO-56 dual-Kc simulator under
the actual weather, the field's own satellite canopy and soil, and that policy's own irrigation, starting from
the reanalysis state on the first day. Real observations after that day reflect the farmer's own irrigation,
not the policy's, so they cannot be the policy's state.

**What the planner sees.** It starts from the policy's true state plus the error the real (holdout-in-time)
model made that day against the reanalysis. That error is the model's state estimate minus the radar-informed
FAO-56 reanalysis. The calibrated spread is the model's own spread for that day. Each day therefore starts from
what the observations support, while every policy keeps its own history.

Water is applied killa by killa across days: a round that one plan starts is continued by the next.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd
from scipy.stats import norm

from evenfield.decision import accounting as acc
from evenfield.decision import actions as act
from evenfield.decision import policies as pol
from evenfield.decision.capacity import Supply, build_supply
from evenfield.decision.farm import DayState, FarmStatic
from evenfield.decision.plan_inputs import FarmUnits, p_range
from evenfield.decision.scheduler import Schedule
from evenfield.decision.simulator import FieldInputs, surface_state
from evenfield.physics.fao56_evapotranspiration import dual_kc_water_balance
from evenfield.registry.assumptions import Assumptions
from evenfield.uq import joint

POLICIES = ("B0", "B1", "B2", "B3", "B4", "B5", "oracle")
OBSERVED = "F"  # the farmer's own irrigation, as detected by radar: each detected event a 75 mm gross flood
CROWN_ROOT_POLICIES = ("B3", "B4", "B5", "oracle")  # planning policies that must give the crown-root water (D35)


@dataclass
class ReplayConfig:
    label: str = "main"
    start: str = "2025-12-01"
    end: str = "2026-04-08"
    cadence: int = 1
    energy: str = "diesel"
    canal: bool = False
    policies: tuple[str, ...] = POLICIES
    n_scen: int = 100
    seed: int = 2026
    maturity: str = "2026-04-10"
    record_patches: tuple[str, ...] = ("B2", "B5")
    # a flooded rice paddy (docs/crops/DECISIONS.md C10): start_pond_mm (standing water at transplanting),
    # trigger_mm (the depth at which usual practice floods again) and obs_sd_mm (how well the water level is read)
    paddy: dict | None = None


@dataclass
class PolicyState:
    name: str
    dr: np.ndarray
    de: np.ndarray
    zr: np.ndarray
    carry: dict = field(default_factory=dict)
    queue: list = field(default_factory=list)  # persistent flood queue (B1, B2, crown-root water): [(unit, gross mm)]
    b1_done: set = field(default_factory=set)
    unit_gross: np.ndarray | None = None  # gross mm each unit has had since emergence
    crown_done: bool = False
    days: list = field(default_factory=list)
    patches: list = field(default_factory=list)
    dr_log: list = field(default_factory=list)  # a paddy's state per patch at the end of each day (recorded policies)


def truth_step(inp: FieldInputs, t_next: int, st: PolicyState, net_mm: np.ndarray) -> dict:
    """Advance one day (row t_next) under the actual weather, canopy and the executed net irrigation."""
    sl = slice(t_next, t_next + 1)
    wb = dual_kc_water_balance(
        inp.days[sl],
        inp.et0[sl],
        inp.precip[sl],
        inp.kcb[sl],
        inp.fc[sl],
        inp.h[sl],
        None,
        inp.soil,
        inp.u2[sl],
        inp.rh_min[sl],
        scenario="planned",
        irrigation_mm=np.asarray(net_mm)[None],
        param_arrays={k: v[sl] for k, v in inp.params.items()},
        season_id=inp.season_id[sl],
        dr_initial=st.dr,
        de_initial=st.de,
        zr_initial=st.zr,
    )
    st.dr, st.de, st.zr = wb.dr[0], np.asarray(wb.meta["de_final"]), np.asarray(wb.meta["zr_final"])
    return {
        "etc": wb.etc_adj[0],
        "etp": wb.etc_pot[0],
        "dp": wb.deep_percolation[0],
        "raw": wb.raw[0],
        "taw": wb.taw[0],
    }


def perceived_samples(
    farm: FarmStatic,
    planner_inp: FieldInputs,
    t: int,
    ds: DayState,
    st: PolicyState,
    fu: FarmUnits,
    sampler,
    cfg: joint.SampleConfig,
    obs_sd_mm: float = 5.0,
) -> tuple[joint.JointSamples, np.ndarray]:
    """Joint samples centred on the policy's perceived state: its truth plus the real model's error today.

    The error is measured against the reanalysis of the real record (``farm.inp``), so in a scenario that degrades
    the planner's record (S04) the model's extra error stays in the planner's view (D32).

    On a flooded paddy the water level is seen in the field (the standing water, or a perforated field water tube
    once it has gone), so the planner starts from the policy's own state with a reading error of ``obs_sd_mm``
    instead of the model's error, which was learned for soils at or below field capacity (docs/crops/DECISIONS.md
    C10)."""
    err = ds.dr0 - farm.inp.dr_det[t]
    q_lead1 = ds.q["no_irrigation"][0]
    pad = planner_inp.paddy_mask(t)
    if pad.any():
        err = np.where(pad, 0.0, err)
        spread = obs_sd_mm * norm.ppf(joint.TAUS)  # centred on zero; draw() moves it to the state
        q_lead1 = np.where(pad[:, None], spread[None, :], q_lead1)
    cap = planner_inp.state_cap(t)
    centre = np.clip(st.dr + err, 0.0, 0.999 * cap)
    js = joint.draw(planner_inp, t, ds.forecast, q_lead1, centre, fu.unit_of_patch, sampler, cfg, ds.issue_day)
    js = joint.run_physics(planner_inp, js, st.de, {"none": None})
    return js, centre


def execute(
    sched: Schedule, supply: Supply, fu: FarmUnits, st: PolicyState, a: Assumptions, hours: int
) -> tuple[np.ndarray, list]:
    """Pour the first ``hours`` of a plan killa by killa (continuing earlier rounds): (days, P) net mm, apps."""
    apps, carry = act.killa_applications(
        sched,
        supply,
        fu,
        float(a["min_gross_mm_per_irrigation"]),
        float(a["max_gross_mm_per_day"]),
        carry=st.carry,
        stop_hour=hours,
    )
    st.carry = carry
    net = act.patch_net_irrigation(apps, supply, fu, float(a["application_efficiency"]))
    return net, apps


def cutoff_supply(supply: Supply, cutoff: pd.Timestamp) -> Supply:
    """No water from the irrigation cutoff on (two weeks before maturity, D35): zero capacity in those hours."""
    late = pd.DatetimeIndex(supply.hours) >= cutoff
    if not late.any():
        return supply
    pump, canal = np.asarray(supply.pump_m3h).copy(), np.asarray(supply.canal_m3h).copy()
    pump[late], canal[late] = 0.0, 0.0
    return replace(supply, pump_m3h=pump, canal_m3h=canal)


def observed_day(inp: FieldInputs, t: int, n_days: int, fu: FarmUnits, a: Assumptions, patch_area: np.ndarray, rate):
    """The farmer's radar-detected irrigation on days t+1..t+n_days, each event a 75 mm gross flood as in usual
    practice (net = gross x efficiency): (days, P) net mm, water m3, pump hours if all of it was pumped, unit mm."""
    gross_mm = float(a["max_gross_mm_per_day"])
    ev = np.asarray(inp.events[t + 1 : t + 1 + n_days], dtype=bool)
    if ev.shape[0] < n_days:
        ev = np.vstack([ev, np.zeros((n_days - ev.shape[0], ev.shape[1]), dtype=bool)])
    gross = ev * gross_mm
    net = gross * float(a["application_efficiency"])
    vol = float((gross.sum(0) * patch_area).sum() / 1000.0)
    unit_mm = np.array(
        [
            (gross.sum(0) * patch_area)[fu.unit_of_patch == u].sum() / patch_area[fu.unit_of_patch == u].sum()
            for u in range(fu.n_units)
        ]
    )
    return net, vol, vol / max(float(rate.rated_m3h), 1e-9), unit_mm


def queue_schedule(st: PolicyState, supply: Supply, fu: FarmUnits) -> Schedule:
    """Continue a persistent flood queue (unit, gross mm still to apply) from hour 0."""
    return pol.sequential_schedule(supply, list(st.queue), fu, 0, "flood queue")


def advance_queue(st: PolicyState, apps: list, fu: FarmUnits) -> None:
    """Remove the water delivered today from the flood queue."""
    delivered = np.zeros(fu.n_units)
    for ap in apps:
        delivered[int(fu.killa_unit[ap.killa])] += ap.volume_m3
    new = []
    for u, mm in st.queue:
        vol = mm * fu.unit_area_m2[u] / 1000.0 - delivered[u]
        delivered[u] = max(-vol, 0.0)
        if vol > 1.0:
            new.append((u, 1000.0 * vol / fu.unit_area_m2[u]))
    st.queue = new


def run_replay(
    farm: FarmStatic,
    fu: FarmUnits,
    day_states: dict[str, DayState],
    a: Assumptions,
    cfg: ReplayConfig,
    sampler,
    etc_season: float,
    planner_inp: FieldInputs | None = None,
    shortwave: pd.Series | None = None,
    log=print,
) -> dict:
    """Replay the season for every policy in ``cfg.policies``; returns daily records and totals per policy."""
    inp = farm.inp
    planner_inp = planner_inp or inp
    days = [d for d in pd.date_range(cfg.start, cfg.end, freq=f"{cfg.cadence}D") if str(d.date()) in day_states]
    s0 = inp.day_index(days[0])
    de_start = surface_state(inp, s0)
    zr_start = inp.zr_from_taw(inp.taw_det[s0])
    dr_start = inp.dr_det[s0].copy()
    paddy = cfg.paddy
    obs_sd = float(paddy["obs_sd_mm"]) if paddy else 5.0
    if paddy:  # transplanted into standing water: the state is counted from a full pond (C10)
        pad = inp.paddy_mask(s0)
        dr_start = np.where(pad, inp.params["pond_mm"][s0] - float(paddy["start_pond_mm"]), dr_start)
        de_start = np.where(pad, 0.0, de_start)
    states = {
        p: PolicyState(p, dr_start.copy(), de_start.copy(), zr_start.copy(), unit_gross=np.zeros(fu.n_units))
        for p in cfg.policies
    }
    # agronomic rules (D35): loss and stress count from emergence; a crown-root water for the planning policies;
    # no irrigation in the last two weeks before maturity
    sowing = pd.Timestamp(str(a["sowing_date"]))
    emergence = pd.Timestamp(str(a["emergence_date"]))
    cr_start, cr_end = (int(x) for x in a["crown_root_days_after_sowing"])
    crown_mm = float(a["crown_root_gross_mm"])
    g_min = float(a["min_gross_mm_per_irrigation"])
    cutoff = pd.Timestamp(cfg.maturity) - pd.Timedelta(days=int(a["irrigation_cutoff_days_before_maturity"]))
    rates_obs = energy_rates(cfg.energy, a)
    scfg = joint.SampleConfig(
        n_samples=cfg.n_scen,
        rho_unit=float(a["within_unit_correlation"]),
        rho_farm=float(a["farm_correlation"]),
        taw_patch_noise_sd=float(a["taw_patch_noise_sd"]),
        p_range=p_range(a),
    )
    ky, ym = float(a["ky_wheat_seasonal"]), float(a["expected_yield_maunds_per_acre"])
    patch_area = farm.patch_areas_m2()
    # one definition of "stressed" (M02): a unit is stressed on a day when at least this share of its area is above
    # its stress line; stress-days and days with no unit stressed both come from that flag
    theta = float(a["unit_stress_area_share"])
    unit_masks = [fu.unit_of_patch == u for u in range(fu.n_units)]
    unit_patch_area = np.array([patch_area[m].sum() for m in unit_masks])
    unit_area_share = unit_patch_area / patch_area.sum()
    planner_farm = replace(farm, inp=planner_inp)
    chosen: dict[str, str] = {}
    t_run = time.perf_counter()
    for di, day in enumerate(days):
        t = inp.day_index(day)
        ds = day_states[str(day.date())]
        start = day + pd.Timedelta(days=1)  # 00:00 after the cutoff: plan day d is lead d + 1
        supply = cutoff_supply(build_supply(cfg.energy, start, a, canal=cfg.canal, shortwave=shortwave), cutoff)
        n_exec = min(cfg.cadence, len(inp.days) - 1 - t)
        scfg.seed = cfg.seed + di  # common random numbers across policies on the same day
        for p in cfg.policies:
            st = states[p]
            js = cache_js = None
            centre = st.dr
            crown_window = cr_start <= (start - sowing).days <= cr_end and not paddy  # a paddy has no dry sowing
            if p in CROWN_ROOT_POLICIES and not st.crown_done and crown_window:
                st.crown_done = True  # units not yet watered since emergence get the crown-root water first
                st.queue = [(u, crown_mm) for u in pol.head_to_tail(fu) if st.unit_gross[u] < g_min]
            forced = p in CROWN_ROOT_POLICIES and bool(st.queue)
            if p in ("B2", "B3", "B4", "B5") and not forced:
                # on a paddy, usual practice plans on the field as it is (no safe-AWD line): it floods on sight
                view = inp if paddy and p == "B2" else planner_inp
                js, centre = perceived_samples(farm, view, t, ds, st, fu, sampler, scfg, obs_sd)
                cache_js = js
            if forced:
                sched = queue_schedule(st, supply, fu)
                if p == "B5":
                    chosen[str(day.date())] = "crown_root"
            elif p in (OBSERVED, "B0"):  # the observed water is applied after the plan (observed_day)
                sched = pol.empty_schedule(supply, fu.n_units)
            elif p == "B1":
                if not st.queue:
                    s1, rnd = pol.b1_calendar(str(day.date() + pd.Timedelta(days=1)), supply, fu, a, st.b1_done)
                    if rnd is not None and s1.x.sum() + s1.y.sum() > 0:
                        first = int(np.argmax((s1.x + s1.y).sum(0) > 0))
                        if supply.day[first] < n_exec:  # start the flood when its day arrives
                            st.b1_done.add(rnd)
                            st.queue = [(u, float(a["max_gross_mm_per_day"])) for u in pol.head_to_tail(fu)]
                sched = queue_schedule(st, supply, fu) if st.queue else pol.empty_schedule(supply, fu.n_units)
            elif p == "B2":
                # on a paddy, usual practice floods again once the standing water falls to its trigger depth
                line = None
                if paddy:
                    t1 = min(t + 1, len(inp.days) - 1)
                    line = planner_inp.params["pond_mm"][t1] - float(paddy["trigger_mm"])
                if not st.queue and pol.b2_trigger(js, line=line):
                    st.queue = [(u, float(a["max_gross_mm_per_day"])) for u in pol.head_to_tail(fu)]
                sched = queue_schedule(st, supply, fu) if st.queue else pol.empty_schedule(supply, fu.n_units)
            elif p == "B3":
                shift = (centre - ds.dr0)[None, :, None]
                q = np.clip(ds.q["no_irrigation"] + shift, 0.0, None)
                lead_dates = [str((day + pd.Timedelta(days=i)).date()) for i in range(1, 8)]
                canal_lead = (
                    int(supply.day[np.argmax(supply.canal_m3h > 0)]) + 1
                    if cfg.canal and supply.canal_m3h.any()
                    else None
                )
                sched, _ = pol.b3_v1_rule(q, centre, ds.taw, ds.raw, lead_dates, supply, fu, a, canal_lead)
            elif p == "B4":
                jd = pol.deterministic_samples(js, ds.forecast, centre, float(a["p_table_wheat"]))
                jd = joint.run_physics(planner_inp, jd, st.de, {"none": None})
                if paddy:  # on a paddy, EvenField's proposals and choice, on the forecast as issued (C10)
                    sched, _, _ = pol.b5_evenfield(
                        jd, np.array([0]), planner_farm, fu, supply, a, etc_season, st.de, cfg.maturity, False
                    )
                else:
                    sched, _ = pol.solve_policy(jd, np.array([0]), fu, supply, a, etc_season, maturity=cfg.maturity)
            elif p == "B5":
                sched, _, info = pol.b5_evenfield(
                    js,
                    np.arange(cfg.n_scen),
                    planner_farm,
                    fu,
                    supply,
                    a,
                    etc_season,
                    st.de,
                    cfg.maturity,
                    include_no_terminal=False,
                )
                chosen[str(day.date())] = info["chosen"]
            elif p == "oracle":  # knows the weather that will happen and its own true state
                actual = np.stack([inp.et0[t + 1 : t + 8], inp.precip[t + 1 : t + 8]], axis=1)
                if actual.shape[0] < 7:
                    actual = np.vstack([actual, np.repeat(actual[-1:], 7 - actual.shape[0], 0)])
                jo = joint.JointSamples(
                    t,
                    actual[None],
                    st.dr[None].copy(),
                    np.ones((1, len(st.dr))),
                    np.array([float(a["p_table_wheat"])]),
                    np.empty(0),
                    np.empty(0),
                )
                # on a paddy the oracle keeps the planner's flooded stages; elsewhere it sees the true record
                jo = joint.run_physics(planner_inp if paddy else inp, jo, st.de, {"none": None}, canopy="actual")
                if paddy:  # EvenField's proposals and choice, knowing the weather and its own field (C10)
                    sched, _, _ = pol.b5_evenfield(
                        jo, np.array([0]), planner_farm, fu, supply, a, etc_season, st.de, cfg.maturity, False, "actual"
                    )
                else:
                    sched, _ = pol.solve_policy(jo, np.array([0]), fu, supply, a, etc_season, maturity=cfg.maturity)
            if p == OBSERVED:
                net, water, pump_h, unit_mm = observed_day(inp, t, n_exec, fu, a, patch_area, rates_obs)
                pumped, canal_h = water, 0.0
            else:
                net, apps = execute(sched, supply, fu, st, a, 24 * n_exec)
                if (p in ("B1", "B2") or forced) and st.queue:
                    advance_queue(st, apps, fu)
                water = float(sum(ap.volume_m3 for ap in apps))
                pumped = float(sum(ap.volume_m3 for ap in apps if ap.source == "tube_well"))
                pump_h = float(sched.x[:, : 24 * n_exec].sum())
                canal_h = float((sched.y[:, : 24 * n_exec] > 0).sum())
                unit_mm = np.zeros(fu.n_units)
                for ap in apps:
                    u = int(fu.killa_unit[ap.killa])
                    unit_mm[u] += 1000.0 * ap.volume_m3 / fu.unit_area_m2[u]
            if start >= emergence:
                st.unit_gross = st.unit_gross + unit_mm
            band = None
            if cache_js is not None:
                fm = cache_js.physics["none"][:, 0].mean(1)  # field-mean depletion at lead 1, per sample
                band = [float(np.percentile(fm, 5)), float(np.percentile(fm, 95))]
            for k in range(n_exec):
                out = truth_step(inp, t + 1 + k, st, net[k])
                crop = (day + pd.Timedelta(days=1 + k)) >= emergence  # no crop to stress before emergence
                deficit = (out["etp"] - out["etc"]) * crop
                over = patch_area * (st.dr > out["raw"])
                unit_share = np.array([over[m].sum() for m in unit_masks]) / unit_patch_area * crop
                flags = unit_share >= theta
                rec = {
                    "date": str((day + pd.Timedelta(days=1 + k)).date()),
                    "dr_mean": float((st.dr * patch_area).sum() / patch_area.sum()),
                    "raw_mean": float((out["raw"] * patch_area).sum() / patch_area.sum()),
                    "taw_mean": float((out["taw"] * patch_area).sum() / patch_area.sum()),
                    "share_stressed": float(over.sum() / patch_area.sum()) * crop,  # patch share (diagnostic)
                    "unit_share_stressed": unit_share.round(3).tolist(),
                    "units_stressed": [bool(x) for x in flags],
                    # this day's stress-days: the area above its stress line, counted in stressed units only
                    "stress_area": float((unit_area_share * unit_share * flags).sum()),
                    "loss_maunds_per_acre": float(
                        ky * ym * (deficit * patch_area).sum() / patch_area.sum() / etc_season
                    ),
                    "water_m3": water if k == 0 else 0.0,
                    "pumped_m3": pumped if k == 0 else 0.0,
                    "pump_hours": pump_h if k == 0 else 0.0,
                    "canal_hours": canal_h if k == 0 else 0.0,
                    "unit_gross_mm": unit_mm.round(1).tolist() if k == 0 else [0.0] * fu.n_units,
                    "deep_percolation_mm": float((out["dp"] * patch_area).sum() / patch_area.sum()),
                    "rain_mm": float(inp.precip[t + 1 + k]),
                    "et0_mm": float(inp.et0[t + 1 + k]),
                    "band": band if k == 0 else None,
                    "solver": sched.status,
                }
                st.days.append(rec)
                if p in cfg.record_patches:
                    st.patches.append(np.round(st.dr / np.maximum(out["raw"], 1e-6), 3))
                    if paddy:  # the week plans start from this field's water level (C10)
                        st.dr_log.append(np.round(st.dr, 2))
        if di % 10 == 0 or di == len(days) - 1:
            log(f"  [{cfg.label}] {day.date()} ({di + 1}/{len(days)}) {time.perf_counter() - t_run:.0f}s")
    return {"config": cfg, "states": states, "days": [str(d.date()) for d in days], "b5_chosen": chosen}


def totals(st: PolicyState, supply_rates, fu: FarmUnits) -> dict:
    """Season totals of one policy from its daily records (energy from pump hours at the variant's rates)."""
    d = st.days
    hours = round(sum(x["pump_hours"] for x in d), 1)
    r = supply_rates
    fuel = round(hours * r.fuel_l_per_h, 1)
    kwh = round(hours * r.kwh_per_h, 1)
    cost = round(hours * r.cost_pkr_per_h, 0)
    co2 = round(hours * r.co2_kg_per_h, 1)
    n_units_days = [all(not s for s in x["units_stressed"]) for x in d]
    return {
        "water_m3": round(sum(x["water_m3"] for x in d), 1),
        "pumped_m3": round(sum(x["pumped_m3"] for x in d), 1),
        "pump_hours": hours,
        "canal_hours": round(sum(x["canal_hours"] for x in d), 1),
        "fuel_l": fuel,
        "energy_kwh": kwh,
        "energy_cost_pkr": cost,
        "co2_kg": co2,
        "wheat_loss_maunds_per_acre": round(sum(x["loss_maunds_per_acre"] for x in d), 4),
        "stress_days": round(sum(x["stress_area"] for x in d), 3),
        "days_all_units_served": round(float(np.mean(n_units_days)), 4),
        "patch_stress_days": round(sum(x["share_stressed"] for x in d), 3),
        "deep_percolation_mm": round(sum(x["deep_percolation_mm"] for x in d), 1),
        "irrigation_events": int(sum(1 for x in d if x["water_m3"] > 0)),
        "n_days": len(d),
    }


def energy_rates(energy: str, a: Assumptions):
    from evenfield.decision.capacity import pump_rates

    return pump_rates(energy, a)


__all__ = ["POLICIES", "PolicyState", "ReplayConfig", "acc", "energy_rates", "run_replay", "totals"]
