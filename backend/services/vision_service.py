"""Vision & Visibility Intelligence service for POST /api/vision/analyze."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from backend.config import Settings
from backend.db.road_store import RoadDataStore
from backend.errors import ApiServiceError
from backend.schemas.vision import VisionAnalyzeResponse, VisionModelInfo
from src.vision.pothole_detector import BoundingBoxDetection, PotholeDetectorService
from src.vision.visibility_analyzer import VisibilityAnalysisResult, VisibilityAnalyzerService


class VisionApiService:
    """Coordinates OpenCV Visibility Intelligence and optional YOLO/ONNX pothole inference."""

    def __init__(self, settings: Settings, road_store: RoadDataStore) -> None:
        self._settings = settings
        self._road_store = road_store
        self._visibility = VisibilityAnalyzerService()
        self._weather_classifier = None
        self._weather_model_error: Optional[str] = None
        self._detector: Optional[PotholeDetectorService] = None
        self._model_error: Optional[str] = None
        self._try_load_detector()
        self._try_load_weather_classifier()

    def _try_load_weather_classifier(self) -> None:
        if not self._settings.weather_model_path.exists():
            self._weather_classifier = None
            self._weather_model_error = f"Weather classifier not found at '{self._settings.weather_model_path.name}'."
            return
        try:
            from src.vision.inference import VisibilityInferenceService

            self._weather_classifier = VisibilityInferenceService(model_path=self._settings.weather_model_path)
            self._weather_model_error = None
        except Exception as exc:
            self._weather_classifier = None
            self._weather_model_error = f"Weather classifier failed to initialize: {exc}"

    def _try_load_detector(self) -> None:
        model_path: Path | None = None
        if self._settings.vision_onnx_path.exists():
            model_path = self._settings.vision_onnx_path
        elif self._settings.vision_pt_path.exists():
            model_path = self._settings.vision_pt_path

        if model_path is None:
            self._detector = None
            self._model_error = (
                "No trained pothole detector weights found "
                f"('{self._settings.vision_onnx_path.name}' or '{self._settings.vision_pt_path.name}')."
            )
            return

        try:
            self._detector = PotholeDetectorService(model_path=model_path)
            self._model_error = None
        except Exception as exc:
            self._detector = None
            self._model_error = f"Pothole detector failed to initialize: {exc}"

    @property
    def pothole_model_loaded(self) -> bool:
        return self._detector is not None

    @property
    def weather_classifier(self):
        """The loaded ``VisibilityInferenceService``, or ``None`` when its model file is missing."""
        return self._weather_classifier

    def detect_potholes(self, image_bytes: bytes) -> list[BoundingBoxDetection]:
        """Potholes only. Callers check ``pothole_model_loaded`` first."""
        if self._detector is None:
            raise RuntimeError(self._model_error or "Pothole model weights unavailable.")
        return self._detector.detect_image(image_bytes).hazards

    def analyze(
        self,
        *,
        image_bytes: bytes,
        content_type: str | None,
        er_id: int | None = None,
        lat: float | None = None,
        lon: float | None = None,
    ) -> VisionAnalyzeResponse:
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
        if content_type and content_type not in {"image/jpeg", "image/jpg", "image/png", "image/webp"}:
            raise ApiServiceError(
                status_code=400,
                code="UNSUPPORTED_MEDIA_TYPE",
                message=f"Unsupported image media type '{content_type}'. Use JPEG, PNG, or WebP.",
            )

        if er_id is not None:
            self._road_store.get_by_er_id(int(er_id))

        try:
            vis: VisibilityAnalysisResult = self._visibility.analyze_image(image_bytes)
        except ValueError as exc:
            raise ApiServiceError(
                status_code=400,
                code="INVALID_IMAGE",
                message=str(exc),
            ) from exc

        weather_class = vis.weather_class
        low_vis_index = vis.low_visibility_index
        notes = list(vis.assessment_notes)
        if self._weather_classifier is not None:
            ml_vis = self._weather_classifier.assess_image(image_bytes)
            weather_class = "day_clear" if ml_vis.weather_class.value == "clear" else ml_vis.weather_class.value
            low_vis_index = ml_vis.visibility_score.score
            notes.append(
                f"Weather classified by {self._weather_classifier.model_name} "
                f"(confidence={ml_vis.weather_confidence:.2f}, lighting={ml_vis.lighting.value})."
            )

        # Never fabricate dummy pothole bounding boxes when the detector model is unavailable
        if self._detector is None:
            raise ApiServiceError(
                status_code=503,
                code="VISION_MODEL_UNAVAILABLE",
                message=(
                    "Pothole detection model is not loaded on this server; "
                    "no synthetic detections were generated."
                ),
                details={
                    "reason": self._model_error or "Model weights unavailable.",
                    "visibility_analysis": vis.model_dump(),
                },
            )

        det = self._detector.detect_image(image_bytes)
        return VisionAnalyzeResponse(
            model=VisionModelInfo(
                name="yolov12n-pothole",
                version="2",
                format=det.model_format,
            ),
            pothole_count=det.pothole_count,
            hazards=det.hazards,
            weather_class=weather_class,
            low_visibility_index=low_vis_index,
            visibility_metrics=vis.visibility_metrics,
            inference_latency_ms=det.inference_latency_ms,
            er_id=er_id,
            lat=lat,
            lon=lon,
            assessment_notes=notes,
        )
