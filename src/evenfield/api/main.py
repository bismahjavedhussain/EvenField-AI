"""EvenField AI HTTP API (FastAPI).

Run:  uvicorn evenfield.api.main:app --port 8000      (interactive docs at /docs)
Browser origins allowed to call it (the command centre in live mode): EVENFIELD_CORS_ORIGINS, comma-separated.

Endpoints (JSON unless noted):

| Method | Path | Purpose |
|---|---|---|
| GET  | /health | Model, text shaping and WhatsApp status |
| POST | /v1/fields | Register a field from validated GeoJSON |
| GET  | /v1/fields/{id} | Field record |
| POST | /v1/fields/{id}/analyses | Start an analysis (satellite cube, zones, forecast); 202 with a job id |
| GET  | /v1/jobs/{job_id} | Job status and result |
| GET  | /v1/fields/{id}/forecast | Zone forecasts: depletion quantiles, stress probability per lead day |
| GET  | /v1/fields/{id}/heatmap | On-the-fly raster-to-vector GeoJSON (depletion or stress, any lead or scenario) |
| POST | /v1/fields/{id}/prescription | Per-zone depth, timing, L/acre, pump hours, PKR, savings, scenarios |
| POST | /v1/fields/{id}/advisory | Urdu or English advisory as text or SSML (audio-ready) |
| POST | /v1/fields/{id}/card.png | Annotated field map card (PNG) |
| POST | /v1/fields/{id}/whatsapp | Send the advisory and card to a farmer over WhatsApp |
| POST | /v1/farmers | Link a WhatsApp number to a field |
| GET  | /v1/whatsapp/webhook | Meta webhook verification handshake |
| POST | /v1/whatsapp/webhook | Signed inbound messages; replies with advice |
"""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, Response
from PIL import features
from pydantic import BaseModel, ConfigDict, Field

from evenfield import __version__
from evenfield.api.schemas import FieldIn, FieldOut, PrescriptionRequest, WhatsAppSendRequest, validate_field_geojson
from evenfield.api.service import FieldService
from evenfield.api.whatsapp import (
    IncomingMessage,
    WhatsAppClient,
    WhatsAppSettings,
    parse_incoming,
    verify_signature,
    verify_subscription,
)
from evenfield.core.config import PROJECT_ROOT, get_settings
from evenfield.core.logging import get_logger
from evenfield.engine.advisory import advisory_text
from evenfield.engine.cards import render_card
from evenfield.engine.field_forecast import DEFAULT_CHECKPOINT, FieldForecaster, default_checkpoints, zone_forecasts
from evenfield.engine.prescription_engine import exceedance_probability

log = get_logger(__name__)


class AnalysisIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$", description="issue date t0 (the forecast covers t0+1..t0+7)")
    zones: dict[str, Any] | None = Field(
        default=None, description="optional zone FeatureCollection (else Phase 1 zoning)"
    )


class FarmerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: str = Field(pattern=r"^\d{8,15}$")
    field_id: str
    language: Literal["en", "ur"] = "ur"
    energy: Literal["diesel", "grid", "solar", "canal"] = "diesel"


def load_conformal() -> dict[str, Any]:
    """Depletion CQR offsets per level and lead: cross-conformal (8 districts) if available, else single-fold."""
    run = PROJECT_ROOT / "data" / "phase3" / "runs" / "spatial_seed0"
    for path, getter in (
        (run / "crossfit" / "metrics.json", lambda m: m["targets"]["dr"]["cqr"]["offsets"]),
        (run / "pi_fusion" / "metrics.json", lambda m: m["dr"]["cqr"]["offsets"]),
    ):
        if path.exists():
            try:
                return getter(json.loads(path.read_text(encoding="utf-8")))
            except (KeyError, json.JSONDecodeError):
                continue
    return {}


def build_service(checkpoint: Path = DEFAULT_CHECKPOINT) -> FieldService:
    forecaster = None
    if checkpoint.exists():
        paths = default_checkpoints() if checkpoint == DEFAULT_CHECKPOINT else [checkpoint]
        forecaster = FieldForecaster(paths, conformal=load_conformal())
    else:
        log.warning("no trained model at %s: analyses are disabled until Phase 3 has run", checkpoint)
    return FieldService(forecaster)


def create_app(service: FieldService | None = None, whatsapp: WhatsAppClient | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = service if service is not None else await asyncio.to_thread(build_service)
        app.state.whatsapp = whatsapp or WhatsAppClient()
        yield

    app = FastAPI(
        title="EvenField AI",
        version=__version__,
        description="Sub-field irrigation intelligence for the Indus plains: forecasts, prescriptions, advisories.",
        lifespan=lifespan,
    )
    # the command centre in live mode runs on its own origin (e.g. http://localhost:3000) and reads the snapshot
    # and imagery from here, so the browser needs CORS headers; origins come from EVENFIELD_CORS_ORIGINS
    origins = [o.strip() for o in get_settings().cors_origins.split(",") if o.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST", "DELETE"],  # DELETE: removing a farm added in live mode
            allow_headers=["*"],
            expose_headers=["X-Bounds", "X-Date"],
        )
    # the farm catalogue: pick a farm, run the model on it, read its dashboard (evenfield.farms)
    from evenfield.api.farms_api import router as farms_router

    app.include_router(farms_router)

    def svc(request: Request) -> FieldService:
        return request.app.state.service

    def wa(request: Request) -> WhatsAppClient:
        return request.app.state.whatsapp

    def not_found(exc: Exception) -> HTTPException:
        return HTTPException(status_code=404, detail=str(exc).strip("'"))

    # ------------------------------------------------------------------ health
    @app.get("/health")
    async def health(request: Request) -> dict[str, Any]:
        s = svc(request)
        return {
            "status": "ok",
            "version": __version__,
            "model_loaded": s.forecaster is not None,
            "urdu_shaping": bool(features.check("raqm")),
            "whatsapp_live": wa(request).s.live,
        }

    # ------------------------------------------------------------------ fields
    @app.post("/v1/fields", status_code=201, response_model=FieldOut)
    async def create_field(body: FieldIn, request: Request) -> dict[str, Any]:
        try:
            rec = await asyncio.to_thread(svc(request).register, body)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return rec

    @app.get("/v1/fields/{field_id}", response_model=FieldOut)
    async def get_field(field_id: str, request: Request) -> dict[str, Any]:
        try:
            return svc(request).get(field_id)
        except KeyError as exc:
            raise not_found(exc) from exc

    @app.post("/v1/fields/{field_id}/analyses", status_code=202)
    async def start_analysis(field_id: str, body: AnalysisIn, request: Request) -> dict[str, Any]:
        s = svc(request)
        if s.forecaster is None:
            raise HTTPException(status_code=503, detail="no trained model available")
        if body.zones is not None:
            for f in body.zones.get("features", []):
                validate_field_geojson(f)
        try:
            job = await s.start_analysis(field_id, body.date, body.zones)
        except KeyError as exc:
            raise not_found(exc) from exc
        return {"job_id": job.job_id, "status": job.status, "poll": f"/v1/jobs/{job.job_id}"}

    @app.get("/v1/jobs/{job_id}")
    async def get_job(job_id: str, request: Request) -> dict[str, Any]:
        job = svc(request).jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="unknown job")
        return job.__dict__

    @app.get("/v1/fields/{field_id}/forecast")
    async def get_forecast(
        field_id: str,
        request: Request,
        date: str | None = None,
        scenario: Literal["no_irrigation", "forecast"] = "no_irrigation",
    ) -> dict[str, Any]:
        try:
            fc, zones = svc(request).load(field_id, date)
        except (KeyError, FileNotFoundError) as exc:
            raise not_found(exc) from exc
        out = []
        for z in zone_forecasts(fc, zones, scenario):
            out.append(
                {
                    "zone_id": z.zone_id,
                    "label": z.label,
                    "area_acres": round(z.area_acres, 2),
                    "taw_mm": round(z.taw_mm, 1),
                    "raw_mm": round(z.raw_mm, 1),
                    "depletion_now_mm": round(z.dr0_mm, 1),
                    "depletion_quantiles_mm": [[round(float(v), 1) for v in row] for row in z.dr_quantiles],
                    "stress_probability": [round(exceedance_probability(row, z.raw_mm), 3) for row in z.dr_quantiles],
                    "ssm_median": [round(float(v), 3) for v in z.ssm_median] if z.ssm_median is not None else None,
                }
            )
        return {
            "field_id": field_id,
            "t0": fc.t0,
            "lead_dates": fc.lead_dates,
            "scenario": scenario,
            "zones": out,
            "quantiles": fc.meta.get("quantiles"),
        }

    @app.get("/v1/fields/{field_id}/heatmap")
    async def heatmap(
        field_id: str,
        request: Request,
        layer: Literal["depletion", "stress"] = "depletion",
        lead: int = Query(default=1, ge=1, le=7),
        scenario: Literal["no_irrigation", "forecast", "prescription"] = "no_irrigation",
        date: str | None = None,
    ) -> dict[str, Any]:
        try:
            return await asyncio.to_thread(svc(request).heatmap, field_id, layer, lead, scenario, date)
        except (KeyError, FileNotFoundError) as exc:
            raise not_found(exc) from exc

    # ------------------------------------------------------------------ prescriptions and advisories
    @app.post("/v1/fields/{field_id}/prescription")
    async def prescription(field_id: str, body: PrescriptionRequest, request: Request) -> dict[str, Any]:
        try:
            plan, scenarios = await asyncio.to_thread(svc(request).prescription, field_id, body)
        except (KeyError, FileNotFoundError) as exc:
            raise not_found(exc) from exc
        return {
            "plan": plan.to_dict(),
            "scenarios": scenarios,
            "advisory": {"en": advisory_text(plan, "en"), "ur": advisory_text(plan, "ur")},
        }

    @app.post("/v1/fields/{field_id}/advisory")
    async def advisory(
        field_id: str,
        body: PrescriptionRequest,
        request: Request,
        lang: Literal["en", "ur"] | None = None,
        format: Literal["text", "ssml"] = "text",
    ) -> Response:
        try:  # ?lang= overrides the body's language
            out = await asyncio.to_thread(svc(request).advisory, field_id, body, lang or body.language, format)
        except (KeyError, FileNotFoundError) as exc:
            raise not_found(exc) from exc
        media = "application/ssml+xml" if format == "ssml" else "text/plain; charset=utf-8"
        return Response(content=out, media_type=media)

    @app.post("/v1/fields/{field_id}/card.png")
    async def card(
        field_id: str, body: PrescriptionRequest, request: Request, lang: Literal["en", "ur"] | None = None
    ) -> Response:
        try:  # ?lang= overrides the body's language
            png = await asyncio.to_thread(svc(request).card, field_id, body, lang or body.language)
        except (KeyError, FileNotFoundError) as exc:
            raise not_found(exc) from exc
        return Response(content=png, media_type="image/png")

    v2_files: dict[str, dict[str, Any]] = {}

    @app.get("/v1/fields/{field_id}/snapshot")
    async def snapshot(
        field_id: str,
        request: Request,
        energy: Literal["diesel", "grid", "solar"] = "diesel",
        # an int bounded to 1..2, not Literal[1, 2]: the query string carries "2", which a Literal of ints rejects
        schema: int = Query(
            1, ge=1, le=2, description="1: the v1 document; 2: evenfield.snapshot/2 (v2 plans, season)"
        ),
    ) -> dict[str, Any]:
        """Everything the command centre renders for the latest analysis (patches, scenarios, plans, HUD)."""
        from evenfield.api.snapshot import build_snapshot

        s = svc(request)
        try:
            snap, png = await asyncio.to_thread(build_snapshot, s, field_id, None, energy)
        except (KeyError, FileNotFoundError) as exc:
            raise not_found(exc) from exc
        if png is not None:
            (s.field_dir(field_id) / "truecolor.png").write_bytes(png)
        if schema == 1:
            return snap
        from evenfield.api.snapshot_v2 import build_snapshot_v2

        try:
            snap2, files = await asyncio.to_thread(build_snapshot_v2, snap, f"/v1/fields/{field_id}/v2/")
        except (FileNotFoundError, KeyError) as exc:
            # no v2 outputs, or outputs for another field (their patches are not this field's): not run for this field
            raise HTTPException(status_code=409, detail=f"run the v2 pipeline for this field first ({exc})") from exc
        v2_files[field_id] = files
        if snap2.get("imagery"):
            snap2["imagery"]["url"] = f"/v1/fields/{field_id}/truecolor.png"
        return snap2

    @app.get("/v1/fields/{field_id}/v2/{name}")
    async def snapshot_v2_file(field_id: str, name: str, request: Request) -> Response:
        """Companion files of the v2 snapshot: units, killas, season series and patches, assumptions, map cards."""
        files = v2_files.get(field_id)
        if files is None:
            raise HTTPException(status_code=404, detail="request /snapshot?schema=2 first")
        if name in files:
            return Response(content=json.dumps(files[name]), media_type="application/json")
        if name in ("card_v2_en.png", "card_v2_ur.png"):
            from evenfield.engine.cards import render_card_v2

            snap_lang = name[-6:-4]
            snap2 = await snapshot(field_id, request, "diesel", 2)
            png = await asyncio.to_thread(
                render_card_v2, snap2["plans"]["diesel"], files["units.geojson"], files["killas.geojson"], snap_lang
            )
            return Response(content=png, media_type="image/png")
        raise HTTPException(status_code=404, detail=f"unknown file {name}")

    @app.get("/v1/fields/{field_id}/truecolor.png")
    async def truecolor(field_id: str, request: Request) -> Response:
        p = svc(request).field_dir(field_id) / "truecolor.png"
        if not p.exists():
            raise HTTPException(status_code=404, detail="request the snapshot first")
        return Response(content=p.read_bytes(), media_type="image/png")

    # ------------------------------------------------------------------ WhatsApp
    async def send_advice(
        s: FieldService,
        client: WhatsAppClient,
        to: str,
        field_id: str,
        lang: str,
        req: PrescriptionRequest | None = None,
        include_card: bool = True,
    ) -> list[dict[str, Any]]:
        req = req or PrescriptionRequest(language=lang)  # type: ignore[arg-type]
        plan, _ = await asyncio.to_thread(s.prescription, field_id, req)
        results = [await client.send_text(to, advisory_text(plan, lang))]
        if include_card:
            _, zones = s.load(field_id)
            png = await asyncio.to_thread(render_card, plan, zones, lang)
            caption = "ایون فیلڈ: کھیت کا نقشہ" if lang == "ur" else "EvenField: field map"
            results.append(await client.send_image(to, png, caption))
        buttons = (
            [("confirm", "پانی دے دیا"), ("remind", "یاد دہانی"), ("help", "مدد")]
            if lang == "ur"
            else [("confirm", "Irrigated"), ("remind", "Remind me"), ("help", "Help")]
        )
        body = "کیا آپ نے پانی دے دیا؟" if lang == "ur" else "Did you irrigate?"
        results.append(await client.send_buttons(to, body, buttons))
        return results

    @app.post("/v1/farmers", status_code=201)
    async def register_farmer(body: FarmerIn, request: Request) -> dict[str, Any]:
        try:
            return svc(request).register_farmer(body.phone, body.field_id, body.language, body.energy)
        except KeyError as exc:
            raise not_found(exc) from exc

    @app.post("/v1/fields/{field_id}/whatsapp")
    async def whatsapp_send(field_id: str, body: WhatsAppSendRequest, request: Request) -> dict[str, Any]:
        try:
            res = await send_advice(
                svc(request), wa(request), body.to, field_id, body.language, include_card=body.include_card
            )
        except (KeyError, FileNotFoundError) as exc:
            raise not_found(exc) from exc
        return {"sent": len(res), "results": res}

    @app.get("/v1/whatsapp/webhook")
    async def whatsapp_verify(request: Request) -> PlainTextResponse:
        q = request.query_params
        ch = verify_subscription(
            q.get("hub.mode"), q.get("hub.verify_token"), q.get("hub.challenge"), WhatsAppSettings()
        )
        if ch is None:
            raise HTTPException(status_code=403, detail="verification failed")
        return PlainTextResponse(ch)

    @app.post("/v1/whatsapp/webhook")
    async def whatsapp_inbound(request: Request, background: BackgroundTasks) -> dict[str, Any]:
        raw = await request.body()
        client = wa(request)
        if not verify_signature(raw, request.headers.get("x-hub-signature-256"), client.s):
            raise HTTPException(status_code=403, detail="invalid signature")
        messages = parse_incoming(json.loads(raw or b"{}"))
        s = svc(request)
        farmers = s.farmers()
        for m in messages:
            background.add_task(reply_to, s, client, farmers.get(m.sender), m)
        return {"received": len(messages)}

    async def reply_to(
        s: FieldService, client: WhatsAppClient, farmer: dict[str, Any] | None, m: IncomingMessage
    ) -> None:
        if farmer is None:
            await client.send_text(
                m.sender,
                "Your number is not linked to a field yet. Ask your EvenField agent to "
                "register it. / آپ کا نمبر ابھی کسی کھیت سے منسلک نہیں۔",
            )
            return
        lang = farmer.get("language", "ur")
        if m.button_id == "confirm":
            await client.send_text(
                m.sender, "شکریہ! اگلا مشورہ کل بھیجا جائے گا۔" if lang == "ur" else "Thank you! Next advice tomorrow."
            )
            return
        req = PrescriptionRequest(pump={"energy": farmer.get("energy", "diesel")}, language=lang)
        try:
            await send_advice(s, client, m.sender, farmer["field_id"], lang, req)
        except Exception as exc:  # never fail the webhook: Meta retries undelivered events
            log.warning("advice for %s failed: %s", m.sender, exc)

    return app


app = create_app()
