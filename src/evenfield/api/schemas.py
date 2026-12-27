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


# ================================================================== evenfield.snapshot/2 (v2, WP7)
Scalar = float | int | str | bool | None


class KeyedValue(BaseModel):
    """A displayed result and the registry key it comes from (``results/registry.jsonl``)."""

    model_config = ConfigDict(extra="forbid")
    value: Scalar | list[Any]
    registry_key: str | None = None
    unit: str = ""
    interval: list[float] | None = None


class FarmV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    district: str
    crop: str
    acres: float
    issued: str
    season: str
    t0: str
    center: list[float]
    boundary: dict[str, Any]
    lead_dates: list[str]
    plan_days: list[str]
    # a farm of the catalogue (evenfield.farms); the pilot keeps the defaults
    kind: str = "pilot"
    province: str | None = None
    name_ur: str | None = None
    district_ur: str | None = None
    energy: str = "diesel"
    water: str = "well"  # "rain-fed": a barani farm with no well or canal (its plans show what a well would change)
    outside: bool = False  # outside the ten districts the model was trained and tested in
    note: str | None = None
    # a farm on a field the crop survey visited (evenfield.farms.surveyed): source, record id, season, month, crop,
    # growth stage, the point and its distance from the farm's surveyed outline
    survey: dict[str, Any] | None = None
    phenology: dict[str, Any] | None = None


class UnitV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    killas: list[str]
    killa_labels: list[str]
    acres: float
    head_rank: int
    zone_shares: dict[str, float]
    color_index: int


class PatchV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    poly: list[list[float]]
    unit_id: str
    killa: str
    taw: float
    raw: list[float]
    dr0: float
    dr0_over_raw: float
    dr_mm: dict[str, list[float]]
    dr_over_raw: dict[str, list[float]]
    p_stress: dict[str, list[float]]


class ProbabilityV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    plan: str
    unit_id: str | None
    lead_day: int | None
    value: float | list[float]
    registry_key: str


class ActionV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit_id: str
    killas: list[str]
    killa_labels: list[str]
    source: Literal["tube_well", "canal"]
    start: str
    end: str
    hours: float
    hours_per_killa: float
    gross_mm: float
    volume_m3: float
    day: int


class PlanV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variant: str
    policy: str
    energy: str
    canal: bool
    field_name: str
    issued: str
    status: str
    chosen: str | None = None
    solver_seconds: float | None = None
    actions: list[ActionV2]
    totals: dict[str, KeyedValue]
    served_before_stress: dict[str, float]
    unit_gross_mm: dict[str, list[float]]
    water_by_day_m3: list[float]
    next_canal_turn: str | None = None
    usual: dict[str, float] = Field(default_factory=dict)
    stress_by_unit: dict[str, float] = Field(default_factory=dict)
    stress_day_label: dict[str, str] = Field(default_factory=dict)


class KpiV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    value: KeyedValue
    secondary: KeyedValue | None = None
    cumulative_series: str
    info: dict[str, str]
    label: dict[str, str]
    benefit_rank: int


class SeasonV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    season: str
    energy: str
    policies: list[str]
    series_file: str
    patches_file: str
    n_days: KeyedValue
    kpis: list[KpiV2] = Field(default_factory=list)
    totals: dict[str, dict[str, KeyedValue]]
    value: dict[str, KeyedValue]
    vs_policies: dict[str, dict[str, KeyedValue]]  # EvenField against F, B1, B3, B4 and the oracle
    b5_chosen: dict[str, KeyedValue]


class ScenarioV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    label_key: str
    label: dict[str, str]
    metrics: dict[str, KeyedValue]
    registry_prefix: str


class SensitivityV2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assumption: str
    label: dict[str, str]
    metric: str
    base: KeyedValue
    low: KeyedValue
    high: KeyedValue
    low_value: Scalar
    high_value: Scalar
    unit: str


class SnapshotV2(BaseModel):
    """The single document behind the v2 command centre (demo file and ``GET /snapshot?schema=2``)."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    schema_: Literal["evenfield.snapshot/2"] = Field(alias="schema")
    generated: str
    git_sha: str
    farm: FarmV2
    imagery: dict[str, Any] | None
    basemap: dict[str, Any]
    attribution: str
    units: list[UnitV2]
    units_file: str
    killas_file: str
    patches: list[PatchV2]
    probabilities: list[ProbabilityV2]
    probability_names: dict[str, dict[str, str]]
    plans: dict[str, PlanV2]
    plans_usual: dict[str, PlanV2]
    # the pilot week's further analyses; a farm's week (evenfield.farms) leaves them empty
    week_value: dict[str, Any] = Field(default_factory=dict)
    policy_table: dict[str, dict[str, KeyedValue]] = Field(default_factory=dict)
    light_vs_full: dict[str, Any] = Field(default_factory=dict)
    decision_value: dict[str, KeyedValue] = Field(default_factory=dict)
    weather: dict[str, Any] = Field(default_factory=dict)
    water_balance: dict[str, dict[str, list[list[float]]]] = Field(default_factory=dict)
    season: SeasonV2
    scenarios: list[ScenarioV2]
    sensitivity: list[SensitivityV2]
    # figures derived from existing results for the interface (registry keys derived.*), nested by key path
    derived: dict[str, Any] = Field(default_factory=dict)
    model: dict[str, Any]
    sar: dict[str, Any]
    advisory: dict[str, str]
    ssml: dict[str, str]
    cards: dict[str, str]
    assumptions_file: str
