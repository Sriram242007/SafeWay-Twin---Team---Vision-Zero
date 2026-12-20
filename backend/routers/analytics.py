"""Speed and visibility analytics for road authority officials."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.schemas.observations import SpeedAnalyticsResponse, SpeedSource, VisibilityAnalyticsResponse
from backend.services import ServiceContainer, get_container

router = APIRouter(prefix="/api/analytics", tags=["Observed Analytics"])


@router.get(
    "/speed",
    response_model=SpeedAnalyticsResponse,
    summary="Speed hotspots from driver readings, and design-speed gaps from the passports",
    description=(
        "Hotspots use stored readings from one source at a time, so simulated drives never mix with live GPS. "
        "A road needs `min_readings_for_hotspot` readings before `enough_readings` is true."
    ),
)
def speed_analytics(
    source: SpeedSource = Query(default="gps"),
    limit: int = Query(default=10, ge=1, le=100),
    container: ServiceContainer = Depends(get_container),
) -> SpeedAnalyticsResponse:
    return container.analytics_service.speed(source=source, limit=limit)


@router.get(
    "/visibility",
    response_model=VisibilityAnalyticsResponse,
    summary="Day/night, weather and visibility readings from checked photos",
    description="Counts each photo once per road. Photos themselves are never stored.",
)
def visibility_analytics(
    limit: int = Query(default=10, ge=1, le=100),
    container: ServiceContainer = Depends(get_container),
) -> VisibilityAnalyticsResponse:
    return container.analytics_service.visibility(limit=limit)
