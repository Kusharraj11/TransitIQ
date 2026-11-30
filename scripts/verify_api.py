"""Check all public endpoints against either supported Delhi demo feed."""

import argparse
import json
from pathlib import Path

from httpx2 import Client

DEMO_CASES = json.loads(Path(__file__).with_name("demo_cases.json").read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    with Client(base_url=args.base_url, trust_env=False) as client:
        def get(path, params=None, status=200):
            response = client.get(path, params=params)
            assert response.status_code == status, response.text
            print(f"{response.status_code} {response.url.raw_path.decode()}")
            return response

        assert get("/health").json()["status"] == "ready"
        info = get("/dataset/info").json()
        case = DEMO_CASES.get(info["source"])
        assert case is not None, f"No verification case for {info['source']!r}"
        assert info["trips"] == case["trips"]
        print(f"Verifying {info['source']} on {case['date']}")

        route_id, stop_id = case["route"], case["stop"]
        date_stop = {"route_id": route_id, "stop_id": stop_id, "date": case["date"]}
        query = date_stop | {"time": "08:00", "limit": 3}
        assert any(route["route_id"] == route_id for route in get("/routes", {"q": "159UP"}).json())
        assert any(stop["stop_id"] == stop_id for stop in get(f"/routes/{route_id}/stops").json())
        assert any(stop["stop_id"] == stop_id for stop in get("/stops", {"q": stop_id}).json())
        listed = get("/departures", query).json()["departures"]
        assert [departure["gtfs_time"] for departure in listed] == case["departures"]
        eta = get("/eta", query).json()
        assert eta["scheduled_wait_min"] == case["scheduled_wait"]
        assert f"{eta['expected_wait_min']:.1f} min" == case["displayed_typical_wait"]
        assert get("/headways", date_stop).json()["total_departures"] == case["total_departures"]
        assert len(get("/analytics", date_stop).json()["hours"]) == 24
        outside = get("/eta", query | {"date": case["outside_date"]}).json()
        assert outside["status"] == "outside_coverage" and outside["scheduled_wait_min"] is None
        get("/eta", query | {"stop_id": "missing"}, status=404)
        get("/eta", query | {"time": "27:00"}, status=422)
        assert "Swagger UI" in get("/docs").text
        assert "Bus schedule explorer" in get("/dashboard").text


if __name__ == "__main__":
    main()
