"""Ingestion logic without network: BOA offset, SCL masking, dedupe, item schemas, haze QA, annotations."""

import xml.etree.ElementTree as ET
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pystac
import pytest

from evenfield.ingestion import multisensor_fetcher as mf
from evenfield.ingestion import s1_grd_calibration as grd


def _item(item_id, dt, props, geom=None):
    geom = geom or {"type": "Point", "coordinates": [73.47, 31.22]}
    return pystac.Item(id=item_id, geometry=geom, bbox=[73.47, 31.22, 73.47, 31.22], datetime=dt, properties=props)


# ----------------------------------------------------------------------------- Sentinel-2
def test_boa_reflectance_is_keyed_on_processing_baseline():
    dn = np.array([2000, 0, 500], dtype=np.uint16)
    new = mf.boa_reflectance(dn, 5.12)
    old = mf.boa_reflectance(dn, 3.00)
    assert new[0] == pytest.approx(0.1) and old[0] == pytest.approx(0.2)
    assert np.isnan(new[1]) and new[2] == 0.0


def test_reprocessed_pre_2022_scene_gets_the_offset():
    # A 2021 acquisition reprocessed at baseline 04.00 carries BOA_ADD_OFFSET; the date is irrelevant.
    assert mf.boa_reflectance(np.array([2000], dtype=np.uint16), 4.00)[0] == pytest.approx(0.1)


def test_scl_valid_mask_rules():
    scl = np.full((9, 9), 4, np.uint8)
    scl[4, 4] = 9  # cloud high probability
    scl[0, :] = 6  # water
    scl[8, 0] = 7  # unclassified
    scl[8, 8] = 2  # cast shadows
    nodata = np.zeros((9, 9), bool)
    v = mf.build_s2_valid_mask(scl, nodata, cloud_buffer_px=1, edge_trim_px=0, include_water=False)
    assert not v[3:6, 3:6].any()
    assert not v[0].any() and not v[8, 0] and not v[8, 8]
    assert v[2, 2]
    assert mf.build_s2_valid_mask(scl, nodata, 0, 0, include_water=True)[0, 3]


def test_swath_edge_trimming():
    scl = np.full((9, 9), 5, np.uint8)
    nodata = np.zeros((9, 9), bool)
    nodata[:, :2] = True
    v = mf.build_s2_valid_mask(scl, nodata, 0, edge_trim_px=2, include_water=False)
    assert not v[:, :4].any() and v[:, 4:].all()


def test_dedupe_keeps_highest_baseline_then_latest_generation():
    dt = datetime(2022, 2, 24, 5, 46, 41, tzinfo=UTC)
    a = _item(
        "S2A_MSIL2A_20220224T054641_N0400_R048_T43RCQ_20220224T080000",
        dt,
        {"s2:mgrs_tile": "43RCQ", "s2:processing_baseline": "04.00"},
    )
    b = _item(
        "S2A_MSIL2A_20220224T054641_N0510_R048_T43RCQ_20230601T000000",
        dt,
        {"s2:mgrs_tile": "43RCQ", "s2:processing_baseline": "05.10"},
    )
    c = _item(
        "S2A_MSIL2A_20220224T054641_N0510_R048_T43RCQ_20230901T000000",
        dt,
        {"s2:mgrs_tile": "43RCQ", "s2:processing_baseline": "05.10", "s2:generation_time": "2023-09-01T00:00:00Z"},
    )
    out = mf.dedupe_s2([a, b, c])
    assert [i.id for i in out] == [c.id]


def test_both_planetary_computer_item_schemas_are_parsed():
    dt = datetime(2026, 12, 3, 5, 46, tzinfo=UTC)
    old = _item("x", dt, {"s2:mgrs_tile": "43RCQ", "platform": "Sentinel-2B"})
    new = _item("y", dt, {"grid:code": "MGRS-43RCQ", "platform": "sentinel-2c"})
    mgrs = _item("z", dt, {"mgrs:utm_zone": 43, "mgrs:latitude_band": "R", "mgrs:grid_square": "CQ"})
    assert mf.s2_tile(old) == mf.s2_tile(new) == mf.s2_tile(mgrs) == "43RCQ"
    assert mf.platform_of(old) == "sentinel-2b"
    from_id = _item("S2B_MSIL2A_20260315T054639_N0512_R048_T43RCQ_20260315T092334", dt, {})
    assert mf.s2_baseline(from_id) == pytest.approx(5.12)


def test_solar_day_grouping_and_why_s1_needs_per_track_loading():
    assert mf.solar_day(pd.Timestamp("2026-03-05T05:46:00Z"), 73.47) == pd.Timestamp("2026-03-05")
    assert mf.solar_day(pd.Timestamp("2026-03-04T21:00:00Z"), 73.47) == pd.Timestamp("2026-03-05")
    ascending = pd.Timestamp("2026-03-08T13:12:00Z")
    descending = pd.Timestamp("2026-03-08T01:08:00Z")
    assert mf.solar_day(ascending, 73.47) == mf.solar_day(descending, 73.47)


def test_haze_qa_flags_bright_outlier_and_hazy_scene(rng):
    t, y, x = 12, 6, 6
    times = pd.date_range("2026-01-01", periods=t, freq="5D")
    blue = rng.normal(0.05, 0.003, (t, y, x)).astype("float32")
    blue[6, 2, 2] = 0.30
    aot = np.full((t, y, x), 0.3, "float32")
    aot[9] = 1.2
    pixel, scene = mf.haze_qa(blue, aot, np.ones((t, y, x), bool), times, np.ones((y, x), bool))
    assert pixel[6, 2, 2] and pixel.sum() == 1
    assert scene[9] and scene.sum() == 1


# ----------------------------------------------------------------------------- Sentinel-1 annotations
ANNOTATION_XML = """<product><geolocationGrid><geolocationGridPointList count="4">
<geolocationGridPoint><line>0</line><pixel>0</pixel><latitude>31.0</latitude><longitude>73.0</longitude><incidenceAngle>30.0</incidenceAngle></geolocationGridPoint>
<geolocationGridPoint><line>0</line><pixel>100</pixel><latitude>31.0</latitude><longitude>74.0</longitude><incidenceAngle>46.0</incidenceAngle></geolocationGridPoint>
<geolocationGridPoint><line>100</line><pixel>0</pixel><latitude>32.0</latitude><longitude>73.0</longitude><incidenceAngle>30.0</incidenceAngle></geolocationGridPoint>
<geolocationGridPoint><line>100</line><pixel>100</pixel><latitude>32.0</latitude><longitude>74.0</longitude><incidenceAngle>46.0</incidenceAngle></geolocationGridPoint>
</geolocationGridPointList></geolocationGrid></product>"""

CAL_XML = """<calibration><calibrationVectorList count="2">
<calibrationVector><line>0</line><pixel>0 100</pixel><sigmaNought>500 500</sigmaNought><betaNought>400 400</betaNought><gamma>450 450</gamma><dn>400 400</dn></calibrationVector>
<calibrationVector><line>100</line><pixel>0 100</pixel><sigmaNought>500 500</sigmaNought><betaNought>400 400</betaNought><gamma>450 450</gamma><dn>400 400</dn></calibrationVector>
</calibrationVectorList></calibration>"""

NOISE_XML = """<noise><noiseRangeVectorList count="2">
<noiseRangeVector><line>0</line><pixel>0 100</pixel><noiseRangeLut>10 20</noiseRangeLut></noiseRangeVector>
<noiseRangeVector><line>100</line><pixel>0 100</pixel><noiseRangeLut>10 20</noiseRangeLut></noiseRangeVector>
</noiseRangeVectorList><noiseAzimuthVectorList count="1"><noiseAzimuthVector>
<firstAzimuthLine>0</firstAzimuthLine><firstRangeSample>0</firstRangeSample><lastAzimuthLine>100</lastAzimuthLine>
<lastRangeSample>100</lastRangeSample><line>0 100</line><noiseAzimuthLut>1.0 2.0</noiseAzimuthLut>
</noiseAzimuthVector></noiseAzimuthVectorList></noise>"""


def test_geolocation_grid_incidence_interpolation():
    grid = grd.parse_geolocation_grid(ET.fromstring(ANNOTATION_XML))
    assert float(grid.incidence_at(73.5, 31.5)) == pytest.approx(38.0)
    assert float(grid.incidence_at_radar(np.array([50.0]), np.array([25.0]))[0]) == pytest.approx(34.0)


def test_rfi_asset_is_redirected_to_main_product_annotation():
    it = _item("g", datetime(2026, 3, 8, tzinfo=UTC), {})
    it.add_asset("schema-product-vv", pystac.Asset(href="https://x/SAFE/annotation/rfi/rfi-iw-vv.xml"))
    assert grd.annotation_href(it, "product") == "https://x/SAFE/annotation/iw-vv.xml"


def test_rfi_file_is_rejected_by_the_grid_parser():
    with pytest.raises(ValueError):
        grd.parse_geolocation_grid(ET.fromstring("<rfi><adsHeader/></rfi>"))


def test_calibration_lut_and_beta_sigma_incidence_identity():
    cal = grd.parse_calibration(ET.fromstring(CAL_XML))
    assert cal.interpolate("sigma", np.array([50.0]), np.array([50.0]))[0] == pytest.approx(500.0)
    theta = cal.incidence_deg(np.array([10.0]), np.array([10.0]))[0]
    assert theta == pytest.approx(np.degrees(np.arcsin((400 / 500) ** 2)))


def test_noise_lut_is_range_times_azimuth():
    noise = grd.parse_noise(ET.fromstring(NOISE_XML))
    assert noise.interpolate(np.array([50.0]), np.array([50.0]))[0] == pytest.approx(15.0 * 1.5)


def test_footprint_incidence_follows_right_looking_geometry():
    geom = {"type": "Polygon", "coordinates": [[[72, 30], [75, 30], [75, 33], [72, 33], [72, 30]]]}
    dt = datetime(2026, 1, 1, tzinfo=UTC)
    asc = _item("a", dt, {"sat:orbit_state": "ascending"}, geom)
    desc = _item("d", dt, {"sat:orbit_state": "descending"}, geom)
    near, far = grd.IW_SCENE_INCIDENCE_RANGE
    assert grd.footprint_incidence_deg(asc, 72.0, 31.5) == pytest.approx(near)
    assert grd.footprint_incidence_deg(desc, 72.0, 31.5) == pytest.approx(far)
    assert grd.footprint_incidence_deg(asc, 73.5, 31.5) == pytest.approx((near + far) / 2)


def test_signed_assets_lose_their_search_time_token():
    """A long load re-signs every chunk: planetary_computer.sign leaves a signed URL as it is, so the search's token
    is dropped first (an expired token refused every read with HTTP 403)."""
    dt = datetime(2026, 1, 1, tzinfo=UTC)
    geom = {"type": "Polygon", "coordinates": [[[72, 30], [73, 30], [73, 31], [72, 31], [72, 30]]]}
    item = _item("s2", dt, {}, geom)
    blob = "https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/43/R/CN/B04_10m.tif"
    item.add_asset("B04", pystac.Asset(href=f"{blob}?st=2026-12-25T11%3A10Z&se=2026-12-26T11%3A55Z&sp=rl&sig=abc"))
    item.add_asset("meta", pystac.Asset(href="https://example.org/metadata.xml?x=1"))
    mf._unsign([item])
    assert item.assets["B04"].href == blob
    assert item.assets["meta"].href == "https://example.org/metadata.xml?x=1"  # not blob storage: untouched
    assert mf._retryable_load(RuntimeError("Read failed. See previous exception for details."))
    assert mf._retryable_load(RuntimeError("TIFFFillTile:Read error at row 1, col 1, tile 36"))
    assert not mf._retryable_load(RuntimeError("HTTP response code: 403"))
