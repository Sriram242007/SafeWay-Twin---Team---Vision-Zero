"""Road safety intervention recommendation and budget optimizer router."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from backend.schemas.common import ErrorEnvelope
from backend.schemas.interventions import InterventionOptimizeRequest, InterventionOptimizeResponse
from backend.schemas.roads import RoadListResponse
from backend.services import ServiceContainer, get_container

router = APIRouter(prefix="/api/interventions", tags=["Intervention Optimizer"])


@router.get(
    "",
    response_model=RoadListResponse,
    responses={400: {"model": ErrorEnvelope}},
    summary="List priority road segments requiring non-routine interventions",
    description="Returns segments whose passport recommendation is not 'routine_monitoring', sorted by passport_risk_score descending.",
)
def list_interventions(
    district_id: Optional[int] = Query(default=None, description="Optional district filter."),
    risk_tier: Optional[str] = Query(default=None, description="Optional risk tier filter."),
    limit: int = Query(default=50, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    include_geometry: bool = Query(default=False),
    container: ServiceContainer = Depends(get_container),
) -> RoadListResponse:
    return container.intervention_service.list_interventions(
        district_id=district_id,
        risk_tier=risk_tier,
        limit=limit,
        offset=offset,
        include_geometry=include_geometry,
    )


@router.post(
    "/optimize",
    response_model=InterventionOptimizeResponse,
    responses={400: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}, 422: {"model": ErrorEnvelope}},
    summary="Generate a budget-aware candidate safety intervention action plan",
    description=(
        "Evaluates road deficiencies across Passport, design, speed, visibility, surface, and exposure signals "
        "and generates a budget-constrained action plan with illustrative cost disclaimers."
    ),
)
def optimize_interventions(
    payload: InterventionOptimizeRequest,
    container: ServiceContainer = Depends(get_container),
) -> InterventionOptimizeResponse:
    return container.intervention_service.optimize(payload)
