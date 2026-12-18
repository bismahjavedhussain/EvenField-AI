"""Spectral indices against hand-computed values (formulas verified in docs/PROBLEM_AND_CLAIMS.md)."""

import numpy as np
import pytest

from evenfield.physics import spectral_indices as si

BANDS = ("B02", "B03", "B04", "B05", "B08", "B8A", "B11", "B12")


def test_ndvi_known_value():
    assert si.ndvi(np.array([0.5]), np.array([0.1]))[0] == pytest.approx(0.4 / 0.6, rel=1e-6)


def test_savi_known_value_with_l_half():
    assert si.savi(np.array([0.5]), np.array([0.1]))[0] == pytest.approx(1.5 * 0.4 / 1.1, rel=1e-6)


def test_msavi2_closed_form():
    assert si.msavi2(np.array([0.5]), np.array([0.1]))[0] == pytest.approx((2 - np.sqrt(0.8)) / 2, rel=1e-6)


def test_ndre_and_ndmi_are_normalised_differences():
    assert si.ndre(np.array([0.45]), np.array([0.15]))[0] == pytest.approx(0.3 / 0.6, rel=1e-6)
    assert si.ndmi(np.array([0.4]), np.array([0.2]))[0] == pytest.approx(0.2 / 0.6, rel=1e-6)


def test_ndmi_equals_msi_transform_so_msi_is_redundant():
    nir, swir = np.array([0.4]), np.array([0.2])
    msi = swir / nir
    assert si.ndmi(nir, swir)[0] == pytest.approx(((1 - msi) / (1 + msi))[0], rel=1e-6)


def test_salinity_and_brightness_indices():
    assert si.salinity_index(np.array([0.04]), np.array([0.09]))[0] == pytest.approx(0.06, rel=1e-6)
    assert si.brightness_index(np.array([0.3]), np.array([0.4]))[0] == pytest.approx(0.5, rel=1e-6)


def test_zero_denominator_and_nan_propagate_as_nan():
    out = si.ndvi(np.array([0.0, np.nan, 0.3]), np.array([0.0, 0.1, np.nan]))
    assert np.isnan(out).all()


def test_compute_all_returns_every_registered_index(rng):
    bands = {b: rng.uniform(0.01, 0.5, (4, 5)).astype("float32") for b in BANDS}
    out = si.compute_all(bands)
    assert set(out) == set(si.INDEX_SPECS)
    assert all(v.dtype == np.float32 and v.shape == (4, 5) for v in out.values())
    for k in ("ndvi", "ndmi", "ndre"):
        assert np.nanmax(np.abs(out[k])) <= 1.0


def test_index_specs_record_effective_resolution():
    assert si.INDEX_SPECS["ndre"].effective_resolution_m == 20
    assert si.INDEX_SPECS["ndmi"].effective_resolution_m == 20
    assert si.INDEX_SPECS["ndvi"].effective_resolution_m == 10
