# Working flow

![Data-flow diagram from dated browser input through validation, service calendar resolution, lookup, statistics and JSON rendering.](diagrams/data-flow.png)

## On startup

1. `create_app()` registers the dashboard, assets, endpoints, and error handlers.
2. FastAPI enters its lifespan. `Settings.from_env()` first checks for an environment override, then the installed [citywide Delhi ZIP](DELHI_CURRENT_DATA.md), then the bundled `data/cluster` sample.
3. `load_feed()` reads tables from the directory or ZIP and retains valid IDs, trips and stop times. A calendar rule or an addition must supply coverage for usable boarding service.
4. `Timetable(feed)` indexes regularly boardable stops by route and service, sorts their departure seconds and initializes two bounded caches.
5. `GET /health` reports readiness. A bad or missing feed produces HTTP 503 on data endpoints, and the startup log records the cause.

## On a dashboard request

1. The browser loads dataset details and routes, then calls `/stops?route_id=...` to populate the boarding stops. The default date is the last calendar date for a historical feed, the first for a future feed, or today in the feed timezone.
2. The browser submits route, stop, date and local time to `/eta`. It sends route, stop and date to `/analytics` in parallel.
3. FastAPI validates the parameters and the service verifies the route-stop pair. It resolves local wall time in the feed timezone.
4. On a timeline cache miss, the service evaluates calendar rules and date exceptions, adds extended-hour offsets to the right GTFS service days, and keeps only departures inside the selected civil date.
5. A binary search finds the first departure on or after the requested time. The query computes the scheduled wait from it and checks adjacent departures to decide whether typical wait applies.
6. Analytics walks the dated departures, builds hourly totals and daypart profiles, and reports long gaps that overlap the date. The dashboard replaces the metrics, chart and tables with the validated JSON results. Date and stop changes clear stale results.

## Try it with the official Delhi feed

With the official Delhi feed v32, select **159UP**, **Inder Puri (JJ Colony)**, **November 30, 2026**, and **08:00**. The first three scheduled buses are **08:04**, **08:05**, and **08:10**. The scheduled wait is **4 minutes**, and the typical morning wait is **2.78 minutes** before rounding for display. At **03:00**, the first scheduled bus is at **04:20** and typical wait is unavailable during the service break. [Demo script](DEMO_SCRIPT.md)
