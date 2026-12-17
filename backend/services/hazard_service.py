"""Hazard reporting service integrating RoadDataStore validation and persistent storage."""

from __future__ import annotations

from backend.db.hazard_store import HazardReportStore
from backend.db.road_store import RoadDataStore
from backend.schemas.hazards import HazardReportRequest, HazardReportResponse


class HazardApiService:
    """Validates and persists community/driver hazard reports."""

    def __init__(self, road_store: RoadDataStore, hazard_store: HazardReportStore) -> None:
        self._road_store = road_store
        self._hazard_store = hazard_store

    def report_hazard(self, payload: HazardReportRequest) -> HazardReportResponse:
        if payload.er_id is not None:
            # Validates ER_ID exists (raises RoadNotFoundError -> 404 if missing)
            self._road_store.get_by_er_id(int(payload.er_id))

        stored = self._hazard_store.create_report(
            hazard_type=payload.hazard_type.strip(),
            lat=payload.lat,
            lon=payload.lon,
            er_id=payload.er_id,
            description=payload.description.strip() if payload.description else None,
            source=payload.source.strip(),
            reported_at=payload.reported_at,
        )
        return HazardReportResponse(**stored)

    def list_hazards(self, *, er_id: int | None = None, limit: int = 50) -> list[HazardReportResponse]:
        rows = self._hazard_store.list_reports(er_id=er_id, limit=limit)
        return [HazardReportResponse(**r) for r in rows]
