# Verification and measured results

The November 30, 2026 verification used Windows, PowerShell, Python 3.14.6 and Chromium.

## Automated and live checks

| Check | Recorded result |
| --- | --- |
| Full pytest suite | 48 passed |
| Application coverage with branch tracking | 99% combined, as printed by coverage.py |
| Live Uvicorn | All nine endpoints passed against both feeds. Checks included empty data, 404 and 422 cases |
| Browser | Desktop and 390px mobile passed against both feeds. Checks covered publisher credit, route and stop changes, date and time, charts, empty state and a simulated API error |
| Reproducibility | Installed the runtime and development locks into a fresh Windows virtual environment. `pip check` reported no broken requirements |
| Docker | Docker CLI was unavailable on this host, so build and container startup remain unverified |
| GitHub Actions | Windows and Linux workflow is configured. No remote run was triggered |

The suite covers directory and ZIP parsing, timezone inference, calendar exceptions, after-midnight departures, disabled pickups, missing datasets, headway math, the API contract and dashboard asset serving. Running `.\test.ps1` produces local HTML coverage at `reports/htmlcov/index.html`. [Full test results](../reports/test-results.txt) · [API checks](../reports/api-smoke.txt) · [Browser checks](../reports/browser-smoke.txt)

## Official citywide timetable analysis

All 2,737,136 stop-time records loaded with zero application validation flags. The archive contains 2,574 routes, 6,862 stops and 80,357 trips, with service from January 1, 2025 through January 1, 2040. The publisher and archive checksum are documented in the [Delhi feed notes](DELHI_CURRENT_DATA.md).

Route 159UP recorded 303 scheduled departures at Inder Puri (JJ Colony) on November 30, 2026. At 08:00, it shows 08:04, 08:05 and 08:10. The scheduled wait is 4 minutes. Across the route, the analyzer found 29 directional segments with 6,924 observations and a maximum scheduled standard deviation of 0.0 seconds. [Citywide inventory and 159UP analysis](../reports/dataset-analysis-current.txt)

| Daypart | Mean gap min | SD min | CV | Typical wait min |
| --- | ---: | ---: | ---: | ---: |
| Morning peak | 3.81 | 2.59 | 0.680 | 2.78 |
| Midday | 3.43 | 2.23 | 0.650 | 2.44 |
| Evening peak | 3.89 | 2.76 | 0.712 | 2.93 |
| Off hours | 4.36 | 3.32 | 0.760 | 3.44 |

## Historical offline sample

The five bundled GTFS tables contain 2 directions, 316 trips, 57 stops and 9,006 stop-time rows with no flagged records. Calendar coverage is January 1, 2022 through January 1, 2024. The analyzer groups by route, from-stop and to-stop. It found 8,690 observations across 55 directional segment keys, with segment durations from 0.57 to 5.38 minutes and a pooled mean of 2.10 minutes. Maximum per-segment population standard deviation was 0.0 seconds. All 9,006 rows had scheduled arrival equal to departure.

On June 1, 2023 at their first boarding stops, both directions had 158 departures. The analytics reports both 454-minute overnight intervals that touch the selected date when their endpoints are available.

| Direction | Daypart | Mean gap min | SD min | CV | Typical wait min |
| --- | --- | ---: | ---: | ---: | ---: |
| 159UP | Morning peak | 5.43 | 2.78 | 0.512 | 3.43 |
| 159UP | Midday | 6.93 | 4.37 | 0.630 | 4.84 |
| 159UP | Evening peak | 6.27 | 3.82 | 0.609 | 4.30 |
| 159UP | Off hours | 6.48 | 3.33 | 0.514 | 4.10 |
| 159DOWN | Morning peak | 5.61 | 2.75 | 0.490 | 3.48 |
| 159DOWN | Midday | 6.77 | 4.08 | 0.603 | 4.61 |
| 159DOWN | Evening peak | 5.80 | 3.22 | 0.555 | 3.79 |
| 159DOWN | Off hours | 6.83 | 3.81 | 0.557 | 4.47 |

The repeatable segment durations are a property of the planned schedule. Measuring actual delays or prediction accuracy requires observed arrivals. [Historical inventory, breaks and sample checksums](../reports/dataset-analysis.txt)

## Performance

The citywide benchmark uses route 1616, stop 1432 and November 30, 2026. One feed preparation took **38.93 seconds**. Warm lookup uses 200 varied times on the same indexed timeline. Each live endpoint has 200 sequential measurements over a persistent loopback connection after warm-up. [Raw benchmark](../reports/performance.txt)

| Operation | Median ms | p95 ms |
| --- | ---: | ---: |
| Warm indexed lookup | 0.0160 | 0.0331 |
| Live `GET /departures` | 2.9571 | 3.8627 |
| Live `GET /eta` | 2.9633 | 4.0345 |
| Live `GET /analytics` | 2.8694 | 4.0091 |

```powershell
.\start.ps1
.\.venv\Scripts\python.exe -m scripts.analyze_dataset --feed data/delhi-current/delhi-buses.zip --date 2026-11-30 --route 1616 --stop 1432
.\.venv\Scripts\python.exe -m scripts.verify_api
.\.venv\Scripts\python.exe -m scripts.benchmark --samples 200
```
