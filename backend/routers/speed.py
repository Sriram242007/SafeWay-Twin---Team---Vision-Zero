"""Speed–Geometry Intelligence observation router."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.schemas.common import ErrorEnvelope
from backend.schemas.observations import DriverSpeedResponse, DriverTelemetry
from backend.services import ServiceContainer, get_container

router = APIRouter(prefix="/api/speed", tags=["Speed-Geometry Intelligence"])


@router.post(
    "/observe",
    response_model=DriverSpeedResponse,
    responses={400: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}, 422: {"model": ErrorEnvelope}},
    summary="Evaluate observed vehicle speed against road geometry and weather",
    description=(
        "Matches GPS telemetry (or explicit er_id) to road geometry, extracts curve, school-zone and driver-reported "
        "hazards ahead, and returns advance warnings. With `source` set to gps or simulated, the road, speed and "
        "conditions are kept for the speed analytics; the position is not."
    ),
)
def observe_speed(
    telemetry: DriverTelemetry,
    container: ServiceContainer = Depends(get_container),
) -> DriverSpeedResponse:
    return container.speed_service.observe_driver(telemetry, source=telemetry.source)
