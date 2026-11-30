"""Read process configuration and resolve the project's bundled feed."""

import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import gettempdir

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FEED = ROOT / "data" / "cluster"
CURRENT_FEED = ROOT / "data" / "delhi-current" / "delhi-buses.zip"


@dataclass(frozen=True, slots=True)
class Settings:
    feed: Path = DEFAULT_FEED
    timezone: str | None = None
    download_delhi_feed: bool = False

    @classmethod
    def from_env(cls):
        configured = os.environ.get("TRANSITIQ_FEED")
        download = False
        if configured:
            feed = Path(configured).expanduser()
        elif CURRENT_FEED.is_file():
            feed = CURRENT_FEED
        elif os.environ.get("RENDER") == "true":
            feed = Path(gettempdir()) / "transitiq-delhi" / CURRENT_FEED.name
            download = True
        else:
            feed = DEFAULT_FEED
        return cls(
            feed.resolve(),
            os.environ.get("TRANSITIQ_TIMEZONE") or None,
            download,
        )
