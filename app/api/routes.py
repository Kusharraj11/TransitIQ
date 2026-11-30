"""Map validated HTTP requests to the shared schedule service."""

from datetime import date, time
import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BeforeValidator

from app.models.schemas import (
    AnalyticsOut, DatasetInfo, DeparturesOut, ErrorDetail, EtaOut, HeadwaysOut, Health,
    RouteOut, StopOut,
)
from app.services.timetable import Timetable

router = APIRouter(responses={503: {"model": ErrorDetail, "description": "Dataset unavailable"}})


def parse_iso_date(value: str) -> date:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Use an ISO date in YYYY-MM-DD format")
    return date.fromisoformat(value)


SEARCH = Annotated[str, Query(max_length=120, description="Case-insensitive name or ID substring")]
ROUTE = Annotated[str, Query(min_length=1, max_length=200)]
OPTIONAL_ROUTE = Annotated[str | None, Query(min_length=1, max_length=200)]
STOP = Annotated[str, Query(min_length=1, max_length=200)]
DAY = Annotated[date, BeforeValidator(parse_iso_date), Query(
    alias="date", ge=date(2, 1, 1), le=date(9998, 12, 31),
    description="Civil date in the dataset timezone",
)]
CLOCK = Annotated[str, Query(
    alias="time", pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9])?$",
    description="Local HH:MM or HH:MM:SS without a UTC offset",
)]
LIMIT = Annotated[int, Query(ge=1, le=25)]
LOOKUP_ERROR = {404: {"model": ErrorDetail, "description": "Unknown route, stop or route-stop pair"}}


def get_timetable(request: Request) -> Timetable:
    service = request.app.state.timetable
    if service is None:
        raise HTTPException(status_code=503, detail="Schedule dataset unavailable. Check the server logs.")
    return service


Service = Annotated[Timetable, Depends(get_timetable)]


@router.get("/health", tags=["System"])
def health(service: Service) -> Health:
    """Readiness probe for the loaded timetable."""
    return Health()


@router.get("/dataset/info", tags=["System"])
def dataset_info(service: Service) -> DatasetInfo:
    return service.dataset_info()


@router.get("/routes", tags=["Catalog"])
def routes(service: Service, q: SEARCH = "") -> list[RouteOut]:
    return service.routes(q)


@router.get("/routes/{route_id}/stops", tags=["Catalog"], responses=LOOKUP_ERROR)
def route_stops(route_id: str, service: Service, q: SEARCH = "") -> list[StopOut]:
    return service.stops(q, route_id)


@router.get("/stops", tags=["Catalog"], responses=LOOKUP_ERROR)
def stops(service: Service, q: SEARCH = "", route_id: OPTIONAL_ROUTE = None) -> list[StopOut]:
    return service.stops(q, route_id)


@router.get("/departures", tags=["Schedule"], responses=LOOKUP_ERROR)
def departures(service: Service, route_id: ROUTE, stop_id: STOP, day: DAY, clock: CLOCK,
               limit: LIMIT = 5) -> DeparturesOut:
    """Find upcoming departures through the end of the selected local date."""
    return service.query(route_id, stop_id, day, time.fromisoformat(clock), limit)


@router.get("/eta", tags=["Schedule"], responses=LOOKUP_ERROR)
def eta(service: Service, route_id: ROUTE, stop_id: STOP, day: DAY, clock: CLOCK,
        limit: LIMIT = 5) -> EtaOut:
    """Return time until the first listed bus and a separate statistical estimate."""
    return service.query(route_id, stop_id, day, time.fromisoformat(clock), limit, eta=True)


@router.get("/headways", tags=["Analytics"], responses=LOOKUP_ERROR)
def headways(service: Service, route_id: ROUTE, stop_id: STOP, day: DAY) -> HeadwaysOut:
    """Measure interval regularity at the selected route and stop."""
    return service.analytics(route_id, stop_id, day)


@router.get("/analytics", tags=["Analytics"], responses=LOOKUP_ERROR)
def analytics(service: Service, route_id: ROUTE, stop_id: STOP, day: DAY) -> AnalyticsOut:
    """Add hourly departure counts and service breaks to headway statistics."""
    return service.analytics(route_id, stop_id, day)
