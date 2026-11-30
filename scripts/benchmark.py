"""Measure TransitIQ feed preparation, indexed lookup, and live API latency."""

import argparse
from datetime import date, time
import json
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from httpx2 import Client

from app.core.config import Settings
from app.services.gtfs import load_feed
from app.services.timetable import Timetable

DEMO_CASES = json.loads(Path(__file__).with_name("demo_cases.json").read_text(encoding="utf-8"))
LIMIT = 3


def describe(label, durations):
    med = median(durations)
    suffix = ""
    if len(durations) > 1:
        p95 = quantiles(durations, n=100, method="inclusive")[94]
        suffix = f"  p95={p95:8.4f} ms"
    print(f"{label:<33} n={len(durations):>4} median={med:8.4f} ms{suffix}")


def timed(call, *args):
    started = perf_counter()
    result = call(*args)
    return result, (perf_counter() - started) * 1000


def indexed_service(settings):
    return Timetable(load_feed(settings.feed, settings.timezone))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--samples", default=200, type=int, choices=range(20, 1001), metavar="20–1000")
    parser.add_argument("--cold-samples", type=int, choices=range(1, 11), metavar="1–10")
    args = parser.parse_args()

    settings = Settings.from_env()
    feed_name = settings.feed.name
    case = DEMO_CASES.get(feed_name)
    if case is None:
        parser.error(f"No benchmark case for {feed_name!r}")
    route, stop, day = case["route"], case["stop"], date.fromisoformat(case["date"])
    with Client(base_url=args.base_url, trust_env=False) as client:
        info = client.get("/dataset/info").raise_for_status().json()
    if info["source"] != feed_name or info["trips"] != case["trips"]:
        parser.error("The running server uses a different feed from this benchmark process")

    print(f"Feed: {feed_name}; route {route}; stop {stop}; date {day}")
    cold = []
    cold_samples = args.cold_samples or (1 if feed_name == "delhi-buses.zip" else 10)
    for index in range(cold_samples):
        service, duration = timed(indexed_service, settings)
        cold.append(duration)
        if index + 1 < cold_samples:
            del service
    print("Cold feed preparation (disk cache may be warm):")
    describe("TransitIQ parse + index", cold)

    def indexed(second):
        hours, remainder = divmod(second, 3600)
        mins, secs = divmod(remainder, 60)
        _, _, _, _, found = service.departures(route, stop, day, time(hours, mins, secs), LIMIT)
        return [(item.service_seconds, item.trip_id) for item in found]

    local_demo = service.query(route, stop, day, time(8), LIMIT)
    assert [item["gtfs_time"] for item in local_demo["departures"]] == case["departures"]
    print("\nWarm indexed lookup at one stop and date with varied query times:")
    samples = [7 * 3600 + (sequence * 211) % (14 * 3600) for sequence in range(args.samples)]
    lookups = []
    for second in samples:
        _, elapsed = timed(indexed, second)
        lookups.append(elapsed)
    describe("TransitIQ indexed lookup", lookups)

    print("\nProduction endpoints, sequential HTTP over loopback with connection reuse:")
    params = dict(route_id=route, stop_id=stop, date=day.isoformat())
    with Client(base_url=args.base_url, trust_env=False) as client:
        for path, extra in (("/departures", {"time": "08:00", "limit": 3}),
                            ("/eta", {"time": "08:00", "limit": 3}), ("/analytics", {})):
            for _ in range(10):
                client.get(path, params=params | extra).raise_for_status()
            durations = []
            for _ in samples:
                result, elapsed = timed(lambda: client.get(path, params=params | extra))
                result.raise_for_status()
                durations.append(elapsed)
            describe(f"GET {path}", durations)


if __name__ == "__main__":
    main()
