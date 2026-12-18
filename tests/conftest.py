"""Shared fixtures for the EvenField AI test suite."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(42)


@pytest.fixture
def pilot_geojson() -> Path:
    return ROOT / "configs" / "aoi" / "punjab_pilot_farm.geojson"
