"""Public endpoints for the driver screen: only what is needed to drive a road safely."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from backend.schemas.common import ErrorEnvelope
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
