"""Sign-in with an authenticator app, for a server without an SMS provider."""

import time

import pytest
from fastapi.testclient import TestClient

from healthhalo import totp
from healthhalo.auth import WRONG_APP_CODES_PER_DAY, Auth, AuthError
from healthhalo.server import create_app
from healthhalo.settings import Settings
from tests.conftest import make_db

INVITE = "an-invitation-for-tests"
ME = {"username": "asha", "password": "a-long-test-phrase"}


def settings(tmp_path, **extra):
    from cryptography.fernet import Fernet

    env = {"HEALTHHALO_SECRET_KEY": Fernet.generate_key().decode(), "HEALTHHALO_SIGNIN": "app",
           "HEALTHHALO_INVITE": INVITE, "HEALTHHALO_ADMIN_USER": "asha"}  # fmt: skip
    return Settings(mode="production", data_dir=tmp_path / "p", env=env | extra)


@pytest.fixture
def auth(tmp_path):
    db = make_db(tmp_path / "a.db")
    yield Auth(db, settings(tmp_path))
    db.close()


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        now = float(int(time.time()) // 30 * 30)

    monkeypatch.setattr("healthhalo.auth.time.time", lambda: Clock.now)
    return Clock


def code(secret, now, steps=0):
    return totp.code_at(secret, int(now // 30) + steps)


def enrol(auth, clock):
    first = auth.register(**ME, invite=INVITE)
    _, user = auth.verify(first["challenge"], code(first["setup"]["secret"], clock.now))
    clock.now += 30
    return first["setup"], user


def test_codes_match_the_published_test_values():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # RFC 6238, appendix B, last 6 of 8 digits
    for second, expected in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"),
                             (2000000000, "279037"), (20000000000, "353130")):  # fmt: skip
        assert totp.code_at(secret, second // 30) == expected


def test_first_sign_in_sets_up_the_app_and_later_ones_ask_for_its_code(auth, clock):
    setup, user = enrol(auth, clock)
    assert user["role"] == "admin" and user["phone_hint"] == ""
    stored = auth.db.one("SELECT * FROM users")
    assert setup["secret"].encode() not in stored["totp_enc"] and auth.phone(stored) == ""
    again = auth.login(**ME)
    assert "setup" not in again and setup["secret"] not in str(again)
    assert auth.verify(again["challenge"], code(setup["secret"], clock.now))[0]


def test_a_code_works_once_and_not_when_old(auth, clock):
    setup, _ = enrol(auth, clock)
    now = code(setup["secret"], clock.now)
    auth.verify(auth.login(**ME)["challenge"], now)
    for bad in (now, code(setup["secret"], clock.now, -1), code(setup["secret"], clock.now, 3)):
        with pytest.raises(AuthError):
            auth.verify(auth.login(**ME)["challenge"], bad)


def test_guessing_stops_for_the_day(auth, clock):
    setup, _ = enrol(auth, clock)
    refused = 0
    with pytest.raises(AuthError, match="Too many"):
        for _ in range(8):
            c = auth.login(**ME)["challenge"]
            clock.now += 600
            for _ in range(5):
                with pytest.raises(AuthError):
                    auth.verify(c, code(setup["secret"], clock.now, 50))
                refused += 1
    assert refused == WRONG_APP_CODES_PER_DAY


def test_password_alone_or_invitation_alone_is_not_enough(auth, clock):
    with pytest.raises(AuthError, match="invitation"):
        auth.register(**ME, invite="wrong")
    enrol(auth, clock)
    with pytest.raises(AuthError):
        auth.login("asha", "another-long-phrase")
    for call in (lambda: auth.recover("asha", "+91", "9876543210"), lambda: auth.resend("x")):
        with pytest.raises(AuthError, match="authenticator"):
            call()


def test_recovery_key_works_once_and_asks_for_a_new_setup(auth, clock):
    setup, _ = enrol(auth, clock)
    session, _ = auth.verify(auth.login(**ME)["challenge"], code(setup["secret"], clock.now))
    with pytest.raises(AuthError):
        auth.reset_with_key("asha", "0" * 32, "a-brand-new-phrase")
    auth.reset_with_key("asha", setup["recovery_key"].upper(), "a-brand-new-phrase")
    assert auth.session(session) is None  # everybody is signed out
    with pytest.raises(AuthError):
        auth.reset_with_key("asha", setup["recovery_key"], "yet-another-phrase")
    new = auth.login("asha", "a-brand-new-phrase")
    assert new["setup"]["secret"] != setup["secret"]
    with pytest.raises(AuthError):
        auth.verify(new["challenge"], code(setup["secret"], clock.now, 1))
    assert auth.verify(new["challenge"], code(new["setup"]["secret"], clock.now))[0]


def test_an_account_made_with_sms_cannot_enrol_with_its_password_only(auth, clock):
    enrol(auth, clock)
    auth.db.run("UPDATE users SET totp_enc = x'', recovery_mac = ''")
    with pytest.raises(AuthError, match="operator"):
        auth.login(**ME)
    with pytest.raises(AuthError):
        auth.reset_with_key("asha", "", "a-brand-new-phrase")
    assert auth.enrol_again("asha") and not auth.enrol_again("nobody")
    assert "setup" in auth.login(**ME)


def test_unsafe_settings_are_refused(tmp_path):
    for bad in ({"HEALTHHALO_INVITE": "short"}, {"HEALTHHALO_INVITE": ""},
                {"HEALTHHALO_SIGNIN": "none"}):  # fmt: skip
        with pytest.raises(ValueError):
            settings(tmp_path, **bad)
    assert not Settings(env={"HEALTHHALO_SIGNIN": "app"}).app_signin  # demo mode ignores it


def test_a_strangers_account_never_becomes_administrator(tmp_path):
    """Without an invitation code, anybody could register the operator's chosen name first."""
    db = make_db(tmp_path / "b.db")
    env = settings(tmp_path).env | {"HEALTHHALO_SIGNIN": "sms", "HEALTHHALO_INVITE": ""}
    open_server = Auth(db, Settings(mode="production", data_dir=tmp_path, env=env))
    row = {"username": "asha", "totp_enc": b"x", "phone_proof": "sms"}
    assert not open_server._first_admin(row | {"invited": 0})
    assert open_server._first_admin(row | {"invited": 1})
    db.close()


def test_the_whole_journey_over_http(service, tmp_path):
    with TestClient(create_app(service, settings(tmp_path))) as c:
        assert c.get("/api/auth/me").json() == {"mode": "production", "user": None,
                                                "invite": True, "signin": "app",
                                                "demo_otp": False}  # fmt: skip
        assert c.post("/api/auth/register", json=ME).status_code == 403
        r = c.post("/api/auth/register", json=ME | {"invite": INVITE}).json()
        assert "demo_code" not in r
        now = code(r["setup"]["secret"], time.time())
        user = c.post("/api/auth/verify", json={"challenge": r["challenge"], "code": now}).json()
        assert user["role"] == "admin" and c.get("/api/cells").status_code == 200
        everything = c.get("/api/admin").text + c.get("/api/auth/me").text
        assert r["setup"]["secret"] not in everything and "totp" not in everything
        h = {"X-CSRF-Token": user["csrf"]}
        consent = {"browser": False, "sms": True, "call": False, "email": False, "voice": False}
        c.post("/api/profile", json={"language": "en", "consent": consent}, headers=h)
        assert c.post("/api/alerts/test", json={}, headers=h).status_code == 200
