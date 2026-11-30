from datetime import date, time
from zoneinfo import ZoneInfo

import pytest

from app.services.gtfs import load_feed
from app.services.headways import summarize
from app.services.timetable import InvalidClock, Timetable, UnknownService, gtfs_anchor, resolve_clock
from test_transitiq_feed import feed_dir

MONDAY = date(2024, 1, 1)
TUESDAY = date(2024, 1, 2)


@pytest.fixture
def service(feed_dir):
    return Timetable(load_feed(feed_dir))


@pytest.mark.parametrize("gaps, mean, variance, wait", [
    ([600, 600, 1200], 800 / 60, 80000 / 3600, 7.5),
    ([600, 600], 10, 0, 5),
    ([7200], 120, 0, 60),
])
def test_hand_calculated_statistics(gaps, mean, variance, wait):
    result = summarize(gaps)
    assert result["mean_headway_min"] == pytest.approx(mean)
    assert result["variance_min2"] == pytest.approx(variance)
    assert result["std_headway_min"] == pytest.approx(variance ** 0.5)
    assert result["expected_wait_min"] == pytest.approx(wait)
    assert result["cv"] == pytest.approx(variance ** 0.5 / mean)
    assert result["departures_per_hour"] == pytest.approx(60 / mean)


def test_missing_interval_has_no_statistics():
    result = summarize([])
    assert result.pop("intervals") == 0
    assert all(value is None for value in result.values())


def test_search_and_unknown_pair(service):
    assert [route.route_id for route in service.routes("DELHI")] == ["001"]
    assert [route.route_id for route in service.routes("002")] == ["002"]
    assert [stop.stop_id for stop in service.stops(route_id="001")] == ["0001", "0002"]
    with pytest.raises(UnknownService, match="no regular pickup"):
        service.analytics("002", "0001", MONDAY)
    with pytest.raises(UnknownService, match="Unknown route"):
        service.stops(route_id="nope")
    with pytest.raises(UnknownService, match="Unknown stop"):
        service.query("001", "nope", MONDAY, time(8), 3)


def test_same_instant_and_off_hours(service):
    exact = service.query("001", "0001", MONDAY, time(8), 2, eta=True)
    assert exact["scheduled_wait_min"] == 0
    assert exact["expected_wait_min"] == pytest.approx(7.5)
    assert [entry["trip_id"] for entry in exact["departures"]] == ["a", "b"]
    assert exact["status"] == "scheduled"
    gap = service.query("001", "0001", MONDAY, time(12), 1, eta=True)
    assert gap["scheduled_wait_min"] == 710
    assert gap["expected_wait_min"] is None
    assert gap["status"] == "service_break"


def test_previous_service_day_and_removed_current_day(service):
    late = service.query("001", "0001", TUESDAY, time(1), 3, eta=True)
    assert late["departures"][0]["gtfs_time"] == "25:15:00"
    assert late["departures"][0]["service_date"] == MONDAY
    assert late["departures"][0]["departure_at"].isoformat() == "2024-01-02T01:15:00+05:30"
    assert late["scheduled_wait_min"] == 15
    assert late["expected_wait_min"] is None
    empty = service.query("001", "0001", TUESDAY, time(8), 3, eta=True)
    assert empty["status"] == "service_break"
    assert empty["scheduled_wait_min"] is None
    assert empty["departures"] == []
    [gap] = service.analytics("001", "0001", TUESDAY)["breaks"]
    assert gap["overnight"] and gap["ends_at"].date() == date(2024, 1, 3)


def test_empty_day_and_historical_bounds(service):
    friday = date(2024, 1, 5)
    inactive = service.query("002", "0002", friday, time(8), 3, eta=True)
    assert inactive["status"] == "no_service"
    assert inactive["expected_wait_min"] is None
    outside = service.query("001", "0001", date(2026, 11, 29), time(8), 3, eta=True)
    assert outside["status"] == "outside_coverage"
    assert outside["scheduled_wait_min"] is None
    assert service.dataset_info(friday)["status"] == "current"
    assert service.dataset_info(date(2026, 11, 29))["status"] == "historical"
    assert service.dataset_info(date(2000, 1, 1))["status"] == "upcoming"


def test_daily_analytics_and_overnight_detection(service):
    wednesday = date(2024, 1, 3)
    analytics = service.analytics("001", "0001", wednesday)
    peak = analytics["dayparts"][0]
    assert peak["daypart"] == "morning-peak"
    assert peak["departures"] == 4
    assert peak["intervals"] == 3
    assert analytics["total_departures"] == 5
    assert len(analytics["hours"]) == 24
    assert analytics["hours"][8] == {"hour": 8, "departures": 4, "is_peak": True}
    assert analytics["hours"][12] == {"hour": 12, "departures": 0, "is_peak": False}
    assert any(gap["overnight"] for gap in analytics["breaks"])
    assert any(not gap["overnight"] for gap in analytics["breaks"])
    assert service.analytics("001", "0001", wednesday) is analytics


def test_dst_clock_resolution_and_service_anchor():
    zone = ZoneInfo("America/New_York")
    spring = date(2024, 3, 10)
    fall = date(2024, 11, 3)
    with pytest.raises(InvalidClock):
        resolve_clock(spring, time(2, 30), zone)
    with pytest.raises(InvalidClock):
        resolve_clock(fall, time(1, 30), zone)
    with pytest.raises(InvalidClock, match="UTC offset"):
        resolve_clock(fall, time.fromisoformat("03:00+00:00"), zone)
    assert resolve_clock(spring, time(3, 30), zone).isoformat() == "2024-03-10T03:30:00-04:00"
    assert gtfs_anchor(spring, zone) == resolve_clock(spring, time(0), zone).timestamp() - 3600
