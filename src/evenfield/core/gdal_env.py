"""GDAL configuration for fast, resilient cloud-optimized GeoTIFF reads over HTTPS.

odc-stac's ``configure_rio(cloud_defaults=True)`` already sets
``GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR``, ``GDAL_HTTP_MAX_RETRY=10`` and
``GDAL_HTTP_RETRY_DELAY=0.5``. We add block caching and HTTP range merging.
rasterio (>= 1.1.8) points GDAL at certifi's CA bundle itself, so no CA handling is needed.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import rasterio

GDAL_CLOUD_OPTIONS: dict[str, str | int | bool] = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "GDAL_HTTP_MAX_RETRY": 10,
    "GDAL_HTTP_RETRY_DELAY": 0.5,
    "GDAL_HTTP_MULTIRANGE": "YES",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
    "GDAL_HTTP_TIMEOUT": 60,
    "VSI_CACHE": True,
    "VSI_CACHE_SIZE": 64 * 1024 * 1024,
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif,.tiff,.TIF,.TIFF,.xml",
}

_CONFIGURED = False


def configure_gdal() -> None:
    """Apply cloud-read defaults for odc-stac loads (idempotent, process-wide)."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    from odc.stac import configure_rio

    configure_rio(
        cloud_defaults=True,
        VSI_CACHE=True,
        GDAL_HTTP_MULTIRANGE="YES",
        GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
        GDAL_HTTP_TIMEOUT=60,
    )
    _CONFIGURED = True


@contextmanager
def rio_env() -> Iterator[None]:
    """Context manager for direct rasterio reads (used by the Sentinel-1 GRD fallback)."""
    with rasterio.Env(**GDAL_CLOUD_OPTIONS):
        yield
