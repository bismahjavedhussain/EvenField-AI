"""Season replay summaries shared by the pilot's ``scripts/season_outputs.py`` and the farms pipeline.

* ``TOTAL_KEYS`` and ``VALUE_KEYS``: the season totals and comparisons, with their units;
* :func:`value_vs_b2`: EvenField against usual practice (or any policy) on one value definition;
* :func:`series`: the daily series of one policy, with cumulative water, energy, CO2, stress-days and wheat loss.
"""

from __future__ import annotations

import numpy as np

ACRE_M2 = 4046.8564224  # international acre
TOTAL_KEYS = {
    "water_m3": "m3",
    "pumped_m3": "m3",
    "pump_hours": "h",
    "canal_hours": "h",
    "fuel_l": "L",
    "energy_kwh": "kWh",
    "energy_cost_pkr": "PKR",
    "co2_kg": "kg",
    "wheat_loss_maunds_per_acre": "maund/acre",
    "stress_days": "d",
    "days_all_units_served": "",
    "patch_stress_days": "d",
    "deep_percolation_mm": "mm",
    "irrigation_events": "",
}
VALUE_KEYS = {
    "water_m3": "m3",
    "water_pct": "%",
    "diesel_l": "L",
    "energy_pkr": "PKR",
    "co2_kg": "kg",
    "wheat_maunds_per_acre": "maund/acre",
    "wheat_pkr_per_acre": "PKR/acre",
    "stress_days_avoided": "d",
    "rupees_per_acre": "PKR/acre",
    "days_all_units_served_b5": "",
    "days_all_units_served_b2": "",
}


def with_depth(totals: dict, area_m2: float) -> dict:
    """Add each plan's season water as a depth over the farm (mm) to a snapshot's season totals, in place.

    The depth is ``season.<plan>.water_m3`` spread over the farm's area, so it carries no registry key of its own
    (the snapshot's KeyedValue has no field to name the source; it is always that plan's water_m3). It lets the
    dashboard say what drives a large saving (a baseline that floods 1,900 mm, much of it draining past the roots:
    QA of 25 Dec 2026)."""
    for t in totals.values():
        w = t.get("water_m3")
        if isinstance(w, dict) and w.get("value") is not None and area_m2 > 0:
            t["water_mm"] = {
                "value": round(float(w["value"]) / area_m2 * 1000.0, 1),
                "unit": "mm",
                "registry_key": None,
            }
    return totals


def value_vs_b2(b2: dict, b5: dict, acres: float, price: float) -> dict:
    wheat = b2["wheat_loss_maunds_per_acre"] - b5["wheat_loss_maunds_per_acre"]
    energy = b2["energy_cost_pkr"] - b5["energy_cost_pkr"]
    return {
        "water_m3": round(b2["water_m3"] - b5["water_m3"], 1),
        "water_pct": round(100.0 * (b2["water_m3"] - b5["water_m3"]) / max(b2["water_m3"], 1e-9), 2),
        "diesel_l": round(b2["fuel_l"] - b5["fuel_l"], 1),
        "energy_pkr": round(energy, 0),
        "co2_kg": round(b2["co2_kg"] - b5["co2_kg"], 1),
        "wheat_maunds_per_acre": round(wheat, 4),
        "wheat_pkr_per_acre": round(wheat * price, 0),
        "stress_days_avoided": round(b2["stress_days"] - b5["stress_days"], 3),
        "rupees_per_acre": round(wheat * price + energy / acres, 0),
        "days_all_units_served_b5": b5["days_all_units_served"],
        "days_all_units_served_b2": b2["days_all_units_served"],
    }


def series(day_recs: list[dict], rates, area_m2: float) -> dict:
    keys = (
        "date",
        "dr_mean",
        "raw_mean",
        "taw_mean",
        "share_stressed",
        "rain_mm",
        "et0_mm",
        "water_m3",
        "pump_hours",
        "loss_maunds_per_acre",
        "unit_gross_mm",
        "units_stressed",
        "stress_area",
        "deep_percolation_mm",
    )
    out = {k: [d[k] for d in day_recs] for k in keys}
    out["band_lo"] = [None if d["band"] is None else round(d["band"][0], 1) for d in day_recs]
    out["band_hi"] = [None if d["band"] is None else round(d["band"][1], 1) for d in day_recs]
    hours = np.cumsum(out["pump_hours"])
    out["cum_water_m3"] = np.round(np.cumsum(out["water_m3"]), 1).tolist()
    out["cum_pump_hours"] = np.round(hours, 1).tolist()
    out["cum_diesel_l"] = np.round(hours * rates.fuel_l_per_h, 1).tolist()
    out["cum_pkr"] = np.round(hours * rates.cost_pkr_per_h, 0).tolist()
    out["cum_co2_kg"] = np.round(hours * rates.co2_kg_per_h, 1).tolist()
    out["cum_stress_days"] = np.round(np.cumsum(out["stress_area"]), 3).tolist()  # one stress flag per unit (M02)
    out["cum_loss_maunds_per_acre"] = np.round(np.cumsum(out["loss_maunds_per_acre"]), 4).tolist()
    out["all_units_served"] = [not any(u) for u in out["units_stressed"]]
    out["irrigation_mm"] = [round(1000.0 * w / area_m2, 1) for w in out["water_m3"]]  # farm-average gross depth
    for k in ("dr_mean", "raw_mean", "taw_mean", "share_stressed", "rain_mm", "et0_mm", "water_m3"):
        out[k] = np.round(out[k], 3 if k == "share_stressed" else 1).tolist()
    return out
