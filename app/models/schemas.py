"""Public response contracts for the TransitIQ API."""

from datetime import date as CalendarDate
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Daypart = Literal["morning-peak", "midday", "evening-peak", "off"]


class Health(BaseModel):
    status: Literal["ready"] = "ready"
    estimate_type: Literal["static_timetable"] = "static_timetable"


class ErrorDetail(BaseModel):
    detail: str


class RouteOut(BaseModel):
    route_id: str
    name: str
    short_name: str
    long_name: str


class StopOut(BaseModel):
    stop_id: str
    name: str


class DatasetInfo(BaseModel):
    source: str
    timezone: str
    today: CalendarDate
    service_start: CalendarDate
    service_end: CalendarDate
    status: Literal["current", "historical", "upcoming"]
    routes: int
    stops: int
    trips: int
    input_stop_times: int
    usable_stop_times: int
    issues: dict[str, int]
    estimate_type: Literal["static_timetable"] = "static_timetable"


class DepartureOut(BaseModel):
    trip_id: str
    departure_at: datetime
    service_date: CalendarDate
    gtfs_time: str


class DeparturesOut(BaseModel):
    route_id: str
    stop_id: str
    query_at: datetime
    status: Literal["scheduled", "service_break", "no_more_departures", "no_service", "outside_coverage"]
    departures: list[DepartureOut]
    estimate_type: Literal["static_timetable"] = "static_timetable"


class EtaOut(DeparturesOut):
    scheduled_wait_min: float | None
    expected_wait_min: float | None
    daypart: Daypart


class DaypartOut(BaseModel):
    daypart: Daypart
    departures: int
    intervals: int
    mean_headway_min: float | None
    variance_min2: float | None
    std_headway_min: float | None
    cv: float | None
    departures_per_hour: float | None
    expected_wait_min: float | None


class ServiceBreakOut(BaseModel):
    starts_at: datetime
    ends_at: datetime
    duration_min: float
    overnight: bool


class HeadwaysOut(BaseModel):
    route_id: str
    stop_id: str
    date: CalendarDate
    total_departures: int
    dayparts: list[DaypartOut]
    estimate_type: Literal["static_timetable"] = "static_timetable"


class HourOut(BaseModel):
    hour: int
    departures: int
    is_peak: bool


class AnalyticsOut(HeadwaysOut):
    hours: list[HourOut]
    breaks: list[ServiceBreakOut]
