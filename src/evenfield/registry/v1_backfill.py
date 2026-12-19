"""Backfill the v1 headline numbers into the results registry, read from the artefacts the v1 checks write.

Sources (all produced by the v1 verification scripts):
* ``outputs/phase3/metrics_spatial_seed0.json``: the held-out ablation (every model variant) with paired
  bootstrap intervals;
* ``data/phase3/runs/spatial_seed0/crossfit/metrics.json``: the deployed 4-model ensemble with cross-conformal
  calibration: skill, coverage by target, district and lead, reliability, design-blind cross-validation;
* ``outputs/phase3/metrics_spatiotemporal_seed0.json`` and ``same_window_spatial_model.json``: the holdout in
  space and time (Rabi 2025-26), and the spatial model scored on the same cells;
* ``outputs/phase4/plan_{diesel,grid,solar}.json``: the v1 pilot prescription (10 Mar 2026).

:func:`record_phase3` and :func:`record_phase4` are called at the end of ``verify_phase3.py`` and
``verify_phase4.py`` when their checks pass, and by ``scripts/backfill_v1_registry.py``. Every key starts
with ``v1.``. Unchanged values are not appended again.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from evenfield.core.config import PROJECT_ROOT
from evenfield.registry.store import Registry

OUT = PROJECT_ROOT / "outputs"
CROSSFIT = PROJECT_ROOT / "data" / "phase3" / "runs" / "spatial_seed0" / "crossfit" / "metrics.json"
TARGET_NAME = {"ssm": "surface soil moisture", "ndmi": "canopy-water residual (NDMI)", "dr": "root-zone depletion"}
ABLATION_METRICS = {
    "ssm_skill": ("", "SSM skill vs persistence"),
    "ssm_cov90": ("", "SSM 90 % interval coverage"),
    "ndmi_skill": ("", "NDMI skill vs persistence"),
    "ndmi_cov90": ("", "NDMI 90 % interval coverage"),
    "dr_rmse": ("mm", "depletion RMSE"),
    "dr_skill_vs_fao56": ("", "depletion skill vs the FAO-56 rollout"),
    "dr_cov90": ("", "depletion 90 % interval coverage"),
    "abs_residual_mm": ("mm/day", "mean absolute water-balance residual"),
    "impossible_depletion_mm": ("mm/day", "mean depletion outside [0, TAW]"),
    "scenario_accounting_mm": ("mm", "counterfactual +75 mm water accounting error"),
}


def _load(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _item(key: str, value: Any, unit: str, description: str, interval: Any = None) -> dict[str, Any]:
    return {"key": key, "value": value, "unit": unit, "description": description, "interval": interval}


def phase3_items() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    m = _load(OUT / "phase3" / "metrics_spatial_seed0.json")
    if m is not None:
        ci = m.get("paired_bootstrap", {}).get("ssm", {}).get("_skill_ci95", {})
        pi = m["variants"]["pi_fusion"]
        items.append(_item("v1.model.parameters", int(pi["parameters"]), "", "ST-FusionNet trainable parameters"))
        for p in ("A", "B"):
            items.append(_item(f"v1.wcm.{p}", pi["wcm"][p], "", f"learned Water Cloud Model parameter {p}"))
        for variant, v in m["variants"].items():
            s = v.get("summary", {})
            for k, (unit, desc) in ABLATION_METRICS.items():
                if isinstance(s.get(k), (int, float)):
                    interval = ci.get(variant) if k == "ssm_skill" else None
                    items.append(
                        _item(f"v1.ablation.{variant}.{k}", s[k], unit, f"{desc} ({variant}, held-out)", interval)
                    )
    c = _load(CROSSFIT)
    if c is not None:
        for t, tt in c["targets"].items():
            name = TARGET_NAME.get(t, t)
            cov = tt["intervals"]["0.9"]["cqr"]["coverage"]
            items.append(_item(f"v1.coverage.{t}", cov, "", f"deployed ensemble: 90 % coverage of {name}, held-out"))
            items.append(_item(f"v1.ensemble.{t}.rmse", tt["point"]["rmse"], "mm" if t == "dr" else "", f"{name} RMSE"))
            items.append(
                _item(f"v1.ensemble.{t}.skill_vs_persistence", tt["skill_vs_persistence"], "", f"{name} skill")
            )
            for d, dd in tt.get("cqr90_by_district", {}).items():
                items.append(
                    _item(f"v1.coverage_by_district.{t}.{d}", dd["coverage"], "", f"90 % coverage of {name}, {d}")
                )
            leads = sorted(tt.get("by_lead", {}), key=int)
            if leads:
                bl = tt["by_lead"]
                items.append(
                    _item(f"v1.by_lead.{t}.skill", [bl[k]["skill_vs_persistence"] for k in leads], "", f"{name} skill")
                )
                items.append(
                    _item(f"v1.by_lead.{t}.coverage90", [bl[k]["cqr90"]["coverage"] for k in leads], "", f"{name} cov")
                )
            rel = tt.get("reliability", [])
            if rel:
                items.append(_item(f"v1.reliability.{t}.nominal", [r["nominal"] for r in rel], "", "nominal level"))
                items.append(_item(f"v1.reliability.{t}.empirical", [r["cqr"] for r in rel], "", f"{name} coverage"))
        dr_extra = c["targets"].get("dr", {}).get("extra", {})
        if "skill_vs_fao56_rollout" in dr_extra:
            items.append(
                _item("v1.ensemble.dr.skill_vs_fao56", dr_extra["skill_vs_fao56_rollout"], "", "depletion vs FAO-56")
            )
        for metric, v in c.get("design_blind_cv", {}).items():
            if isinstance(v, dict) and "mean" in v:
                items.append(_item(f"v1.design_blind_cv.{metric}.mean", v["mean"], "", f"design-blind CV {metric}"))
                items.append(_item(f"v1.design_blind_cv.{metric}.sd", v["sd"], "", f"design-blind CV {metric} sd"))
    st = _load(OUT / "phase3" / "metrics_spatiotemporal_seed0.json")
    if st is not None:
        s = st["variants"]["pi_fusion"]["summary"]
        for k in ("ssm_skill", "ndmi_skill", "dr_skill_vs_fao56", "ssm_cov90", "ndmi_cov90", "dr_cov90"):
            if isinstance(s.get(k), (int, float)):
                items.append(_item(f"v1.holdout_time.{k}", s[k], "", f"holdout in space and time (Rabi 2025-26): {k}"))
    sw = _load(OUT / "phase3" / "same_window_spatial_model.json")
    if sw is not None:
        for t, v in sw.get("spatial_model_on_spatiotemporal_test", {}).items():
            for k in ("skill_vs_persistence", "cqr90_coverage"):
                if isinstance(v.get(k), (int, float)):
                    items.append(
                        _item(f"v1.holdout_time.same_cells_spatial.{t}.{k}", v[k], "", "spatial model, same cells")
                    )
    return items


def phase4_items() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for energy in ("diesel", "grid", "solar"):
        doc = _load(OUT / "phase4" / f"plan_{energy}.json")
        if doc is None:
            continue
        plan = doc["plan"]
        units = {"volume_m3": "m3", "pump_hours": "h", "fuel_l": "L", "energy_kwh": "kWh", "energy_cost_pkr": "PKR"}
        units |= {"co2_kg": "kg", "saved_m3": "m3", "saved_pkr": "PKR", "saved_co2_kg": "kg"}
        for k, unit in units.items():
            if k in plan["totals"]:
                items.append(
                    _item(f"v1.pilot.{energy}.{k}", plan["totals"][k], unit, f"v1 pilot week total ({energy} well)")
                )
        if energy == "diesel":
            cap = plan.get("capacity", {})
            if "days_of_pumping" in cap:
                items.append(_item("v1.pilot.capacity.days_of_pumping", cap["days_of_pumping"], "d", "one-well days"))
                items.append(_item("v1.pilot.capacity.feasible", bool(cap["feasible"]), "", "well finishes in time"))
            for z in plan["zones"]:
                lab = z["label"]
                lead = z.get("irrigate_by_lead") or 1
                items.append(
                    _item(
                        f"v1.pilot.zone.{lab}.stress_probability",
                        z["stress_probability"][lead - 1],
                        "",
                        f"v1 zone {lab} P(zone-average depletion > RAW) on its irrigation day (quantile averaging)",
                    )
                )
                for k, unit in (("deficit_mm", "mm"), ("net_mm", "mm"), ("gross_mm", "mm"), ("pump_hours", "h")):
                    items.append(_item(f"v1.pilot.zone.{lab}.{k}", z[k], unit, f"v1 zone {lab} {k}"))
                items.append(_item(f"v1.pilot.zone.{lab}.area_acres", z["area_acres"], "acre", f"v1 zone {lab} area"))
    return items


def record_phase3(registry: Registry | None = None, run_id: str | None = None) -> int:
    items = phase3_items()
    return len((registry or Registry()).record_many(items, run_id=run_id or "v1-backfill-phase3"))


def record_phase4(registry: Registry | None = None, run_id: str | None = None) -> int:
    items = phase4_items()
    return len((registry or Registry()).record_many(items, run_id=run_id or "v1-backfill-phase4"))
