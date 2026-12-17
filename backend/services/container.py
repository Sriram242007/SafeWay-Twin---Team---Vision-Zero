"""Service container and FastAPI dependency accessors."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from backend.config import Settings
from backend.db import HazardReportStore, ParquetRoadDataStore, PostGISRoadDataStore, RoadDataStore
from backend.services.hazard_service import HazardApiService
from backend.services.intervention_service import InterventionApiService
from backend.services.road_service import RoadApiService
from backend.services.speed_service import SpeedApiService
from backend.services.vision_service import VisionApiService


@dataclass
class ServiceContainer:
    """Reusable app-scoped container holding loaded repositories and domain services."""

    settings: Settings
    road_store: RoadDataStore
    hazard_store: HazardReportStore
    road_service: RoadApiService
    speed_service: SpeedApiService
    hazard_service: HazardApiService
    vision_service: VisionApiService
    intervention_service: InterventionApiService


def build_service_container(settings: Settings) -> ServiceContainer:
    """Instantiate reusable data stores and services once at startup."""
    if settings.db_backend == "postgres_postgis":
        if not settings.database_url:
            raise ValueError("SAFEWAY_DATABASE_URL is required when SAFEWAY_DB_BACKEND=postgres_postgis.")
        road_store: RoadDataStore = PostGISRoadDataStore(settings.database_url)
    else:
        road_store = ParquetRoadDataStore(
            parquet_path=settings.passport_parquet_path,
            summary_json_path=settings.passport_summary_json_path,
        )

    hazard_store = HazardReportStore(settings.sqlite_db_path)
    return ServiceContainer(
        settings=settings,
        road_store=road_store,
        hazard_store=hazard_store,
        road_service=RoadApiService(road_store, hazard_store),
        speed_service=SpeedApiService(road_store),
        hazard_service=HazardApiService(road_store, hazard_store),
        vision_service=VisionApiService(settings, road_store),
        intervention_service=InterventionApiService(road_store),
    )


def get_container(request: Request) -> ServiceContainer:
    """FastAPI dependency returning the app-scoped ``ServiceContainer``."""
    return request.app.state.container
