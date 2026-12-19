"""Unbiased multi-district site sampling for the Phase 2 dataset.

Sites are square landscape chips placed automatically, with no hand-picking:

* District polygons come from geoBoundaries (Pakistan ADM2, public domain) and define the spatial
  blocks used for geographic cross-validation.
* ESA WorldCover 2021 v200 (10 m, CC BY 4.0, Planetary Computer ``esa-worldcover``; cropland = class
  40) is aggregated to chip scale.
* Within each district, chips are ranked by cropland fraction. Built-up and water fractions are
  capped, chips keep an inward margin from the district border, and a greedy pass keeps chips at
  least ``min_separation_m`` apart.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx
import numpy as np
import odc.stac
import planetary_computer
import pystac_client
from affine import Affine
from odc.geo.geobox import GeoBox
from pyproj import Transformer
from rasterio import features
from shapely.geometry import Polygon, box, mapping, shape

from evenfield.core.config import EvenFieldSettings, get_settings
from evenfield.core.gdal_env import configure_gdal
from evenfield.core.geometry import utm_epsg_for
from evenfield.core.logging import get_logger

log = get_logger(__name__)

GEOBOUNDARIES_ADM2 = "https://www.geoboundaries.org/api/current/gbOpen/PAK/ADM2/"
WORLDCOVER_COLLECTION = "esa-worldcover"
WC_CROPLAND, WC_BUILTUP, WC_WATER = 40, 50, 80

# Districts chosen to span Punjab and Sindh and the four target crops (wheat in every Rabi season;
# Kharif: basmati rice tract, cotton belt, autumn maize belt).
PHASE2_DISTRICTS: tuple[tuple[str, str, str], ...] = (
    ("Faisalabad", "Punjab", "wheat / sugarcane, Lower Chenab Canal"),
    ("Sargodha", "Punjab", "wheat / citrus, Lower Jhelum Canal"),
    ("Okara", "Punjab", "wheat / autumn maize"),
    ("Sahiwal", "Punjab", "wheat / maize / cotton"),
    ("Sheikhpura", "Punjab", "wheat / basmati rice tract (geoBoundaries spelling of Sheikhupura)"),
    ("Hafizabad", "Punjab", "wheat / basmati rice tract"),
    ("Vihari", "Punjab", "wheat / cotton belt (geoBoundaries spelling of Vehari)"),
    ("Bahawalnagar", "Punjab", "wheat / cotton belt"),
    ("Sanghar", "Sindh", "wheat / cotton"),
    ("Qambar Shahdadkot", "Sindh", "wheat / rice, right-bank Indus rice belt"),
)


@dataclass
class SiteChip:
    site_id: str
    district: str
    province: str
    lon: float
    lat: float
    utm_epsg: int
    chip_m: float
    cropland_fraction: float
    builtup_fraction: float
    water_fraction: float
    geometry: Polygon

    def to_feature(self) -> dict:
        props = {k: v for k, v in asdict(self).items() if k != "geometry"}
        props["name"] = self.site_id
        return {"type": "Feature", "properties": props, "geometry": mapping(self.geometry)}


def load_districts(settings: EvenFieldSettings | None = None) -> dict[str, dict]:
    """geoBoundaries Pakistan ADM2 polygons keyed by district name (cached on disk)."""
    settings = settings or get_settings()
    cache = settings.cache_dir / "geoboundaries_PAK_ADM2.geojson"
    if not cache.exists():
        with httpx.Client(timeout=120, follow_redirects=True) as client:
            meta = client.get(GEOBOUNDARIES_ADM2).raise_for_status().json()
            gj = client.get(meta["simplifiedGeometryGeoJSON"]).raise_for_status().json()
        gj["evenfield_source"] = {
            "api": GEOBOUNDARIES_ADM2,
            "license": meta.get("boundaryLicense"),
            "year": meta.get("boundaryYearRepresented"),
        }
        cache.write_text(json.dumps(gj), encoding="utf-8")
    gj = json.loads(cache.read_text(encoding="utf-8"))
    return {f["properties"]["shapeName"]: f for f in gj["features"]}


def _resolve(name: str, districts: dict[str, dict]) -> str:
    if name in districts:
        return name
    norm = {k.lower().replace(" ", "").replace("-", ""): k for k in districts}
    key = name.lower().replace(" ", "").replace("-", "")
    if key in norm:
        return norm[key]
    raise KeyError(f"district '{name}' not found in geoBoundaries ADM2 (e.g. {sorted(districts)[:8]} ...)")


def sample_district_sites(
    district: str,
    province: str,
    n_sites: int = 3,
    chip_m: float = 1280.0,
    min_separation_m: float = 6000.0,
    border_margin_m: float = 2000.0,
    min_cropland: float = 0.85,
    max_builtup: float = 0.04,
    max_water: float = 0.02,
    grid_res_m: float = 40.0,
    settings: EvenFieldSettings | None = None,
) -> list[SiteChip]:
    """Place up to ``n_sites`` cropland-dominated chips inside one district."""
    settings = settings or get_settings()
    configure_gdal()
    districts = load_districts(settings)
    name = _resolve(district, districts)
    poly_ll = shape(districts[name]["geometry"])
    c = poly_ll.centroid
    epsg = utm_epsg_for(c.x, c.y)
    to_utm = Transformer.from_crs(4326, epsg, always_xy=True)
    to_ll = Transformer.from_crs(epsg, 4326, always_xy=True)
    import shapely

    poly = shapely.transform(poly_ll, lambda x, y: to_utm.transform(x, y), interleaved=False)
    inner = poly.buffer(-border_margin_m)
    x0, y0, x1, y1 = poly.bounds
    x0, y0 = np.floor(x0 / chip_m) * chip_m, np.floor(y0 / chip_m) * chip_m
    w = int(np.ceil((x1 - x0) / grid_res_m))
    h = int(np.ceil((y1 - y0) / grid_res_m))
    gb = GeoBox((h, w), Affine(grid_res_m, 0, x0, 0, -grid_res_m, y0 + h * grid_res_m), f"EPSG:{epsg}")
    client = pystac_client.Client.open(settings.stac_url, modifier=planetary_computer.sign_inplace)
    items = [
        i
        for i in client.search(collections=[WORLDCOVER_COLLECTION], intersects=mapping(poly_ll)).items()
        if "2021" in i.id
    ]
    ds = odc.stac.load(
        items,
        bands=["map"],
        geobox=gb,
        resampling="mode",
        chunks=None,
        patch_url=planetary_computer.sign,
        groupby="id",
        pool=settings.max_workers,
    )
    lc = ds["map"].values.max(axis=0) if ds["map"].ndim == 3 else ds["map"].values
    inside = features.rasterize([(mapping(inner), 1)], out_shape=gb.shape, transform=gb.affine).astype(bool)
    k = round(chip_m / grid_res_m)
    hh, ww = (h // k) * k, (w // k) * k

    def block_mean(mask: np.ndarray) -> np.ndarray:
        return mask[:hh, :ww].reshape(hh // k, k, ww // k, k).mean(axis=(1, 3))

    crop = block_mean(lc == WC_CROPLAND)
    built = block_mean(lc == WC_BUILTUP)
    water = block_mean(lc == WC_WATER)
    full_in = block_mean(inside) >= 0.999
    ok = full_in & (crop >= min_cropland) & (built <= max_builtup) & (water <= max_water)
    order = np.argsort(-np.where(ok, crop, -1).ravel())
    chosen: list[SiteChip] = []
    centers: list[tuple[float, float]] = []
    for flat in order:
        if len(chosen) >= n_sites or not ok.ravel()[flat]:
            break
        r, col = divmod(int(flat), crop.shape[1])
        cx = x0 + (col + 0.5) * chip_m
        cy = gb.affine.f - (r + 0.5) * chip_m
        if any(np.hypot(cx - a, cy - b) < min_separation_m for a, b in centers):
            continue
        sq = box(cx - chip_m / 2, cy - chip_m / 2, cx + chip_m / 2, cy + chip_m / 2)
        sq_ll = shapely.transform(sq, lambda x, y: to_ll.transform(x, y), interleaved=False)
        lon, lat = to_ll.transform(cx, cy)
        centers.append((cx, cy))
        chosen.append(
            SiteChip(
                site_id=f"{name[:4].upper()}-{len(chosen) + 1:02d}",
                district=name,
                province=province,
                lon=round(lon, 6),
                lat=round(lat, 6),
                utm_epsg=epsg,
                chip_m=chip_m,
                cropland_fraction=round(float(crop[r, col]), 4),
                builtup_fraction=round(float(built[r, col]), 4),
                water_fraction=round(float(water[r, col]), 4),
                geometry=Polygon([(round(x, 7), round(y, 7)) for x, y in sq_ll.exterior.coords]),
            )
        )
    log.info("%s: %d candidate chips pass filters; selected %d", name, int(ok.sum()), len(chosen))
    return chosen


def sample_sites(
    districts: tuple[tuple[str, str, str], ...] = PHASE2_DISTRICTS, n_per_district: int = 3, **kw
) -> list[SiteChip]:
    out: list[SiteChip] = []
    for name, province, _note in districts:
        out.extend(sample_district_sites(name, province, n_per_district, **kw))
    return out


def write_sites(sites: list[SiteChip], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fc = {
        "type": "FeatureCollection",
        "features": [s.to_feature() for s in sites],
        "evenfield_method": "WorldCover 2021 v200 cropland >= 85%, built-up <= 4%, water <= 2%, "
        ">= 2 km inside district, >= 6 km apart; geoBoundaries PAK ADM2 districts",
    }
    path.write_text(json.dumps(fc, indent=1), encoding="utf-8")
    return path
