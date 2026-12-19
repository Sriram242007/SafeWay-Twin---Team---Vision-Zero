"""Nighttime Hazard Detection orchestration service for FastAPI endpoints."""

from __future__ import annotations

from typing import Literal, Optional

from backend.config import Settings
from backend.db.road_store import RoadDataStore
from backend.errors import ApiServiceError
from backend.schemas.vision import NighttimeHazardAnalyzeResponse
from src.vision.nighttime_hazard_detector import (
    NighttimeHazardDetectionResult,
    NighttimeHazardDetectorService,
)

ALLOWED_MEDIA_TYPES = frozenset({"image/jpeg", "image/jpg", "image/png", "image/webp"})


def _build_driver_alert_summary(result: NighttimeHazardDetectionResult) -> str:
    if result.detection_count == 0:
        if result.image_condition.is_low_light_proxy:
            return "Low-light frame: no road users detected above threshold. Drive cautiously."
        return "No road users or hazards detected above threshold."

    parts = [f"{cnt} {label}" for label, cnt in sorted(result.class_counts.items())]
    prefix = "Low-light caution: " if result.image_condition.is_low_light_proxy else "Detected: "
    return f"{prefix}{', '.join(parts)}."


class NighttimeHazardApiService:
    """Lazy-loading wrapper around ``NighttimeHazardDetectorService`` (CPU inference)."""

    def __init__(self, settings: Settings, road_store: RoadDataStore) -> None:
        self._settings = settings
        self._road_store = road_store
        self._detector: Optional[NighttimeHazardDetectorService] = None
        self._init_error: Optional[str] = None

    @property
    def is_available(self) -> bool:
        return self._detector is not None or self._settings.nighttime_model_path.exists()

    def _ensure_detector(self) -> NighttimeHazardDetectorService:
        if self._detector is not None:
            return self._detector
        if not self._settings.nighttime_model_path.exists():
            self._init_error = f"Nighttime model weights not found at '{self._settings.nighttime_model_path.name}'."
            raise ApiServiceError(
                status_code=503,
                code="NIGHTTIME_MODEL_UNAVAILABLE",
                message=(
                    "Nighttime hazard detection model weights are not available on this server; "
                    "no synthetic detections were generated."
                ),
                details={"reason": self._init_error},
            )
        try:
            self._detector = NighttimeHazardDetectorService(
                model_path=self._settings.nighttime_model_path,
                conf_threshold=self._settings.nighttime_conf_threshold,
                imgsz=self._settings.nighttime_imgsz,
                enable_pothole_secondary=True,
                pothole_model_path=self._settings.vision_onnx_path
                if self._settings.vision_onnx_path.exists()
                else self._settings.vision_pt_path,
            )
            self._init_error = None
            return self._detector
        except Exception as exc:
            self._init_error = f"Failed to initialize nighttime detector: {exc}"
            raise ApiServiceError(
                status_code=503,
                code="NIGHTTIME_MODEL_UNAVAILABLE",
                message="Nighttime hazard detector failed to initialize.",
                details={"reason": self._init_error},
            ) from exc

    def analyze(
        self,
        *,
        image_bytes: bytes,
        content_type: str | None,
        er_id: int | None = None,
        lat: float | None = None,
        lon: float | None = None,
        conf_threshold: float | None = None,
        include_pothole: bool = False,
        verified_lighting: Optional[Literal["day", "night", "unknown"]] = None,
    ) -> NighttimeHazardAnalyzeResponse:
        if not image_bytes:
            raise ApiServiceError(
                status_code=400,
                code="EMPTY_UPLOAD",
                message="Uploaded image file is empty.",
            )
        if len(image_bytes) > self._settings.max_upload_bytes:
            raise ApiServiceError(
                status_code=413,
                code="FILE_TOO_LARGE",
                message=f"Uploaded image exceeds max size of {self._settings.max_upload_bytes} bytes.",
            )
        if content_type and content_type not in ALLOWED_MEDIA_TYPES:
            raise ApiServiceError(
                status_code=400,
                code="UNSUPPORTED_MEDIA_TYPE",
                message=f"Unsupported image media type '{content_type}'. Use JPEG, PNG, or WebP.",
            )
        if er_id is not None:
            self._road_store.get_by_er_id(int(er_id))

        detector = self._ensure_detector()
        try:
            res = detector.detect_image(
                image_bytes,
                conf_threshold=conf_threshold,
                verified_lighting=verified_lighting,
                include_pothole=include_pothole,
            )
        except ValueError as exc:
            raise ApiServiceError(
                status_code=400,
                code="INVALID_IMAGE",
                message=str(exc),
            ) from exc

        return NighttimeHazardAnalyzeResponse(
            detected_classes=res.detected_classes,
            class_counts=res.class_counts,
            detection_count=res.detection_count,
            detections=res.detections,
            image_condition=res.image_condition,
            processing_time_ms=res.processing_time_ms,
            model_provenance=res.model_provenance,
            image_width=res.image_width,
            image_height=res.image_height,
            conf_threshold=res.conf_threshold,
            er_id=er_id,
            lat=lat,
            lon=lon,
            driver_alert_summary=_build_driver_alert_summary(res),
        )
