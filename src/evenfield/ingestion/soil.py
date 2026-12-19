"""Soil hydraulic properties: SoilGrids texture -> USDA class -> FAO-56 Table 19 water characteristics.

* SoilGrids 2.0 (ISRIC, CC BY 4.0) REST API. Sand, silt and clay come in g/kg (mapped units; divide
  by 10 for %) for the 0-5, 5-15, 15-30, 30-60 and 60-100 cm layers. They are depth-weighted over
  the top 1 m root zone.
* USDA soil texture triangle classification (12 classes).
* FAO-56 Table 19: field capacity, wilting point, readily evaporable water (REW) and total
  evaporable water (TEW) per texture class. Midpoints of the tabulated ranges are used, and the
  ranges are kept for uncertainty.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

from evenfield.core.config import EvenFieldSettings, get_settings
from evenfield.core.logging import get_logger
from evenfield.physics.fao56_evapotranspiration import SoilHydraulics

log = get_logger(__name__)

SOILGRIDS_URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"
SOILGRIDS_DEPTHS = ("0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm")
DEPTH_THICKNESS_CM = {"0-5cm": 5, "5-15cm": 10, "15-30cm": 15, "30-60cm": 30, "60-100cm": 40}

# FAO-56 Table 19 ranges: (theta_FC low, high), (theta_WP low, high), (REW low, high mm), (TEW low, high mm for Ze = 0.10 m)
FAO56_TABLE19: dict[str, tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]] = {
    "sand": ((0.07, 0.17), (0.02, 0.07), (2, 7), (6, 12)),
    "loamy sand": ((0.11, 0.19), (0.03, 0.10), (4, 8), (9, 14)),
    "sandy loam": ((0.18, 0.28), (0.06, 0.16), (6, 10), (15, 20)),
    "loam": ((0.20, 0.30), (0.07, 0.17), (8, 10), (16, 22)),
    "silt loam": ((0.22, 0.36), (0.09, 0.21), (8, 11), (18, 25)),
    "silt": ((0.28, 0.36), (0.12, 0.22), (8, 11), (22, 26)),
    "silt clay loam": ((0.30, 0.37), (0.17, 0.24), (8, 11), (22, 27)),
    "silty clay": ((0.30, 0.42), (0.17, 0.29), (8, 12), (22, 28)),
    "clay": ((0.32, 0.40), (0.20, 0.24), (8, 12), (22, 29)),
}
# USDA classes without their own Table 19 row map to the closest hydraulic analogue.
USDA_TO_TABLE19 = {
    "sand": "sand",
    "loamy sand": "loamy sand",
    "sandy loam": "sandy loam",
    "loam": "loam",
    "silt loam": "silt loam",
    "silt": "silt",
    "silty clay loam": "silt clay loam",
    "silty clay": "silty clay",
    "clay": "clay",
    "sandy clay loam": "sandy loam",
    "clay loam": "silt clay loam",
    "sandy clay": "clay",
}


def usda_texture_class(sand: float, silt: float, clay: float) -> str:
    """USDA texture triangle (percentages summing to ~100)."""
    tot = sand + silt + clay
    sand, silt, clay = 100 * sand / tot, 100 * silt / tot, 100 * clay / tot
    if silt + 1.5 * clay < 15:
        return "sand"
    if silt + 1.5 * clay >= 15 and silt + 2 * clay < 30:
        return "loamy sand"
    if (7 <= clay < 20 and sand > 52 and silt + 2 * clay >= 30) or (clay < 7 and silt < 50 and silt + 2 * clay >= 30):
        return "sandy loam"
    if 7 <= clay < 27 and 28 <= silt < 50 and sand <= 52:
        return "loam"
    if (silt >= 50 and 12 <= clay < 27) or (50 <= silt < 80 and clay < 12):
        return "silt loam"
    if silt >= 80 and clay < 12:
        return "silt"
    if 20 <= clay < 35 and silt < 28 and sand > 45:
        return "sandy clay loam"
    if 27 <= clay < 40 and 20 < sand <= 45:
        return "clay loam"
    if 27 <= clay < 40 and sand <= 20:
        return "silty clay loam"
    if clay >= 35 and sand > 45:
        return "sandy clay"
    if clay >= 40 and silt >= 40:
        return "silty clay"
    return "clay"


@dataclass
class SoilProfile:
    lon: float
    lat: float
    sand_pct: float
    silt_pct: float
    clay_pct: float
    usda_class: str
    table19_class: str
    source: str

    def hydraulics(self) -> SoilHydraulics:
        fc, wp, rew, tew = FAO56_TABLE19[self.table19_class]
        mid = lambda r: (r[0] + r[1]) / 2.0  # noqa: E731
        return SoilHydraulics(self.usda_class, mid(fc), mid(wp), mid(rew), mid(tew))

    def to_dict(self) -> dict:
        d = asdict(self)
        h = self.hydraulics()
        d.update(theta_fc=h.theta_fc, theta_wp=h.theta_wp, rew_mm=h.rew_mm, tew_mm=h.tew_mm, taw_mm_per_m=h.taw_per_m)
        return d


DEFAULT_PROFILE_PCT = (35.0, 48.0, 17.0)  # loam, used only if SoilGrids is unreachable (flagged in provenance)


def soil_profile(lon: float, lat: float, settings: EvenFieldSettings | None = None) -> SoilProfile:
    """Depth-weighted (0-100 cm) SoilGrids texture at a point, cached on disk."""
    settings = settings or get_settings()
    cache = settings.cache_dir / "soil" / f"soilgrids_{lon:.4f}_{lat:.4f}.json"
    cache.parent.mkdir(parents=True, exist_ok=True)
    try:
        if cache.exists():
            payload = json.loads(cache.read_text(encoding="utf-8"))
        else:
            params = [("lon", round(lon, 5)), ("lat", round(lat, 5)), ("value", "mean")]
            params += [("property", p) for p in ("sand", "silt", "clay")] + [("depth", d) for d in SOILGRIDS_DEPTHS]
            with httpx.Client(timeout=60) as client:
                payload = client.get(SOILGRIDS_URL, params=params).raise_for_status().json()
            cache.write_text(json.dumps(payload), encoding="utf-8")
        frac: dict[str, float] = {}
        for layer in payload["properties"]["layers"]:
            vals, wts = [], []
            for d in layer["depths"]:
                v = d["values"].get("mean")
                if v is not None:
                    vals.append(v / 10.0)  # g/kg -> %
                    wts.append(DEPTH_THICKNESS_CM.get(d["label"], 0))
            frac[layer["name"]] = sum(v * w for v, w in zip(vals, wts, strict=True)) / max(sum(wts), 1)
        sand, silt, clay = frac["sand"], frac["silt"], frac["clay"]
        source = "SoilGrids 2.0 (ISRIC, CC BY 4.0), 0-100 cm depth-weighted"
    except Exception as exc:
        log.warning("SoilGrids unavailable at %.4f, %.4f (%s); using loam default", lon, lat, exc)
        sand, silt, clay = DEFAULT_PROFILE_PCT
        source = "default loam (SoilGrids unavailable)"
    usda = usda_texture_class(sand, silt, clay)
    return SoilProfile(lon, lat, round(sand, 1), round(silt, 1), round(clay, 1), usda, USDA_TO_TABLE19[usda], source)


def write_profiles(profiles: list[SoilProfile], path: Path) -> None:
    path.write_text(json.dumps([p.to_dict() for p in profiles], indent=1), encoding="utf-8")
