"""Shared time design and fetch configuration for the Phase 2 dataset.

* **Calibration year (2023-10-01 to 2024-09-30):** only used to fit per-pixel SAR change-detection
  references (dry/wet percentiles) and the incidence slope beta. Using a period that precedes the
  dataset window means no future information enters the features (leakage-free normalisation).
* **Dataset window (2024-10-01 to 2026-04-15):** Rabi 2024-25, Kharif 2025 and Rabi 2025-26. It ends
  before Sentinel-1D entered operations (17 Apr 2026), so the radar record is single-platform
  (Sentinel-1A) with no cross-calibration discontinuity.
"""

from __future__ import annotations

import pandas as pd

from evenfield.ingestion.multisensor_fetcher import FetchConfig

CALIBRATION_START = pd.Timestamp("2023-10-01")
CALIBRATION_END = pd.Timestamp("2024-09-30")
DATASET_START = pd.Timestamp("2024-10-01")
DATASET_END = pd.Timestamp("2026-04-15")
FORECAST_LEAD_DAYS = 7

PHASE2_FETCH_CONFIG = FetchConfig(
    optical_lookback_days=150,
    history_days=int((DATASET_END - CALIBRATION_START).days) + 2,
    buffer_m=200.0,
    min_scenes_per_track=10,
)
