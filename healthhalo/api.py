"""Account, alert, assistant, voice, passport and report routes. All need a session unless listed."""

from __future__ import annotations

import hmac
import json
import logging
import platform
import queue
import re
import threading
import time
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from healthhalo import __version__, batteries, batteryc, documents, registry
from healthhalo.alerts import AlertConfig, Alerts
from healthhalo.auth import Auth, AuthError
from healthhalo.db import MIGRATIONS, Database, connect
from healthhalo.halo import Halo
from healthhalo.insight import Insight
from healthhalo.live import Event
from healthhalo.llm import LanguageModel
from healthhalo.providers import channels, parse_status, twilio_signature
from healthhalo.service import NotReady, Service
from healthhalo.settings import Settings
from healthhalo.voice import BadAudio, Voice, VoiceUnavailable

LOG = logging.getLogger("healthhalo")
COOKIE = "hh_session"
PUBLIC = {"/api/health", "/api/auth/register", "/api/auth/login", "/api/auth/verify",
          "/api/auth/resend", "/api/auth/recover", "/api/auth/reset", "/api/auth/recovery-key",
          "/api/auth/me"}  # fmt: skip
MAX_BODY, MAX_AUDIO = 64_000, 3_000_000
STOP_PAGE = ('<!doctype html><html lang="en"><meta name="viewport" content="width=device-width">'
             "<title>HEALTHHALO</title><body style='font:18px sans-serif;max-width:32em;margin:3em auto;"
             "padding:0 1em'><h1>HEALTHHALO</h1>{body}</body></html>")  # fmt: skip
ROLES = {"viewer": 0, "engineer": 1, "admin": 2}
UNRELIABLE = {"Missing values", "Data gap", "Stuck voltage", "Device restart",
              "Current sensor not responding", "Temperature sensor not responding"}  # fmt: skip


def _known(family: str) -> str:
    if family not in batteryc.FAMILIES:
        raise ValueError("unknown fault family")
    return family


Family = Annotated[str, AfterValidator(_known)]
Level = Annotated[int, Query(ge=0, le=5)]
Seed = Annotated[int, Query(ge=0, le=9999)]
Language = Literal["en", "ta", "tanglish"]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Body):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)
    country: str = Field("", max_length=5)
    phone: str = Field("", max_length=20)


class Register(Credentials):
    invite: str = Field("", max_length=200)


class RecoveryKey(Body):
    username: str = Field(max_length=64)
    recovery_key: str = Field(max_length=100)
    password: str = Field(max_length=256)


class Code(Body):
    challenge: str = Field(max_length=100)
    code: str = Field(pattern=r"^[0-9]{6}$")


class AppCode(Body):
    code: str = Field(pattern=r"^[0-9]{6}$")


class Password(Body):
    password: str = Field(max_length=256)


class Resend(Body):
    challenge: str = Field(max_length=100)


class Recover(Body):
    username: str = Field(max_length=64)
    country: str = Field(max_length=5)
    phone: str = Field(max_length=20)


class Reset(Code):
    password: str = Field(max_length=256)


class Logout(Body):
    everywhere: bool = False


class Preferences(Body):
    language: Language
    consent: dict[Literal["browser", "sms", "call", "email", "voice"], bool]


class Administer(Body):
    role: Literal["admin", "engineer", "viewer"]
    disabled: bool


class Pick(Body):
    cell: str = Field(max_length=20)
    rpt: int
    family: Family = "F01"
    level: int = Field(0, ge=0, le=5)
    seed: int = Field(0, ge=0, le=9999)


class Question(Pick):
    text: str = Field(min_length=1, max_length=500)
    language: Language | None = None


class Speak(Body):
    text: str = Field(min_length=1, max_length=600)
    language: Language


class PassportEvent(Body):
    kind: Literal["repair", "recalibration", "inspection", "note"]
    happened_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    detail: str = Field(min_length=1, max_length=500)


class Contact(Body):
    name: str = Field(min_length=1, max_length=60)
    country: str = Field(max_length=5)
    phone: str = Field(max_length=20)
    language: Language


class ContactCode(Body):
    code: str = Field(pattern=r"^[0-9]{6}$")


class ErrorCount(logging.Handler):
    """Counts logged errors since start, shown to administrators."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.count, self.last = 0, None

    def emit(self, record: logging.LogRecord) -> None:
        self.count, self.last = self.count + 1, record.created


class Hub:
    """Everything with state besides the model service."""

    def __init__(self, service: Service, settings: Settings):
        self.settings, self.service = settings, service
        self.db = connect(settings)
        self.auth = Auth(self.db, settings)
        self.channels = channels(settings, self.auth.webhook_key)
        self.auth.sms = self.channels["sms"]
        self.config = AlertConfig.load()
        self.alerts = Alerts(self.db, self.auth, self.channels, self.config)
        self.insight = Insight(service)
        self.halo = Halo(self.insight, LanguageModel.from_settings(settings))
        self.voice = Voice()
        self._events: queue.Queue = queue.Queue(maxsize=1000)
        self._stop = threading.Event()
        self._worker = threading.Thread(target=self._work, daemon=True)
        self._silent = False
        service.limits = self.config.bench.model_dump()
        service.on_event = self.live_event
        service.recordings = settings.data_dir / "recordings"
        self.started = time.time()
        self.errors = ErrorCount()
        logging.getLogger().addHandler(self.errors)

    def start(self) -> None:
        self._worker.start()

    def close(self) -> None:
        self._stop.set()
        self.service.stop_live()
        if self._worker.is_alive():
            self._worker.join(timeout=5)
        logging.getLogger().removeHandler(self.errors)
        self.db.close()

    # --- live events to alerts, off the serial thread -------------------------------------

    def live_event(self, session, event: Event) -> None:
        if event.severity in ("INFO", "CLEARED"):
            return
        if "bench limit" in event.check:
            kind, severity = "limit", "CRITICAL"
        elif event.check in UNRELIABLE or event.severity == "ABSTAIN":
            kind, severity = "data_unreliable", "DATA UNRELIABLE"
        else:
            kind, severity = "sensor_warning", "WARNING"
        item = {"kind": kind, "severity": severity, "origin": origin(session),
                "battery": session.label, "evidence": {"check": event.check, "detail": event.detail,
                                                       "device_time_s": event.at_s}}  # fmt: skip
        try:
            self._events.put_nowait(item)
        except queue.Full:
            pass  # repeats of the same event would be merged anyway

    def _work(self) -> None:
        last = 0.0
        while not self._stop.is_set():
            try:
                item = self._events.get(timeout=0.5)
                self.alerts.raise_(item.pop("kind"), item.pop("severity"), **item)
            except queue.Empty:
                pass
            except Exception as e:  # keep the worker alive; the audit log shows the failure
                LOG.exception("alert worker")
                self.db.audit("alert worker error", None, type(e).__name__)
            if time.monotonic() - last > 2:
                last = time.monotonic()
                try:
                    self._watch_silence()
                    self.alerts.tick()
                except Exception as e:
                    LOG.exception("alert worker")
                    self.db.audit("alert worker error", None, type(e).__name__)

    def _watch_silence(self) -> None:
        s = self.service.session
        silent = bool(s and s.state == "running" and time.monotonic() - s.last_line_at > 5)
        if s and silent and not self._silent:
            self.alerts.raise_("connection", "DATA UNRELIABLE", origin=origin(s), battery=s.label,
                               evidence={"check": "Silent device", "detail": "no line for 5 s"})  # fmt: skip
        self._silent = silent

    # --- recorded cells to alerts -----------------------------------------------------------

    def evaluate(self, a: dict) -> list[int]:
        out, battery = [], f"{a['cell']}, test {a['rpt']}"

        def add(kind, severity, **evidence):
            out.append(self.alerts.raise_(kind, severity, origin=a["origin"], battery=battery,
                                          evidence=evidence | {"model_run": self.service.run_id}))  # fmt: skip

        checks = ", ".join(f["label"] for f in a["findings"])
        if a["decision"] == "ABSTAIN":
            add("data_unreliable", "DATA UNRELIABLE", check=checks or "Reliability gate",
                detail=" ".join(a["assessment"]["reasons"]))  # fmt: skip
        elif a["decision"] == "WARNING":
            add(
                "sensor_warning",
                "WARNING",
                check=checks,
                detail=" ".join(a["assessment"]["reasons"]),
            )
        for e in a["assessment"]["estimates"]:
            if e["value"] < self.config.soh_notice_below:
                add("health_low", "NOTICE", check="Estimated state of health",
                    detail=f"{e['value']:.1%} ({e['lower']:.1%} to {e['upper']:.1%})")  # fmt: skip
        if a["change"]["status"] == "OUTSIDE":
            add("health_change", "WARNING", check="Change from own history",
                detail=f"{a['change']['deviation']:.1%}, limit {a['change']['limit']:.1%}")  # fmt: skip
        return out


def origin(session) -> str:
    if session.kind == "mock":
        return "SYNTHETIC"
    if session.fault.name:
        return "SIMULATED FAULT"
    return "HARDWARE" if session.kind == "serial" else "RECORDED"


def install(app: FastAPI, hub: Hub) -> None:
    """Session, role and CSRF checks for every /api route, then the routes themselves."""
    auth, db = hub.auth, hub.db

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/"):
            return await call_next(request)
        size = request.headers.get("content-length", "")
        limit = MAX_AUDIO if path == "/api/voice/listen" else MAX_BODY
        if request.method != "GET" and (not size.isdigit() or int(size) > limit):
            return JSONResponse({"detail": "The request is too large."}, 413)
        user = auth.session(request.cookies.get(COOKIE))
        request.state.user = user
        if path not in PUBLIC and not path.startswith("/api/webhooks/"):
            if not user:
                return JSONResponse({"detail": "Please sign in."}, 401)
            sent = request.headers.get("x-csrf-token", "").encode()
            if request.method != "GET" and not hmac.compare_digest(sent, user["csrf"].encode()):
                return JSONResponse({"detail": "Missing security token. Reload the page."}, 403)
        return await call_next(request)

    @app.exception_handler(AuthError)
    async def auth_error(_request, error):
        return JSONResponse({"detail": str(error)}, error.status)

    @app.exception_handler(BadAudio)
    async def bad_audio(_request, error):
        return JSONResponse({"detail": str(error)}, 422)

    @app.exception_handler(VoiceUnavailable)
    async def no_voice(_request, error):
        return JSONResponse({"detail": str(error)}, 503)

    app.include_router(routes(hub, auth, db))


def need(request: Request, role: str) -> dict:
    user = request.state.user
    if ROLES[user["role"]] < ROLES[role]:
        raise HTTPException(403, f"This needs the {role} role.")
    return user


def routes(hub: Hub, auth: Auth, db: Database) -> APIRouter:
    r = APIRouter()
    insight, alerts = hub.insight, hub.alerts

    def slow_down(request: Request, name: str, limit: int = 10, seconds: float = 60) -> None:
        client = request.client.host if request.client else "unknown"
        auth.limit.hit(f"{name}|{client}", limit, seconds)

    def full(cell: str, rpt: int, family: str, level: int, seed: int) -> dict:
        try:
            return insight.full(cell, rpt, family, level, seed)
        except KeyError:
            raise HTTPException(404, "unknown cell or test") from None

    @r.get("/api/health")
    def health():
        db.one("SELECT 1 AS ok")
        return {"status": "ok", "version": __version__, "mode": hub.settings.mode,
                "models": "ready" if not hub.service.problem else "not prepared"}  # fmt: skip

    # --- accounts -------------------------------------------------------------------------

    @r.post("/api/auth/register")
    def register(body: Register, request: Request):
        slow_down(request, "register", 6, 600)
        return auth.register(body.username, body.password, body.country, body.phone, body.invite)

    @r.post("/api/auth/login")
    def login(body: Credentials, request: Request):
        slow_down(request, "login", 15)
        return auth.login(body.username, body.password, body.country, body.phone)

    @r.post("/api/auth/verify")
    def verify(body: Code, request: Request, response: Response):
        slow_down(request, "verify", 20)
        token, user = auth.verify(body.challenge, body.code)
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/",
                            secure=hub.settings.https, max_age=12 * 3600)  # fmt: skip
        return user

    @r.post("/api/auth/resend")
    def resend(body: Resend, request: Request):
        slow_down(request, "resend")
        return auth.resend(body.challenge)

    @r.post("/api/auth/recover")
    def recover(body: Recover, request: Request):
        slow_down(request, "recover", 6, 600)
        return auth.recover(body.username, body.country, body.phone)

    @r.post("/api/auth/reset")
    def reset(body: Reset, request: Request):
        slow_down(request, "reset")
        auth.reset(body.challenge, body.code, body.password)
        return {"ok": True}

    @r.post("/api/auth/recovery-key")
    def recovery_key(body: RecoveryKey, request: Request):
        slow_down(request, "recovery-key", 6, 600)
        key = auth.reset_with_key(body.username, body.recovery_key, body.password)
        return {"ok": True} | ({"recovery_key": key} if key else {})

    @r.post("/api/profile/app")
    def start_app(body: Password, request: Request):
        slow_down(request, "start-app")
        return auth.start_app(request.state.user, body.password)

    @r.post("/api/profile/app/confirm")
    def finish_app(body: AppCode, request: Request):
        slow_down(request, "finish-app")
        return auth.finish_app(request.state.user, body.code)

    @r.get("/api/auth/me")
    def me(request: Request):
        user = request.state.user
        out: dict = {"mode": hub.settings.mode, "user": None, "invite": bool(hub.settings.invite),
               "demo_otp": auth.shows_codes and not hub.settings.demo,
               "signin": "app" if hub.settings.app_signin else "sms"}  # fmt: skip
        if user:
            out["user"] = auth.public(user) | {"csrf": user["csrf"]}
        return out

    @r.post("/api/auth/logout")
    def logout(body: Logout, request: Request, response: Response):
        auth.logout(request.cookies[COOKIE], body.everywhere, request.state.user["id"])
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @r.post("/api/profile")
    def profile(body: Preferences, request: Request):
        auth.preferences(request.state.user["id"], body.language, body.consent)
        return {"ok": True}

    @r.get("/api/contacts")
    def contacts(request: Request):
        return auth.contacts(request.state.user["id"])

    @r.post("/api/contacts")
    def add_contact(body: Contact, request: Request):
        return auth.add_contact(request.state.user["id"], body.name, body.country, body.phone,
                                body.language)  # fmt: skip

    @r.post("/api/contacts/{contact}/confirm")
    def confirm_contact(contact: int, body: ContactCode, request: Request):
        auth.confirm_contact(request.state.user["id"], contact, body.code)
        return {"ok": True}

    @r.post("/api/contacts/{contact}/remove")
    def remove_contact(contact: int, request: Request):
        auth.remove_contact(request.state.user["id"], contact)
        return {"ok": True}

    @r.get("/stop/{token}")
    def stop_page(token: str, request: Request):
        """A page, not an action: link previews in message apps must not opt anybody out."""
        slow_down(request, "stop", 20)
        return HTMLResponse(STOP_PAGE.format(body='<p>HEALTHHALO will never call or text this number '
                            'again.</p><form method="post"><button>Stop all messages</button></form>'))  # fmt: skip

    @r.post("/stop/{token}")
    def stop(token: str, request: Request):
        slow_down(request, "stop", 20)
        if not auth.stop_contact(token):
            return HTMLResponse(STOP_PAGE.format(body="<p>This link is not valid.</p>"), 404)
        return HTMLResponse(STOP_PAGE.format(body="<p>Done. You will not be contacted again.</p>"))

    # --- status reports from message providers ----------------------------------------------

    @r.post("/api/webhooks/{provider}")
    async def webhook(
        provider: Literal["twilio", "msg91", "exotel"], request: Request, key: str = ""
    ):
        slow_down(request, "webhook", 300)
        body = await request.body()
        if len(body) > MAX_BODY:
            raise HTTPException(413, "too large")
        try:
            fields, reports = parse_status(provider, request.headers.get("content-type", ""), body)
        except (ValueError, UnicodeDecodeError):
            raise HTTPException(422, "unreadable report") from None
        if provider == "twilio":
            token = hub.settings.env.get("HEALTHHALO_TWILIO_TOKEN", "")
            url = f"{hub.settings.public_url}/api/webhooks/twilio"
            good = twilio_signature(token, url, {k: str(v) for k, v in fields.items()})
            given = request.headers.get("x-twilio-signature", "")
            allowed = bool(token) and hmac.compare_digest(good.encode(), given.encode())
        else:
            given = request.headers.get("x-webhook-key") or key
            allowed = hmac.compare_digest(auth.webhook_key(provider).encode(), given.encode())
        if not allowed:
            slow_down(request, "bad webhook", 20)
            db.audit("webhook refused", None, provider)
            raise HTTPException(403, "not authorised")
        for reference, outcome in reports:
            alerts.report(reference, outcome)
        return PlainTextResponse("ok")

    @r.get("/api/security")
    def security(request: Request):
        """What the signed-in person may know about their own account."""
        user = request.state.user["id"]
        return {
            "sessions": db.all("SELECT created_at, seen_at, expires_at FROM sessions WHERE user_id = ?"
                               " ORDER BY created_at DESC", user),
            "events": db.all("SELECT at, action, detail FROM audit WHERE user_id = ? ORDER BY id DESC LIMIT 30", user),
        }  # fmt: skip

    # --- administration ---------------------------------------------------------------------

    @r.get("/api/admin")
    def admin(request: Request):
        need(request, "admin")
        return {
            "users": auth.users(),
            "audit": db.all("SELECT a.at, a.action, a.detail, u.username FROM audit a LEFT JOIN users u"
                            " ON u.id = a.user_id ORDER BY a.id DESC LIMIT 100"),
            "system": {
                "mode": hub.settings.mode, "uptime_s": round(time.time() - hub.started),
                "errors": hub.errors.count, "last_error_at": hub.errors.last,
                "database_version": len(MIGRATIONS),
                "database": "PostgreSQL" if hub.settings.database_url else "SQLite", "python": platform.python_version(),
                "channels": {k: "simulated" if c.simulated else type(c).__name__ for k, c in hub.channels.items()},
                "voice": hub.voice.available(),
                "language_model": hub.halo.model.model if hub.halo.model else None,
            },
        }  # fmt: skip

    @r.post("/api/admin/users/{user_id}")
    def administer(user_id: int, body: Administer, request: Request):
        me = need(request, "admin")
        if not db.one("SELECT 1 FROM users WHERE id = ?", user_id):
            raise HTTPException(404, "unknown user")
        auth.administer(me["id"], user_id, body.role, body.disabled)
        return {"ok": True}

    @r.post("/api/admin/backup")
    def backup(request: Request):
        me = need(request, "admin")
        name = time.strftime("healthhalo-%Y%m%d-%H%M%S.db", time.gmtime())
        path = db.backup(hub.settings.data_dir / "backups" / name)
        db.audit("backup made", me["id"], name)
        return {"file": name, "bytes": path.stat().st_size}

    @r.get("/api/admin/backups/{name}")
    def download_backup(name: str, request: Request):
        """Some hosts wipe their disk, so the administrator keeps the copy."""
        need(request, "admin")
        path = hub.settings.data_dir / "backups" / name
        if not re.fullmatch(r"healthhalo-[0-9]{8}-[0-9]{6}\.db", name) or not path.is_file():
            raise HTTPException(404, "unknown backup")
        db.audit("backup downloaded", request.state.user["id"], name)
        return FileResponse(path, filename=name, media_type="application/vnd.sqlite3")

    # --- battery intelligence ---------------------------------------------------------------

    @r.get("/api/full")
    def everything(cell: str, rpt: int, family: Family = "F01", level: Level = 0, seed: Seed = 0):
        return full(cell, rpt, family, level, seed)

    @r.get("/api/history/{cell}")
    def history(cell: str):
        try:
            return insight.history(cell)
        except KeyError:
            raise HTTPException(404, "unknown cell") from None

    @r.get("/api/batteries")
    def battery_list():
        known = batteries.load()
        return {"model_scope": known.model_scope.model_dump(), "batteries": [
            b.model_dump() | {"refusals": batteries.refusals(b, known.model_scope)}
            for b in known.batteries]}  # fmt: skip

    @r.get("/api/coherence/{cell}")
    def coherence(cell: str):
        try:
            return insight.coherence(cell)
        except KeyError:
            raise HTTPException(404, "unknown cell") from None

    @r.get("/api/datasets")
    def datasets():
        return [d.model_dump(mode="json") for d in registry.load()]

    def passport_of(cell: str) -> dict:
        events = db.all("SELECT e.id, e.kind, e.happened_on, e.detail, u.username FROM passport_events e"
                        " LEFT JOIN users u ON u.id = e.user_id WHERE battery = ? ORDER BY happened_on, e.id", cell)  # fmt: skip
        try:
            return insight.passport(cell, events)
        except KeyError:
            raise HTTPException(404, "unknown cell") from None

    @r.get("/api/passport/{cell}")
    def passport(cell: str):
        return passport_of(cell)

    @r.post("/api/passport/{cell}")
    def add_event(cell: str, body: PassportEvent, request: Request):
        user = need(request, "engineer")
        passport_of(cell)
        try:
            time.strptime(body.happened_on, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(422, "This date does not exist.") from None
        db.run("INSERT INTO passport_events (battery, kind, happened_on, detail, user_id, at)"
               " VALUES (?, ?, ?, ?, ?, ?)", cell, body.kind, body.happened_on, body.detail,
               user["id"], time.time())  # fmt: skip
        db.audit("passport event added", user["id"], f"{cell} {body.kind}")
        return {"ok": True}

    @r.get("/api/documents/{kind}")
    def document(kind: Literal["sensor", "rootcause", "rul", "passport", "alerts", "experiments"],
                 request: Request, cell: str = "", rpt: int = 0, family: Family = "F01",
                 level: Level = 0, seed: Seed = 0, download: bool = False):  # fmt: skip
        if kind == "alerts":
            html = documents.alert_history(alerts.list(request.state.user, 500))
        elif kind == "experiments":
            runs = {}
            for e in ("E07", "E08", "E09"):
                try:
                    runs[e] = hub.service.latest(e)
                except NotReady:
                    pass
            html = documents.experiments(runs)
        elif kind == "passport":
            html = documents.passport(passport_of(cell))
        else:
            a = full(cell, rpt, family, level, seed)
            if kind == "rul":
                try:
                    metrics = hub.service.latest("E08")[1]
                except NotReady:
                    metrics = None
                html = documents.rul(a, metrics)
            else:
                html = (documents.sensor if kind == "sensor" else documents.root_cause)(a)
        name = f"healthhalo-{kind}.html"
        headers = {"Content-Disposition": f'attachment; filename="{name}"'} if download else {}
        return HTMLResponse(html, headers=headers)

    # --- alerts -----------------------------------------------------------------------------

    @r.get("/api/alerts")
    def alert_list(request: Request):
        return {"alerts": alerts.list(request.state.user), "rules": hub.config.model_dump()}

    @r.post("/api/alerts/evaluate")
    def evaluate(body: Pick, request: Request):
        need(request, "engineer")
        return {
            "alerts": hub.evaluate(full(body.cell, body.rpt, body.family, body.level, body.seed))
        }

    @r.post("/api/alerts/test")
    def test_alert(request: Request):
        user = need(request, "engineer")
        slow_down(request, "test alert", 5, 300)
        db.audit("test alert", user["id"])
        return {"alert": alerts.raise_("test", "CRITICAL", origin="TEST", battery="none", evidence={
            "check": "Test", "detail": f"started by {user['username']}"})}  # fmt: skip

    @r.post("/api/alerts/{alert}/acknowledge")
    def acknowledge(alert: int, request: Request):
        return {"changed": alerts.acknowledge(alert, request.state.user["id"])}

    @r.post("/api/alerts/{alert}/shown")
    def shown(alert: int, request: Request):
        alerts.shown(alert, request.state.user["id"])
        return {"ok": True}

    # --- assistant and voice ----------------------------------------------------------------

    @r.get("/api/chat")
    def chat_history(request: Request):
        rows = db.all("SELECT role, text, meta, at FROM chat WHERE user_id = ? ORDER BY id DESC LIMIT 60",
                      request.state.user["id"])  # fmt: skip
        return [x | {"meta": json.loads(x["meta"])} for x in reversed(rows)]

    @r.post("/api/chat")
    def chat(body: Question, request: Request):
        user = request.state.user
        slow_down(request, "chat", 40)
        session = hub.service.session
        live = session.snapshot(max(0, len(session.readings) - 1)) if session else None
        if live:
            live["origin"] = origin(session)
        answer = hub.halo.ask(
            body.text, assessed=full(body.cell, body.rpt, body.family, body.level, body.seed),
            alerts=alerts.list(user, 50), live=live, language=body.language)  # fmt: skip
        for role, text, meta in (
            ("user", body.text, {}),
            ("halo", answer["text"], {k: v for k, v in answer.items() if k != "text"}),
        ):
            db.run("INSERT INTO chat (user_id, role, text, meta, at) VALUES (?, ?, ?, ?, ?)",
                   user["id"], role, text, json.dumps(meta), time.time())  # fmt: skip
        return answer

    @r.post("/api/chat/clear")
    def clear(request: Request):
        db.run("DELETE FROM chat WHERE user_id = ?", request.state.user["id"])
        return {"ok": True}

    @r.get("/api/voice")
    def voice_status():
        return hub.voice.available()

    @r.post("/api/voice/speak")
    def speak(body: Speak, request: Request):
        slow_down(request, "speak", 30)
        audio = hub.voice.speak(body.text, "ta" if body.language == "ta" else "en")
        return Response(audio, media_type="audio/wav")

    @r.post("/api/voice/listen")
    async def listen(request: Request, language: Literal["en", "ta"] = "ta"):
        """Audio is turned into text in memory and is never stored."""
        slow_down(request, "listen", 20)
        data = await request.body()
        if len(data) > MAX_AUDIO:
            raise HTTPException(413, "The recording is too large.")
        from starlette.concurrency import run_in_threadpool

        return {
            "text": await run_in_threadpool(hub.voice.listen, data, language),
            "language": language,
        }

    return r
