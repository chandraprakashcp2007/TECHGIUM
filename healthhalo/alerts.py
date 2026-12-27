"""Alert engine: one record per event, consent-aware delivery, retries and escalation."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from healthhalo.auth import Auth
from healthhalo.db import Database
from healthhalo.manifest import ROOT
from healthhalo.messages import SEVERITIES, TEXT, alert_text
from healthhalo.providers import Channel, DeliveryError

CONFIG_FILE = ROOT / "config" / "alerts.yaml"
# Where the evidence came from. Only HARDWARE may be described as a real measurement now.
ORIGINS = ("HARDWARE", "RECORDED", "SIMULATED FAULT", "SYNTHETIC", "TEST")
SIMULATED = ("SIMULATED FAULT", "SYNTHETIC")
OUTSIDE = {"NOTICE": (), "INFO": (), "WARNING": ("sms", "email"), "CRITICAL": ("sms", "email"),
           "DATA UNRELIABLE": ("sms", "email")}  # fmt: skip


class BenchLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_current_ma: float = Field(gt=0)
    max_voltage_v: float = Field(gt=0, le=5)
    max_temperature_c: float = Field(gt=0)
    temperature_disagreement_c: float = Field(gt=0)


class AlertConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(min_length=1)
    bench: BenchLimits
    soh_notice_below: float = Field(gt=0, lt=1)
    repeat_after_s: float = Field(gt=0)
    escalate_after_s: float = Field(gt=0)
    max_calls_per_hour: int = Field(ge=0)
    retries: int = Field(ge=1, le=10)
    retry_wait_s: float = Field(ge=0)

    @classmethod
    def load(cls, path: Path = CONFIG_FILE) -> AlertConfig:
        import yaml

        return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


class Alerts:
    def __init__(self, db: Database, auth: Auth, channels: dict[str, Channel],
                 config: AlertConfig, clock: Callable[[], float] = time.time):  # fmt: skip
        self.db, self.auth, self.channels = db, auth, channels
        self.config, self.clock = config, clock

    def raise_(self, kind: str, severity: str, *, origin: str, battery: str, evidence: dict) -> int:
        """Record an event. Repeats inside the window update the same alert and send nothing."""
        if kind not in TEXT or severity not in SEVERITIES or origin not in ORIGINS:
            raise ValueError("unknown alert kind, severity or origin")
        now, key = self.clock(), f"{kind}|{severity}|{origin}|{battery}"
        with self.db.transaction():
            same = self.db.one(
                "SELECT id FROM alerts WHERE event_key = ? AND last_seen > ? ORDER BY id DESC",
                key, now - self.config.repeat_after_s)  # fmt: skip
            if same:
                self.db.run("UPDATE alerts SET last_seen = ?, count = count + 1 WHERE id = ?",
                            now, same["id"])  # fmt: skip
                return same["id"]
            alert = self.db.insert(
                "INSERT INTO alerts (event_key, kind, severity, origin, battery, evidence,"
                " created_at, last_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                key, kind, severity, origin, battery, json.dumps(evidence), now, now,
            )  # fmt: skip
        for user in self._people():
            self._queue(alert, user, "app", True, "DELIVERED", "Shown in the application.")
            if user["consent"].get("browser"):
                self._queue(alert, user, "browser", True, "WAITING", "Shown when a page is open.")
            for channel in OUTSIDE[severity]:
                agreed = bool(user["consent"].get(channel))
                self._queue(alert, user, channel, agreed, "QUEUED" if agreed else "SKIPPED",
                            "" if agreed else "No consent for this channel.")  # fmt: skip
        self.deliver()
        return alert

    def _people(self) -> list[dict]:
        rows = self.db.all("SELECT * FROM users WHERE verified = 1 AND disabled = 0")
        return [u | {"consent": json.loads(u["consent"])} for u in rows]

    def _queue(self, alert: int, user: dict, channel: str, consent: bool, status: str,
               detail: str) -> None:  # fmt: skip
        outside = self.channels.get("call" if channel.startswith("contact:") else channel)
        mode = "DEMO" if outside is None or outside.simulated else "PRODUCTION"
        now = self.clock()
        self.db.run(
            "INSERT OR IGNORE INTO deliveries (alert_id, user_id, channel, status, mode, next_try,"
            " consent, detail, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            alert, user["id"], channel, status, mode if channel not in ("app", "browser") else "LOCAL",
            now if status == "QUEUED" else None, int(consent), detail, now)  # fmt: skip

    def deliver(self) -> None:
        """Send what is due. A row is claimed first, so it can never be sent twice at once."""
        now = self.clock()
        due = self.db.all(
            "SELECT d.*, a.kind, a.origin, a.severity FROM deliveries d JOIN alerts a"
            " ON a.id = d.alert_id WHERE d.status = 'QUEUED' AND d.next_try <= ?", now)  # fmt: skip
        for d in due:
            claimed = self.db.run(
                "UPDATE deliveries SET status = 'SENDING', attempts = attempts + 1 WHERE id = ?"
                " AND status = 'QUEUED'", d["id"]).rowcount  # fmt: skip
            if not claimed:
                continue
            if d["channel"].startswith("contact:"):
                self._call_contact(d)
                continue
            user = self.db.row("SELECT * FROM users WHERE id = ?", d["user_id"])
            # Consent may have been withdrawn while the message waited.
            if not json.loads(user["consent"]).get(d["channel"]) or user["disabled"]:
                self._mark(d["id"], "SKIPPED", "No consent for this channel.")
                continue
            simulated = d["origin"] in SIMULATED
            text = alert_text(d["kind"], user["language"], simulated)
            channel = self.channels[d["channel"]]
            try:
                if d["channel"] == "email":  # no address is collected, so only a demo is possible
                    if not channel.simulated:
                        raise DeliveryError("no verified e-mail address is stored")
                    receipt = channel.send("", text, user["language"])
                elif not self.auth.phone(user) or (
                    user["phone_proof"] not in ("sms", "earlier") and not channel.simulated
                ):  # never message a number that only a demo code "confirmed"
                    raise DeliveryError("no confirmed phone number is stored")
                else:
                    receipt = channel.send(self.auth.phone(user), text, user["language"])
                self._mark(d["id"], receipt.status, receipt.detail, receipt.reference)
            except DeliveryError as e:
                self._again(d["id"], d["attempts"] + 1, "FAILED", str(e))

    def _call_contact(self, d: dict) -> None:
        """Consent is read again here: a contact may have opted out while the call waited."""
        c = self.db.one("SELECT c.* FROM contacts c JOIN users u ON u.id = c.user_id WHERE c.id = ?"
                        " AND c.user_id = ? AND confirmed_at IS NOT NULL AND u.disabled = 0",
                        int(d["channel"].split(":")[1]), d["user_id"])  # fmt: skip
        if not c:
            self._mark(d["id"], "SKIPPED", "The contact is no longer confirmed.")
            return
        text = alert_text(d["kind"], c["language"], d["origin"] in SIMULATED)
        try:
            r = self.channels["call"].send(self.auth.phone(c), text, c["language"])
            self._mark(d["id"], r.status, r.detail, r.reference)
        except DeliveryError as e:
            self._again(d["id"], d["attempts"] + 1, "FAILED", str(e))

    def _again(self, delivery: int, attempts: int, final: str, detail: str) -> None:
        """Queue another try with a growing wait, or give up after the configured number."""
        if attempts >= self.config.retries:
            self._mark(delivery, final, detail)
            return
        wait = self.config.retry_wait_s * 2 ** (attempts - 1)
        self.db.run("UPDATE deliveries SET status = 'QUEUED', next_try = ?, detail = ?, at = ?"
                    " WHERE id = ?", self.clock() + wait, detail, self.clock(), delivery)  # fmt: skip

    def _mark(self, delivery: int, status: str, detail: str, reference: str = "") -> None:
        self.db.run("UPDATE deliveries SET status = ?, detail = ?, reference = ?, next_try = NULL,"
                    " at = ? WHERE id = ?", status, detail, reference, self.clock(), delivery)  # fmt: skip

    def report(self, reference: str, outcome: str) -> bool:
        """A provider reports what happened. Repeated or late reports change nothing."""
        with self.db.transaction():
            code = self.db.run("UPDATE challenges SET delivery = ? WHERE reference = ?"
                               " AND delivery = 'ACCEPTED'", outcome, reference)  # fmt: skip
            d = self.db.one("SELECT * FROM deliveries WHERE reference = ? AND status = 'ACCEPTED'",
                            reference)  # fmt: skip
            if not d:
                return bool(code.rowcount)
            if outcome in ("DELIVERED", "ANSWERED"):
                self._mark(d["id"], outcome, "Reported by the provider.", reference)
            else:
                self._again(
                    d["id"], d["attempts"], outcome, f"Provider reported: {outcome.lower()}."
                )
        return True

    def tick(self) -> None:
        """Run regularly: retries, then calls for critical alerts nobody has acknowledged."""
        self.deliver()
        now = self.clock()
        waiting = self.db.all(
            "SELECT * FROM alerts WHERE severity = 'CRITICAL' AND acknowledged_at IS NULL"
            " AND escalated = 0 AND created_at <= ?", now - self.config.escalate_after_s)  # fmt: skip
        for a in waiting:
            self.db.run("UPDATE alerts SET escalated = 1 WHERE id = ?", a["id"])
            for user in self._people():
                agreed = bool(user["consent"].get("call"))
                recent = self.db.row(
                    "SELECT COUNT(*) AS n FROM deliveries WHERE user_id = ? AND channel = 'call'"
                    " AND status != 'SKIPPED' AND at > ?", user["id"], now - 3600)["n"]  # fmt: skip
                allowed = agreed and recent < self.config.max_calls_per_hour
                reason = (
                    ""
                    if allowed
                    else (
                        "Hourly call limit reached." if agreed else "No consent for this channel."
                    )
                )
                self._queue(
                    a["id"], user, "call", agreed, "QUEUED" if allowed else "SKIPPED", reason
                )
                for c in self.db.all("SELECT id FROM contacts WHERE user_id = ?"
                                     " AND confirmed_at IS NOT NULL", user["id"]):  # fmt: skip
                    name = f"contact:{c['id']}"
                    recent = self.db.row(
                        "SELECT COUNT(*) AS n FROM deliveries WHERE user_id = ? AND channel = ?"
                        " AND status != 'SKIPPED' AND at > ?", user["id"], name, now - 3600)["n"]  # fmt: skip
                    ok = recent < self.config.max_calls_per_hour
                    self._queue(a["id"], user, name, True, "QUEUED" if ok else "SKIPPED",
                                "" if ok else "Hourly call limit reached.")  # fmt: skip
        if waiting:
            self.deliver()

    def acknowledge(self, alert: int, user_id: int) -> bool:
        done = self.db.run("UPDATE alerts SET acknowledged_by = ?, acknowledged_at = ? WHERE id = ?"
                           " AND acknowledged_at IS NULL", user_id, self.clock(), alert)  # fmt: skip
        if done.rowcount:
            self.db.audit("alert acknowledged", user_id, f"alert {alert}")
        return bool(done.rowcount)

    def shown(self, alert: int, user_id: int) -> None:
        self.db.run("UPDATE deliveries SET status = 'DELIVERED', detail = 'Shown by the browser.',"
                    " at = ? WHERE alert_id = ? AND user_id = ? AND channel = 'browser'"
                    " AND status = 'WAITING'", self.clock(), alert, user_id)  # fmt: skip

    def list(self, user: dict, limit: int = 100) -> list[dict]:
        rows = self.db.all("SELECT a.*, u.username AS acknowledged_name FROM alerts a LEFT JOIN users u"
                           " ON u.id = a.acknowledged_by ORDER BY a.id DESC LIMIT ?", limit)  # fmt: skip
        sent = self.db.all("SELECT alert_id, channel, status, mode, attempts, detail, at, consent"
                           " FROM deliveries WHERE user_id = ? ORDER BY id", user["id"])  # fmt: skip
        for a in rows:
            simulated = a["origin"] in SIMULATED
            a["evidence"] = json.loads(a["evidence"])
            a["text"] = {k: alert_text(a["kind"], k, simulated) for k in ("en", "ta", "tanglish")}
            a["deliveries"] = [d for d in sent if d["alert_id"] == a["id"]]
        return rows
