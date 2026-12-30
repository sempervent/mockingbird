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
from mockingbird.api.auth import (
    RateLimiter,
    extract_bearer,
    is_localhost,
    operator_authenticated,
    require_admin,
    require_read,
    token_matches,
)
from mockingbird.api.session import SESSION_COOKIE, SessionStore
from mockingbird.config import Settings
from mockingbird.events.schema import NotificationEvent
from mockingbird.runtime.appliance import Appliance

UI_DIR = Path(__file__).resolve().parent.parent / "ui" / "static"


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class IntentRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class ActionRequestBody(BaseModel):
    capability: str = Field(min_length=1, max_length=80)
    arguments: dict[str, object] = Field(default_factory=dict)
    confirmed: bool = False


class PresentationRequest(BaseModel):
    view: str | None = None
    profile: str | None = None
    persist: bool = False


class DashboardConfigRequest(BaseModel):
    profile: str | None = None
    hidden_widgets: list[str] | None = None
    widget_order: list[str] | None = None


class ConfirmationRequest(BaseModel):
    confirm: bool = True


class NotificationAckRequest(BaseModel):
    event_id: str = Field(min_length=1, max_length=80)


def create_app(settings: Settings, appliance: Appliance) -> FastAPI:
    app = FastAPI(title="Mockingbird", version=DISPLAY_VERSION, docs_url=None, redoc_url=None)
    sessions = SessionStore(settings.companion.session_ttl_seconds)
    read_dep = require_read(settings, sessions)
    admin_dep = require_admin(settings, sessions)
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
                    "presentation": appliance.household.presentation.state.as_dict(),
                    "quiet_mode": appliance.household.presentation.state.quiet_mode,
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

    @app.post("/api/v1/session")
    async def create_session(request: Request) -> JSONResponse:
        token = extract_bearer(request.headers.get("authorization"))
        role = None
        if token_matches(token, settings.server.admin_token):
            role = "admin"
        elif token_matches(token, settings.server.read_token):
            role = "read"
        elif is_localhost(request) and not settings.server.lan_exposure:
            role = "admin" if not settings.server.admin_token else "read"
            if not settings.server.admin_token:
                role = "admin"
        if role is None:
            raise HTTPException(status_code=401, detail="session authentication required")
        session = sessions.create(role)
        response = JSONResponse({"role": session.role, "csrf_token": session.csrf_token})
        response.set_cookie(
            SESSION_COOKIE,
            session.session_id,
            httponly=True,
            samesite="strict",
            secure=False,
            max_age=int(settings.companion.session_ttl_seconds),
        )
        return response

    @app.get("/api/v1/dashboard", dependencies=[Depends(read_dep)])
    async def dashboard(request: Request) -> dict[str, object]:
        return await appliance.household.dashboard(
            operator_authenticated=operator_authenticated(request, settings, sessions)
        )

    @app.get("/api/v1/presentation", dependencies=[Depends(read_dep)])
    async def presentation() -> dict[str, object]:
        appliance.household.presentation.tick()
        return appliance.household.presentation.state.as_dict()

    @app.post("/api/v1/presentation", dependencies=[Depends(admin_dep)])
    async def set_presentation(body: PresentationRequest) -> dict[str, object]:
        if body.profile:
            appliance.household.presentation.set_profile(body.profile)
        if body.view:
            appliance.household.presentation.show(body.view, persist=body.persist)
        return appliance.household.presentation.state.as_dict()

    @app.get("/api/v1/integrations", dependencies=[Depends(read_dep)])
    async def integrations() -> dict[str, object]:
        return {"integrations": appliance.household.registry.list_integrations()}

    @app.get("/api/v1/capabilities", dependencies=[Depends(read_dep)])
    async def capabilities() -> dict[str, object]:
        return {"capabilities": appliance.household.registry.list_capabilities()}

    @app.get("/api/v1/integrations/health", dependencies=[Depends(read_dep)])
    async def integration_health() -> dict[str, object]:
        return {"integrations": await appliance.household.registry.health()}

    @app.post("/api/v1/intent", dependencies=[Depends(admin_dep)])
    async def intent(request: Request, body: IntentRequest) -> dict[str, object]:
        return await appliance.household.handle_text(
            body.text,
            operator_authenticated=operator_authenticated(request, settings, sessions),
            source="simulator",
        )

    @app.post("/api/v1/actions", dependencies=[Depends(admin_dep)])
    async def actions(request: Request, body: ActionRequestBody) -> dict[str, object]:
        arguments = {str(key): value for key, value in body.arguments.items()}
        return await appliance.household.execute_capability(
            body.capability,
            arguments,
            operator_authenticated=operator_authenticated(request, settings, sessions),
            confirmed=body.confirmed,
            source="api",
        )

    @app.get("/api/v1/receipts", dependencies=[Depends(read_dep)])
    async def receipts() -> dict[str, object]:
        return {"receipts": appliance.household.store.list_receipts()}

    @app.get("/api/v1/dashboard/config", dependencies=[Depends(read_dep)])
    async def dashboard_config() -> dict[str, object]:
        state = appliance.household.presentation.state
        return {
            "profile": state.profile,
            "widget_order": list(state.widget_order),
            "hidden_widgets": list(state.hidden_widgets),
            "privacy": appliance.household.presentation.privacy_mode(operator_authenticated=False),
        }

    @app.post("/api/v1/dashboard/config", dependencies=[Depends(admin_dep)])
    async def set_dashboard_config(body: DashboardConfigRequest) -> dict[str, object]:
        presentation = appliance.household.presentation
        if body.profile:
            presentation.set_profile(body.profile)
        if body.widget_order is not None:
            presentation.state.widget_order = list(body.widget_order)
        if body.hidden_widgets is not None:
            presentation.state.hidden_widgets = list(body.hidden_widgets)
        presentation._save_preferences()
        return {
            "profile": presentation.state.profile,
            "widget_order": list(presentation.state.widget_order),
            "hidden_widgets": list(presentation.state.hidden_widgets),
        }

    @app.get("/api/v1/confirmations", dependencies=[Depends(read_dep)])
    async def confirmations() -> dict[str, object]:
        context = appliance.household.context
        return {
            "pending": context.pending_capability,
            "arguments": context.pending_arguments,
            "confirmation_id": context.pending_confirmation,
        }

    @app.post("/api/v1/confirmations", dependencies=[Depends(admin_dep)])
    async def resolve_confirmation(
        request: Request, body: ConfirmationRequest
    ) -> dict[str, object]:
        if not body.confirm:
            return await appliance.household.handle_text("Cancel that.", source="api")
        return await appliance.household.handle_text(
            "confirm",
            operator_authenticated=operator_authenticated(request, settings, sessions),
            source="api",
        )

    @app.post("/api/v1/notifications/ack", dependencies=[Depends(admin_dep)])
    async def acknowledge(body: NotificationAckRequest) -> dict[str, object]:
        return await appliance.household.execute_capability(
            "notifications.ack",
            {"event_id": body.event_id},
            operator_authenticated=True,
            source="api",
        )

    @app.get("/api/v1/shopping", dependencies=[Depends(read_dep)])
    async def shopping() -> dict[str, object]:
        return appliance.household.shopping.summary(
            appliance.household.presentation.state.selected_list
        )

    @app.get("/api/v1/chores", dependencies=[Depends(read_dep)])
    async def chores() -> dict[str, object]:
        return {"items": appliance.household.chores.list_chores()}

    @app.get("/api/v1/reminders", dependencies=[Depends(read_dep)])
    async def reminders() -> dict[str, object]:
        return {"items": appliance.household.reminders.list_reminders()}

    @app.get("/api/v1/agenda", dependencies=[Depends(read_dep)])
    async def agenda() -> dict[str, object]:
        from datetime import datetime
        from zoneinfo import ZoneInfo

        day = datetime.now(ZoneInfo(settings.calendar.timezone))
        return {"events": appliance.household.calendar.agenda(day)}

    @app.get("/api/v1/widgets", dependencies=[Depends(read_dep)])
    async def widgets() -> dict[str, object]:
        return {"widgets": appliance.household.widgets.list_widgets()}

    @app.get("/api/v1/applications", dependencies=[Depends(read_dep)])
    async def applications() -> dict[str, object]:
        return {"applications": appliance.household.applications.as_dicts()}

    @app.get("/api/v1/integrations/commission", dependencies=[Depends(admin_dep)])
    async def commission() -> dict[str, object]:
        result = await appliance.household.nexus.execute("integrations.commission", {})
        return result

    @app.post("/api/v1/integrations/test", dependencies=[Depends(admin_dep)])
    async def integration_test(body: IntentRequest) -> dict[str, object]:
        return await appliance.household.nexus.execute("integrations.test", {"name": body.text})

    @app.get("/companion", response_class=HTMLResponse)
    async def companion() -> HTMLResponse:
        path = UI_DIR / "companion.html"
        if not path.is_file():
            raise HTTPException(status_code=404, detail="companion UI is not installed")
        return HTMLResponse(path.read_text(encoding="utf-8"))

    @app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        index_path = UI_DIR / "index.html"
        if not index_path.is_file():
            raise HTTPException(status_code=404, detail="UI is not installed")
        return HTMLResponse(index_path.read_text(encoding="utf-8"))

    if UI_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=UI_DIR), name="static")
    return app
