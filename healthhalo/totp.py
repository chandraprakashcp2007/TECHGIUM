"""Time-based codes from an authenticator app (RFC 6238: SHA-1, 30 seconds, 6 digits)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote

STEP_SECONDS = 30


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    k = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[k : k + 4])[0] & 0x7FFFFFFF) % 10**6:06d}"


def matching_step(secret: str, code: str, now: float, used: int) -> int | None:
    """The step this code belongs to. One step of clock error is allowed. A code works once."""
    current = int(now // STEP_SECONDS)
    found = None
    for step in (current - 1, current, current + 1):
        if hmac.compare_digest(code_at(secret, step), code) and step > used:
            found = step
    return found


def link(secret: str, username: str) -> str:
    """Opens an authenticator app when followed on a phone."""
    return f"otpauth://totp/HEALTHHALO:{quote(username)}?secret={secret}&issuer=HEALTHHALO"
