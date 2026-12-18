"""Live end-to-end ingestion against Microsoft Planetary Computer (run with: pytest -m network)."""

import numpy as np
import pytest

from evenfield.core.config import EvenFieldSettings
from evenfield.core.geometry import FieldAOI
from evenfield.ingestion.multisensor_fetcher import FetchConfig, MultiSensorFetcher


@pytest.mark.network
def test_live_multisensor_fetch_is_coregistered_and_physical(tmp_path, pilot_geojson):
    settings = EvenFieldSettings(cache_dir=tmp_path, output_dir=tmp_path)
    cfg = FetchConfig(optical_lookback_days=30, history_days=30, min_scenes_per_track=1)
    stack = MultiSensorFetcher(settings, cfg).fetch(FieldAOI.from_geojson(pilot_geojson), "2026-03-10", use_cache=False)
    assert stack.optical.sizes["time"] >= 3
    assert stack.sar.sizes["time"] >= 3
    assert np.array_equal(stack.optical.x.values, stack.sar.x.values)
    assert np.array_equal(stack.optical.y.values, stack.sar.y.values)
    refl = stack.optical["B04"].values[stack.optical["valid"].values]
    assert np.nanpercentile(refl, 1) >= 0.0 and np.nanpercentile(refl, 99) <= 1.0
    assert set(stack.sar["track"].values.tolist()) == {100, 107, 173}
    assert all(
        t["incidence_method"] == "GRD annotation geolocation grid" for t in stack.provenance["s1"]["tracks"].values()
    )
