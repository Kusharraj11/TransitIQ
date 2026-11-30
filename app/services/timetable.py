"""Build an immutable-by-convention index and answer dated schedule queries."""

from array import array
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from app.services.gtfs import Feed
from app.services.headways import BREAK_SECONDS, BUCKETS, daypart, summarize

ONE_DAY = timedelta(days=1)
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class UnknownService(LookupError):
    """The requested route, stop, or route-stop pair does not exist."""


class InvalidClock(ValueError):
    """The local wall-clock time does not map to exactly one instant."""


@dataclass(frozen=True, order=True, slots=True)
class Departure:
    instant: int
    trip_id: str
    service_date: date
    service_seconds: int


@dataclass(frozen=True, slots=True)
class DaySchedule:
    departures: tuple[Departure, ...]
    instants: tuple[int, ...]
    start: int
    end: int


def midnight(day: date, zone: ZoneInfo) -> int:
    return int(datetime.combine(day, time.min, zone).timestamp())


def gtfs_anchor(day: date, zone: ZoneInfo) -> int:
    """GTFS measures elapsed seconds from local noon minus 12 real hours."""
    return int(datetime.combine(day, time(12), zone).timestamp()) - 12 * 3600


def resolve_clock(day: date, clock: time, zone: ZoneInfo) -> datetime:
    """Reject skipped or repeated wall-clock times on timezone transitions."""
    if clock.tzinfo is not None:
        raise InvalidClock("Use local time without a UTC offset")
    wall = datetime.combine(day, clock)
    candidates = {
        int(instant.timestamp()): instant
        for fold in (0, 1)
        if (instant := wall.replace(tzinfo=zone, fold=fold))
        .astimezone(UTC).astimezone(zone).replace(tzinfo=None) == wall
    }
    if len(candidates) != 1:
        raise InvalidClock(f"{clock.isoformat()} is ambiguous or unavailable in {zone.key}")
    return wall.replace(tzinfo=zone)


class Timetable:
    """Share parsed data and bounded, thread-safe per-instance query caches."""

    def __init__(self, feed: Feed, *, keep_stop_times: bool = True):
        self._usable_stop_times = sum(map(len, feed.times.values()))
        self.feed = feed if keep_stop_times else replace(feed, times={})
        self._trip_ids = tuple(sorted(feed.trips))
        self._trip_base = max(1, len(self._trip_ids))
        trip_numbers = {trip_id: index for index, trip_id in enumerate(self._trip_ids)}
        index = defaultdict(lambda: defaultdict(lambda: array("Q")))
        positions = defaultdict(dict)
        self._last_offset = 0
        for trip_id, records in feed.times.items():
            trip = feed.trips[trip_id]
            trip_number = trip_numbers[trip_id]
            for row in records:
                if not row.pickup:
                    continue
                key = (trip.route_id, row.stop_id)
                # One integer preserves departure order and the trip-ID tie break.
                index[key][trip.service_id].append(row.departure * self._trip_base + trip_number)
                order = positions[trip.route_id]
                order[row.stop_id] = min(order.get(row.stop_id, row.sequence), row.sequence)
                self._last_offset = max(self._last_offset, row.departure)
        for services in index.values():
            for service, records in services.items():
                services[service] = array("Q", sorted(records))
        self._index = dict(index)
        self._route_stops = {
            route_id: tuple(
                feed.stops[stop_id] for stop_id in sorted(order, key=lambda stop: (order[stop], stop))
            )
            for route_id, order in positions.items()
        }
        self._day = lru_cache(maxsize=256)(self._build_day)
        self._profile = lru_cache(maxsize=128)(self._build_profile)

    def _check_route(self, route_id: str) -> None:
        if route_id not in self.feed.routes:
            raise UnknownService(f"Unknown route {route_id!r}")

    def check_pair(self, route_id: str, stop_id: str) -> None:
        self._check_route(route_id)
        if stop_id not in self.feed.stops:
            raise UnknownService(f"Unknown stop {stop_id!r}")
        if (route_id, stop_id) not in self._index:
            raise UnknownService(f"Route {route_id!r} has no regular pickup at stop {stop_id!r}")

    def routes(self, query: str = ""):
        term = query.strip().casefold()
        return [
            route for route in self.feed.routes.values()
            if term in route.route_id.casefold() or term in route.name.casefold()
        ]

    def stops(self, query: str = "", route_id: str | None = None):
        if route_id is not None:
            self._check_route(route_id)
        source = self.feed.stops.values() if route_id is None else self._route_stops.get(route_id, ())
        term = query.strip().casefold()
        return [stop for stop in source if term in stop.stop_id.casefold() or term in stop.name.casefold()]

    def _local(self, instant: int) -> datetime:
        return (EPOCH + timedelta(seconds=instant)).astimezone(self.feed.timezone)

    def _build_day(self, route_id: str, stop_id: str, day: date) -> DaySchedule:
        zone = self.feed.timezone
        start, end = midnight(day, zone), midnight(day + ONE_DAY, zone)
        found = []
        # The extra day on either edge allows for daylight saving transitions.
        lookback = self._last_offset // 86400 + 1
        first = max(day - timedelta(days=lookback), self.feed.start)
        last = min(day + ONE_DAY, self.feed.end)
        services = self._index[(route_id, stop_id)]
        for offset in range((last - first).days + 1):
            service_day = first + timedelta(days=offset)
            anchor = gtfs_anchor(service_day, zone)
            for service, entries in services.items():
                if not self.feed.calendar.active(service, service_day):
                    continue
                lo = bisect_left(entries, (start - anchor) * self._trip_base)
                hi = bisect_left(entries, (end - anchor) * self._trip_base)
                for packed in entries[lo:hi]:
                    seconds, trip_number = divmod(packed, self._trip_base)
                    found.append(Departure(anchor + seconds, self._trip_ids[trip_number], service_day, seconds))
        found.sort()
        return DaySchedule(tuple(found), tuple(item.instant for item in found), start, end)

    def _neighbors(self, route_id: str, stop_id: str, day: date):
        before = self._day(route_id, stop_id, day - ONE_DAY).instants
        after = self._day(route_id, stop_id, day + ONE_DAY).instants
        return before[-1:], after[:1]

    def _serialize(self, departure: Departure):
        hours, remainder = divmod(departure.service_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return dict(
            trip_id=departure.trip_id,
            departure_at=self._local(departure.instant),
            service_date=departure.service_date,
            gtfs_time=f"{hours:02}:{minutes:02}:{seconds:02}",
        )

    def departures(self, route_id: str, stop_id: str, day: date, clock: time, limit: int):
        self.check_pair(route_id, stop_id)
        at = resolve_clock(day, clock, self.feed.timezone)
        instant = at.timestamp()
        schedule = self._day(route_id, stop_id, day)
        first = bisect_left(schedule.instants, instant)
        items = schedule.departures[first:first + limit]
        return at, instant, schedule, first, items

    def query(self, route_id: str, stop_id: str, day: date, clock: time, limit: int, *, eta=False):
        at, instant, schedule, first, items = self.departures(route_id, stop_id, day, clock, limit)
        before, after = self._neighbors(route_id, stop_id, day)
        next_pos = bisect_right(schedule.instants, instant)
        previous = schedule.instants[next_pos - 1:next_pos] if next_pos else before
        following = schedule.instants[next_pos:next_pos + 1] or after
        exact = first < len(schedule.instants) and schedule.instants[first] == instant
        bracketed = bool(previous and following)
        within_break = (
            bracketed and not exact and following[0] - previous[0] > BREAK_SECONDS
        )
        bucket = daypart(at.hour)
        if not schedule.instants:
            status = "no_service" if self.feed.start <= day <= self.feed.end else "outside_coverage"
        elif within_break:
            status = "service_break"
        else:
            status = "scheduled" if items else "no_more_departures"
        result = dict(
            route_id=route_id, stop_id=stop_id, query_at=at, status=status,
            departures=[self._serialize(entry) for entry in items],
        )
        if eta:
            expected = None
            if items and bracketed and following[0] - previous[0] <= BREAK_SECONDS:
                expected = self._profile(route_id, stop_id, day)["dayparts"][BUCKETS.index(bucket)][
                    "expected_wait_min"
                ]
            result.update(
                scheduled_wait_min=(items[0].instant - instant) / 60 if items else None,
                expected_wait_min=expected, daypart=bucket,
            )
        return result

    def _build_profile(self, route_id: str, stop_id: str, day: date):
        schedule = self._day(route_id, stop_id, day)
        before, after = self._neighbors(route_id, stop_id, day)
        instants = before + schedule.instants + after
        local = [self._local(instant) for instant in instants]
        gaps = defaultdict(list)
        counts = defaultdict(int)
        hourly = [0] * 24
        for value in local[len(before):len(before) + len(schedule.instants)]:
            counts[daypart(value.hour)] += 1
            hourly[value.hour] += 1
        breaks = []
        for a, b, start, end in zip(instants, instants[1:], local, local[1:]):
            gap = b - a
            if gap > BREAK_SECONDS and a < schedule.end and b > schedule.start:
                breaks.append(dict(
                    starts_at=start, ends_at=end, duration_min=gap / 60,
                    overnight=start.date() != end.date(),
                ))
            # Keep estimates within one daypart occurrence, including the split off periods.
            elif 0 < gap <= BREAK_SECONDS and start.date() == end.date() == day:
                bucket = daypart(start.hour)
                if bucket == daypart(end.hour):
                    gaps[bucket].append(gap)
        return dict(
            route_id=route_id, stop_id=stop_id, date=day, total_departures=len(schedule.departures),
            hours=[
                dict(hour=hour, departures=count, is_peak=daypart(hour) in {"morning-peak", "evening-peak"})
                for hour, count in enumerate(hourly)
            ],
            dayparts=[
                dict(daypart=bucket, departures=counts[bucket], **summarize(gaps[bucket]))
                for bucket in BUCKETS
            ],
            breaks=breaks,
        )

    def analytics(self, route_id: str, stop_id: str, day: date):
        self.check_pair(route_id, stop_id)
        return self._profile(route_id, stop_id, day)

    def dataset_info(self, today: date | None = None) -> dict:
        feed = self.feed
        today = today or datetime.now(feed.timezone).date()
        if today < feed.start:
            status = "upcoming"
        elif today > feed.end:
            status = "historical"
        else:
            status = "current"
        return dict(
            source=feed.source.name,
            timezone=feed.timezone.key,
            today=today,
            service_start=feed.start,
            service_end=feed.end,
            status=status,
            routes=len(feed.routes), stops=len(feed.stops), trips=len(feed.trips),
            input_stop_times=feed.input_stop_times,
            usable_stop_times=self._usable_stop_times,
            issues=feed.issues,
        )
