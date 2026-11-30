# Five-minute live demo

The demo uses the official Delhi GTFS feed v32. Install the ZIP and run `.\setup.ps1` once in the project folder. Start with `.\start.ps1` if the service is stopped. Open the dashboard and check for the **Current timetable** badge and Delhi Transport Stack credit. [Feed installation](DELHI_CURRENT_DATA.md#local-use) · [Dashboard](http://127.0.0.1:8000/dashboard) · [OpenAPI JSON](http://127.0.0.1:8000/openapi.json)

| Time | Show | Say |
| --- | --- | --- |
| 0:00–0:40 | Current badge, publisher credit and dataset details | “The official Delhi feed gives us 2,574 routes and an active calendar through January 1, 2040.” |
| 0:40–1:35 | Select 159UP, Inder Puri (JJ Colony), 2026-11-30, 08:00 | “The next scheduled bus is at 08:04. The four-minute scheduled wait applies at 08:00. The 2.78-minute typical wait describes a random arrival during the morning service.” |
| 1:35–2:25 | Hourly chart and regularity table | “The timetable lists 303 departures here that day. The bars count departures by hour, and CV describes how uneven the gaps are.” |
| 2:25–3:10 | Set 03:00, then change the date to December 31, 2024 | “At 03:00 the next bus is at 04:20, and typical wait is unavailable during the service break. Both waits are absent when the selected date is outside the calendar.” |
| 3:10–4:00 | Inspect `/eta` and `/analytics` via Swagger or PowerShell | “The dashboard uses these responses directly. The API checks query parameters and returns 404 for an unknown boarding pair.” |
| 4:00–5:00 | Show the index, a hand calculation test, and the measured report | “Binary search finds the first scheduled departure. The variance term increases typical wait when buses are unevenly spaced.” |

For the code walkthrough, open `app/main.py`, `app/services/gtfs.py`, `app/services/timetable.py`, `app/services/headways.py` and `tests/test_transitiq_service.py` in that order. Start with the lifespan, follow one request, and end with the 7.5-minute hand-checked example. Run `.\stop.ps1` to stop the background app when finished.

For an offline walkthrough, start with `TRANSITIQ_FEED` set to the absolute path of `data/cluster`. On June 1, 2023 at 08:00, 159UP at Inder Puri JJ Colony shows an 08:02 departure and a two-minute scheduled wait.
