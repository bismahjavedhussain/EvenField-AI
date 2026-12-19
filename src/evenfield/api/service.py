"""Field service: registry, analysis jobs and cached forecasts behind the HTTP layer.

HTTP-independent, so it can be tested without a GPU or network by injecting a stub forecaster. State on
disk under ``data/phase4/``:

* ``fields/<id>/field.json``: boundary, crop, district and farm profile;
* ``fields/<id>/analysis_<t0>.npz``: forecast arrays, plus ``zones_<t0>.geojson`` and ``analysis_<t0>.json``;
* ``farmers.json``: WhatsApp numbers mapped to fields (for inbound messages).

Heavy work (satellite fetch, Phase 1 zoning, model inference) runs in worker threads
(``asyncio.to_thread``), so the event loop keeps serving requests while an analysis runs.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from affine import Affine

from evenfield.api.heatmap import DEPLETION_SCHEME, PROBABILITY_SCHEME, raster_to_geojson
from evenfield.api.schemas import FieldIn, PrescriptionRequest
from evenfield.core.config import PROJECT_ROOT
from evenfield.core.geometry import FieldAOI
from evenfield.core.logging import get_logger
from evenfield.engine.advisory import advisory_ssml, advisory_text
from evenfield.engine.cards import render_card
from evenfield.engine.field_forecast import FieldForecast, plan_to_patches, zone_forecasts
from evenfield.engine.prescription_engine import (
    FieldPlan,
    Policy,
    Prices,
    PumpProfile,
    diesel_l_per_h_for_hp,
    discharge_from_power,
    prescribe_field,
)
from evenfield.models.st_fusion_net import QUANTILES

log = get_logger(__name__)
DATA_DIR = PROJECT_ROOT / "data" / "phase4"


class Forecaster(Protocol):
    def prepare(self, aoi: FieldAOI, field_id: str, district: str, province: str) -> Path: ...

    def forecast(self, aoi: FieldAOI, field_id: str, t0: str, plan_mm: np.ndarray | None = None) -> FieldForecast: ...


class Zoner(Protocol):
    def zones(self, aoi: FieldAOI, t0: str) -> dict[str, Any]: ...


@dataclass
class Job:
    job_id: str
    field_id: str
    t0: str
    status: str = "queued"  # queued | running | done | failed
    started: float = field(default_factory=time.time)
    finished: float | None = None
    error: str | None = None
    result: dict[str, Any] | None = None


class PhaseOneZoner:
    """Management zones from the Phase 1 engine (FCM_S1 on S2 + S1 + weather) for the issue date."""

    def zones(self, aoi: FieldAOI, t0: str) -> dict[str, Any]:
        from evenfield.ingestion.multisensor_fetcher import MultiSensorFetcher
        from evenfield.physics.biophysical_engine import BiophysicalEngine

        stack = MultiSensorFetcher().fetch(aoi, t0)
        diag = BiophysicalEngine().run(stack)
        return diag.zoning.geojson


def field_id_for(name: str, boundary: dict[str, Any]) -> str:
    digest = hashlib.sha1(json.dumps(boundary, sort_keys=True).encode()).hexdigest()[:10]
    slug = "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-")[:24] or "field"
    return f"{slug}-{digest}"


class FieldService:
    def __init__(self, forecaster: Forecaster | None, zoner: Zoner | None = None, data_dir: Path = DATA_DIR) -> None:
        self.forecaster = forecaster
        self.zoner = zoner or PhaseOneZoner()
        self.data_dir = Path(data_dir)
        (self.data_dir / "fields").mkdir(parents=True, exist_ok=True)
        self.jobs: dict[str, Job] = {}
        self._lock = asyncio.Lock()
        self.last_plan: FieldPlan | None = None
        self.last_prescription_q: np.ndarray | None = None  # (7, 32, 32, 7) depletion quantiles, prescription scenario

    # ------------------------------------------------------------------ registry
    def field_dir(self, field_id: str) -> Path:
        return self.data_dir / "fields" / field_id

    def register(self, body: FieldIn) -> dict[str, Any]:
        fid = field_id_for(body.name, body.boundary)
        aoi = FieldAOI.from_geojson(body.boundary, name=body.name)
        rec = {
            "field_id": fid,
            "name": body.name,
            "crop": body.crop,
            "district": body.district or "",
            "province": "Sindh" if (body.district or "") in {"Sanghar", "Qambar Shahdadkot"} else "Punjab",
            "boundary": body.boundary,
            "area_acres": round(aoi.area_acres, 2),
            "utm_epsg": aoi.utm_epsg,
            "centroid_lonlat": [round(v, 6) for v in aoi.centroid_lonlat],
        }
        d = self.field_dir(fid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "field.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
        return rec

    def get(self, field_id: str) -> dict[str, Any]:
        p = self.field_dir(field_id) / "field.json"
        if not p.exists():
            raise KeyError(field_id)
        return json.loads(p.read_text(encoding="utf-8"))

    def aoi(self, field_id: str) -> FieldAOI:
        rec = self.get(field_id)
        return FieldAOI.from_geojson(rec["boundary"], name=rec["name"])

    # ------------------------------------------------------------------ analysis jobs
    async def start_analysis(self, field_id: str, t0: str, zones_geojson: dict[str, Any] | None = None) -> Job:
        self.get(field_id)  # 404 early
        job = Job(job_id=uuid.uuid4().hex[:12], field_id=field_id, t0=t0)
        self.jobs[job.job_id] = job
        asyncio.get_running_loop().create_task(self._run(job, zones_geojson))
        return job

    async def _run(self, job: Job, zones_geojson: dict[str, Any] | None) -> None:
        async with self._lock:  # one GPU analysis at a time
            job.status = "running"
            try:
                job.result = await asyncio.to_thread(self.analyse, job.field_id, job.t0, zones_geojson)
                job.status = "done"
            except Exception as exc:  # surfaced through the job endpoint
                log.exception("analysis %s failed", job.job_id)
                job.status, job.error = "failed", f"{type(exc).__name__}: {exc}"
            finally:
                job.finished = time.time()

    def analyse(self, field_id: str, t0: str, zones_geojson: dict[str, Any] | None = None) -> dict[str, Any]:
        """Prepare inputs, compute zones and run the forecast (blocking; use start_analysis from async code)."""
        if self.forecaster is None:
            raise RuntimeError("no trained model available: run scripts/verify_phase3.py first")
        rec, aoi = self.get(field_id), self.aoi(field_id)
        self.forecaster.prepare(aoi, field_id, rec["district"] or "Faisalabad", rec["province"])
        fc = self.forecaster.forecast(aoi, field_id, t0)
        zones = zones_geojson or self.zoner.zones(aoi, fc.t0)
        self._save(field_id, fc, zones)
        return {"t0": fc.t0, "n_zones": len(zones.get("features", [])), "lead_dates": fc.lead_dates}

    def _save(self, field_id: str, fc: FieldForecast, zones: dict[str, Any]) -> None:
        d = self.field_dir(field_id)
        np.savez_compressed(
            d / f"analysis_{fc.t0}.npz",
            in_field=fc.in_field,
            taw=fc.taw,
            raw=fc.raw,
            dr0=fc.dr0,
            ssm_q=fc.ssm_q,
            ndmi_q=fc.ndmi_q,
            **{f"dr_q_{k}": v for k, v in fc.dr_q.items()},
        )
        meta = {
            "field_id": fc.field_id,
            "t0": fc.t0,
            "lead_dates": fc.lead_dates,
            "utm_epsg": fc.utm_epsg,
            "patch_transform": list(fc.patch_transform)[:6],
            "meta": fc.meta,
            "quantiles": list(QUANTILES),
        }
        (d / f"analysis_{fc.t0}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        (d / f"zones_{fc.t0}.geojson").write_text(json.dumps(zones), encoding="utf-8")
        (d / "latest.txt").write_text(fc.t0, encoding="utf-8")

    def load(self, field_id: str, t0: str | None = None) -> tuple[FieldForecast, dict[str, Any]]:
        d = self.field_dir(field_id)
        if t0 is None:
            latest = d / "latest.txt"
            if not latest.exists():
                raise FileNotFoundError("no analysis for this field yet; POST /v1/fields/{id}/analyses first")
            t0 = latest.read_text(encoding="utf-8").strip()
        meta = json.loads((d / f"analysis_{t0}.json").read_text(encoding="utf-8"))
        z = np.load(d / f"analysis_{t0}.npz")
        fc = FieldForecast(
            field_id=field_id,
            t0=meta["t0"],
            lead_dates=meta["lead_dates"],
            utm_epsg=meta["utm_epsg"],
            patch_transform=Affine(*meta["patch_transform"]),
            in_field=z["in_field"],
            taw=z["taw"],
            raw=z["raw"],
            dr0=z["dr0"],
            dr_q={k.removeprefix("dr_q_"): z[k] for k in z.files if k.startswith("dr_q_")},
            ssm_q=z["ssm_q"],
            ndmi_q=z["ndmi_q"],
            meta=meta["meta"],
        )
        zones = json.loads((d / f"zones_{t0}.geojson").read_text(encoding="utf-8"))
        return fc, zones

    # ------------------------------------------------------------------ products
    def prescription(self, field_id: str, req: PrescriptionRequest, t0: str | None = None) -> tuple[FieldPlan, dict]:
        fc, zones = self.load(field_id, t0)
        rec = self.get(field_id)
        pump = pump_profile(req)
        prices = Prices(
            diesel_pkr_per_l=req.prices.diesel_pkr_per_l or Prices.diesel_pkr_per_l,
            grid_pkr_per_kwh=req.prices.grid_pkr_per_kwh or Prices.grid_pkr_per_kwh,
        )
        plan = prescribe_field(
            rec["name"],
            fc.t0,
            zone_forecasts(fc, zones, "no_irrigation"),
            pump,
            prices,
            Policy(risk=req.risk, max_gross_mm=req.max_gross_mm),
            canal_turn_lead=req.canal_turn_day,
        )
        scenarios = self.scenarios(field_id, fc, zones, plan)
        self.last_plan = plan
        return plan, scenarios

    def scenarios(self, field_id: str, fc: FieldForecast, zones: dict[str, Any], plan: FieldPlan) -> dict[str, Any]:
        """Zone-mean depletion medians: no irrigation vs following the prescription (the Phase 5 time-scrubber)."""
        dr_q = dict(fc.dr_q)
        self.last_prescription_q = None
        if self.forecaster is not None and any(z.irrigate for z in plan.zones):
            try:
                pres = self.forecaster.forecast(self.aoi(field_id), field_id, fc.t0, plan_to_patches(fc, zones, plan))
                dr_q["prescription"] = pres.dr_q["prescription"]
                self.last_prescription_q = dr_q["prescription"]
            except Exception as exc:
                log.warning("prescription scenario unavailable: %s", exc)
        elif "no_irrigation" in dr_q:  # nothing to apply: following the prescription equals no irrigation
            self.last_prescription_q = dr_q["no_irrigation"]
        out: dict[str, Any] = {"lead_dates": fc.lead_dates, "zones": {}}
        for mode in ("no_irrigation", "prescription"):
            if mode not in dr_q:
                continue
            fc_mode = FieldForecast(**(asdict(fc) | {"dr_q": dr_q, "patch_transform": fc.patch_transform}))
            for zf in zone_forecasts(fc_mode, zones, mode):
                out["zones"].setdefault(zf.zone_id, {"raw_mm": round(zf.raw_mm, 1), "taw_mm": round(zf.taw_mm, 1)})
                out["zones"][zf.zone_id][mode] = {
                    "median_mm": [round(float(v), 1) for v in zf.dr_quantiles[:, 3]],
                    "p05_mm": [round(float(v), 1) for v in zf.dr_quantiles[:, 0]],
                    "p95_mm": [round(float(v), 1) for v in zf.dr_quantiles[:, 6]],
                }
        return out

    def heatmap(self, field_id: str, layer: str, lead: int, scenario: str, t0: str | None = None) -> dict[str, Any]:
        fc, _ = self.load(field_id, t0)
        aoi = self.aoi(field_id)
        q = fc.dr_q.get(scenario)
        if q is None:
            raise KeyError(f"scenario {scenario!r} not available; choose from {sorted(fc.dr_q)}")
        li = int(np.clip(lead, 1, len(fc.lead_dates))) - 1
        med = q[li, ..., 3]
        if layer == "depletion":
            values, scheme = med / np.maximum(fc.raw, 1e-3), DEPLETION_SCHEME
        elif layer == "stress":
            from evenfield.engine.prescription_engine import exceedance_probability

            values = np.vectorize(lambda r, c: exceedance_probability(q[li, r, c], fc.raw[r, c]))(
                *np.indices(fc.raw.shape)
            )
            scheme = PROBABILITY_SCHEME
        else:
            raise KeyError("layer must be 'depletion' or 'stress'")
        values = np.where(fc.in_field, values, np.nan)
        hm = raster_to_geojson(
            values,
            fc.patch_transform,
            fc.utm_epsg,
            scheme,
            field_geom_utm=aoi.geometry_utm,
            extra_layers={"depletion_mm": med, "raw_mm": fc.raw},
            properties={"lead_day": li + 1, "date": fc.lead_dates[li], "scenario": scenario, "layer": layer},
        )
        return hm.geojson | {"classes": hm.classes_present}

    def advisory(self, field_id: str, req: PrescriptionRequest, lang: str, fmt: str) -> str:
        plan, _ = self.prescription(field_id, req)
        return advisory_ssml(plan, lang) if fmt == "ssml" else advisory_text(plan, lang)

    def card(self, field_id: str, req: PrescriptionRequest, lang: str) -> bytes:
        plan, _ = self.prescription(field_id, req)
        _, zones = self.load(field_id)
        return render_card(plan, zones, lang)

    # ------------------------------------------------------------------ farmers (WhatsApp)
    def farmers(self) -> dict[str, Any]:
        p = self.data_dir / "farmers.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def register_farmer(self, phone: str, field_id: str, language: str, energy: str) -> dict[str, Any]:
        self.get(field_id)
        reg = self.farmers()
        reg[phone] = {"field_id": field_id, "language": language, "energy": energy}
        (self.data_dir / "farmers.json").write_text(json.dumps(reg, indent=1), encoding="utf-8")
        return reg[phone]


def pump_profile(req: PrescriptionRequest) -> PumpProfile:
    """Farm pump from the request. Discharge, in order of preference:

    1. measured discharge;
    2. estimated from rated power and lift (Q = eta P / rho g H);
    3. the pipe's capacity at 2 m/s, a rough upper bound;
    4. the documented 1-cusec norm.
    """
    p = req.pump
    lift = p.lift_m or PumpProfile.lift_m
    q = p.discharge_lps
    if q is None and p.engine_hp:
        q = discharge_from_power(p.engine_hp * 0.7457, lift, p.energy)
    if q is None and p.delivery_pipe_inch:
        d = p.delivery_pipe_inch * 0.0254
        q = float(np.pi / 4 * d * d * 2.0 * 1000.0)
    kwargs: dict[str, Any] = {"energy": p.energy, "lift_m": lift}
    if q:
        kwargs["discharge_lps"] = float(np.clip(q, 3.0, 120.0))
    if p.energy == "diesel" and p.engine_hp:
        kwargs["diesel_l_per_h"] = diesel_l_per_h_for_hp(p.engine_hp)
    return PumpProfile(**kwargs)
