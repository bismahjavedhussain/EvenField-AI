"""The dashboard document of one farm on one issue date (``evenfield.snapshot/2``), and its companion files.

The same document the pilot's ``snapshot_v2.build_snapshot_v2`` produces, assembled for a farm of the catalogue from:
* its week from the issue date (:mod:`evenfield.farms.week`) and its season replay (:mod:`evenfield.farms.season`);
* its units and killas, and its patches on the site grid (:mod:`evenfield.farms.context`);
* its registry (``results/farms/<id>/registry.jsonl``) merged with the shared registry, whose model-accuracy and
  joint-probability keys are the same for every farm.

Every displayed result is a KeyedValue carrying its registry key. Derived figures that depend on the date (the
week's units watered before they stress) are recorded under dated keys, ``week.<t0>.derived.*``. The pilot's
scenarios and assumption runs are not repeated per farm, so a farm's document has none.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from evenfield.api.derived import derived_items
from evenfield.api.schemas import SnapshotV2
from evenfield.api.snapshot_v2 import Keys, build_plans, derived_section, model_section
from evenfield.core.config import PROJECT_ROOT
from evenfield.decision.season_summary import with_depth
from evenfield.engine.advisory import advisory_ssml_v2, advisory_text_v2
from evenfield.farms.catalogue import sites
from evenfield.farms.context import FarmContext
from evenfield.models.channels import EPOCH
from evenfield.registry import Registry
from evenfield.registry.store import git_sha
from evenfield.uq.names import PROBABILITY_NAMES

POLICIES = ["B0", "B1", "B2", "F", "B3", "B4", "B5", "oracle"]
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
    "deep_percolation_mm",
)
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
    "days_all_units_served_b5",
    "days_all_units_served_b2",
)
VS_METRICS = ("rupees_per_acre", "water_m3", "wheat_maunds_per_acre", "energy_pkr", "stress_days_avoided")
ATTRIBUTION = "Contains modified Copernicus Sentinel data 2026. Weather: Open-Meteo.com (CC BY 4.0)."


SHARED = ("v1.", "uq.")  # the only namespaces a farm's document takes from the shared registry


class FarmKeys(Keys):
    """The farm's own registry plus the shared model-accuracy and joint-probability evidence (``v1.*``, ``uq.*``).
    Nothing else comes from the shared registry, so a key the farm lacks can never show the pilot's value."""

    def __init__(self, ctx: FarmContext) -> None:
        shared = {x: v for x, v in Registry().latest().items() if x.startswith(SHARED)}
        self.latest = {**shared, **ctx.registry().latest()}


def weeks(ctx: FarmContext) -> list[str]:
    """Issue dates with a finished week plan for the farm."""
    d = ctx.root / "weeks"
    return sorted(p.stem for p in d.glob("????-??-??.json")) if d.exists() else []


def season_ready(ctx: FarmContext) -> bool:
    return (ctx.root / "season" / "series.json").exists()


def _sar_date(ctx: FarmContext, t0: str) -> str | None:
    z = np.load(ctx.tensors)
    days = np.round(z["sar_t"]).astype(int) if "sar_t" in z else np.array([], dtype=int)
    days = days[days <= (pd.Timestamp(t0) - EPOCH).days]
    return str((EPOCH + pd.Timedelta(days=int(days.max()))).date()) if len(days) else None


def imagery(ctx: FarmContext, t0: str) -> tuple[bytes, dict[str, Any]] | None:
    """The last clear Sentinel-2 scene up to the issue date over the farm's site, as a PNG with WGS84 bounds."""
    from evenfield.api.snapshot import truecolor_png

    tc = truecolor_png(ctx.site_nc, t0, ctx.utm_epsg, PROJECT_ROOT / "data" / "cache")
    if tc is None:
        return None
    png, bounds, date = tc
    return png, {"bounds": bounds, "date": date, "attribution": "Contains modified Copernicus Sentinel data 2026"}


def outside_tested_districts(district: str) -> bool:
    """True for a farm outside the ten districts of the 30 data sites, where the model was trained, calibrated and
    tested (the KP, Balochistan and Potohar farms). Spellings differ ("Sheikhpura" in the sites, "Sheikhupura" in the
    farm names), so letters are compared without the vowels that vary."""

    def key(s: str) -> str:
        return "".join(c for c in s.lower() if c.isalpha() and c not in "aeiouy")

    return key(district) not in {key(s["district"]) for s in sites()}


def build_farm_snapshot(ctx: FarmContext, t0: str, base: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """(document, companion files) for the farm on issue date ``t0``; file references are relative to ``base``."""
    farm, a, ph = ctx.farm, ctx.assumptions(), ctx.phenology()
    week = json.loads((ctx.root / "weeks" / f"{t0}.json").read_text(encoding="utf-8"))
    pz = np.load(ctx.root / "weeks" / f"{t0}_patches.npz")
    units_gj = json.loads((ctx.root / "units.geojson").read_text(encoding="utf-8"))
    killas_gj = json.loads((ctx.root / "killas.geojson").read_text(encoding="utf-8"))
    wz = np.load(ctx.root / "patch_killa_weights.npz")
    unit_ids = [f["properties"]["unit_id"] for f in units_gj["features"]]
    prefix = f"week.{t0}"
    issued = week["issued"]
    lead_dates = [(pd.Timestamp(t0) + pd.Timedelta(days=i)).date().isoformat() for i in range(1, 8)]
    plan_days = [(pd.Timestamp(t0) + pd.Timedelta(days=i)).date().isoformat() for i in range(0, 8)]
    k = FarmKeys(ctx)

    # patches: geometry from the site grid, units and killas, the week's forecasts under each plan
    static = ctx.static
    rc, unit_of = pz["rc"], pz["unit_of_patch"]
    raw = np.asarray(week["raw_mm_patch"])  # (7, P)
    killa_lab = {f["properties"]["killa_id"]: f["properties"]["label"] for f in killas_gj["features"]}
    major = [killa_lab[str(wz["killa_ids"][int(np.argmax(w))])] for w in wz["weights"]]
    polys = ctx.patch_polygons_wgs84()
    plan_keys = [x.replace("__median_dr", "") for x in pz.files if x.endswith("__median_dr")]
    dr0, taw = week["dr0"], week["taw"]
    patches = []
    for i, (r, c) in enumerate(rc):
        dr = {pk.replace("__", ":"): np.round(pz[f"{pk}__median_dr"][:, i], 1).tolist() for pk in plan_keys}
        pp = {pk.replace("__", ":"): np.round(pz[f"{pk}__patch_p"][:, i], 3).tolist() for pk in plan_keys}
        patches.append(
            {
                "id": f"{int(r)}-{int(c)}",
                "poly": polys[i],
                "unit_id": unit_ids[int(unit_of[i])],
                "killa": major[i],
                "taw": round(float(taw[i]), 1),
                "raw": np.round(raw[:, i], 1).tolist(),
                "dr0": round(float(dr0[i]), 1),
                "dr0_over_raw": round(float(dr0[i]) / max(float(raw[0, i]), 1e-6), 3),
                "dr_mm": dr,
                "dr_over_raw": {
                    pk: np.round(np.array(v) / np.maximum(raw[:, i], 1e-6), 3).tolist() for pk, v in dr.items()
                },
                "p_stress": pp,
            }
        )
    assert len(patches) == static.n_patch

    probs = list(week["probabilities"])
    prob_values = {x["registry_key"]: x["value"] for x in probs}
    for x in probs:  # every probability carries its registry value
        x["value"] = k(x["registry_key"])["value"]
    plans, usual = build_plans(week, k, farm.name, issued, unit_ids, {}, prob_values, prefix=prefix)

    season = {
        "season": ctx.crop.season_name,
        "energy": ctx.energy,
        "policies": [p for p in POLICIES if k.has(f"season.{p}.water_m3")],  # rice has no B3 or F (C10)
        "series_file": f"{base}season_series.json",
        "patches_file": f"{base}season_patches.json",
        "n_days": k("season.n_days"),
        "kpis": [],
        "totals": {
            p: {m: k(f"season.{p}.{m}") for m in SEASON_METRICS if k.has(f"season.{p}.{m}")}
            for p in POLICIES
            if k.has(f"season.{p}.water_m3")
        },
        "value": {m: k(f"season.b5_vs_b2.{m}") for m in SEASON_VALUE if k.has(f"season.b5_vs_b2.{m}")},
        "vs_policies": {
            p: {m: k(f"season.b5_vs_{p.lower()}.{m}") for m in VS_METRICS if k.has(f"season.b5_vs_{p.lower()}.{m}")}
            for p in ("F", "B1", "B3", "B4", "oracle")
        },
        "b5_chosen": {x.split(".")[-1]: k(x) for x in k.latest if x.startswith("season.b5_chosen.")},
    }
    with_depth(season["totals"], float(static.patch_areas_m2().sum()))
    img = imagery(ctx, t0)
    lon, lat = farm.center
    snap: dict[str, Any] = {
        "schema": "evenfield.snapshot/2",
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": git_sha(),
        "farm": {
            "id": farm.id,
            "name": farm.name,
            "district": farm.district,
            "crop": ctx.crop.name.capitalize(),
            "acres": round(float(static.patch_areas_m2().sum() / 4046.8564224), 2),
            "issued": issued,
            "season": ctx.crop.season_name,
            "t0": t0,
            "center": [lon, lat],
            "boundary": {"type": "Feature", "geometry": farm.boundary, "properties": {}},
            "lead_dates": lead_dates,
            "plan_days": plan_days,
            "kind": farm.kind,
            "province": farm.province,
            "name_ur": farm.name_ur or None,
            "district_ur": farm.district_ur or None,
            "energy": ctx.energy,
            # a rain-fed (barani) farm has no well or canal: its plans show what a tube well would change
            "water": farm.profile.get("water", "well"),
            # outside the ten districts the model was trained and tested in: its accuracy there is unmeasured
            "outside": outside_tested_districts(farm.district),
            "note": farm.note or None,
            # a farm on a field the crop survey visited: what the survey recorded there, and when
            "survey": farm.survey or None,
            "phenology": {
                x: ph[x]
                for x in (
                    "sowing_date",
                    "emergence_date",
                    "peak_date",
                    "maturity_date",
                    "reliable",
                    "crop_share",
                    "crop_like",
                    "wheat_share",
                )
                if x in ph
            },
        },
        "imagery": None if img is None else img[1] | {"url": f"{base}truecolor.png"},
        "basemap": {"tiles": "", "attribution": ""},
        "attribution": ATTRIBUTION,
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
        "season": season,
        "scenarios": [],
        "sensitivity": [],
        "model": model_section(k),
        "sar": {"date": _sar_date(ctx, t0)},
        "advisory": {lang: advisory_text_v2(plans[ctx.energy], lang) for lang in ("en", "ur")},
        "ssml": {lang: advisory_ssml_v2(plans[ctx.energy], lang) for lang in ("en", "ur")},
        "cards": {},
        "assumptions_file": f"{base}assumptions.json",
    }
    series = json.loads((ctx.root / "season" / "series.json").read_text(encoding="utf-8"))
    # derived figures: the season's in the farm registry as they are, the week's under the issue date
    items = derived_items(snap, lat=k.latest, series=series, a=a, week_label=f"{farm.name}, week from {t0}")
    for it in items:
        if it["key"].startswith("derived.week."):
            it["key"] = f"{prefix}.derived.{it['key'][len('derived.week.') :]}"
    ctx.registry().record_many(items, run_id=f"farm-derived-{farm.id}-{t0}", config={"t0": t0})
    k = FarmKeys(ctx)
    derived = derived_section(_without_weeks(k))
    week_d: dict[str, Any] = {}
    for key in sorted(x for x in k.latest if x.startswith(f"{prefix}.derived.")):
        node = week_d
        *path, leaf = key[len(f"{prefix}.derived.") :].split(".")
        for part in path:
            node = node.setdefault(part, {})
        node[leaf] = k(key)
    derived["week"] = week_d
    snap["derived"] = derived
    SnapshotV2.model_validate(snap)
    crop_notes = ctx.crop.assumption_notes(farm.province)  # a crop's own value carries its own range and source
    files: dict[str, Any] = {
        "units.geojson": units_gj,
        "killas.geojson": killas_gj,
        "season_series.json": series,
        "season_patches.json": json.loads((ctx.root / "season" / "patches.json").read_text(encoding="utf-8"))
        | {"patch_ids": [p["id"] for p in patches]},
        "assumptions.json": [
            {
                "name": n,
                "value": a[n],
                "range": x.range,
                "rationale": x.rationale,
                "source": x.source,
                "sensitivity": None,
            }
            | crop_notes.get(n, {})
            for n, x in a.items_.items()
        ],
    }
    if img is not None:
        files["truecolor.png"] = img[0]
    return snap, files


class _without_weeks(Keys):
    """Keys minus the dated week keys, so the season-level derived section stays date-free."""

    def __init__(self, k: Keys) -> None:
        self.latest = {x: v for x, v in k.latest.items() if not x.startswith("week.")}


def write_static(ctx: FarmContext, out_root: Path, dates: list[str] | None = None, base_url: str = "farms") -> dict:
    """Write the farm's documents (one per issue date) and companion files under ``out_root/<farm id>/``."""
    dates = dates or weeks(ctx)
    out = out_root / ctx.farm.id
    out.mkdir(parents=True, exist_ok=True)
    base = f"{base_url}/{ctx.farm.id}/"
    written = []
    files: dict[str, Any] = {}
    for t0 in dates:
        snap, files = build_farm_snapshot(ctx, t0, base)
        (out / f"{t0}.json").write_text(
            json.dumps(snap, ensure_ascii=False, default=float, separators=(",", ":")), encoding="utf-8"
        )
        written.append(t0)
    for name, content in files.items():
        if isinstance(content, bytes):
            (out / name).write_bytes(content)
        else:
            (out / name).write_text(
                json.dumps(content, ensure_ascii=False, default=float, separators=(",", ":")), encoding="utf-8"
            )
    return {"farm": ctx.farm.id, "dates": written}
