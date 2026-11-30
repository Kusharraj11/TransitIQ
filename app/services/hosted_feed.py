"""Install the verified Delhi schedule when a deployment has no local feed."""

from hashlib import file_digest, sha256
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from app.core.config import CURRENT_FEED
from app.services.gtfs import FeedError

DELHI_FEED_SIZE = 30_058_932
DELHI_FEED_SHA256 = "8eb05d9c21e7a6b42d7b49de45cb095b70ddee5b8f7716859330c9784c322f05"
DELHI_FEED_URLS = (
    "https://dts-backend.transportstack.in/api/dataset/otd/download-file"
    "?agency=delhi-buses&category=static_gtfs&filename=delhi_buses_static_gtfs_v1.zip",
    "https://files.mobilitydatabase.org/mdb-3666/mdb-3666-202611231654/mdb-3666-202611231654.zip",
)


def install_delhi_feed(destination: Path) -> None:
    """Reuse a verified cache, or atomically install the pinned archive."""
    try:
        if destination.is_file() and destination.stat().st_size == DELHI_FEED_SIZE:
            with destination.open("rb") as cached:
                if file_digest(cached, "sha256").hexdigest() == DELHI_FEED_SHA256:
                    return
        destination.parent.mkdir(parents=True, exist_ok=True)
        failures = []
        with TemporaryDirectory(dir=destination.parent) as directory:
            pending = Path(directory) / destination.name
            for url in DELHI_FEED_URLS:
                try:
                    digest = sha256()
                    size = 0
                    with urlopen(url, timeout=20) as response, pending.open("wb") as output:
                        while chunk := response.read(1024 * 1024):
                            size += len(chunk)
                            if size > DELHI_FEED_SIZE:
                                raise FeedError("Archive exceeds the pinned size")
                            digest.update(chunk)
                            output.write(chunk)
                    if size != DELHI_FEED_SIZE or digest.hexdigest() != DELHI_FEED_SHA256:
                        raise FeedError("Archive does not match the pinned size and SHA-256")
                    pending.replace(destination)
                    return
                except (OSError, HTTPException, FeedError) as error:
                    failures.append(str(error))
    except OSError as error:
        raise FeedError(f"Could not store the official Delhi archive: {error}") from error
    raise FeedError("Could not download the official Delhi archive. " + " | ".join(failures))


if __name__ == "__main__":
    install_delhi_feed(CURRENT_FEED)
