"""Write the season-replay outputs from the saved runs (v2, WP6).

Reads ``data/v2/season/runs/*.json`` (written by ``scripts/run_season.py``) and writes:
* ``data/v2/season/series.json``: daily series for B2 and B5, with cumulative water, diesel, PKR, CO2,
  stress-days and wheat loss, and the cumulative KPIs of B5 against B2;
* ``data/v2/season/patches.json``: per-patch Dr/RAW for B2 and B5, one row per day, so the map can play the season;
* ``data/v2/season/totals.json``: season totals of every policy, plus the scenarios and the sensitivity table;
* registry keys ``season.*``, ``scenario.*`` and ``sensitivity.*``, and each assumption's ``sensitivity:`` line.
"""

from __future__ import annotations

import json
import time
from collections import Counter

import numpy as np

from evenfield.core.config import PROJECT_ROOT
from evenfield.decision.capacity import pump_rates
from evenfield.registry import Assumptions, Registry, write_sensitivity

SEASON = PROJECT_ROOT / "data" / "v2" / "season"
RUNS = SEASON / "runs"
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
    "deep_percolation_mm": "mm",
    "irrigation_events": "",
}
ACRE_M2 = 4046.8564224  # international acre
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


def load(label: str) -> dict:
    return json.loads((RUNS / f"{label}.json").read_text(encoding="utf-8"))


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
    out["cum_stress_days"] = np.round(np.cumsum(out["share_stressed"]), 3).tolist()
    out["cum_loss_maunds_per_acre"] = np.round(np.cumsum(out["loss_maunds_per_acre"]), 4).tolist()
    out["all_units_served"] = [not any(u) for u in out["units_stressed"]]
    out["irrigation_mm"] = [round(1000.0 * w / area_m2, 1) for w in out["water_m3"]]  # farm-average gross depth
    for k in ("dr_mean", "raw_mean", "taw_mean", "share_stressed", "rain_mm", "et0_mm", "water_m3"):
        out[k] = np.round(out[k], 3 if k == "share_stressed" else 1).tolist()
    return out


def main() -> int:
    a = Assumptions()
    reg = Registry()
    run_id = f"season-outputs-{time.strftime('%Y%m%dT%H%M%S')}"
    price = float(a["wheat_price_pkr_per_maund"])
    items: list[dict] = []

    def rec(key, value, unit, desc, interval=None):
        items.append({"key": key, "value": value, "unit": unit, "description": desc, "interval": interval})

    main_runs = [load(lab) for lab in ("main_B5", "main_rules", "main_B4_oracle")]
    acres = main_runs[0]["acres"]
    units = main_runs[0]["units"]
    pol = {}
    for r in main_runs:
        pol |= r["policies"]
    rates = pump_rates("diesel", a)
    totals = {p: v["totals"] for p, v in pol.items()}
    for p, t in totals.items():
        for k, unit in TOTAL_KEYS.items():
            rec(f"season.{p}.{k}", t[k], unit, f"Rabi 2025-26 replay, diesel well, {p}: {k}")
    val = value_vs_b2(totals["B2"], totals["B5"], acres, price)
    for k, unit in VALUE_KEYS.items():
        rec(
            f"season.b5_vs_b2.{k}",
            val[k],
            unit,
            f"Rabi 2025-26 replay: EvenField (B5) against usual practice (B2), {k}",
        )
    # EvenField against every other policy, on the same value definition
    for p in ("F", "B1", "B3", "B4", "oracle"):
        vp = value_vs_b2(totals[p], totals["B5"], acres, price)
        for k in ("rupees_per_acre", "water_m3", "wheat_maunds_per_acre", "energy_pkr", "stress_days_avoided"):
            rec(
                f"season.b5_vs_{p.lower()}.{k}",
                vp[k],
                VALUE_KEYS[k],
                f"Rabi 2025-26 replay: EvenField (B5) against {p}, {k} (positive favours B5)",
            )
    chosen = Counter(main_runs[0]["b5_chosen"].values())
    n_days = max(sum(chosen.values()), 1)
    for name, c in chosen.items():
        rec(f"season.b5_chosen.{name}", round(c / n_days, 4), "", f"share of decision days B5 chose the {name} plan")
    rec("season.n_days", n_days, "d", "decision days replayed (daily re-planning)")
    rec("season.acres", round(acres, 2), "acre", "farm area in the replay")

    # daily series and per-patch playback for B2 and B5
    area_m2 = acres * ACRE_M2
    s2, s5 = series(pol["B2"]["days"], rates, area_m2), series(pol["B5"]["days"], rates, area_m2)
    kpi_cum = {
        "water_saved_m3": np.round(np.array(s2["cum_water_m3"]) - np.array(s5["cum_water_m3"]), 1).tolist(),
        "diesel_saved_l": np.round(np.array(s2["cum_diesel_l"]) - np.array(s5["cum_diesel_l"]), 1).tolist(),
        "pkr_saved": np.round(np.array(s2["cum_pkr"]) - np.array(s5["cum_pkr"]), 0).tolist(),
        "co2_avoided_kg": np.round(np.array(s2["cum_co2_kg"]) - np.array(s5["cum_co2_kg"]), 1).tolist(),
        "wheat_protected_maunds_per_acre": np.round(
            np.array(s2["cum_loss_maunds_per_acre"]) - np.array(s5["cum_loss_maunds_per_acre"]), 4
        ).tolist(),
        "stress_days_avoided": np.round(np.array(s2["cum_stress_days"]) - np.array(s5["cum_stress_days"]), 3).tolist(),
        "served_share_b5": np.round(np.cumsum(s5["all_units_served"]) / np.arange(1, len(s5["date"]) + 1), 4).tolist(),
    }
    # cumulative energy cost by well type: the diesel main replay and the grid replay (S08); solar has no marginal cost
    cost_by_well = {"diesel": {"source": "main", "B2": s2["cum_pkr"], "B5": s5["cum_pkr"]}}
    try:
        g = load("S08")
        g_rates = pump_rates("grid", a)
        cost_by_well["grid"] = {
            "source": "S08",
            **{p: series(g["policies"][p]["days"], g_rates, area_m2)["cum_pkr"] for p in ("B2", "B5")},
        }
    except FileNotFoundError:
        pass
    SEASON.mkdir(parents=True, exist_ok=True)
    (SEASON / "series.json").write_text(
        json.dumps(
            {
                "season": "Rabi 2025-26",
                "units": units,
                "acres": round(acres, 2),
                "energy": "diesel",
                "policies": {"B2": s2, "B5": s5},
                "kpi_cumulative": kpi_cum,
                "cost_by_well": cost_by_well,
            }
        ),
        encoding="utf-8",
    )
    (SEASON / "patches.json").write_text(
        json.dumps({"dates": s5["date"], "dr_over_raw": {"B2": pol["B2"]["patches"], "B5": pol["B5"]["patches"]}}),
        encoding="utf-8",
    )

    # sampling seeds: usual practice at ten more seeds, EvenField at three more, paired by seed with usual practice
    seed_b2 = {}
    for k in range(1, 11):
        try:
            seed_b2[k] = load(f"seed{k}_B2")["policies"]["B2"]["totals"]
        except FileNotFoundError:
            continue
    if seed_b2:
        b2_all = [totals["B2"], *seed_b2.values()]
        for m in ("wheat_loss_maunds_per_acre", "water_m3", "stress_days"):
            vals = [x[m] for x in b2_all]
            rec(
                f"season.seeds.B2.{m}.min",
                min(vals),
                TOTAL_KEYS[m],
                f"usual practice over {len(vals)} sampling seeds: lowest {m}",
            )
            rec(
                f"season.seeds.B2.{m}.max",
                max(vals),
                TOTAL_KEYS[m],
                f"usual practice over {len(vals)} sampling seeds: highest {m}",
            )
        rec(
            "season.seeds.n_b2",
            len(b2_all),
            "",
            "usual-practice season replays at different sampling seeds (main run included)",
        )
    paired = [val]
    for k in range(1, 4):
        try:
            b5k = load(f"seed{k}_B5")["policies"]["B5"]["totals"]
        except FileNotFoundError:
            continue
        if k not in seed_b2:
            continue
        vk = value_vs_b2(seed_b2[k], b5k, acres, price)
        paired.append(vk)
        for m in ("rupees_per_acre", "water_m3", "wheat_maunds_per_acre", "stress_days_avoided"):
            rec(
                f"season.seed{k}.b5_vs_b2.{m}", vk[m], VALUE_KEYS[m], f"seed {k}: EvenField against usual practice, {m}"
            )
    if len(paired) > 1:
        for m in ("rupees_per_acre", "water_m3", "wheat_maunds_per_acre", "stress_days_avoided"):
            vals = [x[m] for x in paired]
            rec(
                f"season.seeds.b5_vs_b2.{m}.min", min(vals), VALUE_KEYS[m], f"over {len(vals)} paired seeds: lowest {m}"
            )
            rec(
                f"season.seeds.b5_vs_b2.{m}.max",
                max(vals),
                VALUE_KEYS[m],
                f"over {len(vals)} paired seeds: highest {m}",
            )
        rec("season.seeds.n_paired", len(paired), "", "paired EvenField and usual-practice replays (main run included)")

    # scenarios against their baselines
    scen_out = {}
    base_b5 = totals["B5"]
    for sid, desc in (
        ("S04", "no Sentinel-2 in December and January"),
        ("S08", "grid supply 8 h a day all season"),
        ("S10", "diesel price +25 %"),
    ):
        try:
            r = load(sid)
        except FileNotFoundError:
            continue
        b2, b5 = r["policies"]["B2"]["totals"], r["policies"]["B5"]["totals"]
        v = value_vs_b2(b2, b5, acres, price)
        delta = {
            "b5_wheat_loss_change_maunds_per_acre": round(
                b5["wheat_loss_maunds_per_acre"] - base_b5["wheat_loss_maunds_per_acre"], 4
            ),
            "b5_water_change_m3": round(b5["water_m3"] - base_b5["water_m3"], 1),
            "b5_energy_cost_change_pkr": round(b5["energy_cost_pkr"] - base_b5["energy_cost_pkr"], 0),
            "b5_days_all_units_served": b5["days_all_units_served"],
            "b2_days_all_units_served": b2["days_all_units_served"],
        }
        scen_out[sid] = {"description": desc, "B2": b2, "B5": b5, "b5_vs_b2": v, "vs_baseline": delta}
        for k, unit in VALUE_KEYS.items():
            rec(f"scenario.{sid}.b5_vs_b2.{k}", v[k], unit, f"scenario {sid} ({desc}): B5 against B2, {k}")
        for k, val_ in delta.items():
            rec(f"scenario.{sid}.{k}", val_, "", f"scenario {sid} ({desc}) against the main replay: {k}")
        for k in ("wheat_loss_maunds_per_acre", "water_m3", "energy_cost_pkr", "stress_days"):
            rec(f"scenario.{sid}.B5.{k}", b5[k], TOTAL_KEYS[k], f"scenario {sid}: B5 {k}")
            rec(f"scenario.{sid}.B2.{k}", b2[k], TOTAL_KEYS[k], f"scenario {sid}: B2 {k}")

    # sensitivity: B5 against B2 at each assumption's low and high end, against a matching base
    sens = {}
    try:
        base = load("sens_base")
        bv = value_vs_b2(base["policies"]["B2"]["totals"], base["policies"]["B5"]["totals"], acres, price)
        sens["base"] = bv
        for k in ("wheat_maunds_per_acre", "rupees_per_acre", "water_m3"):
            rec(f"sensitivity.base.{k}", bv[k], VALUE_KEYS[k], f"sensitivity base (every 2nd day, 50 scenarios): {k}")
        from run_season import SENSITIVITY  # type: ignore

        for name, ends in SENSITIVITY.items():
            row = {"assumption": name}
            for side in ("low", "high"):
                try:
                    r = load(f"sens_{name}_{side}")
                except FileNotFoundError:
                    continue
                v = value_vs_b2(r["policies"]["B2"]["totals"], r["policies"]["B5"]["totals"], acres, price)
                row[side] = {k: v[k] for k in ("wheat_maunds_per_acre", "rupees_per_acre", "water_m3")}
                row[f"{side}_value"] = {k: x for k, x in ends[side].items() if not k.startswith("_")}
                note = (
                    " (the turn is switched on for this run; the base run has none)" if ends[side].get("_canal") else ""
                )
                rec(
                    f"sensitivity.{name}.{side}.setting",
                    ends[side][name],
                    "",
                    f"sensitivity, the value of {name} in its {side}-end run{note}",
                )
                for k in ("wheat_maunds_per_acre", "rupees_per_acre", "water_m3"):
                    rec(
                        f"sensitivity.{name}.{side}.{k}",
                        v[k],
                        VALUE_KEYS[k],
                        f"sensitivity, {name} at its {side} end: {k}",
                    )
            sens[name] = row
            if "low" in row and "high" in row:
                payload = {
                    "metric": "season.b5_vs_b2.rupees_per_acre (every 2nd day, 50 scenarios)",
                    "base": bv["rupees_per_acre"],
                    "low": row["low"]["rupees_per_acre"],
                    "high": row["high"]["rupees_per_acre"],
                    "wheat_maunds_per_acre": [
                        row["low"]["wheat_maunds_per_acre"],
                        row["high"]["wheat_maunds_per_acre"],
                    ],
                    "water_saved_m3": [row["low"]["water_m3"], row["high"]["water_m3"]],
                    "registry_prefix": f"sensitivity.{name}",
                }
                write_sensitivity(name, payload)
    except FileNotFoundError:
        pass
    (SEASON / "totals.json").write_text(
        json.dumps(
            {"main": totals, "b5_vs_b2": val, "b5_chosen": dict(chosen), "scenarios": scen_out, "sensitivity": sens}
        ),
        encoding="utf-8",
    )
    reg.record_many(items, run_id=run_id, config=a.as_config())
    print(json.dumps({"b5_vs_b2": val, "chosen": dict(chosen)}, indent=1))
    print(f"{len(items)} registry items")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
