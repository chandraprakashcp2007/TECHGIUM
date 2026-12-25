"""Accounts: password, phone, one-time code, session. Two checks are always needed to sign in."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from collections import defaultdict, deque

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from cryptography.fernet import Fernet

from healthhalo.db import Database
from healthhalo.providers import Channel, DeliveryError, Unavailable
from healthhalo.settings import Settings

CODE_SECONDS, RESEND_SECONDS, MAX_ATTEMPTS, MAX_CODES_PER_HOUR = 300, 30, 5, 6
LOCK_AFTER, LOCK_SECONDS = 5, 900
MAX_CONTACTS, CODES_PER_DAY = 3, 200  # the daily cap limits the bill if somebody abuses sign-up
SESSION_SECONDS, IDLE_SECONDS = 12 * 3600, 3600
CONSENT = ("browser", "sms", "call", "email", "voice")
LANGUAGES = ("en", "ta", "tanglish")
COUNTRY_CODES = {"+91": 10, "+1": 10, "+44": 10, "+65": 8, "+94": 9, "+60": (9, 10), "+971": 9}
COMMON = {"password", "qwerty", "12345678", "healthhalo", "letmein", "iloveyou", "battery"}


class AuthError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


WRONG = "The username, password or phone number is not correct."


def normalise_phone(country: str, phone: str) -> str:
    digits = re.sub(r"[\s()-]", "", phone)
    size = COUNTRY_CODES.get(country)
    if size is None:
        raise AuthError("This country code is not supported.")
    sizes = size if isinstance(size, tuple) else (size,)
    valid = digits.isascii() and digits.isdigit() and len(digits) in sizes
    if not valid or (country == "+91" and digits[0] not in "6789"):
        raise AuthError("The phone number is not valid for this country.")
    return country + digits


def check_password(username: str, password: str) -> None:
    low = password.lower()
    if not 10 <= len(password) <= 128:
        raise AuthError("Use a password of 10 to 128 characters.")
    if username.lower() in low or low.strip("0123456789!@#$%.") in COMMON or len(set(low)) < 5:
        raise AuthError("This password is too easy to guess.")


class RateLimit:
    """Sliding window in memory. One process only, which is how this server runs."""

    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, seconds: float) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 5000:  # forget visitors who left
                for k in [k for k, q in self._hits.items() if not q or q[-1] < now - 3600]:
                    del self._hits[k]
            q = self._hits[key]
            while q and q[0] < now - seconds:
                q.popleft()
            if len(q) >= limit:
                raise AuthError("Too many requests. Wait a little and try again.", 429)
            q.append(now)


class Auth:
    def __init__(self, db: Database, settings: Settings, sms: Channel | None = None):
        self.db, self.settings, self.sms = db, settings, sms or Unavailable("SMS")
        self._key = self._load_key()
        self._fernet = Fernet(self._key)
        self._hasher = PasswordHasher()
        self._decoy = self._hasher.hash(secrets.token_hex(16))
        self.limit = RateLimit()

    def _load_key(self) -> bytes:
        if key := self.settings.env.get("HEALTHHALO_SECRET_KEY"):
            return key.encode()
        if not self.settings.demo:
            raise RuntimeError("production mode needs HEALTHHALO_SECRET_KEY")
        path = self.settings.data_dir / "secret.key"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                f.write(Fernet.generate_key())
        return path.read_bytes()

    def _mac(self, *parts: str) -> str:
        return hmac.new(self._key, "\0".join(parts).encode(), hashlib.sha256).hexdigest()

    def phone(self, user: dict) -> str:
        return self._fernet.decrypt(user["phone_enc"]).decode()

    # --- registration and sign-in ----------------------------------------------------------

    def register(self, username: str, password: str, country: str, phone: str) -> dict:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
            raise AuthError("Use 3 to 32 letters, digits, dots, dashes or underscores.")
        check_password(username, password)
        number = normalise_phone(country, phone)
        self.limit.hit(f"phone|{self._mac('phone', number)}", 5, 3600)
        password_hash = self._hasher.hash(password)
        with self.db.transaction():
            # An unverified account must not block the real owner of a name or number.
            self.db.run("DELETE FROM users WHERE verified = 0 AND created_at < ?",
                        time.time() - 3600)  # fmt: skip
            if self.db.one("SELECT 1 FROM users WHERE username = ? OR phone_mac = ?",
                           username, self._mac("phone", number)):  # fmt: skip
                raise AuthError("This username or phone number cannot be used.", 409)
            self.db.run(
                "INSERT INTO users (username, password_hash, phone_enc, phone_mac, phone_hint,"
                " role, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                username, password_hash, self._fernet.encrypt(number.encode()),
                self._mac("phone", number), number[-2:], "viewer",
                time.time(),
            )  # fmt: skip
            user = self.db.one("SELECT * FROM users WHERE username = ?", username)
            self.db.audit("register", user["id"])
        return self._challenge(user, "login")

    def login(self, username: str, password: str, country: str, phone: str) -> dict:
        user = self.db.one("SELECT * FROM users WHERE username = ?", username)
        now = time.time()
        locked = bool(user and user["locked_until"] > now)
        try:  # always spend the hashing time, so timing does not reveal whether a name exists
            self._hasher.verify(user["password_hash"] if user else self._decoy, password)
            good = bool(user)
        except Argon2Error:
            good = False
        try:
            mac = self._mac("phone", normalise_phone(country, phone))
        except AuthError:
            mac = ""
        good = good and hmac.compare_digest(user["phone_mac"], mac) and not user["disabled"]
        if locked or not good:
            if user and not locked:
                self._failure(user)
            self.db.audit("login refused", user["id"] if user else None)
            raise AuthError(WRONG, 401)
        return self._challenge(user, "login")

    def _failure(self, user: dict) -> None:
        with self.db.transaction():
            self.db.run("UPDATE users SET failures = failures + 1 WHERE id = ?", user["id"])
            count = self.db.one("SELECT failures FROM users WHERE id = ?", user["id"])["failures"]
            if count >= LOCK_AFTER:
                self.db.run("UPDATE users SET failures = 0, locked_until = ? WHERE id = ?",
                            time.time() + LOCK_SECONDS, user["id"])  # fmt: skip
                self.db.audit("account locked", user["id"])

    # --- one-time codes --------------------------------------------------------------------

    def _daily_limit(self, user_id: int, now: float) -> None:
        """Sign-in codes and contact invitations share one limit, because both cost money."""
        sent = self.db.one(
            "SELECT (SELECT COUNT(*) FROM challenges WHERE sent_at > ?)"
            " + (SELECT COUNT(*) FROM audit WHERE action = 'contact invited' AND at > ?) AS n",
            now - 86400, now - 86400,
        )  # fmt: skip
        cap = int(self.settings.env.get("HEALTHHALO_CODES_PER_DAY", CODES_PER_DAY))
        if not self.sms.simulated and sent["n"] >= cap:
            self.db.audit("daily code limit reached", user_id)
            raise AuthError("No more codes can be sent today. Try again tomorrow.", 429)

    def _challenge(self, user: dict, purpose: str) -> dict:
        now = time.time()
        with self.db.transaction():
            recent = self.db.all("SELECT sent_at FROM challenges WHERE user_id = ? AND sent_at > ?",
                                 user["id"], now - 3600)  # fmt: skip
            if len(recent) >= MAX_CODES_PER_HOUR:
                raise AuthError("Too many codes requested. Try again in an hour.", 429)
            self._daily_limit(user["id"], now)
            if recent and now - max(r["sent_at"] for r in recent) < RESEND_SECONDS:
                raise AuthError(f"Wait {RESEND_SECONDS} seconds before asking for a new code.", 429)
            self.db.run("UPDATE challenges SET used = 1 WHERE user_id = ?", user["id"])
            token, code = secrets.token_urlsafe(32), f"{secrets.randbelow(10**6):06d}"
            ident = hashlib.sha256(token.encode()).hexdigest()
            self.db.run(
                "INSERT INTO challenges (id_hash, user_id, purpose, code_mac, sent_at, expires_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                ident, user["id"], purpose, self._mac("code", ident, code), now,
                now + CODE_SECONDS,
            )  # fmt: skip
        try:
            receipt = self.send_code(self.phone(user), code)
        except DeliveryError:
            self.db.run("UPDATE challenges SET used = 1 WHERE id_hash = ?", ident)
            self.db.audit("code not delivered", user["id"])
            raise AuthError(
                "The code could not be sent, so sign-in is not possible.", 503
            ) from None
        self.db.run("UPDATE challenges SET reference = ?, delivery = ? WHERE id_hash = ?",
                    receipt.reference, receipt.status, ident)  # fmt: skip
        self.db.audit("code issued", user["id"], receipt.status)
        out = {"challenge": token, "expires_in": CODE_SECONDS, "resend_in": RESEND_SECONDS,
               "phone_hint": user["phone_hint"], "delivery": receipt.status}  # fmt: skip
        if self.settings.demo and self.sms.simulated:
            out["demo_code"] = code
        return out

    def send_code(self, number: str, code: str):
        text = f"HEALTHHALO code: {code}. It expires in 5 minutes. Do not share it."
        return self.sms.send(number, text, "en", code=code)

    def _redeem(self, token: str, code: str, purpose: str) -> dict:
        ident = hashlib.sha256(token.encode()).hexdigest()
        wrong = AuthError("The code is wrong or has expired.", 401)
        with self.db.transaction():
            c = self.db.one("SELECT * FROM challenges WHERE id_hash = ? AND purpose = ?",
                            ident, purpose)  # fmt: skip
            alive = c and not c["used"] and c["expires_at"] > time.time()
            if alive and c["attempts"] < MAX_ATTEMPTS:
                self.db.run("UPDATE challenges SET attempts = attempts + 1 WHERE id_hash = ?",
                            ident)  # fmt: skip
                good = hmac.compare_digest(c["code_mac"], self._mac("code", ident, code))
                if good:
                    self.db.run("UPDATE challenges SET used = 1 WHERE id_hash = ?", ident)
                    return self.db.one("SELECT * FROM users WHERE id = ?", c["user_id"])
            user_id = c["user_id"] if c else None
            self.db.audit("code refused", user_id)
        raise wrong

    def resend(self, token: str) -> dict:
        ident = hashlib.sha256(token.encode()).hexdigest()
        c = self.db.one("SELECT * FROM challenges WHERE id_hash = ? AND used = 0", ident)
        if not c:
            raise AuthError("Start again from the sign-in page.", 401)
        return self._challenge(
            self.db.one("SELECT * FROM users WHERE id = ?", c["user_id"]), c["purpose"]
        )

    def verify(self, token: str, code: str) -> tuple[str, dict]:
        user = self._redeem(token, code, "login")
        if user["disabled"]:
            raise AuthError(WRONG, 401)
        session, csrf, now = secrets.token_urlsafe(32), secrets.token_urlsafe(24), time.time()
        with self.db.transaction():
            self.db.run("UPDATE users SET verified = 1, failures = 0 WHERE id = ?", user["id"])
            if self._first_admin(user):
                self.db.run("UPDATE users SET role = 'admin' WHERE id = ?", user["id"])
                self.db.audit("first administrator", user["id"])
                user["role"] = "admin"
            self.db.run("DELETE FROM sessions WHERE expires_at < ?", now)
            self.db.run("INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?)",
                        hashlib.sha256(session.encode()).hexdigest(), user["id"], csrf, now, now,
                        now + SESSION_SECONDS)  # fmt: skip
            self.db.audit("signed in", user["id"])
        return session, self.public(user) | {"csrf": csrf}

    def _first_admin(self, user: dict) -> bool:
        """Demo: the first verified account. Production: only the name set by the operator."""
        if self.db.one("SELECT 1 FROM users WHERE role = 'admin' AND verified = 1"):
            return False
        named = self.settings.env.get("HEALTHHALO_ADMIN_USER", "")
        return self.settings.demo or (bool(named) and named.lower() == user["username"].lower())

    # --- recovery ----------------------------------------------------------------------------

    def recover(self, username: str, country: str, phone: str) -> dict:
        """The reply is the same whether or not the account exists (except the demo code)."""
        user = self.db.one("SELECT * FROM users WHERE username = ? AND verified = 1", username)
        mac = self._mac("phone", normalise_phone(country, phone))
        self.db.audit("recovery requested", user["id"] if user else None)
        if user and hmac.compare_digest(user["phone_mac"], mac) and not user["disabled"]:
            try:
                return self._challenge(user, "reset")
            except AuthError as e:
                if e.status != 429 or self.settings.demo:
                    raise
        return {"challenge": secrets.token_urlsafe(32), "expires_in": CODE_SECONDS,
                "resend_in": RESEND_SECONDS, "phone_hint": phone[-2:],
                "delivery": "SIMULATED" if self.sms.simulated else "ACCEPTED"}  # fmt: skip

    def reset(self, token: str, code: str, password: str) -> None:
        if not 10 <= len(password) <= 128:  # check before the code is used up
            raise AuthError("Use a password of 10 to 128 characters.")
        user = self._redeem(token, code, "reset")
        check_password(user["username"], password)
        with self.db.transaction():
            self.db.run("UPDATE users SET password_hash = ?, failures = 0, locked_until = 0"
                        " WHERE id = ?", self._hasher.hash(password), user["id"])  # fmt: skip
            self.db.run("DELETE FROM sessions WHERE user_id = ?", user["id"])
            self.db.audit("password reset", user["id"])

    # --- sessions ----------------------------------------------------------------------------

    def session(self, token: str | None) -> dict | None:
        if not token:
            return None
        ident, now = hashlib.sha256(token.encode()).hexdigest(), time.time()
        row = self.db.one(
            "SELECT u.*, s.csrf, s.seen_at, s.expires_at FROM sessions s JOIN users u"
            " ON u.id = s.user_id WHERE s.token_hash = ?", ident)  # fmt: skip
        if not row or row["disabled"]:
            return None
        if row["expires_at"] < now or row["seen_at"] < now - IDLE_SECONDS:
            self.db.run("DELETE FROM sessions WHERE token_hash = ?", ident)
            return None
        if now - row["seen_at"] > 60:
            self.db.run("UPDATE sessions SET seen_at = ? WHERE token_hash = ?", now, ident)
        return row

    def logout(self, token: str, everywhere: bool, user_id: int) -> None:
        if everywhere:
            self.db.run("DELETE FROM sessions WHERE user_id = ?", user_id)
        else:
            self.db.run("DELETE FROM sessions WHERE token_hash = ?",
                        hashlib.sha256(token.encode()).hexdigest())  # fmt: skip
        self.db.audit("signed out", user_id, "all sessions" if everywhere else "")

    # --- emergency contacts ------------------------------------------------------------------

    def contacts(self, user_id: int) -> list[dict]:
        rows = self.db.all("SELECT * FROM contacts WHERE user_id = ? ORDER BY id", user_id)
        return [{"id": c["id"], "name": c["name"], "phone_hint": c["phone_hint"],
                 "language": c["language"], "confirmed": c["confirmed_at"] is not None,
                 "stop_link": f"{self.settings.public_url}/stop/{self.stop_token(c['id'])}"}
                for c in rows]  # fmt: skip

    def add_contact(self, user_id: int, name: str, country: str, phone: str, language: str) -> dict:
        """The contact receives a code. Nobody is called until that code has been given back."""
        number, now = normalise_phone(country, phone), time.time()
        self.limit.hit(f"contact|{user_id}", 6, 3600)
        mac, code = self._mac("phone", number), f"{secrets.randbelow(10**6):06d}"
        self.limit.hit(f"invited|{mac}", 3, 3600)  # several accounts may not flood one person
        with self.db.transaction():
            self._daily_limit(user_id, now)
            old = self.db.one("SELECT * FROM contacts WHERE user_id = ? AND phone_mac = ?",
                              user_id, mac)  # fmt: skip
            if self.db.one("SELECT 1 FROM blocked_phones WHERE phone_mac = ?", mac):
                raise AuthError("This number asked not to be contacted.", 409)
            if old and old["confirmed_at"]:
                raise AuthError("This number is already a contact.", 409)
            if self.db.one("SELECT 1 FROM users WHERE id = ? AND phone_mac = ?", user_id, mac):
                raise AuthError("Use the number of another person.")
            if not old and len(self.contacts(user_id)) >= MAX_CONTACTS:
                raise AuthError(f"At most {MAX_CONTACTS} contacts are possible.", 409)
            self.db.run("DELETE FROM contacts WHERE user_id = ? AND phone_mac = ?", user_id, mac)
            ident = self.db.run(
                "INSERT INTO contacts (user_id, name, phone_enc, phone_mac, phone_hint, language,"
                " code_mac, code_expires, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                user_id, name, self._fernet.encrypt(number.encode()), mac, number[-2:], language,
                self._mac("contact", mac, code), now + 2 * CODE_SECONDS, now,
            ).lastrowid  # fmt: skip
        try:
            receipt = self.send_code(number, code)
        except DeliveryError as e:
            self.db.run("DELETE FROM contacts WHERE id = ?", ident)
            raise AuthError(f"The code could not be sent: {e}.", 503) from None
        self.db.audit("contact invited", user_id, receipt.status)
        out = {"id": ident, "delivery": receipt.status}
        if self.settings.demo and self.sms.simulated:
            out["demo_code"] = code
        return out

    def confirm_contact(self, user_id: int, ident: int, code: str) -> None:
        with self.db.transaction():
            c = self.db.one("SELECT * FROM contacts WHERE id = ? AND user_id = ?", ident, user_id)
            alive = c and c["code_expires"] > time.time() and c["attempts"] < MAX_ATTEMPTS
            if alive:
                self.db.run("UPDATE contacts SET attempts = attempts + 1 WHERE id = ?", ident)
                if hmac.compare_digest(c["code_mac"], self._mac("contact", c["phone_mac"], code)):
                    self.db.run("UPDATE contacts SET confirmed_at = ?, code_expires = 0 WHERE id = ?",
                                time.time(), ident)  # fmt: skip
                    self.db.audit("contact confirmed", user_id)
                    return
        raise AuthError("The code is wrong or has expired.", 401)

    def remove_contact(self, user_id: int, ident: int) -> None:
        self.db.run("DELETE FROM contacts WHERE id = ? AND user_id = ?", ident, user_id)
        self.db.audit("contact removed", user_id)

    def stop_token(self, ident: int) -> str:
        return f"{ident}-{self._mac('stop', str(ident))[:32]}"

    def stop_contact(self, token: str) -> bool:
        """A contact opts out for good, without an account."""
        ident, _, _ = token.partition("-")
        if not ident.isascii() or not ident.isdigit() or len(ident) > 12:
            return False
        if not hmac.compare_digest(self.stop_token(int(ident)).encode(), token.encode()):
            return False
        c = self.db.one("SELECT * FROM contacts WHERE id = ?", int(ident))
        if c:
            with self.db.transaction():
                self.db.run(
                    "INSERT OR IGNORE INTO blocked_phones VALUES (?, ?)",
                    c["phone_mac"],
                    time.time(),
                )
                self.db.run("DELETE FROM contacts WHERE phone_mac = ?", c["phone_mac"])
                self.db.audit("contact opted out", c["user_id"])
        return True

    def webhook_key(self, provider: str) -> str:
        return self._mac("webhook", provider)[:40]

    # --- profile and administration ----------------------------------------------------------

    @staticmethod
    def public(user: dict) -> dict:
        return {"id": user["id"], "username": user["username"], "role": user["role"],
                "phone_hint": user["phone_hint"], "language": user["language"],
                "consent": dict.fromkeys(CONSENT, False) | json.loads(user["consent"]),
                "created_at": user["created_at"]}  # fmt: skip

    def preferences(self, user_id: int, language: str, consent: dict[str, bool]) -> None:
        self.db.run("UPDATE users SET language = ?, consent = ? WHERE id = ?", language,
                    json.dumps({k: bool(consent.get(k)) for k in CONSENT}), user_id)  # fmt: skip
        self.db.audit("preferences changed", user_id,
                      ",".join(k for k in CONSENT if consent.get(k)))  # fmt: skip

    def users(self) -> list[dict]:
        rows = self.db.all("SELECT * FROM users ORDER BY id")
        return [self.public(u) | {"verified": bool(u["verified"]), "disabled": bool(u["disabled"]),
                                  "locked": u["locked_until"] > time.time()} for u in rows]  # fmt: skip

    def administer(self, admin_id: int, user_id: int, role: str, disabled: bool) -> None:
        with self.db.transaction():
            self.db.run("UPDATE users SET role = ?, disabled = ? WHERE id = ?",
                        role, int(disabled), user_id)  # fmt: skip
            if not self.db.one("SELECT 1 FROM users WHERE role = 'admin' AND disabled = 0"
                               " AND verified = 1"):  # fmt: skip
                raise AuthError("At least one active administrator must remain.", 409)
            if disabled:
                self.db.run("DELETE FROM sessions WHERE user_id = ?", user_id)
            self.db.audit("user changed", admin_id, f"user {user_id}: {role}, disabled={disabled}")
