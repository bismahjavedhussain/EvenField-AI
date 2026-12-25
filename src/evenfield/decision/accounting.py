"""Value accounting: every plan re-scored with the full FAO-56 simulator (v2, WP5).

For a schedule, the water is applied killa by killa (:mod:`evenfield.decision.actions`). The resulting
per-patch net depths are rolled out over the joint samples (expected values) or over the actual outcome
(realised values: the weather that happened and the reanalysis state). The scores are:
* **Wheat at risk.** FAO-33 1 - Ya/Ym = Ky (1 - ETa/ETc), with each day's ET deficit counted against seasonal
  ETc (Ky Ym sum_d (ETc - ETa) / ETc_season), in maunds per acre and in PKR per acre at the procurement price.
* **Water.** Applied (gross), infiltrated (x efficiency), stored in the root zone (infiltrated minus the extra
  deep percolation the plan causes) and lost (applied minus stored), in m3.
* **Energy.** Pump hours, fuel or electricity, PKR and CO2 for the plan's well type.
* **Stress-days.** Field-equivalent days above the stress line (RAW from the no-plan rollout).
* **Served before stress.** For each unit, whether the plan starts watering it no later than the first day its
  average would pass RAW without irrigation.
"""

from __future__ import annotations

import numpy as np

from evenfield.decision import actions as act
from evenfield.decision.capacity import Supply
from evenfield.decision.farm import FarmStatic
from evenfield.decision.plan_inputs import FarmUnits
from evenfield.decision.scheduler import Schedule
from evenfield.registry.assumptions import Assumptions
from evenfield.uq import events as ev
from evenfield.uq.joint import JointSamples, run_physics

ACRE_M2 = 4046.8564224


def energy_totals(schedule: Schedule, supply: Supply) -> dict[str, float]:
    """Rounded the way the farmer sees it (hours 0.1, litres 0.1, kWh 0.1, PKR 1, kg 0.1); costs follow from the
    rounded quantities so the arithmetic is exact."""
    r = supply.rates
    hours = round(float(schedule.x.sum()), 1)
    fuel = round(hours * r.fuel_l_per_h, 1)
    kwh = round(hours * r.kwh_per_h, 1)
    if r.energy == "diesel":
        cost = round(fuel * r.cost_pkr_per_h / max(r.fuel_l_per_h, 1e-9), 0)
        co2 = round(fuel * r.co2_kg_per_h / max(r.fuel_l_per_h, 1e-9), 1)
    elif r.energy == "grid":
        cost = round(kwh * r.cost_pkr_per_h / max(r.kwh_per_h, 1e-9), 0)
        co2 = round(kwh * r.co2_kg_per_h / max(r.kwh_per_h, 1e-9), 1)
    else:
        cost, co2 = 0.0, 0.0
    return {
        "pump_hours": hours,
        "fuel_l": fuel,
        "energy_kwh": kwh,
        "energy_cost_pkr": cost,
        "co2_kg": co2,
        "canal_hours": round(float((schedule.y > 0).sum()), 1),
    }


def plan_net(schedule: Schedule, supply: Supply, fu: FarmUnits, a: Assumptions) -> tuple[np.ndarray, list, dict]:
    apps, state = act.killa_applications(
        schedule, supply, fu, float(a["min_gross_mm_per_irrigation"]), float(a["max_gross_mm_per_day"])
    )
    net = act.patch_net_irrigation(apps, supply, fu, float(a["application_efficiency"]))
    return net, apps, state


def score(
    name: str,
    schedule: Schedule,
    supply: Supply,
    fu: FarmUnits,
    farm: FarmStatic,
    js: JointSamples,
    a: Assumptions,
    etc_season: float,
    de0: np.ndarray,
    canopy: str = "persist",
) -> dict:
    """Metrics of one plan over the samples in ``js`` (which must already hold the no-plan rollout)."""
    net, apps, _ = plan_net(schedule, supply, fu, a)
    if name != "none":
        run_physics(farm.inp, js, de0, {name: net}, canopy=canopy)
    m = js.physics[name if name in js.physics else "none"]
    raw = js.raw
    patch_area = farm.patch_areas_m2()
    field_acres = patch_area.sum() / ACRE_M2
    ky, ym, price = (
        float(a["ky_wheat_seasonal"]),
        float(a["expected_yield_maunds_per_acre"]),
        float(a["wheat_price_pkr_per_maund"]),
    )
    deficit = js.etp[name] - js.etc[name]  # (M, 7, P) ET lost to stress
    loss_maunds_acre = ky * ym * deficit.sum(1) / etc_season  # (M, P) relative yield loss x Ym
    loss_field = (loss_maunds_acre * patch_area).sum(1) / patch_area.sum()  # (M,) farm average maunds per acre

    applied = float(sum(ap.volume_m3 for ap in apps))
    infiltrated = float(a["application_efficiency"]) * applied
    extra_dp = (js.deep_percolation[name] - js.deep_percolation["none"]).sum(1) + js.dp_day0.get(name, 0.0)
    extra_dp_m3 = (np.maximum(extra_dp, 0.0) * patch_area / 1000.0).sum(1)  # (M,)
    stored = np.clip(infiltrated - extra_dp_m3, 0.0, infiltrated)

    # a unit is stressed when at least theta of its area is past its stress line (M02), here and in the replay
    theta = float(a["unit_stress_area_share"])
    flag_no = ev.unit_flag_exceeds(js.physics["none"], raw, fu.unit_of_patch, theta, patch_area)  # (M, 7, U)
    first_stress = ev.first_stress_lead(flag_no)  # (M, U), 8 = none within the horizon
    flag0 = ev.unit_flag_exceeds(js.dr0[:, None, :], raw[:, :1, :], fu.unit_of_patch, theta, patch_area)[:, 0]
    first_stress = np.where(flag0, 0, first_stress)  # already stressed on the issue day
    start = np.full(fu.n_units, 99)
    for ap in apps:
        u = int(fu.killa_unit[ap.killa])
        start[u] = min(start[u], int(supply.day[ap.hour]))
    served = (first_stress >= 8) | (start[None, :] <= first_stress)

    out = {
        "policy": name,
        "status": schedule.status,
        "method": schedule.method,
        "wheat_loss_maunds_per_acre": float(loss_field.mean()),
        "wheat_loss_maunds_per_acre_p90": float(np.percentile(loss_field, 90)),
        "wheat_loss_pkr_per_acre": float(loss_field.mean() * price),
        "wheat_loss_maunds_farm": float(loss_field.mean() * field_acres),
        "stress_days": float(ev.expected_unit_stress_days(m, raw, fu.unit_of_patch, theta, patch_area)),
        "share_stressed_by_day": ev.share_of_field_stressed(m, raw).tolist(),
        "unit_stressed": ev.unit_stressed(m, raw, fu.unit_of_patch, theta, patch_area).tolist(),
        "unit_average_stressed": ev.unit_average_stressed(m, raw, fu.unit_of_patch).tolist(),
        "water_applied_m3": round(applied, 1),
        "water_infiltrated_m3": round(infiltrated, 1),
        "water_stored_m3": round(float(stored.mean()), 1),
        "water_lost_m3": round(applied - float(stored.mean()), 1),
        "served_before_stress": served.mean(0).tolist(),
        "all_units_served": float(served.all(1).mean()),
        "unit_first_irrigation_day": [int(v) if v < 99 else None for v in start],
        "n_samples": int(m.shape[0]),
        "end_depletion_mm": float(m[:, -1].mean()),
        "unit_gross_mm": [round(float(v), 1) for v in schedule.g.sum(1)],
    }
    out |= energy_totals(schedule, supply)
    return out
