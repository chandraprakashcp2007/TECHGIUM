"""Outside delivery services behind one small interface. The default sends nothing anywhere."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import smtplib
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol
from xml.sax.saxutils import escape

from healthhalo.settings import Settings


class DeliveryError(RuntimeError):
    """The message did not go out. The text is safe to log."""


@dataclass(frozen=True)
class Receipt:
    status: str  # SIMULATED or ACCEPTED (by the provider, not proof of delivery)
    detail: str
    reference: str = ""  # the provider's own identifier, matched against later status reports


class Channel(Protocol):
    simulated: bool

    def send(self, to: str, text: str, language: str, code: str | None = None) -> Receipt: ...


class Simulated:
    simulated = True

    def __init__(self, what: str):
        self.what = what

    def send(self, to: str, text: str, language: str, code: str | None = None) -> Receipt:
        return Receipt("SIMULATED", f"SIMULATED {self.what}. Nothing was sent.")


class Unavailable:
    """Production mode without credentials: refuse instead of pretending."""

    simulated = False

    def __init__(self, what: str):
        self.what = what

    def send(self, to: str, text: str, language: str, code: str | None = None) -> Receipt:
        raise DeliveryError(f"no {self.what} provider is configured")


def _basic(user: str, password: str) -> dict[str, str]:
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}


def _send(url: str, body: bytes, headers: dict[str, str]) -> dict:
    """Errors never contain the address or headers, because those can hold secrets."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=15) as r:
            reply = json.loads(r.read(100_000))
    except urllib.error.HTTPError as e:
        raise DeliveryError(f"provider returned HTTP {e.code}") from None
    except (OSError, ValueError):
        raise DeliveryError("provider could not be reached") from None
    if not isinstance(reply, dict):
        raise DeliveryError("provider sent an unexpected reply")
    return reply


def _post(url: str, form: dict[str, str], user: str, password: str) -> dict:
    return _send(url, urllib.parse.urlencode(form).encode(), _basic(user, password))


class Twilio:
    """SMS or voice call. Never contacted by the tests; needs the owner's account to verify."""

    simulated = False

    def __init__(self, kind: str, sid: str, token: str, sender: str, callback: str = ""):
        self.kind, self.sid, self.token, self.sender = kind, sid, token, sender
        self.callback = callback

    def send(self, to: str, text: str, language: str, code: str | None = None) -> Receipt:
        form = {"To": to, "From": self.sender}
        if self.callback:
            form["StatusCallback"] = self.callback
        if self.kind == "sms":
            resource = "Messages"
            form["Body"] = text
        else:
            resource = "Calls"
            voice = "ta-IN" if language == "ta" else "en-IN"
            form["Twiml"] = f'<Response><Say language="{voice}">{escape(text)}</Say></Response>'
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.sid}/{resource}.json"
        reply = _post(url, form, self.sid, self.token)
        sid = str(reply.get("sid", ""))
        return Receipt("ACCEPTED", f"provider reference {sid or 'unknown'}", sid)


class Msg91:
    """SMS in India through MSG91's Flow interface.

    Indian rules allow only approved (DLT) template texts. So the provider holds the words: one
    template with the variable `otp` for codes, one without variables for alerts.
    Written from public documentation. Not verified with an account.
    """

    simulated = False
    URL = "https://control.msg91.com/api/v5/flow"

    def __init__(self, key: str, code_template: str, alert_template: str = "", url: str = ""):
        self.url = url or self.URL
        self.key, self.code_template, self.alert_template = key, code_template, alert_template

    def send(self, to: str, text: str, language: str, code: str | None = None) -> Receipt:
        if not to.startswith("+91"):
            raise DeliveryError("this SMS provider is set up for Indian numbers only")
        template = self.code_template if code else self.alert_template
        if not template:
            raise DeliveryError("no approved alert template is configured")
        person = {"mobiles": to.lstrip("+")} | ({"otp": code} if code else {})
        body = json.dumps({"template_id": template, "recipients": [person]}).encode()
        reply = _send(self.url, body, {"authkey": self.key, "Content-Type": "application/json"})
        if reply.get("type") != "success":  # MSG91 can report a failure with HTTP 200
            raise DeliveryError("provider refused the message")
        reference = str(reply.get("message", ""))
        return Receipt("ACCEPTED", f"provider reference {reference or 'unknown'}", reference)


class Exotel:
    """Voice calls in India. The spoken message is a call flow made in the Exotel dashboard.

    Written from public documentation. Not verified with an account.
    """

    simulated = False

    def __init__(self, sid: str, key: str, token: str, caller: str, flows: dict[str, str],
                 host: str = "api.exotel.com", callback: str = ""):  # fmt: skip
        self.sid, self.key, self.token, self.caller = sid, key, token, caller
        self.flows, self.host, self.callback = flows, host, callback

    def send(self, to: str, text: str, language: str, code: str | None = None) -> Receipt:
        if not to.startswith("+91"):
            raise DeliveryError("this call provider is set up for Indian numbers only")
        flow = self.flows["ta" if language in ("ta", "tanglish") else "en"]
        form = {"From": to, "CallerId": self.caller, "CallType": "trans", "TimeLimit": "60",
                "TimeOut": "30", "Url": f"http://my.exotel.com/{self.sid}/exoml/start_voice/{flow}"}  # fmt: skip
        if self.callback:
            form |= {"StatusCallback": self.callback,
                     "StatusCallbackContentType": "application/json"}  # fmt: skip
        url = f"https://{self.host}/v1/Accounts/{self.sid}/Calls/connect.json"
        call = _post(url, form, self.key, self.token).get("Call")
        reference = str(call.get("Sid", "")) if isinstance(call, dict) else ""
        if not reference:
            raise DeliveryError("provider sent an unexpected reply")
        return Receipt("ACCEPTED", f"provider reference {reference}", reference)


class Smtp:
    simulated = False

    def __init__(self, host: str, port: int, user: str, password: str, sender: str):
        self.host, self.port, self.user = host, port, user
        self.password, self.sender = password, sender

    def send(self, to: str, text: str, language: str, code: str | None = None) -> Receipt:
        message = EmailMessage()
        message["From"], message["To"] = self.sender, to
        message["Subject"] = "HEALTHHALO battery alert"
        message.set_content(text)
        try:
            with smtplib.SMTP(self.host, self.port, timeout=15) as s:
                s.starttls()
                s.login(self.user, self.password)
                s.send_message(message)
        except (OSError, smtplib.SMTPException):
            raise DeliveryError("mail server refused the message") from None
        return Receipt("ACCEPTED", "accepted by the mail server")


def channels(settings: Settings, webhook_key: Callable[[str], str]) -> dict[str, Channel]:
    """Demo mode never reaches outside, even when credentials are present."""
    if settings.demo:
        return {"sms": Simulated("SMS"), "call": Simulated("CALL"), "email": Simulated("EMAIL")}

    def env(prefix: str, *names: str) -> list[str]:
        return [settings.env.get(f"HEALTHHALO_{prefix}_{n}", "") for n in names]

    out: dict[str, Channel] = {k: Unavailable(k) for k in ("sms", "call", "email")}
    calls = settings.env.get("HEALTHHALO_CALLS") == "1"  # a separate, deliberate switch
    base = settings.public_url if settings.public_url.startswith("https://") else ""

    sid, token, sender = env("TWILIO", "SID", "TOKEN", "FROM")
    if sid and token and sender:
        callback = f"{base}/api/webhooks/twilio" if base else ""
        out["sms"] = Twilio("sms", sid, token, sender, callback)
        if calls:
            out["call"] = Twilio("call", sid, token, sender, callback)
    key, code_template, alert_template = env("MSG91", "KEY", "CODE_TEMPLATE", "ALERT_TEMPLATE")
    if key and code_template:  # preferred in India
        # Another address is only for a test stand-in, see scripts/production_check.py.
        out["sms"] = Msg91(key, code_template, alert_template, env("MSG91", "URL")[0])
    names = ("SID", "KEY", "TOKEN", "CALLER", "FLOW_EN", "FLOW_TA")
    account, user, secret, caller, english, tamil = exotel = env("EXOTEL", *names)
    if calls and all(exotel):
        host = env("EXOTEL", "HOST")[0] or "api.exotel.com"
        callback = f"{base}/api/webhooks/exotel?key={webhook_key('exotel')}" if base else ""
        out["call"] = Exotel(
            account, user, secret, caller, {"en": english, "ta": tamil}, host, callback
        )
    mail = env("SMTP", "HOST", "PORT", "USER", "PASSWORD", "FROM")
    if all(mail):
        out["email"] = Smtp(mail[0], int(mail[1]), *mail[2:])
    return out


# --- status reports sent by providers ---------------------------------------------------------

# Words used by the providers, reduced to ours. Unknown words change nothing.
OUTCOMES = {
    "delivered": "DELIVERED", "completed": "ANSWERED", "1": "DELIVERED",
    "undelivered": "FAILED", "failed": "FAILED", "2": "FAILED", "rejected": "FAILED",
    "no-answer": "NO ANSWER", "busy": "NO ANSWER", "canceled": "FAILED",
}  # fmt: skip


def twilio_signature(token: str, url: str, form: dict[str, str]) -> str:
    text = url + "".join(k + form[k] for k in sorted(form))
    return base64.b64encode(hmac.new(token.encode(), text.encode(), hashlib.sha1).digest()).decode()


def parse_status(
    provider: str, content_type: str, body: bytes
) -> tuple[dict, list[tuple[str, str]]]:
    """(fields, [(reference, outcome)]) from a status report. Raises ValueError if unreadable."""
    if "json" in content_type:
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError("not an object")
    else:
        pairs = urllib.parse.parse_qsl(body.decode(), keep_blank_values=True, max_num_fields=60)
        data = dict(pairs)
    if provider == "msg91":
        listed = data.get("report")
        reports = listed if isinstance(listed, list) else [data]
        reference = data.get("requestId") or data.get("request_id") or ""
        found = [(reference or r.get("requestId", ""), r.get("status") or r.get("desc") or "")
                 for r in reports if isinstance(r, dict)]  # fmt: skip
    else:
        reference = data.get("CallSid") or data.get("MessageSid") or ""
        found = [
            (
                reference,
                data.get("Status") or data.get("CallStatus") or data.get("MessageStatus") or "",
            )
        ]
    return data, [(str(ref), OUTCOMES[str(word).lower()]) for ref, word in found
                  if ref and str(word).lower() in OUTCOMES]  # fmt: skip
