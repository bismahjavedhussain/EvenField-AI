"""HTTP routes for the farm catalogue: pick a farm, run the model on it, read its dashboard for a date.

* ``GET /v1/farms``: every farm, what has been run for it, its issue dates and where its documents are;
* ``POST /v1/farms``: add a farm from a boundary. Inside a data site it reads that site's data; elsewhere its data
  is downloaded on the first run (Planetary Computer, Open-Meteo, SoilGrids);
* ``DELETE /v1/farms/{id}``: remove a farm added in live mode, with its local data and results;
* ``POST /v1/farms/{id}/runs``: run the model (a background job): data, phenology, units, season replay, the week
  from each requested date, documents;
* ``GET /v1/farm-jobs/{job_id}``: the job's status, current stage and log;
* ``GET /v1/farms/{id}/snapshot?date=``: the dashboard document (``evenfield.snapshot/2``) for an issue date;
* ``GET /v1/farms/{id}/files/{name}``: its companion files (units, killas, season series and patches, imagery);
* ``GET /v1/sites`` and ``/v1/sites/{site_id}/truecolor.png``: the 30 data sites, to draw a farm on.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from evenfield.core.config import PROJECT_ROOT
from evenfield.core.logging import get_logger

log = get_logger(__name__)
router = APIRouter()
_lock = threading.Lock()


@dataclass
class FarmJob:
    job_id: str
    farm_id: str
    dates: list[str]
    status: str = "queued"  # queued | running | done | failed
    stage: str = "queued"
    log: list[str] = field(default_factory=list)
    started: float = field(default_factory=time.time)
    finished: float | None = None
    error: str | None = None


JOBS: dict[str, FarmJob] = {}
DOCS: dict[tuple[str, str], tuple[dict, dict]] = {}  # (farm, date) -> (document, files), built on first request


class FarmIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    boundary: dict[str, Any]  # a GeoJSON Polygon, or a Feature holding one, in WGS84
    district: str | None = None
    province: str | None = None
    energy: str = Field("diesel", pattern="^(diesel|grid|solar)$")
    crop: str = Field("wheat", pattern="^(wheat|cotton|maize|rice)$")  # configs/crops.yaml
    pump_discharge_lps: float | None = Field(None, gt=5, lt=120)


class RunIn(BaseModel):
    dates: list[str] = Field(default_factory=list)
    season: bool = True


def _ctx(farm_id: str):
    from evenfield.farms.catalogue import Catalogue
    from evenfield.farms.context import FarmContext

    try:
        return FarmContext(Catalogue().get(farm_id))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"unknown farm {farm_id}") from exc


@router.get("/v1/farms")
async def list_farms() -> dict[str, Any]:
    from evenfield.farms.pipeline import index

    data = await asyncio.to_thread(index)
    for f in data["farms"]:
        f["snapshot"] = (
            "/v1/fields/jaranwala-pilot-farm-0618b68018/snapshot?schema=2"
            if f["kind"] == "pilot"
            else f"/v1/farms/{f['id']}/snapshot?date={{date}}"
        )
        f["running"] = any(j.farm_id == f["id"] and j.status in ("queued", "running") for j in JOBS.values())
    return data


@router.post("/v1/farms", status_code=201)
async def add_farm(body: FarmIn) -> dict[str, Any]:
    from shapely.geometry import shape

    from evenfield.farms.catalogue import Catalogue, Farm, new_farm_id, site_for

    geom = body.boundary.get("geometry", body.boundary)
    if geom.get("type") != "Polygon":
        raise HTTPException(status_code=422, detail="the boundary must be one polygon")
    g = shape(geom)
    if not g.is_valid or g.area <= 0:
        raise HTTPException(status_code=422, detail="the boundary is not a valid polygon")
    site = site_for(geom)
    if site is None and not (body.district and body.province):
        raise HTTPException(
            status_code=422,
            detail="the farm is outside the 30 data sites: give its district and province (its data will be downloaded)",
        )
    fid = new_farm_id(body.name, geom)
    profile: dict[str, Any] = {"energy": body.energy}
    if body.pump_discharge_lps:
        profile["pump_discharge_lps"] = body.pump_discharge_lps
    farm = Farm(
        id=fid,
        name=body.name,
        district=body.district or site["district"],
        province=body.province or site["province"],
        boundary=geom,
        source={"kind": "site", "site_id": site["site_id"]} if site else {"kind": "field", "field_id": fid},
        kind="user",
        profile=profile,
        crop=body.crop,
    )
    if not 2.0 <= farm.acres <= 500.0:
        raise HTTPException(status_code=422, detail=f"the farm is {farm.acres:.1f} acres; 2 to 500 acres are supported")
    Catalogue().add(farm)
    return farm.to_json()


@router.delete("/v1/farms/{farm_id}", status_code=204)
async def remove_farm(farm_id: str) -> Response:
    """Remove a farm added in live mode, with its local data and results (the pilot and demonstration farms stay)."""
    from evenfield.farms.catalogue import Catalogue

    with _lock:
        busy = any(j.farm_id == farm_id and j.status in ("queued", "running") for j in JOBS.values())
    if busy:
        raise HTTPException(
            status_code=409, detail="the model is running on this farm; remove it when the run has ended"
        )
    try:
        await asyncio.to_thread(Catalogue().remove, farm_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"unknown farm {farm_id}") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    for key in [k for k in DOCS if k[0] == farm_id]:
        DOCS.pop(key, None)
    return Response(status_code=204)


def _run(job: FarmJob, season: bool) -> None:
    from evenfield.farms.pipeline import run_farms

    def progress(stage: str, message: str) -> None:
        with _lock:
            job.stage = stage
            job.log.append(f"{time.strftime('%H:%M:%S')} {message}")
            del job.log[:-200]

    job.status = "running"
    try:
        # no static export: this API serves a run's documents from the farm's registry (_doc), while
        # frontend/public/farms is the demo build's, written by `python -m evenfield.farms export`
        run_farms([job.farm_id], {job.farm_id: job.dates}, season=season, workers=3, export=False, progress=progress)
        for key in [k for k in DOCS if k[0] == job.farm_id]:
            DOCS.pop(key, None)
        job.status, job.stage = "done", "done"
    except Exception as exc:  # reported to the client; the server keeps running
        log.exception("farm job %s failed", job.job_id)
        job.status, job.error = "failed", f"{type(exc).__name__}: {exc}"
    finally:
        job.finished = time.time()


@router.post("/v1/farms/{farm_id}/runs", status_code=202)
async def run_farm(farm_id: str, body: RunIn) -> dict[str, Any]:
    ctx = _ctx(farm_id)
    if ctx.kind == "pilot":
        raise HTTPException(status_code=409, detail="the pilot farm's results come from the v2 pipeline")
    if any(j.farm_id == farm_id and j.status in ("queued", "running") for j in JOBS.values()):
        raise HTTPException(status_code=409, detail="the model is already running on this farm")
    job = FarmJob(job_id=uuid.uuid4().hex[:12], farm_id=farm_id, dates=sorted(set(body.dates)))
    JOBS[job.job_id] = job
    threading.Thread(target=_run, args=(job, body.season), daemon=True).start()
    return asdict(job)


@router.get("/v1/farm-jobs/{job_id}")
async def get_job(job_id: str) -> dict[str, Any]:
    job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job")
    with _lock:
        return asdict(job)


def _doc(farm_id: str, date: str) -> tuple[dict, dict]:
    from evenfield.farms.export import build_farm_snapshot, season_ready, weeks

    key = (farm_id, date)
    if key not in DOCS:
        ctx = _ctx(farm_id)
        if not season_ready(ctx) or date not in weeks(ctx):
            raise HTTPException(status_code=409, detail=f"run the model on {farm_id} for {date} first")
        DOCS[key] = build_farm_snapshot(ctx, date, f"/v1/farms/{farm_id}/files/{date}/")
    return DOCS[key]


@router.get("/v1/farms/{farm_id}/snapshot")
async def farm_snapshot(farm_id: str, date: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$")) -> dict[str, Any]:
    snap, _ = await asyncio.to_thread(_doc, farm_id, date)
    return snap


@router.get("/v1/farms/{farm_id}/files/{date}/{name}")
async def farm_file(farm_id: str, date: str, name: str) -> Response:
    _, files = await asyncio.to_thread(_doc, farm_id, date)
    if name not in files:
        raise HTTPException(status_code=404, detail=f"unknown file {name}")
    content = files[name]
    if isinstance(content, bytes):
        return Response(content=content, media_type="image/png")
    return Response(content=json.dumps(content, ensure_ascii=False, default=float), media_type="application/json")


@router.get("/v1/sites")
async def list_sites() -> dict[str, Any]:
    from evenfield.farms.catalogue import sites

    return {"sites": [s | {"truecolor": f"/v1/sites/{s['site_id']}/truecolor.png"} for s in sites()]}


SITE_SCENE_DATE = "2026-02-20"  # the last clear scene up to mid-season: the crop is up, so fields are easy to see


@router.get("/v1/sites/{site_id}/truecolor.png")
async def site_truecolor(site_id: str) -> Response:
    from evenfield.api.snapshot import truecolor_png
    from evenfield.farms.catalogue import sites
    from evenfield.models.channels import StoreConfig

    s = next((x for x in sites() if x["site_id"] == site_id), None)
    if s is None:
        raise HTTPException(status_code=404, detail="unknown site")
    # rendered once per site (finding the site's scene stack takes seconds), then served from disk
    cache = PROJECT_ROOT / "data" / "farms" / "sources" / site_id
    png_p, meta_p = cache / f"truecolor_{SITE_SCENE_DATE}.png", cache / f"truecolor_{SITE_SCENE_DATE}.json"
    if png_p.exists() and meta_p.exists():
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        png, bounds, date = png_p.read_bytes(), meta["bounds"], meta["date"]
    else:
        nc = StoreConfig().sites_dir / f"{site_id}.nc"
        tc = await asyncio.to_thread(
            truecolor_png, nc, SITE_SCENE_DATE, int(s["utm_epsg"]), PROJECT_ROOT / "data" / "cache"
        )
        if tc is None:
            raise HTTPException(status_code=404, detail="no clear scene for this site")
        png, bounds, date = tc
        cache.mkdir(parents=True, exist_ok=True)
        png_p.write_bytes(png)
        meta_p.write_text(json.dumps({"bounds": bounds, "date": date}), encoding="utf-8")
    return Response(content=png, media_type="image/png", headers={"X-Bounds": json.dumps(bounds), "X-Date": date})
