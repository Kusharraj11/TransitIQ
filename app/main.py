"""FastAPI application, dataset lifecycle, and same-origin dashboard hosting."""

import json
import logging
from contextlib import asynccontextmanager
from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import ROOT, Settings
from app.services.gtfs import FeedError, load_feed
from app.services.hosted_feed import install_delhi_feed
from app.services.timetable import InvalidClock, Timetable, UnknownService

LOG = logging.getLogger("uvicorn.error")
DASHBOARD = ROOT / "dashboard"


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(instance: FastAPI):
        config = settings or Settings.from_env()
        instance.state.timetable = None
        started = perf_counter()
        try:
            if config.download_delhi_feed:
                install_delhi_feed(config.feed)
            instance.state.timetable = Timetable(
                load_feed(config.feed, config.timezone), keep_stop_times=False,
            )
            LOG.info(json.dumps({
                "event": "dataset_loaded",
                "elapsed_ms": round((perf_counter() - started) * 1000, 2),
                **instance.state.timetable.dataset_info(),
            }, default=str))
        except FeedError as error:
            LOG.error(json.dumps({"event": "dataset_load_failed", "error": str(error)}))
        yield

    instance = FastAPI(
        title="TransitIQ",
        description="Calendar-aware bus departures and interval statistics from static GTFS schedules.",
        version="1.0.0",
        lifespan=lifespan,
    )
    instance.include_router(router)

    @instance.exception_handler(UnknownService)
    async def unknown_service(_request: Request, error: UnknownService):
        return JSONResponse({"detail": str(error)}, status_code=404)

    @instance.exception_handler(InvalidClock)
    async def invalid_clock(_request: Request, error: InvalidClock):
        return JSONResponse({"detail": str(error)}, status_code=422)

    @instance.middleware("http")
    async def request_log(request: Request, call_next):
        started = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            LOG.info(json.dumps({
                "event": "http_request", "method": request.method,
                "path": request.url.path, "status": status,
                "elapsed_ms": round((perf_counter() - started) * 1000, 2),
            }))

    @instance.get("/", include_in_schema=False)
    def home():
        return RedirectResponse("/dashboard")

    @instance.get("/dashboard", include_in_schema=False)
    def dashboard():
        return FileResponse(DASHBOARD / "index.html")

    instance.mount("/assets", StaticFiles(directory=DASHBOARD), name="assets")
    return instance


app = create_app()
