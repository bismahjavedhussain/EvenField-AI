"""Request/response schemas for the EvenField API (pydantic v2), with strict GeoJSON validation.

Field boundaries arrive as RFC 7946 GeoJSON in WGS84 (lon, lat). A boundary is rejected unless it is:
* a Polygon or MultiPolygon (bare, or wrapped in a Feature or single-feature FeatureCollection);
* made of closed rings with at least 4 positions and finite coordinates inside the WGS84 range;
* geometrically valid after ``make_valid`` repair, with no lines or points left over;
* inside the service region (Pakistan's bounding box; the models were trained on the Indus plains);
* between 0.5 and 2 500 acres (smaller than ~2 patches cannot be zoned; larger is not a single farm).
"""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.validation import make_valid

SERVICE_BBOX = (60.8, 23.6, 77.9, 37.1)  # Pakistan: lon_min, lat_min, lon_max, lat_max
MIN_ACRES, MAX_ACRES = 0.5, 2500.0


def _extract_geometry(obj: dict[str, Any]) -> dict[str, Any]:
    t = obj.get("type")
    if t == "FeatureCollection":
        feats = obj.get("features") or []
        if len(feats) != 1:
            raise ValueError("FeatureCollection must contain exactly one field Feature")
        return _extract_geometry(feats[0])
    if t == "Feature":
        g = obj.get("geometry")
        if not isinstance(g, dict):
            raise ValueError("Feature has no geometry")
        return g
    if t in ("Polygon", "MultiPolygon"):
        return obj
    raise ValueError(f"unsupported GeoJSON type {t!r}; expected Polygon, MultiPolygon, Feature or FeatureCollection")


def _check_rings(geom: dict[str, Any]) -> None:
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    for poly in polys:
        if not poly:
            raise ValueError("polygon without rings")
        for ring in poly:
            if len(ring) < 4:
                raise ValueError("each ring needs at least 4 positions (RFC 7946 §3.1.6)")
            if list(ring[0][:2]) != list(ring[-1][:2]):
                raise ValueError("rings must be closed: first and last positions must be identical")
            for pos in ring:
                lon, lat = float(pos[0]), float(pos[1])
                if not (math.isfinite(lon) and math.isfinite(lat)) or not (-180 <= lon <= 180 and -90 <= lat <= 90):
                    raise ValueError(f"position out of WGS84 range: {pos}")


def validate_field_geojson(obj: dict[str, Any]) -> Polygon | MultiPolygon:
    """Return a valid shapely (Multi)Polygon in WGS84 or raise ``ValueError`` with a precise reason."""
    geom = _extract_geometry(obj)
    _check_rings(geom)
    shp = shape(geom)
    if not shp.is_valid:
        shp = make_valid(shp)
        if shp.geom_type == "GeometryCollection":
            polys = [g for g in shp.geoms if g.geom_type in ("Polygon", "MultiPolygon")]
            if not polys:
                raise ValueError("geometry repair left no polygonal area")
            shp = MultiPolygon([p for g in polys for p in (g.geoms if g.geom_type == "MultiPolygon" else [g])])
    if shp.geom_type not in ("Polygon", "MultiPolygon") or shp.is_empty:
        raise ValueError("field boundary must be a non-empty polygon")
    x0, y0, x1, y1 = shp.bounds
    bx0, by0, bx1, by1 = SERVICE_BBOX
    if x0 < bx0 or y0 < by0 or x1 > bx1 or y1 > by1:
        raise ValueError("field lies outside the service region (Pakistan)")
    return shp


class FieldIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    boundary: dict[str, Any] = Field(
        description="RFC 7946 GeoJSON Polygon/MultiPolygon, Feature or 1-feature FeatureCollection (WGS84)"
    )
    crop: Literal["wheat", "rice", "cotton", "maize", "other"] = "wheat"
    district: str | None = None

    @field_validator("boundary")
    @classmethod
    def _valid_boundary(cls, v: dict[str, Any]) -> dict[str, Any]:
        geom = validate_field_geojson(v)
        return {"type": "Feature", "geometry": mapping(geom), "properties": {}}


class FieldOut(BaseModel):
    field_id: str
    name: str
    crop: str
    area_acres: float
    utm_epsg: int
    centroid_lonlat: tuple[float, float]
    boundary: dict[str, Any]


class PumpIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    energy: Literal["diesel", "grid", "solar", "canal"] = "diesel"
    discharge_lps: float | None = Field(default=None, gt=0, le=150, description="measured discharge, L/s")
    delivery_pipe_inch: float | None = Field(default=None, gt=1, le=12, description="used when discharge is unknown")
    lift_m: float | None = Field(default=None, gt=0, le=150, description="depth to water + drawdown, m")
    engine_hp: float | None = Field(default=None, gt=0, le=200)


class PricesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    diesel_pkr_per_l: float | None = Field(default=None, gt=0)
    grid_pkr_per_kwh: float | None = Field(default=None, gt=0)


class PrescriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pump: PumpIn = Field(default_factory=PumpIn)
    prices: PricesIn = Field(default_factory=PricesIn)
    canal_turn_day: int | None = Field(
        default=None, ge=0, le=6, description="lead day (0-6) of the next warabandi turn"
    )
    risk: Literal["cautious", "balanced", "water-saving"] = "balanced"
    max_gross_mm: float = Field(
        default=75.0, ge=10.0, le=200.0, description="largest depth one flood irrigation applies (Punjab: 75 mm)"
    )
    language: Literal["en", "ur"] = Field(
        default="ur", description="advisory and card language when the ?lang query parameter is not given"
    )


class WhatsAppSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to: str = Field(pattern=r"^\d{8,15}$", description="recipient in E.164 digits without '+', e.g. 923001234567")
    language: Literal["en", "ur"] = "ur"
    include_card: bool = True
