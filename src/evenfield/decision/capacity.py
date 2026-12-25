"""Hourly water supply for a plan, and what each pump hour costs (v2, WP5).

* **Tube well.** Rated discharge from ``pump_discharge_lps``.
  - Diesel: available every hour; fuel ``diesel_l_per_h`` at the OGRA price.
  - Grid: available in one daily window of ``grid_supply_hours_per_day`` hours from ``grid_window_start_hour``.
    Electrical input is rho g Q H / wire-to-water efficiency, at the NEPRA energy charge.
  - Solar: rated discharge x min(1, irradiance / ``solar_reference_irradiance_w_m2``) in every hour whose
    archive shortwave radiation reaches ``solar_min_irradiance_w_m2``; no marginal cost.
* **Canal turn** (optional). Weekly on ``canal_turn_weekday`` at ``canal_turn_start_hour`` for
  ``canal_turn_hours``, at ``canal_discharge_lps``; free at the margin.

Plan hours start at the issue time in local time (PKT). Each hour belongs to plan day d = 0..7, the calendar day
relative to the issue date, so with a 06:00 issue time d = 0 has 18 hours and d = 7 has 6.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from evenfield.engine.prescription_engine import PumpProfile
from evenfield.registry.assumptions import Assumptions

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


@dataclass
class PumpRates:
    energy: str
    rated_m3h: float
    cost_pkr_per_h: float
    fuel_l_per_h: float
    kwh_per_h: float
    co2_kg_per_h: float


def pump_rates(energy: str, a: Assumptions) -> PumpRates:
    q_lps = float(a["pump_discharge_lps"])
    rated = q_lps * 3.6
    if energy == "diesel":
        fuel = float(a["diesel_l_per_h"])
        return PumpRates(
            energy, rated, fuel * float(a["diesel_price_pkr_per_l"]), fuel, 0.0, fuel * float(a["diesel_kg_co2_per_l"])
        )
    if energy == "grid":
        pump = PumpProfile(
            energy="grid",
            discharge_lps=q_lps,
            lift_m=float(a["lift_m"]),
            wire_to_water_efficiency=float(a["wire_to_water_efficiency"]),
        )
        kwh = pump.input_power_kw()
        return PumpRates(
            energy,
            rated,
            kwh * float(a["grid_tariff_pkr_per_kwh"]),
            0.0,
            kwh,
            kwh * float(a["grid_kg_co2_per_kwh"]),
        )
    if energy == "solar":
        return PumpRates(energy, rated, 0.0, 0.0, 0.0, 0.0)
    raise ValueError(f"unknown energy source {energy!r}")


@dataclass
class Supply:
    start: pd.Timestamp  # issue time, local
    hours: pd.DatetimeIndex  # (H,) local hour starts
    day: np.ndarray  # (H,) plan day 0..7
    pump_m3h: np.ndarray  # (H,) available pump discharge (0 when unavailable)
    canal_m3h: np.ndarray  # (H,) canal flow (0 outside the turn)
    rates: PumpRates
    canal: bool

    @property
    def n_hours(self) -> int:
        return len(self.hours)

    @property
    def n_days(self) -> int:
        return int(self.day.max()) + 1

    def hour_label(self, h: int) -> str:
        return self.hours[h].strftime("%a %d %b %H:%M")


def solar_fraction(irradiance: np.ndarray, a: Assumptions) -> np.ndarray:
    ref, low = float(a["solar_reference_irradiance_w_m2"]), float(a["solar_min_irradiance_w_m2"])
    irr = np.nan_to_num(np.asarray(irradiance, dtype=float))
    return np.where(irr >= low, np.clip(irr / ref, 0.0, 1.0), 0.0)


def build_supply(
    energy: str,
    start: str | pd.Timestamp,
    a: Assumptions,
    canal: bool = False,
    n_hours: int = 168,
    shortwave: pd.Series | None = None,
) -> Supply:
    """Supply for ``n_hours`` from the issue time ``start`` (local time, naive or tz-aware)."""
    start = pd.Timestamp(start).tz_localize(None) if pd.Timestamp(start).tzinfo else pd.Timestamp(start)
    hours = pd.date_range(start, periods=n_hours, freq="h")
    day = np.asarray((hours.normalize() - start.normalize()).days, dtype=int)
    rates = pump_rates(energy, a)
    if energy == "diesel":
        pump = np.full(n_hours, rates.rated_m3h)
    elif energy == "grid":
        h0, n = int(a["grid_window_start_hour"]), int(a["grid_supply_hours_per_day"])
        on = ((hours.hour - h0) % 24) < n
        pump = np.where(on, rates.rated_m3h, 0.0)
    else:
        if shortwave is None:
            raise ValueError("the solar variant needs hourly shortwave radiation")
        # Open-Meteo stamps each hour's mean irradiance at the end of that hour
        irr = shortwave.reindex(hours + pd.Timedelta(hours=1)).to_numpy()
        pump = rates.rated_m3h * solar_fraction(irr, a)
    canal_flow = np.zeros(n_hours)
    if canal:
        wd = WEEKDAYS.index(str(a["canal_turn_weekday"]))
        h0, length = int(a["canal_turn_start_hour"]), float(a["canal_turn_hours"])
        q = float(a["canal_discharge_lps"]) * 3.6
        for i, t in enumerate(hours):
            for back in range(0, 2):  # a turn may run past midnight
                day0 = (t - pd.Timedelta(days=back)).normalize()
                if day0.weekday() != wd:
                    continue
                begin = day0 + pd.Timedelta(hours=h0)
                frac = (
                    min(t + pd.Timedelta(hours=1), begin + pd.Timedelta(hours=length)) - max(t, begin)
                ) / pd.Timedelta(hours=1)
                canal_flow[i] = max(canal_flow[i], q * float(np.clip(frac, 0.0, 1.0)))
    return Supply(start, hours, day, pump, canal_flow, rates, canal)
