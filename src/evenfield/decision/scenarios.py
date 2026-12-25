"""Scenario inputs for the season replay (v2, WP6).

**S04: no Sentinel-2 in December and January.** It removes optical information from the planner only; the truth
keeps the field's real canopy. For the planner and the model:
1. Optical scenes dated inside the gap get zero clear fraction, so the model's histories skip them.
2. As-of NDVI holds the last clear value before the gap (the bare-soil scene of 30 Nov 2025) until the first
   clear scene after it, and effective cover, crop height and Kcb are recomputed from it with the Phase 2
   builder's own functions.
3. The FAO-56 reanalysis channels the model reads (``dr_det``, ``taw`` and the rest) are re-run over the whole
   record with that degraded canopy.

The modified field record is written under ``data/v2/scenarios/S04`` (the v1 cache is untouched), and the
planner's simulator inputs carry the same degraded canopy.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from evenfield.core.config import PROJECT_ROOT
from evenfield.decision.farm import FarmStatic
from evenfield.decision.simulator import FieldInputs, load_field_inputs
from evenfield.models.tensor_store import DC, EPOCH
from evenfield.physics.fao56_evapotranspiration import (
    CROPS,
    canopy_height,
    density_coefficient_kcb,
    dual_kc_water_balance,
    fraction_cover_from_ndvi,
)

SCEN_DIR = PROJECT_ROOT / "data" / "v2" / "scenarios"


def degrade_canopy(full: FieldInputs, ndvi_asof: np.ndarray, gap_start: int, gap_end: int) -> FieldInputs:
    """Hold as-of NDVI from the day before the gap through ``gap_end`` (exclusive); recompute fc, height and Kcb."""
    ndvi = ndvi_hold(ndvi_asof, gap_start, gap_end)
    fc = fraction_cover_from_ndvi(ndvi)
    h = canopy_height(fc, full.params["h_max_m"])
    kcb = density_coefficient_kcb(fc, h, CROPS["generic"], full.u2[:, None], full.rh_min[:, None])
    kcb[~np.isfinite(ndvi)] = np.nan
    return replace(full, kcb=kcb, fc=fc, h=h)


def reanalysis(inp: FieldInputs) -> tuple[np.ndarray, ...]:
    """The Phase 2 balances (detected irrigation and rain only) over the whole record, as the builder runs them."""
    common = {
        "param_arrays": inp.params,
        "season_id": inp.season_id,
    }
    rain = dual_kc_water_balance(
        inp.days,
        inp.et0,
        inp.precip,
        inp.kcb,
        inp.fc,
        inp.h,
        None,
        inp.soil,
        inp.u2,
        inp.rh_min,
        scenario="rain-only",
        **common,
    )
    det = dual_kc_water_balance(
        inp.days,
        inp.et0,
        inp.precip,
        inp.kcb,
        inp.fc,
        inp.h,
        None,
        inp.soil,
        inp.u2,
        inp.rh_min,
        irrigation_events=inp.events,
        scenario="detected",
        ponded=inp.ponded,
        **common,
    )
    return det, rain


def make_s04(farm: FarmStatic, start: str = "2025-12-01", end: str = "2026-01-31") -> tuple[Path, FieldInputs]:
    """Write the S04 field record and return (work_dir for the forecaster, planner simulator inputs)."""
    fid = farm.field_id
    src_root = farm.site_nc.parents[1]
    work = SCEN_DIR / "S04"
    dst = work / fid
    (dst / "tensors").mkdir(parents=True, exist_ok=True)
    (dst / "sites").mkdir(parents=True, exist_ok=True)
    if not (dst / "sites" / farm.site_nc.name).exists():
        shutil.copy(farm.site_nc, dst / "sites" / farm.site_nc.name)
    shutil.copy(src_root / "manifest.json", dst / "manifest.json")
    for f in ("field.json",):
        if (src_root / f).exists():
            shutil.copy(src_root / f, dst / f)
    z = dict(np.load(farm.tensors))
    t0, t1 = (pd.Timestamp(start) - EPOCH).days, (pd.Timestamp(end) - EPOCH).days
    in_gap = (z["opt_t"] >= t0) & (z["opt_t"] < t1 + 1)
    z["opt_clear"] = np.where(in_gap, 0.0, z["opt_clear"]).astype(z["opt_clear"].dtype)
    after = z["opt_t"][(z["opt_t"] >= t1 + 1) & (z["opt_clear"] >= 0.8)]
    resume = float(after.min()) if len(after) else float(t1 + 1)

    full = load_field_inputs(farm.site_nc, farm.tensors)
    day_t = (full.days - EPOCH).days.to_numpy()
    gs = int(np.searchsorted(day_t, t0))
    ge = int(np.searchsorted(day_t, resume))
    import h5py

    with h5py.File(farm.site_nc, "r") as f:
        ndvi_asof = f["daily_patch"]["ndvi_asof"][:].astype(np.float64).reshape(len(full.days), -1)
    degraded = degrade_canopy(full, ndvi_asof, gs, ge)
    det, rain = reanalysis(degraded)
    degraded = replace(degraded, dr_det=det.dr, taw_det=det.taw)

    # write the degraded channels into the model tensors (interior 32 x 32 patches)
    pr0, pc0 = (int(v) for v in z["patch_origin"])
    ny, nx = full.grid_shape
    rows, cols = np.meshgrid(np.arange(32) + pr0, np.arange(32) + pc0, indexing="ij")
    flat = (rows * nx + cols).ravel()
    daily = z["daily"].astype(np.float32)
    nd = daily.shape[0]
    # the tensors' daily rows coincide with the cube's days
    assert nd == len(full.days)
    sub = lambda a: a[:, flat].reshape(nd, 32, 32)  # noqa: E731
    channels = {
        "ndvi_asof": sub(ndvi_hold(ndvi_asof, gs, ge)),
        "fc": sub(degraded.fc),
        "kcb": sub(degraded.kcb),
        "dr_det": sub(det.dr),
        "ks_det": sub(det.ks),
        "etc_det": sub(det.etc_adj),
        "dp_det": sub(det.deep_percolation),
        "irr_det": sub(det.irrigation),
        "taw": sub(det.taw),
        "dr_rain": sub(rain.dr),
        "ks_rain": sub(rain.ks),
        "etc_rain": sub(rain.etc_adj),
        "rezone_det": sub(det.rezone),
    }
    for name, arr in channels.items():
        daily[..., DC[name]] = arr
    z["daily"] = daily.astype(np.float16)
    np.savez_compressed(dst / "tensors" / farm.tensors.name, **z)
    (work / "S04.json").write_text(
        json.dumps({"gap": [start, end], "resume_day": resume, "masked_scenes": int(in_gap.sum())}), encoding="utf-8"
    )
    planner = degraded.subset(np.isin(np.arange(ny * nx), [(r + pr0) * nx + (c + pc0) for r, c in farm.rc]))
    return work, planner


def ndvi_hold(ndvi_asof: np.ndarray, gs: int, ge: int) -> np.ndarray:
    out = ndvi_asof.copy()
    out[gs:ge] = out[gs - 1]
    return out
