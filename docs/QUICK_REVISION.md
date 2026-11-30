# TransitIQ quick revision

1. **What it does.** A FastAPI-backed dashboard finds dated bus departures and estimates waiting time from fixed GTFS schedules.
2. **Three building blocks.** Parse and validate strings and relationships, index departures by route-stop-service, then search the civil-day timeline and analyze headways.
3. **Demo.** Route 1616 (159UP), stop 1432 (Inder Puri JJ Colony), November 30, 2026 at 08:00. Bus at 08:04, scheduled wait 4 minutes, typical morning wait about 2.78 minutes.
4. **Why variance matters.** Random passengers have more exposure to long gaps. Expected wait is half the mean headway plus variance divided by twice the mean. Gaps of 10, 10 and 20 minutes produce 7.5 minutes.
5. **Calendar trap.** Monday `25:15:00` means Tuesday 01:15 while retaining Monday’s service date. Evaluate exceptions against that service date.
6. **Unavailable data.** Valid no-service results are HTTP 200 with empty departures and null waits. A real departure exactly at the request time gives zero scheduled wait. Unknown route/stop gives 404 and a missing dataset gives 503.
7. **Performance.** Reuse once-per-process parsing and bounded caches. A warm timeline finds the first matching entry with binary search, then slices the requested count.
8. **Evidence.** The official Delhi feed v32 has 2,574 routes, 6,862 stops, 80,357 trips and 2,737,136 stop times. [Test and latency measurements](TEST_REPORT.md)
9. **Limits.** The official timetable describes planned service. Realized delay and prediction scoring require observed operations.
