"""Snapshot v2 (``evenfield.snapshot/2``): the document behind the v2 command centre (v2, WP7).

:func:`build_snapshot_v2` assembles it from:
* the v1 snapshot, for the field record, boundary, imagery, basemap, radar state and patch polygons;
* the WP3-WP6 outputs: ``data/v2/pilot/pilot_week.json`` and ``pilot_patches.npz``, the season series, patches and
  totals, and the irrigation units and killas;
* the results registry. Every displayed result is a :class:`~evenfield.api.schemas.KeyedValue` with its registry key,
  and ``tests/test_v2_snapshot.py`` checks each value against the registry.

The demo exporter (``scripts/export_snapshot_v2.py``) writes the document and its companion files into
``frontend/public/demo``. The API serves the same document from ``GET /v1/fields/{id}/snapshot?schema=2``, with
file references pointing at API routes.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from evenfield.api.schemas import SnapshotV2
from evenfield.core.config import PROJECT_ROOT
from evenfield.decision.actions import merge_actions
from evenfield.decision.season_summary import ACRE_M2, with_depth
from evenfield.engine.advisory import WEEKDAY_EN, WEEKDAY_UR, advisory_ssml_v2, advisory_text_v2
from evenfield.registry import Assumptions, Registry
from evenfield.registry.store import git_sha
from evenfield.uq.names import PROBABILITY_NAMES

PILOT = PROJECT_ROOT / "data" / "v2" / "pilot"
SEASON = PROJECT_ROOT / "data" / "v2" / "season"
AOI = PROJECT_ROOT / "configs" / "aoi"
VARIANTS = ("diesel", "grid", "solar", "diesel_with_canal", "grid_with_canal", "solar_with_canal")
PLAN_METRICS = {
    "pump_hours": "h",
    "fuel_l": "L",
    "energy_kwh": "kWh",
    "energy_cost_pkr": "PKR",
    "co2_kg": "kg",
    "water_applied_m3": "m3",
    "water_stored_m3": "m3",
    "water_lost_m3": "m3",
    "wheat_loss_maunds_per_acre": "maund/acre",
    "wheat_loss_pkr_per_acre": "PKR/acre",
    "stress_days": "d",
    "all_units_served": "",
    "end_depletion_mm": "mm",
}
SEASON_METRICS = (
    "water_m3",
    "pump_hours",
    "fuel_l",
    "energy_kwh",
    "energy_cost_pkr",
    "co2_kg",
    "wheat_loss_maunds_per_acre",
    "stress_days",
    "days_all_units_served",
    "irrigation_events",
)
# EvenField (B5) against usual practice (B2) over the season replay: the value figures written by season_outputs.py
SEASON_VALUE = (
    "water_m3",
    "water_pct",
    "diesel_l",
    "energy_pkr",
    "co2_kg",
    "wheat_maunds_per_acre",
    "wheat_pkr_per_acre",
    "stress_days_avoided",
    "rupees_per_acre",
)
VS_METRICS = ("rupees_per_acre", "water_m3", "wheat_maunds_per_acre", "energy_pkr", "stress_days_avoided")
KPI_DEFS = [
    (
        "water_saved",
        "season.b5_vs_b2.water_m3",
        "season.b5_vs_b2.water_pct",
        "water_saved_m3",
        {"en": "Water saved", "ur": "پانی کی بچت"},
        {
            "en": "Pumped plus canal water under usual practice (B2) minus EvenField (B5), same well and weather, whole Rabi "
            "2025-26 replay.",
            "ur": "پورے ربیع 2025-26 میں عام طریقے (B2) اور ایون فیلڈ (B5) کے پانی کا فرق، ایک ہی ٹیوب ویل اور موسم کے ساتھ۔",
        },
    ),
    (
        "diesel_saved",
        "season.b5_vs_b2.diesel_l",
        "season.b5_vs_b2.energy_pkr",
        "diesel_saved_l",
        {"en": "Diesel saved", "ur": "ڈیزل کی بچت"},
        {
            "en": "Pump hours saved times {diesel_l_per_h} L/h ({pump_engine_hp} hp engine), priced at the OGRA rate of "
            "Rs {diesel_price_pkr_per_l:,.0f}/L.",
            "ur": "بچائے گئے ٹیوب ویل گھنٹے ضرب {diesel_l_per_h} لیٹر فی گھنٹہ، اوگرا کے {diesel_price_pkr_per_l:,.0f} روپے فی لیٹر کے حساب سے۔",
        },
    ),
    (
        "co2_avoided",
        "season.b5_vs_b2.co2_kg",
        None,
        "co2_avoided_kg",
        {"en": "CO₂ avoided", "ur": "کاربن کا کم اخراج"},
        {
            "en": "Diesel saved times {diesel_kg_co2_per_l} kg CO₂ per litre (IPCC 2006).",
            "ur": "بچایا گیا ڈیزل ضرب {diesel_kg_co2_per_l} کلو گرام فی لیٹر۔",
        },
    ),
    (
        "wheat_protected",
        "season.b5_vs_b2.wheat_maunds_per_acre",
        "season.b5_vs_b2.wheat_pkr_per_acre",
        "wheat_protected_maunds_per_acre",
        {"en": "Wheat protected", "ur": "گندم کا تحفظ"},
        {
            "en": "Yield loss avoided: FAO-33 Ky {ky_wheat_seasonal} times the crop's ET deficit over seasonal ET (from "
            "emergence), times {expected_yield_maunds_per_acre} maunds/acre (Faisalabad average), priced at "
            "Rs {wheat_price_pkr_per_maund:,.0f} per maund.",
            "ur": "پیداوار کا بچایا گیا نقصان: FAO-33 کے مطابق، فیصل آباد کی اوسط {expected_yield_maunds_per_acre} من "
            "فی ایکڑ اور {wheat_price_pkr_per_maund:,.0f} روپے فی من کے حساب سے۔",
        },
    ),
    (
        "stress_days_avoided",
        "season.b5_vs_b2.stress_days_avoided",
        None,
        "stress_days_avoided",
        {"en": "Stress-days avoided", "ur": "کمی کے دنوں میں کمی"},
        {
            "en": "Days the whole field would spend above the stress line (RAW), usual practice minus EvenField.",
            "ur": "دنوں کی وہ تعداد جن میں پورا کھیت دباؤ کی حد سے اوپر رہتا، عام طریقے اور ایون فیلڈ کا فرق۔",
        },
    ),
    (
        "served_share",
        "season.b5_vs_b2.days_all_units_served_b5",
        "season.b5_vs_b2.days_all_units_served_b2",
        "served_share_b5",
        {"en": "Days with no unit stressed", "ur": "دن جب کسی حصے میں کمی نہیں"},
        {
            "en": "Share of days on which no irrigation unit's average depletion was above its stress line (EvenField; the "
            "second figure is usual practice).",
            "ur": "دنوں کا وہ حصہ جن میں کسی حصے کی اوسط کمی دباؤ کی حد سے اوپر نہیں تھی۔",
        },
    ),
]
SCENARIO_LABELS = {
    "S04": {"en": "No Sentinel-2 in December and January", "ur": "دسمبر اور جنوری میں سینٹینل-2 کی تصاویر نہیں"},
    "S08": {"en": "Grid supply 8 hours a day all season", "ur": "پورے موسم میں روزانہ 8 گھنٹے بجلی"},
    "S10": {"en": "Diesel price up 25 %", "ur": "ڈیزل کی قیمت میں 25 فیصد اضافہ"},
    "S11": {"en": "A weekly canal turn of 1.5 hours", "ur": "ہفتہ وار ڈیڑھ گھنٹے کی نہری باری"},
    "S12": {"en": "A weekly canal turn of 12 hours", "ur": "ہفتہ وار 12 گھنٹے کی نہری باری"},
}
SENS_LABELS = {
    "pump_discharge_lps": {"en": "Pump discharge (L/s)", "ur": "ٹیوب ویل کا پانی (لیٹر فی سیکنڈ)"},
    "application_efficiency": {"en": "Storage efficiency", "ur": "پانی ذخیرہ ہونے کی کارکردگی"},
    "within_unit_correlation": {"en": "Within-unit correlation", "ur": "حصے کے اندر باہمی تعلق"},
    "expected_yield_maunds_per_acre": {"en": "Expected yield (maunds/acre)", "ur": "متوقع پیداوار (من فی ایکڑ)"},
    "canal_turn_hours": {"en": "Canal turn (hours a week)", "ur": "نہری باری (گھنٹے فی ہفتہ)"},
    "groundwater_price_pkr_per_m3": {
        "en": "Groundwater price (Rs/m³)",
        "ur": "زیر زمین پانی کی قیمت (روپے فی مکعب میٹر)",
    },
}


class Keys:
    """Look up registry entries as KeyedValue dicts."""

    def __init__(self, reg: Registry | None = None) -> None:
        self.latest = (reg or Registry()).latest()

    def __call__(self, key: str) -> dict[str, Any]:
        e = self.latest[key]
        return {"value": e.value, "registry_key": key, "unit": e.unit, "interval": e.interval}

    def has(self, key: str) -> bool:
        return key in self.latest

    def maybe(self, key: str) -> dict[str, Any] | None:
        return self(key) if self.has(key) else None


def model_section(k: Keys) -> dict[str, Any]:
    """The model's accuracy and the joint-probability evidence, from the shared registry (the same for every farm)."""
    return {
        "name": "ST-FusionNet ensemble (4 fold models, physics-informed)",
        "parameters": k("v1.model.parameters"),
        "coverage": {t: k(f"v1.coverage.{t}") for t in ("ssm", "ndmi", "dr")},
        "coverage_by_district": {
            t: {d: k(f"v1.coverage_by_district.{t}.{d}") for d in ("Hafizabad", "Sanghar")}
            for t in ("ssm", "ndmi", "dr")
        },
        "reliability": {
            t: {"nominal": k(f"v1.reliability.{t}.nominal"), "empirical": k(f"v1.reliability.{t}.empirical")}
            for t in ("ssm", "ndmi", "dr")
        },
        # by-lead skill under keys that name their reference (docs/farms/DECISIONS.md, M06)
        "by_lead": {
            t: {
                "skill_vs_persistence": k(f"v1.by_lead.{t}.skill_vs_persistence"),
                **({"skill_vs_fao56": k("v1.by_lead.dr.skill_vs_fao56")} if t == "dr" else {}),
                "coverage90": k(f"v1.by_lead.{t}.coverage90"),
            }
            for t in ("ssm", "ndmi", "dr")
        },
        "ssm_skill": k("v1.ensemble.ssm.skill_vs_persistence"),
        "dr_skill_vs_fao56": k("v1.ensemble.dr.skill_vs_fao56"),
        "holdout_time": {
            m: k(f"v1.holdout_time.{m}") for m in ("ssm_skill", "ndmi_skill", "dr_skill_vs_fao56", "ssm_cov90")
        },
        "ablation": {
            var: {
                m: k(f"v1.ablation.{var}.{m}")
                for m in (
                    "ssm_skill",
                    "ndmi_skill",
                    "dr_skill_vs_fao56",
                    "dr_rmse",
                    "ssm_cov90",
                    "ndmi_cov90",
                    "dr_cov90",
                )
                if k.has(f"v1.ablation.{var}.{m}")
            }
            for var in ("optical", "optical_sar", "fusion_data", "pi_fusion", "pi_fusion_clay", "pi_fusion_noforecast")
        },
        "wcm": {"A": k("v1.wcm.A"), "B": k("v1.wcm.B")},
        "test_districts": ["Hafizabad", "Sanghar"],
        "coupling": {
            sc: {c: k(f"uq.heldout.{sc}.{c}") for c in ("ecc", "independent", "comonotone")} for sc in ("es", "vs")
        },
        "rho": {"unit": k("uq.rho_unit"), "farm": k("uq.rho_farm")},
    }


def derived_section(k: Keys) -> dict[str, Any]:
    """Every ``derived.*`` registry entry (recorded by scripts/export_snapshot_v2.py), nested by its dotted path."""
    out: dict[str, Any] = {}
    for key in sorted(x for x in k.latest if x.startswith("derived.")):
        node = out
        *path, leaf = key.split(".")[1:]
        for part in path:
            node = node.setdefault(part, {})
        node[leaf] = k(key)
    return out


def _day_label(iso: str, lang: str) -> str:
    d = pd.Timestamp(iso)
    return f"{WEEKDAY_UR[d.weekday()]} {d.day}" if lang == "ur" else f"{WEEKDAY_EN[d.weekday()][:3]} {d.day}"


def build_plans(
    pw: dict, k: Keys, field_name: str, issued: str, units: list[str], wb: dict, probs: dict, prefix: str = "pilot"
) -> tuple[dict, dict]:
    """The B5 plans and the usual-practice (B2) plans per supply variant; ``prefix`` is the registry prefix of the
    week (``pilot`` for the pilot week, ``week.<t0>`` in a farm's registry)."""
    plans, usual = {}, {}
    lead3 = (pd.Timestamp(pw["t0"]) + pd.Timedelta(days=3)).date().isoformat()
    for vn in VARIANTS:
        v = pw["variants"].get(vn)
        if v is None:
            continue
        for policy, store in (("B5", plans), ("B2", usual)):
            p = v["policies"][policy]
            exp = p["expected"]
            acts_raw = p["actions"]
            acts = merge_actions(acts_raw)  # one step per run of a unit and source, for the plan card and advisory
            canal = [a for a in acts if a["source"] == "canal"]
            nxt = (
                (pd.Timestamp(canal[0]["start"][:16]) + pd.Timedelta(days=7)).strftime("%Y-%m-%dT%H:%M+05:00")
                if canal
                else None
            )
            label = policy if vn == "diesel" else f"{vn}.{policy}"
            # chance that the unit's average crosses its stress line at some point this week, following the plan
            stress = {
                u: (1.0 - probs[f"{prefix}.prob.{label}.days_until_first_stress.{u}"][-1])
                if f"{prefix}.prob.{label}.days_until_first_stress.{u}" in probs
                else None
                for u in units
            }
            gross = wb.get(f"{vn}__{policy}", {}).get("gross_mm", [[0.0] * 8 for _ in units])
            store[vn] = {
                "variant": vn,
                "policy": policy,
                "energy": v["supply"]["energy"],
                "canal": bool(v["supply"]["canal"]),
                "field_name": field_name,
                "issued": issued,
                "status": p["solver"]["status"],
                "chosen": (v.get("b5_chosen") or min(v["b5_candidates_pkr"], key=v["b5_candidates_pkr"].get))
                if policy == "B5" and v.get("b5_candidates_pkr")
                else None,
                "solver_seconds": p["solver"]["seconds"],
                "actions": acts,
                "totals": {
                    m: k(f"{prefix}.{vn}.{policy}.{m}") for m in PLAN_METRICS if k.has(f"{prefix}.{vn}.{policy}.{m}")
                },
                "served_before_stress": dict(zip(units, exp["served_before_stress"], strict=True)),
                "unit_gross_mm": dict(zip(units, gross, strict=True)),
                "water_by_day_m3": [round(sum(a["volume_m3"] for a in acts_raw if a["day"] == d), 1) for d in range(8)],
                "next_canal_turn": nxt,
                "usual": {
                    "pump_hours": v["policies"]["B2"]["expected"]["pump_hours"],
                    "energy_cost_pkr": v["policies"]["B2"]["expected"]["energy_cost_pkr"],
                },
                "stress_by_unit": {u: float(x) for u, x in stress.items() if x is not None},
                "stress_day_label": {"en": _day_label(lead3, "en"), "ur": _day_label(lead3, "ur")},
            }
    return plans, usual


def build_snapshot_v2(v1: dict[str, Any], base: str = "demo/", reg: Registry | None = None) -> tuple[dict, dict]:
    """(snapshot dict, companion files {published name: content}) from the v1 snapshot and the v2 outputs."""
    k = Keys(reg)
    a = Assumptions()
    pw = json.loads((PILOT / "pilot_week.json").read_text(encoding="utf-8"))
    pz = np.load(PILOT / "pilot_patches.npz")
    units_gj = json.loads((AOI / f"pilot_units_k{int(a['irrigation_units_k'])}.geojson").read_text(encoding="utf-8"))
    killas_gj = json.loads((AOI / "pilot_killas.geojson").read_text(encoding="utf-8"))
    wz = np.load(PILOT / "patch_killa_weights.npz")
    unit_ids = [f["properties"]["unit_id"] for f in units_gj["features"]]
    f = v1["field"]
    issued = pw["issued"]
    t0 = pw["t0"]
    lead_dates = [(pd.Timestamp(t0) + pd.Timedelta(days=i)).date().isoformat() for i in range(1, 8)]
    plan_days = [(pd.Timestamp(t0) + pd.Timedelta(days=i)).date().isoformat() for i in range(0, 8)]

    # patches: v1 polygons, v2 units, killas and per-plan forecasts
    rc = pz["rc"]
    unit_of = pz["unit_of_patch"]
    raw = np.asarray(pw["raw_mm_patch"])  # (7, P) median stress line by lead
    killa_lab = {kf["properties"]["killa_id"]: kf["properties"]["label"] for kf in killas_gj["features"]}
    major = [killa_lab[str(wz["killa_ids"][int(np.argmax(w))])] for w in wz["weights"]]
    v1p = {p["id"]: p for p in v1["patches"]}
    plan_keys = [x.replace("__median_dr", "") for x in pz.files if x.endswith("__median_dr")]
    patches = []
    for i, (r, c) in enumerate(rc):
        pid = f"{int(r)}-{int(c)}"
        base_p = v1p[pid]
        dr = {pk.replace("__", ":"): np.round(pz[f"{pk}__median_dr"][:, i], 1).tolist() for pk in plan_keys}
        pp = {pk.replace("__", ":"): np.round(pz[f"{pk}__patch_p"][:, i], 3).tolist() for pk in plan_keys}
        patches.append(
            {
                "id": pid,
                "poly": base_p["poly"],
                "unit_id": unit_ids[int(unit_of[i])],
                "killa": major[i],
                "taw": base_p["taw"],
                "raw": np.round(raw[:, i], 1).tolist(),
                "dr0": base_p["dr0"],
                "dr0_over_raw": round(float(base_p["dr0"]) / max(float(raw[0, i]), 1e-6), 3),
                "dr_mm": dr,
                "dr_over_raw": {
                    pk: np.round(np.array(v) / np.maximum(raw[:, i], 1e-6), 3).tolist() for pk, v in dr.items()
                },
                "p_stress": pp,
            }
        )

    probs = [x for x in pw["probabilities"]]
    prob_values = {x["registry_key"]: x["value"] for x in probs}
    for x in probs:  # every probability carries its registry value
        x["value"] = k(x["registry_key"])["value"]
    plans, usual = build_plans(pw, k, f["name"], issued, unit_ids, pw.get("water_balance", {}), prob_values)

    week_value = {
        "policy": "B5",
        "baseline": "B2",
        "variant": "diesel",
        "metrics": {
            m: {"B5": k(f"pilot.diesel.B5.{m}"), "B2": k(f"pilot.diesel.B2.{m}")}
            for m in (
                "water_applied_m3",
                "water_stored_m3",
                "water_lost_m3",
                "wheat_loss_maunds_per_acre",
                "stress_days",
                "pump_hours",
                "energy_cost_pkr",
                "co2_kg",
            )
        },
        "wheat_protected_maunds_per_acre": k("pilot.b5_vs_b2.wheat_maunds_per_acre"),
        "wheat_protected_pkr_per_acre": k("pilot.b5_vs_b2.wheat_pkr_per_acre"),
        "stress_days_avoided": k("pilot.b5_vs_b2.stress_days_avoided"),
        "water_saved_m3": k("pilot.b5_vs_b2.water_m3"),
        "cost_by_well": {
            vn: {"B5": k(f"pilot.{vn}.B5.energy_cost_pkr"), "B2": k(f"pilot.{vn}.B2.energy_cost_pkr")}
            for vn in ("diesel", "grid", "solar")
        },
        "realised": {
            m: {
                "B5": k(f"pilot.diesel.B5.realised.{m}"),
                "B2": k(f"pilot.diesel.B2.realised.{m}"),
                "oracle": k(f"pilot.diesel.oracle.realised.{m}"),
            }
            for m in ("wheat_loss_maunds_per_acre", "water_applied_m3")
        },
    }
    policy_table = {
        p: {
            m: k(f"pilot.diesel.{p}.{m}")
            for m in ("wheat_loss_maunds_per_acre", "water_applied_m3", "energy_cost_pkr", "stress_days", "pump_hours")
        }
        for p in ("B0", "B1", "B2", "B3", "B4", "B5", "oracle")
    }
    lvf = pw.get("light_vs_full", {})
    light_vs_full = {
        "better": k("pilot.light_vs_full.better"),
        "urgency_order": lvf.get("urgency_order", []),
        **{
            nm: {
                m: k(f"pilot.{nm}.{m}")
                for m in ("wheat_loss_maunds_per_acre", "stress_days", "water_applied_m3", "energy_cost_pkr")
            }
            for nm in ("lighter_first", "full_refill")
        },
    }
    decision_value = {
        nm: k(f"pilot.{nm}")
        for nm in ("evpi_pkr", "vss_pkr", "vss_wheat_maunds_per_acre", "surrogate_gap_maunds_per_acre")
    }
    weather = pw.get("weather", {}) | {"p_rain_keys": [f"pilot.weather.p_rain_1mm.d{i}" for i in range(1, 8)]}

    # season, scenarios, sensitivity
    totals = json.loads((SEASON / "totals.json").read_text(encoding="utf-8"))
    policies = ["B0", "B1", "B2", "F", "B3", "B4", "B5", "oracle"]
    s_totals = {p: {m: k(f"season.{p}.{m}") for m in SEASON_METRICS if k.has(f"season.{p}.{m}")} for p in policies}
    with_depth(s_totals, float(f["area_acres"]) * ACRE_M2)  # each plan's water as a depth (mm), for the dashboard
    benefit = {}
    for name, key, _, _, _, _ in KPI_DEFS:
        b2key = {
            "water_saved": "season.B2.water_m3",
            "diesel_saved": "season.B2.fuel_l",
            "co2_avoided": "season.B2.co2_kg",
            "wheat_protected": "season.B2.wheat_loss_maunds_per_acre",
            "stress_days_avoided": "season.B2.stress_days",
        }.get(name)
        if name == "served_share":
            benefit[name] = k(key)["value"] - k("season.b5_vs_b2.days_all_units_served_b2")["value"]
        else:
            benefit[name] = k(key)["value"] / max(abs(k(b2key)["value"]), 1e-9)
    order = sorted(KPI_DEFS, key=lambda d: -benefit[d[0]])
    kpis = []
    fmtv = {
        n: a[n]
        for n in (
            "diesel_l_per_h",
            "pump_engine_hp",
            "diesel_price_pkr_per_l",
            "diesel_kg_co2_per_l",
            "ky_wheat_seasonal",
            "expected_yield_maunds_per_acre",
            "wheat_price_pkr_per_maund",
        )
    }
    for rank, (name, key, sec, cum, label, info) in enumerate(order, start=1):
        info = {lang: txt.format(**fmtv) for lang, txt in info.items()}
        kpis.append(
            {
                "name": name,
                "value": k(key),
                "secondary": k(sec) if sec else None,
                "cumulative_series": cum,
                "info": info,
                "label": label,
                "benefit_rank": rank,
            }
        )
    season = {
        "season": "Rabi 2025-26",
        "energy": "diesel",
        "policies": policies,
        "series_file": f"{base}season_series.json",
        "patches_file": f"{base}season_patches.json",
        "n_days": k("season.n_days"),
        "kpis": kpis,
        "totals": s_totals,
        "value": {m: k(f"season.b5_vs_b2.{m}") for m in SEASON_VALUE if k.has(f"season.b5_vs_b2.{m}")},
        "vs_policies": {
            p: {m: k(f"season.b5_vs_{p.lower()}.{m}") for m in VS_METRICS if k.has(f"season.b5_vs_{p.lower()}.{m}")}
            for p in ("F", "B1", "B3", "B4", "oracle")
            if k.has(f"season.b5_vs_{p.lower()}.rupees_per_acre")
        },
        "b5_chosen": {x.split(".")[-1]: k(x) for x in k.latest if x.startswith("season.b5_chosen.")},
    }
    scenarios = []
    for sid in SCENARIO_LABELS:
        prefix = f"scenario.{sid}"
        keys = sorted(x for x in k.latest if x.startswith(prefix + "."))
        if keys:
            scenarios.append(
                {
                    "id": sid,
                    "label_key": prefix,
                    "label": SCENARIO_LABELS[sid],
                    "metrics": {x[len(prefix) + 1 :]: k(x) for x in keys},
                    "registry_prefix": prefix,
                }
            )
    sensitivity = []
    for name, sens in totals.get("sensitivity", {}).items():
        if name == "base" or "low" not in sens or "high" not in sens:
            continue
        sensitivity.append(
            {
                "assumption": name,
                "label": SENS_LABELS.get(name, {"en": name, "ur": name}),
                "metric": "season.b5_vs_b2.rupees_per_acre",
                "base": k("sensitivity.base.rupees_per_acre"),
                "low": k(f"sensitivity.{name}.low.rupees_per_acre"),
                "high": k(f"sensitivity.{name}.high.rupees_per_acre"),
                "low_value": k(f"sensitivity.{name}.low.setting")["value"],  # the settings the runs used
                "high_value": k(f"sensitivity.{name}.high.setting")["value"],
                "unit": "PKR/acre",
            }
        )

    model = model_section(k)
    advisory = {lang: advisory_text_v2(plans["diesel"], lang) for lang in ("en", "ur")}
    ssml = {lang: advisory_ssml_v2(plans["diesel"], lang) for lang in ("en", "ur")}
    lon, lat = f["center"]
    snap = {
        "schema": "evenfield.snapshot/2",
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": git_sha(),
        "farm": {
            "id": f["id"],
            "name": f["name"],
            "district": f["district"],
            "crop": f["crop"],
            "acres": f["area_acres"],
            "issued": issued,
            "season": "Rabi 2025-26",
            "t0": t0,
            "center": [lon, lat],
            "boundary": f["boundary"],
            "lead_dates": lead_dates,
            "plan_days": plan_days,
        },
        "imagery": None if v1.get("imagery") is None else v1["imagery"] | {"url": f"{base}truecolor.png"},
        "basemap": v1["basemap"],
        "attribution": v1["attribution"],
        "units": [
            {
                "id": u["properties"]["unit_id"],
                "killas": u["properties"]["killas"],
                "killa_labels": u["properties"]["killa_labels"],
                "acres": u["properties"]["acres"],
                "head_rank": u["properties"]["head_rank"],
                "zone_shares": u["properties"]["zone_shares"],
                "color_index": i,
            }
            for i, u in enumerate(units_gj["features"])
        ],
        "units_file": f"{base}units.geojson",
        "killas_file": f"{base}killas.geojson",
        "patches": patches,
        "probabilities": probs,
        "probability_names": {n: dict(v) for n, v in PROBABILITY_NAMES.items()},
        "plans": plans,
        "plans_usual": usual,
        "week_value": week_value,
        "policy_table": policy_table,
        "light_vs_full": light_vs_full,
        "decision_value": decision_value,
        "weather": weather,
        "water_balance": pw.get("water_balance", {}),
        "season": season,
        "scenarios": scenarios,
        "sensitivity": sensitivity,
        "derived": derived_section(k),
        "model": model,
        "sar": v1.get("sar", {}),
        "advisory": advisory,
        "ssml": ssml,
        "cards": {"en": f"{base}card_v2_en.png", "ur": f"{base}card_v2_ur.png"},
        "assumptions_file": f"{base}assumptions.json",
    }
    SnapshotV2.model_validate(snap)
    files = {
        "units.geojson": units_gj,
        "killas.geojson": killas_gj,
        "season_series.json": json.loads((SEASON / "series.json").read_text(encoding="utf-8")),
        "season_patches.json": json.loads((SEASON / "patches.json").read_text(encoding="utf-8"))
        | {"patch_ids": [p["id"] for p in patches]},
        "assumptions.json": [
            {
                "name": n,
                "value": x.value,
                "range": x.range,
                "rationale": x.rationale,
                "source": x.source,
                "sensitivity": x.sensitivity,
            }
            for n, x in a.items_.items()
        ],
    }
    return snap, files


__all__ = ["Keys", "Path", "build_snapshot_v2"]
