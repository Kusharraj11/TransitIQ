# TransitIQ architecture

TransitIQ is a single Python web service. Uvicorn runs FastAPI, which serves the dashboard and JSON routes from the same origin. The browser renders the data returned by the API. A timetable service shared by all requests owns calendar filtering, lookup, and statistics.

![Architecture diagram. The browser and FastAPI exchange HTTP requests, with the timetable fed by the parser and indexed in memory.](diagrams/architecture.png)

| Layer | Source | Responsibility |
| --- | --- | --- |
| Browser | `dashboard/index.html`, `dashboard/dashboard.css`, `dashboard/dashboard.js` | Accessible inputs, same-origin fetches, chart, tables and status messages |
| HTTP | `app/main.py`, `app/api/routes.py` | Load the feed during lifespan, route requests, validate parameters and translate errors |
| Contracts | `app/models/schemas.py` | Publish OpenAPI and response models with explicit nulls and estimate type |
| Processing | `app/services/gtfs.py` | Read ZIP or folder, join IDs, validate schedules and resolve the agency timezone |
| Query engine | `app/services/timetable.py` | Build the index, calculate civil-day timelines, search and summarize service |
| Statistics | `app/services/headways.py` | Bucket local hours and compute schedule interval metrics |
| Configuration | `app/core/config.py` | Read the input path and optional timezone override from the process environment |
| Evaluation | `scripts/analyze_dataset.py`, `scripts/benchmark.py` | Measure the timetable data, indexed lookup and live API |

## Lifetime and ownership

Each process creates one `Timetable` inside the FastAPI lifespan. The per-process index stores sorted `(service_seconds, trip_id)` pairs under route, stop and service IDs. A 256-entry least-recently-used cache stores civil-day timelines and a separate 128-entry cache stores analytics profiles. These caches are bounded and synchronized for concurrent access. Concurrent cache misses can compute the same pure value twice. Feed changes take effect on restart.

The published timetable is read-only during serving. The service uses synchronous FastAPI handlers for short in-memory operations. A failed startup load leaves the dashboard available and readiness at HTTP 503. Logs record a JSON event for the dataset load and each HTTP request, including elapsed milliseconds.

## Deployment

The PowerShell scripts bind to local loopback. Docker exposes port 8000 inside the container, and Compose publishes it to local loopback. The container runs as an unprivileged numeric user and probes `/health`. The same-origin design allows dashboard access through one port.

For multi-worker deployment, budget memory for one full index per worker. For bigger feeds, measure import memory first, then consider preprocessing or persisted indexes. Add versioned feed swaps before implementing hot reload.

See the [working flow](WORKING_FLOW.md), [API reference](API_REFERENCE.md) and [GTFS Schedule Reference](https://gtfs.org/documentation/schedule/reference/).
