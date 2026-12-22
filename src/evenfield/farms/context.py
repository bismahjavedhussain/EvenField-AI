"""One farm's context: where its data lives, its patches, phenology, units, assumptions, weather and models.

Everything here is derived from the farm's boundary and its data source (:mod:`evenfield.farms.catalogue`) and is
cached under ``data/farms/<id>/``:

* ``static()``: the farm's 40 m patches on its site cube's 32 x 32 grid, and the FAO-56 inputs of those patches;
* ``phenology()``: sowing, emergence, peak and maturity from the farm's own Sentinel-2 NDVI;
* ``units()``: the killa grid of the farm and its contiguous irrigation units, sized to the farm;
* ``assumptions()``: ``configs/assumptions.yaml`` with the farm's phenology and profile applied;
* ``shortwave()``: hourly shortwave radiation at the farm (Open-Meteo archive), for a solar well;
* ``forecaster()``: the deployed ensemble or the holdout-in-time model, reading the farm's site data.
"""

from __future__ import annotations

import itertools
import json
import shutil
import warnings
from functools import cached_property
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from affine import Affine
from shapely import contains_xy
from shapely.geometry import mapping, shape

from evenfield.core.config import PROJECT_ROOT
from evenfield.core.geometry import FieldAOI
from evenfield.core.logging import get_logger
from evenfield.core.projection import reproject
from evenfield.decision.farm import FarmStatic
from evenfield.decision.plan_inputs import FarmUnits
from evenfield.decision.simulator import load_field_inputs
from evenfield.farms.catalogue import ACRE_M2, FARMS_DIR, Farm, sites
from evenfield.models.channels import EPOCH, OC, StoreConfig
from evenfield.registry import Assumptions, Registry

log = get_logger(__name__)
RESULTS = PROJECT_ROOT / "results" / "farms"
FIELDS_DIR = PROJECT_ROOT / "data" / "phase4" / "fields"
HOLDOUT_RUN = PROJECT_ROOT / "data" / "phase3" / "runs" / "spatiotemporal_seed0" / "pi_fusion"
SEASON = ("2025-10-15", "2026-04-15")  # the season the data covers end to end (Rabi 2025-26)
DATA_END = pd.Timestamp("2026-04-15")
# the pilot's own intervals (docs/v2/DECISIONS.md D35), applied to every farm's phenology
SOWING_BEFORE_EMERGENCE = 9  # days: emergence follows sowing by about a week (pilot: 28 Nov to 7 Dec)
MATURITY_AFTER_PEAK = 53  # days from the NDVI peak (heading) to maturity (pilot: 16 Feb to 10 Apr), used when the
# farm's NDVI has not fallen back by the data end
REPLAY_BEFORE_EMERGENCE = 6  # the replay starts a few days before emergence (pilot: 1 Dec)
ACRES_PER_UNIT = 11.1  # about 11 acres per irrigation unit, as on the pilot farm (44.4 acres, k = 4)
# what this season's wheat looks like in NDVI (docs/farms/DECISIONS.md, M14): a full canopy in February, and no
# second green-up in early April (potato or a fodder crop followed by spring maize green up again after March)
WHEAT_FEB_NDVI = 0.5  # median clear-sky NDVI in February at or above this
REGREEN_NDVI = 0.2  # the 1-15 April maximum more than this above the March minimum: a second crop


class FarmContext:
    def __init__(self, farm: Farm) -> None:
        self.farm = farm
        self.root = FARMS_DIR / farm.id
        self.registry_path = RESULTS / farm.id / "registry.jsonl"

    # ------------------------------------------------------------------ data source
    @property
    def kind(self) -> str:
        return str(self.farm.source["kind"])

    @property
    def data_id(self) -> str:
        s = self.farm.source
        return str(s.get("site_id") or s.get("field_id"))

    @cached_property
    def site(self) -> dict[str, Any] | None:
        if self.kind != "site":
            return None
        return next(s for s in sites() if s["site_id"] == self.data_id)

    @property
    def utm_epsg(self) -> int:
        return int(self.site["utm_epsg"]) if self.site else self.farm.utm_epsg

    def store_cfg(self, _field_id: str | None = None) -> StoreConfig:
        """The site cube and tensors this farm reads: a Phase 2 site, or the farm's own prepared field record."""
        if self.kind == "site":
            return StoreConfig()
        root = FIELDS_DIR / self.data_id
        return StoreConfig(sites_dir=root / "sites", manifest=root / "manifest.json", out_dir=root)

    @property
    def site_nc(self) -> Path:
        return self.store_cfg().sites_dir / f"{self.data_id}.nc"

    @property
    def tensors(self) -> Path:
        return self.store_cfg().tensor_dir / f"{self.data_id}.npz"

    def has_data(self) -> bool:
        return self.site_nc.exists() and self.tensors.exists()

    def aoi(self) -> FieldAOI:
        return FieldAOI(shape(self.farm.boundary), name=self.farm.name)

    def registry(self) -> Registry:
        return Registry(self.registry_path)

    def ensure_fresh(self) -> bool:
        """Clear what was derived from an earlier boundary of this farm; True when something was cleared.

        The farm's folder (phenology, units, replays, weeks) is removed, its dashboard files too, and its registry is
        set aside under a dated name, so no figure from the old boundary can reach the new dashboard. The site-level
        model states (``data/farms/sources/``) do not depend on the boundary and are kept.
        """
        stamp = self.root / "boundary.json"
        now = json.dumps(self.farm.boundary, sort_keys=True)
        if stamp.exists() and stamp.read_text(encoding="utf-8") == now:
            return False
        cleared = self.root.exists() or self.registry_path.exists()
        if self.root.exists():
            shutil.rmtree(self.root)
        static = PROJECT_ROOT / "frontend" / "public" / "farms" / self.farm.id
        if static.exists():
            shutil.rmtree(static)
        if self.registry_path.exists():
            when = pd.Timestamp.now().strftime("%Y%m%dT%H%M%S")
            self.registry_path.rename(self.registry_path.with_name(f"registry.before-{when}.jsonl"))
        self.root.mkdir(parents=True, exist_ok=True)
        stamp.write_text(now, encoding="utf-8")
        self.__dict__.pop("static", None)
        return cleared

    # ------------------------------------------------------------------ patches
    def patch_transform(self) -> Affine:
        import xarray as xr

        with xr.open_dataset(self.site_nc, group="optical", engine="h5netcdf") as o:
            x_edge, y_edge = float(o.x.values[0]) - 5.0, float(o.y.values[0]) + 5.0
        pr0, pc0 = (int(v) for v in np.load(self.tensors)["patch_origin"])
        return Affine(40.0, 0.0, x_edge + 40.0 * pc0, 0.0, -40.0, y_edge - 40.0 * pr0)

    @cached_property
    def static(self) -> FarmStatic:
        """The farm's patches (centre inside the boundary) on the site's 32 x 32 grid, in the cube's flat order."""
        if self.kind == "pilot":
            from evenfield.decision.farm import load_farm

            return load_farm()
        full = load_field_inputs(self.site_nc, self.tensors)
        transform = self.patch_transform()
        cols, rows = np.meshgrid(np.arange(32) + 0.5, np.arange(32) + 0.5)
        xs, ys = transform * (cols, rows)
        geom = reproject(shape(self.farm.boundary), 4326, self.utm_epsg)
        in_field = contains_xy(geom, xs, ys)
        if in_field.sum() < 4:
            raise ValueError(f"{self.farm.id}: only {int(in_field.sum())} patches inside the boundary")
        pr0, pc0 = (int(v) for v in np.load(self.tensors)["patch_origin"])
        ny, nx = full.grid_shape
        r, c = np.where(in_field)
        flat = (r + pr0) * nx + (c + pc0)
        mask = np.zeros(ny * nx, dtype=bool)
        mask[flat] = True
        order = np.argsort(flat)
        return FarmStatic(
            field_id=self.data_id,
            inp=full.subset(mask),
            rc=np.stack([r, c], axis=1)[order],
            in_field=in_field,
            patch_transform=transform,
            utm_epsg=self.utm_epsg,
            tensors=self.tensors,
            site_nc=self.site_nc,
        )

    def patch_polygons_wgs84(self) -> list[list[list[float]]]:
        from evenfield.core.projection import transformer

        tf = transformer(self.utm_epsg, 4326)
        out = []
        for p in self.static.patch_polygons():
            xs, ys = zip(*p.exterior.coords, strict=True)
            lon, lat = tf.transform(xs, ys)
            out.append([[round(float(a), 7), round(float(b), 7)] for a, b in zip(lon, lat, strict=True)])
        return out

    # ------------------------------------------------------------------ phenology
    def phenology(self) -> dict[str, Any]:
        path = self.root / "phenology.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        ph = farm_phenology(self.static)
        self.root.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(ph, indent=1), encoding="utf-8")
        return ph

    # ------------------------------------------------------------------ assumptions
    def units_k(self) -> int:
        if "irrigation_units_k" in self.farm.profile:
            return int(self.farm.profile["irrigation_units_k"])
        return int(np.clip(round(self.farm.acres / ACRES_PER_UNIT), 1, 6))

    def assumptions(self) -> Assumptions:
        """The shared assumptions with this farm's phenology, unit count and profile (its well, canal turn)."""
        a = Assumptions()
        if self.kind == "pilot":
            return a
        ph = self.phenology()
        over: dict[str, Any] = {
            "sowing_date": ph["sowing_date"],
            "emergence_date": ph["emergence_date"],
            "b1_irrigation_days_after_sowing": ph["b1_days"],
            "irrigation_units_k": self.units_k(),
        }
        over |= {k: v for k, v in self.farm.profile.items() if k in a.items_ and k != "energy"}
        return a.with_overrides(**over)

    @property
    def energy(self) -> str:
        return str(self.farm.profile.get("energy", "diesel"))

    # ------------------------------------------------------------------ units
    def units(self) -> FarmUnits:
        from evenfield.farms.units import build_units, load_units

        if not (self.root / "units.geojson").exists():
            build_units(self)
        return load_units(self)

    # ------------------------------------------------------------------ weather
    def shortwave(self) -> pd.Series:
        """Hourly shortwave at the farm (Open-Meteo archive), for the solar well; cached under the farm folder."""
        path = self.root / "hourly_shortwave.csv"
        if not path.exists():
            from evenfield.ingestion.weather import OpenMeteoProvider

            lon, lat = self.farm.center
            try:
                df = OpenMeteoProvider().hourly_archive(lat, lon, pd.Timestamp("2025-11-01"), DATA_END)
                df[["shortwave_radiation"]].to_csv(path)
            except Exception as exc:  # offline: the pilot farm's series, recorded as an approximation
                log.warning(
                    "hourly shortwave unavailable for %s (%s); using the pilot farm's series", self.farm.id, exc
                )
                pilot = PROJECT_ROOT / "data" / "v2" / "weather" / "pilot_hourly_shortwave.csv"
                self.root.mkdir(parents=True, exist_ok=True)
                path.write_text(pilot.read_text(encoding="utf-8"), encoding="utf-8")
        return pd.read_csv(path, index_col=0, parse_dates=True)["shortwave_radiation"]

    # ------------------------------------------------------------------ models
    def forecaster(self, which: str = "deployed"):
        """The deployed ensemble (week plans) or the holdout-in-time model (season replay), on this farm's data."""
        from evenfield.api.main import load_conformal
        from evenfield.engine.field_forecast import FieldForecaster

        if which == "holdout":
            m = json.loads((HOLDOUT_RUN / "metrics.json").read_text(encoding="utf-8"))
            return FieldForecaster(
                checkpoint=[HOLDOUT_RUN / "model.pt"], conformal=m["dr"]["cqr"]["offsets"], store_cfg_fn=self.store_cfg
            )
        return FieldForecaster(conformal=load_conformal(), store_cfg_fn=self.store_cfg)


# ---------------------------------------------------------------------- phenology from the farm's own NDVI
def wheat_shape(dates: pd.DatetimeIndex, ndvi: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """February median NDVI and April regreening (1-15 April maximum less the March minimum); time is axis 0.

    NaN marks cloudy observations; a window with no clear observation gives NaN.
    """

    def agg(fn, a: str, b: str) -> np.ndarray:
        x = ndvi[(dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b))]
        if not len(x):
            return np.full(ndvi.shape[1:], np.nan)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            return fn(x, axis=0)

    feb = agg(np.nanmedian, "2026-02-01", "2026-02-28")
    regreen = agg(np.nanmax, "2026-04-01", "2026-04-15") - agg(np.nanmin, "2026-03-01", "2026-03-31")
    return feb, regreen


def is_wheat_like(feb: np.ndarray, regreen: np.ndarray) -> np.ndarray:
    """A full February canopy and no April regreening; a missing February counts as not wheat-like."""
    return (feb >= WHEAT_FEB_NDVI) & ~(regreen > REGREEN_NDVI)


def farm_phenology(static: FarmStatic) -> dict[str, Any]:
    """Sowing, emergence, peak and maturity of the farm's wheat from its Sentinel-2 NDVI (clear patches only).

    Emergence is the green-up date at 20 % of the season's NDVI amplitude, as for the pilot farm, and maturity the date
    NDVI falls back to that level; the peak is taken as heading. Where the farm is not yet senescent when the data
    end, maturity is the peak plus the pilot's interval. Sowing and the replay window follow from the pilot's intervals
    (module constants), and the calendar policy's three waterings are re-timed by stage: crown root, booting two days
    before the peak, grain formation 26 days after it (docs/v2/DECISIONS.md D35, docs/farms/DECISIONS.md M08, M15).
    """
    z = np.load(static.tensors)
    r, c = static.rc[:, 0], static.rc[:, 1]
    opt = z["opt"][:, r, c, :].astype(float)
    ok = opt[..., OC["valid_frac"]] >= 0.5
    dates = EPOCH + pd.to_timedelta(np.round(z["opt_t"]).astype(int), unit="D")
    lo, hi = pd.Timestamp(SEASON[0]), pd.Timestamp(SEASON[1])
    keep = (ok.mean(1) >= 0.6) & (dates >= lo) & (dates <= hi)
    ndvi = np.where(ok, opt[..., OC["ndvi"]], np.nan)
    series = [(d, float(np.nanmean(v))) for d, v, k in zip(dates, ndvi, keep, strict=True) if k]
    out: dict[str, Any] = {"ndvi": [[str(d.date()), round(v, 3)] for d, v in series], "reliable": False}
    if series:  # this season's wheat shape on the farm's mean NDVI; None when February had no clear scene
        sd = pd.DatetimeIndex([d for d, _ in series])
        feb, regreen = wheat_shape(sd, np.array([v for _, v in series]))
        out["feb_ndvi"] = None if np.isnan(feb) else round(float(feb), 3)
        out["april_regreen"] = None if np.isnan(regreen) else round(float(regreen), 3)
        out["wheat_like"] = None if np.isnan(feb) else bool(is_wheat_like(feb, regreen))
    win = [(d, v) for d, v in series if pd.Timestamp("2026-01-01") <= d <= pd.Timestamp("2026-03-31")]
    if len(series) >= 6 and win:
        peak_d, peak_v = max(win, key=lambda x: x[1])
        before = [(d, v) for d, v in series if d < peak_d]
        base_d, base_v = min(before, key=lambda x: x[1]) if before else (peak_d, peak_v)
        amp = peak_v - base_v
        level = base_v + 0.2 * amp
        emergence = None
        rising = [(d, v) for d, v in series if base_d <= d <= peak_d]
        for (d0, v0), (d1, v1) in itertools.pairwise(rising):
            if v0 < level <= v1:
                frac = (level - v0) / max(v1 - v0, 1e-9)
                emergence = d0 + pd.Timedelta(days=round(frac * (d1 - d0).days))
                break
        # maturity: NDVI back down to the same 20 % level after the peak, and staying low (the next clear observation
        # below 35 % of the amplitude). On the pilot farm this gives 8 April against its recorded 10 April (D35).
        senescence = None
        falling = [(d, v) for d, v in series if d >= peak_d]
        for i, ((d0, v0), (d1, v1)) in enumerate(itertools.pairwise(falling)):
            nxt = falling[i + 2][1] if i + 2 < len(falling) else v1
            if v0 > level >= v1 and nxt <= base_v + 0.35 * amp:
                frac = (v0 - level) / max(v0 - v1, 1e-9)
                senescence = d0 + pd.Timedelta(days=round(frac * (d1 - d0).days))
                break
        if emergence is not None and amp >= 0.15:
            out |= {"reliable": True, "amplitude": round(amp, 3), "peak_ndvi": round(peak_v, 3)}
            out["emergence_date"] = str(emergence.date())
            out["peak_date"] = str(peak_d.date())
            if senescence is not None:
                out["senescence_date"] = str(senescence.date())
    if not out["reliable"]:  # no clear wheat signal: the pilot farm's dates, flagged
        out |= {"emergence_date": "2025-12-07", "peak_date": "2026-02-16"}
    emergence, peak = pd.Timestamp(out["emergence_date"]), pd.Timestamp(out["peak_date"])
    sowing = emergence - pd.Timedelta(days=SOWING_BEFORE_EMERGENCE)
    if "senescence_date" in out:  # seen in the farm's own NDVI
        maturity = min(pd.Timestamp(out["senescence_date"]), DATA_END - pd.Timedelta(days=1))
        out["maturity_from"] = "ndvi"
    else:  # not yet senescent when the data end: the pilot's interval from the peak
        maturity = min(peak + pd.Timedelta(days=MATURITY_AFTER_PEAK), DATA_END - pd.Timedelta(days=1))
        out["maturity_from"] = "peak"
    to_peak = (peak - sowing).days
    out |= {
        "sowing_date": str(sowing.date()),
        "maturity_date": str(maturity.date()),
        "replay_start": str((emergence - pd.Timedelta(days=REPLAY_BEFORE_EMERGENCE)).date()),
        "replay_end": str((maturity - pd.Timedelta(days=2)).date()),
        "b1_days": [22, max(30, to_peak - 2), to_peak + 26],
    }
    # the crop map at the peak: the share of the farm's patches classed as wheat
    day_t = z["day_t"]
    i = int(np.argmin(np.abs(day_t - (peak - EPOCH).days)))
    out["wheat_share"] = round(float((z["crop"][i, r, c] == 1).mean()), 3)
    return out


def farm_area_acres(static: FarmStatic) -> float:
    return float(static.patch_areas_m2().sum() / ACRE_M2)


def boundary_geojson(farm: Farm) -> dict[str, Any]:
    return {"type": "Feature", "geometry": farm.boundary, "properties": {"id": farm.id, "name": farm.name}}


__all__ = [
    "FarmContext",
    "boundary_geojson",
    "farm_area_acres",
    "farm_phenology",
    "is_wheat_like",
    "mapping",
    "wheat_shape",
]
