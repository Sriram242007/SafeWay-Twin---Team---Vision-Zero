"""Speed–Geometry Intelligence observation router."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.schemas.common import ErrorEnvelope
from backend.services import ServiceContainer, get_container
from src.speed.schemas import SegmentEvaluationResult, TelemetryPoint

router = APIRouter(prefix="/api/speed", tags=["Speed-Geometry Intelligence"])


@router.post(
    "/observe",
    response_model=SegmentEvaluationResult,
    responses={400: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}, 422: {"model": ErrorEnvelope}},
    summary="Evaluate observed vehicle speed against road geometry and weather",
    description="Matches GPS telemetry (or explicit er_id) to road geometry, extracts curve hazards, and evaluates advisory speed compatibility.",
)
def observe_speed(
    telemetry: TelemetryPoint,
    container: ServiceContainer = Depends(get_container),
) -> SegmentEvaluationResult:
    return container.speed_service.observe(telemetry)
