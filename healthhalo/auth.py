"""Accounts: password, one-time code, session. Two checks are always needed to sign in.

The second check is a code by SMS or, when the operator chooses it, from an authenticator app.
"""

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
from collections.abc import Mapping
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from cryptography.fernet import Fernet

from healthhalo import totp
from healthhalo.db import Database
from healthhalo.providers import Channel, DeliveryError, Receipt, Unavailable
from healthhalo.settings import Settings

CODE_SECONDS, RESEND_SECONDS, MAX_ATTEMPTS, MAX_CODES_PER_HOUR = 300, 30, 5, 6
LOCK_AFTER, LOCK_SECONDS = 5, 900
ACCOUNTS_PER_DAY = 100  # sign-up needs no invitation, so a robot must not fill the database
MAX_CONTACTS, CODES_PER_DAY = 3, 200  # the daily cap limits the bill if somebody abuses sign-up
APP_TRIES_PER_HOUR, WRONG_APP_CODES_PER_DAY = 20, 20
SESSION_SECONDS, IDLE_SECONDS = 12 * 3600, 3600
CONSENT = ("browser", "sms", "call", "email", "voice")
LANGUAGES = ("en", "ta", "tanglish")
COUNTRY_CODES = {"+91": 10, "+1": 10, "+44": 10, "+65": 8, "+94": 9, "+60": (9, 10), "+971": 9}
COMMON = {"password", "qwerty", "12345678", "healthhalo", "letmein", "iloveyou", "battery"}


class AuthError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


WRONG = "The sign-in details are not correct."
NO_PHONE_RECOVERY = (
    "Codes are only shown on the page here, so a phone number proves nothing."
    " Use the recovery key of the account."
)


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
            # Hosts generate ordinary base64; the key format wants the web-safe letters.
            return key.strip().replace("+", "-").replace("/", "_").encode()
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

    def register(
        self, username: str, password: str, country: str = "", phone: str = "", invite: str = ""
    ) -> dict:
        invited = bool(self.settings.invite) and hmac.compare_digest(
            self.settings.invite.encode(), invite.strip().encode()
        )
        if self.settings.invite and invite.strip() and not invited:
            self.db.audit("invitation refused")
            raise AuthError("The invitation code is not correct.", 403)
        if not self.settings.demo and self._admin_name(username) and not invited:
            self.db.audit("invitation refused")
            raise AuthError("This username is reserved. It needs the invitation code.", 403)
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
            raise AuthError("Use 3 to 32 letters, digits, dots, dashes or underscores.")
        check_password(username, password)
        if self.settings.app_signin:  # no phone number is asked for or stored
            number, mac = "", self._mac("no phone", username.lower())
        else:
            number = normalise_phone(country, phone)
            mac = self._mac("phone", number)
            self.limit.hit(f"phone|{mac}", 5, 3600)
        password_hash = self._hasher.hash(password)
        with self.db.transaction():
            # An unverified account must not block the real owner of a name or number.
            self.db.run("DELETE FROM users WHERE verified = 0 AND created_at < ?",
                        time.time() - 3600)  # fmt: skip
            made = self.db.row("SELECT COUNT(*) AS n FROM audit WHERE action = 'register' AND at > ?",
                               time.time() - 86400)["n"]  # fmt: skip
            if not self.settings.demo and not invited and made >= ACCOUNTS_PER_DAY:
                raise AuthError("No more accounts can be opened today. Try again tomorrow.", 429)
            if self.db.one("SELECT 1 FROM users WHERE username = ? OR phone_mac = ?",
                           username, mac):  # fmt: skip
                raise AuthError("These details cannot be used for a new account.", 409)
            self.db.run(
                "INSERT INTO users (username, password_hash, phone_enc, phone_mac, phone_hint,"
                " role, created_at, invited) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                username, password_hash, self._fernet.encrypt(number.encode()),
                mac, number[-2:], "viewer",
                time.time(), int(invited),
            )  # fmt: skip
            user = self.db.row("SELECT * FROM users WHERE username = ?", username)
            self.db.audit("register", user["id"])
        return self._challenge(user, "login")

    def login(self, username: str, password: str, country: str = "", phone: str = "") -> dict:
        user = self.db.one("SELECT * FROM users WHERE username = ?", username)
        now = time.time()
        locked = bool(user and user["locked_until"] > now)
        try:  # always spend the hashing time, so timing does not reveal whether a name exists
            self._hasher.verify(user["password_hash"] if user else self._decoy, password)
            good = user is not None
        except Argon2Error:
            good = False
        try:
            mac = self._mac("phone", normalise_phone(country, phone))
        except AuthError:
            mac = ""
        if user and not self._uses_app(user):
            good = good and hmac.compare_digest(user["phone_mac"], mac)
        if user is None or locked or not good or user["disabled"]:
            if user and not locked:
                self._failure(user)
            self.db.audit("login refused", user["id"] if user else None)
            raise AuthError(WRONG, 401)
        return self._challenge(user, "login")

    def _failure(self, user: dict) -> None:
        with self.db.transaction():
            self.db.run("UPDATE users SET failures = failures + 1 WHERE id = ?", user["id"])
            count = self.db.row("SELECT failures FROM users WHERE id = ?", user["id"])["failures"]
            if count >= LOCK_AFTER:
                self.db.run("UPDATE users SET failures = 0, locked_until = ? WHERE id = ?",
                            time.time() + LOCK_SECONDS, user["id"])  # fmt: skip
                self.db.audit("account locked", user["id"])

    # --- one-time codes --------------------------------------------------------------------

    def _uses_app(self, user: dict) -> bool:
        """Accounts with an authenticator app keep it, whatever new accounts use."""
        return bool(self.settings.app_signin or user["totp_enc"] or user["enrol"])

    @property
    def shows_codes(self) -> bool:
        """DEMO codes on the page: on this computer, or by HEALTHHALO_DEMO_OTP while no SMS works."""
        if self.settings.demo:
            return bool(self.sms.simulated)
        return self.settings.demo_otp and isinstance(self.sms, Unavailable)

    def _daily_limit(self, user_id: int, now: float) -> None:
        """Sign-in codes and contact invitations share one limit, because both cost money."""
        sent = self.db.row(
            "SELECT (SELECT COUNT(*) FROM challenges WHERE sent_at > ?)"
            " + (SELECT COUNT(*) FROM audit WHERE action = 'contact invited' AND at > ?) AS n",
            now - 86400, now - 86400,
        )  # fmt: skip
        cap = int(self.settings.env.get("HEALTHHALO_CODES_PER_DAY", CODES_PER_DAY))
        if not self.sms.simulated and sent["n"] >= cap:
            self.db.audit("daily code limit reached", user_id)
            raise AuthError("No more codes can be sent today. Try again tomorrow.", 429)

    def _app_challenge(self, user: dict) -> dict:
        """Ask for a code from the authenticator app. A new account receives its secret here."""
        now, setup = time.time(), None
        with self.db.transaction():
            tries = self.db.row("SELECT COUNT(*) AS n FROM challenges WHERE user_id = ?"
                                " AND sent_at > ?", user["id"], now - 3600)  # fmt: skip
            wrong = self.db.row("SELECT COUNT(*) AS n FROM audit WHERE user_id = ? AND at > ?"
                                " AND action = 'code refused'", user["id"], now - 86400)  # fmt: skip
            if tries["n"] >= APP_TRIES_PER_HOUR or wrong["n"] >= WRONG_APP_CODES_PER_DAY:
                raise AuthError("Too many attempts. Try again later.", 429)
            if user["enrol"] or not user["verified"]:
                secret = totp.new_secret()
                key = secrets.token_hex(16)
                setup = {"secret": secret, "link": totp.link(secret, user["username"]),
                         "recovery_key": "-".join(key[k:k + 8] for k in range(0, 32, 8))}  # fmt: skip
                self.db.run("UPDATE users SET totp_enc = ?, totp_step = 0, recovery_mac = ?"
                            " WHERE id = ?", self._fernet.encrypt(secret.encode()),
                            self._mac("recovery", key), user["id"])  # fmt: skip
            elif not user["totp_enc"]:  # it was made while sign-in used SMS
                raise AuthError("This account has no authenticator app. Ask the operator.", 403)
            self.db.run("UPDATE challenges SET used = 1 WHERE user_id = ?", user["id"])
            token = secrets.token_urlsafe(32)
            self.db.run(
                "INSERT INTO challenges (id_hash, user_id, purpose, code_mac, sent_at, expires_at)"
                " VALUES (?, ?, 'login', '', ?, ?)",
                hashlib.sha256(token.encode()).hexdigest(), user["id"], now, now + 2 * CODE_SECONDS,
            )  # fmt: skip
        out = {"challenge": token, "expires_in": 2 * CODE_SECONDS, "method": "app"}
        return out | ({"setup": setup} if setup else {})

    def _app_code(self, user: dict, code: str) -> bool:
        if not user["totp_enc"]:
            return False
        secret = self._fernet.decrypt(user["totp_enc"]).decode()
        step = totp.matching_step(secret, code, time.time(), user["totp_step"])
        if step is None:
            return False
        self.db.run("UPDATE users SET totp_step = ?, enrol = 0 WHERE id = ?", step, user["id"])
        return True

    def _challenge(self, user: dict, purpose: str) -> dict:
        if self._uses_app(user):
            return self._app_challenge(user)
        on_page = self.shows_codes and not self.settings.demo
        if on_page and purpose != "login":  # a name and a number would be enough to take an account
            raise AuthError(NO_PHONE_RECOVERY, 409)
        if on_page and user["phone_proof"] not in ("", "demo"):
            raise AuthError("This account was confirmed by SMS, which this server cannot send."
                            " Use its recovery key or ask the operator.", 403)  # fmt: skip
        now = time.time()
        with self.db.transaction():
            recent = self.db.all("SELECT sent_at FROM challenges WHERE user_id = ? AND sent_at > ?",
                                 user["id"], now - 3600)  # fmt: skip
            if len(recent) >= MAX_CODES_PER_HOUR:
                raise AuthError("Too many codes requested. Try again in an hour.", 429)
            if not on_page:
                self._daily_limit(user["id"], now)
            if recent and now - max(r["sent_at"] for r in recent) < RESEND_SECONDS:
                raise AuthError(f"Wait {RESEND_SECONDS} seconds before asking for a new code.", 429)
            self.db.run("UPDATE challenges SET used = 1 WHERE user_id = ?", user["id"])
            token, code = secrets.token_urlsafe(32), f"{secrets.randbelow(10**6):06d}"
            ident = hashlib.sha256(token.encode()).hexdigest()
            self.db.run(
                "INSERT INTO challenges (id_hash, user_id, purpose, code_mac, sent_at, expires_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                ident, user["id"], purpose, self._code_mac(ident, user, code), now,
                now + CODE_SECONDS,
            )  # fmt: skip
        try:
            receipt = (Receipt("DEMO", "shown on the page, not sent") if on_page
                       else self.send_code(self.phone(user), code))  # fmt: skip
        except DeliveryError as e:
            self.db.run("UPDATE challenges SET used = 1 WHERE id_hash = ?", ident)
            self.db.audit("code not delivered", user["id"])
            text = "The code could not be sent, so sign-in is not possible."
            if isinstance(self.sms, Unavailable):
                text = "This server has no SMS provider, so phone numbers cannot be confirmed. " + (
                    "The operator must set one up."
                )
            raise AuthError(text, 503) from e
        self.db.run("UPDATE challenges SET reference = ?, delivery = ? WHERE id_hash = ?",
                    receipt.reference, receipt.status, ident)  # fmt: skip
        self.db.audit("code issued", user["id"], receipt.status)
        out = {"challenge": token, "expires_in": CODE_SECONDS, "resend_in": RESEND_SECONDS,
               "phone_hint": user["phone_hint"], "delivery": receipt.status}  # fmt: skip
        if self.shows_codes:
            out["demo_code"] = code
        return out

    def _code_mac(self, ident: str, user: dict, code: str) -> str:
        """Bound to this request and to the account's phone number."""
        return self._mac("code", ident, str(user["id"]), user["phone_mac"], code)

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
            if c and alive and c["attempts"] < MAX_ATTEMPTS:
                self.db.run("UPDATE challenges SET attempts = attempts + 1 WHERE id_hash = ?",
                            ident)  # fmt: skip
                user = self.db.row("SELECT * FROM users WHERE id = ?", c["user_id"])
                if c["code_mac"]:
                    good = hmac.compare_digest(c["code_mac"], self._code_mac(ident, user, code))
                else:
                    good = self._app_code(user, code)
                if good:
                    self.db.run("UPDATE challenges SET used = 1 WHERE id_hash = ?", ident)
                    return self._proven(user, c)
            user_id = c["user_id"] if c else None
            self.db.audit("code refused", user_id)
        raise wrong

    def _proven(self, user: dict, challenge: dict) -> dict:
        """Record what the code really showed. A code on the page never counts as a confirmed phone."""
        if challenge["code_mac"]:
            on_page = challenge["delivery"] in ("DEMO", "SIMULATED")
            proof = (user["phone_proof"] or "demo") if on_page else "sms"
            self.db.run("UPDATE users SET phone_proof = ? WHERE id = ?", proof, user["id"])
        return self.db.row("SELECT * FROM users WHERE id = ?", user["id"])

    def _new_key(self, user_id: int) -> str:
        """A recovery key: 128 random bits, shown once, stored as a keyed hash."""
        key = secrets.token_hex(16)
        self.db.run("UPDATE users SET recovery_mac = ? WHERE id = ?",
                    self._mac("recovery", key), user_id)  # fmt: skip
        return "-".join(key[k : k + 8] for k in range(0, 32, 8))

    def _sms_only(self) -> None:
        if self.settings.app_signin:
            raise AuthError("This server uses an authenticator app. No code is sent.", 409)

    def resend(self, token: str) -> dict:
        self._sms_only()
        ident = hashlib.sha256(token.encode()).hexdigest()
        c = self.db.one("SELECT * FROM challenges WHERE id_hash = ? AND used = 0", ident)
        if not c:
            raise AuthError("Start again from the sign-in page.", 401)
        return self._challenge(
            self.db.row("SELECT * FROM users WHERE id = ?", c["user_id"]), c["purpose"]
        )

    def verify(self, token: str, code: str) -> tuple[str, dict]:
        user = self._redeem(token, code, "login")
        if user["disabled"]:
            raise AuthError(WRONG, 401)
        session, csrf, now = secrets.token_urlsafe(32), secrets.token_urlsafe(24), time.time()
        extra = {}
        with self.db.transaction():
            if self.shows_codes and not self.settings.demo and not user["recovery_mac"]:
                extra["recovery_key"] = self._new_key(user["id"])  # the only way back in
            self.db.run("UPDATE users SET verified = 1, failures = 0 WHERE id = ?", user["id"])
            self._promote(user)
            self.db.run("DELETE FROM sessions WHERE expires_at < ?", now)
            self.db.run("INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?)",
                        hashlib.sha256(session.encode()).hexdigest(), user["id"], csrf, now, now,
                        now + SESSION_SECONDS)  # fmt: skip
            self.db.audit("signed in", user["id"])
        return session, self.public(user) | {"csrf": csrf} | extra

    def _promote(self, user: dict) -> None:
        if self._first_admin(user):
            self.db.run("UPDATE users SET role = 'admin' WHERE id = ?", user["id"])
            self.db.audit("first administrator", user["id"])
            user["role"] = "admin"

    def _admin_name(self, username: str) -> bool:
        named = self.settings.env.get("HEALTHHALO_ADMIN_USER", "")
        return bool(named) and named.lower() == username.lower()

    def _first_admin(self, user: dict) -> bool:
        """Demo: the first verified account. Production: the operator's chosen name, and only
        when an invitation code kept strangers from registering that name first."""
        if self.db.one("SELECT 1 FROM users WHERE role = 'admin' AND verified = 1"):
            return False
        if self.settings.demo:
            return True
        # A code shown on the page protects nothing, so an administrator needs a real second check.
        real = bool(user["totp_enc"]) or user["phone_proof"] in ("sms", "earlier")
        return self._admin_name(user["username"]) and bool(user["invited"]) and real

    # --- recovery ----------------------------------------------------------------------------

    def recover(self, username: str, country: str, phone: str) -> dict:
        """The reply is the same whether or not the account exists (except the demo code)."""
        self._sms_only()
        if self.shows_codes and not self.settings.demo:  # before looking, so names stay private
            raise AuthError(NO_PHONE_RECOVERY, 409)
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

    def reset_with_key(self, username: str, key: str, password: str) -> str:
        """The recovery key replaces a forgotten password or a lost phone, once.

        Returns the next key, or nothing when the authenticator app must be set up again.
        """
        check_password(username, password)
        user = self.db.one("SELECT * FROM users WHERE username = ? AND verified = 1", username)
        mac = self._mac("recovery", key.strip().lower().replace("-", ""))
        good = hmac.compare_digest((user or {}).get("recovery_mac") or "none", mac)
        if user is None or not good or user["disabled"]:
            self.db.audit("recovery refused", user["id"] if user else None)
            raise AuthError("The username or recovery key is not correct.", 401)
        with self.db.transaction():
            self.db.run("UPDATE users SET password_hash = ?, failures = 0, locked_until = 0"
                        " WHERE id = ?", self._hasher.hash(password), user["id"])  # fmt: skip
            if self._uses_app(user):
                self.enrol_again(username)
                return ""
            self.db.run("DELETE FROM sessions WHERE user_id = ?", user["id"])
            self.db.run("UPDATE challenges SET used = 1 WHERE user_id = ?", user["id"])
            self.db.audit("password reset", user["id"])
            return self._new_key(user["id"])

    # --- authenticator app, by choice --------------------------------------------------------

    def _confirm_password(self, user: dict, password: str) -> None:
        self.limit.hit(f"password|{user['id']}", 5, 900)
        try:
            self._hasher.verify(user["password_hash"], password)
        except Argon2Error:
            raise AuthError("The password is not correct.", 403) from None

    def start_app(self, user: dict, password: str) -> dict:
        """Make a secret. Nothing changes for the account until a code from the app is given."""
        self._confirm_password(user, password)
        if user["totp_enc"]:
            raise AuthError("This account already uses an authenticator app.", 409)
        secret = totp.new_secret()
        self.db.run("UPDATE users SET totp_new = ? WHERE id = ?",
                    self._fernet.encrypt(secret.encode()), user["id"])  # fmt: skip
        return {"secret": secret, "link": totp.link(secret, user["username"])}

    def finish_app(self, user: dict, code: str) -> dict:
        self.limit.hit(f"app|{user['id']}", 10, 900)
        with self.db.transaction():
            now = self.db.row("SELECT * FROM users WHERE id = ?", user["id"])
            step = None
            if now["totp_new"]:
                secret = self._fernet.decrypt(now["totp_new"]).decode()
                step = totp.matching_step(secret, code, time.time(), 0)
            if step is None:
                raise AuthError("The code is wrong. Check the clock of your phone.", 401)
            self.db.run("UPDATE users SET totp_enc = totp_new, totp_new = x'', totp_step = ?,"
                        " enrol = 0 WHERE id = ?", step, user["id"])  # fmt: skip
            self.db.audit("authenticator app added", user["id"])
            now = self.db.row("SELECT * FROM users WHERE id = ?", user["id"])
            self._promote(now)
            return self.public(now) | {"recovery_key": self._new_key(user["id"])}

    def enrol_again(self, username: str) -> bool:
        """The next correct password shows a new app secret. For the operator and for recovery."""
        with self.db.transaction():
            user = self.db.one("SELECT * FROM users WHERE username = ? AND verified = 1", username)
            if user:
                self.db.run("UPDATE users SET enrol = 1, totp_enc = x'', recovery_mac = ''"
                            " WHERE id = ?", user["id"])  # fmt: skip
                self.db.run("DELETE FROM sessions WHERE user_id = ?", user["id"])
                self.db.run("UPDATE challenges SET used = 1 WHERE user_id = ?", user["id"])
                self.db.audit("authenticator reset", user["id"])
        return bool(user)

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
            ident = self.db.insert(
                "INSERT INTO contacts (user_id, name, phone_enc, phone_mac, phone_hint, language,"
                " code_mac, code_expires, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                user_id, name, self._fernet.encrypt(number.encode()), mac, number[-2:], language,
                self._mac("contact", mac, code), now + 2 * CODE_SECONDS, now,
            )  # fmt: skip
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
            if c and alive:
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
                "phone_proof": user["phone_proof"], "app": bool(user["totp_enc"]),
                "consent": dict.fromkeys(CONSENT, False) | json.loads(user["consent"]),
                "created_at": user["created_at"]}  # fmt: skip

    def preferences(self, user_id: int, language: str, consent: Mapping[Any, bool]) -> None:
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
