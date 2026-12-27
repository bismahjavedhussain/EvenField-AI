"""Demonstration farms on fields the government's crop survey visited (docs/farms/DECISIONS.md, M28).

Every other demonstration farm sits on a boundary the project chose: a rectangle on the crop inside a data site
(``evenfield.farms.demo``), or holdings of field outlines predicted by Fields of The World (``evenfield.farms.fields``).
These ten start from a field that surveyors stood in. The Ground Truthing Survey of Crop Type in Pakistan (Rabi
2022-23 and Kharif 2023), run for the Ministry of National Food Security and Research and the provincial Crop
Reporting Services and published by the Asian Development Bank under CC BY 4.0, recorded the crop at 136,822 GPS
points. None falls inside the 30 data sites. The farms were placed once, by a scratch tool kept outside the
repository, the way the earlier outline extraction was (M26). For each of the ten districts:
  1. points of the crop the survey found there, in random order;
  2. the fields in a 1.4 km box around a point, mapped with the Fields of The World model (prue-ccby-b7, CC BY 4.0)
     from two Sentinel-2 scenes of 2025, since the published outline map has almost no fields there;
  3. the outline holding the point, or the nearest within 20 m (surveyors stand on a ridge or a path);
  4. every outline's median NDVI through the replay season, from Sentinel-2 L2A, tested with the project's own crop
     rule (``crops.crop_like``), so the surveyed field must still grow the surveyed crop in 2025;
  5. a holding grown from the surveyed outline through adjacent outlines that pass the same test, nearest first, to
     4-15 acres (at least 3), closed over the 12 m gaps between them into one polygon.
``configs/farms/survey_fields.geojson`` keeps each farm's polygon, its outlines, the survey point and the facts.

What is real: the survey's record that the field grew the crop (in 2023), the field outlines (a model's prediction
from real images, not land records), and every satellite, weather and soil input. What is simulated: the well and its
management, as on every demonstration farm, and every page says so. Usage: ``python -m evenfield.farms demo --survey``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from evenfield.core.config import PROJECT_ROOT
from evenfield.farms.catalogue import DEMO_FARMS

SURVEY_FIELDS = PROJECT_ROOT / "configs" / "farms" / "survey_fields.geojson"
SURVEY_SOURCE = (
    "Ground Truthing Survey Data of Crop Type in Pakistan (Rabi 2022-Kharif 2023), Asian Development Bank, "
    "CC BY 4.0, doi:10.5281/zenodo.11047562"
)
OUTLINE_SOURCE = "Fields of The World model prue-ccby-b7 (CC BY 4.0), run on Sentinel-2 of 2025"


@dataclass(frozen=True)
class SurveySpec:
    """One surveyed-field farm: its name and district. Its crop is the one the survey recorded on its field."""

    id: str
    name: str
    name_ur: str
    district: str
    district_ur: str
    province: str
    energy: str = "diesel"


def _spec(slug: str, district: str, district_ur: str, province: str) -> SurveySpec:
    return SurveySpec(
        f"{slug}-survey-demo",
        f"{district} surveyed-field demonstration farm",
        f"{district_ur} سروے شدہ کھیت نمائشی فارم",
        district,
        district_ur,
        province,
    )


# one farm per district; the crops looked for (M28): wheat in Faisalabad and Qambar Shahdadkot, cotton in Vihari,
# Bahawalnagar and Sanghar, rice in Hafizabad, Sheikhupura and Sargodha, maize in Okara and Sahiwal
SPECS: tuple[SurveySpec, ...] = (
    _spec("faisalabad", "Faisalabad", "فیصل آباد", "Punjab"),
    _spec("qambar-shahdadkot", "Qambar Shahdadkot", "قمبر شہدادکوٹ", "Sindh"),
    _spec("vihari", "Vihari", "وہاڑی", "Punjab"),
    _spec("bahawalnagar", "Bahawalnagar", "بہاولنگر", "Punjab"),
    _spec("sanghar", "Sanghar", "سانگھڑ", "Sindh"),
    _spec("hafizabad", "Hafizabad", "حافظ آباد", "Punjab"),
    _spec("sheikhupura", "Sheikhupura", "شیخوپورہ", "Punjab"),
    _spec("sargodha", "Sargodha", "سرگودھا", "Punjab"),
    _spec("okara", "Okara", "اوکاڑہ", "Punjab"),
    _spec("sahiwal", "Sahiwal", "ساہیوال", "Punjab"),
)
# the survey's crop names, as the project's crop ids
CROP_OF = {"Wheat": "wheat", "Cotton": "cotton", "Rice": "rice", "Maize (Corn)": "maize"}


def surveyed_farms(path=SURVEY_FIELDS) -> dict[str, dict[str, Any]]:
    """The placed farms in the survey file, by farm id: its polygon and properties (role "farm")."""
    if not path.exists():
        return {}
    fc = json.loads(path.read_text(encoding="utf-8"))
    return {f["properties"]["farm_id"]: f for f in fc["features"] if f["properties"].get("role") == "farm"}


def feature(spec: SurveySpec, placed: dict[str, Any]) -> dict[str, Any]:
    """The demonstration farm's GeoJSON feature (configs/farms/demo_farms.geojson)."""
    p = placed["properties"]
    s = p["survey"]
    return {
        "type": "Feature",
        "geometry": placed["geometry"],
        "properties": {
            "id": spec.id,
            "name": spec.name,
            "name_ur": spec.name_ur,
            "district": spec.district,
            "district_ur": spec.district_ur,
            "province": spec.province,
            "crop": CROP_OF[s["crop"]],
            "profile": {"energy": spec.energy, "water": "well"},
            "created": datetime.now(UTC).date().isoformat(),
            "outline": {"source": OUTLINE_SOURCE, "ftw_ids": p["fields"], "acres": p["acres"]},
            "survey": s,
            "note": (
                f"Simulated farm on a field the Crop Reporting Service surveyed ({CROP_OF[s['crop']]}, {s['season']}; "
                f"{SURVEY_SOURCE}), grown through the neighbouring fields of the same crop, with outlines from the "
                f"{OUTLINE_SOURCE}; its well and management are simulated."
            ),
        },
    }


def main() -> int:
    """Merge the surveyed-field farms into the config: every other farm is kept, and a farm placed where it already was
    keeps the date it was first placed."""
    placed = surveyed_farms()
    old = json.loads(DEMO_FARMS.read_text(encoding="utf-8"))["features"] if DEMO_FARMS.exists() else []
    ids = {s.id for s in SPECS}
    keep = [f for f in old if f["properties"]["id"] not in ids]
    before = {f["properties"]["id"]: f for f in old}
    feats = []
    for spec in SPECS:
        if spec.id not in placed:
            print(f"{spec.id:34s} not placed (no surveyed field passed in {spec.district})")
            continue
        f = feature(spec, placed[spec.id])
        prev = before.get(spec.id)
        if prev is not None and prev["geometry"] == f["geometry"]:
            f["properties"]["created"] = prev["properties"].get("created", f["properties"]["created"])
        feats.append(f)
        s = f["properties"]["survey"]
        print(f"{spec.id:34s} {f['properties']['outline']['acres']:5.1f} acres, surveyed {s['crop']} ({s['season']})")
    DEMO_FARMS.write_text(
        json.dumps({"type": "FeatureCollection", "features": keep + feats}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(f"{len(feats)} surveyed-field farms ({len(keep) + len(feats)} in all) -> {DEMO_FARMS}")
    return 0
