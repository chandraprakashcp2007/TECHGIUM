"""Sign-up without an invitation or an app, and codes shown on the page for a demonstration."""

import json
import re
import time

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from healthhalo import totp
from healthhalo.auth import ACCOUNTS_PER_DAY, Auth, AuthError
from healthhalo.db import Database
from healthhalo.providers import DeliveryError, Receipt, Unavailable
from healthhalo.server import create_app
from healthhalo.settings import Settings
from tests.conftest import make_db

INVITE = "an-invitation-for-tests"
NEW = {
    "username": "meena",
    "password": "a-long-test-phrase",
    "country": "+91",
    "phone": "9876543210",
}
OTHER = NEW | {"username": "kumar", "phone": "9876543211"}


def settings(tmp_path, **extra):
    env = {"HEALTHHALO_SECRET_KEY": Fernet.generate_key().decode(), "HEALTHHALO_DEMO_OTP": "1",
           "HEALTHHALO_INVITE": INVITE, "HEALTHHALO_ADMIN_USER": "owner"}  # fmt: skip
    return Settings(mode="production", data_dir=tmp_path / "p", env=env | extra)


@pytest.fixture
def db(tmp_path):
    made = make_db(tmp_path / "a.db")
    yield made
    made.close()


@pytest.fixture
def auth(db, tmp_path):
    return Auth(db, settings(tmp_path))


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        now = float(int(time.time()) // 30 * 30)

    monkeypatch.setattr("healthhalo.auth.time.time", lambda: Clock.now)
    return Clock


def other(code):
    return "000000" if code != "000000" else "111111"


def sign_up(auth, person=NEW, **extra):
    c = auth.register(**person, **extra)
    return auth.verify(c["challenge"], c["demo_code"])


# --- invitation ------------------------------------------------------------------------------


def test_an_account_needs_no_invitation(auth, db):
    session, user = sign_up(auth)
    assert auth.session(session) and user["role"] == "viewer" and "setup" not in user
    assert not db.row("SELECT * FROM users")["invited"]


def test_a_valid_invitation_is_recorded_and_a_wrong_one_refused(auth, db):
    sign_up(auth, invite=INVITE)
    assert db.row("SELECT * FROM users")["invited"] == 1
    with pytest.raises(AuthError, match="invitation") as e:
        auth.register(**OTHER, invite="wrong")
    assert e.value.status == 403 and len(db.all("SELECT * FROM users")) == 1


def test_the_administrators_name_still_needs_the_invitation(auth):
    for invite in ("", "wrong"):
        with pytest.raises(AuthError) as e:
            auth.register(**NEW | {"username": "OWNER"}, invite=invite)
        assert e.value.status == 403


def test_robots_cannot_open_accounts_without_end(auth, db):
    for _ in range(ACCOUNTS_PER_DAY):
        db.audit("register")
    with pytest.raises(AuthError, match="today"):
        auth.register(**NEW)
    assert auth.register(**NEW, invite=INVITE)["demo_code"]  # invited people still can


# --- the code --------------------------------------------------------------------------------


def test_a_new_request_makes_a_new_code_and_ends_the_old_one(auth, clock):
    first = auth.register(**NEW)
    assert re.fullmatch(r"\d{6}", first["demo_code"]) and first["delivery"] == "DEMO"
    with pytest.raises(AuthError, match="Wait"):
        auth.resend(first["challenge"])
    seen, c = [first["demo_code"]], first
    for _ in range(5):
        clock.now += 31
        c = auth.resend(c["challenge"])
        seen.append(c["demo_code"])
    assert len(set(seen)) >= 5  # random: one repeat in six codes is possible, two are not
    clock.now += 31
    with pytest.raises(AuthError, match="Too many"):
        auth.resend(c["challenge"])
    with pytest.raises(AuthError):
        auth.verify(first["challenge"], first["demo_code"])
    assert auth.verify(c["challenge"], c["demo_code"])


def test_a_code_works_once_and_ends_after_five_minutes(auth, clock):
    c = auth.register(**NEW)
    auth.verify(c["challenge"], c["demo_code"])
    with pytest.raises(AuthError):
        auth.verify(c["challenge"], c["demo_code"])
    late = auth.register(**OTHER)
    clock.now += 301
    with pytest.raises(AuthError):
        auth.verify(late["challenge"], late["demo_code"])


def test_five_wrong_codes_end_the_request(auth):
    c = auth.register(**NEW)
    for _ in range(5):
        with pytest.raises(AuthError):
            auth.verify(c["challenge"], other(c["demo_code"]))
    with pytest.raises(AuthError):
        auth.verify(c["challenge"], c["demo_code"])


def test_a_code_belongs_to_one_request_and_one_phone_number(auth, db):
    a, b = auth.register(**NEW), auth.register(**OTHER)
    if a["demo_code"] != b["demo_code"]:
        with pytest.raises(AuthError):
            auth.verify(b["challenge"], a["demo_code"])
    db.run("UPDATE users SET phone_mac = 'another number' WHERE username = 'meena'")
    with pytest.raises(AuthError):
        auth.verify(a["challenge"], a["demo_code"])


def test_codes_are_not_stored_or_logged(auth, db, tmp_path, caplog):
    c = auth.register(**NEW)
    raw = db.backup(tmp_path / "all.db").read_bytes()
    assert c["challenge"].encode() not in raw
    assert not [r for t in ("audit", "challenges") for r in db.all(f"SELECT * FROM {t}")
                if c["demo_code"] in [str(v) for v in r.values()]]  # fmt: skip
    assert c["demo_code"] not in caplog.text


# --- what a shown code does not prove ----------------------------------------------------------


def test_the_phone_is_never_called_verified(auth, db):
    _, user = sign_up(auth)
    assert user["phone_proof"] == "demo"


def test_a_shown_code_cannot_reset_a_password(auth):
    sign_up(auth)
    for name in ("meena", "nobody"):  # the same answer, whether or not the account exists
        with pytest.raises(AuthError, match="recovery key") as e:
            auth.recover(name, "+91", NEW["phone"])
        assert e.value.status == 409


def test_the_recovery_key_resets_the_password_and_is_replaced(auth, clock):
    session, user = sign_up(auth)
    new = auth.reset_with_key("meena", user["recovery_key"], "a-brand-new-phrase")
    assert auth.session(session) is None and new != user["recovery_key"]
    with pytest.raises(AuthError):
        auth.reset_with_key("meena", user["recovery_key"], "yet-another-phrase")
    clock.now += 31
    c = auth.login("meena", "a-brand-new-phrase", "+91", NEW["phone"])
    assert "recovery_key" not in auth.verify(c["challenge"], c["demo_code"])[1]


def test_accounts_confirmed_by_real_sms_do_not_get_a_shown_code(auth, db, clock):
    sign_up(auth)
    for proof in ("sms", "earlier"):
        db.run("UPDATE users SET phone_proof = ?", proof)
        clock.now += 31
        with pytest.raises(AuthError, match="confirmed by SMS"):
            auth.login("meena", NEW["password"], "+91", NEW["phone"])


# --- the switch --------------------------------------------------------------------------------


class Sms:
    simulated = False

    def __init__(self):
        self.sent = []

    def send(self, to, text, language, code=None):
        self.sent.append((to, code))
        return Receipt("ACCEPTED", "ok", "ref")


def test_without_the_switch_no_code_is_shown_and_the_reason_is_clear(db, tmp_path):
    off = Auth(db, settings(tmp_path, HEALTHHALO_DEMO_OTP="0"))
    with pytest.raises(AuthError, match="no SMS provider") as e:
        off.register(**NEW)
    assert e.value.status == 503 and not db.row("SELECT * FROM users")["verified"]


def test_a_real_provider_wins_over_the_switch(db, tmp_path):
    sms = Sms()
    auth = Auth(db, settings(tmp_path), sms)
    c = auth.register(**NEW)
    assert "demo_code" not in c and sms.sent[0][1] not in json.dumps(c)
    assert auth.verify(c["challenge"], sms.sent[0][1])[1]["phone_proof"] == "sms"


def test_only_clear_values_are_accepted(tmp_path):
    with pytest.raises(ValueError):
        settings(tmp_path, HEALTHHALO_DEMO_OTP="yes")
    assert not settings(tmp_path, HEALTHHALO_DEMO_OTP="0").demo_otp
    assert not settings(tmp_path, HEALTHHALO_SIGNIN="app").app_signin  # nobody is forced


def test_alerts_do_not_go_to_a_number_only_a_demo_confirmed(service, tmp_path):
    app = create_app(service, settings(tmp_path))
    hub = app.state.hub
    try:
        sign_up(hub.auth)
        sms = hub.alerts.channels["sms"] = Sms()
        hub.db.run("UPDATE users SET consent = ?", json.dumps({"sms": True}))
        hub.alerts.raise_("test", "CRITICAL", origin="TEST", battery="none", evidence={})
        assert not sms.sent
        hub.db.run("UPDATE users SET phone_proof = 'sms'")
        hub.db.run("UPDATE deliveries SET next_try = 0 WHERE channel = 'sms'")
        hub.alerts.deliver()
        assert len(sms.sent) == 1
    finally:
        hub.close()


# --- the authenticator app, by choice, and accounts that already have one ------------------------


def test_the_app_is_optional_and_then_replaces_the_shown_code(auth, db, clock):
    session, _ = sign_up(auth, NEW | {"username": "owner"}, invite=INVITE)
    user = auth.session(session)
    assert user["role"] == "viewer"  # a shown code is not enough for an administrator
    with pytest.raises(AuthError, match="password"):
        auth.start_app(user, "not-the-password")
    secret = auth.start_app(user, NEW["password"])["secret"]
    assert not auth.public(auth.session(session))["app"]  # nothing changed yet
    code = totp.code_at(secret, int(clock.now // 30))
    with pytest.raises(AuthError):
        auth.finish_app(user, other(code))
    done = auth.finish_app(user, code)
    assert done["app"] and done["role"] == "admin" and done["recovery_key"]
    clock.now += 31
    again = auth.login("owner", NEW["password"])  # no phone number needed any more
    assert again["method"] == "app" and "demo_code" not in again
    assert auth.verify(again["challenge"], totp.code_at(secret, int(clock.now // 30)))


def test_existing_app_accounts_keep_working_after_the_change(db, tmp_path, clock):
    before = settings(tmp_path, HEALTHHALO_DEMO_OTP="0", HEALTHHALO_SIGNIN="app")
    c = Auth(db, before).register("asha", NEW["password"])
    secret = c["setup"]["secret"]
    Auth(db, before).verify(c["challenge"], totp.code_at(secret, int(clock.now // 30)))
    clock.now += 31
    after = Auth(db, Settings(mode="production", data_dir=tmp_path, env=before.env | {
        "HEALTHHALO_DEMO_OTP": "1"}))  # fmt: skip
    again = after.login("asha", NEW["password"])
    assert again["method"] == "app" and "demo_code" not in again
    assert after.verify(again["challenge"], totp.code_at(secret, int(clock.now // 30)))


def test_older_databases_are_upgraded_without_a_false_claim(tmp_path):
    import sqlite3

    from healthhalo.db import MIGRATIONS

    old = sqlite3.connect(tmp_path / "old.db")
    old.executescript("".join(MIGRATIONS[:3]) + "PRAGMA user_version=3;")
    for name, hint, verified in (("sms", "10", 1), ("app", "", 1), ("open", "11", 0)):
        old.execute("INSERT INTO users (username, password_hash, phone_enc, phone_mac, phone_hint, role,"
                    " verified, created_at) VALUES (?, 'h', x'00', ?, ?, 'viewer', ?, 1)",
                    (name, name, hint, verified))  # fmt: skip
    old.commit()
    old.close()
    db = Database(tmp_path / "old.db")
    proof = {r["username"]: r["phone_proof"] for r in db.all("SELECT * FROM users")}
    assert proof == {"sms": "earlier", "app": "", "open": ""}
    db.close()


# --- over HTTP ---------------------------------------------------------------------------------


def test_the_journey_over_http(service, tmp_path):
    with TestClient(create_app(service, settings(tmp_path))) as c:
        me = c.get("/api/auth/me").json()
        assert me["demo_otp"] and me["signin"] == "sms"
        r = c.post("/api/auth/register", json=NEW).json()
        assert r["delivery"] == "DEMO"
        body = {"challenge": r["challenge"], "code": r["demo_code"]}
        user = c.post("/api/auth/verify", json=body).json()
        assert user["phone_proof"] == "demo" and c.get("/api/cells").status_code == 200
        assert c.post("/api/profile/app", json={"password": "x"}).status_code == 403  # no token
        assert "recovery" not in c.get("/api/auth/me").text


def test_with_the_switch_off_no_reply_holds_a_code(service, tmp_path):
    with TestClient(create_app(service, settings(tmp_path, HEALTHHALO_DEMO_OTP="0"))) as c:
        assert not c.get("/api/auth/me").json()["demo_otp"]
        reply = c.post("/api/auth/register", json=NEW)
        assert reply.status_code == 503 and "demo_code" not in reply.text
        assert not re.search(r"\b\d{6}\b", reply.text)


def test_unavailable_channel_still_refuses():
    with pytest.raises(DeliveryError):
        Unavailable("SMS").send("+919876543210", "x", "en")
