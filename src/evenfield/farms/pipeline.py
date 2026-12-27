"""Running the model on farms: the stages in order, with progress, for one farm or many.

Stages: ``data`` (a farm outside the Phase 2 sites is prepared through the v1 field pipeline), ``phenology``,
``units``, ``season`` (model states on the GPU, then the replays in a process pool), ``week`` (one per issue date)
and ``export`` (the dashboard documents). Finished stages are skipped, so a run can resume. The API runs this in a
background thread and reports each stage; the command line runs it directly (``python -m evenfield.farms``).
"""

from __future__ import annotations

import concurrent.futures as cf
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from evenfield.core.config import PROJECT_ROOT
from evenfield.farms.catalogue import PILOT_ID, Catalogue
from evenfield.farms.context import FIELDS_DIR, FarmContext
from evenfield.farms.export import season_ready, weeks, write_static
from evenfield.farms.season import job, outputs, season_jobs
from evenfield.farms.week import run_week, season_dates

STATIC = PROJECT_ROOT / "frontend" / "public" / "farms"
STAGES = ("data", "phenology", "units", "season", "week", "export")
Progress = Callable[[str, str], None]


def _noop(stage: str, message: str) -> None:
    print(f"[{stage}] {message}", flush=True)


def prepare(ctx: FarmContext, progress: Progress = _noop) -> None:
    """Data, phenology and units for a farm (cheap stages, no replay)."""
    if ctx.kind == "pilot":
        raise ValueError(
            "the pilot farm's results come from the v2 pipeline (scripts/run_season.py, run_pilot_week.py)"
        )
    if ctx.ensure_fresh():
        progress("data", "the boundary changed since the last run: earlier results for this farm were set aside")
    if not ctx.has_data():
        if ctx.kind != "field":
            raise FileNotFoundError(f"no site data for {ctx.farm.id} ({ctx.site_nc})")
        from evenfield.engine.field_forecast import prepare_field

        progress("data", "downloading satellite, weather and soil data (Planetary Computer, Open-Meteo, SoilGrids)")
        prepare_field(ctx.aoi(), ctx.data_id, ctx.farm.district, ctx.farm.province, FIELDS_DIR)
    progress("data", f"{ctx.static.n_patch} patches of 40 m on {ctx.data_id}")
    ph = ctx.phenology()
    crop = ctx.crop.name
    progress(
        "phenology",
        f"{crop}, {ctx.crop.season_name}: emergence {ph['emergence_date']}, peak {ph['peak_date']}, maturity"
        f" {ph['maturity_date']}" + ("" if ph["reliable"] else f" (no clear {crop} signal: the {crop} default dates)"),
    )
    if ph.get("crop_like") is False:
        progress("phenology", f"the NDVI does not look like {crop} this season: the results assume {crop}")
    fu = ctx.units()
    progress("units", f"{fu.n_units} irrigation units over {len(fu.killa_ids)} killas")


def run_farms(
    farm_ids: list[str],
    dates: dict[str, list[str]] | None = None,
    season: bool = True,
    workers: int = 3,
    export: bool = True,
    progress: Progress = _noop,
) -> dict[str, Any]:
    """Run the model on several farms: their replays share one process pool; weeks and exports follow per farm."""
    t = time.perf_counter()
    cat = Catalogue()
    ctxs = [FarmContext(cat.get(f)) for f in farm_ids]
    for ctx in ctxs:
        prepare(ctx, lambda s, m, c=ctx: progress(s, f"{c.farm.id}: {m}"))
    if season:
        todo = [c for c in ctxs if not season_ready(c)]
        if todo:
            # a farm's replays start as soon as its model states are ready (GPU, here), while the next farm's states
            # are computed: the GPU pass and the CPU replays overlap
            failed: list[str] = []
            with cf.ProcessPoolExecutor(max_workers=workers) as pool:
                futs: dict[cf.Future, tuple[FarmContext, str]] = {}
                left: dict[str, int] = {}
                for ctx in todo:
                    progress("season", f"{ctx.farm.id}: model states for {ctx.data_id}")
                    jobs = season_jobs(ctx, lambda m, c=ctx: progress("season", f"{c.farm.id}: {m}"))
                    # a replay already written (an interrupted run) is not repeated
                    jobs = [j for j in jobs if not (ctx.root / "season" / "runs" / f"{j['label']}.json").exists()]
                    left[ctx.farm.id] = len(jobs)
                    for j in sorted(jobs, key=lambda j: 0 if "B5" in j["policies"] else 1):
                        futs[pool.submit(job, j)] = (ctx, j["label"])
                    progress("season", f"{ctx.farm.id}: {len(jobs)} replays queued on {workers} workers")
                    if not jobs:
                        progress("season", f"{ctx.farm.id}: season outputs, {outputs(ctx)} registry entries")
                for f in cf.as_completed(futs):
                    ctx, label = futs[f]
                    try:
                        r = f.result()
                    except Exception as exc:  # the other replays go on; the run fails at the end
                        failed.append(f"{ctx.farm.id}:{label} ({type(exc).__name__}: {exc})")
                        progress("season", f"{ctx.farm.id}: replay {label} FAILED ({type(exc).__name__}: {exc})")
                        continue
                    progress("season", f"{ctx.farm.id}: replay {label} done in {r['seconds']:.0f} s")
                    left[ctx.farm.id] -= 1
                    if not left[ctx.farm.id]:
                        progress("season", f"{ctx.farm.id}: season outputs, {outputs(ctx)} registry entries")
            if failed:
                raise RuntimeError(f"{len(failed)} replays failed; run again to resume: " + "; ".join(failed))
    for ctx in ctxs:
        for d in (dates or {}).get(ctx.farm.id, []):
            if d not in weeks(ctx):
                progress("week", f"{ctx.farm.id}: planning the week from {d}")
                run_week(ctx, d, lambda m: progress("week", m))
        if export and season_ready(ctx) and weeks(ctx):
            r = write_static(ctx, STATIC)
            progress("export", f"{ctx.farm.id}: {len(r['dates'])} dashboard documents")
    if export:
        write_index()
    return {"farms": farm_ids, "seconds": round(time.perf_counter() - t, 1)}


def status(ctx: FarmContext) -> dict[str, Any]:
    """What has been run for a farm, for the farm list."""
    if ctx.kind == "pilot":
        return {"status": "ready", "dates": ["2026-03-10"], "season": ["2025-12-07", "2026-03-27"]}
    if not ctx.has_data():
        return {"status": "needs data", "dates": [], "season": None}
    try:
        first, last = season_dates(ctx)
    except Exception:  # phenology not computable yet
        first = last = None
    ws = weeks(ctx)
    st = "ready" if season_ready(ctx) and ws else ("season only" if season_ready(ctx) else "not run")
    return {"status": st, "dates": ws, "season": [first, last] if first else None}


def index() -> dict[str, Any]:
    """The farm list the dashboard opens with: every farm, what has been run, and where its documents are."""
    out = []
    for f in Catalogue().list():
        ctx = FarmContext(f)
        s = status(ctx)
        out.append(
            f.to_json()
            | s
            | {
                # a farm on a field the crop survey visited carries the survey's record; every other farm, none
                "survey": f.survey or None,
                "default_date": (s["dates"][-1] if s["dates"] else None) if f.id != PILOT_ID else "2026-03-10",
                "snapshot": "demo/snapshot.json" if f.id == PILOT_ID else f"farms/{f.id}/{{date}}.json",
            }
        )
    return {"generated": time.strftime("%Y-%m-%dT%H:%M:%S"), "farms": out}


def write_index(path: Path = STATIC / "index.json") -> Path:
    """The static farm list for the demo build: the pilot and the demonstration farms with documents (farms added in
    live mode stay local: docs/farms/DECISIONS.md, M20)."""
    data = index()
    data["farms"] = [f for f in data["farms"] if f["status"] == "ready" and f["kind"] in ("pilot", "demo")]
    for f in data["farms"]:
        f.pop("boundary", None)  # the documents carry the boundary; the list stays small
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path
