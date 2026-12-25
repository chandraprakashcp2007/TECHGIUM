"""Settings from environment variables. Secrets are never written to logs or sent to a browser."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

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

    @property
    def demo(self) -> bool:
        return self.mode == "demo"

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
