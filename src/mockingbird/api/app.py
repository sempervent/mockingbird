"""FastAPI application for health, control, and the ambient UI."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from mockingbird import DISPLAY_VERSION
from mockingbird.api.auth import RateLimiter, require_admin, require_read
from mockingbird.config import Settings
from mockingbird.events.schema import NotificationEvent
from mockingbird.runtime.appliance import Appliance

UI_DIR = Path(__file__).resolve().parent.parent / "ui" / "static"


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)


def create_app(settings: Settings, appliance: Appliance) -> FastAPI:
    app = FastAPI(title="Mockingbird", version=DISPLAY_VERSION, docs_url=None, redoc_url=None)
    read_dep = require_read(settings)
    admin_dep = require_admin(settings)
    limiter = RateLimiter(settings.server.rate_limit_per_minute)

    @app.middleware("http")
    async def limit_request_size(request: Request, call_next):  # type: ignore[no-untyped-def]
        length = request.headers.get("content-length")
        if length:
            try:
                declared = int(length)
            except ValueError:
                return JSONResponse({"detail": "invalid content-length"}, status_code=400)
            if declared > settings.server.max_request_bytes:
                return JSONResponse({"detail": "request too large"}, status_code=413)
        if request.method in {"POST", "PUT", "PATCH"}:
            body = await request.body()
            if len(body) > settings.server.max_request_bytes:
                return JSONResponse({"detail": "request too large"}, status_code=413)
        if request.url.path.startswith("/api/"):
            client = request.client.host if request.client else "unknown"
            if not limiter.allow(client):
                return JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
        return await call_next(request)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "state": appliance.state.value}

    @app.get("/readyz")
    async def readyz() -> JSONResponse:
        status = appliance.provider_status or await appliance.refresh_health()
        functions = {
            "listen": bool(status.get("stt", {}).get("available")),
            "think": bool(status.get("llm", {}).get("available")),
            "speak": bool(status.get("tts", {}).get("available")),
            "monitor": bool(status.get("prometheus", {}).get("available")),
        }
        ready = functions["listen"] and functions["think"] and functions["speak"]
        payload = {
            "ready": ready,
            "state": appliance.state.value,
            "functions": functions,
            "providers": status,
        }
        return JSONResponse(payload, status_code=200 if ready else 503)

    @app.get("/metrics")
    async def metrics() -> Response:
        return Response(appliance.metrics.render(), media_type="text/plain; version=0.0.4")

    @app.get("/api/v1/status", dependencies=[Depends(read_dep)])
    async def status() -> dict[str, object]:
        snap = appliance.snapshot()
        return {
            "version": DISPLAY_VERSION,
            "device": settings.device.name,
            "state": snap.state,
            "muted": snap.muted,
            "transcript": snap.transcript,
            "response": snap.response,
            "audio_rms": snap.audio_rms,
            "providers": snap.providers,
            "last_error": snap.last_error,
            "demo_mode": snap.demo_mode,
            "notifications": snap.notifications,
            "listening": snap.listening,
            "wake_status": snap.wake_status,
        }

    @app.get("/api/v1/events", dependencies=[Depends(read_dep)])
    async def events(request: Request) -> StreamingResponse:
        async def generate() -> AsyncIterator[bytes]:
            while True:
                if await request.is_disconnected():
                    break
                snap = appliance.snapshot()
                payload = {
                    "state": snap.state,
                    "muted": snap.muted,
                    "transcript": snap.transcript,
                    "response": snap.response,
                    "audio_rms": snap.audio_rms,
                    "providers": snap.providers,
                    "last_error": snap.last_error,
                    "demo_mode": snap.demo_mode,
                    "listening": snap.listening,
                    "wake_status": snap.wake_status,
                    "notifications": snap.notifications,
                }
                yield f"data: {json.dumps(payload)}\n\n".encode()
                await asyncio.sleep(0.5)

        return StreamingResponse(generate(), media_type="text/event-stream")

    @app.post("/api/v1/chat", dependencies=[Depends(admin_dep)])
    async def chat(body: ChatRequest) -> dict[str, str]:
        reply = await appliance.chat_text(body.text)
        return {"reply": reply}

    @app.post("/api/v1/listen", dependencies=[Depends(admin_dep)])
    async def listen() -> dict[str, object]:
        snap = await appliance.run_conversation(trigger="api")
        return {"state": snap.state, "transcript": snap.transcript, "response": snap.response}

    @app.post("/api/v1/simulate", dependencies=[Depends(admin_dep)])
    async def simulate() -> dict[str, object]:
        snap = await appliance.simulate()
        return {"state": snap.state, "transcript": snap.transcript, "response": snap.response}

    @app.post("/api/v1/mute", dependencies=[Depends(admin_dep)])
    async def mute() -> dict[str, bool]:
        appliance.mute()
        return {"muted": True}

    @app.post("/api/v1/unmute", dependencies=[Depends(admin_dep)])
    async def unmute() -> dict[str, bool]:
        appliance.unmute()
        return {"muted": False}

    @app.post("/api/v1/interrupt", dependencies=[Depends(admin_dep)])
    async def interrupt() -> dict[str, str]:
        await appliance.interrupt()
        return {"state": appliance.state.value}

    @app.post("/api/v1/speak", dependencies=[Depends(admin_dep)])
    async def speak(body: SpeakRequest) -> dict[str, str]:
        await appliance.speak_text(body.text)
        return {"spoken": body.text}

    @app.post("/api/v1/notifications", dependencies=[Depends(admin_dep)])
    async def publish_notification(event: NotificationEvent) -> dict[str, bool]:
        accepted = await appliance.handle_notification(event)
        return {"accepted": accepted}

    @app.get("/api/v1/history", dependencies=[Depends(read_dep)])
    async def history() -> dict[str, object]:
        return appliance.history_view()

    @app.get("/api/v1/operations", dependencies=[Depends(read_dep)])
    async def operations() -> dict[str, object]:
        return await appliance.operations_view()

    @app.get("/api/v1/errands", dependencies=[Depends(read_dep)])
    async def errands() -> dict[str, object]:
        return await appliance.errands_view()

    @app.get("/api/v1/notifications", dependencies=[Depends(read_dep)])
    async def notifications() -> dict[str, object]:
        return appliance.notifications_view()

    @app.get("/api/v1/audio", dependencies=[Depends(read_dep)])
    async def audio() -> dict[str, object]:
        return appliance.audio_view()

    @app.get("/api/v1/diagnostics", dependencies=[Depends(read_dep)])
    async def diagnostics() -> dict[str, object]:
        return appliance.diagnostics_view()

    @app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        index_path = UI_DIR / "index.html"
        if not index_path.is_file():
            raise HTTPException(status_code=404, detail="UI is not installed")
        return HTMLResponse(index_path.read_text(encoding="utf-8"))

    if UI_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=UI_DIR), name="static")
    return app
