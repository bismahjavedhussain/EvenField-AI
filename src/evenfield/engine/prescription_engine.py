"""Agronomic decision engine: sub-field depletion forecasts to irrigation prescriptions for Pakistani farms.

Input, per management zone: the Phase 3 forecast of FAO-56 root-zone depletion Dr for the next 7 days,
under a no-irrigation scenario, as conformalised quantiles, plus TAW and RAW (p TAW). The engine decides:

1. **When.** The first lead day on which P(Dr > RAW), the probability that the crop enters water stress
   (FAO-56 Eq. 84: Ks < 1), reaches the farmer's risk threshold. The probability is read off the
   calibrated quantile function, so it inherits the conformal coverage of Phase 3.
2. **How much.** The deficit is the median depletion on that day, the net depth that refills the root zone
   to field capacity (FAO-56 ch. 8). Dividing by the field application efficiency of basin and border
   irrigation gives the gross depth, stated in 5 mm steps. One irrigation applies at most the recommended
   75 mm. FAO-56 only requires the net depth to stay at or below the depletion, so a deeper deficit is
   refilled over successive turns, each re-forecast. The net depth stored is gross × efficiency.
3. **How long, and at what cost.** Tube-well runtime from the pump discharge. Energy from hydraulic
   power (P = ρ g Q H / η). Fuel, electricity or zero marginal cost by energy source, priced with live
   inputs. CO₂ from emission factors. Every reported figure is derived from the rounded depth, hours, litres
   and kWh stated to the farmer, so the advice multiplies out exactly.
4. **Compared with what.** The documented practice: a uniform 75 mm flood per irrigation (the Punjab
   recommendation, Ahmad & Choi 2021) applied to the whole field once any part needs water. Savings come
   from zones that do not need water and from deficits smaller than the flood. Raising ``max_gross_mm``
   above 75 mm allows deeper single irrigations, whose savings can be negative.

Guardrails:
* Solar wells: pumping is free at the margin, so over-application is the main risk. Prescriptions are
  capped at the deficit and flagged.
* Waterlogging: no irrigation is advised when the root zone is near field capacity and surface SSM is
  high.
* Canal turns: when a warabandi turn falls before the stress day, the advice is to use the canal water
  first and pump only if the turn is missed.

Every constant below is cited in-line and in docs/PROBLEM_AND_CLAIMS.md (Phase 4 claims).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import numpy as np

from evenfield.models.st_fusion_net import QUANTILES

# ----------------------------------------------------------------------------------- units and constants
ACRE_M2 = 4046.8564224  # international acre
LITRES_PER_MM_ACRE = ACRE_M2  # 1 mm over 1 m^2 = 1 L
CUSEC_LPS = 28.316846592  # 1 ft^3/s
G = 9.80665  # m s^-2
RHO_WATER = 1000.0  # kg m^-3
EVENT_DEPTH_BASELINE_MM = 75.0  # recommended flood depth per irrigation in Punjab (Ahmad & Choi 2021)

Energy = Literal["diesel", "grid", "solar", "canal"]
Risk = Literal["cautious", "balanced", "water-saving"]

# risk appetite -> stress-probability threshold for scheduling
RISK_THRESHOLD: dict[str, float] = {"cautious": 0.2, "balanced": 0.5, "water-saving": 0.8}


@dataclass(frozen=True)
class Prices:
    """Live energy prices (PKR). Defaults are the values verified on 2026-12-19."""

    diesel_pkr_per_l: float = 314.0  # OGRA high-speed diesel price
    grid_pkr_per_kwh: float = 28.90  # NEPRA uniform agricultural tube-well tariff, energy charge (Feb 2026)
    grid_fixed_pkr_per_kw_month: float = 400.0  # fixed charge: not marginal, so excluded from per-event savings


@dataclass(frozen=True)
class EmissionFactors:
    diesel_kg_co2_per_l: float = 2.68  # IPCC 2006: 74,100 kg CO2/TJ x 43.0 TJ/Gg x 0.84 kg/L
    grid_kg_co2_per_kwh: float = 0.278  # NEPRA IGCEP 2025-35, FY2024-25 base case (per kWh generated)


DIESEL_KWH_PER_L = 10.0  # lower heating value: 43.0 MJ/kg x 0.84 kg/L = 36.1 MJ/L


@dataclass(frozen=True)
class PumpProfile:
    """Tube-well or canal supply for one farm. Unknown values fall back to documented Punjab norms.

    Defaults:
    * discharge: the common "1 cusec" private tube well;
    * head: 12 m in total (water table 5-15 m in central Punjab, plus drawdown);
    * efficiency: measured on Pakistani pumpsets, about 35 % wire-to-water for electric and 12 %
      fuel-to-water for diesel (54 % and 48 % of the Nebraska performance criteria);
    * diesel fuel use: anchored to field measurements of local engines, 1.5-2.5 L/h (IWMI WP-64). The
      World Bank survey gives 1.6 L/h at 12 hp and 2.1 L/h at 16 hp, and :func:`diesel_l_per_h_for_hp`
      interpolates that pair.
    """

    energy: Energy = "diesel"
    discharge_lps: float = CUSEC_LPS
    lift_m: float = 12.0
    wire_to_water_efficiency: float = 0.35  # grid and solar pumpsets
    fuel_to_water_efficiency: float = 0.12  # diesel pumpsets (used to estimate discharge from engine power)
    diesel_l_per_h: float | None = 2.0  # field-measured; None switches to the physics estimate

    def water_power_kw(self) -> float:
        return RHO_WATER * G * (self.discharge_lps / 1000.0) * self.lift_m / 1000.0

    def input_power_kw(self) -> float:
        """Electrical input (grid/solar) or fuel power (diesel) for the stated discharge and head."""
        eff = self.fuel_to_water_efficiency if self.energy == "diesel" else self.wire_to_water_efficiency
        return self.water_power_kw() / max(eff, 1e-3)

    def fuel_l_per_h(self) -> float:
        if self.diesel_l_per_h is not None:
            return self.diesel_l_per_h
        return self.input_power_kw() / DIESEL_KWH_PER_L

    def m3_per_h(self) -> float:
        return self.discharge_lps * 3.6


def diesel_l_per_h_for_hp(hp: float) -> float:
    """Fuel use of local tube-well diesel engines from the World Bank survey pair (12 hp: 1.6 L/h, 16 hp: 2.1 L/h)."""
    return float(np.clip(1.6 + (hp - 12.0) * (2.1 - 1.6) / 4.0, 0.8, 5.0))


def discharge_from_power(power_kw: float, lift_m: float, energy: Energy) -> float:
    """Discharge (L/s) a pumpset of rated input power can lift: Q = eta P / (rho g H)."""
    eff = PumpProfile.fuel_to_water_efficiency if energy == "diesel" else PumpProfile.wire_to_water_efficiency
    if energy == "diesel":  # rated shaft power of a diesel engine: fuel power is shaft / ~0.3 engine efficiency
        eff = eff / 0.30
    return 1000.0 * eff * power_kw * 1000.0 / (RHO_WATER * G * max(lift_m, 1.0))


@dataclass(frozen=True)
class Policy:
    risk: Risk = "balanced"
    application_efficiency: float = 0.60  # field application efficiency of surface (basin/border) irrigation
    min_net_mm: float = 10.0  # smaller refills are not worth a flood irrigation
    round_mm: float = 5.0  # applied depths are stated in 5 mm steps
    # One flood irrigation applies at most the recommended Punjab depth. FAO-56 (ch. 8) only requires the net
    # depth to stay at or below the root-zone depletion, so a larger deficit is refilled over successive turns,
    # each re-forecast, instead of in a single flood a basin cannot hold.
    max_gross_mm: float = EVENT_DEPTH_BASELINE_MM
    solar_hours_per_day: float = 7.0  # useful pumping hours per clear winter day
    waterlog_ssm: float = 0.80  # surface wetness above which the soil is treated as wet
    waterlog_dr_fraction: float = 0.2  # root zone within 20 % of field capacity

    @property
    def stress_threshold(self) -> float:
        return RISK_THRESHOLD[self.risk]


@dataclass
class ZoneForecast:
    """Phase 3 output aggregated to one management zone (depths in mm)."""

    zone_id: str
    label: str
    area_acres: float
    taw_mm: float
    raw_mm: float
    dr0_mm: float
    dr_quantiles: np.ndarray  # (7 leads, 7 quantiles) under the no-irrigation scenario, conformalised
    ssm_median: np.ndarray | None = None  # (7,) relative SSM median
    lead_dates: list[str] = field(default_factory=list)


@dataclass
class ZonePrescription:
    zone_id: str
    label: str
    area_acres: float
    irrigate: bool
    irrigate_by_lead: int | None
    irrigate_by_date: str | None
    stress_probability: list[float]
    deficit_mm: float  # median depletion on the irrigation day: the net depth that would refill to field capacity
    net_mm: float  # net depth this irrigation stores in the root zone (gross x application efficiency)
    gross_mm: float  # depth to apply at the field (what the pump or canal delivers)
    litres_per_acre: float
    volume_m3: float
    pump_hours: float
    pump_days: float
    fuel_l: float
    energy_kwh: float
    energy_cost_pkr: float
    co2_kg: float
    baseline_volume_m3: float
    baseline_cost_pkr: float
    saved_m3: float
    saved_pkr: float
    saved_co2_kg: float
    source: str
    notes: list[str] = field(default_factory=list)


@dataclass
class FieldPlan:
    field_name: str
    issue_date: str
    energy: str
    risk: str
    zones: list[ZonePrescription]
    totals: dict[str, float]
    prices: dict[str, float]
    assumptions: dict[str, Any]
    capacity: dict[str, Any] = field(default_factory=dict)  # pumping time against the time left before stress

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ----------------------------------------------------------------------------------- core maths
def exceedance_probability(quantiles: np.ndarray, threshold: float, taus: tuple[float, ...] = QUANTILES) -> float:
    """P(X > threshold) from monotone quantiles by linear interpolation of the quantile function.

    Below the 5 % quantile the probability is reported as ≥ 0.95; above the 95 % quantile as ≤ 0.05 (the
    tails beyond the outermost quantiles are not resolved).
    """
    q = np.maximum.accumulate(np.asarray(quantiles, dtype=float))
    t = np.asarray(taus, dtype=float)
    if threshold <= q[0]:
        return float(1.0 - t[0])
    if threshold >= q[-1]:
        return float(1.0 - t[-1])
    tau = float(np.interp(threshold, q, t))
    return float(1.0 - tau)


def energy_for_volume(volume_m3: float, pump: PumpProfile, prices: Prices, ef: EmissionFactors) -> dict[str, float]:
    hours = volume_m3 / max(pump.m3_per_h(), 1e-6)
    out = {"pump_hours": hours, "fuel_l": 0.0, "energy_kwh": 0.0, "cost_pkr": 0.0, "co2_kg": 0.0}
    if pump.energy == "canal":
        out["pump_hours"] = 0.0
        return out
    if pump.energy == "diesel":
        fuel = hours * pump.fuel_l_per_h()
        out.update(
            fuel_l=fuel,
            energy_kwh=fuel * DIESEL_KWH_PER_L,
            cost_pkr=fuel * prices.diesel_pkr_per_l,
            co2_kg=fuel * ef.diesel_kg_co2_per_l,
        )
        return out
    kwh = hours * pump.input_power_kw()
    out["energy_kwh"] = kwh
    if pump.energy == "grid":
        out.update(cost_pkr=kwh * prices.grid_pkr_per_kwh, co2_kg=kwh * ef.grid_kg_co2_per_kwh)
    return out  # solar: zero marginal cost and zero operating emissions


def round_to(x: float, step: float) -> float:
    return float(step * np.round(x / step)) if step > 0 else float(x)


def reported_energy(volume_m3: float, pump: PumpProfile, prices: Prices, ef: EmissionFactors) -> dict[str, float]:
    """:func:`energy_for_volume` rounded the way an advisory states it (hours 0.01 h, fuel 0.1 L, energy 0.1 kWh).

    Cost and CO₂ are computed from the rounded fuel or energy, so "566.0 L at Rs 314" is exactly the cost shown.
    """
    e = energy_for_volume(volume_m3, pump, prices, ef)
    fuel, kwh = round(e["fuel_l"], 1), round(e["energy_kwh"], 1)
    out = {"pump_hours": round(e["pump_hours"], 2), "fuel_l": fuel, "energy_kwh": kwh, "cost_pkr": 0.0, "co2_kg": 0.0}
    if pump.energy == "diesel":
        out.update(cost_pkr=round(fuel * prices.diesel_pkr_per_l), co2_kg=round(fuel * ef.diesel_kg_co2_per_l, 1))
    elif pump.energy == "grid":
        out.update(cost_pkr=round(kwh * prices.grid_pkr_per_kwh), co2_kg=round(kwh * ef.grid_kg_co2_per_kwh, 1))
    return out


def prescribe_zone(
    z: ZoneForecast,
    pump: PumpProfile,
    prices: Prices,
    policy: Policy,
    ef: EmissionFactors,
    canal_turn_lead: int | None = None,
    field_floods: bool | None = None,
    baseline_source: Energy | None = None,
) -> ZonePrescription:
    """``field_floods``: whether the usual practice floods this zone this week. A farmer floods the whole field
    once any part needs water, so :func:`prescribe_field` sets it from all zones together, along with
    ``baseline_source``, the supply of that whole-field flood (canal turn or tube well)."""
    dq = np.asarray(z.dr_quantiles, dtype=float)
    p_stress = [exceedance_probability(dq[i], z.raw_mm) for i in range(dq.shape[0])]
    notes: list[str] = []
    lead = next((i + 1 for i, p in enumerate(p_stress) if p >= policy.stress_threshold), None)

    # waterlogging guardrail: wet root zone and wet surface -> never irrigate
    wet_surface = z.ssm_median is not None and float(np.nanmax(z.ssm_median[:2])) >= policy.waterlog_ssm
    if z.dr0_mm <= policy.waterlog_dr_fraction * z.taw_mm and wet_surface:
        lead = None
        notes.append("soil is wet: irrigating now risks waterlogging and salinity build-up")

    deficit = net = gross = 0.0
    if lead is not None:
        deficit = float(np.clip(dq[lead - 1, 3], 0.0, z.taw_mm))  # median depletion on the irrigation day
        if deficit < policy.min_net_mm:
            notes.append(f"stress expected but the refill ({deficit:.0f} mm) is below {policy.min_net_mm:.0f} mm: wait")
            lead, deficit = None, 0.0
    if lead is not None:
        full = deficit / policy.application_efficiency  # gross depth of a full refill to field capacity
        gross = min(max(round_to(full, policy.round_mm), policy.round_mm), policy.max_gross_mm)
        net = min(gross * policy.application_efficiency, deficit)
        if deficit - net >= policy.round_mm:
            notes.append(
                f"refills {net:.0f} of the {deficit:.0f} mm deficit: one irrigation is capped at "
                f"{policy.max_gross_mm:.0f} mm, so the rest follows on a later turn (re-forecast daily)"
            )
    if pump.energy == "solar" and gross > 0:
        notes.append(
            "solar well: pumping is free at the margin, so apply only this depth; extra water drains to "
            "the water table and raises waterlogging risk"
        )
    source = pump.energy
    if lead is not None and canal_turn_lead is not None and canal_turn_lead <= lead:
        source = "canal"
        notes.append(f"use the canal turn on day {canal_turn_lead}; pump only if the turn is missed")

    area = round(z.area_acres, 2)  # every figure below follows from the depth and area stated to the farmer
    volume = round(gross / 1000.0 * area * ACRE_M2, 1)  # m3
    used_pump = PumpProfile(**(asdict(pump) | {"energy": "canal"})) if source == "canal" else pump
    e = reported_energy(volume, used_pump, prices, ef)
    days = e["pump_hours"] / policy.solar_hours_per_day if pump.energy == "solar" else e["pump_hours"] / 24.0

    # baseline practice: a uniform 75 mm flood over the zone whenever the field is irrigated this week
    floods = (lead is not None) if field_floods is None else field_floods
    base_volume = round(EVENT_DEPTH_BASELINE_MM / 1000.0 * area * ACRE_M2, 1) if floods else 0.0
    b_src = baseline_source or source
    base_pump = PumpProfile(**(asdict(pump) | {"energy": "canal"})) if b_src == "canal" else pump
    b = reported_energy(base_volume, base_pump, prices, ef)
    if lead is not None and gross > EVENT_DEPTH_BASELINE_MM:
        notes.append(f"deeper than the usual {EVENT_DEPTH_BASELINE_MM:.0f} mm flood: the deficit needs it")
    return ZonePrescription(
        zone_id=z.zone_id,
        label=z.label,
        area_acres=area,
        irrigate=lead is not None,
        irrigate_by_lead=lead,
        irrigate_by_date=z.lead_dates[lead - 1] if lead is not None and len(z.lead_dates) >= lead else None,
        stress_probability=[round(p, 3) for p in p_stress],
        deficit_mm=round(deficit, 1),
        net_mm=round(net, 1),
        gross_mm=round(gross, 1),
        litres_per_acre=round(gross * LITRES_PER_MM_ACRE, -1),
        volume_m3=volume,
        pump_hours=e["pump_hours"],
        pump_days=round(days, 2),
        fuel_l=e["fuel_l"],
        energy_kwh=e["energy_kwh"],
        energy_cost_pkr=e["cost_pkr"],
        co2_kg=e["co2_kg"],
        baseline_volume_m3=base_volume,
        baseline_cost_pkr=b["cost_pkr"],
        saved_m3=round(base_volume - volume, 1),
        saved_pkr=round(b["cost_pkr"] - e["cost_pkr"], 0),
        saved_co2_kg=round(b["co2_kg"] - e["co2_kg"], 1),
        source=source,
        notes=notes,
    )


def prescribe_field(
    field_name: str,
    issue_date: str,
    zones: list[ZoneForecast],
    pump: PumpProfile | None = None,
    prices: Prices | None = None,
    policy: Policy | None = None,
    ef: EmissionFactors | None = None,
    canal_turn_lead: int | None = None,
) -> FieldPlan:
    pump, prices, policy, ef = pump or PumpProfile(), prices or Prices(), policy or Policy(), ef or EmissionFactors()
    rx = [prescribe_zone(z, pump, prices, policy, ef, canal_turn_lead) for z in zones]
    leads = [r.irrigate_by_lead for r in rx if r.irrigate]
    if leads:  # the usual practice floods every zone once any of them needs water, from one supply
        event = min(leads)
        on_canal = canal_turn_lead is not None and canal_turn_lead <= event
        b_src: Energy = "canal" if on_canal else pump.energy
        rx = [
            prescribe_zone(z, pump, prices, policy, ef, canal_turn_lead, field_floods=True, baseline_source=b_src)
            for z in zones
        ]
    # most urgent first: earliest stress day, then highest stress probability, then deepest deficit
    rx.sort(key=lambda r: (r.irrigate_by_lead or 99, -max(r.stress_probability), -r.deficit_mm))
    keys = (
        "volume_m3",
        "pump_hours",
        "fuel_l",
        "energy_kwh",
        "energy_cost_pkr",
        "co2_kg",
        "baseline_volume_m3",
        "baseline_cost_pkr",
        "saved_m3",
        "saved_pkr",
        "saved_co2_kg",
    )
    totals = {k: round(float(sum(getattr(r, k) for r in rx)), 2) for k in keys}
    totals["area_acres"] = round(float(sum(r.area_acres for r in rx)), 2)
    totals["zones_to_irrigate"] = int(sum(r.irrigate for r in rx))
    return FieldPlan(
        field_name=field_name,
        issue_date=issue_date,
        energy=pump.energy,
        risk=policy.risk,
        zones=rx,
        totals=totals,
        prices=asdict(prices),
        assumptions={
            "pump": asdict(pump) | {"m3_per_h": round(pump.m3_per_h(), 3), "input_kw": round(pump.input_power_kw(), 3)},
            "policy": asdict(policy) | {"stress_threshold": policy.stress_threshold},
            "emission_factors": asdict(ef),
            "baseline": f"uniform {EVENT_DEPTH_BASELINE_MM:.0f} mm flood per irrigation (Punjab recommendation)",
            "depletion_reference": "Phase 3 ST-FusionNet, no-irrigation scenario, conformalised quantiles",
        },
        capacity=pumping_capacity(rx, pump, policy),
    )


def pumping_capacity(rx: list[ZonePrescription], pump: PumpProfile, policy: Policy) -> dict[str, Any]:
    """Can one well deliver the plan before the crop stresses? Pumping hours against the hours available.

    The advice is issued at the end of day t0 and each zone is due by the end of its lead day, so a zone due on
    lead L has 24 L hours (solar: L clear-day pumping windows). When the well cannot keep up, the farmer starts
    with the most urgent zone (the plan's order) and the canal turn becomes the first source to use.
    """
    pumped = [r for r in rx if r.irrigate and r.source != "canal"]
    if not pumped:
        return {"feasible": True, "pump_hours": 0.0, "hours_available": 0.0, "start_with": None}
    per_day = policy.solar_hours_per_day if pump.energy == "solar" else 24.0
    feasible, hours = True, 0.0
    for r in pumped:  # plan order is earliest stress day first: each zone must be finished by its own day
        hours += r.pump_hours
        feasible &= hours <= per_day * (r.irrigate_by_lead or 1)
    available = per_day * max(r.irrigate_by_lead or 1 for r in pumped)
    return {
        "feasible": bool(feasible),
        "pump_hours": round(hours, 2),
        "hours_available": round(available, 1),
        "days_of_pumping": round(hours / per_day, 1),
        "start_with": pumped[0].label,
    }
