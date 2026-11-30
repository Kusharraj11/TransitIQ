"""Statistics for fixed-schedule gaps, in minutes unless stated otherwise."""

from math import sqrt
from statistics import pvariance

BUCKETS = ("morning-peak", "midday", "evening-peak", "off")
BREAK_SECONDS = 2 * 60 * 60


def daypart(hour: int) -> str:
    if 7 <= hour < 11:
        return "morning-peak"
    if 11 <= hour < 16:
        return "midday"
    if 16 <= hour < 20:
        return "evening-peak"
    return "off"


def summarize(gaps_seconds: list[int]) -> dict:
    """Summarize eligible positive gaps. Simultaneous buses create no interval."""
    if not gaps_seconds:
        return dict(
            intervals=0, mean_headway_min=None, variance_min2=None, std_headway_min=None,
            cv=None, departures_per_hour=None, expected_wait_min=None,
        )
    mean = sum(gaps_seconds) / len(gaps_seconds)
    variance = pvariance(gaps_seconds)
    return dict(
        intervals=len(gaps_seconds),
        mean_headway_min=mean / 60,
        variance_min2=variance / 3600,
        std_headway_min=sqrt(variance) / 60,
        cv=sqrt(variance) / mean,
        departures_per_hour=3600 / mean,
        expected_wait_min=(mean / 2 + variance / (2 * mean)) / 60,
    )
