"""Full journey against a server in production mode, with a stand-in for the SMS provider.

No message leaves this computer. The server must have been started with
HEALTHHALO_MSG91_URL pointing at this script's port. See .github/workflows/ci.yml.

    python scripts/production_check.py http://127.0.0.1:8765 --port 9091 [--again] [--app | --demo-otp] [--state FILE]

--again: the account from an earlier run must still exist (proof that data survived a restart).
--app: the server was started with HEALTHHALO_SIGNIN=app, so no SMS provider is involved.
--demo-otp: HEALTHHALO_DEMO_OTP=1. The code is in the reply; the operator then adds an app.
--state: keeps the authenticator secret of the test account, so that --again can sign in.
"""

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from healthhalo import totp

INVITE = os.environ.get("HEALTHHALO_CHECK_INVITE", "invitation-for-checks")
sent = []


class Provider(BaseHTTPRequestHandler):
    def do_POST(self):
        sent.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"type": "success", "message": f"fake-{len(sent)}"}).encode())

    def log_message(self, *_):
        pass


class Client:
    def __init__(self, base):
        self.base, self.cookie, self.csrf = base, "", ""

    def __call__(self, path, body=None, headers=None):
        data = None if body is None else json.dumps(body).encode()
        h = {
            "Content-Type": "application/json",
            "Cookie": self.cookie,
            "X-CSRF-Token": self.csrf,
            "Origin": self.base,
        }  # as a browser does
        request = urllib.request.Request(self.base + path, data, h | (headers or {}))
        try:
            with urllib.request.urlopen(request, timeout=90) as r:
                status, head, text = r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            status, head, text = e.code, e.headers, e.read()
        if cookie := head.get("set-cookie"):
            self.cookie = cookie.split(";")[0]
            self.flags = cookie.lower()
        try:
            return status, json.loads(text), head
        except ValueError:
            return status, text.decode(errors="replace"), head


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("--port", type=int, default=9091)
    parser.add_argument("--again", action="store_true")
    parser.add_argument("--app", action="store_true")
    parser.add_argument("--demo-otp", action="store_true")
    parser.add_argument("--state", type=Path)
    args = parser.parse_args()
    threading.Thread(
        target=HTTPServer(("0.0.0.0", args.port), Provider).serve_forever, daemon=True
    ).start()
    failed = 0

    def check(name, ok):
        nonlocal failed
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}")

    c = Client(args.base)
    person = {"username": "deploy-check", "password": "a-long-test-phrase", "country": "+91",
              "phone": "9876543210"}  # fmt: skip
    if args.app:
        person = {k: person[k] for k in ("username", "password")}
    status, health, head = c("/api/health")
    check("healthy, in production mode, models ready",
          status == 200 and health["mode"] == "production" and health["models"] == "ready")  # fmt: skip
    check("security headers", "default-src 'self'" in head["content-security-policy"]
          and "max-age" in (head["strict-transport-security"] or ""))  # fmt: skip
    check("private data needs a session", c("/api/cells")[0] == 401)
    check("no debug or API description routes",
          all(c(p)[0] in (401, 404) for p in ("/docs", "/openapi.json", "/redoc", "/api/debug")))  # fmt: skip
    if not args.again:
        check(
            "the administrator's name needs the invitation",
            c("/api/auth/register", person)[0] == 403,
        )
        person["invite"] = INVITE
    status, reply, _ = c("/api/auth/login" if args.again else "/api/auth/register", person)
    check("account survived" if args.again else "registration", status == 200)
    if args.demo_otp:
        check("demo code, labelled as such", reply["delivery"] == "DEMO" and "setup" not in reply)
        recover = {k: person[k] for k in ("username", "country", "phone")}
        check("a demo code cannot reset a password", c("/api/auth/recover", recover)[0] == 409)
    else:
        hidden = "demo_code" not in reply and len(sent) == (not args.app)
        check("the code is not in the reply", hidden)
    if args.demo_otp:
        code = reply["demo_code"]
    elif args.app:
        if args.again:
            state = json.loads(args.state.read_text())
            while int(time.time() // totp.STEP_SECONDS) <= state["step"]:
                time.sleep(1)  # each code works once
        else:
            state = {"secret": reply["setup"]["secret"]}
        state["step"] = int(time.time() // totp.STEP_SECONDS)
        code = totp.code_at(state["secret"], state["step"])
        if args.state:
            args.state.write_text(json.dumps(state))
    else:
        code = sent[-1]["recipients"][0]["otp"]
    check("wrong code refused", c("/api/auth/verify", {"challenge": reply["challenge"],
          "code": "000000" if code != "000000" else "111111"})[0] == 401)  # fmt: skip
    status, user, _ = c("/api/auth/verify", {"challenge": reply["challenge"], "code": code})
    if args.demo_otp:
        check("a demo code makes no administrator", user["role"] == "viewer")
        check("the phone is not called verified", user["phone_proof"] == "demo")
        c.csrf = user["csrf"]
        secret = c("/api/profile/app", {"password": person["password"]})[1]["secret"]
        step = int(time.time() // totp.STEP_SECONDS)
        done = c("/api/profile/app/confirm", {"code": totp.code_at(secret, step)})[1]
        user |= done
        if args.state:
            args.state.write_text(json.dumps({"secret": secret, "step": step}))
        args.app = True  # from here on it is an account with an app
    check("signed in as administrator", status == 200 and user["role"] == "admin")
    check("cookie is Secure and HttpOnly", "secure" in c.flags and "httponly" in c.flags)
    c.csrf = user["csrf"]
    cell = c("/api/cells")[1][0]
    where = f"cell={cell['cell']}&rpt={cell['tests'][-1]['rpt']}"
    status, full, _ = c(f"/api/full?{where}")
    check("assessment", status == 200 and full["decision"] in ("NORMAL", "WARNING", "ABSTAIN"))
    _, bad, _ = c(f"/api/full?{where}&family=F03&level=5")
    check(
        "faulty data gives no number",
        bad["decision"] == "ABSTAIN" and not bad["assessment"]["estimates"],
    )
    check("report", "<html" in c(f"/api/documents/passport?{where}")[1])
    status, answer, _ = c(
        "/api/chat", {"cell": cell["cell"], "rpt": 0, "text": "How is my battery?"}
    )
    check("assistant", status == 200 and bool(answer["sources"]))
    before = len(sent)
    consent = {"browser": False, "sms": True, "call": False, "email": False, "voice": False}
    c("/api/profile", {"language": "ta", "consent": consent})
    c("/api/alerts/test", {})
    # The alert worker may send the message just after the reply. Exactly one must arrive, not two.
    # A repeated test alert within ten minutes is merged, so only the first run sends a message.
    due = before + (not args.app and not args.again)
    end = time.monotonic() + 15
    while len(sent) < due and time.monotonic() < end:
        time.sleep(0.1)
    time.sleep(1)
    check(
        "no SMS without a number" if args.app else "alert by SMS after consent",
        len(sent) == due,
    )
    events = c(f"/api/passport/{cell['cell']}")[1]["events"]
    if args.again:
        check("stored events survived", any(e["detail"] == "deploy check" for e in events))
    else:
        c(f"/api/passport/{cell['cell']}", {"kind": "note", "happened_on": "2026-12-25",
                                            "detail": "deploy check"})  # fmt: skip
    check("database is version 4", c("/api/admin")[1]["system"]["database_version"] == 4)
    check("backup", c("/api/admin/backup", {})[1].get("bytes", 0) > 0)
    check("sign out", c("/api/auth/logout", {})[0] == 200 and c("/api/cells")[0] == 401)
    print(f"{failed} failed")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
