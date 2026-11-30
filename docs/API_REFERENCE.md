# API reference

Base URL `http://127.0.0.1:8000`. The OpenAPI description lives at [`/openapi.json`](http://127.0.0.1:8000/openapi.json). [Swagger UI](http://127.0.0.1:8000/docs) uses FastAPI’s default CDN assets. The dashboard and JSON API work without that CDN.

| GET endpoint | Parameters | Result |
| --- | --- | --- |
| `/health` | — | Dataset readiness and estimate type |
| `/routes` | Optional `q` | Route IDs, names and original short/long names |
| `/routes/{route_id}/stops` | Route ID, optional `q` | Regular pickup stops ordered by earliest stop sequence |
| `/stops` | Optional `q`, optional `route_id` | Search by stop ID or name, optionally limited to a route |
| `/departures` | `route_id`, `stop_id`, `date`, `time`, optional `limit` | Scheduled trip departures on the requested civil date |
| `/eta` | Same as departures | Departures, scheduled wait, typical wait and daypart |
| `/headways` | `route_id`, `stop_id`, `date` | Departure count, headway statistics per daypart |
| `/analytics` | Same as headways | Headways, 24 hourly counts and timed service breaks |
| `/dataset/info` | — | Feed name, timezone, calendar bounds, record counts and cleaning flags |

The search is case-insensitive. Times are local `HH:MM` or `HH:MM:SS` without an offset, and dates use `YYYY-MM-DD` in the dataset timezone. `limit` defaults to 5 and accepts 1–25. Each departure includes `service_date`, original extended-clock `gtfs_time`, `departure_at` with its UTC offset, and `trip_id`. The dated queries end at the next local midnight, with eligible spillovers from earlier service days included.

## Official Delhi feed example

```powershell
$base = 'http://127.0.0.1:8000'
$params = 'route_id=1616&stop_id=1432&date=2026-11-30&time=08%3A00&limit=3'
Invoke-RestMethod "$base/eta?$params" | ConvertTo-Json -Depth 4
Invoke-RestMethod "$base/analytics?route_id=1616&stop_id=1432&date=2026-11-30"
```

On v32, the first departures are 08:04, 08:05 and 08:10. The response reports `status: scheduled`, `scheduled_wait_min: 4.0`, `expected_wait_min: 2.7838983050847457`, `daypart: morning-peak` and `estimate_type: static_timetable`.

## Status semantics

- **200** means a valid request. The schedule status can be `scheduled`, `service_break`, `no_more_departures`, `no_service`, or `outside_coverage`. Breaks can coexist with a next bus and may have no more departures for the current date. Clients should inspect `departures` and the separate wait fields.
- **404** means the route, stop, or boarding pair is unknown.
- **422** means invalid inputs or a local time that cannot map to one instant. Payloads have a `detail` field.
- **503** means dataset loading failed. Check server logs for the reason and restart after fixing the feed.
