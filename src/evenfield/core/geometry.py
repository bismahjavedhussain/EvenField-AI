"""Field geometry: validated farm polygons, UTM grids, and pixel masks.

A :class:`FieldAOI` wraps a WGS84 polygon and derives everything the pipeline needs to put
all sensors on one co-registered grid. The grid is a 10 m UTM GeoBox snapped to multiples
of the resolution. Sentinel-2 MGRS tiles have origins on multiples of 60 m, so the snapped
grid matches native 10 m pixels exactly and 20 m pixels on even boundaries.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

import numpy as np
import shapely
from affine import Affine
from odc.geo.geobox import GeoBox
from pyproj import CRS, Transformer
from rasterio import features
from scipy import ndimage
from shapely import make_valid
from shapely.geometry import MultiPolygon, Polygon, mapping, shape

from evenfield.core.logging import get_logger

log = get_logger(__name__)

SQM_PER_ACRE = 4046.8564224  # international acre
SQM_PER_HECTARE = 10_000.0
MIN_FIELD_HA = 0.4  # about one acre; below this a 10 m grid cannot resolve sub-field structure
WARN_FIELD_HA = 4.0  # zoning into 3-4 zones becomes statistically thin below about 10 acres
MAX_FIELD_HA = 2_000.0


class AOIError(ValueError):
    """Raised for invalid or unsupported field geometries."""


def utm_epsg_for(lon: float, lat: float) -> int:
    """EPSG code of the WGS84 / UTM zone containing (lon, lat)."""
    if not (-180.0 <= lon <= 180.0 and -80.0 <= lat <= 84.0):
        raise AOIError(f"coordinates out of UTM range: lon={lon}, lat={lat}")
    zone = min(int((lon + 180.0) // 6.0) + 1, 60)
    return (32600 if lat >= 0 else 32700) + zone


def _polygonal(geom: Any) -> Polygon | MultiPolygon:
    """Extract the polygonal part of a (possibly repaired) geometry."""
    if isinstance(geom, Polygon | MultiPolygon):
        return geom
    polys = [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon | MultiPolygon)]
    if not polys:
        raise AOIError(f"geometry has no polygonal part (got {geom.geom_type})")
    parts: list[Polygon] = []
    for p in polys:
        parts.extend(p.geoms if isinstance(p, MultiPolygon) else [p])
    return MultiPolygon(parts) if len(parts) > 1 else parts[0]


@dataclass(frozen=True)
class FieldAOI:
    """A validated farm polygon in WGS84 (lon/lat) with derived UTM helpers."""

    geometry: Polygon | MultiPolygon
    name: str = "field"
    properties: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        geom = self.geometry
        if not isinstance(geom, Polygon | MultiPolygon):
            raise AOIError(f"AOI must be a Polygon or MultiPolygon, got {geom.geom_type}")
        minx, miny, maxx, maxy = geom.bounds
        if not (-180 <= minx <= maxx <= 180 and -90 <= miny <= maxy <= 90):
            raise AOIError(
                "AOI coordinates are not lon/lat degrees (EPSG:4326). Reproject the polygon to WGS84 before loading."
            )
        if not geom.is_valid:
            repaired = _polygonal(make_valid(geom))
            log.warning("AOI '%s' was invalid and has been repaired with make_valid", self.name)
            object.__setattr__(self, "geometry", repaired)
        area_ha = self.area_ha
        if area_ha < MIN_FIELD_HA:
            raise AOIError(f"field is {area_ha:.2f} ha; minimum supported is {MIN_FIELD_HA} ha")
        if area_ha > MAX_FIELD_HA:
            raise AOIError(f"field is {area_ha:.0f} ha; maximum supported is {MAX_FIELD_HA:.0f} ha")
        if area_ha < WARN_FIELD_HA:
            log.warning("field '%s' is only %.1f ha: sub-field zones will rest on few pixels", self.name, area_ha)

    # ------------------------------------------------------------------ constructors
    @classmethod
    def from_geojson(cls, source: str | Path | dict[str, Any], name: str | None = None) -> FieldAOI:
        """Load from a GeoJSON file path, JSON string, or mapping (Feature, FeatureCollection or geometry)."""
        if isinstance(source, dict):
            obj = source
        else:
            text = str(source)
            path = Path(text)
            obj = json.loads(path.read_text(encoding="utf-8")) if path.exists() else json.loads(text)
        props: dict[str, Any] = {}
        kind = obj.get("type")
        if kind == "FeatureCollection":
            feats = obj.get("features", [])
            if not feats:
                raise AOIError("FeatureCollection is empty")
            if len(feats) > 1:
                log.warning("FeatureCollection has %d features; using the union", len(feats))
            geoms = [shape(f["geometry"]) for f in feats]
            props = dict(feats[0].get("properties") or {})
            geom = (
                geoms[0]
                if len(geoms) == 1
                else _polygonal(
                    make_valid(
                        MultiPolygon([p for g in geoms for p in (g.geoms if isinstance(g, MultiPolygon) else [g])])
                    )
                )
            )
        elif kind == "Feature":
            geom = shape(obj["geometry"])
            props = dict(obj.get("properties") or {})
        else:
            geom = shape(obj)
        geom = _polygonal(geom)
        aoi_name = name or str(props.get("name", "field"))
        return cls(geometry=geom, name=aoi_name, properties=props)

    # ------------------------------------------------------------------ CRS helpers
    @cached_property
    def centroid_lonlat(self) -> tuple[float, float]:
        c = self.geometry.centroid
        return float(c.x), float(c.y)

    @cached_property
    def utm_epsg(self) -> int:
        return utm_epsg_for(*self.centroid_lonlat)

    @cached_property
    def crs(self) -> CRS:
        return CRS.from_epsg(self.utm_epsg)

    @cached_property
    def _to_utm(self) -> Transformer:
        return Transformer.from_crs(4326, self.utm_epsg, always_xy=True)

    @cached_property
    def _to_wgs84(self) -> Transformer:
        return Transformer.from_crs(self.utm_epsg, 4326, always_xy=True)

    @cached_property
    def geometry_utm(self) -> Polygon | MultiPolygon:
        return shapely.transform(self.geometry, lambda x, y: self._to_utm.transform(x, y), interleaved=False)

    def to_lonlat(self, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        lon, lat = self._to_wgs84.transform(np.asarray(x, dtype="float64"), np.asarray(y, dtype="float64"))
        return np.asarray(lon), np.asarray(lat)

    def utm_to_wgs84(self, geom: Polygon | MultiPolygon) -> Polygon | MultiPolygon:
        return shapely.transform(geom, lambda x, y: self._to_wgs84.transform(x, y), interleaved=False)

    # ------------------------------------------------------------------ measures
    @property
    def area_m2(self) -> float:
        return float(self.geometry_utm.area)

    @property
    def area_ha(self) -> float:
        return self.area_m2 / SQM_PER_HECTARE

    @property
    def area_acres(self) -> float:
        return self.area_m2 / SQM_PER_ACRE

    # ------------------------------------------------------------------ grids and masks
    def geobox(self, resolution: float = 10.0, buffer_m: float = 300.0) -> GeoBox:
        """UTM GeoBox around the buffered field, snapped outward to multiples of ``resolution``."""
        minx, miny, maxx, maxy = self.geometry_utm.buffer(buffer_m).bounds
        x0 = math.floor(minx / resolution) * resolution
        y0 = math.floor(miny / resolution) * resolution
        x1 = math.ceil(maxx / resolution) * resolution
        y1 = math.ceil(maxy / resolution) * resolution
        width = round((x1 - x0) / resolution)
        height = round((y1 - y0) / resolution)
        affine = Affine(resolution, 0.0, x0, 0.0, -resolution, y1)
        return GeoBox((height, width), affine, f"EPSG:{self.utm_epsg}")

    def field_mask(self, geobox: GeoBox, all_touched: bool = False) -> np.ndarray:
        """Boolean raster of pixels whose centre falls inside the field (``all_touched=False``)."""
        mask = features.rasterize(
            [(mapping(self.geometry_utm), 1)],
            out_shape=geobox.shape,
            transform=geobox.affine,
            fill=0,
            all_touched=all_touched,
            dtype="uint8",
        )
        return mask.astype(bool)

    def interior_mask(self, geobox: GeoBox, erosion_px: int = 1) -> np.ndarray:
        """Field mask eroded by ``erosion_px`` to exclude mixed bund, road and canal-edge pixels.

        Falls back to the plain mask if erosion would remove more than half the field.
        """
        mask = self.field_mask(geobox)
        if erosion_px <= 0:
            return mask
        structure = ndimage.generate_binary_structure(2, 1)
        eroded = ndimage.binary_erosion(mask, structure=structure, iterations=erosion_px)
        if eroded.sum() < 0.5 * mask.sum():
            log.warning("interior erosion would remove >50%% of '%s'; using full mask", self.name)
            return mask
        return eroded

    def context_ring_mask(self, geobox: GeoBox, gap_m: float = 50.0) -> np.ndarray:
        """Pixels in the buffered context that lie more than ``gap_m`` outside the field.

        Used as a regional reference, e.g. to separate regional rain wetting from irrigation.
        """
        res = abs(geobox.affine.a)
        grown = ndimage.binary_dilation(
            self.field_mask(geobox, all_touched=True), iterations=max(1, round(gap_m / res))
        )
        return ~grown

    # ------------------------------------------------------------------ identity / IO
    def cache_key(self, *parts: object) -> str:
        """Stable short hash of the geometry plus arbitrary parameters."""
        h = hashlib.sha1(self.geometry.wkb)
        for part in parts:
            h.update(repr(part).encode("utf-8"))
        return h.hexdigest()[:16]

    def to_feature(self) -> dict[str, Any]:
        props = {"name": self.name, **self.properties}
        props.update(
            area_ha=round(self.area_ha, 3),
            area_acres=round(self.area_acres, 2),
            utm_epsg=self.utm_epsg,
        )
        return {"type": "Feature", "properties": props, "geometry": mapping(self.geometry)}
