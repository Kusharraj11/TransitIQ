# Algorithms and interpretation

## Time-based lookup

GTFS records elapsed time in a service day. `25:15:00` is `25 x 3600 + 15 x 60 = 90,900` seconds. Added to the origin of a Delhi Monday, that becomes Tuesday at 01:15 while keeping Monday as the trip’s service date. The calendar is evaluated for Monday. In a daylight-saving timezone, the service-day origin is local noon minus 12 elapsed hours. The API rejects ambiguous or nonexistent wall-clock query times.

The service finds an entry point with `bisect_left` in the sorted array of absolute departure instants. A query at 08:00 against 07:59, 08:02, 08:06 and 08:10 returns the last three in order. The scheduled wait is 08:02 minus 08:00, or 2 minutes. At 08:02 exactly the scheduled wait is 0. When there is no departure left on the selected civil date, the scheduled wait is `null`.

## Headways and typical wait

A headway is the elapsed time between consecutive departures at the same route and boarding stop. For departures at 08:00, 08:10, 08:20 and 08:40 the headways are 10, 10 and 20 minutes.

- Mean, E[H], is (10 + 10 + 20) / 3 = 13.33 minutes.
- Population variance, Var(H), is the average squared deviation from the mean, 22.22 min².
- Standard deviation is the square root of the variance, 4.71 minutes.
- Coefficient of variation, CV, is the standard deviation divided by the mean, about 0.354.
- Frequency during eligible intervals is 60 / 13.33, or about 4.50 departures per hour.

**E[W] = E[H]/2 + Var(H)/(2 × E[H]).**

A passenger arriving uniformly over service time has probability proportional to each interval's length of landing in it. Their average remaining wait conditional on landing in a gap of length H is H/2. The weighted average of 5, 5 and 10 minutes is (10 × 5 + 10 × 5 + 20 × 10) / 40 = 7.5 minutes. If all gaps were 13.33 minutes the expected wait would be about 6.67 minutes. Irregularity adds about 0.83 minutes because a random arrival is exposed to longer gaps for more of the clock time.

This is a descriptive estimate for random arrivals during modeled service. Riders who consult published times or face missed buses and disruptions can have a different actual wait. The calculation assigns equal weight to each gap when calculating population statistics, and the formula accounts for the extra time spent inside long gaps.

## Buckets and breaks

Dayparts use local clock hours. Morning peak is 07:00–10:59, midday is 11:00–15:59, evening peak is 16:00–19:59, and all other hours count as off hours. The hour chart counts departures, whereas buses per hour in the daypart table is a rate derived from the average eligible interval.

Use positive intervals no longer than two hours, with both departures in the same daypart and on the selected local date. Simultaneous buses still count as departures. They create no positive interval. Gaps that cross dayparts stay out of the profiles. A gap strictly over two hours counts as a service break if it overlaps the date and has both bounding departures in the available timeline for that date and its neighboring dates. The analytics endpoint marks a break as overnight if its endpoint dates differ. Longer holidays can leave no bounding departure in that window, in which case there is no detected break.

The typical-wait field is `null` if a query lacks the next departure for its civil date, lacks evidence of an active interval, falls in a service break, or has no usable daypart profile. A scheduled wait can still be returned during a break when the next bus is on the selected date.

## Complexity

- Loading parses `N` stop-time rows in linear time and groups them by trip. Sorting by sequence is at most `O(N log N)` overall. The in-memory index occupies `O(N)` and sorts each route-stop-service list at startup.
- A cold day timeline examines a bounded number of service dates. For `S` relevant services with at most `M` entries each, it binary-searches each sorted list and merges the `D` matching departures in `O(S log M + D log D)` time, with date-window size a constant.
- A warm timeline uses `O(log D + K)` time for a departure lookup returning `K` records. Computing ETA may use the profile cache and up to two neighboring timelines. A cold profile takes `O(D)` time and space.
- Catalog substring search scans the candidate routes or stops. Route-filtered stops reuse precomputed boarding-stop order.
