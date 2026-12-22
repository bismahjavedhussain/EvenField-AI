"""Field forecast service: run the trained ST-FusionNet on any registered field (the Phase 4 inference path).

Steps for a field polygon:
1. **Site cube.** Build a 1.28 km chip centred on the field with the Phase 2 builder, so the inputs are
   identical in kind to training: the same QA, SAR chain, calibration-year references, FAO-56 balance and
   forecasts as issued. Forecasts for a district already seen in Phase 2 reuse that district's request,
   which is cached.
2. **Tensors.** Convert the cube to 40 m patch tensors (Phase 3 tensor store) and load them with a
   field-only manifest.
3. **Inference.** The model's normalisation statistics live in the checkpoint, so field inputs are scaled
   exactly as in training. Three runs per issue date:
   * forecast mode: irrigation unknown;
   * no-irrigation scenario;
   * prescription scenario: the engine's plan applied per patch. The un-irrigated and prescription
     scenarios together give Phase 5's 7-day time-scrubber.
4. **Calibration.** Depletion quantiles are widened by the conformal offsets of the matching lead and
   level: 50 %, 80 % and 90 % central intervals.
5. **Zones.** Patches are assigned to the field's management zones (Phase 1 polygons) by patch centre.
   Zone forecasts average the patch quantiles (quantile averaging).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from affine import Affine
from shapely import contains_xy
from shapely.geometry import box, mapping, shape

from evenfield.core.config import PROJECT_ROOT
from evenfield.core.geometry import FieldAOI
from evenfield.core.logging import get_logger
from evenfield.core.projection import reproject
from evenfield.engine.prescription_engine import ZoneForecast
from evenfield.models.st_fusion_net import QUANTILES, ModelConfig, STFusionNet
from evenfield.models.tensor_store import DC, EPOCH, Normalizer, Phase3Data, StoreConfig, build_site_tensors

log = get_logger(__name__)

CHIP_M = 1280.0
CHIPS = [(r, c) for r in (0, 8, 16, 24) for c in (0, 8, 16, 24)]
LEVEL_IDX = {0.5: (2, 4), 0.8: (1, 5), 0.9: (0, 6)}
RUN_DIR = PROJECT_ROOT / "data" / "phase3" / "runs" / "spatial_seed0"
DEFAULT_CHECKPOINT = RUN_DIR / "pi_fusion" / "model.pt"


def default_checkpoints() -> list[Path]:
    """The deployed ensemble: the primary model plus the cross-fit fold models, which share the conformal calibration.

    Falls back to the primary model alone when the cross-fit has not been run.
    """
    folds = [RUN_DIR / "crossfit" / f"fold{f}" / "pi_fusion" / "model.pt" for f in (0, 2, 3)]
    return [DEFAULT_CHECKPOINT, *[f for f in folds if f.exists()]]


@dataclass
class FieldForecast:
    field_id: str
    t0: str
    lead_dates: list[str]
    utm_epsg: int
    patch_transform: Affine  # 40 m patch grid of the 32 x 32 interior, in utm_epsg
    in_field: np.ndarray  # (32, 32) patch centre inside the field
    taw: np.ndarray  # (32, 32) mm
    raw: np.ndarray  # (32, 32) mm (p TAW)
    dr0: np.ndarray  # (32, 32) mm, model state estimate at t0
    dr_q: dict[str, np.ndarray]  # mode -> (7 leads, 32, 32, 7 quantiles), conformalised
    ssm_q: np.ndarray  # (7, 32, 32, 7) forecast mode
    ndmi_q: np.ndarray
    meta: dict[str, Any] = field(default_factory=dict)


def site_feature_for(aoi: FieldAOI, field_id: str, district: str, province: str) -> dict[str, Any]:
    """1.28 km square (UTM, snapped to 10 m) centred on the field, as a WGS84 GeoJSON Feature."""
    epsg = aoi.utm_epsg
    c = aoi.geometry_utm.centroid
    x0, y0 = round((c.x - CHIP_M / 2) / 10) * 10, round((c.y - CHIP_M / 2) / 10) * 10
    sq = box(x0, y0, x0 + CHIP_M, y0 + CHIP_M)
    lon, lat = aoi.centroid_lonlat
    return {
        "type": "Feature",
        "geometry": mapping(reproject(sq, epsg, 4326)),
        "properties": {
            "site_id": field_id,
            "name": field_id,
            "district": district,
            "province": province,
            "lon": lon,
            "lat": lat,
            "utm_epsg": epsg,
            "chip_m": CHIP_M,
        },
    }


def district_centroid(district: str) -> tuple[float, float] | None:
    """Phase 2 district forecast location (mean of that district's sites) so cached forecasts are reused."""
    path = PROJECT_ROOT / "data" / "phase2" / "manifest.json"
    if not path.exists():
        return None
    sites = [s for s in json.loads(path.read_text(encoding="utf-8"))["sites"] if s["district"] == district]
    if not sites:
        return None
    return float(np.mean([s["lat"] for s in sites])), float(np.mean([s["lon"] for s in sites]))


def field_store_cfg(work_dir: Path, field_id: str) -> StoreConfig:
    root = Path(work_dir) / field_id
    return StoreConfig(sites_dir=root / "sites", manifest=root / "manifest.json", out_dir=root)


def prepare_field(aoi: FieldAOI, field_id: str, district: str, province: str, work_dir: Path) -> Path:
    """Build (or reuse) a field's site cube and patch tensors. CPU and network only: Planetary Computer,
    Open-Meteo, SoilGrids. Safe to run while a GPU job is busy."""
    from evenfield.ingestion.dataset_builder import DatasetBuilder, DatasetConfig

    cfg = field_store_cfg(work_dir, field_id)
    cfg.tensor_dir.mkdir(parents=True, exist_ok=True)
    npz = cfg.tensor_dir / f"{field_id}.npz"
    if npz.exists():
        return npz
    builder = DatasetBuilder(DatasetConfig(out_dir=cfg.out_dir))
    loc = district_centroid(district) or (aoi.centroid_lonlat[1], aoi.centroid_lonlat[0])
    try:
        fc = builder.district_forecast(district, loc[0], loc[1])
    except Exception as exc:  # forecasts unavailable: the cube is flagged and inference falls back
        log.warning("forecasts unavailable for %s (%s)", district, exc)
        fc = None
    builder.build_site(site_feature_for(aoi, field_id, district, province), fc)
    arrays = build_site_tensors(cfg.sites_dir / f"{field_id}.nc", cfg)
    np.savez_compressed(npz, **arrays)
    cfg.manifest.write_text(json.dumps({"folds": {"site_fold": {field_id: -2}}}), encoding="utf-8")
    return npz


class FieldForecaster:
    def __init__(
        self,
        checkpoint: Path | list[Path] | None = None,
        work_dir: Path = PROJECT_ROOT / "data" / "phase4" / "fields",
        conformal: dict[str, Any] | None = None,
        device: str | None = None,
        store_cfg_fn: Callable[[str], StoreConfig] | None = None,
    ) -> None:
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        # where a field's site cube and tensors live: by default its own folder under work_dir; a farm drawn inside
        # one of the Phase 2 sites reads that site's cube and tensors instead (evenfield.farms)
        self.store_cfg_fn = store_cfg_fn
        self._data: dict[str, Phase3Data] = {}  # loaded field records, reused across issue days and plans
        paths = (
            default_checkpoints()
            if checkpoint is None
            else ([checkpoint] if isinstance(checkpoint, Path) else checkpoint)
        )
        self.models: list[STFusionNet] = []
        for i, path in enumerate(paths):
            ck = torch.load(path, map_location=self.device, weights_only=False)
            cfg = ModelConfig(**ck["config"])
            norm = Normalizer(stats={k: tuple(v) for k, v in ck["normalizer"]["stats"].items()})
            model = STFusionNet(cfg, norm).to(self.device)
            model.load_state_dict(ck["state_dict"])  # each model carries its own input normalisation buffers
            model.eval()
            self.models.append(model)
            if i == 0:
                self.cfg, self.normalizer, self.variant = cfg, norm, ck.get("variant", "pi_fusion")
        self.checkpoints = [str(p) for p in paths]
        self.work_dir = Path(work_dir)
        self.conformal = conformal or {}  # {"0.9": {"1": offset_mm, ...}, "0.8": ..., "0.5": ...} for depletion

    # ------------------------------------------------------------------ preparation
    def store_cfg(self, field_id: str) -> StoreConfig:
        if self.store_cfg_fn is not None:
            return self.store_cfg_fn(field_id)
        return field_store_cfg(self.work_dir, field_id)

    def prepare(self, aoi: FieldAOI, field_id: str, district: str, province: str) -> Path:
        """Build (or reuse) the field's site cube and tensors (see :func:`prepare_field`)."""
        return prepare_field(aoi, field_id, district, province, self.work_dir)

    # ------------------------------------------------------------------ inference
    def _conformal_offsets(self, lead: int) -> dict[float, float]:
        out = {}
        for level in (0.5, 0.8, 0.9):
            table = self.conformal.get(str(level), {})
            out[level] = float(table.get(str(lead), table.get(lead, 0.0)) or 0.0)
        return out

    def _calibrate(self, q: np.ndarray) -> np.ndarray:
        """Widen depletion quantiles (L, ..., 7) by per-lead conformal offsets; keep monotone and >= 0."""
        q = q.copy()
        for li in range(q.shape[0]):
            off = self._conformal_offsets(li + 1)
            for level, (lo, hi) in LEVEL_IDX.items():
                q[li, ..., lo] -= off[level]
                q[li, ..., hi] += off[level]
        q = np.maximum.accumulate(q, axis=-1)
        return np.clip(q, 0.0, None)

    @torch.no_grad()
    def forecast(
        self,
        aoi: FieldAOI,
        field_id: str,
        t0: str,
        plan_mm: np.ndarray | None = None,
    ) -> FieldForecast:
        """Forecasts for issue date ``t0``. ``plan_mm`` (7, 32, 32) is the per-patch irrigation of the prescription."""
        cfg = self.store_cfg(field_id)
        data = self._data.get(field_id)
        if data is None:
            data = self._data[field_id] = Phase3Data(cfg, device=str(self.device), sites=[field_id])
        data.normalizer = self.normalizer
        day = (pd.Timestamp(t0) - EPOCH).days
        rows = np.where(data.anchor_day <= day)[0]
        if len(rows) == 0:
            raise ValueError(f"no issue date on or before {t0} in the field record")
        row = int(rows[np.argmax(data.anchor_day[rows])])
        t0_eff = (EPOCH + pd.Timedelta(days=int(data.anchor_day[row]))).date().isoformat()
        dev = self.device
        r = torch.full((len(CHIPS),), row, dtype=torch.long, device=dev)
        cr = torch.tensor([c[0] for c in CHIPS], device=dev)
        cc = torch.tensor([c[1] for c in CHIPS], device=dev)
        batch = data.gather(r, cr, cc)

        def run(plan: torch.Tensor | None, given: bool) -> dict[str, torch.Tensor]:
            """Ensemble forecast: quantiles averaged across models (keeps them monotone), as in cross-conformal."""
            flag = torch.full((len(CHIPS),), given, dtype=torch.bool, device=dev)
            outs = []
            with torch.autocast(dev.type, dtype=torch.bfloat16, enabled=dev.type == "cuda"):
                for model in self.models:
                    outs.append(model(batch, plan=plan, plan_given=flag))
            keys = ("q_dr", "q_ssm", "q_ndmi", "dr0", "taw", "p0")
            return {k: torch.stack([o[k].float() for o in outs]).mean(0) for k in keys}

        def tile(t: torch.Tensor) -> np.ndarray:
            """(16, L, 8, 8, ...) chips -> (L, 32, 32, ...)"""
            a = t.float().cpu().numpy()
            out = np.zeros((a.shape[1], 32, 32, *a.shape[4:]), dtype=np.float32)
            for k, (r0, c0) in enumerate(CHIPS):
                out[:, r0 : r0 + 8, c0 : c0 + 8] = a[k]
            return out

        def tile2(t: torch.Tensor) -> np.ndarray:
            a = t.float().cpu().numpy()
            out = np.zeros((32, 32), dtype=np.float32)
            for k, (r0, c0) in enumerate(CHIPS):
                out[r0 : r0 + 8, c0 : c0 + 8] = a[k]
            return out

        zeros = torch.zeros(len(CHIPS), self.cfg.lead_days, 8, 8, device=dev)
        o_fc = run(None, False)
        o_none = run(zeros, True)
        dr_q = {"forecast": self._calibrate(tile(o_fc["q_dr"])), "no_irrigation": self._calibrate(tile(o_none["q_dr"]))}
        if plan_mm is not None:
            plan = torch.zeros_like(zeros)
            for k, (r0, c0) in enumerate(CHIPS):
                plan[k] = torch.from_numpy(np.asarray(plan_mm[:, r0 : r0 + 8, c0 : c0 + 8], dtype=np.float32)).to(dev)
            dr_q["prescription"] = self._calibrate(tile(run(plan, True)["q_dr"]))

        # geometry of the 40 m patch grid (interior 32 x 32), from the site cube's pixel coordinates
        import xarray as xr

        with xr.open_dataset(cfg.sites_dir / f"{field_id}.nc", group="optical", engine="h5netcdf") as o:
            x_edge, y_edge = float(o.x.values[0]) - 5.0, float(o.y.values[0]) + 5.0
        pr0, pc0 = (int(v) for v in np.load(cfg.tensor_dir / f"{field_id}.npz")["patch_origin"])
        transform = Affine(40.0, 0.0, x_edge + 40.0 * pc0, 0.0, -40.0, y_edge - 40.0 * pr0)
        cols, rows_ = np.meshgrid(np.arange(32) + 0.5, np.arange(32) + 0.5)
        xs, ys = transform @ (cols, rows_)
        in_field = contains_xy(aoi.geometry_utm, xs, ys)

        taw = tile2(o_fc["taw"])
        p0 = tile2(o_fc["p0"])
        dates = [
            (pd.Timestamp(t0_eff) + pd.Timedelta(days=i)).date().isoformat() for i in range(1, self.cfg.lead_days + 1)
        ]
        return FieldForecast(
            field_id=field_id,
            t0=t0_eff,
            lead_dates=dates,
            utm_epsg=aoi.utm_epsg,
            patch_transform=transform,
            in_field=in_field,
            taw=taw,
            raw=p0 * taw,
            dr0=tile2(o_fc["dr0"]),
            dr_q=dr_q,
            ssm_q=tile(o_fc["q_ssm"]),
            ndmi_q=tile(o_fc["q_ndmi"]),
            meta={
                "variant": self.variant,
                "ensemble_size": len(self.models),
                "requested_t0": t0,
                "state_dr_det_t0": float(np.nanmean(batch["state"][..., DC["dr_det"]].float().cpu().numpy())),
                "quantiles": list(QUANTILES),
            },
        )


def zone_forecasts(fc: FieldForecast, zones_geojson: dict[str, Any], mode: str = "no_irrigation") -> list[ZoneForecast]:
    """Aggregate patch forecasts to management zones (patch centre in zone polygon, inside the field)."""
    cols, rows = np.meshgrid(np.arange(32) + 0.5, np.arange(32) + 0.5)
    xs, ys = fc.patch_transform @ (cols, rows)
    out: list[ZoneForecast] = []
    letters = "ABCDEFGH"
    feats = sorted(zones_geojson.get("features", []), key=lambda f: str(f["properties"].get("zone_id")))
    for i, f in enumerate(feats):
        g = reproject(shape(f["geometry"]), 4326, fc.utm_epsg)
        sel = contains_xy(g, xs, ys) & fc.in_field
        if sel.sum() == 0:
            continue
        q = fc.dr_q[mode][:, sel].mean(axis=1)  # (7, 7) quantile averaging over the zone's patches
        out.append(
            ZoneForecast(
                zone_id=str(f["properties"].get("zone_id", i)),
                label=letters[i % len(letters)],
                area_acres=float(f["properties"].get("area_acres", g.area / 4046.8564224)),
                taw_mm=float(fc.taw[sel].mean()),
                raw_mm=float(fc.raw[sel].mean()),
                dr0_mm=float(fc.dr0[sel].mean()),
                dr_quantiles=q,
                ssm_median=fc.ssm_q[:, sel, 3].mean(axis=1),
                lead_dates=fc.lead_dates,
            )
        )
    return out


def plan_to_patches(fc: FieldForecast, zones_geojson: dict[str, Any], plan: Any) -> np.ndarray:
    """Rasterise a FieldPlan to (7, 32, 32) mm/day: each zone's net depth on its irrigation day."""
    cols, rows = np.meshgrid(np.arange(32) + 0.5, np.arange(32) + 0.5)
    xs, ys = fc.patch_transform @ (cols, rows)
    out = np.zeros((len(fc.lead_dates), 32, 32), dtype=np.float32)
    by_id = {z.zone_id: z for z in plan.zones}
    for f in zones_geojson.get("features", []):
        z = by_id.get(str(f["properties"].get("zone_id")))
        if z is None or not z.irrigate or z.irrigate_by_lead is None:
            continue
        sel = contains_xy(reproject(shape(f["geometry"]), 4326, fc.utm_epsg), xs, ys) & fc.in_field
        # FAO-56 Eq. 85 takes I as the net depth that infiltrates the root zone. The application losses
        # (1 - efficiency) never reach it, so the scenario receives gross x efficiency, not the pumped depth.
        out[z.irrigate_by_lead - 1][sel] = z.net_mm
    return out
