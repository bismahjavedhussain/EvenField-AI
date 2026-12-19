"""Coordinate reprojection helpers shared by the engine and the API (vectorised shapely 2 + pyproj)."""

from __future__ import annotations

from functools import lru_cache

import shapely
from pyproj import Transformer
from shapely.geometry.base import BaseGeometry


@lru_cache(maxsize=64)
def transformer(src_epsg: int, dst_epsg: int) -> Transformer:
    return Transformer.from_crs(src_epsg, dst_epsg, always_xy=True)


def reproject[G: BaseGeometry](geom: G, src_epsg: int, dst_epsg: int) -> G:
    """Reproject a shapely geometry between EPSG codes (lon/lat order for 4326)."""
    t = transformer(src_epsg, dst_epsg)
    return shapely.transform(geom, lambda x, y: t.transform(x, y), interleaved=False)
