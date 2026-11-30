from hashlib import sha256
from io import BytesIO

from fastapi.testclient import TestClient
import pytest

from app.core import config
from app.core.config import DEFAULT_FEED, Settings
from app.main import create_app
from app.services import hosted_feed
from app.services.gtfs import FeedError

PARAMS = {"route_id": "5064", "stop_id": "3075", "date": "2023-06-01", "time": "08:00", "limit": 3}


def test_feed_selection_prefers_local_current_snapshot(monkeypatch, tmp_path):
    current_feed = tmp_path / "delhi-buses.zip"
    monkeypatch.setattr(config, "CURRENT_FEED", current_feed)
    monkeypatch.delenv("TRANSITIQ_FEED", raising=False)
    monkeypatch.delenv("RENDER", raising=False)

    assert Settings.from_env().feed == DEFAULT_FEED
    current_feed.touch()
    assert Settings.from_env().feed == current_feed.resolve()
    monkeypatch.setenv("TRANSITIQ_FEED", str(DEFAULT_FEED))
    assert Settings.from_env().feed == DEFAULT_FEED


def test_render_selects_official_feed_without_override(monkeypatch, tmp_path):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.delenv("TRANSITIQ_FEED", raising=False)
    monkeypatch.setattr(config, "CURRENT_FEED", tmp_path / "local" / "delhi-buses.zip")
    monkeypatch.setattr(config, "gettempdir", lambda: str(tmp_path))
    settings = Settings.from_env()
    assert settings.feed == (tmp_path / "transitiq-delhi" / "delhi-buses.zip").resolve()
    assert settings.download_delhi_feed
    monkeypatch.setenv("TRANSITIQ_FEED", str(DEFAULT_FEED))
    assert Settings.from_env().feed == DEFAULT_FEED
    assert not Settings.from_env().download_delhi_feed


def test_official_feed_checks_hash_and_uses_pinned_mirror(monkeypatch, tmp_path):
    contents = b"feed"
    attempted = []

    def open_feed(url, *, timeout):
        attempted.append(url)
        return BytesIO(b"html" if len(attempted) == 1 else contents)

    monkeypatch.setattr(hosted_feed, "DELHI_FEED_SIZE", len(contents))
    monkeypatch.setattr(hosted_feed, "DELHI_FEED_SHA256", sha256(contents).hexdigest())
    monkeypatch.setattr(hosted_feed, "urlopen", open_feed)
    destination = tmp_path / "feed" / "delhi-buses.zip"
    hosted_feed.install_delhi_feed(destination)
    hosted_feed.install_delhi_feed(destination)
    assert destination.read_bytes() == contents
    assert attempted == list(hosted_feed.DELHI_FEED_URLS)


def test_official_feed_rejects_unverified_archive(monkeypatch, tmp_path):
    monkeypatch.setattr(hosted_feed, "urlopen", lambda url, timeout: BytesIO(b"html"))
    destination = tmp_path / "feed" / "delhi-buses.zip"
    with pytest.raises(FeedError, match="Could not download the official Delhi archive"):
        hosted_feed.install_delhi_feed(destination)
    assert not destination.exists()


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(Settings(DEFAULT_FEED))) as api:
        yield api


def test_health_catalog_and_dataset(client):
    assert client.get("/health").json() == {"status": "ready", "estimate_type": "static_timetable"}
    info = client.get("/dataset/info").json()
    assert (info["routes"], info["trips"], info["stops"], info["usable_stop_times"]) == (2, 316, 57, 9006)
    assert info["service_end"] == "2024-01-01"
    assert not info["issues"]
    routes = client.get("/routes", params={"q": "159up"}).json()
    assert [route["route_id"] for route in routes] == ["5064"]
    by_route = client.get("/routes/5064/stops").json()
    assert by_route[0]["stop_id"] == "3075"
    assert client.get("/stops", params={"route_id": "5064", "q": "3075"}).json() == [by_route[0]]
    assert client.get("/routes", params={"q": "none"}).json() == []


def test_departures_eta_and_analytics(client):
    departures = client.get("/departures", params=PARAMS).json()
    eta = client.get("/eta", params=PARAMS).json()
    assert departures["departures"] == eta["departures"]
    assert [item["gtfs_time"] for item in eta["departures"]] == ["08:02:00", "08:06:00", "08:10:00"]
    assert eta["scheduled_wait_min"] == 2
    assert eta["expected_wait_min"] == pytest.approx(3.4254385965)
    assert eta["query_at"] == "2023-06-01T08:00:00+05:30"
    keys = {key: PARAMS[key] for key in ("route_id", "stop_id", "date")}
    headways = client.get("/headways", params=keys).json()
    analytics = client.get("/analytics", params=keys).json()
    assert len(analytics["hours"]) == 24
    assert analytics["total_departures"] == sum(value["departures"] for value in analytics["hours"]) == 158
    assert len(headways["dayparts"]) == 4
    assert analytics["dayparts"] == headways["dayparts"]
    assert "breaks" not in headways
    assert any(gap["overnight"] for gap in analytics["breaks"])


@pytest.mark.parametrize("override", [
    {"limit": 0}, {"limit": 26}, {"time": "25:00"}, {"time": "08:00+05:30"},
    {"time": "08:00:60"}, {"date": "2023-02-30"}, {"date": "0001-01-01"}, {"date": "0"}, {"route_id": ""},
])
def test_invalid_queries(client, override):
    response = client.get("/eta", params=PARAMS | override)
    assert response.status_code == 422
    assert response.json()["detail"]


@pytest.mark.parametrize("override", [{"route_id": "unknown"}, {"stop_id": "unknown"}])
def test_unknown_identifiers(client, override):
    assert client.get("/eta", params=PARAMS | override).status_code == 404


def test_empty_and_break_states(client):
    for override, expected in [
        ({"date": "2026-11-29"}, "outside_coverage"),
        ({"time": "03:00"}, "service_break"),
        ({"date": "2024-01-01", "time": "23:59"}, "no_more_departures"),
    ]:
        response = client.get("/eta", params=PARAMS | override)
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == expected
        assert payload["expected_wait_min"] is None
        if expected != "service_break":
            assert payload["scheduled_wait_min"] is None
            assert payload["departures"] == []


def test_dashboard_asset_and_openapi_routes(client):
    assert client.get("/", follow_redirects=False).headers["location"] == "/dashboard"
    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert "Bus schedule explorer" in dashboard.text
    assert "id=\"filters\"" in dashboard.text
    assert client.get("/assets/dashboard.css").status_code == 200
    assert "get(\"/eta\"" in client.get("/assets/dashboard.js").text
    assert client.get("/assets/missing").status_code == 404
    schema = client.get("/openapi.json").json()
    assert len(schema["paths"]) == 9
    assert "EtaOut" in schema["components"]["schemas"]


def test_missing_dataset_returns_503(tmp_path):
    with TestClient(create_app(Settings(tmp_path / "missing.zip"))) as api:
        assert api.get("/health").status_code == 503
        assert api.get("/dataset/info").status_code == 503
        assert api.get("/dashboard").status_code == 200


def test_dst_request_returns_clean_422(monkeypatch):
    monkeypatch.setenv("TRANSITIQ_TIMEZONE", "America/New_York")
    monkeypatch.setenv("TRANSITIQ_FEED", str(DEFAULT_FEED))
    with TestClient(create_app()) as api:
        result = api.get("/eta", params=PARAMS | {"date": "2023-11-05", "time": "01:30"})
        assert result.status_code == 422
        assert "ambiguous" in result.json()["detail"]
