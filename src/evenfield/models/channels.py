"""Tensor-store constants without PyTorch: the time epoch, the channel layouts, the store paths and the quantile levels.

The replay, the scheduler, the joint samples and the farms pipeline need these but never the network, so they import
from here and their worker processes do not load PyTorch (about 1 GB of memory each on Windows).
``evenfield.models.tensor_store`` and ``evenfield.models.st_fusion_net`` re-export them unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from evenfield.core.config import PROJECT_ROOT

QUANTILES = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
EPOCH = pd.Timestamp("2023-01-01")  # float32 day offsets from here keep sub-minute precision

OPT_CHANNELS = ("ndvi", "ndmi", "ndre", "msavi2", "ndmi_resid", "valid_frac")
SAR_CHANNELS = ("vv_db", "vh_db", "ssm", "tau2", "soil40_db", "valid_frac")
DAILY_CHANNELS = (
    "ndvi_asof",
    "fc",
    "kcb",
    "dr_det",
    "ks_det",
    "etc_det",
    "dp_det",
    "irr_det",
    "taw",
    "irr_event",
    "ponded",
    "dr_rain",
    "ks_rain",
    "etc_rain",
    "rezone_det",
)
WEATHER_CHANNELS = ("et0", "et0_open_meteo", "vpd", "precip", "u2", "rh_min", "tmax", "tmin")
FORECAST_CHANNELS = ("et0_fc", "vpd_fc", "precip_fc", "tmax_fc", "tmin_fc")
STATIC_CHANNELS = ("theta_fc", "theta_wp", "taw_mm_per_m", "rew_mm", "tew_mm", "sand", "silt", "clay", "lat", "lon")

OC = {c: i for i, c in enumerate(OPT_CHANNELS)}
SC = {c: i for i, c in enumerate(SAR_CHANNELS)}
DC = {c: i for i, c in enumerate(DAILY_CHANNELS)}
WC = {c: i for i, c in enumerate(WEATHER_CHANNELS)}
FC = {c: i for i, c in enumerate(FORECAST_CHANNELS)}


@dataclass(frozen=True)
class StoreConfig:
    sites_dir: Path = PROJECT_ROOT / "data" / "phase2" / "sites"
    manifest: Path = PROJECT_ROOT / "data" / "phase2" / "manifest.json"
    out_dir: Path = PROJECT_ROOT / "data" / "phase3"
    patch_px: int = 4
    interior_patches: int = 32
    chip_patches: int = 8
    history_days: int = 60
    daily_hist_days: int = 21
    lead_days: int = 7
    max_opt: int = 24
    max_sar: int = 24
    min_hist_clear: float = 0.05  # optical dates with (almost) no clear pixel never enter a history
    min_clear_target: float = 0.3  # Phase 2 ``min_clear_for_residual``: NDMI-residual targets need a usable scene
    min_valid_frac: float = 0.5  # an optical patch token needs at least half its pixels clear

    @property
    def tensor_dir(self) -> Path:
        return self.out_dir / "tensors"
