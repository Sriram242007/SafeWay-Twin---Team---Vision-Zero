"""Improvement tracker: planned treatment, work, before and after evidence, on-site verification."""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from backend.schemas.common import ErrorEnvelope
from backend.schemas.observations import (
    Improvement,
    ImprovementCreate,
    ImprovementList,
    ImprovementStatusUpdate,
    ImprovementVerify,
)
from backend.security import require_authority
from backend.services import ServiceContainer, get_container

router = APIRouter(
    prefix="/api/improvements",
    tags=["Improvement Verification"],
    responses={404: {"model": ErrorEnvelope}, 409: {"model": ErrorEnvelope}},
)


@router.get("", response_model=ImprovementList, summary="List tracked improvements, newest first")
def list_improvements(
    er_id: Optional[int] = Query(default=None, gt=0),
    container: ServiceContainer = Depends(get_container),
) -> ImprovementList:
    return container.improvement_service.list(er_id=er_id)


@router.post("", response_model=Improvement, status_code=status.HTTP_201_CREATED, summary="Start tracking a treatment")
def create_improvement(
    payload: ImprovementCreate,
    user: dict[str, str] = Depends(require_authority),
    container: ServiceContainer = Depends(get_container),
) -> Improvement:
    return container.improvement_service.create(payload, username=user["username"])


@router.patch("/{improvement_id}/status", response_model=Improvement, summary="Move the work one step")
def update_status(
    improvement_id: str,
    payload: ImprovementStatusUpdate,
    container: ServiceContainer = Depends(get_container),
) -> Improvement:
    return container.improvement_service.set_status(improvement_id, payload.status)


@router.post(
    "/{improvement_id}/photos",
    response_model=Improvement,
    summary="Add a before or after photo",
    description="Runs the vision models and keeps their readings. The photo itself is not stored.",
)
async def add_photo(
    improvement_id: str,
    file: UploadFile = File(..., description="Road image file (JPEG, PNG, or WebP)."),
    stage: Literal["before", "after"] = Form(...),
    user: dict[str, str] = Depends(require_authority),
    container: ServiceContainer = Depends(get_container),
) -> Improvement:
    return container.improvement_service.add_photo(
        improvement_id,
        stage=stage,
        image_bytes=await file.read(),
        content_type=file.content_type,
        username=user["username"],
    )


@router.post(
    "/{improvement_id}/verify",
    response_model=Improvement,
    summary="Record the on-site verdict",
    description="Needs completed work and at least one after photo. The verdict is the official's, not a model's.",
)
def verify_improvement(
    improvement_id: str,
    payload: ImprovementVerify,
    user: dict[str, str] = Depends(require_authority),
    container: ServiceContainer = Depends(get_container),
) -> Improvement:
    return container.improvement_service.verify(improvement_id, payload, username=user["username"])


@router.delete("/{improvement_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove planned work")
def delete_improvement(improvement_id: str, container: ServiceContainer = Depends(get_container)) -> None:
    container.improvement_service.delete(improvement_id)
