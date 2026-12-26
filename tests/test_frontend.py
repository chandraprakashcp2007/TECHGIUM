"""Pages on another host that forwards /api to this server."""

import time

import pytest
from fastapi.testclient import TestClient

from healthhalo import totp
from healthhalo.server import create_app
from tests.test_app_signin import INVITE, ME, settings

SITE, SECRET = "https://name.vercel.app", "s" * 40
FRONT = {"HEALTHHALO_FRONTEND_URL": SITE, "HEALTHHALO_ORIGIN_SECRET": SECRET}
VIA = {"origin": SITE, "x-healthhalo-origin-secret": SECRET, "x-real-ip": "203.0.113.7"}


@pytest.fixture
def client(service, tmp_path):
    with TestClient(create_app(service, settings(tmp_path, **FRONT))) as c:
        yield c


def test_sign_in_through_the_other_site(client):
    r = client.post("/api/auth/register", json=ME | {"invite": INVITE}, headers=VIA).json()
    code = totp.code_at(r["setup"]["secret"], int(time.time() // 30))
    body = {"challenge": r["challenge"], "code": code}
    reply = client.post("/api/auth/verify", json=body, headers=VIA)
    cookie = reply.headers["set-cookie"].lower()
    assert "samesite=strict" in cookie and "httponly" in cookie and "domain" not in cookie
    assert client.get("/api/cells", headers=VIA).status_code == 200
    assert "access-control-allow-origin" not in reply.headers


@pytest.mark.parametrize("change", [
    {"x-healthhalo-origin-secret": "wrong" * 8}, {"x-healthhalo-origin-secret": ""},
    {"origin": "https://evil.example"}, {"origin": "https://name.vercel.app.evil.example"},
    {"origin": "http://name.vercel.app"},
])  # fmt: skip
def test_other_sites_and_wrong_secrets_are_refused(client, change):
    body = ME | {"invite": INVITE}
    assert client.post("/api/auth/register", json=body, headers=VIA | change).status_code == 403


def test_the_secret_header_is_useless_when_no_frontend_is_configured(service, tmp_path):
    with TestClient(create_app(service, settings(tmp_path))) as c:
        for secret in ("", SECRET):
            h = VIA | {"x-healthhalo-origin-secret": secret}
            assert c.post("/api/auth/login", json=ME, headers=h).status_code == 403


def attempts(client, headers):
    """Sign-in attempts allowed until the limit for one address."""
    for n in range(40):
        if client.post("/api/auth/login", json=ME, headers=headers(n)).status_code == 429:
            return n
    return None


def test_limits_follow_the_visitor_and_cannot_be_escaped(client):
    assert attempts(client, lambda _: VIA) == 15
    assert attempts(client, lambda _: VIA | {"x-real-ip": "203.0.113.8"}) == 15  # another visitor
    # Without the secret, a made-up address changes nothing.
    assert attempts(client, lambda n: {"x-real-ip": f"198.51.100.{n}"}) == 15


def test_a_body_without_a_length_is_measured_and_limited(client):
    good = (part for part in (b'{"username": "asha", ', b'"password": "wrong-phrase"}'))
    h = {"content-type": "application/json"}
    assert client.post("/api/auth/login", content=good, headers=h).status_code == 401
    big = (b"x" * 10_000 for _ in range(1000))
    assert client.post("/api/auth/login", content=big, headers=h).status_code == 413


def test_unsafe_frontend_settings_are_refused(tmp_path):
    for bad in ({"HEALTHHALO_ORIGIN_SECRET": "short"}, {"HEALTHHALO_FRONTEND_URL": "http://a.example"},
                {"HEALTHHALO_FRONTEND_URL": "https://a.example/path"},
                {"HEALTHHALO_FRONTEND_URL": "*"}):  # fmt: skip
        with pytest.raises(ValueError):
            settings(tmp_path, **FRONT | bad)
