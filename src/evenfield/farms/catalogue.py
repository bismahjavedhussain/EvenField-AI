"""The farm catalogue: every farm the software can run the model on.

Each farm has a boundary (WGS84), a district, a data source and a profile (its well and canal turn, as overrides of
``configs/assumptions.yaml``). The live catalogue is ``data/farms/catalogue.json``. It is seeded with the pilot farm
and the demonstration farms of ``configs/farms/demo_farms.geojson`` (written by :mod:`evenfield.farms.demo`), and
the API adds farms a user draws or uploads.

Data sources:
* ``{"kind": "site", "site_id": "HAFI-01"}``: the farm lies inside a Phase 2 site, whose cube and tensors it reads;
* ``{"kind": "field", "field_id": "..."}``: a farm prepared through the v1 field pipeline (``data/phase4/fields``);
* ``{"kind": "pilot"}``: the pilot farm, whose v2 outputs live in ``data/v2`` and ``results/registry.jsonl``.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from shapely.geometry import shape

from evenfield.core.config import PROJECT_ROOT
from evenfield.core.projection import reproject

FARMS_DIR = PROJECT_ROOT / "data" / "farms"
RESULTS_DIR = PROJECT_ROOT / "results" / "farms"  # each farm's registry (evenfield.farms.context)
CATALOGUE = FARMS_DIR / "catalogue.json"
DEMO_FARMS = PROJECT_ROOT / "configs" / "farms" / "demo_farms.geojson"
SITES = PROJECT_ROOT / "configs" / "sites" / "phase2_sites.geojson"
PILOT_AOI = PROJECT_ROOT / "configs" / "aoi" / "punjab_pilot_farm.geojson"
ACRE_M2 = 4046.8564224
PILOT_ID = "jaranwala-pilot"


@dataclass
class Farm:
    id: str
    name: str
    district: str
    province: str
    boundary: dict[str, Any]  # GeoJSON geometry, WGS84
    source: dict[str, Any]
    kind: str = "user"  # pilot | demo | user
    profile: dict[str, Any] = field(default_factory=dict)  # assumption overrides (energy, pump, canal turn, ...)
    crop: str = "wheat"
    created: str = ""
    note: str = ""
    name_ur: str = ""
    district_ur: str = ""
    # a farm on a field the crop survey visited (evenfield.farms.surveyed): the survey's record of it
    survey: dict[str, Any] = field(default_factory=dict)

    @property
    def utm_epsg(self) -> int:
        lon = shape(self.boundary).centroid.x
        lat = shape(self.boundary).centroid.y
        return (32600 if lat >= 0 else 32700) + int((lon + 180) // 6) + 1

    @property
    def acres(self) -> float:
        return float(reproject(shape(self.boundary), 4326, self.utm_epsg).area / ACRE_M2)

    @property
    def center(self) -> tuple[float, float]:
        c = shape(self.boundary).centroid
        return float(c.x), float(c.y)

    def to_json(self) -> dict[str, Any]:
        return asdict(self) | {"acres": round(self.acres, 2), "center": list(self.center)}

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Farm:
        keys = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in keys})


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "farm"


def new_farm_id(name: str, boundary: dict[str, Any]) -> str:
    """A readable, stable id: the name's slug plus a short hash of the boundary."""
    h = hashlib.sha1(json.dumps(boundary, sort_keys=True).encode()).hexdigest()[:6]
    return f"{slug(name)}-{h}"


def sites() -> list[dict[str, Any]]:
    """The 30 Phase 2 sites (1.28 km chips) with their district, province, centre and UTM zone.

    ``utm_epsg`` is the zone of the site's own centre, the zone its cube was built in. The sites file records the zone
    of the district's centroid (``ingestion/site_sampler.py``), which differs for VIHA-02, west of 72° E: read as the
    district's zone, a farm drawn there landed about 580 km east (docs/crops/DECISIONS.md C09).
    """
    from evenfield.core.geometry import utm_epsg_for

    props = (f["properties"] for f in json.loads(SITES.read_text(encoding="utf-8"))["features"])
    return [p | {"utm_epsg": utm_epsg_for(p["lon"], p["lat"])} for p in props]


def pilot_farm() -> Farm:
    feat = json.loads(PILOT_AOI.read_text(encoding="utf-8"))["features"][0]
    return Farm(
        id=PILOT_ID,
        name="Jaranwala pilot farm",
        district="Faisalabad",
        province="Punjab",
        boundary=feat["geometry"],
        source={"kind": "pilot", "field_id": "jaranwala-pilot-farm-0618b68018"},
        kind="pilot",
        name_ur="جڑانوالہ پائلٹ فارم",
        district_ur="فیصل آباد",
        profile={"energy": "diesel"},
        note="The v2 pilot farm: hourly plans for 10 March 2026 with six supply options, the season replay with "
        "scenarios and sensitivity runs.",
    )


class Catalogue:
    """The live catalogue (``data/farms/catalogue.json``), seeded with the pilot and the demonstration farms."""

    def __init__(self, path: Path = CATALOGUE) -> None:
        self.path = Path(path)
        self.farms: dict[str, Farm] = {}
        if self.path.exists():
            for d in json.loads(self.path.read_text(encoding="utf-8"))["farms"]:
                f = Farm.from_json(d)
                self.farms[f.id] = f
        self._seed()

    def _seed(self) -> None:
        changed = False
        if PILOT_ID not in self.farms:
            self.farms[PILOT_ID] = pilot_farm()
            changed = True
        if DEMO_FARMS.exists():
            for feat in json.loads(DEMO_FARMS.read_text(encoding="utf-8"))["features"]:
                p = feat["properties"]
                cur = self.farms.get(p["id"])
                # a demonstration farm follows its config file: a moved boundary replaces the entry (and
                # FarmContext.ensure_fresh clears what was derived from the old one)
                crop = p.get("crop", "wheat")
                if cur is None or (
                    cur.kind == "demo"
                    and (cur.boundary != feat["geometry"] or cur.name != p["name"] or cur.crop != crop)
                ):
                    self.farms[p["id"]] = Farm(
                        id=p["id"],
                        name=p["name"],
                        district=p["district"],
                        province=p["province"],
                        boundary=feat["geometry"],
                        # a farm outside the 30 data sites has its own record, downloaded by the pipeline
                        # (evenfield.farms.fields: the KP, Balochistan and Potohar farms)
                        source=(
                            {"kind": "site", "site_id": p["site_id"]}
                            if p.get("site_id")
                            else {"kind": "field", "field_id": p["id"]}
                        ),
                        kind="demo",
                        profile=p.get("profile", {}),
                        crop=crop,
                        created=p.get("created", ""),
                        note=p.get("note", ""),
                        name_ur=p.get("name_ur", ""),
                        district_ur=p.get("district_ur", ""),
                        survey=p.get("survey", {}),
                    )
                    changed = True
                elif cur.kind == "demo" and (cur.survey != p.get("survey", {}) or cur.note != p.get("note", "")):
                    # the survey's record and the note are facts about the farm, not inputs: they change nothing derived
                    cur.survey = p.get("survey", {})
                    cur.note = p.get("note", "")
                    changed = True
        if changed:
            self.save()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"farms": [f.to_json() for f in self.farms.values()]}
        self.path.write_text(json.dumps(payload, indent=1), encoding="utf-8")

    def get(self, farm_id: str) -> Farm:
        if farm_id not in self.farms:
            raise KeyError(f"unknown farm {farm_id}")
        return self.farms[farm_id]

    def add(self, farm: Farm) -> Farm:
        farm.created = farm.created or datetime.now(UTC).isoformat(timespec="seconds")
        self.farms[farm.id] = farm
        self.save()
        return farm

    def remove(self, farm_id: str) -> Farm:
        """Take a farm added in live mode out of the catalogue, with its local data and results. The pilot and the
        demonstration farms stay: their results are part of the repository."""
        farm = self.get(farm_id)
        if farm.kind != "user":
            raise PermissionError(f"{farm.name} is a {farm.kind} farm; only farms added in live mode can be removed")
        del self.farms[farm_id]
        self.save()
        for folder in (FARMS_DIR / farm_id, RESULTS_DIR / farm_id):
            shutil.rmtree(folder, ignore_errors=True)
        return farm

    def list(self) -> list[Farm]:
        order = {"pilot": 0, "demo": 1, "user": 2}
        return sorted(self.farms.values(), key=lambda f: (order.get(f.kind, 3), f.province, f.district, f.name))


def site_for(boundary: dict[str, Any]) -> dict[str, Any] | None:
    """The Phase 2 site whose 32 x 32 patch grid fully contains the boundary (its patches need no download)."""
    geom = shape(boundary)
    for s in sites():
        epsg = int(s["utm_epsg"])
        g = reproject(geom, 4326, epsg)
        c = reproject(shape({"type": "Point", "coordinates": [s["lon"], s["lat"]]}), 4326, epsg)
        half = float(s["chip_m"]) / 2.0 - 40.0  # one patch of margin inside the chip
        minx, miny, maxx, maxy = g.bounds
        if c.x - half <= minx and maxx <= c.x + half and c.y - half <= miny and maxy <= c.y + half:
            return s
    return None
