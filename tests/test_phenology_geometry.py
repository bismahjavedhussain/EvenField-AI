"""Phenology reconstruction and field geometry."""

import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Polygon

from evenfield.core.geometry import AOIError, FieldAOI, utm_epsg_for
from evenfield.physics.phenology import extract_phenology, growing_degree_days, whittaker_smooth


# ----------------------------------------------------------------------------- phenology
def _double_logistic(t):
    return 0.15 + 0.7 * (1 / (1 + np.exp(-(t - 55) / 8)) - 1 / (1 + np.exp(-(t - 150) / 6)))


def test_whittaker_upper_envelope_resists_cloud_dips(rng):
    days = pd.date_range("2025-10-15", "2026-03-15", freq="5D")
    t = np.arange(len(days)) * 5.0
    y = _double_logistic(t) + rng.normal(0, 0.015, t.size)
    y[rng.choice(t.size, 5, replace=False)] -= 0.25
    sm = whittaker_smooth(days, y, lam=200)
    truth = _double_logistic(((sm.index - days[0]) / pd.Timedelta(days=1)).to_numpy())
    assert float(np.median(np.abs(sm.to_numpy() - truth))) < 0.03


def test_extract_phenology_dates_stage_and_gdd():
    grid = pd.date_range("2025-10-01", periods=161, freq="D")
    t = np.arange(len(grid), dtype=float)
    smooth = pd.Series(0.15 + 0.7 * np.exp(-(((t - 140) / 45) ** 2)), index=grid)
    tmax = pd.Series(20.0, index=grid)
    tmin = pd.Series(8.0, index=grid)
    ph = extract_phenology(smooth, grid[-1], tmax, tmin)
    assert abs((ph.peak - grid[140]).days) <= 1
    assert abs((ph.green_up - grid[83]).days) <= 2
    assert ph.stage.startswith("grain fill")
    assert ph.gdd_since_green_up == pytest.approx(14.0 * ((grid[-1] - ph.green_up).days + 1), rel=1e-9)


def test_rising_canopy_is_vegetative():
    grid = pd.date_range("2025-11-01", periods=90, freq="D")
    smooth = pd.Series(np.linspace(0.15, 0.8, 90), index=grid)
    assert extract_phenology(smooth, grid[-1]).stage.startswith("vegetative")


def test_gdd_never_negative():
    gdd = growing_degree_days(pd.Series([-5.0, 10.0]), pd.Series([-10.0, 0.0]))
    assert gdd.tolist() == [0.0, 5.0]


# ----------------------------------------------------------------------------- geometry
def test_utm_zone_selection_including_mena_transfer():
    assert utm_epsg_for(73.47, 31.22) == 32643  # Faisalabad
    assert utm_epsg_for(55.30, 25.20) == 32640  # UAE
    assert utm_epsg_for(-58.4, -34.6) == 32721  # southern hemisphere


def test_pilot_aoi_area_grid_and_masks(pilot_geojson):
    aoi = FieldAOI.from_geojson(pilot_geojson)
    assert aoi.utm_epsg == 32643
    assert aoi.area_ha == pytest.approx(17.96, abs=0.05)
    gb = aoi.geobox(10.0, 300.0)
    assert gb.affine.a == 10 and gb.affine.c % 10 == 0 and gb.affine.f % 10 == 0
    mask = aoi.field_mask(gb)
    assert mask.sum() * 100 / 1e4 == pytest.approx(aoi.area_ha, rel=0.03)
    interior = aoi.interior_mask(gb)
    assert interior.sum() < mask.sum() and not (interior & ~mask).any()
    assert not (aoi.context_ring_mask(gb) & mask).any()


def test_invalid_geometry_is_repaired():
    bowtie = Polygon([(73.47, 31.22), (73.475, 31.225), (73.475, 31.22), (73.47, 31.225)])
    assert not bowtie.is_valid
    assert FieldAOI(bowtie).geometry.is_valid


def test_tiny_and_projected_geometries_are_rejected():
    tiny = Polygon([(73.47, 31.22), (73.4702, 31.22), (73.4702, 31.2202), (73.47, 31.2202)])
    with pytest.raises(AOIError):
        FieldAOI(tiny)
    with pytest.raises(AOIError):
        FieldAOI(Polygon([(350000, 3455000), (350500, 3455000), (350500, 3455500)]))


def test_cache_key_is_stable_and_parameter_sensitive(pilot_geojson):
    aoi = FieldAOI.from_geojson(pilot_geojson)
    assert aoi.cache_key("2026-03-10", 1) == aoi.cache_key("2026-03-10", 1)
    assert aoi.cache_key("2026-03-10", 1) != aoi.cache_key("2026-03-11", 1)


def test_previous_green_crop_at_window_start_is_not_the_peak():
    # Kharif crop still green in early October (NDVI 0.92), harvested to bare soil, then Rabi wheat peaking at 0.85.
    grid = pd.date_range("2025-10-11", periods=151, freq="D")
    t = np.arange(len(grid), dtype=float)
    previous = 0.92 * np.exp(-((t / 18.0) ** 2))
    wheat = 0.15 + 0.70 * np.exp(-(((t - 128) / 40) ** 2))
    smooth = pd.Series(np.maximum(previous, wheat), index=grid)
    ph = extract_phenology(smooth, grid[-1])
    assert abs((ph.peak - grid[128]).days) <= 1
    assert ph.green_up is not None and ph.green_up > grid[30]
