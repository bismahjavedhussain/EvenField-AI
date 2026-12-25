"""Crop profiles, and what each crop looks like in a season's NDVI (docs/crops/DECISIONS.md C03, C05).

* :func:`profile`: a crop's season and where its NDVI peak is looked for; the intervals that turn its phenology into
  sowing, maturity and the replay window; the holdout model that replays it; the planner assumptions it overrides.
  It reads ``configs/crops.yaml``.
* :func:`crop_shape` and :func:`crop_like`: whether NDVI time series look like the crop this season. They take one
  farm's mean series or every patch of a site at once, with time on axis 0 and NaN for cloud.
  - Wheat (docs/farms/DECISIONS.md M14): a full canopy in February and no second green-up in early April.
  - Cotton: still young in May, already green in early July (rice and autumn maize are bare then, after
    transplanting or sowing), a peak of at least 0.6 between July and October, and still green in September (a long
    season).
  - Autumn maize: bare in early July, a peak of at least 0.6 between mid-August and mid-November, and harvested (low
    again) by late November.

  NDVI shape alone does not separate autumn maize from rice: both are bare in early July and peak in September or
  October. The crop map's radar flood test does that (``physics/crop_typing.py``), so maize farms need both tests.
  - Rice: the same shape, and the crop map's rice class (its radar transplanting flood).
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from functools import cache
from typing import Any

import numpy as np
import pandas as pd
import yaml

from evenfield.core.config import PROJECT_ROOT

CROPS_YAML = PROJECT_ROOT / "configs" / "crops.yaml"

# wheat in Rabi 2025-26 (docs/farms/DECISIONS.md, M14)
WHEAT_FEB_NDVI = 0.5  # median clear-sky NDVI in February at or above this
REGREEN_NDVI = 0.2  # the 1-15 April maximum more than this above the March minimum: a second crop
# cotton and autumn maize in Kharif 2025 (docs/crops/DECISIONS.md C05), from the crop map's cotton, maize and rice
# patches: median NDVI in early July 0.56 for cotton against 0.09 for rice and 0.14 for maize
COTTON_MAY_MAX = 0.40  # median NDVI in May at most this: sown in April or May, not a perennial or a late Rabi crop
COTTON_JUL_MIN = 0.35  # median 1-20 July at least this: established before rice is transplanted or maize sown
COTTON_SEP_MIN = 0.45  # median September at least this: a long season
MAIZE_JUL_MAX = 0.30  # median 1-20 July at most this: bare before autumn maize is sown (15 July to 15 August)
MAIZE_LATE_MAX = 0.45  # median 15-30 November at most this: harvested
PEAK_MIN = 0.6  # the season's peak NDVI at least this, for both
# rice in Kharif 2025 (C11): the same NDVI shape as autumn maize (bare and flooded at transplanting in early July, a
# peak in September or October, harvested by late November); the crop map's radar flood test tells the two apart
RICE_JUL_MAX = 0.30
RICE_LATE_MAX = 0.45


@dataclass(frozen=True)
class CropProfile:
    name: str
    crop_code: int  # physics/crop_typing.py CROP_CODES
    season_id: str
    season_name: str
    start: pd.Timestamp
    end: pd.Timestamp
    peak_window: tuple[pd.Timestamp, pd.Timestamp]
    fallback_emergence: str  # used, and flagged, when the farm's NDVI shows no clear season
    fallback_peak: str
    sowing_before_emergence: int
    maturity_after_peak: int
    replay_before_emergence: int
    holdout_run: str  # data/phase3/runs/<run>/pi_fusion: a model that never saw this season (C02)
    holdout_label: str
    assumptions: dict[str, dict[str, Any]]  # name -> value, range, rationale, source
    fao56: str = ""  # the physics/fao56_evapotranspiration.py CROPS entry; "" keeps the crop map's own classes
    policies: tuple[str, ...] = ()  # the policies replayed; () = all of them
    paddy: dict[str, dict[str, Any]] | None = None  # a flooded rice paddy's balance and rules (C10)

    @property
    def whole_farm(self) -> bool:
        """Every patch of the farm carries this crop's FAO-56 parameters over its season, not the crop map's class
        (inside a bunded paddy every patch is flooded together)."""
        return bool(self.fao56)

    def paddy_values(self, texture: str | None = None) -> dict[str, float] | None:
        """The paddy's values, a per-texture value resolved for the soil (its "default" otherwise)."""
        if self.paddy is None:
            return None
        out = {}
        for k, e in self.paddy.items():
            v = e["value"]
            out[k] = float(v.get(texture, v["default"]) if isinstance(v, dict) else v)
        return out

    def assumption_overrides(self, province: str) -> dict[str, Any]:
        """The planner assumptions this crop sets, a per-province value resolved for the farm's province."""
        return {k: _for_province(e["value"], province) for k, e in self.assumptions.items()}

    def assumption_notes(self, province: str) -> dict[str, dict[str, Any]]:
        """Range, rationale and source of each value this crop sets, for the farm's assumptions file."""
        return {
            k: {"range": _for_province(e.get("range"), province), "rationale": e["rationale"], "source": e["source"]}
            for k, e in self.assumptions.items()
        }


def _for_province(v: Any, province: str) -> Any:
    """A per-province value ({Punjab: ..., Sindh: ...}) for the province; the first one where it has none."""
    if isinstance(v, dict):
        return v[province] if province in v else next(iter(v.values()))
    return v


@cache
def profiles() -> dict[str, CropProfile]:
    raw = yaml.safe_load(CROPS_YAML.read_text(encoding="utf-8"))
    out = {}
    for name, p in raw.items():
        s, iv = p["season"], p["intervals"]
        out[name] = CropProfile(
            name=name,
            crop_code=int(p["crop_code"]),
            season_id=s["id"],
            season_name=s["name"],
            start=pd.Timestamp(s["start"]),
            end=pd.Timestamp(s["end"]),
            peak_window=(pd.Timestamp(p["peak_window"][0]), pd.Timestamp(p["peak_window"][1])),
            fallback_emergence=str(p["fallback"]["emergence"]),
            fallback_peak=str(p["fallback"]["peak"]),
            sowing_before_emergence=int(iv["sowing_before_emergence"]),
            maturity_after_peak=int(iv["maturity_after_peak"]),
            replay_before_emergence=int(iv["replay_before_emergence"]),
            holdout_run=str(p["holdout_run"]),
            holdout_label=str(p["holdout_label"]),
            assumptions=dict(p.get("assumptions") or {}),
            fao56=str(p.get("fao56") or ""),
            policies=tuple(p.get("policies") or ()),
            paddy=p.get("paddy"),
        )
    return out


def profile(crop: str) -> CropProfile:
    known = profiles()
    if crop not in known:
        raise KeyError(f"no crop profile for {crop!r}; configs/crops.yaml has {sorted(known)}")
    return known[crop]


# ---------------------------------------------------------------------- what each crop looks like in its NDVI
def _agg(dates: pd.DatetimeIndex, ndvi: np.ndarray, fn, a: str, b: str) -> np.ndarray:
    x = ndvi[(dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b))]
    if not len(x):
        return np.full(ndvi.shape[1:], np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return fn(x, axis=0)


def wheat_shape(dates: pd.DatetimeIndex, ndvi: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """February median NDVI and April regreening (1-15 April maximum less the March minimum); time is axis 0.

    NaN marks cloudy observations; a window with no clear observation gives NaN.
    """
    feb = _agg(dates, ndvi, np.nanmedian, "2026-02-01", "2026-02-28")
    regreen = _agg(dates, ndvi, np.nanmax, "2026-04-01", "2026-04-15") - _agg(
        dates, ndvi, np.nanmin, "2026-03-01", "2026-03-31"
    )
    return feb, regreen


def is_wheat_like(feb: np.ndarray, regreen: np.ndarray) -> np.ndarray:
    """A full February canopy and no April regreening; a missing February counts as not wheat-like."""
    return (feb >= WHEAT_FEB_NDVI) & ~(regreen > REGREEN_NDVI)


def crop_shape(crop: str, dates: pd.DatetimeIndex, ndvi: np.ndarray) -> dict[str, np.ndarray]:
    """The NDVI features the crop's test reads, for one series or many (time on axis 0)."""
    if crop == "wheat":
        feb, regreen = wheat_shape(dates, ndvi)
        return {"feb_ndvi": feb, "april_regreen": regreen}
    if crop == "cotton":
        return {
            "may_ndvi": _agg(dates, ndvi, np.nanmedian, "2025-05-01", "2025-05-31"),
            "jul_ndvi": _agg(dates, ndvi, np.nanmedian, "2025-07-01", "2025-07-20"),
            "sep_ndvi": _agg(dates, ndvi, np.nanmedian, "2025-09-01", "2025-09-30"),
            "jul_oct_peak_ndvi": _agg(dates, ndvi, np.nanmax, "2025-07-01", "2025-10-31"),
        }
    if crop in ("maize", "rice"):
        return {
            "jul_ndvi": _agg(dates, ndvi, np.nanmedian, "2025-07-01", "2025-07-20"),
            "aug_nov_peak_ndvi": _agg(dates, ndvi, np.nanmax, "2025-08-15", "2025-11-15"),
            "late_nov_ndvi": _agg(dates, ndvi, np.nanmedian, "2025-11-15", "2025-11-30"),
        }
    raise KeyError(f"no NDVI shape for {crop!r}")


def crop_like(crop: str, dates: pd.DatetimeIndex, ndvi: np.ndarray) -> np.ndarray:
    """Whether the series look like the crop this season. A test window with no clear observation fails, except
    wheat's April window, as before (a missing April counts as no second crop)."""
    f = crop_shape(crop, dates, ndvi)
    if crop == "wheat":
        return is_wheat_like(f["feb_ndvi"], f["april_regreen"])
    with np.errstate(invalid="ignore"):
        if crop == "cotton":
            return (
                (f["may_ndvi"] <= COTTON_MAY_MAX)
                & (f["jul_ndvi"] >= COTTON_JUL_MIN)
                & (f["sep_ndvi"] >= COTTON_SEP_MIN)
                & (f["jul_oct_peak_ndvi"] >= PEAK_MIN)
            )
        if crop == "rice":
            return (
                (f["jul_ndvi"] <= RICE_JUL_MAX)
                & (f["aug_nov_peak_ndvi"] >= PEAK_MIN)
                & (f["late_nov_ndvi"] <= RICE_LATE_MAX)
            )
        return (
            (f["jul_ndvi"] <= MAIZE_JUL_MAX)
            & (f["aug_nov_peak_ndvi"] >= PEAK_MIN)
            & (f["late_nov_ndvi"] <= MAIZE_LATE_MAX)
        )
