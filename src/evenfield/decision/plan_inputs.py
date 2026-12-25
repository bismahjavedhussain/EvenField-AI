"""From one joint sample set to the scheduler's unit-level inputs (v2, WP5).

* :func:`farm_units` loads the irrigation units: each patch's unit (the unit holding most of its area), the unit
  areas and head-to-tail order, and the patch-to-killa weights for applying water killa by killa.
* :func:`season_etc` is the seasonal unstressed crop ET of the farm (FAO-56 dual Kc, sowing to harvest). It is
  the denominator of the FAO-33 day weights.
* :func:`p_range` is the range each joint sample draws the FAO-56 depletion fraction p from.
* :func:`schedule_problem` averages the samples over each unit's patches into the MILP's D0, ETc, Peff, RAW and
  loss weights w = Ky Ym ETc / (ETc_season (TAW - RAW)).
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd

from evenfield.core.config import PROJECT_ROOT
from evenfield.decision.capacity import Supply
from evenfield.decision.farm import FarmStatic
from evenfield.decision.scheduler import ScheduleProblem
from evenfield.decision.simulator import replay_detected
from evenfield.physics.fao56_evapotranspiration import effective_precipitation
from evenfield.registry.assumptions import Assumptions
from evenfield.uq.joint import JointSamples

AOI = PROJECT_ROOT / "configs" / "aoi"
PILOT_DIR = PROJECT_ROOT / "data" / "v2" / "pilot"


def p_range(a: Assumptions) -> tuple[float, float]:
    """The range each joint sample draws p from: the assumptions file's range (wheat, 0.50 to 0.60), moved with the
    value when a crop sets its own (cotton 0.65, FAO-56 Table 22; docs/crops/DECISIONS.md C03)."""
    m = a.meta("p_table_wheat")
    shift = float(a["p_table_wheat"]) - float(m.value)
    lo, hi = (float(x) for x in m.range)
    return round(lo + shift, 4), round(hi + shift, 4)


@dataclass
class FarmUnits:
    k: int
    unit_ids: list[str]
    unit_area_m2: np.ndarray  # (U,)
    unit_of_patch: np.ndarray  # (P,)
    killa_ids: list[str]
    killa_area_m2: np.ndarray  # (K,)
    killa_unit: np.ndarray  # (K,) unit index of each killa
    killa_order: list[list[int]]  # per unit: killa indices head to tail
    killa_labels: list[str]
    weights: np.ndarray  # (P, K) patch-to-killa area shares

    @property
    def n_units(self) -> int:
        return len(self.unit_ids)


def farm_units(farm: FarmStatic, k: int = 4) -> FarmUnits:
    killas = json.loads((AOI / "pilot_killas.geojson").read_text(encoding="utf-8"))["features"]
    units = json.loads((AOI / f"pilot_units_k{k}.geojson").read_text(encoding="utf-8"))["features"]
    wz = np.load(PILOT_DIR / "patch_killa_weights.npz")
    assert np.array_equal(wz["rc"], farm.rc), "patch order differs from the weights file; rerun scripts/build_units.py"
    kid = [str(x) for x in wz["killa_ids"]]
    props = {f["properties"]["killa_id"]: f["properties"] for f in killas}
    uid = [f["properties"]["unit_id"] for f in units]
    killa_unit = np.array([uid.index(props[i][f"unit_k{k}"]) for i in kid])
    w = wz["weights"]
    unit_share = np.stack([w[:, killa_unit == u].sum(1) for u in range(len(uid))], 1)
    order = []
    for u in range(len(uid)):
        members = [i for i in range(len(kid)) if killa_unit[i] == u]
        order.append(sorted(members, key=lambda i: props[kid[i]]["head_rank"]))
    return FarmUnits(
        k=k,
        unit_ids=uid,
        unit_area_m2=np.array([f["properties"]["acres"] * 4046.8564224 for f in units]),
        unit_of_patch=unit_share.argmax(1),
        killa_ids=kid,
        killa_area_m2=np.array([props[i]["acres"] * 4046.8564224 for i in kid]),
        killa_unit=killa_unit,
        killa_order=order,
        killa_labels=[props[i]["label"] for i in kid],
        weights=w,
    )


def season_etc(farm: FarmStatic, sowing: str, harvest: str) -> float:
    """Seasonal unstressed crop ET (mm), the farm mean, from the reanalysis inputs between sowing and harvest."""
    inp = farm.inp
    s, e = inp.day_index(sowing), inp.day_index(harvest) + 1
    wb = replay_detected(inp, s, e)
    return float(wb.etc_pot.sum(0).mean())


def unit_mean(a: np.ndarray, unit_of: np.ndarray, n_units: int) -> np.ndarray:
    """Average the last axis (patches) within each unit: (..., P) -> (..., U)."""
    return np.stack([a[..., unit_of == u].mean(-1) for u in range(n_units)], -1)


def terminal_cost(supply: Supply, a: Assumptions, t0: str | pd.Timestamp, maturity: str | pd.Timestamp) -> float:
    """PKR value of one mm of root-zone water on one acre left at the end of the horizon.

    It is 80 % of the cost of replacing that water later: the pumping cost of 4.05 m3 net divided by the
    application efficiency, plus any groundwater price. The value tapers to zero over the three weeks before
    maturity, when stored water no longer helps the crop. Crediting less than the full replacement cost keeps
    end-of-week refills for their own sake slightly unattractive, because patches near field capacity drain
    part of such water.
    """
    per_m3 = supply.rates.cost_pkr_per_h / max(supply.rates.rated_m3h, 1e-9) + float(a["groundwater_price_pkr_per_m3"])
    replace = per_m3 * (4046.8564224 / 1000.0) / float(a["application_efficiency"])
    days_left = (pd.Timestamp(maturity) - (pd.Timestamp(t0) + pd.Timedelta(days=7))).days
    # stored water is credited at a share of its replacement cost (assumption terminal_value_fraction, D26)
    return float(float(a["terminal_value_fraction"]) * replace * np.clip(days_left / 21.0, 0.0, 1.0))


def tail_blocks(supply: Supply, a: Assumptions, maturity: str | pd.Timestamp | None) -> tuple[np.ndarray, np.ndarray]:
    """Days from the plan's last day to maturity, as (days, midpoint offset) of blocks of at most four days.

    Only once the plan reaches the irrigation cut-off: no later plan can water, so whatever depletion the plan leaves
    must carry the crop to maturity, and the stress on those days is counted like the stress inside the week
    (docs/farms/DECISIONS.md, M16). Before the cut-off a later plan can still water, and the terminal value applies.
    """
    empty = (np.zeros(0), np.zeros(0))
    if maturity is None:
        return empty
    end = pd.Timestamp(supply.hours[-1]).normalize()  # the plan's last day
    mat = pd.Timestamp(maturity)
    cutoff = mat - pd.Timedelta(days=int(a["irrigation_cutoff_days_before_maturity"]))
    n = (mat - end).days
    if end < cutoff or n <= 0:
        return empty
    starts = range(0, n, 4)
    days = np.array([min(4, n - i) for i in starts], dtype=float)
    mids = np.array([i + (min(4, n - i) + 1) / 2.0 for i in starts])
    return days, mids


def schedule_problem(
    js: JointSamples,
    samples: np.ndarray,
    fu: FarmUnits,
    supply: Supply,
    a: Assumptions,
    etc_season: float,
    risk: str = "balanced",
    maturity: str | None = "2026-04-10",
    n_groups: int = 3,
    **kw,
) -> ScheduleProblem:
    """Unit-level MILP inputs from the chosen samples of ``js`` (indices into its sample axis)."""
    s = np.asarray(samples)
    n_u = fu.n_units
    n_days = supply.n_days  # 8: day 0 plus leads 1-7
    etp = unit_mean(js.etp["none"][s], fu.unit_of_patch, n_u)  # (S, 7, U)
    loss = etp  # what the root zone loses each day: crop ET, and on a paddy its seepage and percolation (C10)
    if "paddy_sp" in js.info:
        loss = etp + unit_mean(js.info["paddy_sp"][s], fu.unit_of_patch, n_u)
    raw = unit_mean(js.raw[s], fu.unit_of_patch, n_u)
    taw = unit_mean(js.taw[s], fu.unit_of_patch, n_u)
    d0 = unit_mean(js.dr0[s], fu.unit_of_patch, n_u)  # (S, U)
    pe = effective_precipitation(js.weather[s, :, 1], js.weather[s, :, 0])  # (S, 7)

    replay = n_days == x_days(js)  # plans issued at 00:00 after the cutoff: plan day d is lead d + 1

    def with_day0(x: np.ndarray, day0: np.ndarray) -> np.ndarray:
        """(S, 7, U) leads 1-7 -> (U, D, S) plan days (06:00 issue: day 0 + leads 1-7; replay: leads 1-7)."""
        full = x if replay else np.concatenate([day0[:, None, :], x], axis=1)[:, :n_days]
        return full.transpose(2, 1, 0)

    etc_d = with_day0(etp, etp[:, 0])  # day 0 uses lead 1 as its ET (only for the weight)
    loss_d = etc_d if loss is etp else with_day0(loss, loss[:, 0])
    raw_d = with_day0(raw, raw[:, 0])
    taw_d = with_day0(taw, taw[:, 0])
    pe_d = with_day0(np.repeat(pe[:, :, None], n_u, axis=2), np.zeros((len(s), n_u)))
    dev, graw, gshare = stress_groups(js, s, fu, n_days, replay, n_groups)
    w = (
        float(a["ky_wheat_seasonal"])
        * float(a["expected_yield_maunds_per_acre"])
        * etc_d
        / (etc_season * np.maximum(taw_d - raw_d, 1.0))
    )
    tail_days, tail_mid = tail_blocks(supply, a, maturity)
    tail = len(tail_days) > 0
    t_cost = terminal_cost(supply, a, supply.start, maturity) if maturity and not tail else 0.0
    if loss is not etp:  # standing water partly seeps away before the crop can use it (docs/crops/DECISIONS.md C10)
        t_cost *= float(etp.mean() / max(float(loss.mean()), 1e-9))
    return ScheduleProblem(
        supply=supply,
        unit_ids=fu.unit_ids,
        unit_area_m2=fu.unit_area_m2,
        d0=d0.T,
        etc=loss_d,
        peff=pe_d,
        raw=raw_d,
        w=w,
        eta=float(a["application_efficiency"]),
        d_max=float(a["max_gross_mm_per_day"]),
        price_wheat=float(a["wheat_price_pkr_per_maund"]),
        groundwater_price=float(a["groundwater_price_pkr_per_m3"]),
        switch_cost=float(a["switch_cost_pkr"]),
        risk=risk,
        cvar_alpha=float(a["cvar_alpha"]),
        time_limit=float(a["solver_time_limit_s"]),
        mip_gap=float(a["mip_rel_gap"]),
        # after the cut-off the water left cannot be replaced: the tail's stress values it instead of the terminal cost
        terminal_cost=t_cost,
        tail_days=tail_days,
        tail_mid=tail_mid,
        day0_et=replay,
        group_dev=dev,
        group_raw=graw,
        group_share=gshare,
        **kw,
    )


def x_days(js: JointSamples) -> int:
    return int(js.weather.shape[1])


def issue_time(t0: str, hour: int = 6) -> pd.Timestamp:
    return pd.Timestamp(t0) + pd.Timedelta(hours=hour)


def stress_groups(
    js: JointSamples, s: np.ndarray, fu: FarmUnits, n_days: int, replay: bool, n_groups: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Split each unit's patches into ``n_groups`` by their median initial depletion relative to the unit mean.

    Returns each group's offset from the unit mean per sample (U, K, S), its stress line (U, K, D, S) and its
    area share (U, K). Patches are equal 40 m squares, so area shares are patch counts.
    """
    n_u = fu.n_units
    dev = np.zeros((n_u, n_groups, len(s)))
    graw = np.zeros((n_u, n_groups, n_days, len(s)))
    share = np.zeros((n_u, n_groups))
    for u in range(n_u):
        idx = np.where(fu.unit_of_patch == u)[0]
        d0 = js.dr0[s][:, idx]  # (S, Pu)
        order = idx[np.argsort(np.median(d0 - d0.mean(1, keepdims=True), axis=0))]
        parts = [g for g in np.array_split(order, min(n_groups, len(idx))) if len(g)]
        for k, g in enumerate(parts):
            dev[u, k] = js.dr0[s][:, g].mean(1) - js.dr0[s][:, idx].mean(1)
            raw_lead = js.raw[s][:, :, g].mean(2)  # (S, 7)
            full = raw_lead if replay else np.concatenate([raw_lead[:, :1], raw_lead], axis=1)[:, :n_days]
            graw[u, k] = full.T
            share[u, k] = len(g) / len(idx)
    return dev, graw, share
