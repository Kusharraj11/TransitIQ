# TransitIQ · Intelligent Bus ETA & Waiting Time Estimator

**Built and maintained by Kushar Raj Kashyap**

TransitIQ explores published bus timetables. Choose a route, boarding stop, date and time to see the next scheduled buses, how long until the first one, and how regularly the timetable spaces departures. TransitIQ uses the official Delhi Transport Stack feed when installed, with an independently sourced historical sample available for offline tests. [Dataset downloads and provenance](docs/DELHI_CURRENT_DATA.md)
[Open the live TransitIQ dashboard](https://transitiq-j8o0.onrender.com)

TransitIQ explores published bus timetables. Choose a route, boarding stop, date and time to see the next scheduled buses, how long until the first one, and how regularly the timetable spaces departures. TransitIQ uses the official Delhi Transport Stack feed when installed, with an independently sourced historical sample available for offline tests. [Dataset downloads and provenance](docs/DELHI_CURRENT_DATA.md)

![TransitIQ using the official Delhi feed for route 159UP, with an 08:04 departure and a four-minute scheduled wait](docs/screenshots/dashboard.png)

[Mobile dashboard screenshot](docs/screenshots/dashboard-mobile.png)

## What I built

- A calendar-aware timetable engine that handles service exceptions and trips that continue past midnight.
- A FastAPI service and responsive dashboard for scheduled departures, waiting times, and stop-level service patterns.
- Regression tests, benchmarks, and setup and deployment tooling for the bundled sample and the citywide Delhi feed.

## Run it on Windows

Install Python 3.14, place the official ZIP in the local data folder, and open PowerShell in this folder. [Feed installation](docs/DELHI_CURRENT_DATA.md#local-use)

```powershell
.\setup.ps1
.\start.ps1
```

- [Dashboard](http://127.0.0.1:8000/dashboard) and [Swagger API docs](http://127.0.0.1:8000/docs)
- [Readiness](http://127.0.0.1:8000/health) and [dataset metadata](http://127.0.0.1:8000/dataset/info)
- To reproduce the screenshot with v32, select **159UP → Inder Puri (JJ Colony) → 2026-11-30 → 08:00**. The first scheduled bus is 08:04, the scheduled wait is 4 minutes, and the typical morning wait is about 2.78 minutes.

Use `.\test.ps1` for pytest and HTML coverage and `.\stop.ps1` to stop the background service. Use `.\start.ps1 -Foreground` for console logs or `.\start.ps1 -Port 8001` if 8000 is occupied. Background logs are in `.run/uvicorn.log`.

For manual startup on another platform, create a Python 3.14 virtual environment, install `requirements.txt` with that environment's pip, then run `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log`. Install `requirements-dev.txt` to run tests, analyze the dataset, benchmark the app, or regenerate the PDF. Docker can start the same single-port app with `docker compose up --build`. The image includes a readiness probe. Docker was unavailable on the verification host.

### Use another feed

Before starting the service, set `TRANSITIQ_FEED` to a directory or ZIP. The timezone comes from `agency.txt` when available and defaults to `Asia/Kolkata`. Set `TRANSITIQ_TIMEZONE` to override it. The settings are regular process environment variables. [.env.example](.env.example) lists them.

```powershell
$env:TRANSITIQ_FEED = 'D:\feeds\schedule.zip'
.\start.ps1
```

The engine uses fixed boarding departures and supports weekly calendars, added and removed dates, and times past 24:00. Without a local citywide archive or an explicit override, startup uses the bundled sample with no download. The dashboard and JSON API have no CDN dependency. Swagger UI uses FastAPI’s default CDN assets.

## Current Delhi feed

| Measurement | Result |
| --- | --- |
| Publisher | Delhi Transport Stack, with data from DTC and DIMTS |
| Feed | v32, archived November 23, 2026 |
| Service calendar | January 1, 2025 through January 1, 2040 |
| Inventory | 2,574 routes, 6,862 stops, 80,357 trips, 2,737,136 stop times |
| Tests | 48 passed, 99% combined coverage with branch tracking |

The test report includes the local latency benchmark and cold-start measurements. TransitIQ reports planned service. Bus delays, live vehicle positions, prediction accuracy and training data are outside the available feed. Other limitations include an in-memory index per process, coverage bounded by the feed calendar, and no support for frequency-generated departures, interpolation of missing stop times, on-demand service or journeys requiring transfers. [Test report](docs/TEST_REPORT.md)

## Project layout

```text
app/                 API, configuration, schemas, GTFS loader, timetable and statistics
dashboard/           Same-origin HTML, CSS and JavaScript
data/delhi-current/  Local official feed and publisher license
data/cluster/        Historical Delhi sample for offline tests
scripts/             Dataset analysis, benchmark, API/browser checks and PDF renderer
tests/               TransitIQ feed, service and API tests
docs/                Guides, diagrams and screenshots
reports/             Dataset analysis, benchmark and verification output
Dockerfile           Container definition and readiness check
docker-compose.yml   Loopback port mapping
setup.ps1 ...        Windows setup, start, test and stop scripts
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md), [working flow](docs/WORKING_FLOW.md), [algorithms](docs/ALGORITHMS.md), [API reference](docs/API_REFERENCE.md)
- [Test and performance report](docs/TEST_REPORT.md)
- [Interview guide](docs/INTERVIEW_GUIDE.md), [PDF edition](docs/TransitIQ_Interview_Guide.pdf), [quick revision](docs/QUICK_REVISION.md), [five-minute demo](docs/DEMO_SCRIPT.md)

## License and data sources

TransitIQ code is MIT licensed. The Delhi timetable data has its own source attribution and terms. [TransitIQ license](LICENSE) · [Delhi data sources](docs/DELHI_CURRENT_DATA.md)
