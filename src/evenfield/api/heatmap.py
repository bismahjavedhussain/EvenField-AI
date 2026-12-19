"""On-the-fly raster-to-vector heatmaps: per-patch forecasts to classified GeoJSON polygons.

A forecast layer (for example root-zone depletion on lead day 3, or the stress probability) lives on a
regular projected grid of 40 m patches. To serve it to maps and WhatsApp cards:

1. classify the values into ordinal bins;
2. polygonise connected patches of equal class (``rasterio.features.shapes``, 8-connected);
3. clip to the field boundary;
4. reproject to WGS84 (RFC 7946 GeoJSON);
5. attach per-polygon statistics (area, mean value, any extra layers such as litres per acre).

Classification uses fixed, physically meaningful edges (fractions of RAW, probabilities), never
per-request quantiles, so colours mean the same on every field and every day.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from affine import Affine
from rasterio import features
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

from evenfield.core.projection import reproject

ACRE_M2 = 4046.8564224


@dataclass(frozen=True)
class ClassScheme:
    """Ordinal bins: ``edges`` are the inner boundaries; ``labels`` has len(edges) + 1 entries."""

    edges: tuple[float, ...]
    labels: tuple[str, ...]
    labels_ur: tuple[str, ...] = ()
    unit: str = ""

    def classify(self, values: np.ndarray) -> np.ndarray:
        cls = np.digitize(values, self.edges).astype(np.int16)
        cls[~np.isfinite(values)] = -1
        return cls


# depletion relative to RAW (readily available water): < 50 % comfortable, 50-100 % drying, > RAW stressed
DEPLETION_SCHEME = ClassScheme(
    edges=(0.5, 0.8, 1.0, 1.25),
    labels=("comfortable", "drying", "irrigate soon", "stressed", "severe stress"),
    labels_ur=("مناسب نمی", "خشک ہو رہا ہے", "جلد پانی دیں", "پانی کی کمی", "شدید کمی"),
    unit="Dr/RAW",
)
PROBABILITY_SCHEME = ClassScheme(
    edges=(0.2, 0.5, 0.8),
    labels=("unlikely", "possible", "likely", "very likely"),
    labels_ur=("کم امکان", "ممکن", "زیادہ امکان", "بہت زیادہ امکان"),
    unit="probability",
)


@dataclass
class Heatmap:
    geojson: dict[str, Any]
    n_polygons: int
    classes_present: list[str] = field(default_factory=list)


def raster_to_geojson(
    values: np.ndarray,
    transform: Affine,
    crs_epsg: int,
    scheme: ClassScheme,
    field_geom_utm: Any | None = None,
    extra_layers: dict[str, np.ndarray] | None = None,
    min_area_m2: float = 1600.0,
    properties: dict[str, Any] | None = None,
) -> Heatmap:
    """Polygonise a classified 2-D layer into a WGS84 FeatureCollection.

    ``transform`` is the affine transform of ``values`` in ``crs_epsg`` (a UTM zone). Polygons smaller than
    ``min_area_m2`` (one 40 m patch by default) after clipping are dropped as slivers.
    """
    if values.ndim != 2:
        raise ValueError("values must be 2-D")
    cls = scheme.classify(np.asarray(values, dtype=np.float64))
    valid = cls >= 0
    pixel_area = abs(transform.a * transform.e)
    feats: list[dict[str, Any]] = []
    present: set[str] = set()
    for k in sorted(set(np.unique(cls[valid]).tolist())):
        mask = (cls == k) & valid
        polys = [shape(g) for g, v in features.shapes(cls, mask=mask, transform=transform, connectivity=8) if v == k]
        if not polys:
            continue
        geom = unary_union(polys)
        if field_geom_utm is not None:
            geom = geom.intersection(field_geom_utm)
        if geom.is_empty or geom.area < min_area_m2:
            continue
        props: dict[str, Any] = {
            "class_index": int(k),
            "class": scheme.labels[k],
            "class_ur": scheme.labels_ur[k] if scheme.labels_ur else None,
            "unit": scheme.unit,
            "area_acres": round(geom.area / ACRE_M2, 2),
            "mean_value": round(float(np.nanmean(np.asarray(values)[mask])), 3),
            "n_patches": int(mask.sum()),
            "patch_area_m2": pixel_area,
        }
        for name, layer in (extra_layers or {}).items():
            props[f"mean_{name}"] = round(float(np.nanmean(np.asarray(layer, dtype=np.float64)[mask])), 2)
        props |= properties or {}
        feats.append({"type": "Feature", "geometry": mapping(reproject(geom, crs_epsg, 4326)), "properties": props})
        present.add(scheme.labels[k])
    return Heatmap(
        geojson={"type": "FeatureCollection", "features": feats},
        n_polygons=len(feats),
        classes_present=[lab for lab in scheme.labels if lab in present],
    )
