"""Read process configuration and resolve the project's bundled feed."""

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FEED = ROOT / "data" / "cluster"
CURRENT_FEED = ROOT / "data" / "delhi-current" / "delhi-buses.zip"


@dataclass(frozen=True, slots=True)
class Settings:
    feed: Path = DEFAULT_FEED
    timezone: str | None = None

    @classmethod
    def from_env(cls):
        configured = os.environ.get("TRANSITIQ_FEED")
        feed = Path(configured).expanduser() if configured else (
            CURRENT_FEED if CURRENT_FEED.is_file() else DEFAULT_FEED
        )
        return cls(
            feed.resolve(),
            os.environ.get("TRANSITIQ_TIMEZONE") or None,
        )
