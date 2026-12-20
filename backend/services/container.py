"""Service container and FastAPI dependency accessors."""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from fastapi import Request

from backend.config import Settings
from backend.db import HazardReportStore, ObservationStore, ParquetRoadDataStore, PostGISRoadDataStore, RoadDataStore
from backend.db.user_store import UserStore
from backend.security import LoginThrottle
from backend.services.analytics_service import AnalyticsApiService
from backend.services.hazard_service import HazardApiService
from backend.services.improvement_service import ImprovementApiService
from backend.services.intervention_service import InterventionApiService
from backend.services.nighttime_service import NighttimeHazardApiService
from backend.services.photo_check_service import PhotoCheckService
from backend.services.risk_intelligence_service import RiskIntelligenceApiService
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
    nighttime_service: NighttimeHazardApiService
    intervention_service: InterventionApiService
    risk_service: RiskIntelligenceApiService
    photo_service: PhotoCheckService
    analytics_service: AnalyticsApiService
    improvement_service: ImprovementApiService
    user_store: UserStore
    auth_secret: str
    login_throttle: LoginThrottle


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
    observations = ObservationStore(settings.sqlite_db_path)
    speed_service = SpeedApiService(road_store, hazard_store=hazard_store, observations=observations)
    vision_service = VisionApiService(settings, road_store)
    nighttime_service = NighttimeHazardApiService(settings, road_store)
    risk_service = RiskIntelligenceApiService(
        settings=settings,
        road_store=road_store,
        hazard_store=hazard_store,
        speed_service=speed_service,
        vision_service=vision_service,
        nighttime_service=nighttime_service,
    )
    photo_service = PhotoCheckService(
        settings, road_store, observations, vision_service, nighttime_service, risk_service
    )
    return ServiceContainer(
        settings=settings,
        road_store=road_store,
        hazard_store=hazard_store,
        road_service=RoadApiService(road_store, hazard_store),
        speed_service=speed_service,
        hazard_service=HazardApiService(road_store, hazard_store),
        vision_service=vision_service,
        nighttime_service=nighttime_service,
        intervention_service=InterventionApiService(road_store),
        risk_service=risk_service,
        photo_service=photo_service,
        analytics_service=AnalyticsApiService(road_store, observations),
        improvement_service=ImprovementApiService(road_store, observations, hazard_store, photo_service),
        user_store=UserStore(settings.sqlite_db_path),
        auth_secret=settings.auth_secret or secrets.token_hex(32),
        login_throttle=LoginThrottle(),
    )


def get_container(request: Request) -> ServiceContainer:
    """FastAPI dependency returning the app-scoped ``ServiceContainer``."""
    return request.app.state.container
