from datetime import date
from pathlib import Path
from zipfile import ZipFile

import pytest

from app.services.gtfs import FeedError, load_feed, parse_time


@pytest.fixture
def feed_dir(tmp_path):
    files = {
        "routes": "route_id,route_short_name,route_long_name\n001,159,Delhi to North\n002,160,South\n",
        "stops": "stop_id,stop_name\n0001,Central Market\n0002,Clock Tower\n0003,Unused Stop\n",
        "trips": "route_id,service_id,trip_id\n"
                 "001,weekly,a\n001,weekly,b\n001,weekly,c\n001,weekly,d\n"
                 "001,weekly,end\n001,weekly,late\n002,extra,extra\n",
        "stop_times": "trip_id,arrival_time,departure_time,stop_id,stop_sequence,pickup_type\n"
                      "a,08:00:00,08:00:00,0001,1,0\n"
                      "a,08:05:00,08:05:30,0002,2,0\n"
                      "b,08:10:00,08:10:00,0001,1,0\n"
                      "c,08:20:00,08:20:00,0001,1,0\n"
                      "d,08:40:00,08:40:00,0001,1,0\n"
                      "end,23:50:00,23:50:00,0001,1,0\n"
                      "late,25:15:00,25:15:00,0001,1,0\n"
                      "extra,10:00:00,10:00:00,0002,1,0\n",
        "calendar": "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                    "weekly,1,1,1,1,1,0,0,20240101,20240107\n",
        "calendar_dates": "service_id,date,exception_type\n"
                          "weekly,20240102,2\nweekly,20240106,1\nextra,20240106,1\n",
    }
    for table, content in files.items():
        (tmp_path / f"{table}.txt").write_text(content, encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("value, seconds", [("6:01:13", 21673), ("25:15:00", 90900), ("99:59:59", 359999)])
def test_extended_and_normal_times(value, seconds):
    assert parse_time(value) == seconds


@pytest.mark.parametrize("value", ["", "-1:15:00", "08:60:00", "24:00:60", "100:00:00", "8:1:2"])
def test_invalid_times(value):
    with pytest.raises(ValueError):
        parse_time(value)


def test_directory_calendar_and_identifiers(feed_dir):
    feed = load_feed(feed_dir)
    assert feed.routes["001"].name == "159 · Delhi to North"
    assert set(feed.stops) == {"0001", "0002", "0003"}
    assert feed.calendar.active("weekly", date(2024, 1, 1))
    assert not feed.calendar.active("weekly", date(2024, 1, 2))
    assert feed.calendar.active("weekly", date(2024, 1, 6))
    assert not feed.calendar.active("weekly", date(2024, 1, 7))
    assert feed.calendar.active("extra", date(2024, 1, 6))
    assert feed.input_stop_times == 8
    assert not feed.issues


@pytest.mark.parametrize("prefix", ["", "nested/"])
def test_zip_and_timezone(feed_dir, prefix):
    (feed_dir / "agency.txt").write_text("agency_timezone\nEurope/London\n", encoding="utf-8")
    archive = feed_dir / "feed.zip"
    with ZipFile(archive, "w") as handle:
        for file in feed_dir.glob("*.txt"):
            handle.write(file, f"{prefix}{file.name}")
    feed = load_feed(archive)
    assert len(feed.trips) == 7
    assert feed.timezone.key == "Europe/London"
    assert load_feed(archive, "UTC").timezone.key == "UTC"


def test_ambiguous_zip(feed_dir):
    archive = feed_dir / "ambiguous.zip"
    with ZipFile(archive, "w") as handle:
        for file in feed_dir.glob("*.txt"):
            handle.write(file, f"one/{file.name}")
            handle.write(file, f"two/{file.name}")
    with pytest.raises(FeedError, match="unambiguous"):
        load_feed(archive)


def append(root: Path, file: str, text: str):
    with (root / f"{file}.txt").open("a", encoding="utf-8") as handle:
        handle.write(text)


def test_data_quality_drops_invalid_records(feed_dir):
    append(feed_dir, "trips", "009,weekly,orphan\n001,unknown,broken\n001,weekly,a\n"
                             "001,weekly,no_times\n001,weekly,reversed\n001,weekly,template\n")
    append(feed_dir, "routes", "001,Duplicate,Duplicate\n")
    append(feed_dir, "stops", "0001,Duplicate\n0004,\n")
    append(feed_dir, "calendar", "bad,1,1,9,1,1,0,0,20240101,20240107\n")
    append(feed_dir, "calendar_dates", "weekly,20240230,1\nweekly,20240102,1\n")
    (feed_dir / "frequencies.txt").write_text("trip_id,start_time,end_time,headway_secs\n"
                                            "template,06:00:00,09:00:00,300\n", encoding="utf-8")
    append(feed_dir, "stop_times",
           "a,08:10:00,08:10:00,0001,1,0\n"
           "a,09:00:00,09:00:00,9999,3,0\n"
           "a,invalid,09:00:00,0001,3,0\n"
           "a,10:01:00,10:00:00,0001,3,0\n"
           "a,10:01:00,10:01:00,0001,-1,0\n"
           "a,10:01:00,10:01:00,0001,3,2\n"
           "a,10:02:00,10:02:00,0001,4\n"
           "template,00:00:00,00:00:00,0001,1,0\n"
           "reversed,10:00:00,10:00:00,0001,1,0\n"
           "reversed,09:00:00,09:00:00,0002,2,0\n")
    feed = load_feed(feed_dir)
    assert feed.input_stop_times == 18
    assert feed.issues == {
        "duplicate_stop_sequence": 1, "invalid_calendar_exception": 2, "invalid_calendar_row": 1,
        "invalid_or_duplicate_route": 1, "invalid_or_duplicate_stop": 1,
        "invalid_or_duplicate_trip": 1, "invalid_or_untimed_stop_time": 3,
        "malformed_stop_times_row": 1, "missing_stop_name": 1, "non_monotonic_trip": 1,
        "non_regular_pickup": 1, "orphan_route": 1, "orphan_service": 1, "orphan_stop_time": 1,
        "trip_without_stop_times": 1, "unsupported_frequency_trip": 1,
    }
    assert len(feed.trips) == 7
    assert feed.stops["0004"].name == "0004"
    assert not feed.times["a"][-1].pickup


def test_calendar_dates_only(feed_dir):
    (feed_dir / "calendar.txt").unlink()
    feed = load_feed(feed_dir)
    assert feed.start == feed.end == date(2024, 1, 6)
    assert not feed.calendar.active("weekly", date(2024, 1, 1))
    assert feed.calendar.active("weekly", date(2024, 1, 6))


@pytest.mark.parametrize("file, message", [
    ("stops.txt", "Missing stops.txt"),
    ("calendar.txt calendar_dates.txt", "calendar"),
    ("missing", "does not exist"),
])
def test_missing_files(feed_dir, file, message):
    for name in file.split():
        (feed_dir / name).unlink(missing_ok=True)
    with pytest.raises(FeedError, match=message):
        load_feed(feed_dir / file if file == "missing" else feed_dir)


def test_invalid_headers_and_corrupt_archive(feed_dir):
    (feed_dir / "stops.txt").write_text("stop_id,stop_id\n1,2\n", encoding="utf-8")
    with pytest.raises(FeedError, match="columns"):
        load_feed(feed_dir)
    archive = feed_dir / "bad.zip"
    archive.write_text("invalid", encoding="utf-8")
    with pytest.raises(FeedError, match="Could not read"):
        load_feed(archive)


def test_timezone_and_no_boarding_data(feed_dir):
    with pytest.raises(FeedError, match="timezone|time zone"):
        load_feed(feed_dir, "Unknown/Zone")
    (feed_dir / "agency.txt").write_text("agency_timezone\nEurope/London\nUTC\n", encoding="utf-8")
    with pytest.raises(FeedError, match="one agency"):
        load_feed(feed_dir)
    (feed_dir / "trips.txt").write_text("trip_id,route_id,service_id\n", encoding="utf-8")
    with pytest.raises(FeedError, match="No usable"):
        load_feed(feed_dir, "UTC")
