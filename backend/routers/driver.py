"""Public endpoints for the driver screen: only what is needed to drive a road safely."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel

from backend.schemas.common import ErrorEnvelope
from backend.schemas.observations import PhotoCheckResponse
from backend.schemas.vision import NighttimeHazardAnalyzeResponse
from backend.services import ServiceContainer, get_container

router = APIRouter(prefix="/api/driver", tags=["Driver (no sign-in)"])


class DriverRoadItem(BaseModel):
    er_id: int
    road_name: Optional[str] = None
    risk_tier: str


class DriverRoadList(BaseModel):
    items: list[DriverRoadItem]


class DriverRoad(DriverRoadItem):
    road_category: Optional[str] = None
    design_speed_kmph: Optional[float] = None
    geometry: Optional[dict[str, Any]] = None


@router.get(
    "/roads",
    response_model=DriverRoadList,
    summary="A few high-risk roads to try in the simulated drive",
)
def featured_roads(
    limit: int = Query(default=4, ge=1, le=10),
    container: ServiceContainer = Depends(get_container),
) -> DriverRoadList:
    page = container.road_service.list_roads(risk_tier="critical", include_geometry=False, limit=limit)
    return DriverRoadList(
        items=[DriverRoadItem(er_id=i.er_id, road_name=i.road_name, risk_tier=i.risk_tier) for i in page.items]
    )


@router.get(
    "/roads/{segment_id}",
    response_model=DriverRoad,
    responses={400: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}},
    summary="Shape and design speed of one road",
)
def driver_road(segment_id: str, container: ServiceContainer = Depends(get_container)) -> DriverRoad:
    road = container.road_service.get_road_detail(segment_id)
    return DriverRoad(
        er_id=road.er_id,
        road_name=road.road_name,
        risk_tier=road.risk_tier,
        road_category=road.road_category,
        design_speed_kmph=road.design_speed_kmph,
        geometry=road.geometry,
    )


@router.post(
    "/night-hazards/analyze",
    response_model=NighttimeHazardAnalyzeResponse,
    responses={
        400: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        413: {"model": ErrorEnvelope},
        503: {"model": ErrorEnvelope},
    },
    summary="Driver nighttime road-user and hazard check (no sign-in)",
    description=(
        "Runs OpenCV visibility screening and pretrained COCO YOLOv8n road-user/obstacle detection "
        "on an uploaded dashcam frame (CPU inference). Provenance explicitly marks trained_on_acdc=false."
    ),
)
async def driver_analyze_night_hazards(
    file: UploadFile = File(..., description="Road image file (JPEG, PNG, or WebP)."),
    lat: Optional[float] = Form(default=None, ge=-90.0, le=90.0),
    lon: Optional[float] = Form(default=None, ge=-180.0, le=180.0),
    er_id: Optional[int] = Form(default=None, gt=0),
    include_pothole: bool = Form(default=False),
    container: ServiceContainer = Depends(get_container),
) -> NighttimeHazardAnalyzeResponse:
    image_bytes = await file.read()
    return container.nighttime_service.analyze(
        image_bytes=image_bytes,
        content_type=file.content_type,
        er_id=er_id,
        lat=lat,
        lon=lon,
        include_pothole=include_pothole,
    )


@router.post(
    "/photo-check",
    response_model=PhotoCheckResponse,
    responses={400: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}, 413: {"model": ErrorEnvelope}},
    summary="Run every vision model on one road photo (no sign-in)",
    description=(
        "Potholes, road users, weather, day/night and OpenCV low-light screening, each with its own status. "
        "A missing model is reported as `unavailable`; no result is made up. The photo is not stored."
    ),
)
async def driver_photo_check(
    file: UploadFile = File(..., description="Road image file (JPEG, PNG, or WebP)."),
    er_id: Optional[int] = Form(default=None, gt=0),
    container: ServiceContainer = Depends(get_container),
) -> PhotoCheckResponse:
    return container.photo_service.check(
        image_bytes=await file.read(), content_type=file.content_type, source="driver", er_id=er_id
    )
