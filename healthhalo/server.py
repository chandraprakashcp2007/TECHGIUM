"""Local dashboard API. Listens on this machine only."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from healthhalo import __version__, batteryc, registry, report
from healthhalo.api import MAX_AUDIO, Family, Hub, install, need, origin
from healthhalo.frontend import Forwarded
from healthhalo.serial_link import FAULTS, Fault
from healthhalo.service import LIMITATIONS, NotReady, Service
from healthhalo.settings import Settings

WEB = Path(__file__).parent / "web"
Level = Annotated[int, Query(ge=0, le=5)]
Seed = Annotated[int, Query(ge=0, le=9999)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StartLive(Body):
    kind: Literal["mock", "replay", "serial"]
    cell: str = ""
    rpt: int = 0
    speed: float = Field(120, ge=1, le=1000)
    port: str = Field("", pattern=r"^(COM\d{1,3}|/dev/tty(ACM|USB)\d{1,2})?$")


class Inject(Body):
    fault: Fault | None


def create_app(service: Service | None = None, settings: Settings | None = None) -> FastAPI:
    svc = service or Service()
    settings = settings or Settings.load()
    hub = Hub(svc, settings)

    @asynccontextmanager
    async def lifespan(_app):
        hub.start()
        yield
        hub.close()

    app = FastAPI(title="HEALTHHALO", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)  # fmt: skip
    app.state.hub = hub
    install(app, hub)

    @app.middleware("http")
    async def same_origin(request: Request, call_next):
        """Another website open in the same browser must not be able to send commands."""
        origin = request.headers.get("origin")
        allowed = not origin or urlsplit(origin).netloc == request.url.netloc
        if request.scope["healthhalo.forwarded"]:  # pages on another host, see frontend.py
            allowed = allowed or origin == settings.frontend_url
        if request.method != "GET" and not allowed:
            return JSONResponse({"detail": "cross-origin request refused"}, 403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; "
            "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
        if settings.https:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        vendor = request.url.path.startswith("/vendor/")
        response.headers["Cache-Control"] = "public, max-age=86400" if vendor else "no-store"
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.hosts))
    app.add_middleware(Forwarded, settings=settings, max_body=MAX_AUDIO)

    @app.exception_handler(NotReady)
    async def not_ready(_request, error):
        return JSONResponse({"detail": str(error)}, 503)

    @app.get("/api/status")
    def status():
        return {
            "version": __version__,
            "problem": svc.problem,
            "run_id": svc.run_id,
            "model_version": svc.model_version,
            "gate": svc.gate.model_dump(),
            "limitations": LIMITATIONS,
            "cells": len(svc.bundles),
            "records": len(svc.records),
            "datasets": [
                {"id": d.id, "name": d.name, "download": d.download, "role": d.proposed_role}
                for d in registry.load()
            ],
            "live_faults": FAULTS,
        }

    @app.get("/api/cells")
    def cells():
        return svc.cells()

    @app.get("/api/families")
    def families():
        return [vars(f) for f in batteryc.FAMILIES.values()]

    def assessed(cell: str, rpt: int, family: str, level: int, seed: int) -> dict:
        try:
            return svc.assess_record(cell, rpt, family, level, seed)
        except KeyError:
            raise HTTPException(404, "unknown cell or test") from None

    @app.get("/api/assess")
    def assess(cell: str, rpt: int, family: Family = "F01", level: Level = 0, seed: Seed = 0):
        return assessed(cell, rpt, family, level, seed)

    @app.get("/api/report")
    def evidence_report(
        cell: str, rpt: int, family: Family = "F01", level: Level = 0, seed: Seed = 0,
        download: bool = False,
    ):  # fmt: skip
        data = assessed(cell, rpt, family, level, seed)
        name = f"healthhalo-evidence-{data['cell']}-test{data['rpt']}.html"
        headers = {"Content-Disposition": f'attachment; filename="{name}"'} if download else {}
        return HTMLResponse(report.render(data), headers=headers)

    @app.get("/api/experiments")
    def experiments():
        return svc.runs()

    @app.get("/api/experiments/{experiment}")
    def experiment(
        experiment: Literal[
            "E02", "E04", "E07", "E08", "E09", "E10", "E11", "E12", "E13", "E14", "E15"
        ],
    ):
        manifest, metrics = svc.latest(experiment)
        return {"manifest": manifest, "metrics": metrics}

    @app.get("/api/live")
    def live(since: Annotated[int, Query(ge=0)] = 0):
        s = svc.session
        return s.snapshot(since) | {"origin": origin(s)} if s else {"kind": None}

    @app.get("/api/live/recording")
    def live_recording(request: Request):
        """Readings of the current session as CSV, with computer and device time side by side."""
        need(request, "engineer")
        s = svc.session
        if not s or not s.readings:
            raise HTTPException(409, "nothing has been recorded")
        name = f"healthhalo-{origin(s).lower().replace(' ', '-')}.csv"
        return Response(s.csv(), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})  # fmt: skip

    @app.post("/api/live/start")
    def live_start(body: StartLive, request: Request):
        need(request, "engineer")
        if body.kind == "serial" and not body.port:
            raise HTTPException(422, "a serial port is required")
        try:
            svc.start_live(body.kind, cell=body.cell, rpt=body.rpt, speed=body.speed,
                           port=body.port)  # fmt: skip
        except KeyError:
            raise HTTPException(404, "unknown cell or test") from None
        return {"ok": True}

    @app.post("/api/live/stop")
    def live_stop(request: Request):
        need(request, "engineer")
        svc.stop_live()
        return {"ok": True}

    @app.post("/api/live/inject")
    def live_inject(body: Inject, request: Request):
        need(request, "engineer")
        if not svc.session:
            raise HTTPException(409, "no live session")
        svc.session.inject(body.fault)
        return {"ok": True}

    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app
