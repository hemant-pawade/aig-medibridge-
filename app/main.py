from contextlib import asynccontextmanager
from pathlib import Path
import uuid
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.core.logging import request_id_ctx, setup_logging
from app.db.session import async_engine
from app.routers import (
    appointments,
    audit,
    auth,
    demo,
    doctors,
    fhir,
    health,
    integrations,
    lab,
    mock_erp,
    patients,
    reports,
    users,
    web,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    yield
    await async_engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Hospital HIS / LIS / ERP Integration & Concurrency-Safe OPD Booking API",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(rid)
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)
        response.headers["X-Request-ID"] = rid
        return response

    static_dir = Path(__file__).resolve().parent / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    app.include_router(web.router)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(patients.router)
    app.include_router(doctors.router)
    app.include_router(appointments.router)
    app.include_router(lab.router)
    app.include_router(integrations.router)
    app.include_router(reports.router)
    app.include_router(audit.router)
    app.include_router(fhir.router)
    app.include_router(mock_erp.router)
    if settings.DEMO_MODE:
        app.include_router(demo.router)

    return app


app = create_app()
