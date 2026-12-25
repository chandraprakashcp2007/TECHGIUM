"""Check a running server without signing in or changing anything.

uv run python scripts/smoke.py [http://127.0.0.1:8765]
"""

import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"


def get(path, headers=None):
    try:
        r = urllib.request.urlopen(
            urllib.request.Request(BASE + path, headers=headers or {}), timeout=10
        )
        return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def main() -> int:
    status, headers, body = get("/api/health")
    health = json.loads(body) if status == 200 else {}
    checks = {
        "server answers": status == 200 and health.get("status") == "ok",
        "models are prepared": health.get("models") == "ready",
        "page loads": get("/")[0] == 200,
        "3D library is served": get("/vendor/three.module.js")[0] == 200,
        "private data needs sign-in": get("/api/status")[0] == 401 and get("/api/alerts")[0] == 401,
        "security headers are set": "default-src 'self'"
        in headers.get("Content-Security-Policy", "")
        and headers.get("X-Content-Type-Options") == "nosniff",
        "unknown host names are refused": get("/", {"Host": "evil.example"})[0] == 400,
        "no API description is exposed": get("/openapi.json")[0] == 404 and get("/docs")[0] == 404,
    }
    for name, ok in checks.items():
        print("ok  " if ok else "FAIL", name)
    print(f"version {health.get('version')}, {health.get('mode')} mode")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
