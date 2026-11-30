# Official Delhi bus timetable

The citywide timetable is provided by **Delhi Transport Stack**, with data from Delhi Transport Corporation (DTC) and Delhi Integrated Multi-Modal Transit System Ltd. (DIMTS). The installed ZIP came directly from Delhi Transport Stack and matched the SHA-256 checksum of the latest Mobility Database archive. [Delhi Transport Stack catalog](https://delhi.transportstack.in/data-services) · [Publisher download](https://dts-backend.transportstack.in/api/dataset/otd/download-file?agency=delhi-buses&category=static_gtfs&filename=delhi_buses_static_gtfs_v1.zip) · [Mobility Database listing](https://mobilitydatabase.org/feeds/gtfs/mdb-3666)

| Field | Verified value |
| --- | --- |
| Archive snapshot | November 23, 2026 at 16:54 UTC |
| Local download and verification | November 30, 2026 |
| Feed version | v32 for both agencies in `feed_info.txt` |
| Published service dates | January 1, 2025 through January 1, 2040, inclusive |
| Active service | Service ID `1` runs daily. The ZIP includes no date exceptions |
| Raw inventory | 2,574 routes, 6,862 stops, 80,357 trips |
| Archive size | 30,058,932 bytes |
| SHA-256 | `8eb05d9c21e7a6b42d7b49de45cb095b70ddee5b8f7716859330c9784c322f05` |

The ZIP passed its internal CRC checks. MobilityData reported zero GTFS specification errors and 111,359 warnings, most related to repeated coordinates in route shapes. The published calendar is for planned service. Bus positions, cancellations and real-time delays require additional data. [Pinned ZIP archive](https://files.mobilitydatabase.org/mdb-3666/mdb-3666-202611231654/mdb-3666-202611231654.zip) · [MobilityData validation](https://files.mobilitydatabase.org/mdb-3666/mdb-3666-202611231654/report_8.0.1.html)

## Local use

The archive is stored at `data/delhi-current/delhi-buses.zip`. Its publisher license is beside it as `publisher-license.pdf`. The feed has its own license and attribution requirements. The ZIP and PDF are kept local and Git-ignored. [Publisher license](https://dts-backend.transportstack.in/api/document/download/5/02fde801-a396-4463-a7ba-3dab62638f68)

On a clean checkout, download the pinned ZIP to that path to enable the citywide feed. To choose a different feed explicitly, set `TRANSITIQ_FEED` before startup. Local runs, including Docker, use `data/cluster` when no feed is installed or configured.

## Render deployment

With Render’s default environment and no `TRANSITIQ_FEED` override, TransitIQ downloads v32 from Delhi Transport Stack and verifies its pinned size and SHA-256. The pinned Mobility Database archive serves as a fallback. Render Docker builds prefetch the official ZIP, and Python services can prefetch it with `python -m app.services.hosted_feed` in the build command after dependency installation. The app can also download the feed at startup. The dashboard opens to the current date and time in Delhi and displays the publisher credit. [Render environment variables](https://render.com/docs/environment-variables)

## Verified in TransitIQ

The service indexed all 2,737,136 stop-time rows in 39 seconds on the Windows verification host. `/dataset/info` reported the feed as current. At Inder Puri (JJ Colony) on November 30, 2026 at 08:00, route 159UP returned scheduled departures at 08:04, 08:05 and 08:10, with 303 departures over the full day at that stop. Chromium verified the current feed on desktop and mobile, including the 08:04 departure and publisher attribution on desktop. All 48 regression tests passed.

## Historical offline sample

`data/cluster` was regenerated from Mobility Database’s archived Delhi Transport Corporation feed, dataset `mdb-1262-202506170152`. Delhi’s Department of Transport and IIIT-Delhi publish the timetable through Open Transit Data. The downloaded ZIP has SHA-256 `f5a8e196847c3c02da40578a05fcb764157e105f4f39ae628912673588ddcbe0`. [Mobility Database listing](https://mobilitydatabase.org/feeds/gtfs/mdb-1262) · [Archived ZIP](https://files.mobilitydatabase.org/mdb-1262/mdb-1262-202506170152/mdb-1262-202506170152.zip) · [Open Transit Data documentation](https://otd.delhi.gov.in/documentation/) · [Publisher terms](https://otd.delhi.gov.in/terms/)

The sample uses route IDs `5064` and `5530` (159UP and 159DOWN), their trips and stop times, and the stops referenced by those records. It keeps the archived calendar, which runs from January 1, 2022 through January 1, 2024. Run `python -m scripts.analyze_dataset` to verify the bundled inventory and table checksums.
