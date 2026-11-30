"""Reproduce fixed-timetable inventory, segment, and daypart measurements."""

import argparse
from collections import defaultdict
from datetime import date, time
from hashlib import file_digest, sha256
from pathlib import Path
from statistics import mean, pstdev

from app.core.config import DEFAULT_FEED
from app.services.gtfs import load_feed
from app.services.timetable import Timetable


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed", type=Path, default=DEFAULT_FEED)
    parser.add_argument("--date", type=date.fromisoformat, default=date(2023, 6, 1))
    parser.add_argument("--route", help="Limit segment and service analysis to one route ID")
    parser.add_argument("--stop", help="Use this boarding stop instead of the route's first stop")
    args = parser.parse_args()
    if args.stop and not args.route:
        parser.error("--stop requires --route")

    feed = load_feed(args.feed)
    service = Timetable(feed)
    if args.route and args.route not in feed.routes:
        parser.error(f"Route {args.route!r} is absent from the feed")
    if args.stop and not any(stop.stop_id == args.stop for stop in service.stops(route_id=args.route)):
        parser.error(f"Stop {args.stop!r} is not a boarding stop on route {args.route!r}")
    info = service.dataset_info()
    print(f"Feed: {info['source']} ({info['timezone']})")
    print(f"Calendar: {info['service_start']} through {info['service_end']}")
    print(f"Routes: {info['routes']}; trips: {info['trips']}; stops: {info['stops']}")
    print(f"Stop times: {info['usable_stop_times']} usable / {info['input_stop_times']} input")
    print(f"Validation flags: {info['issues']}")

    segments = defaultdict(list)
    dwell = 0
    for trip_id, rows in feed.times.items():
        route_id = feed.trips[trip_id].route_id
        if args.route and route_id != args.route:
            continue
        dwell += sum(row.arrival != row.departure for row in rows)
        for current, following in zip(rows, rows[1:]):
            segments[(route_id, current.stop_id, following.stop_id)].append(
                following.arrival - current.arrival
            )
    all_durations = [duration for values in segments.values() for duration in values]
    if args.route:
        print(f"Segment and dwell scope: route {args.route}")
    if all_durations:
        deviations = [pstdev(values) for values in segments.values()]
        print(f"Segments: {len(segments)} directional keys, {len(all_durations)} observations")
        print(f"Segment minutes: {min(all_durations)/60:.2f} min, {mean(all_durations)/60:.2f} mean, "
              f"{max(all_durations)/60:.2f} max")
        print(f"Per-segment standard deviation: {max(deviations):.1f}s max; "
              f"{sum(deviation > 1 for deviation in deviations)} above 1s")
    print(f"Records with scheduled dwell: {dwell}")

    print(f"\nBoarding-stop service on {args.date} (eligible interval statistics)")
    for route in service.routes():
        if args.route and route.route_id != args.route:
            continue
        stops = service.stops(route_id=route.route_id)
        if not stops:
            continue
        stop_id = args.stop or stops[0].stop_id
        profile = service.analytics(route.route_id, stop_id, args.date)
        print(f"{route.route_id} {route.name}, stop {stop_id}: {profile['total_departures']} departures")
        for part in profile["dayparts"]:
            values = [part[key] for key in ("mean_headway_min", "std_headway_min", "cv", "expected_wait_min")]
            if values[0] is None:
                print(f"  {part['daypart']}: no measurable intervals")
            else:
                gap, deviation, cv, wait = values
                print(f"  {part['daypart']}: n={part['departures']}, intervals={part['intervals']}, "
                      f"mean={gap:.2f} min, SD={deviation:.2f} min, CV={cv:.3f}, wait={wait:.2f} min")
        for gap in profile["breaks"]:
            kind = "overnight" if gap["overnight"] else "service"
            print(f"  {kind} break: {gap['starts_at'].isoformat()} to {gap['ends_at'].isoformat()} "
                  f"({gap['duration_min']:.1f} min)")
        eta = service.query(route.route_id, stop_id, args.date, time(8), 3, eta=True)
        print(f"  08:00 lookup: {[entry['gtfs_time'] for entry in eta['departures']]}, "
              f"wait={eta['scheduled_wait_min']} min")

    if args.feed.is_dir():
        print("\nSHA-256 (UTF-8 feed bytes with normalized LF line endings)")
        for path in sorted(args.feed.glob("*.txt")):
            digest = sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            print(f"  {digest}  {path.name}")
    else:
        with args.feed.open("rb") as archive:
            digest = file_digest(archive, "sha256").hexdigest()
        print(f"\nArchive SHA-256: {digest}")


if __name__ == "__main__":
    main()
