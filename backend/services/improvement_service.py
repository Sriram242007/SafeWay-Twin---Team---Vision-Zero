"""Closed-loop tracking: plan a treatment, record before and after evidence, then verify it on site."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional

from backend.db.hazard_store import HazardReportStore
from backend.db.observation_store import ObservationStore
from backend.db.road_store import RoadDataStore
from backend.errors import ApiServiceError
from backend.schemas.observations import (
    Improvement,
    ImprovementComparison,
    ImprovementCreate,
    ImprovementList,
    ImprovementVerify,
)
from backend.services.analytics_service import road_brief, speed_period
from backend.services.photo_check_service import PhotoCheckService

# One step forward, or one step back to correct a mistake. "verified" is final.
_NEXT = {"planned": {"in_progress"}, "in_progress": {"planned", "completed"}, "completed": {"in_progress"}, "verified": set()}


def _conflict(code: str, message: str) -> ApiServiceError:
    return ApiServiceError(status_code=409, code=code, message=message)


def _parse(timestamp: str) -> datetime:
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00"))


class ImprovementApiService:
    def __init__(
        self,
        road_store: RoadDataStore,
        observations: ObservationStore,
        hazards: HazardReportStore,
        photos: PhotoCheckService,
    ) -> None:
        self._road_store = road_store
        self._store = observations
        self._hazards = hazards
        self._photos = photos

    def _get(self, improvement_id: str) -> dict[str, Any]:
        row = self._store.get_improvement(improvement_id)
        if row is None:
            raise ApiServiceError(
                status_code=404, code="IMPROVEMENT_NOT_FOUND", message="That improvement is not in the tracker."
            )
        return row

    def _compare(self, row: dict[str, Any]) -> ImprovementComparison:
        """Split driver reports and live GPS speeds at completion. Simulated drives never count as evidence."""
        done = _parse(row["completed_at"]) if row["completed_at"] else None

        def is_after(timestamp: str) -> bool:
            return done is not None and _parse(timestamp) > done

        reports = [is_after(r["created_at"]) for r in self._hazards.list_reports(er_id=row["er_id"], limit=500)]
        speeds = self._store.speed_rows(source="gps", er_id=row["er_id"])
        return ImprovementComparison(
            reports_before=reports.count(False),
            reports_after=reports.count(True),
            speed_before=speed_period([s for s in speeds if not is_after(s["observed_at"])]),
            speed_after=speed_period([s for s in speeds if is_after(s["observed_at"])]),
            days_since_completion=(
                round((datetime.now(timezone.utc) - done).total_seconds() / 86400, 1) if done else None
            ),
        )

    def _view(self, row: dict[str, Any]) -> Improvement:
        return Improvement(
            **row,
            **road_brief(self._road_store, row["er_id"]),
            evidence=self._store.evidence_for(row["improvement_id"]),
            comparison=self._compare(row),
        )

    def list(self, *, er_id: Optional[int] = None) -> ImprovementList:
        return ImprovementList(items=[self._view(r) for r in self._store.list_improvements(er_id=er_id)])

    def get(self, improvement_id: str) -> Improvement:
        return self._view(self._get(improvement_id))

    def create(self, payload: ImprovementCreate, *, username: str) -> Improvement:
        self._road_store.get_by_er_id(payload.er_id)  # 404 for an unknown road
        for row in self._store.list_improvements(er_id=payload.er_id):
            if row["category"] == payload.category.value and row["status"] != "verified":
                raise _conflict("ALREADY_TRACKED", "This treatment is already being tracked on this road.")
        improvement_id = self._store.create_improvement(
            er_id=payload.er_id,
            category=payload.category.value,
            note=(payload.note or "").strip() or None,
            planned_cost_inr=payload.planned_cost_inr,
            created_by=username,
        )
        return self.get(improvement_id)

    def set_status(self, improvement_id: str, status: str) -> Improvement:
        row = self._get(improvement_id)
        if status not in _NEXT[row["status"]]:
            raise _conflict("INVALID_STATUS_CHANGE", f"Work that is {row['status']} can't be moved to {status}.")
        self._store.set_improvement_status(improvement_id, status)
        return self.get(improvement_id)

    def add_photo(
        self,
        improvement_id: str,
        *,
        stage: Literal["before", "after"],
        image_bytes: bytes,
        content_type: Optional[str],
        username: str,
    ) -> Improvement:
        row = self._get(improvement_id)
        if row["status"] == "verified":
            raise _conflict("ALREADY_VERIFIED", "This improvement is verified and can't be changed.")
        if stage == "after" and row["status"] != "completed":
            raise _conflict("NOT_COMPLETED", "Mark the work as completed before adding an after photo.")
        if stage == "before" and row["status"] == "completed":
            raise _conflict("ALREADY_COMPLETED", "The work is done, so a photo taken now is an after photo.")
        readings = self._photos.check(
            image_bytes=image_bytes, content_type=content_type, source="authority", er_id=row["er_id"]
        )
        self._store.add_evidence(
            improvement_id, stage=stage, readings=readings.model_dump(mode="json"), added_by=username
        )
        return self.get(improvement_id)

    def verify(self, improvement_id: str, payload: ImprovementVerify, *, username: str) -> Improvement:
        row = self._get(improvement_id)
        if row["status"] != "completed":
            raise _conflict("NOT_COMPLETED", "Only completed work can be verified.")
        if not any(e["stage"] == "after" for e in self._store.evidence_for(improvement_id)):
            raise _conflict("AFTER_EVIDENCE_REQUIRED", "Add an after photo before verifying this improvement.")
        self._store.verify_improvement(
            improvement_id, outcome=payload.outcome, note=payload.note.strip(), verified_by=username
        )
        return self.get(improvement_id)

    def delete(self, improvement_id: str) -> None:
        if self._get(improvement_id)["status"] != "planned":
            raise _conflict("WORK_STARTED", "Only planned work can be removed from the tracker.")
        self._store.delete_improvement(improvement_id)
