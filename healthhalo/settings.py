"""Settings from environment variables. Secrets are never written to logs or sent to a browser."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from healthhalo.manifest import ROOT


@dataclass(frozen=True)
class Settings:
    mode: str = "demo"  # "demo" shows simulated codes on screen; "production" never does
    data_dir: Path = ROOT / "data" / "app"
    hosts: tuple[str, ...] = ("127.0.0.1", "localhost", "testserver")
    https: bool = False
    env: dict[str, str] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if self.mode not in ("demo", "production"):
            raise ValueError("HEALTHHALO_MODE must be demo or production")
        if self.env.get("HEALTHHALO_SIGNIN", "sms") not in ("sms", "app"):
            raise ValueError("HEALTHHALO_SIGNIN must be sms or app")
        if self.env.get("HEALTHHALO_DEMO_OTP", "0") not in ("0", "1", ""):
            raise ValueError("HEALTHHALO_DEMO_OTP must be 1 or 0")
        if self.app_signin and len(self.invite) < 16:
            raise ValueError("sign-in by app needs HEALTHHALO_INVITE with 16 characters or more")
        if self.frontend_url:
            site = urlsplit(self.frontend_url)
            local = site.scheme == "http" and site.hostname in ("127.0.0.1", "localhost")
            if not (site.scheme == "https" or local) or not site.netloc or site.path:
                raise ValueError("HEALTHHALO_FRONTEND_URL must look like https://name.vercel.app")
            if len(self.origin_secret) < 32:
                raise ValueError(
                    "a separate frontend needs HEALTHHALO_ORIGIN_SECRET, 32 characters"
                )

    @property
    def demo(self) -> bool:
        return self.mode == "demo"

    @property
    def frontend_url(self) -> str:
        """Another site that serves the pages and forwards /api here. Empty when there is none."""
        return self.env.get("HEALTHHALO_FRONTEND_URL", "").rstrip("/")

    @property
    def origin_secret(self) -> str:
        return self.env.get("HEALTHHALO_ORIGIN_SECRET", "") if self.frontend_url else ""

    @property
    def database_url(self) -> str:
        """PostgreSQL address with its password. Never logged or sent anywhere."""
        return self.env.get("HEALTHHALO_DATABASE_URL", "").strip()

    @property
    def app_signin(self) -> bool:
        """Every account must use an authenticator app. Off unless chosen; demo codes switch it off."""
        return not self.demo and not self.demo_otp and self.env.get("HEALTHHALO_SIGNIN") == "app"

    @property
    def demo_otp(self) -> bool:
        """Production without SMS: show the sign-in code on the page. It proves nothing about a phone."""
        return not self.demo and self.env.get("HEALTHHALO_DEMO_OTP") == "1"

    @property
    def invite(self) -> str:
        """Optional for a new account. The administrator's name cannot be taken without it."""
        return "" if self.demo else self.env.get("HEALTHHALO_INVITE", "")

    @property
    def public_url(self) -> str:
        """Address other services can reach, without a trailing slash. Empty when not deployed."""
        return self.env.get("HEALTHHALO_PUBLIC_URL", "").rstrip("/")

    @classmethod
    def load(cls) -> Settings:
        env = {k: v for k, v in os.environ.items() if k.startswith("HEALTHHALO_")}
        hosts = (
            f"{env.get('HEALTHHALO_HOSTS', '')},{os.environ.get('RENDER_EXTERNAL_HOSTNAME', '')}"
        )
        extra = tuple(h.strip() for h in hosts.split(",") if h.strip())
        if url := os.environ.get("RENDER_EXTERNAL_URL"):  # set by the Render hosting service
            env.setdefault("HEALTHHALO_PUBLIC_URL", url)
        return cls(
            mode=env.get("HEALTHHALO_MODE", "demo"),
            data_dir=Path(env.get("HEALTHHALO_DATA_DIR", ROOT / "data" / "app")),
            hosts=("127.0.0.1", "localhost", *extra),
            https=env.get("HEALTHHALO_HTTPS") == "1"
            or env.get("HEALTHHALO_PUBLIC_URL", "").startswith("https://"),
            env=env,
        )
