"""Road Safety Passport and geospatial query router."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from backend.schemas.common import ErrorEnvelope
from backend.schemas.roads import (
    NetworkSummaryResponse,
    RoadDetailResponse,
    RoadListResponse,
    RoadRiskBreakdownResponse,
)
from backend.services import ServiceContainer, get_container

router = APIRouter(prefix="/api/roads", tags=["Roads & Passports"])


@router.get(
    "/summary",
    response_model=NetworkSummaryResponse,
    summary="Network-wide passport summary and filter facets",
    description="Returns network segment totals, risk tier/surface/intervention counts, districts, and road categories.",
)
def get_roads_summary(container: ServiceContainer = Depends(get_container)) -> NetworkSummaryResponse:
    return container.road_service.get_summary()


@router.get(
    "",
    response_model=RoadListResponse,
    responses={400: {"model": ErrorEnvelope}},
    summary="Query and filter road segments",
    description="Filter segments by WGS84 bbox, district_id, road_category, risk_tier, and school_zone_only, sorted by passport_risk_score descending.",
)
def list_roads(
    bbox: Optional[str] = Query(
        default=None,
        description="Bounding box in EPSG:4326 as 'min_lon,min_lat,max_lon,max_lat'.",
    ),
    district_id: Optional[int] = Query(default=None, description="Normalized district ID."),
    road_category: Optional[str] = Query(default=None, description="Road category filter (e.g. RR(VR), SH)."),
    risk_tier: Optional[str] = Query(
        default=None,
        description="Risk tier filter: low | medium | high | critical | unknown.",
    ),
    school_zone_only: bool = Query(default=False, description="Return only school-zone segments."),
    include_geometry: bool = Query(default=True, description="Include GeoJSON LineString geometry."),
    limit: int = Query(default=100, ge=1, le=1000, description="Page size (1..1000)."),
    offset: int = Query(default=0, ge=0, description="Pagination offset."),
    container: ServiceContainer = Depends(get_container),
) -> RoadListResponse:
    return container.road_service.list_roads(
        bbox=bbox,
        district_id=district_id,
        road_category=road_category,
        risk_tier=risk_tier,
        school_zone_only=school_zone_only,
        include_geometry=include_geometry,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{segment_id}",
    response_model=RoadDetailResponse,
    responses={400: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}},
    summary="Retrieve full Road Safety Passport by segment ID",
    description="Looks up a segment by original ER_ID (or DRRP_ROAD_ code), returning all attributes, GeoJSON geometry, and data quality.",
)
def get_road_detail(
    segment_id: str,
    container: ServiceContainer = Depends(get_container),
) -> RoadDetailResponse:
    return container.road_service.get_road_detail(segment_id)


@router.get(
    "/{segment_id}/risk",
    response_model=RoadRiskBreakdownResponse,
    responses={400: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}},
    summary="Retrieve risk breakdown, contributing features, confidence, and evidence",
    description="Explains existing passport risk score, contributing features, evidence sources, and data completeness/confidence.",
)
def get_road_risk(
    segment_id: str,
    container: ServiceContainer = Depends(get_container),
) -> RoadRiskBreakdownResponse:
    return container.road_service.get_road_risk(segment_id)
