"""One farm's static context (in-field patches, geometry, simulator inputs) and its model state on a day.

:class:`FarmStatic` gathers what does not change from day to day: the in-field 40 m patches of the model's
32 x 32 interior, their positions in the site cube's patch grid, the patch polygons, and the FAO-56 inputs
restricted to those patches. :class:`DayState` holds what the model says on one issue day: the
conformalised depletion quantiles per lead and patch, the state estimate dr0, TAW and RAW, and the forecast
as issued (ET0, rain for leads 1-7). It is read from a saved v1 analysis (the pilot week) or produced by a
:class:`~evenfield.engine.field_forecast.FieldForecaster` (the season replay).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from affine import Affine
from shapely.geometry import Polygon

from evenfield.core.config import PROJECT_ROOT
from evenfield.decision.simulator import FieldInputs, load_field_inputs
from evenfield.models.tensor_store import EPOCH, FC

FIELDS_DIR = PROJECT_ROOT / "data" / "phase4" / "fields"
PILOT_ID = "jaranwala-pilot-farm-0618b68018"
INTERIOR = 32


@dataclass
class FarmStatic:
    field_id: str
    inp: FieldInputs  # in-field patches only
    rc: np.ndarray  # (P, 2) row, col in the model interior
    in_field: np.ndarray  # (32, 32) bool
    patch_transform: Affine  # 40 m patch grid of the interior (UTM)
    utm_epsg: int
    tensors: Path
    site_nc: Path

    @property
    def n_patch(self) -> int:
        return len(self.rc)

    def patch_polygons(self) -> list[Polygon]:
        tr = self.patch_transform
        return [Polygon([tr * (c, r), tr * (c + 1, r), tr * (c + 1, r + 1), tr * (c, r + 1)]) for r, c in self.rc]

    def patch_centres(self) -> np.ndarray:
        tr = self.patch_transform
        return np.array([tr * (c + 0.5, r + 0.5) for r, c in self.rc])

    def patch_areas_m2(self) -> np.ndarray:
        return np.full(self.n_patch, abs(self.patch_transform.a * self.patch_transform.e))

    def forecast_as_issued(self, t0: str | pd.Timestamp) -> np.ndarray:
        """(7, 2) ET0 and rain issued on t0 for leads 1-7 (Open-Meteo Previous Runs, ECMWF IFS)."""
        z = np.load(self.tensors)
        day = (pd.Timestamp(t0) - EPOCH).days
        i = int(np.where(z["day_t"] == day)[0][0])
        return np.stack([z["forecast"][i + lead, lead - 1, [FC["et0_fc"], FC["precip_fc"]]] for lead in range(1, 8)])


def load_farm(field_id: str = PILOT_ID, work_dir: Path = FIELDS_DIR, analysis_t0: str = "2026-03-10") -> FarmStatic:
    root = Path(work_dir) / field_id
    meta = json.loads((root / f"analysis_{analysis_t0}.json").read_text(encoding="utf-8"))
    a = np.load(root / f"analysis_{analysis_t0}.npz")
    in_field = a["in_field"].astype(bool)
    site_nc = root / "sites" / f"{field_id}.nc"
    tensors = root / "tensors" / f"{field_id}.npz"
    full = load_field_inputs(site_nc, tensors)
    pr0, pc0 = (int(v) for v in np.load(tensors)["patch_origin"])
    ny, nx = full.grid_shape
    rows, cols = np.where(in_field)
    mask = np.zeros(ny * nx, dtype=bool)
    mask[(rows + pr0) * nx + (cols + pc0)] = True
    order = np.argsort((rows + pr0) * nx + (cols + pc0))  # subset keeps the cube's flat order
    rc = np.stack([rows, cols], axis=1)[order]
    return FarmStatic(
        field_id=field_id,
        inp=full.subset(mask),
        rc=rc,
        in_field=in_field,
        patch_transform=Affine(*meta["patch_transform"]),
        utm_epsg=int(meta["utm_epsg"]),
        tensors=tensors,
        site_nc=site_nc,
    )


@dataclass
class DayState:
    t0: str
    t0_idx: int  # row in the simulator inputs
    issue_day: int  # days since the tensor epoch
    forecast: np.ndarray  # (7, 2)
    q: dict[str, np.ndarray]  # mode -> (7 leads, P, 7 quantiles), conformalised depletion (mm)
    dr0: np.ndarray  # (P,)
    taw: np.ndarray  # (P,)
    raw: np.ndarray  # (P,)
    source: str


def day_state_from_analysis(farm: FarmStatic, t0: str = "2026-03-10") -> DayState:
    """The saved v1 analysis of the deployed ensemble (forecast and no-irrigation modes)."""
    a = np.load(farm.site_nc.parents[1] / f"analysis_{t0}.npz")
    r, c = farm.rc[:, 0], farm.rc[:, 1]
    q = {mode: a[f"dr_q_{mode}"][:, r, c, :] for mode in ("forecast", "no_irrigation")}
    return DayState(
        t0=t0,
        t0_idx=farm.inp.day_index(t0),
        issue_day=(pd.Timestamp(t0) - EPOCH).days,
        forecast=farm.forecast_as_issued(t0),
        q=q,
        dr0=a["dr0"][r, c],
        taw=a["taw"][r, c],
        raw=a["raw"][r, c],
        source="v1 deployed ensemble (4 fold models, cross-conformal), saved analysis",
    )


def day_state_from_forecast(farm: FarmStatic, fc, plan_q: dict[str, np.ndarray] | None = None) -> DayState:
    """From a :class:`~evenfield.engine.field_forecast.FieldForecast` (any model, any issue day)."""
    r, c = farm.rc[:, 0], farm.rc[:, 1]
    q = {mode: v[:, r, c, :] for mode, v in fc.dr_q.items()}
    for name, v in (plan_q or {}).items():
        q[name] = v[:, r, c, :]
    return DayState(
        t0=fc.t0,
        t0_idx=farm.inp.day_index(fc.t0),
        issue_day=(pd.Timestamp(fc.t0) - EPOCH).days,
        forecast=farm.forecast_as_issued(fc.t0),
        q=q,
        dr0=fc.dr0[r, c],
        taw=fc.taw[r, c],
        raw=fc.raw[r, c],
        source=str(fc.meta.get("variant", "model")),
    )
