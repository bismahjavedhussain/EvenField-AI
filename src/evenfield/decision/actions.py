"""From an hourly unit schedule to what the farmer does: killas, hours and clock times (v2, WP5).

Water delivered to a unit is applied killa by killa, head to tail. Each round of a unit gets one depth per
killa: the unit's planned volume for the round over its area, clipped to the basin range
[``min_gross_mm_per_irrigation``, ``max_gross_mm_per_day``]. A plan that gives a unit a light average depth
therefore floods its first killas at the minimum basin depth instead of spreading a few millimetres everywhere.
Once every killa of the unit has its depth, the next water starts a new round from the head.

* :func:`killa_applications` walks the hourly deliveries and returns every (killa, hour, gross mm) application.
* :func:`patch_net_irrigation` turns them into the net depth (FAO-56 I = gross x application efficiency)
  that each 40 m patch receives on each plan day, through the patch-to-killa area shares.
* :func:`action_blocks` groups consecutive hours of one unit and source into the farmer's actions: unit, killas,
  source, start and end (local time), hours, hours per killa and gross depth.

One cusec for one hour puts about 25 mm on an acre, so 75 mm takes about three hours per killa on a 1-cusec well.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from evenfield.decision.capacity import Supply
from evenfield.decision.plan_inputs import FarmUnits
from evenfield.decision.scheduler import Schedule


@dataclass
class Application:
    killa: int
    hour: int
    source: str  # tube_well | canal
    volume_m3: float
    round_depth_mm: float  # the depth each killa of this round receives


def unit_deliveries(schedule: Schedule, supply: Supply) -> tuple[np.ndarray, np.ndarray]:
    """(U, H) pumped and canal volumes per hour (m3)."""
    return schedule.x * supply.pump_m3h[None], schedule.y * supply.canal_m3h[None]


def killa_applications(
    schedule: Schedule,
    supply: Supply,
    fu: FarmUnits,
    g_min: float,
    d_max: float,
    carry: dict | None = None,
    stop_hour: int | None = None,
) -> tuple[list[Application], dict]:
    """Apply each unit's water killa by killa.

    ``carry`` continues a round started by an earlier plan, because the season replay executes plans day by day.
    ``stop_hour`` pours only the hours before it (the executed part of a plan), while each new round's depth
    still comes from the unit's whole planned volume. The returned dict is the state to carry forward.
    """
    pump, canal = unit_deliveries(schedule, supply)
    state = {u: dict(carry[u]) for u in carry} if carry else {}
    apps: list[Application] = []
    for u in range(fu.n_units):
        order = fu.killa_order[u]
        area = fu.unit_area_m2[u]
        total = float(pump[u].sum() + canal[u].sum())
        st = state.get(u) or {"pos": 0, "filled": 0.0, "depth": None}
        remaining = total
        for h in range(supply.n_hours if stop_hour is None else min(stop_hour, supply.n_hours)):
            for src, vol in (("canal", canal[u, h]), ("tube_well", pump[u, h])):
                while vol > 1e-9:
                    if st["depth"] is None:  # start a round: one depth for every killa of the unit
                        st["depth"] = float(np.clip(1000.0 * remaining / area, g_min, d_max))
                    k = order[st["pos"]]
                    need = st["depth"] * fu.killa_area_m2[k] / 1000.0 - st["filled"]
                    take = min(vol, need)
                    apps.append(Application(k, h, src, take, st["depth"]))
                    vol -= take
                    remaining -= take
                    st["filled"] += take
                    if st["filled"] >= st["depth"] * fu.killa_area_m2[k] / 1000.0 - 1e-6:
                        st["pos"], st["filled"] = st["pos"] + 1, 0.0
                        if st["pos"] >= len(order):
                            st = {"pos": 0, "filled": 0.0, "depth": None}
        state[u] = st
    return apps, state


def patch_net_irrigation(apps: list[Application], supply: Supply, fu: FarmUnits, eta: float) -> np.ndarray:
    """(n_days, P) net depth (mm) each patch receives per plan day."""
    per_killa = np.zeros((supply.n_days, len(fu.killa_ids)))
    for ap in apps:
        per_killa[supply.day[ap.hour], ap.killa] += 1000.0 * ap.volume_m3 / fu.killa_area_m2[ap.killa]
    return eta * per_killa @ fu.weights.T


def merge_actions(actions: list[dict]) -> list[dict]:
    """Join actions of one unit and source that follow each other without a gap (end == next start) into one action.
    Idempotent; used on stored plans made before action_blocks grouped by source."""
    out: list[dict] = []
    for a in sorted(actions, key=lambda a: (a["unit_id"], a["source"], a["start"])):
        last = out[-1] if out else None
        if last and last["unit_id"] == a["unit_id"] and last["source"] == a["source"] and last["end"] == a["start"]:
            last["end"] = a["end"]
            last["hours"] = round(last["hours"] + a["hours"], 2)
            last["volume_m3"] = round(last["volume_m3"] + a["volume_m3"], 1)
            for k, lab in zip(a["killas"], a["killa_labels"], strict=True):
                if k not in last["killas"]:
                    last["killas"].append(k)
                    last["killa_labels"].append(lab)
            continue
        out.append({**a, "killas": list(a["killas"]), "killa_labels": list(a["killa_labels"])})
    return sorted(out, key=lambda a: (a["start"], a["unit_id"], a["source"]))


def action_blocks(apps: list[Application], supply: Supply, fu: FarmUnits) -> list[dict]:
    """Consecutive hours of one unit and source -> one action with its killas, times and hours per killa."""
    if not apps:
        return []
    # grouped by unit and source first: a unit can take pump and canal water in the same hours
    rows = sorted(apps, key=lambda ap: (int(fu.killa_unit[ap.killa]), ap.source, ap.hour))
    blocks: list[dict] = []
    for ap in rows:
        u = int(fu.killa_unit[ap.killa])
        last = blocks[-1] if blocks else None
        if last and last["_u"] == u and last["source"] == ap.source and ap.hour <= last["_h1"] + 1:
            last["_h1"] = max(last["_h1"], ap.hour)
            last["_vol"] += ap.volume_m3
            if ap.killa not in last["_k"]:
                last["_k"].append(ap.killa)
            continue
        blocks.append(
            {
                "_u": u,
                "_h0": ap.hour,
                "_h1": ap.hour,
                "_vol": ap.volume_m3,
                "_k": [ap.killa],
                "source": ap.source,
                "gross_mm": round(ap.round_depth_mm, 0),
            }
        )
    out = []
    for b in sorted(blocks, key=lambda b: b["_h0"]):
        rate = supply.canal_m3h if b["source"] == "canal" else supply.pump_m3h
        hours = float((rate[b["_h0"] : b["_h1"] + 1] > 0).sum())
        mean_rate = float(rate[b["_h0"] : b["_h1"] + 1][rate[b["_h0"] : b["_h1"] + 1] > 0].mean()) if hours else 0.0
        # hours to put the depth on one full killa (part-killas at the boundary take less)
        per_killa = b["gross_mm"] * float(np.max(fu.killa_area_m2)) / 1000.0 / max(mean_rate, 1e-9)
        start = supply.hours[b["_h0"]]
        end = supply.hours[b["_h1"]] + pd.Timedelta(hours=1)
        out.append(
            {
                "unit_id": fu.unit_ids[b["_u"]],
                "killas": [fu.killa_ids[k] for k in b["_k"]],
                "killa_labels": [fu.killa_labels[k] for k in b["_k"]],
                "source": b["source"],
                "start": start.strftime("%Y-%m-%dT%H:%M+05:00"),
                "end": end.strftime("%Y-%m-%dT%H:%M+05:00"),
                "hours": hours,
                "hours_per_killa": round(per_killa, 1),
                "gross_mm": b["gross_mm"],
                "volume_m3": round(b["_vol"], 1),
                "day": int(supply.day[b["_h0"]]),
            }
        )
    return out
