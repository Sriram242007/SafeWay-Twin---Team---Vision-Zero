"""Health and system readiness router."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.schemas.common import HealthResponse
from backend.services import ServiceContainer, get_container

router = APIRouter(prefix="/api", tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service health and loaded dataset readiness",
    description="Returns API status, loaded Road Safety Passport segment count, active storage backend, and vision model availability.",
)
def get_health(container: ServiceContainer = Depends(get_container)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=container.settings.service_name,
        version=container.settings.version,
        passports_loaded=container.road_store.total_segments(),
        storage_backend=container.road_store.backend_name,
        pothole_model_loaded=container.vision_service.pothole_model_loaded,
        nighttime_detector_loaded=container.nighttime_service.is_available,
        visibility_engine_ready=True,
        weather_model_loaded=container.vision_service.weather_classifier is not None,
        day_night_model_loaded=container.risk_service.day_night_classifier is not None,
    )
