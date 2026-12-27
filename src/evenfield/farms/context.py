"""One farm's context: where its data lives, its patches, phenology, units, assumptions, weather and models.

Everything here is derived from the farm's boundary and its data source (:mod:`evenfield.farms.catalogue`) and is
cached under ``data/farms/<id>/``:

* ``static()``: the farm's 40 m patches on its site cube's 32 x 32 grid, and the FAO-56 inputs of those patches;
* ``phenology()``: sowing, emergence, peak and maturity of the farm's crop from its own Sentinel-2 NDVI;
* ``units()``: the killa grid of the farm and its contiguous irrigation units, sized to the farm;
* ``assumptions()``: ``configs/assumptions.yaml`` with the farm's crop (``configs/crops.yaml``), phenology and profile
  applied;
* ``shortwave()``: hourly shortwave radiation at the farm (Open-Meteo archive), for a solar well;
* ``forecaster()``: the deployed ensemble, or the holdout-in-time model for the farm's crop and season.
"""

from __future__ import annotations

import itertools
import json
import shutil
from dataclasses import replace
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
from evenfield.farms.crops import CropProfile, crop_like, crop_shape, is_wheat_like, profile, wheat_shape
from evenfield.models.channels import EPOCH, OC, StoreConfig
from evenfield.registry import Assumptions, Registry

log = get_logger(__name__)
RESULTS = PROJECT_ROOT / "results" / "farms"
FIELDS_DIR = PROJECT_ROOT / "data" / "phase4" / "fields"
DATA_END = pd.Timestamp("2026-04-15")
ACRES_PER_UNIT = 11.1  # about 11 acres per irrigation unit, as on the pilot farm (44.4 acres, k = 4)
# each crop's season, phenology intervals and holdout model come from configs/crops.yaml (evenfield.farms.crops)
RUNS = PROJECT_ROOT / "data" / "phase3" / "runs"


class FarmContext:
    def __init__(self, farm: Farm) -> None:
        self.farm = farm
        self.crop: CropProfile = profile(farm.crop)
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
        set aside under a dated name, so no figure from the old boundary can reach the new dashboard. A farm outside the
        data sites also loses the record downloaded for its old boundary. The site-level model states
        (``data/farms/sources/``) do not depend on the boundary and are kept.
        """
        stamp = self.root / "boundary.json"
        now = json.dumps(self.farm.boundary, sort_keys=True)
        if stamp.exists() and stamp.read_text(encoding="utf-8") == now:
            return False
        cleared = self.root.exists() or self.registry_path.exists()
        # a farm outside the data sites downloaded its own record for the old boundary's box: with the boundary moved
        # (a stamp from an earlier boundary), that record is of the wrong place and is downloaded again
        record = FIELDS_DIR / self.data_id
        if stamp.exists() and self.kind != "site" and record.exists():
            shutil.rmtree(record)
            cleared = True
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
        """The farm's patches (centre inside the boundary) on the site's 32 x 32 grid, in the cube's flat order, with
        the farm's own crop on every patch from its sowing where the crop map cannot say (a rice paddy: C10, C13)."""
        base = self._record
        if not self.crop.whole_farm or self.kind == "pilot":
            return base
        sowing = self.phenology()["sowing_date"]
        return replace(base, inp=whole_farm_crop(base.inp, self.crop, sowing))

    @cached_property
    def _record(self) -> FarmStatic:
        """The farm's patches with the inputs of its site cube as they are (the crop map's classes)."""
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
        ph = farm_phenology(self._record, self.crop)  # the farm's own record, before any crop is laid over it
        self.root.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(ph, indent=1), encoding="utf-8")
        return ph

    # ------------------------------------------------------------------ a flooded paddy (rice, C10)
    def paddy_config(self) -> dict[str, float] | None:
        """The replay's paddy settings (standing water at transplanting, usual practice's flood trigger, how well the
        water level is read), or None for a crop that is not flooded."""
        pv = self.crop.paddy_values(self.static.inp.soil.texture)
        if pv is None:
            return None
        return {k: pv[k] for k in ("start_pond_mm", "trigger_mm", "obs_sd_mm")}

    def planner_inputs(self):
        """What the planning policies plan on: the farm's own inputs, and on a paddy the same with safe AWD's line
        (:func:`paddy_lines`)."""
        if self.crop.paddy is None:
            return self.static.inp
        from evenfield.decision.simulator import with_line

        return with_line(self.static.inp, paddy_lines(self.static.inp, self.crop, self.phenology()))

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
        over: dict[str, Any] = self.crop.assumption_overrides(self.farm.province)  # wheat: none
        over |= {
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
        """Hourly shortwave at the farm over its crop's season (Open-Meteo archive), for the solar well; cached under
        the farm folder."""
        path = self.root / "hourly_shortwave.csv"
        if not path.exists():
            from evenfield.ingestion.weather import OpenMeteoProvider

            lon, lat = self.farm.center
            try:
                df = OpenMeteoProvider().hourly_archive(lat, lon, self.crop.start, min(self.crop.end, DATA_END))
                df[["shortwave_radiation"]].to_csv(path)
            except Exception as exc:  # offline: the pilot farm's series (Rabi 2025-26), recorded as an approximation
                if self.crop.name != "wheat":
                    raise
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

        if which == "holdout":  # a model that never saw the farm's season (docs/crops/DECISIONS.md C02)
            run = RUNS / self.crop.holdout_run / "pi_fusion"
            m = json.loads((run / "metrics.json").read_text(encoding="utf-8"))
            return FieldForecaster(
                checkpoint=[run / "model.pt"], conformal=m["dr"]["cqr"]["offsets"], store_cfg_fn=self.store_cfg
            )
        return FieldForecaster(conformal=load_conformal(), store_cfg_fn=self.store_cfg)


def whole_farm_crop(inp, crop: CropProfile, sowing: str | pd.Timestamp):
    """The farm's FieldInputs with its crop's FAO-56 parameters on every patch from its sowing (transplanting) to the
    season's end, as one Kharif 2025 season (so the root zone grows from the sowing), and on a paddy the paddy balance
    with the soil's own seepage and percolation (docs/crops/DECISIONS.md C10, C13)."""
    from evenfield.decision.simulator import with_crop
    from evenfield.ingestion.dataset_builder import SEASONS
    from evenfield.physics.fao56_evapotranspiration import CROPS

    pv = crop.paddy_values(inp.soil.texture)
    paddy = None if pv is None else {k: pv[k] for k in ("pond_mm", "sp_mm", "pan_m")}
    end = min(crop.end, DATA_END)
    return with_crop(inp, CROPS[crop.fao56], sowing, end, SEASONS.index(("kharif", 2025)), paddy)


def paddy_lines(inp, crop: CropProfile, ph: dict[str, Any]) -> np.ndarray:
    """(D, P) the planner's stress line on a paddy, mm below a full pond (safe AWD, C10): the standing water itself
    from transplanting until AWD may start and from a week before to a week after flowering (the NDVI peak), and
    otherwise the deficit of water 15 cm below the surface (the soil's water between saturation and field capacity
    over that depth). The water balance never lets it pass FAO-56's own line."""
    pv = crop.paddy_values(inp.soil.texture)
    pond = inp.params["pond_mm"]
    line = np.where(inp.params["paddy"] > 0.5, pond + inp.params["gs_per_m"] * pv["awd_mark_mm"] / 1000.0, np.nan)
    tp, fl = pd.Timestamp(ph["emergence_date"]), pd.Timestamp(ph["peak_date"])
    days = inp.days
    est = (days >= tp) & (days < tp + pd.Timedelta(days=int(pv["flood_after_transplanting_days"])))
    flower = np.abs((days - fl) / pd.Timedelta(days=1)) <= pv["flood_around_flowering_days"]
    flooded = np.asarray(est | flower)
    line[flooded] = pond[flooded]
    return line


def transplanting_date(static: FarmStatic, crop: CropProfile) -> str | None:
    """A rice farm's transplanting: the median, over its patches the crop map calls rice, of the day Sentinel-1
    saw the transplanting flood (the VH minimum of 15 June to 25 August that starts the cube's ponded days)."""
    inp = static.inp
    win = (inp.days >= crop.start) & (inp.days <= pd.Timestamp(f"{crop.start.year}-08-31"))
    pond = inp.ponded[win]
    starts = [int(np.argmax(pond[:, j])) for j in range(pond.shape[1]) if pond[:, j].any()]
    if not starts:
        return None
    return str(inp.days[win][int(np.median(starts))].date())


# ---------------------------------------------------------------------- phenology from the farm's own NDVI
def farm_phenology(static: FarmStatic, crop: CropProfile) -> dict[str, Any]:
    """Sowing, emergence, peak and maturity of the farm's crop from its Sentinel-2 NDVI (clear patches only), in the
    crop's season (configs/crops.yaml).

    Emergence is the green-up date at 20 % of the season's NDVI amplitude, as for the pilot farm, and maturity the date
    NDVI falls back to that level; the peak, looked for in the crop's peak window, is taken as heading (or the boll and
    cob peak). Where the farm is not yet senescent when the season's data end, maturity is the peak plus the crop's
    interval. Sowing and the replay window follow from the crop's intervals. Wheat's calendar policy re-times its three
    waterings by stage: crown root, booting two days before the peak, grain formation 26 days after it; cotton and maize
    take their calendars from their profiles (docs/v2/DECISIONS.md D35, docs/farms/DECISIONS.md M08, M15,
    docs/crops/DECISIONS.md C03).
    """
    z = np.load(static.tensors)
    r, c = static.rc[:, 0], static.rc[:, 1]
    opt = z["opt"][:, r, c, :].astype(float)
    ok = opt[..., OC["valid_frac"]] >= 0.5
    dates = EPOCH + pd.to_timedelta(np.round(z["opt_t"]).astype(int), unit="D")
    lo, hi = crop.start, min(crop.end, DATA_END)
    keep = (ok.mean(1) >= 0.6) & (dates >= lo) & (dates <= hi)
    ndvi = np.where(ok, opt[..., OC["ndvi"]], np.nan)
    series = [(d, float(np.nanmean(v))) for d, v, k in zip(dates, ndvi, keep, strict=True) if k]
    out: dict[str, Any] = {
        "crop": crop.name,
        "season": crop.season_name,
        "ndvi": [[str(d.date()), round(v, 3)] for d, v in series],
        "reliable": False,
    }
    if series:  # this season's crop shape on the farm's mean NDVI; None when a test window had no clear scene
        sd = pd.DatetimeIndex([d for d, _ in series])
        sv = np.array([v for _, v in series])
        shape_f = crop_shape(crop.name, sd, sv)
        for k, v in shape_f.items():
            out[k] = None if np.isnan(v) else round(float(v), 3)
        if crop.name == "wheat":  # as before (M14): only a missing February leaves it undecided
            out["crop_like"] = None if np.isnan(shape_f["feb_ndvi"]) else bool(crop_like("wheat", sd, sv))
            out["wheat_like"] = out["crop_like"]
        else:
            out["crop_like"] = (
                None if any(np.isnan(v) for v in shape_f.values()) else bool(crop_like(crop.name, sd, sv))
            )
    p0, p1 = crop.peak_window
    win = [(d, v) for d, v in series if p0 <= d <= p1]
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
            out["ndvi_low_date"] = str(base_d.date())
            if senescence is not None:
                out["senescence_date"] = str(senescence.date())
    if not out["reliable"]:  # no clear signal of the crop: the profile's fallback dates, flagged
        out |= {"emergence_date": crop.fallback_emergence, "peak_date": crop.fallback_peak}
    if crop.name == "rice":  # transplanted: the crop is in the field from the transplanting flood (C11)
        out["greenup_date"] = out["emergence_date"]
        radar = transplanting_date(static, crop)
        out["transplanting_radar"] = radar
        # the flooded field shows in both the radar (VH minimum) and NDVI (its low before the peak): the earlier of the
        # two, since rain can deepen the radar's minimum later in the window
        marks = [(d, src) for d, src in ((radar, "radar"), (out.get("ndvi_low_date"), "ndvi_low")) if d]
        if marks:
            tp, src = min(marks)
            out["emergence_date"], out["transplanting_from"] = tp, src
    emergence, peak = pd.Timestamp(out["emergence_date"]), pd.Timestamp(out["peak_date"])
    sowing = emergence - pd.Timedelta(days=crop.sowing_before_emergence)
    last_day = hi - pd.Timedelta(days=1)
    if "senescence_date" in out:  # seen in the farm's own NDVI
        maturity = min(pd.Timestamp(out["senescence_date"]), last_day)
        out["maturity_from"] = "ndvi"
    else:  # not yet senescent when the season's data end: the crop's interval from the peak
        maturity = min(peak + pd.Timedelta(days=crop.maturity_after_peak), last_day)
        out["maturity_from"] = "peak"
    to_peak = (peak - sowing).days
    b1 = (
        [22, max(30, to_peak - 2), to_peak + 26]
        if crop.name == "wheat"
        else [int(x) for x in crop.assumptions["b1_irrigation_days_after_sowing"]["value"]]
    )
    out |= {
        "sowing_date": str(sowing.date()),
        "maturity_date": str(maturity.date()),
        "replay_start": str((emergence - pd.Timedelta(days=crop.replay_before_emergence)).date()),
        "replay_end": str((maturity - pd.Timedelta(days=2)).date()),
        "b1_days": b1,
    }
    # the crop map at the peak: the share of the farm's patches classed as the farm's crop
    day_t = z["day_t"]
    i = int(np.argmin(np.abs(day_t - (peak - EPOCH).days)))
    out["crop_share"] = round(float((z["crop"][i, r, c] == crop.crop_code).mean()), 3)
    if crop.name == "wheat":
        out["wheat_share"] = out["crop_share"]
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
