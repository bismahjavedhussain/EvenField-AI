"""Multi-sensor ingestion: Sentinel-2 L2A (optical/SWIR) + Sentinel-1 (C-band SAR) on one grid.

Everything is loaded onto a single 10 m UTM GeoBox snapped to the Sentinel-2 pixel lattice, so
optical and radar pixels are co-registered by construction. Data come from the Microsoft
Planetary Computer STAC API with anonymous SAS signing at read time (``patch_url``).

Sentinel-2 handling (verified facts, docs/PROBLEM_AND_CLAIMS.md):
* Reflectance = (DN + BOA_ADD_OFFSET) / 10000 with offset -1000 when the item's
  ``s2:processing_baseline`` >= 04.00, keyed on baseline rather than date. DN 0 is nodata.
* Raw DNs are forced (uint16, nodata 0) because PC metadata is inconsistent: some late-2026 items
  declare raster:bands scale/offset, and files from Apr-Oct 2026 lack nodata tags.
* Duplicate products (same sensing time and tile) are reduced to the highest baseline, then the
  latest generation. Both PC item schemas are parsed (s2:mgrs_tile vs grid:code, platform case).
* SCL valid = {4 vegetation, 5 not-vegetated} (+6 water, optional). 2 (cast shadows), 3, 7-11
  and 0-1 are excluded. Baseline >= 04.00 already grows cloud masks (+80 m) and shadow masks
  (+40 m); an extra buffer is configurable.
* Fog/haze QA (SCL can label low cloud or fog as class 5) and swath-edge trimming.

Sentinel-1 handling:
* Primary source: ``sentinel-1-rtc`` (terrain-flattened gamma0, linear power, nodata -32768).
* Loaded per relative orbit (track) with solar-day grouping. This merges same-pass slices without
  merging ascending and descending passes that fall on the same solar day.
* Per-track ellipsoid incidence angle from the GRD annotation geolocation grid.
* Automatic fallback to ``sentinel-1-grd`` with our own calibration if RTC access is refused.
"""

from __future__ import annotations

import json
import time
import warnings
from dataclasses import asdict, dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any, Literal

import numpy as np
import odc.stac
import pandas as pd
import planetary_computer
import pystac
import pystac_client
import xarray as xr
from affine import Affine
from odc.geo.geobox import GeoBox
from scipy import ndimage
from shapely.geometry import mapping, shape
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from evenfield.core.config import EvenFieldSettings, get_settings
from evenfield.core.gdal_env import configure_gdal
from evenfield.core.geometry import FieldAOI
from evenfield.core.logging import get_logger
from evenfield.ingestion.s1_grd_calibration import load_grd_gamma0, track_incidence_deg

log = get_logger(__name__)

S2_REFLECTANCE_BANDS: tuple[str, ...] = ("B02", "B03", "B04", "B05", "B08", "B8A", "B11", "B12")
S2_AUX_BANDS: tuple[str, ...] = ("SCL", "AOT")
S2_BOA_ADD_OFFSET = -1000.0
S2_QUANTIFICATION = 10000.0
S2_AOT_QUANTIFICATION = 1000.0
SCL_NAMES = {
    0: "no_data",
    1: "saturated_defective",
    2: "cast_shadows",
    3: "cloud_shadows",
    4: "vegetation",
    5: "not_vegetated",
    6: "water",
    7: "unclassified",
    8: "cloud_medium_probability",
    9: "cloud_high_probability",
    10: "thin_cirrus",
    11: "snow_ice",
}
SCL_VALID_LAND = frozenset({4, 5})
SCL_WATER = 6
SCL_CLOUD_LIKE = frozenset({3, 8, 9, 10})
S1_BANDS: tuple[str, ...] = ("vv", "vh")
S1_RTC_NODATA = -32768.0

S2_STAC_CFG: dict[str, Any] = {
    "sentinel-2-l2a": {
        "assets": {
            "*": {"data_type": "uint16", "nodata": 0},
            "SCL": {"data_type": "uint8", "nodata": 0},
            "AOT": {"data_type": "uint16", "nodata": 0},
        }
    },
    "*": {"warnings": "ignore"},
}
S1_RTC_STAC_CFG: dict[str, Any] = {
    "sentinel-1-rtc": {"assets": {"*": {"data_type": "float32", "nodata": S1_RTC_NODATA}}},
    "*": {"warnings": "ignore"},
}

STACK_FORMAT_VERSION = 4
_STRUCT8 = np.ones((3, 3), dtype=bool)  # isotropic (8-connected) buffers for clouds and swath edges


# =============================================================================== configuration
@dataclass(frozen=True)
class FetchConfig:
    optical_lookback_days: int = 150
    history_days: int = 730
    max_scene_cloud_pct: float = 100.0
    cloud_buffer_m: float = 30.0
    edge_trim_px: int = 3
    include_water: bool = False
    s1_source: Literal["auto", "rtc", "grd"] = "auto"
    buffer_m: float = 300.0
    resolution: float = 10.0
    min_s1_field_coverage: float = 0.95
    min_scenes_per_track: int = 10
    haze_blue_z: float = 4.0
    haze_blue_min: float = 0.12
    haze_aot_max: float = 0.8
    haze_window_days: int = 45

    def fingerprint(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)


# =============================================================================== item metadata helpers
def s2_tile(item: pystac.Item) -> str:
    p = item.properties
    if p.get("s2:mgrs_tile"):
        return str(p["s2:mgrs_tile"])
    if p.get("grid:code"):
        return str(p["grid:code"]).replace("MGRS-", "")
    parts = [p.get("mgrs:utm_zone"), p.get("mgrs:latitude_band"), p.get("mgrs:grid_square")]
    if all(v is not None for v in parts):
        return f"{int(parts[0]):02d}{parts[1]}{parts[2]}"
    return item.id.split("_")[5].lstrip("T") if item.id.count("_") >= 5 else "unknown"


def s2_baseline(item: pystac.Item) -> float:
    raw = item.properties.get("s2:processing_baseline")
    if raw is None:
        # Product IDs carry the baseline as N0XYZ, e.g. ..._N0512_...
        for token in item.id.split("_"):
            if token.startswith("N") and token[1:].isdigit() and len(token) == 5:
                return int(token[1:]) / 100.0
        return float("nan")
    try:
        return float(raw)
    except (TypeError, ValueError):
        return float("nan")


def s2_generation(item: pystac.Item) -> str:
    """Product generation time as a normalised ISO string (property, else the product-ID suffix)."""
    raw = item.properties.get("s2:generation_time") or item.id.rsplit("_", 1)[-1]
    try:
        ts = pd.Timestamp(str(raw))
        if ts.tzinfo is not None:
            ts = ts.tz_convert("UTC").tz_localize(None)
        return ts.isoformat()
    except (ValueError, TypeError):
        return str(raw)


def platform_of(item: pystac.Item) -> str:
    return str(item.properties.get("platform", "unknown")).lower()


def dedupe_s2(items: list[pystac.Item]) -> list[pystac.Item]:
    """Keep one product per (sensing time, tile): highest baseline, then latest generation."""
    best: dict[tuple[str, str], pystac.Item] = {}
    for it in items:
        key = (pd.Timestamp(it.datetime).strftime("%Y%m%dT%H%M%S"), s2_tile(it))
        rank = (np.nan_to_num(s2_baseline(it), nan=-1.0), s2_generation(it))
        cur = best.get(key)
        if cur is None or rank > (np.nan_to_num(s2_baseline(cur), nan=-1.0), s2_generation(cur)):
            best[key] = it
    return sorted(best.values(), key=lambda i: i.datetime)


def solar_day(ts: pd.Timestamp, lon: float) -> pd.Timestamp:
    """Local solar date at longitude ``lon`` for a UTC timestamp (odc-stac's solar_day grouping)."""
    t = pd.Timestamp(ts)
    if t.tzinfo is not None:
        t = t.tz_convert("UTC").tz_localize(None)
    return (t + pd.Timedelta(hours=lon / 15.0)).normalize()


def boa_reflectance(dn: np.ndarray, baseline: float) -> np.ndarray:
    """Surface reflectance from L2A DNs; baseline >= 4.0 applies BOA_ADD_OFFSET = -1000."""
    arr = dn.astype(np.float32)
    offset = S2_BOA_ADD_OFFSET if np.isfinite(baseline) and baseline >= 4.0 else 0.0
    refl = (arr + offset) / S2_QUANTIFICATION
    refl[dn == 0] = np.nan
    return np.clip(refl, 0.0, 1.5)


def build_s2_valid_mask(
    scl: np.ndarray, any_nodata: np.ndarray, cloud_buffer_px: int, edge_trim_px: int, include_water: bool
) -> np.ndarray:
    """Per-pixel validity for one date from SCL, cloud/shadow buffering and swath-edge trimming."""
    valid_classes = set(SCL_VALID_LAND) | ({SCL_WATER} if include_water else set())
    valid = np.isin(scl, list(valid_classes)) & ~any_nodata
    if cloud_buffer_px > 0:
        cloudy = np.isin(scl, list(SCL_CLOUD_LIKE))
        if cloudy.any():
            valid &= ~ndimage.binary_dilation(cloudy, structure=_STRUCT8, iterations=cloud_buffer_px)
    if edge_trim_px > 0 and any_nodata.any():
        valid &= ~ndimage.binary_dilation(any_nodata, structure=_STRUCT8, iterations=edge_trim_px)
    return valid


def haze_qa(
    blue: np.ndarray,
    aot: np.ndarray,
    base_valid: np.ndarray,
    times: pd.DatetimeIndex,
    field_mask: np.ndarray,
    blue_z: float = 4.0,
    blue_min: float = 0.12,
    aot_max: float = 0.8,
    window_days: int = 45,
) -> tuple[np.ndarray, np.ndarray]:
    """Fog/haze flags: per-pixel blue brightening vs seasonal neighbours, and scene-level high AOT.

    Returns ``(pixel_haze (T,Y,X), scene_haze (T,))``. Blue reflectance is compared with the robust
    (median/MAD) distribution of the same pixel on valid dates within +/- ``window_days``.
    """
    t_days = ((times - times[0]) / pd.Timedelta(days=1)).to_numpy()
    b = np.where(base_valid, blue, np.nan)
    pixel = np.zeros(blue.shape, dtype=bool)
    for i in range(len(times)):
        near = np.abs(t_days - t_days[i]) <= window_days
        near[i] = False
        if near.sum() < 3:
            continue
        with np.errstate(invalid="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.nanmedian(b[near], axis=0)
            mad = np.nanmedian(np.abs(b[near] - med), axis=0)
        scale = np.maximum(1.4826 * mad, 0.01)
        z = (blue[i] - med) / scale
        pixel[i] = base_valid[i] & (z > blue_z) & (blue[i] > blue_min)
    scene = np.zeros(len(times), dtype=bool)
    for i in range(len(times)):
        vals = aot[i][field_mask & np.isfinite(aot[i])]
        if vals.size:
            scene[i] = float(np.median(vals)) > aot_max
    return pixel, scene


def _is_access_denied(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(s in text for s in ("403", "401", "forbidden", "unauthorized", "authenticationfailed"))


def _unsign(items: list[pystac.Item]) -> None:
    """Drop the SAS token each blob asset was signed with at search time, so the load signs it afresh.

    ``planetary_computer.sign`` returns a URL that already carries a token unchanged, so without this every chunk of a
    long load reused the search's token. Tokens last about 45 minutes, and a farm's download sharing the connection
    with other jobs took longer: every read after the expiry was refused with HTTP 403. With the token gone,
    ``patch_url`` signs each chunk with a current one (``_refresh_tokens_if_short`` keeps it fresh).
    """
    for item in items:
        for asset in item.assets.values():
            href = asset.href
            if ".blob.core.windows.net" in href and "?" in href and "sig=" in href:
                asset.href = href.split("?", 1)[0]


def _retryable_load(exc: BaseException) -> bool:
    if _is_access_denied(exc):
        return False
    text = str(exc).lower()
    return any(
        s in text
        for s in (
            "429",
            "timed out",
            "timeout",
            "connection",
            "500",
            "502",
            "503",
            "504",
            "curl",
            "unavailable",
            "failed to load",
            # a truncated range response from blob storage ("TIFFFillTile: ... got 158858 bytes, expected 451577"),
            # which rasterio reports as "Read failed"; a later attempt reads the tile whole
            "read failed",
            "tifffilltile",
            "tiffreadencodedtile",
            "ireadblock",
        )
    )


# =============================================================================== stack container
@dataclass
class MultiSensorStack:
    """Co-registered optical + SAR cubes for one field, with masks and provenance."""

    aoi: FieldAOI
    geobox: GeoBox
    target_date: pd.Timestamp
    optical: xr.Dataset
    sar: xr.Dataset
    field_mask: np.ndarray
    interior_mask: np.ndarray
    context_mask: np.ndarray
    provenance: dict[str, Any] = field(default_factory=dict)

    @property
    def pixel_area_m2(self) -> float:
        return abs(self.geobox.affine.a * self.geobox.affine.e)

    # ------------------------------------------------------------------ persistence
    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp.nc")
        meta = xr.Dataset(
            {
                "field_mask": (("y", "x"), self.field_mask.astype("uint8")),
                "interior_mask": (("y", "x"), self.interior_mask.astype("uint8")),
                "context_mask": (("y", "x"), self.context_mask.astype("uint8")),
            },
            attrs={
                "format_version": STACK_FORMAT_VERSION,
                "aoi": json.dumps(self.aoi.to_feature()),
                "geobox_affine": json.dumps(list(self.geobox.affine)[:6]),
                "geobox_crs": str(self.geobox.crs),
                "geobox_shape": json.dumps(list(self.geobox.shape)),
                "target_date": self.target_date.isoformat(),
                "provenance": json.dumps(self.provenance, default=str),
            },
        )
        meta.to_netcdf(tmp, group="meta", mode="w", engine="h5netcdf")
        for name, ds in (("optical", self.optical), ("sar", self.sar)):
            _encode_for_netcdf(ds).to_netcdf(
                tmp,
                group=name,
                mode="a",
                engine="h5netcdf",
                encoding={v: {"zlib": True, "complevel": 4} for v in ds.data_vars},
            )
        tmp.replace(path)

    @classmethod
    def load(cls, path: Path) -> MultiSensorStack:
        meta = xr.open_dataset(path, group="meta", engine="h5netcdf").load()
        optical = _decode_from_netcdf(xr.open_dataset(path, group="optical", engine="h5netcdf").load())
        sar = _decode_from_netcdf(xr.open_dataset(path, group="sar", engine="h5netcdf").load())
        if int(meta.attrs.get("format_version", 0)) != STACK_FORMAT_VERSION:
            raise ValueError("cached stack format is outdated")
        aoi = FieldAOI.from_geojson(json.loads(meta.attrs["aoi"]))
        a = json.loads(meta.attrs["geobox_affine"])
        geobox = GeoBox(tuple(json.loads(meta.attrs["geobox_shape"])), Affine(*a), meta.attrs["geobox_crs"])
        return cls(
            aoi=aoi,
            geobox=geobox,
            target_date=pd.Timestamp(meta.attrs["target_date"]),
            optical=optical,
            sar=sar,
            field_mask=meta["field_mask"].values.astype(bool),
            interior_mask=meta["interior_mask"].values.astype(bool),
            context_mask=meta["context_mask"].values.astype(bool),
            provenance=json.loads(meta.attrs["provenance"]),
        )


def _encode_for_netcdf(ds: xr.Dataset) -> xr.Dataset:
    out = ds.copy()
    bools = [v for v in out.data_vars if out[v].dtype == bool]
    for v in bools:
        out[v] = out[v].astype("uint8")
    for c in list(out.coords):
        if out[c].dtype == bool:
            out = out.assign_coords({c: out[c].astype("uint8")})
            bools.append(f"coord:{c}")
    out.attrs = {k: (json.dumps(v) if isinstance(v, dict | list) else v) for k, v in out.attrs.items()}
    out.attrs["bool_vars"] = json.dumps(bools)
    if "spatial_ref" in out.coords:
        out = out.drop_vars("spatial_ref")
    return out


def _decode_from_netcdf(ds: xr.Dataset) -> xr.Dataset:
    bools = json.loads(ds.attrs.pop("bool_vars", "[]"))
    for v in bools:
        if v.startswith("coord:"):
            c = v.split(":", 1)[1]
            ds = ds.assign_coords({c: ds[c].astype(bool)})
        else:
            ds[v] = ds[v].astype(bool)
    return ds


# =============================================================================== fetcher
class MultiSensorFetcher:
    """Search, load, mask and cache co-registered Sentinel-2 + Sentinel-1 stacks for fields."""

    def __init__(self, settings: EvenFieldSettings | None = None, config: FetchConfig | None = None) -> None:
        self.settings = settings or get_settings()
        self.config = config or FetchConfig()
        configure_gdal()
        self.client = pystac_client.Client.open(self.settings.stac_url, modifier=planetary_computer.sign_inplace)

    # ------------------------------------------------------------------ orchestration
    def fetch(self, aoi: FieldAOI, target_date: str | pd.Timestamp, use_cache: bool = True) -> MultiSensorStack:
        target = pd.Timestamp(target_date).normalize()
        cfg = self.config
        key = aoi.cache_key(target.isoformat(), cfg.fingerprint(), STACK_FORMAT_VERSION)
        cache_path = self.settings.cache_dir / f"stack_{key}.nc"
        if use_cache and cache_path.exists():
            try:
                stack = MultiSensorStack.load(cache_path)
                log.info("loaded cached multi-sensor stack %s", cache_path.name)
                return stack
            except Exception as exc:
                log.warning("cache %s unreadable (%s); refetching", cache_path.name, exc)

        geobox = aoi.geobox(cfg.resolution, cfg.buffer_m)
        field_mask = aoi.field_mask(geobox)
        interior = aoi.interior_mask(geobox)
        context = aoi.context_ring_mask(geobox)
        end = target + pd.Timedelta(hours=23, minutes=59)
        s1_start = target - pd.Timedelta(days=cfg.history_days)
        s2_start = target - pd.Timedelta(days=max(cfg.history_days, cfg.optical_lookback_days))
        log.info(
            "field '%s': %.1f ha (%.1f acres), grid %s @ %.0f m, EPSG:%d",
            aoi.name,
            aoi.area_ha,
            aoi.area_acres,
            geobox.shape,
            cfg.resolution,
            aoi.utm_epsg,
        )

        t0 = time.perf_counter()
        s2_items = self.search_s2(aoi, s2_start, end)
        optical = self.load_s2(s2_items, geobox, aoi, field_mask)
        t_opt = time.perf_counter() - t0
        log.info("Sentinel-2: %d products -> %d solar days in %.1f s", len(s2_items), optical.sizes["time"], t_opt)

        t1 = time.perf_counter()
        sar, s1_meta = self.load_s1(aoi, geobox, field_mask, s1_start, end)
        t_sar = time.perf_counter() - t1
        log.info(
            "Sentinel-1 (%s): %d acquisitions on %d tracks in %.1f s",
            s1_meta["source"],
            sar.sizes["time"],
            len(s1_meta["tracks"]),
            t_sar,
        )

        provenance = {
            "created_utc": pd.Timestamp.utcnow().isoformat(),
            "stac_url": self.settings.stac_url,
            "fetch_config": asdict(cfg),
            "s2": {
                "collection": self.settings.s2_collection,
                "n_products": len(s2_items),
                "n_solar_days": int(optical.sizes["time"]),
                "tiles": sorted({s2_tile(i) for i in s2_items}),
                "baselines": sorted({f"{s2_baseline(i):05.2f}" for i in s2_items}),
                "platforms": sorted({platform_of(i) for i in s2_items}),
                "window": [s2_start.isoformat(), end.isoformat()],
                "load_seconds": round(t_opt, 1),
            },
            "s1": {**s1_meta, "window": [s1_start.isoformat(), end.isoformat()], "load_seconds": round(t_sar, 1)},
        }
        stack = MultiSensorStack(aoi, geobox, target, optical, sar, field_mask, interior, context, provenance)
        stack.save(cache_path)
        log.info("cached stack -> %s", cache_path)
        return stack

    def fetch_many(
        self, aois: list[FieldAOI], target_date: str | pd.Timestamp, use_cache: bool = True
    ) -> list[MultiSensorStack]:
        """Sequential multi-field fetch: each load stays short, well inside the SAS token lifetime."""
        return [self.fetch(a, target_date, use_cache=use_cache) for a in aois]

    # ------------------------------------------------------------------ Sentinel-2
    @retry(stop=stop_after_attempt(6), wait=wait_exponential(multiplier=3, max=120), reraise=True)
    def search_s2(self, aoi: FieldAOI, start: pd.Timestamp, end: pd.Timestamp) -> list[pystac.Item]:
        search = self.client.search(
            collections=[self.settings.s2_collection],
            intersects=mapping(aoi.geometry),
            datetime=f"{start:%Y-%m-%dT%H:%M:%SZ}/{end:%Y-%m-%dT%H:%M:%SZ}",
            query={"eo:cloud_cover": {"lte": self.config.max_scene_cloud_pct}},
            max_items=None,
        )
        items = list(search.items())
        deduped = dedupe_s2(items)
        if len(deduped) < len(items):
            log.info("Sentinel-2: removed %d duplicate products", len(items) - len(deduped))
        if not deduped:
            raise RuntimeError("no Sentinel-2 L2A products found for the field and window")
        return deduped

    LOAD_CHUNK_ITEMS = 40  # bounded per-call duration, so every chunk finishes well inside a fresh SAS token

    @staticmethod
    def _refresh_tokens_if_short(min_ttl_s: float = 1500.0) -> None:
        """Drop cached SAS tokens with less than ``min_ttl_s`` left, so the next signing fetches a fresh one."""
        from planetary_computer import sas

        for key, tok in list(sas.TOKEN_CACHE.items()):
            if tok.ttl() < min_ttl_s:
                sas.TOKEN_CACHE.pop(key, None)

    @retry(
        retry=retry_if_exception(_retryable_load),
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=2, max=90),
        reraise=True,
    )
    def _odc_load_chunk(
        self, items: list[pystac.Item], bands: tuple[str, ...], geobox: GeoBox, **kw: Any
    ) -> xr.Dataset:
        self._refresh_tokens_if_short()
        _unsign(items)
        try:
            return odc.stac.load(
                items,
                bands=list(bands),
                geobox=geobox,
                chunks=None,
                pool=self.settings.max_workers,
                patch_url=planetary_computer.sign,
                fail_on_error=True,
                **kw,
            )
        except Exception as exc:
            if _is_access_denied(exc) and not getattr(self, "_resigned", False):
                # Token expired mid-load: clear the cache and re-sign once before treating it as access denial.
                from planetary_computer import sas

                sas.TOKEN_CACHE.clear()
                _unsign(items)
                self._resigned = True
                try:
                    return odc.stac.load(
                        items,
                        bands=list(bands),
                        geobox=geobox,
                        chunks=None,
                        pool=self.settings.max_workers,
                        patch_url=planetary_computer.sign,
                        fail_on_error=True,
                        **kw,
                    )
                finally:
                    self._resigned = False
            raise

    def _odc_load(self, items: list[pystac.Item], bands: tuple[str, ...], geobox: GeoBox, **kw: Any) -> xr.Dataset:
        """Load in time-ordered chunks (each freshly signed) and concatenate along time."""
        items = sorted(items, key=lambda i: i.datetime)
        if len(items) <= self.LOAD_CHUNK_ITEMS:
            return self._odc_load_chunk(items, bands, geobox, **kw)
        lon = float(np.mean([shape(i.geometry).centroid.x for i in items[:5]]))
        groups: dict[pd.Timestamp, list[pystac.Item]] = {}
        for it in items:  # never split one solar-day group across chunks
            groups.setdefault(solar_day(pd.Timestamp(it.datetime), lon), []).append(it)
        chunks, cur = [], []
        for _day, grp in sorted(groups.items()):
            if cur and len(cur) + len(grp) > self.LOAD_CHUNK_ITEMS:
                chunks.append(cur)
                cur = []
            cur.extend(grp)
        if cur:
            chunks.append(cur)
        parts = [self._odc_load_chunk(c, bands, geobox, **kw) for c in chunks]
        parts = [pt.drop_vars("spatial_ref") if "spatial_ref" in pt.coords else pt for pt in parts]
        return xr.concat(parts, dim="time").sortby("time")

    def load_s2(self, items: list[pystac.Item], geobox: GeoBox, aoi: FieldAOI, field_mask: np.ndarray) -> xr.Dataset:
        cfg = self.config
        raw = self._odc_load(
            items,
            S2_REFLECTANCE_BANDS + S2_AUX_BANDS,
            geobox,
            groupby="solar_day",
            resampling={"SCL": "nearest", "*": "bilinear"},
            stac_cfg=S2_STAC_CFG,
        )
        lon = aoi.centroid_lonlat[0]
        groups: dict[pd.Timestamp, list[pystac.Item]] = {}
        for it in items:
            groups.setdefault(solar_day(pd.Timestamp(it.datetime), lon), []).append(it)
        times = pd.DatetimeIndex(raw.time.values)
        days = [solar_day(t, lon) for t in times]
        dn_stack = {b: raw[b].values for b in S2_REFLECTANCE_BANDS}
        scl = raw["SCL"].values.astype(np.uint8)
        aot_dn = raw["AOT"].values
        n_t = len(times)
        refl = {b: np.empty(dn_stack[b].shape, dtype=np.float32) for b in S2_REFLECTANCE_BANDS}
        base_valid = np.zeros(scl.shape, dtype=bool)
        meta_rows = []
        buffer_px = round(cfg.cloud_buffer_m / cfg.resolution)
        for i, day in enumerate(days):
            grp = groups.get(day, [])
            baseline = max((s2_baseline(g) for g in grp), default=float("nan"))
            any_nodata = np.zeros(scl.shape[1:], dtype=bool)
            for b in S2_REFLECTANCE_BANDS:
                refl[b][i] = boa_reflectance(dn_stack[b][i], baseline)
                any_nodata |= dn_stack[b][i] == 0
            base_valid[i] = build_s2_valid_mask(scl[i], any_nodata, buffer_px, cfg.edge_trim_px, cfg.include_water)
            meta_rows.append(
                {
                    "scene_ids": ";".join(sorted(g.id for g in grp)),
                    "platform": ",".join(sorted({platform_of(g) for g in grp})),
                    "baseline": baseline,
                    "tile": ",".join(sorted({s2_tile(g) for g in grp})),
                    "tile_cloud_pct": float(np.mean([g.properties.get("eo:cloud_cover", np.nan) for g in grp]))
                    if grp
                    else np.nan,
                }
            )
        aot = np.where(aot_dn > 0, aot_dn.astype(np.float32) / S2_AOT_QUANTIFICATION, np.nan).astype(np.float32)
        haze_px, haze_scene = haze_qa(
            refl["B02"],
            aot,
            base_valid,
            times,
            field_mask,
            cfg.haze_blue_z,
            cfg.haze_blue_min,
            cfg.haze_aot_max,
            cfg.haze_window_days,
        )
        valid = base_valid & ~haze_px & ~haze_scene[:, None, None]
        n_field = max(int(field_mask.sum()), 1)
        clear = np.array([valid[i][field_mask].sum() / n_field for i in range(n_t)], dtype=np.float32)
        coverage = np.array(
            [(~np.isnan(refl["B04"][i]))[field_mask].sum() / n_field for i in range(n_t)], dtype=np.float32
        )
        meta = pd.DataFrame(meta_rows)
        coords = {
            "time": times,
            "y": raw.y.values,
            "x": raw.x.values,
            "scene_ids": ("time", meta["scene_ids"].to_numpy(dtype=str)),
            "platform": ("time", meta["platform"].to_numpy(dtype=str)),
            "baseline": ("time", meta["baseline"].to_numpy(dtype=np.float32)),
            "tile": ("time", meta["tile"].to_numpy(dtype=str)),
            "tile_cloud_pct": ("time", meta["tile_cloud_pct"].to_numpy(dtype=np.float32)),
            "clear_fraction": ("time", clear),
            "field_coverage": ("time", coverage),
            "haze_scene": ("time", haze_scene),
        }
        data_vars = {b: (("time", "y", "x"), refl[b]) for b in S2_REFLECTANCE_BANDS}
        data_vars.update(
            {
                "aot": (("time", "y", "x"), aot),
                "scl": (("time", "y", "x"), scl),
                "valid": (("time", "y", "x"), valid),
                "haze": (("time", "y", "x"), haze_px),
            }
        )
        ds = xr.Dataset(data_vars, coords=coords)
        ds.attrs.update(
            reflectance="BOA surface reflectance; (DN-1000)/1e4 for baseline>=4.0, else DN/1e4",
            valid_scl_classes=str(sorted(set(SCL_VALID_LAND) | ({SCL_WATER} if cfg.include_water else set()))),
            crs=str(geobox.crs),
        )
        return ds

    # ------------------------------------------------------------------ Sentinel-1
    @retry(stop=stop_after_attempt(6), wait=wait_exponential(multiplier=3, max=120), reraise=True)
    def search_s1(self, aoi: FieldAOI, start: pd.Timestamp, end: pd.Timestamp, collection: str) -> list[pystac.Item]:
        search = self.client.search(
            collections=[collection],
            intersects=mapping(aoi.geometry),
            datetime=f"{start:%Y-%m-%dT%H:%M:%SZ}/{end:%Y-%m-%dT%H:%M:%SZ}",
            max_items=None,
        )
        items = []
        for it in search.items():
            p = it.properties
            pols = {str(x).upper() for x in p.get("sar:polarizations", [])}
            if str(p.get("sar:instrument_mode", "IW")).upper() == "IW" and {"VV", "VH"} <= pols:
                items.append(it)
        return sorted(items, key=lambda i: i.datetime)

    @staticmethod
    def partition_tracks(items: list[pystac.Item]) -> dict[int, list[pystac.Item]]:
        tracks: dict[int, list[pystac.Item]] = {}
        for it in items:
            tracks.setdefault(int(it.properties["sat:relative_orbit"]), []).append(it)
        return tracks

    def load_s1(
        self, aoi: FieldAOI, geobox: GeoBox, field_mask: np.ndarray, start: pd.Timestamp, end: pd.Timestamp
    ) -> tuple[xr.Dataset, dict[str, Any]]:
        source = self.config.s1_source
        if source in ("auto", "rtc"):
            try:
                return self._load_s1_from(aoi, geobox, field_mask, start, end, "rtc")
            except Exception as exc:
                if source == "rtc" or not _is_access_denied(exc):
                    raise
                log.warning("Sentinel-1 RTC access refused (%s); switching to GRD calibration fallback", exc)
        return self._load_s1_from(aoi, geobox, field_mask, start, end, "grd")

    def _load_s1_from(
        self, aoi: FieldAOI, geobox: GeoBox, field_mask: np.ndarray, start: pd.Timestamp, end: pd.Timestamp, kind: str
    ) -> tuple[xr.Dataset, dict[str, Any]]:
        cfg = self.config
        collection = self.settings.s1_rtc_collection if kind == "rtc" else self.settings.s1_grd_collection
        items = self.search_s1(aoi, start, end, collection)
        tracks = {t: its for t, its in self.partition_tracks(items).items() if len(its) >= cfg.min_scenes_per_track}
        if not tracks:
            raise RuntimeError(f"no Sentinel-1 track has >= {cfg.min_scenes_per_track} scenes over the field")
        lon = aoi.centroid_lonlat[0]
        incidence = self.track_incidence(aoi, tracks, end)
        layers = []
        track_meta: dict[str, Any] = {}
        for track, t_items in sorted(tracks.items()):
            if kind == "rtc":
                ds = self._odc_load(
                    t_items,
                    S1_BANDS,
                    geobox,
                    groupby="solar_day",
                    resampling="bilinear",
                    stac_cfg=S1_RTC_STAC_CFG,
                    dtype="float32",
                )
                ds = ds[list(S1_BANDS)]
            else:
                ds = load_grd_gamma0(t_items, geobox, aoi)
            for b in S1_BANDS:
                arr = ds[b].values.astype(np.float32)
                arr[(arr <= 0) | ~np.isfinite(arr) | (arr == S1_RTC_NODATA)] = np.nan
                ds[b] = (("time", "y", "x"), arr)
            times = pd.DatetimeIndex(ds.time.values)
            n_field = max(int(field_mask.sum()), 1)
            cov = np.array([np.isfinite(ds["vv"].values[i])[field_mask].sum() / n_field for i in range(len(times))])
            keep = cov >= cfg.min_s1_field_coverage
            day_groups: dict[pd.Timestamp, list[pystac.Item]] = {}
            for it in t_items:
                day_groups.setdefault(solar_day(pd.Timestamp(it.datetime), lon), []).append(it)
            scene_ids = [";".join(sorted(i.id for i in day_groups.get(solar_day(t, lon), []))) for t in times]
            plats = [",".join(sorted({platform_of(i) for i in day_groups.get(solar_day(t, lon), [])})) for t in times]
            state = str(t_items[0].properties.get("sat:orbit_state", "unknown")).lower()
            ds = ds.assign_coords(
                track=("time", np.full(len(times), track, dtype=np.int32)),
                orbit_state=("time", np.array([state] * len(times), dtype=str)),
                platform=("time", np.array(plats, dtype=str)),
                scene_ids=("time", np.array(scene_ids, dtype=str)),
                incidence_deg=("time", np.full(len(times), incidence[track][0], dtype=np.float32)),
                field_coverage=("time", cov.astype(np.float32)),
            ).isel(time=np.where(keep)[0])
            if "spatial_ref" in ds.coords:
                ds = ds.drop_vars("spatial_ref")
            layers.append(ds)
            track_meta[str(track)] = {
                "orbit_state": state,
                "n_items": len(t_items),
                "n_acquisitions": int(keep.sum()),
                "dropped_partial_coverage": int((~keep).sum()),
                "incidence_deg": round(incidence[track][0], 2),
                "incidence_method": incidence[track][1],
                "platforms": sorted({platform_of(i) for i in t_items}),
            }
        sar = xr.concat(layers, dim="time").sortby("time")
        sar.attrs["sar_source"] = (
            "sentinel-1-rtc (Catalyst terrain-flattened gamma0, linear power, Microsoft Planetary Computer, CC BY 4.0)"
            if kind == "rtc"
            else layers[0].attrs.get("sar_source", "sentinel-1-grd")
        )
        meta = {"source": kind, "collection": collection, "tracks": track_meta, "n_items": len(items)}
        return sar, meta

    def track_incidence(
        self, aoi: FieldAOI, tracks: dict[int, list[pystac.Item]], end: pd.Timestamp
    ) -> dict[int, tuple[float, str]]:
        """Ellipsoid incidence at the field centroid for each track, from a recent GRD annotation."""
        lon, lat = aoi.centroid_lonlat
        out: dict[int, tuple[float, str]] = {}
        for track, t_items in tracks.items():
            recent = t_items[-1]
            grd_item = None
            try:
                s = self.client.search(
                    collections=[self.settings.s1_grd_collection],
                    intersects={"type": "Point", "coordinates": [lon, lat]},
                    datetime=f"{(pd.Timestamp(recent.datetime) - timedelta(days=2)):%Y-%m-%dT%H:%M:%SZ}/"
                    f"{(pd.Timestamp(recent.datetime) + timedelta(days=2)):%Y-%m-%dT%H:%M:%SZ}",
                    max_items=10,
                )
                cands = [i for i in s.items() if int(i.properties.get("sat:relative_orbit", -1)) == track]
                if cands:
                    grd_item = cands[0]
            except Exception as exc:
                log.warning("GRD search for track %d failed: %s", track, exc)
            if grd_item is not None:
                out[track] = track_incidence_deg(grd_item, lon, lat)
            else:
                from evenfield.ingestion.s1_grd_calibration import footprint_incidence_deg

                out[track] = (footprint_incidence_deg(recent, lon, lat), "footprint cross-track interpolation")
            log.info("track %d: incidence %.2f deg (%s)", track, out[track][0], out[track][1])
        return out


def items_footprint_contains(items: list[pystac.Item], aoi: FieldAOI) -> list[bool]:
    """Whether each item's footprint fully contains the field (diagnostics and AOI vetting)."""
    return [shape(i.geometry).contains(aoi.geometry) for i in items]
