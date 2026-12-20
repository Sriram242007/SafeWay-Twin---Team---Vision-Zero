"""Pothole detection and OpenCV visibility intelligence router."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile

from backend.schemas.common import ErrorEnvelope
from backend.schemas.observations import PhotoCheckResponse
from backend.schemas.vision import NighttimeHazardAnalyzeResponse, VisionAnalyzeResponse
from backend.services import ServiceContainer, get_container

router = APIRouter(prefix="/api/vision", tags=["Vision & Visibility Intelligence"])


@router.post(
    "/analyze",
    response_model=VisionAnalyzeResponse,
    responses={
        400: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        413: {"model": ErrorEnvelope},
        503: {"model": ErrorEnvelope},
    },
    summary="Analyze road image for potholes and visibility conditions",
    description=(
        "Computes OpenCV visibility intelligence metrics and runs pothole detection when trained weights "
        "are loaded. Returns 503 VISION_MODEL_UNAVAILABLE (with computed visibility_analysis in details) "
        "when pothole model weights are not installed, rather than returning synthetic detections."
    ),
)
async def analyze_vision_image(
    file: UploadFile = File(..., description="Road image file (JPEG, PNG, or WebP)."),
    lat: Optional[float] = Form(default=None, ge=-90.0, le=90.0),
    lon: Optional[float] = Form(default=None, ge=-180.0, le=180.0),
    er_id: Optional[int] = Form(default=None, gt=0),
    container: ServiceContainer = Depends(get_container),
) -> VisionAnalyzeResponse:
    image_bytes = await file.read()
    return container.vision_service.analyze(
        image_bytes=image_bytes,
        content_type=file.content_type,
        er_id=er_id,
        lat=lat,
        lon=lon,
    )


@router.post(
    "/night-hazards",
    response_model=NighttimeHazardAnalyzeResponse,
    responses={
        400: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        413: {"model": ErrorEnvelope},
        503: {"model": ErrorEnvelope},
    },
    summary="Authority AI Inspection: nighttime road-user and hazard detection",
    description=(
        "Runs OpenCV nighttime visibility screening, pretrained COCO YOLOv8n road-user/obstacle detection, "
        "and optional secondary pothole detection (unvalidated at night). "
        "Never overwrites models/pothole/pothole_detector.* and explicitly tags trained_on_acdc=false."
    ),
)
async def authority_analyze_night_hazards(
    file: UploadFile = File(..., description="Road image file (JPEG, PNG, or WebP)."),
    lat: Optional[float] = Form(default=None, ge=-90.0, le=90.0),
    lon: Optional[float] = Form(default=None, ge=-180.0, le=180.0),
    er_id: Optional[int] = Form(default=None, gt=0),
    conf_threshold: Optional[float] = Form(default=None, gt=0.0, lt=1.0),
    include_pothole: bool = Form(default=True),
    container: ServiceContainer = Depends(get_container),
) -> NighttimeHazardAnalyzeResponse:
    image_bytes = await file.read()
    return container.nighttime_service.analyze(
        image_bytes=image_bytes,
        content_type=file.content_type,
        er_id=er_id,
        lat=lat,
        lon=lon,
        conf_threshold=conf_threshold,
        include_pothole=include_pothole,
    )


@router.post(
    "/photo-check",
    response_model=PhotoCheckResponse,
    responses={400: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}, 413: {"model": ErrorEnvelope}},
    summary="Run every vision model on one photo, with or without a road",
    description="The driver photo check for officials. Counted as an authority photo in the visibility analytics.",
)
async def authority_photo_check(
    file: UploadFile = File(..., description="Road image file (JPEG, PNG, or WebP)."),
    er_id: Optional[int] = Form(default=None, gt=0),
    container: ServiceContainer = Depends(get_container),
) -> PhotoCheckResponse:
    return container.photo_service.check(
        image_bytes=await file.read(), content_type=file.content_type, source="authority", er_id=er_id
    )
