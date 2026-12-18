"""Sentinel-1 GRD annotation parsing and our own Level-1 calibration chain (RTC fallback).

Two roles:

1. **Incidence angles for the RTC path.** RTC assets carry no angle layer, so the ellipsoid incidence
   angle is interpolated at the field from the 210-point geolocation grid in the matching GRD
   product annotation. On Planetary Computer the ``schema-product-*`` asset points at the *RFI*
   annotation (``annotation/rfi/rfi-iw-vv.xml``); the main annotation lives at the standard SAFE
   path ``annotation/iw-vv.xml``, which we derive. Cross-check: sigma0 = beta0 sin(theta), so
   theta = asin((A_beta / A_sigma)^2) from the calibration LUTs.

2. **GRD fallback when RTC is unavailable.** Radiometric calibration with thermal-noise removal,
   sigma0 = max(DN^2 - N, 0) / A_sigma^2 (ESA, Radiometric Calibration of S-1 Level-1 Products,
   ESA-EOPG-CSCOP-TN-0002). Geocoding inverts the product GCPs so each 10 m target pixel maps to a
   fractional radar (line, sample), and calibrated intensity is bilinearly sampled in radar geometry.
   sigma0 is converted to gamma0 with the ellipsoid incidence angle. Terrain flattening is not
   applied (acceptable on flat alluvial plains such as Faisalabad); this is recorded in provenance.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Literal

import httpx
import numpy as np
import pandas as pd
import planetary_computer
import pystac
import rasterio
import xarray as xr
from odc.geo.geobox import GeoBox
from scipy import ndimage
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator, RegularGridInterpolator
from tenacity import retry, stop_after_attempt, wait_exponential

from evenfield.core.gdal_env import rio_env
from evenfield.core.geometry import FieldAOI
from evenfield.core.logging import get_logger

log = get_logger(__name__)

AnnotationKind = Literal["product", "calibration", "noise"]
IW_SCENE_INCIDENCE_RANGE = (30.7, 46.2)  # observed near/far range over Punjab IW GRD scenes


# --------------------------------------------------------------------------- XML access
def annotation_href(item: pystac.Item, kind: AnnotationKind, pol: str = "vv") -> str:
    """URL of a GRD annotation file; derives the main product annotation from the RFI asset path."""
    if kind == "calibration":
        return item.assets[f"schema-calibration-{pol}"].href
    if kind == "noise":
        return item.assets[f"schema-noise-{pol}"].href
    href = item.assets[f"schema-product-{pol}"].href
    if "/rfi/rfi-" in href:
        href = href.replace("/rfi/rfi-", "/")
    return href


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, max=20), reraise=True)
def fetch_xml(href: str, timeout_s: float = 60.0) -> ET.Element:
    signed = planetary_computer.sign(href)
    with httpx.Client(timeout=timeout_s) as client:
        response = client.get(signed)
        response.raise_for_status()
    return ET.fromstring(response.content)


def _floats(text: str | None) -> np.ndarray:
    return np.array([float(v) for v in (text or "").split()], dtype=np.float64)


# --------------------------------------------------------------------------- geolocation grid
@dataclass
class GeolocationGrid:
    line: np.ndarray
    pixel: np.ndarray
    lat: np.ndarray
    lon: np.ndarray
    incidence_deg: np.ndarray

    def incidence_at(self, lon: float | np.ndarray, lat: float | np.ndarray) -> np.ndarray:
        """Ellipsoid incidence angle interpolated (linearly, nearest outside the hull) at lon/lat."""
        pts = np.column_stack([self.lon, self.lat])
        lin = LinearNDInterpolator(pts, self.incidence_deg)
        val = np.asarray(lin(lon, lat), dtype=np.float64)
        if np.any(~np.isfinite(val)):
            near = NearestNDInterpolator(pts, self.incidence_deg)
            val = np.where(np.isfinite(val), val, near(lon, lat))
        return val

    def incidence_at_radar(self, line: np.ndarray, pixel: np.ndarray) -> np.ndarray:
        pts = np.column_stack([self.line, self.pixel])
        val = LinearNDInterpolator(pts, self.incidence_deg)(line, pixel)
        if np.any(~np.isfinite(val)):
            val = np.where(np.isfinite(val), val, NearestNDInterpolator(pts, self.incidence_deg)(line, pixel))
        return np.asarray(val, dtype=np.float64)


def parse_geolocation_grid(root: ET.Element) -> GeolocationGrid:
    pts = root.findall(".//geolocationGridPoint")
    if not pts:
        raise ValueError("annotation has no geolocationGridPoint elements (is this the RFI file?)")
    get = lambda tag: np.array([float(p.findtext(tag)) for p in pts])  # noqa: E731
    return GeolocationGrid(get("line"), get("pixel"), get("latitude"), get("longitude"), get("incidenceAngle"))


# --------------------------------------------------------------------------- calibration / noise LUTs
@dataclass
class CalibrationLUT:
    lines: np.ndarray  # (L,)
    pixels: np.ndarray  # (P,)
    sigma: np.ndarray  # (L, P)
    beta: np.ndarray
    gamma: np.ndarray

    def interpolate(self, name: Literal["sigma", "beta", "gamma"], line: np.ndarray, pixel: np.ndarray) -> np.ndarray:
        interp = RegularGridInterpolator(
            (self.lines, self.pixels), getattr(self, name), bounds_error=False, fill_value=None
        )
        return interp(np.column_stack([np.ravel(line), np.ravel(pixel)])).reshape(np.shape(line))

    def incidence_deg(self, line: np.ndarray, pixel: np.ndarray) -> np.ndarray:
        """theta = asin((A_beta / A_sigma)^2), from sigma0 = beta0 * sin(theta)."""
        ratio = self.interpolate("beta", line, pixel) / self.interpolate("sigma", line, pixel)
        return np.degrees(np.arcsin(np.clip(ratio**2, 0.0, 1.0)))


def parse_calibration(root: ET.Element) -> CalibrationLUT:
    vecs = root.findall(".//calibrationVector")
    if not vecs:
        raise ValueError("no calibrationVector elements")
    lines = np.array([float(v.findtext("line")) for v in vecs])
    ref_px = _floats(vecs[0].findtext("pixel"))

    def table(tag: str) -> np.ndarray:
        rows = []
        for v in vecs:
            px, vals = _floats(v.findtext("pixel")), _floats(v.findtext(tag))
            rows.append(vals if px.shape == ref_px.shape and np.allclose(px, ref_px) else np.interp(ref_px, px, vals))
        return np.vstack(rows)

    order = np.argsort(lines)
    return CalibrationLUT(
        lines[order], ref_px, table("sigmaNought")[order], table("betaNought")[order], table("gamma")[order]
    )


@dataclass
class NoiseLUT:
    range_lines: np.ndarray
    range_pixels: np.ndarray
    range_lut: np.ndarray  # (L, P)
    azimuth_blocks: list[tuple[int, int, int, int, np.ndarray, np.ndarray]]  # (l0, l1, p0, p1, lines, lut)

    def interpolate(self, line: np.ndarray, pixel: np.ndarray) -> np.ndarray:
        rng = RegularGridInterpolator(
            (self.range_lines, self.range_pixels), self.range_lut, bounds_error=False, fill_value=None
        )
        flat_l, flat_p = np.ravel(line), np.ravel(pixel)
        noise = rng(np.column_stack([flat_l, flat_p]))
        if self.azimuth_blocks:
            az = np.ones_like(noise)
            for l0, l1, p0, p1, lines, lut in self.azimuth_blocks:
                sel = (flat_l >= l0) & (flat_l <= l1) & (flat_p >= p0) & (flat_p <= p1)
                if sel.any():
                    az[sel] = np.interp(flat_l[sel], lines, lut) if lines.size > 1 else lut[0]
            noise = noise * az
        return noise.reshape(np.shape(line))


def parse_noise(root: ET.Element) -> NoiseLUT:
    rvecs = root.findall(".//noiseRangeVector")
    if not rvecs:
        raise ValueError("no noiseRangeVector elements")
    lines = np.array([float(v.findtext("line")) for v in rvecs])
    ref_px = _floats(rvecs[0].findtext("pixel"))
    rows = []
    for v in rvecs:
        px, vals = _floats(v.findtext("pixel")), _floats(v.findtext("noiseRangeLut"))
        rows.append(vals if px.shape == ref_px.shape and np.allclose(px, ref_px) else np.interp(ref_px, px, vals))
    order = np.argsort(lines)
    blocks = []
    for v in root.findall(".//noiseAzimuthVector"):
        try:
            blocks.append(
                (
                    int(v.findtext("firstAzimuthLine")),
                    int(v.findtext("lastAzimuthLine")),
                    int(v.findtext("firstRangeSample")),
                    int(v.findtext("lastRangeSample")),
                    _floats(v.findtext("line")),
                    _floats(v.findtext("noiseAzimuthLut")),
                )
            )
        except (TypeError, ValueError):
            continue
    return NoiseLUT(lines[order], ref_px, np.vstack(rows)[order], blocks)


# --------------------------------------------------------------------------- incidence for RTC tracks
def track_incidence_deg(grd_item: pystac.Item, lon: float, lat: float, pol: str = "vv") -> tuple[float, str]:
    """Incidence angle at (lon, lat) for the track of ``grd_item``; returns (degrees, method)."""
    try:
        grid = parse_geolocation_grid(fetch_xml(annotation_href(grd_item, "product", pol)))
        return float(grid.incidence_at(lon, lat)), "GRD annotation geolocation grid"
    except Exception as exc:  # network or format problems: fall back, never fail the pipeline
        log.warning("annotation incidence lookup failed for %s (%s); using footprint estimate", grd_item.id, exc)
        return footprint_incidence_deg(grd_item, lon, lat), "footprint cross-track interpolation"


def footprint_incidence_deg(item: pystac.Item, lon: float, lat: float) -> float:
    """Approximate incidence from the field's cross-track position inside the scene footprint.

    S1 is right-looking: on ascending passes near range is the western edge, on descending
    passes the eastern edge. Linear in ground range between the IW near and far angles.
    """
    from shapely.geometry import shape

    geom = shape(item.geometry)
    minx, _, maxx, _ = geom.bounds
    frac = (lon - minx) / max(maxx - minx, 1e-9)
    if str(item.properties.get("sat:orbit_state", "")).lower().startswith("desc"):
        frac = 1.0 - frac
    near, far = IW_SCENE_INCIDENCE_RANGE
    return float(near + np.clip(frac, 0.0, 1.0) * (far - near))


# --------------------------------------------------------------------------- GRD fallback loader
def _grd_scene_gamma0(item: pystac.Item, pol: str, geobox: GeoBox, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """Calibrated, noise-corrected gamma0 (linear) for one GRD slice sampled onto ``geobox``."""
    href = planetary_computer.sign(item.assets[pol].href)
    cal = parse_calibration(fetch_xml(annotation_href(item, "calibration", pol)))
    noise = parse_noise(fetch_xml(annotation_href(item, "noise", pol)))
    grid = parse_geolocation_grid(fetch_xml(annotation_href(item, "product", pol)))
    with rio_env(), rasterio.open(href) as src:
        gcps, _ = src.gcps
        if not gcps:
            raise ValueError(f"{item.id} has no GCPs")
        g_lon = np.array([g.x for g in gcps])
        g_lat = np.array([g.y for g in gcps])
        g_row = np.array([g.row for g in gcps])
        g_col = np.array([g.col for g in gcps])
        to_row = LinearNDInterpolator(np.column_stack([g_lon, g_lat]), g_row)
        to_col = LinearNDInterpolator(np.column_stack([g_lon, g_lat]), g_col)
        rows = to_row(lon, lat)
        cols = to_col(lon, lat)
        out = np.full(geobox.shape, np.nan, dtype=np.float32)
        ok = np.isfinite(rows) & np.isfinite(cols)
        if not ok.any():
            return out
        r0 = max(int(np.floor(np.nanmin(rows))) - 2, 0)
        c0 = max(int(np.floor(np.nanmin(cols))) - 2, 0)
        r1 = min(int(np.ceil(np.nanmax(rows))) + 3, src.height)
        c1 = min(int(np.ceil(np.nanmax(cols))) + 3, src.width)
        if r1 <= r0 or c1 <= c0:
            return out
        window = rasterio.windows.Window(c0, r0, c1 - c0, r1 - r0)
        dn = src.read(1, window=window).astype(np.float64)
    ll, pp = np.meshgrid(np.arange(r0, r1, dtype=np.float64), np.arange(c0, c1, dtype=np.float64), indexing="ij")
    a_sigma = cal.interpolate("sigma", ll, pp)
    n = noise.interpolate(ll, pp)
    sigma0 = np.maximum(dn**2 - n, 0.0) / np.maximum(a_sigma**2, 1e-12)
    sigma0[dn <= 0] = np.nan
    sampled = ndimage.map_coordinates(sigma0, [rows[ok] - r0, cols[ok] - c0], order=1, mode="constant", cval=np.nan)
    theta = grid.incidence_at_radar(rows[ok], cols[ok])
    gamma0 = sampled / np.cos(np.radians(theta))
    gamma0[gamma0 <= 0] = np.nan
    out[ok] = gamma0.astype(np.float32)
    return out


def load_grd_gamma0(
    items: list[pystac.Item], geobox: GeoBox, aoi: FieldAOI, pols: tuple[str, ...] = ("vv", "vh")
) -> xr.Dataset:
    """Calibrate and geocode GRD slices of one track onto ``geobox``, one layer per solar day."""
    ys, xs = geobox.shape
    affine = geobox.affine
    cx = affine.c + (np.arange(xs) + 0.5) * affine.a
    cy = affine.f + (np.arange(ys) + 0.5) * affine.e
    gx, gy = np.meshgrid(cx, cy)
    lon, lat = aoi.to_lonlat(gx, gy)
    by_day: dict[pd.Timestamp, list[pystac.Item]] = {}
    for it in items:
        by_day.setdefault(pd.Timestamp(it.datetime).tz_localize(None).normalize(), []).append(it)
    times, layers = [], {p: [] for p in pols}
    for _day, day_items in sorted(by_day.items()):
        for pol in pols:
            stack = []
            for it in day_items:
                try:
                    stack.append(_grd_scene_gamma0(it, pol, geobox, lon, lat))
                except Exception as exc:
                    log.warning("GRD calibration failed for %s %s: %s", it.id, pol, exc)
            if stack:
                with np.errstate(invalid="ignore"):
                    layers[pol].append(np.nanmean(np.stack(stack), axis=0).astype(np.float32))
            else:
                layers[pol].append(np.full(geobox.shape, np.nan, dtype=np.float32))
        times.append(min(pd.Timestamp(i.datetime).tz_localize(None) for i in day_items))
    ds = xr.Dataset(
        {p: (("time", "y", "x"), np.stack(layers[p])) for p in pols},
        coords={"time": pd.DatetimeIndex(times), "y": cy, "x": cx},
    )
    ds.attrs["sar_source"] = (
        "sentinel-1-grd (EvenField calibration: sigma0 LUT + thermal noise, GCP geocoding, ellipsoid gamma0; no terrain flattening)"
    )
    return ds
