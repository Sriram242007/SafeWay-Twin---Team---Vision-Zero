"""Centralized Blackspot Zero Risk Intelligence Engine router."""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from backend.schemas.common import ErrorEnvelope
from backend.schemas.risk import RiskAssessRequest
from backend.services import ServiceContainer, get_container
from src.risk_engine import CentralRiskAssessment

router = APIRouter(tags=["Risk Intelligence Engine"])


@router.get(
    "/api/roads/{segment_id}/assessment",
    response_model=CentralRiskAssessment,
    responses={400: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}},
    summary="Centralized risk assessment for a road segment",
    description=(
        "Returns strictly separated road_risk_score, speed_risk_score, current_hazard_assessment, "
        "visibility_assessment, weather_assessment, data_confidence, and recommended_interventions. "
        "Missing data is never treated as low risk, and scores are not accident probabilities."
    ),
)
def get_road_assessment(
    segment_id: str,
    observed_speed_kmph: Optional[float] = Query(default=None, ge=0.0, le=300.0),
    direction: Literal["forward", "reverse"] = Query(default="forward"),
    chainage_m: Optional[float] = Query(default=None, ge=0.0),
    weather_class: Optional[Literal["clear", "foggy", "rainy"]] = Query(default=None),
    weather_source: Optional[str] = Query(default=None, description="Required to mark weather as verified."),
    lighting_class: Optional[Literal["day", "night", "unknown"]] = Query(default=None),
    lighting_source: Optional[str] = Query(default=None, description="Required to mark lighting as verified."),
    budget_inr: Optional[float] = Query(default=None, ge=0.0),
    container: ServiceContainer = Depends(get_container),
) -> CentralRiskAssessment:
    return container.risk_service.assess_query(
        segment_id,
        observed_speed_kmph=observed_speed_kmph,
        direction=direction,
        chainage_m=chainage_m,
        weather_class=weather_class,
        weather_source=weather_source,
        lighting_class=lighting_class,
        lighting_source=lighting_source,
        budget_inr=budget_inr,
    )


@router.post(
    "/api/risk/assess",
    response_model=CentralRiskAssessment,
    responses={400: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}},
    summary="Run centralized Risk Intelligence Engine with structured multi-module inputs",
    description=(
        "Combines Road Safety Passport, Speed-Geometry evaluation, actual pothole detections, "
        "verified weather/lighting labels, OpenCV indicators, and Module 4 intervention optimization."
    ),
)
def assess_risk(
    payload: RiskAssessRequest,
    container: ServiceContainer = Depends(get_container),
) -> CentralRiskAssessment:
    return container.risk_service.assess_json(payload)


@router.post(
    "/api/roads/{segment_id}/assessment/image",
    response_model=CentralRiskAssessment,
    responses={
        400: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        413: {"model": ErrorEnvelope},
    },
    summary="Run centralized risk assessment with a single uploaded road image",
    description=(
        "Runs available vision models (OpenCV low-light screening, loaded YOLO pothole detector, "
        "loaded Random Forest weather classifier) transiently on the uploaded image without "
        "rewriting historical road-design risk."
    ),
)
async def assess_road_with_image(
    segment_id: str,
    file: UploadFile = File(..., description="Road image file (JPEG, PNG, or WebP)."),
    observed_speed_kmph: Optional[float] = Form(default=None, ge=0.0, le=300.0),
    direction: Literal["forward", "reverse"] = Form(default="forward"),
    chainage_m: Optional[float] = Form(default=None, ge=0.0),
    weather_class: Optional[Literal["clear", "foggy", "rainy"]] = Form(default=None),
    weather_source: Optional[str] = Form(default=None),
    lighting_class: Optional[Literal["day", "night", "unknown"]] = Form(default=None),
    lighting_source: Optional[str] = Form(default=None),
    budget_inr: Optional[float] = Form(default=None, ge=0.0),
    include_nighttime: bool = Form(default=False),
    container: ServiceContainer = Depends(get_container),
) -> CentralRiskAssessment:
    image_bytes = await file.read()
    assessment = container.risk_service.assess_with_image(
        segment_id,
        image_bytes=image_bytes,
        content_type=file.content_type,
        observed_speed_kmph=observed_speed_kmph,
        direction=direction,
        chainage_m=chainage_m,
        weather_class=weather_class,
        weather_source=weather_source,
        lighting_class=lighting_class,
        lighting_source=lighting_source,
        budget_inr=budget_inr,
        include_nighttime=include_nighttime,
    )
    container.photo_service.record_assessment(image_bytes, assessment)
    return assessment
