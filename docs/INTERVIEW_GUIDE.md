# TransitIQ Interview Guide

A practical walkthrough of TransitIQ, built and maintained by Kushar Raj Kashyap. The official Delhi timetable gives you a repeatable example for showing the interface, code and math. Use the 30-second explanation first, then practice the five-minute demo and work through the questions aloud.

## 1. Project introduction

TransitIQ is a web app for exploring when a bus is scheduled to leave a stop. It answers two different questions. “How long until the next scheduled bus from my chosen time?” is a timetable lookup. “How long would someone who arrived at a random moment usually wait?” is a statistical estimate from the gaps between buses.

Riders can inspect published service, planners and students can compare schedule patterns, and interviewers can follow the result back to the data and tests. The citywide demo uses Delhi Transport Stack v32, with service dates from January 1, 2025 through January 1, 2040. [Delhi data sources](DELHI_CURRENT_DATA.md)

TransitIQ includes a calendar-aware loader and index, FastAPI endpoints, a responsive dashboard, stop-level statistics, testing and deployment scripts.

## 2. Technology stack

- **Python 3.14** implements data processing, calculations and the HTTP service. The standard library provides CSV and ZIP reading, immutable records via dataclasses, timezone support, binary search and statistics. Go or Java could provide similar services with static compilation and different deployment tradeoffs.
- **Python’s standard library** handles CSV and ZIP input, calendar dates, time zones and timetable statistics. The service builds dictionaries and sorted tuples once for lookup.
- **FastAPI and Pydantic** validate inputs, apply typed response schemas and generate OpenAPI. FastAPI maps URLs to handlers. Pydantic parses or rejects values and serializes outgoing models. Flask plus a schema library, or Django REST Framework, could fill these roles.
- **Uvicorn, ASGI and Starlette** connect the app to HTTP. Uvicorn receives connections and invokes the ASGI app. Starlette provides the web layer beneath FastAPI, including static files and the test client. Hypercorn is another ASGI server.
- **HTML, CSS and JavaScript** implement the dashboard. HTML lays out accessible forms and tables. CSS handles viewports and draws the hourly bars. JavaScript fetches JSON and updates the screen. Streamlit would quickly build a Python-first analytics view. A React frontend could help if future user flows become larger.
- **IANA timezone rules and tzdata** supply historical offsets and daylight-saving transitions. Python's `zoneinfo` reads these rules. A fixed offset is sufficient for this Delhi example and loses the date-dependent behavior used by other cities.
- **pytest, pytest-cov and httpx2** verify data, calculations and API contracts. pytest fixtures isolate test feeds, coverage.py records executed lines and branches, and Starlette's TestClient sends requests in process via httpx2. Python's `unittest` is another test runner. An optional Playwright browser check exercises the actual UI in Chromium.
- **PowerShell and virtual environments** automate setup on Windows. `venv` isolates dependencies and pip installs the pinned files. A shell script or a Make target could provide the same workflow on another platform.
- **Git, GitHub Actions and Docker** track development, define repeatable CI, and package the local service with a health check. Another CI runner or a managed Python runtime could replace the corresponding tooling.
- **Markdown, ReportLab and Pillow** keep the interview guide editable, generate its portable PDF and draw its diagrams. A browser-print workflow or a Markdown-to-PDF converter could produce another edition.

## 3. Complete working flow

![Architecture showing the same-origin dashboard, FastAPI, the timetable service, GTFS input and in-memory indexes](diagrams/architecture.png)

On startup the server opens a GTFS directory or ZIP, validates the feed, then builds the index. The index lives in the server process. Production requests normally reuse it without reading GTFS files again.

![Data flow showing user inputs, request validation, date filtering, lookup and statistics, JSON and the rendered dashboard](diagrams/data-flow.png)

1. Pick the route, stop, date and time in the dashboard. The browser already loaded route and stop choices from the API.
2. JavaScript fetches `/eta` and `/analytics`. ETA takes the selected local time. Analytics summarizes the whole selected date.
3. FastAPI validates the types and the service checks that this route has regular pickup at this stop. The day and time become a timezone-aware instant.
4. On a cache miss, the timetable checks which services run for each relevant service date. It applies date exceptions and resolves ordinary and after-midnight GTFS times.
5. Binary search finds the first scheduled departure at or after the query. Subtracting the query time gives the scheduled wait. Consecutive departure gaps give the daypart estimates, regularity, and break detection.
6. Pydantic serializes the data as JSON. The browser displays the waits, upcoming departures, hourly chart and daypart table. An empty result keeps its explanation and leaves waits unavailable.

Use [working flow](WORKING_FLOW.md) for a request-by-request checklist and [architecture](ARCHITECTURE.md) for component ownership.

## 4. File-by-file walkthrough

### Entry points and contracts

- **`app/main.py`** contains `create_app(settings=None)`, which returns a configured FastAPI app. Its lifespan uses either explicitly supplied `Settings` or environment values. On a successful load it places a `Timetable` on `app.state`. On `FeedError` it records the problem and leaves the dataset unavailable. The app maps `UnknownService` to 404 and `InvalidClock` to 422. Request middleware records method, path, status and elapsed milliseconds. `/` redirects to `/dashboard` and `/assets` serves CSS and JavaScript.
- **`app/core/config.py`** defines `Settings(feed, timezone)`. `feed` is a filesystem path and `timezone` is an optional IANA zone name. `from_env()` checks the environment override, then the installed citywide Delhi ZIP, then the bundled sample.
- **`app/api/routes.py`** defines `get_timetable(request)`, which returns the running service or raises HTTP 503. `parse_iso_date(value)` checks the ISO date shape before converting it to a Python date. Catalog handlers accept optional search terms. Departure and ETA handlers accept the route ID, stop ID, local date, clock text and a limit. Both analytics handlers accept a route ID, stop ID, and date. These handlers return service data and FastAPI applies the response contracts.
- **`app/models/schemas.py`** defines those contracts. `Health` and `DatasetInfo` describe service readiness and data availability. `RouteOut` and `StopOut` expose the catalog. `DepartureOut` contains the actual moment in the feed timezone, GTFS clock text, service date and trip ID. `EtaOut` extends `DeparturesOut` with separate nullable waits and a daypart. `HeadwaysOut` wraps `DaypartOut` metrics. `AnalyticsOut` adds `HourOut` counts and `ServiceBreakOut` intervals. `ErrorDetail` documents a message field.

### Reading the feed

- **`app/services/gtfs.py`** uses `FeedError` for feed-level failure. `parse_time(value)` returns elapsed service-clock seconds. `parse_date(value)` returns a calendar date from an eight-digit GTFS date string.
- `feed_files(source)` is a context manager that yields a text opener for a directory or a single unambiguous ZIP feed. `read_table(opener, name, columns, issues, optional=False)` yields dictionaries with trimmed string values, reports wrong-width records, and requires the declared columns.
- `Route` and `Stop` store IDs and labels. `Trip` maps a trip to a route and a service ID. `StopTime` carries a stop, sequence, arrival, departure and regular-pickup flag. `CalendarRule(start, end, weekdays)` holds the recurring service pattern. `Calendar.active(service_id, day)` checks a date override before the recurring rule. `Calendar.spans(services)` gathers nominal bounds for usable service IDs.
- `read_calendar(rows, issues)` builds calendar rules and exceptions. `read_routes_and_stops(rows, issues)` builds the catalog dictionaries. `read_trips(rows, routes, calendar, issues)` returns valid trip records and the IDs of frequency templates to exclude. `read_stop_times(rows, trips, stops, frequencies, issues)` returns clean per-trip rows and the input record count. It checks route and stop references through the already-loaded tables, validates times and sequences, and drops nonmonotonic trips.
- `load_feed(source, timezone=None)` calls those readers, resolves the zone and returns a `Feed` with validated tables, issue totals, nominal bounds, and source metadata. It raises `FeedError` if a usable fixed timetable cannot be built.

### Lookup and math

- **`app/services/timetable.py`** implements `Timetable(feed)`. Construction groups pickup-enabled departures by route, stop and service, sorts each group, and calculates route stop order. `routes(query)` and `stops(query, route_id=None)` return matching catalog records. `check_pair(route_id, stop_id)` raises `UnknownService` for a missing or non-boardable pair.
- `midnight(day, zone)` returns a civil date boundary as seconds since the UTC epoch. `gtfs_anchor(day, zone)` calculates local noon minus twelve elapsed hours. `resolve_clock(day, clock, zone)` returns a timezone-aware date and time or raises `InvalidClock`.
- `_build_day(route_id, stop_id, day)` returns a `DaySchedule` with sorted `Departure` records, an array of their instants, and day boundaries. `_neighbors(...)` adds the prior day's last and following day's first instant when available. `_serialize(departure)` returns the public fields with both GTFS and civil time.
- `departures(route_id, stop_id, day, clock, limit)` returns the localized query time, its absolute instant, the day timeline, the first matching position, and the requested slice. `query(..., eta=False)` turns those into a status and response dictionary and optionally computes the two waits.
- `_build_profile(route_id, stop_id, day)` returns hour counts, daypart metrics and breaks. `analytics(...)` checks the route-stop pair and returns the cached profile. `dataset_info(today=None)` returns inventory and coverage metadata, using the current feed-local date by default.
- **`app/services/headways.py`** holds `daypart(hour)` and `summarize(gaps_seconds)`. The first maps an hour to a fixed bucket. The second takes already-filtered positive gaps and returns count, mean, population variance, standard deviation, CV, rate and typical wait, using minutes for display values.

This is the lookup at the center of `departures()`.

```python
instant = at.timestamp()
schedule = self._day(route_id, stop_id, day)
first = bisect_left(schedule.instants, instant)
items = schedule.departures[first:first + limit]
```

1. Convert the validated local time to an absolute instant so comparisons work across timezone offsets.
2. Get the sorted timeline from the cache or compute it from calendar-active entries.
3. Find the first position whose time is at least as large as the query. Equality is allowed.
4. Take up to `limit` records from that position. If `first` equals the length, this slice is empty.

This is the core of `summarize()` after it handles an empty list.

```python
mean = sum(gaps_seconds) / len(gaps_seconds)
variance = pvariance(gaps_seconds)
expected_wait_min = (mean / 2 + variance / (2 * mean)) / 60
```

1. Divide the sum of eligible gaps by their count to get the average in seconds.
2. Use population variance, in seconds squared, for these schedule intervals.
3. Add the irregularity penalty, then convert the total from seconds to minutes.

### Browser, evaluation and operating files

- **`dashboard/index.html`** provides the form, summary, chart container, data table and dataset panel. **`dashboard/dashboard.css`** sets typography, layout, colors and mobile breakpoints.
- **`dashboard/dashboard.js`** uses `get(path, params, signal)` to request JSON. `initialize()` loads metadata and the route list. `loadStops()` refreshes regular boarding stops for the active route. `loadResults()` sends the two schedule requests, aborts stale work and updates status. `showResults(eta, stats, chosenDate)` renders formatted metrics, chart, tables and gaps from the API. `clearResults(message, selection)` resets stale displays and `showDataset(info)` renders feed coverage. The browser formats values supplied by Python.
- **`data/delhi-current/`** holds the local official ZIP and publisher license. **`data/cluster/`** provides the independently sourced historical sample for offline testing.
- **`scripts/analyze_dataset.py`** measures feed inventory, segment statistics and stop-level daily profiles. **`scripts/benchmark.py`** times feed preparation, indexed lookup and live endpoints. **`scripts/verify_api.py`** checks all live API routes. **`scripts/verify_dashboard.cjs`** checks both demo feeds in the browser and can capture screenshots. **`scripts/render_interview.py`** regenerates the diagrams and PDF from this guide.
- **`test_transitiq_feed.py`** verifies parsing and cleanup on a synthetic feed. **`test_transitiq_service.py`** covers service rules, timestamps, gaps, search and arithmetic. **`test_transitiq_api.py`** checks responses, endpoint errors, assets and the OpenAPI contract.
- **`setup.ps1`** prepares the local environment. **`start.ps1`** starts Uvicorn and probes readiness. **`stop.ps1`** checks ownership of the recorded PID before stopping the process tree. **`test.ps1`** runs pytest and generates HTML coverage. **`Dockerfile`**, **`docker-compose.yml`**, and **`.github/workflows/ci.yml`** describe packaging, local port mapping and automated checks.

## 5. The dataset

GTFS means **General Transit Feed Specification**. A static GTFS feed is a set of related CSV tables, traditionally distributed together as a ZIP. Think of routes as bus lines, trips as individual runs, and stop times as the timed calls on each run.

- `routes.txt` defines the route ID and rider-facing names.
- `stops.txt` defines stop IDs and names. Full feeds can include coordinates and parent station relationships.
- `trips.txt` links each trip to a `route_id` and `service_id`.
- `stop_times.txt` links each trip to stops in `stop_sequence` order and gives scheduled arrival and departure clock values.
- `calendar.txt` assigns ordinary days and date bounds to a service ID. Optional `calendar_dates.txt` can add or remove dates. Some feeds define all service only in that exceptions table.
- `agency.txt` supplies the agency timezone. The official feed uses `Asia/Kolkata`, which is also TransitIQ’s default for feeds without this table.

IDs must remain strings. If a spreadsheet-style conversion reads `001` as `1`, a join can fail. Timetables also need checks for missing references, duplicate IDs or sequences, impossible times and nonmonotonic trips. TransitIQ logs how many rows it flags. Timepoints with missing times are skipped, and frequency templates or non-regular pickup are omitted from available departures.

**Static GTFS** describes planned service. **GTFS Realtime** can provide trip updates, vehicle positions and service alerts. The official v32 schedule contains 2,574 routes, 6,862 stops, 80,357 trips and 2,737,136 stop-time rows. [Delhi feed details](DELHI_CURRENT_DATA.md) · [GTFS Schedule Reference](https://gtfs.org/documentation/schedule/reference/) · [GTFS Realtime Reference](https://gtfs.org/documentation/realtime/reference/)

## 6. Algorithms with hand calculations

### Dated ETA

Suppose the listed departures are 07:59, 08:02, 08:06 and 08:10. At 08:00 the first value at or after the query is 08:02. The scheduled wait is two minutes. At 08:02 exactly the wait is zero. If the date has no eligible later departure, the next bus and the scheduled wait are unavailable.

GTFS can write a Monday trip as `25:15:00`. The elapsed value is 90,900 seconds, and in Delhi it lands at Tuesday 01:15. The trip stays associated with Monday’s calendar, even if Tuesday’s service is cancelled. IANA timezone data and the GTFS noon-minus-twelve-hours rule keep elapsed service time well defined on daylight-saving dates.

### Headways, variance and wait

At 08:00, 08:10, 08:20 and 08:40, the gaps are 10, 10 and 20 minutes. The mean is 40 / 3 = 13.33 minutes. The deviations are -3.33, -3.33 and +6.67. Their squared deviations average to 22.22 minutes squared. Standard deviation is its square root, about 4.71 minutes. CV is 4.71 / 13.33 = 0.354, and the frequency estimate is 60 / 13.33 = 4.50 buses per hour.

**E[W] = E[H]/2 + Var(H)/(2 × E[H]).**

With those gaps, expected wait is 13.33 / 2 + 22.22 / 26.67 = 7.5 minutes. Taking half the mean alone would give 6.67 minutes. Another way to see it is to imagine all 40 minutes available for random arrivals. Half of them are in the 20-minute gap. In that gap, the average remaining wait is 10 minutes. In the shorter gaps it is 5 minutes. The weighted wait is therefore 0.5 × 10 + 0.5 × 5 = 7.5. The 0.83-minute penalty comes from being more likely to arrive during a long gap.

### Time of day and breaks

At 10:59 a departure is in morning peak, and at 11:00 it is in midday. The full groups are morning peak from 07:00 to 11:00, midday from 11:00 to 16:00, evening peak from 16:00 to 20:00, and off hours elsewhere. All end times are exclusive. A gap crossing those group boundaries is excluded from the per-group averages. The chart still counts all departures in their actual local clock hours.

From 21:40 to the following 05:14 the gap is 454 minutes. It crosses midnight and exceeds 120 minutes, so analytics calls it an overnight service break. A gap of exactly 120 minutes is eligible if it meets the daypart rule. Duplicate timestamps count as departures and add no positive interval. At 03:00 on June 1, route 5064 can show the scheduled wait to 05:14. Its random-arrival wait comes back empty because the query is inside a break.

### Running time and memory

If there are N stop-time records, parsing and grouping are O(N) with up to O(N log N) sorting at build time and O(N) memory for the data and index. Given a warm timeline of D departures, binary search and a slice of K results take O(log D + K). A new profile walks the dated departures in O(D) time. Calendar filtering looks at a bounded range of service dates and uses sorted lists to keep only relevant departures. Large feeds trade extra startup work and memory for fast repeated lookup. See [algorithms](ALGORITHMS.md).

## 7. Backend explanation

A REST API uses HTTP resources and methods. A GET request reads data. In TransitIQ, `/routes` and `/stops` are catalogs, `/departures` and `/eta` answer a dated lookup, `/headways` and `/analytics` summarize intervals, and `/dataset/info` and `/health` describe data and readiness.

The browser sends query parameters such as `route_id=5064`. FastAPI binds named parameters to Python values and rejects malformed dates, invalid times and limits outside 1–25. Pydantic models define outgoing fields, nulls and enumerated status values. Swagger provides interactive endpoint documentation and OpenAPI gives a machine-readable contract.

A 200 response can contain an empty timetable. An unknown route or stop pair gives 404. An invalid date or ambiguous wall time gives 422. Missing or invalid data gives 503. Distinguishing these cases lets the dashboard say whether the user should change the input, try another date, or fix server configuration.

The process parses the feed once at startup. A 256-entry LRU stores dated timelines, and a 128-entry LRU stores dated profiles. Each cache is synchronized and may redo a pure computation if identical misses arrive together. The feed is replaced by restarting the app. Another worker would own a separate index and set of caches. See the [API reference](API_REFERENCE.md) and [verification report](TEST_REPORT.md).

## 8. Actual challenges and solutions

- **Test client hung on Windows.** A Python stack dump showed asyncio waiting in the Windows socket-pair fallback. Running the tests with loopback access let the event loop start. The pinned development stack uses Starlette’s supported httpx2 test client.
- **The first full suite had one failing assertion.** The Tuesday fixture removed daytime service, yet Monday’s 25:15 departure still landed early Tuesday. Wednesday’s first bus gave the long interval a second endpoint. The engine returned `service_break`. We corrected the test to verify the overnight endpoint and empty departing trips. Another test checks `no_more_departures` when there is no bounded break at the end of the feed.
- **Timetable precision could be mistaken for prediction.** In the v32 route 159UP audit, all 29 directional segments had identical scheduled durations across observations, with zero records containing scheduled dwell. The UI labels estimates as timetable-based, exposes calendar dates and separates the two wait values.
- **Index build and query latency.** TransitIQ validates and indexes the feed once at startup. On the citywide feed, preparation took 38.93 seconds in one benchmark run. Warm indexed lookup had a 0.0160 ms median, and live ETA requests had a 2.9633 ms median. [Verification report](TEST_REPORT.md)

## 9. Interview questions and answers

### 01. What does TransitIQ do?
It finds the next scheduled departures for a bus stop and explains how often buses are scheduled there.

### 02. Where does the demonstration data come from?
The demo uses the v32 timetable published by Delhi Transport Stack, with data from DTC and DIMTS. [Delhi data notes](DELHI_CURRENT_DATA.md)

### 03. Why use Python?
It has good libraries for data, HTTP and testing, and it keeps the example readable.

### 04. Why use dataclasses?
They keep internal records explicit. A stop-time object has named fields for stop, order, arrival, departure and pickup.

### 05. Why use tuples in the index?
A sorted tuple holds the cached departure entries in a fixed order. The service treats published records as read-only.

### 06. What does a Python dictionary buy you here?
It lets the timetable find the relevant route-stop-service lists directly by key.

### 07. Why does `csv.DictReader` fit the loader?
It yields one record at a time keyed by headers. We can validate fields and preserve IDs as text.

### 08. How does a context manager help?
It closes input files and the ZIP archive when processing ends, including after an error.

### 09. How does the analyzer measure segment variation?
It groups adjacent stop-time records by route, origin and destination, then measures the spread of their scheduled durations.

### 10. Why sort departures at startup?
The API can reuse the ordered departures for repeated queries. Binary search jumps to the first departure at or after the requested time.

### 11. How does TransitIQ compute a headway?
It subtracts adjacent departure times and uses eligible intervals to calculate their mean, variance and standard deviation.

### 12. What’s the risk of using automatic data type inference?
It can drop leading zeros from identifiers or turn IDs into missing values, which changes the relationship between tables.

### 13. How are trips, routes and stops connected?
Each trip has a route ID. Each stop-time row points to the trip and the stop. The service ID determines when the trip runs.

### 14. Why do stop sequences matter?
They tell us the order of stops. Comparing adjacent sequences lets us flag time that moves backward within a trip.

### 15. How do you handle invalid stop times?
Skip and count malformed or untimed rows. If the remaining trip times move backward, discard that trip and count the issue.

### 16. What does `25:15:00` mean?
It means 25 hours and 15 minutes after the service-day origin. For Delhi, that is 01:15 on the next civil day.

### 17. How do calendar exceptions work?
An addition turns a service on for one date. A removal turns it off. An explicit exception takes priority over the weekly pattern.

### 18. How do you deal with a removed day and a previous day’s late bus?
Evaluate each trip on its own service date. The previous day’s active trip can still depart after midnight.

### 19. How does daylight saving affect lookup?
The GTFS offset uses local noon minus 12 elapsed hours. For a user time that occurs twice or is skipped, the app returns 422 to request an unambiguous time.

### 20. Does TransitIQ interpolate missing times?
The current loader skips those records and reports them. Interpolation would need explicit, reviewed rules.

### 21. What is a headway?
The amount of time between consecutive departures for a route at a particular stop.

### 22. How are frequency and headway related?
For eligible gaps, the rate in buses per hour is 60 divided by the mean gap in minutes. The hourly chart instead shows the actual count.

### 23. What does standard deviation tell you?
It describes how spread out the gaps are, in minutes, around their mean.

### 24. Why use population variance?
The metric describes the eligible gaps in a fully enumerated schedule profile. It does not estimate an unknown larger population from sampled observations.

### 25. What is coefficient of variation?
Standard deviation divided by mean. It lets you compare the relative unevenness of schedules with different typical gaps.

### 26. Why does uneven spacing make the typical wait longer?
A random arrival is more likely to land in a long gap than a short gap. Long gaps therefore contribute more to the average remaining wait.

### 27. How would you derive the waiting-time formula?
Weight the average wait inside each interval, H/2, by the interval’s share of service time. That yields E[H²]/(2 × E[H]), which expands to the implemented expression.

### 28. What assumptions does typical wait make?
It assumes arrivals spread uniformly over the eligible service intervals and uses the published timetable. Planning around a posted schedule or encountering a disruption changes the experience.

### 29. Why have both scheduled and typical wait?
Scheduled wait is specific to the selected clock time. Typical wait summarizes a random arrival within the daypart’s eligible service.

### 30. Can a scheduled wait be zero?
Yes, if the input matches a scheduled departure. An unavailable departure gives a null wait.

### 31. What counts as a service break?
An observed timetable gap exceeding two hours within the adjacent-date window. It’s overnight if its endpoints are on different civil dates.

### 32. Why exclude breaks and simultaneous departures from headway math?
Breaks represent long suspensions in this project. Two buses at one instant give no interval for random passenger arrivals.

### 33. What is the binary search complexity?
O(log D) to locate the first matching instant among D dated departures, plus O(K) to return K results.

### 34. How would you show the lookup optimization is correct?
Run both implementations on the same route-stop workload and assert their output records match before and during timing.

### 35. Why use LRU caches?
They keep recently used dates, routes and stops fast, and cap memory used by cached timelines and profiles.

### 36. What happens if two requests miss the same cache key together?
They can both compute the same pure result. The cache stays coherent, and subsequent requests can reuse the stored value.

### 37. How does FastAPI make Swagger possible?
It generates OpenAPI from the route declarations, parameter schemas and response models. Swagger UI reads that description.

### 38. What does Pydantic contribute?
It checks values against model fields and helps ensure callers receive the shape and types described by the API.

### 39. Why use GET for these operations?
They read timetable or analysis data. They do not change the selected feed.

### 40. When do you return 404, 422 or 503?
404 for a route, stop or pair that does not exist, 422 for invalid request values, and 503 for an unavailable feed.

### 41. What would you return if no buses run on a valid date?
HTTP 200 with an empty array and null waits, plus a schedule status that explains the result.

### 42. How does the dashboard use the backend?
It fetches JSON from the same origin and renders fields. The service owns calendar, wait and peak-hour logic.

### 43. How do you prevent stale UI results?
Changing a relevant selection aborts the pending fetch and clears the old display before showing new results.

### 44. How do you test math?
Use numbers we can calculate by hand, such as gaps of 10, 10 and 20 minutes with an expected wait of 7.5 minutes.

### 45. Why use synthetic and real feeds?
Small fixtures isolate edge cases. The Delhi slice verifies expected outputs through the full pipeline.

### 46. What does 99% coverage mean in this run?
Coverage.py ran with branch tracking and rounded the combined coverage of `app/` to 99%. Browser behavior was checked separately in Chromium.

### 47. How did you test the dashboard?
Chromium drove the actual route, stop, date and time controls and verified results, mobile layout, empty data and an intercepted API error.

### 48. What makes a reproducible dependency run?
Pin package versions, start from an empty isolated environment, install from the locks, then run `pip check` and the tests.

### 49. What does the Docker health check do?
It calls `/health` from inside the container. A loaded timetable returns success, while a failed load returns HTTP 503.

### 50. Why use Git commits for milestones?
Separate commits for the service, tooling and documentation keep each change reviewable.

### 51. What does CI verify?
The workflow installs the locked dependencies, checks requirements, runs the tests with coverage and analyzes the bundled dataset on Windows and Linux.

### 52. How would you scale to a large city?
Measure feed size, startup memory and request patterns first. Then consider precomputed indexes, persisted schedules and feed versioning.

### 53. What happens with more Uvicorn workers?
Each process loads its own index and caches, so memory rises. Measure that cost before adding workers.

### 54. Why did the Delhi feed show zero segment variance?
Each modeled segment repeats the same planned travel duration across trips. Precision to the second describes the timetable’s format.

### 55. How would you calculate genuine prediction error?
Match predictions with observed stop arrivals and measure errors on held-out time periods. MAE is one possible average absolute error metric.

### 56. When would a Kalman filter make sense?
With timestamped observations such as vehicle positions or known delays that update a state estimate over time.

### 57. What would LightGBM need?
Observed arrival labels and suitable features such as recent delay, route history and traffic context, with chronological evaluation against a timetable baseline.

### 58. What would a realtime feed change?
It could add cancellations, trip updates and vehicle locations. The API could declare the freshness and source of those estimates alongside the static schedule.

### 59. What finding would you lead with in a system design interview?
TransitIQ builds the validated index at startup and shares it across requests. The benchmark reports feed preparation, warm lookup and full HTTP request latency.

### 60. How do you explain your role accurately?
“I built TransitIQ’s calendar-aware FastAPI service and dashboard.” Then explain a design decision or a test you can demonstrate.

## 10. Presentation scripts

### 30 seconds

“I built TransitIQ to explore bus timetables. Choose a stop and date in the dashboard to see the next scheduled bus and a typical wait based on the spacing between buses.”

### One minute

“TransitIQ answers two questions. When is the next scheduled bus, and what would a random arrival typically wait in this part of the day? The app reads GTFS files, validates the relationships, applies service dates and puts departures in sorted lists. FastAPI provides the data to a same-origin dashboard. Overnight trips keep their original service date, and a detected break suppresses typical wait.”

### Two minutes

“Uvicorn starts FastAPI, and the lifespan loads and validates one GTFS feed. The index groups departures by route, boarding stop and service. Given a date, the service evaluates normal calendars and exceptions, maps extended-hour times into the requested civil date, and caches the resulting timeline. Binary search finds a scheduled departure at or after the rider’s query. For random wait, we calculate the mean gap and add a variance penalty because a random passenger lands in longer gaps more often. In the official Delhi feed, 159UP at Inder Puri JJ Colony on November 30, 2026 at 08:00 gives an 08:04 departure, a four-minute scheduled wait and a typical morning wait of about 2.78 minutes.”

### Five-minute live demonstration

Set up the official feed for the five-minute walkthrough. [Demo setup](DEMO_SCRIPT.md)

1. **0:00–0:40.** Show the current timetable badge, Delhi Transport Stack credit and calendar end date.
2. **0:40–1:35.** Select 159UP, Inder Puri JJ Colony, November 30, 2026 at 08:00. Read the scheduled departure and explain the two waits.
3. **1:35–2:25.** Compare the morning and midday headways. Explain why CV and the hourly counts measure different things.
4. **2:25–3:10.** Check 03:00 for the service break and then choose a date outside coverage. Show how the waits change.
5. **3:10–4:00.** Open Swagger or call `/eta` in PowerShell. Show the estimate type and the validated response.
6. **4:00–5:00.** Trace `bisect_left` in the service and show the 7.5-minute math test. Explain how you verified the result.

### Code walkthrough

Open `app/main.py` for lifespan, `app/services/gtfs.py` for joins and validation, and `app/services/timetable.py` for calendar, index and lookup. Open `app/services/headways.py` and explain the mean, variance and expected wait. Finish with the synthetic calendar test and the live Delhi example. See the [timed demo script](DEMO_SCRIPT.md).

## 11. Resume and LinkedIn draft

- Built 9 FastAPI endpoints and a responsive dashboard verified on the official Delhi feed with 80,357 trips and 2,737,136 stop times
- Indexed calendar-aware departures by route, stop and service for binary-search lookup
- Validated GTFS import, API responses and overnight calendar rules through 48 pytest tests with 99% combined application coverage and Chromium dashboard checks

**LinkedIn project description.** TransitIQ is my transit analytics portfolio project. It provides a FastAPI service and an interactive dashboard for scheduled departures, waiting time, hourly service and timetable regularity. It uses the official citywide Delhi timetable and includes a documented walkthrough, regression tests and latency benchmarks.

## 12. Future improvements

- **Vehicle tracking.** Collect timestamped GPS data and map-match positions to trips. Track how old the last observation is.
- **GTFS Realtime.** Read trip updates, vehicle positions and alerts. Reconcile identifiers with the active static feed and handle missing or stale messages.
- **Traffic-aware predictions.** Collect observed stop arrivals and traffic context. Start with a timetable baseline and score later predictions on held-out dates.
- **Machine learning.** Once suitable data exists, compare simple delay propagation, Kalman filtering and a tabular model such as LightGBM. Report reproducible error statistics and how often predictions are available.
- **More cities and agencies.** Add import fixtures for timezones, feed calendars, licensing and identifiers across agencies. Use a feed ID when local IDs could collide.
- **Persistence.** Consider PostgreSQL for versioned catalogs and precomputed schedules, or local Parquet for batch analysis. Plan atomic swaps when new feeds load.
- **Cloud deployment.** Build and run the Docker image on a supported machine. Measure memory and responsiveness. Add health checks, structured-log collection and release rollback.
- **Passenger traffic at scale.** Load-test peak demand, measure cache hit rates and p95 latency, then choose worker counts or shared storage based on the results.

Before your interview, run the tests, rehearse the live demo and explain the 10-10-20 minute waiting-time example without looking. Read [quick revision](QUICK_REVISION.md) right before the call.
