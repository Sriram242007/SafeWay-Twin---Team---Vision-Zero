"""FastAPI application factory and uvicorn entrypoint for Blackspot Zero."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import Settings, get_settings
from backend.errors import register_exception_handlers
from backend.routers import (
    analytics_router,
    auth_router,
    driver_router,
    hazards_router,
    health_router,
    improvements_router,
    interventions_router,
    risk_router,
    roads_router,
    speed_router,
    vision_router,
)
from backend.security import require_authority
from backend.services import ServiceContainer, build_service_container


def create_app(
    settings: Settings | None = None,
    *,
    container: ServiceContainer | None = None,
) -> FastAPI:
    """Create and configure the Blackspot Zero FastAPI application."""
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def _lifespan(app: FastAPI):
        if getattr(app.state, "container", None) is None:
            app.state.container = container or build_service_container(resolved_settings)
        yield

    app = FastAPI(
        title=resolved_settings.app_title,
        version=resolved_settings.version,
        description=(
            "Proactive rural road & highway safety backend integrating Road Safety Passports, "
            "Geospatial queries, Speed-Geometry Intelligence, Pothole & Visibility Intelligence, "
            "and the Budget-Aware Intervention Optimizer."
        ),
        openapi_tags=[
            {"name": "Health", "description": "Service readiness and dataset/model status."},
            {"name": "Authentication", "description": "Road authority sign-in."},
            {"name": "Driver (no sign-in)", "description": "Minimal public road data for the driver screen."},
            {"name": "Roads & Passports", "description": "Road Safety Passport queries, geometry, and risk breakdowns."},
            {"name": "Speed-Geometry Intelligence", "description": "GPS speed evaluation against curve advisory speeds."},
            {"name": "Hazard Reporting", "description": "Driver/community hazard persistence."},
            {"name": "Vision & Visibility Intelligence", "description": "OpenCV visibility scoring and pothole inference."},
            {"name": "Intervention Optimizer", "description": "Budget-aware engineering intervention prioritization."},
            {"name": "Risk Intelligence Engine", "description": "Centralized, strictly separated multi-module risk assessments."},
            {"name": "Observed Analytics", "description": "Speed and visibility readings the platform has actually recorded."},
            {"name": "Improvement Verification", "description": "Planned treatments, before/after evidence and on-site verdicts."},
        ],
        lifespan=_lifespan,
    )

    if container is not None:
        app.state.container = container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    # Open to anyone: health, sign-in, the driver screen, speed checks and hazard reports.
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(driver_router)
    app.include_router(speed_router)
    app.include_router(hazards_router)

    # Road authority officials only (open to everyone while settings.require_login is off).
    official = [Depends(require_authority)]
    app.include_router(roads_router, dependencies=official)
    app.include_router(risk_router, dependencies=official)
    app.include_router(vision_router, dependencies=official)
    app.include_router(interventions_router, dependencies=official)
    app.include_router(analytics_router, dependencies=official)
    app.include_router(improvements_router, dependencies=official)

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run("backend.main:app", host=cfg.host, port=cfg.port, reload=False)
