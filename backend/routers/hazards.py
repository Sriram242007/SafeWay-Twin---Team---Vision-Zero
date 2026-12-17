"""Hazard and near-miss reporting router."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, status

from backend.schemas.common import ErrorEnvelope
from backend.schemas.hazards import HazardReportRequest, HazardReportResponse
from backend.security import require_authority
from backend.services import ServiceContainer, get_container

router = APIRouter(prefix="/api/hazards", tags=["Hazard Reporting"])


@router.post(
    "",
    response_model=HazardReportResponse,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"model": ErrorEnvelope}, 422: {"model": ErrorEnvelope}},
    summary="Submit a road hazard or near-miss report",
    description="Validates optional ER_ID against the Road Safety Passport repository and persists the hazard report.",
)
def report_hazard(
    payload: HazardReportRequest,
    container: ServiceContainer = Depends(get_container),
) -> HazardReportResponse:
    return container.hazard_service.report_hazard(payload)


@router.get(
    "",
    response_model=list[HazardReportResponse],
    dependencies=[Depends(require_authority)],
    summary="List recorded hazard reports",
    description="Lists persisted hazard reports, optionally filtered by ER_ID.",
)
def list_hazards(
    er_id: Optional[int] = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=500),
    container: ServiceContainer = Depends(get_container),
) -> list[HazardReportResponse]:
    return container.hazard_service.list_hazards(er_id=er_id, limit=limit)
