"""Read GTFS schedules without extracting archives or coercing identifiers."""

import csv
import re
from collections import Counter, defaultdict
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from io import TextIOWrapper
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

TIME = re.compile(r"[0-9]{1,2}:[0-5][0-9]:[0-5][0-9]")
WEEK = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
REQUIRED = {
    "routes": ("route_id",),
    "stops": ("stop_id", "stop_name"),
    "trips": ("trip_id", "route_id", "service_id"),
    "stop_times": ("trip_id", "stop_id", "stop_sequence", "arrival_time", "departure_time"),
}
OPTIONAL = {
    "calendar": ("service_id", "start_date", "end_date", *WEEK),
    "calendar_dates": ("service_id", "date", "exception_type"),
    "agency": ("agency_timezone",),
    "frequencies": ("trip_id",),
}


class FeedError(Exception):
    """A feed cannot supply a usable fixed timetable."""


@dataclass(frozen=True, slots=True)
class Route:
    route_id: str
    name: str
    short_name: str = ""
    long_name: str = ""


@dataclass(frozen=True, slots=True)
class Stop:
    stop_id: str
    name: str


@dataclass(frozen=True, slots=True)
class Trip:
    route_id: str
    service_id: str


@dataclass(frozen=True, slots=True)
class StopTime:
    stop_id: str
    sequence: int
    arrival: int
    departure: int
    pickup: bool


@dataclass(frozen=True, slots=True)
class CalendarRule:
    start: date
    end: date
    weekdays: tuple[bool, ...]


@dataclass(slots=True)
class Calendar:
    rules: dict[str, CalendarRule]
    exceptions: dict[str, dict[date, bool]]

    def active(self, service_id: str, day: date) -> bool:
        exception = self.exceptions.get(service_id, {}).get(day)
        if exception is not None:
            return exception
        rule = self.rules.get(service_id)
        return bool(rule and rule.start <= day <= rule.end and rule.weekdays[day.weekday()])

    def spans(self, services: set[str]) -> list[date]:
        dates = []
        for service in services:
            rule = self.rules.get(service)
            if rule and any(rule.weekdays):
                dates.extend((rule.start, rule.end))
            dates.extend(day for day, added in self.exceptions.get(service, {}).items() if added)
        return dates


@dataclass(slots=True)
class Feed:
    source: Path
    timezone: ZoneInfo
    routes: dict[str, Route]
    stops: dict[str, Stop]
    trips: dict[str, Trip]
    times: dict[str, list[StopTime]]
    calendar: Calendar
    issues: dict[str, int]
    input_stop_times: int
    start: date
    end: date


@lru_cache(maxsize=8192)
def parse_time(value: str) -> int:
    """Turn a 0–99 hour GTFS time string into service-clock seconds."""
    if not TIME.fullmatch(value):
        raise ValueError("Invalid GTFS time")
    hours, minutes, seconds = map(int, value.split(":"))
    return hours * 3600 + minutes * 60 + seconds


def parse_date(value: str) -> date:
    if not re.fullmatch(r"[0-9]{8}", value):
        raise ValueError("Invalid GTFS date")
    return datetime.strptime(value, "%Y%m%d").date()


@contextmanager
def feed_files(source: Path):
    """Yield an opener. Accept root ZIP files or one unambiguous parent folder."""
    if source.is_dir():
        def open_table(name):
            path = source / name
            return path.open("r", encoding="utf-8-sig", newline="") if path.is_file() else None

        yield open_table
        return
    if not source.is_file():
        raise FeedError(f"Dataset path does not exist: {source}")

    with ZipFile(source) as archive:
        files = defaultdict(dict)
        canonical = {f"{table}.txt" for table in REQUIRED | OPTIONAL}
        duplicates = set()
        for member in archive.infolist():
            path = PurePosixPath(member.filename)
            if not member.is_dir() and path.name in canonical:
                if path.name in files[path.parent]:
                    duplicates.add(path.parent)
                files[path.parent][path.name] = member
        roots = [
            root for root, names in files.items()
            if all(f"{table}.txt" in names for table in REQUIRED)
        ]
        if len(roots) != 1 or roots[0] in duplicates:
            raise FeedError("ZIP must contain one unambiguous GTFS feed directory")
        members = files[roots[0]]

        def open_table(name):
            if name in members:
                return TextIOWrapper(archive.open(members[name]), encoding="utf-8-sig", newline="")
            return None

        yield open_table


def read_table(opener, name, columns, issues, *, optional=False):
    """Check headers and yield normalized CSV rows, skipping malformed widths."""
    with ExitStack() as stack:
        handle = opener(f"{name}.txt")
        if handle is None:
            if optional:
                return
            raise FeedError(f"Missing {name}.txt")
        reader = csv.DictReader(stack.enter_context(handle), strict=True)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or set(columns) - set(fields):
            raise FeedError(f"{name}.txt has missing or duplicate columns")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                issues[f"malformed_{name}_row"] += 1
                continue
            yield {key: value.strip() for key, value in row.items()}


def read_calendar(rows, issues) -> Calendar:
    rules = {}
    for row in rows("calendar"):
        service = row["service_id"]
        try:
            start, end = parse_date(row["start_date"]), parse_date(row["end_date"])
            flags = tuple(row[key] for key in WEEK)
            if not service or start > end or set(flags) - {"0", "1"} or service in rules:
                raise ValueError
            rules[service] = CalendarRule(start, end, tuple(flag == "1" for flag in flags))
        except ValueError:
            issues["invalid_calendar_row"] += 1

    exceptions = defaultdict(dict)
    for row in rows("calendar_dates"):
        service, kind = row["service_id"], row["exception_type"]
        try:
            day = parse_date(row["date"])
            if not service or kind not in {"1", "2"} or day in exceptions[service]:
                raise ValueError
            exceptions[service][day] = kind == "1"
        except ValueError:
            issues["invalid_calendar_exception"] += 1
    if not rules and not exceptions:
        raise FeedError("At least one usable calendar.txt or calendar_dates.txt record is required")
    return Calendar(rules, dict(exceptions))


def read_routes_and_stops(rows, issues):
    routes, stops = {}, {}
    for row in rows("routes"):
        route_id = row["route_id"]
        short, long = row.get("route_short_name", ""), row.get("route_long_name", "")
        if not route_id or route_id in routes:
            issues["invalid_or_duplicate_route"] += 1
            continue
        name = " · ".join(dict.fromkeys(filter(None, (short, long)))) or route_id
        routes[route_id] = Route(route_id, name, short, long)
    for row in rows("stops"):
        stop_id = row["stop_id"]
        if not stop_id or stop_id in stops:
            issues["invalid_or_duplicate_stop"] += 1
            continue
        if not row["stop_name"]:
            issues["missing_stop_name"] += 1
        stops[stop_id] = Stop(stop_id, row["stop_name"] or stop_id)
    return routes, stops


def read_trips(rows, routes, calendar, issues):
    frequencies = {row["trip_id"] for row in rows("frequencies") if row["trip_id"]}
    trips = {}
    for row in rows("trips"):
        trip_id, route, service = row["trip_id"], row["route_id"], row["service_id"]
        if not trip_id or trip_id in trips:
            issues["invalid_or_duplicate_trip"] += 1
        elif route not in routes:
            issues["orphan_route"] += 1
        elif service not in calendar.rules and service not in calendar.exceptions:
            issues["orphan_service"] += 1
        elif trip_id in frequencies:
            issues["unsupported_frequency_trip"] += 1
        else:
            trips[trip_id] = Trip(route, service)
    return trips, frequencies


def read_stop_times(rows, trips, stops, frequencies, issues):
    times = defaultdict(list)
    input_count = 0
    for row in rows("stop_times"):
        input_count += 1
        trip, stop = row["trip_id"], row["stop_id"]
        if trip in frequencies:
            continue
        if trip not in trips or stop not in stops:
            issues["orphan_stop_time"] += 1
            continue
        try:
            if not re.fullmatch(r"[0-9]+", row["stop_sequence"]):
                raise ValueError
            seq = int(row["stop_sequence"])
            arr, dep = parse_time(row["arrival_time"]), parse_time(row["departure_time"])
            pickup = row.get("pickup_type", "") or "0"
            if arr > dep or pickup not in {"0", "1", "2", "3"}:
                raise ValueError
        except ValueError:
            issues["invalid_or_untimed_stop_time"] += 1
            continue
        times[trip].append(StopTime(stops[stop].stop_id, seq, arr, dep, pickup == "0"))

    cleaned = {}
    for trip_id in trips:
        # Validate one trip at a time to avoid keeping a dictionary for every stop time.
        by_sequence = {}
        for row in times.pop(trip_id, ()):
            if row.sequence in by_sequence:
                issues["duplicate_stop_sequence"] += 1
                continue
            if not row.pickup:
                issues["non_regular_pickup"] += 1
            by_sequence[row.sequence] = row
        ordered = sorted(by_sequence.values(), key=lambda row: row.sequence)
        if not ordered:
            issues["trip_without_stop_times"] += 1
        elif any(a.departure > b.arrival for a, b in zip(ordered, ordered[1:])):
            issues["non_monotonic_trip"] += 1
        else:
            cleaned[trip_id] = ordered
    return cleaned, input_count + issues.get("malformed_stop_times_row", 0)


def load_feed(source: Path, timezone: str | None = None) -> Feed:
    """Read a ZIP or directory, validate relationships, and return cleaned tables."""
    issues: Counter[str] = Counter()
    try:
        with feed_files(source) as opener:
            def rows(name):
                columns = (REQUIRED | OPTIONAL)[name]
                return read_table(opener, name, columns, issues, optional=name in OPTIONAL)

            calendar = read_calendar(rows, issues)
            zones = {row["agency_timezone"] for row in rows("agency") if row["agency_timezone"]}
            if not timezone and len(zones) > 1:
                raise FeedError("Expected one agency timezone per feed")
            zone = ZoneInfo(timezone or next(iter(zones), "Asia/Kolkata"))
            routes, stops = read_routes_and_stops(rows, issues)
            trips, frequencies = read_trips(rows, routes, calendar, issues)
            times, input_count = read_stop_times(rows, trips, stops, frequencies, issues)
    except (OSError, BadZipFile, UnicodeError, csv.Error, ZoneInfoNotFoundError, RuntimeError) as exc:
        raise FeedError(f"Could not read GTFS feed: {exc}") from exc

    trips = {trip_id: trips[trip_id] for trip_id in times}
    boarding_services = {
        trips[trip_id].service_id for trip_id, records in times.items()
        if any(row.pickup for row in records)
    }
    spans = calendar.spans(boarding_services)
    if not spans:
        raise FeedError("No usable fixed departures with calendar coverage")
    return Feed(
        source, zone, routes, stops, trips, times, calendar, dict(sorted(issues.items())),
        input_count, min(spans), max(spans),
    )
