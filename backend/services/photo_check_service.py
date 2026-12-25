"""Runs every vision model on one photo and reports each on its own.

A model that is missing or fails is marked ``unavailable``; its place is never filled with a guess.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any, Literal, Optional

from backend.config import Settings
from backend.db.observation_store import ObservationStore
from backend.db.road_store import RoadDataStore
from backend.errors import ApiServiceError
from backend.schemas.observations import (
    DayNightFinding,
    DetectionFinding,
    LowLightFinding,
    PhotoCheckResponse,
    WeatherFinding,
)
from backend.services.nighttime_service import ALLOWED_MEDIA_TYPES, NighttimeHazardApiService
from backend.services.risk_intelligence_service import RiskIntelligenceApiService
from backend.services.vision_service import VisionApiService
from src.risk_engine import CentralRiskAssessment
from src.vision.image_quality import (
    ImageQualityFeatures,
    compute_interpretable_low_visibility_score,
    compute_nighttime_screening_assessment,
    extract_image_quality_features,
)
from src.vision.nighttime_hazard_detector import NighttimeHazardBox

logger = logging.getLogger(__name__)
PhotoSource = Literal["driver", "authority"]
NOT_INSTALLED = "This model is not installed on the server."
FAILED = "This model could not read the photo."


def readings_from_assessment(assessment: CentralRiskAssessment) -> dict[str, Any]:
    """The photo-derived part of a road assessment. Values an official typed in are left out."""
    vis, weather = assessment.visibility_assessment, assessment.weather_assessment
    hazard = assessment.current_hazard_assessment
    readings: dict[str, Any] = {
        "screening_status": vis.low_light_screening.screening_status,
        "pothole_count": hazard.pothole_count if hazard.pothole_detector_status == "evaluated" else None,
        "road_user_count": hazard.nighttime_road_users.detection_count if hazard.nighttime_road_users else None,
    }
    if weather.status == "ml_predicted_unverified":
        readings.update(weather_class=weather.weather_class, weather_confidence=weather.confidence)
    if vis.lighting.status == "ml_predicted_unverified":
        readings.update(day_night=vis.lighting.lighting_class, day_night_confidence=vis.lighting.confidence)
    if vis.opencv_indicators is not None:
        # Scored again from the photo alone, because the assessment's score may use typed-in conditions.
        score = compute_interpretable_low_visibility_score(
            ImageQualityFeatures(**vis.opencv_indicators.model_dump(exclude={"is_certified_visibility_measurement"})),
            weather_class=readings.get("weather_class"),
            weather_confidence=readings.get("weather_confidence") or 0.0,
            lighting=readings.get("day_night"),
        )
        readings.update(low_visibility_index=score.score, visibility_tier=score.tier)
    return readings


class PhotoCheckService:
    """One photo in, one finding per model out."""

    def __init__(
        self,
        settings: Settings,
        road_store: RoadDataStore,
        observations: ObservationStore,
        vision_service: VisionApiService,
        nighttime_service: NighttimeHazardApiService,
        risk_service: RiskIntelligenceApiService,
    ) -> None:
        self._settings = settings
        self._road_store = road_store
        self._observations = observations
        self._vision = vision_service
        self._nighttime = nighttime_service
        self._risk = risk_service

    def _validate(self, image_bytes: bytes, content_type: Optional[str], er_id: Optional[int]) -> None:
        if not image_bytes:
            raise ApiServiceError(status_code=400, code="EMPTY_UPLOAD", message="Uploaded image file is empty.")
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

    def _weather(self, image_bytes: bytes) -> WeatherFinding:
        classifier = self._vision.weather_classifier
        if classifier is None:
            return WeatherFinding(status="unavailable", reason=NOT_INSTALLED)
        try:
            res = classifier.assess_image(image_bytes)
        except Exception:
            logger.exception("Weather classifier failed on an uploaded photo")
            return WeatherFinding(status="unavailable", reason=FAILED)
        return WeatherFinding(
            status="checked",
            weather_class=res.weather_class.value,
            confidence=res.weather_confidence,
            probabilities=res.weather_probabilities,
        )

    def _day_night(self, image_bytes: bytes) -> DayNightFinding:
        classifier = self._risk.day_night_classifier
        if classifier is None:
            return DayNightFinding(status="unavailable", reason=NOT_INSTALLED)
        try:
            res = classifier.classify_image(image_bytes)
        except Exception:
            logger.exception("Day/night classifier failed on an uploaded photo")
            return DayNightFinding(status="unavailable", reason=FAILED)
        return DayNightFinding(status="checked", label=res.lighting_class, confidence=res.confidence)

    def _potholes(self, image_bytes: bytes) -> DetectionFinding:
        if not self._vision.pothole_model_loaded:
            return DetectionFinding(status="unavailable", reason=NOT_INSTALLED)
        try:
            found = self._vision.detect_potholes(image_bytes)
        except Exception:
            logger.exception("Pothole detector failed on an uploaded photo")
            return DetectionFinding(status="unavailable", reason=FAILED)
        boxes = [
            NighttimeHazardBox(**h.model_dump(), hazard_group="surface_defect", source_model="yolov12n-pothole")
            for h in found
        ]
        return DetectionFinding(status="checked", count=len(boxes), detections=boxes)

    def _road_users(self, image_bytes: bytes) -> DetectionFinding:
        """People, vehicles, animals and signals from the general COCO detector."""
        try:
            boxes = self._nighttime.analyze(
                image_bytes=image_bytes, content_type=None, include_pothole=False
            ).detections
        except ApiServiceError as exc:
            if exc.code != "NIGHTTIME_MODEL_UNAVAILABLE":
                raise
            return DetectionFinding(status="unavailable", reason=NOT_INSTALLED)
        except Exception:
            logger.exception("Road-user detector failed on an uploaded photo")
            return DetectionFinding(status="unavailable", reason=FAILED)
        return DetectionFinding(status="checked", count=len(boxes), detections=boxes)

    def check(
        self,
        *,
        image_bytes: bytes,
        content_type: Optional[str],
        source: PhotoSource,
        er_id: Optional[int] = None,
    ) -> PhotoCheckResponse:
        self._validate(image_bytes, content_type, er_id)
        try:
            features = extract_image_quality_features(image_bytes)
        except ValueError as exc:
            raise ApiServiceError(status_code=400, code="INVALID_IMAGE", message=str(exc)) from exc

        weather = self._weather(image_bytes)
        day_night = self._day_night(image_bytes)
        potholes = self._potholes(image_bytes)
        road_users = self._road_users(image_bytes)
        score = compute_interpretable_low_visibility_score(
            features,
            weather_class=weather.weather_class,
            weather_confidence=weather.confidence or 0.0,
            lighting=day_night.label,
        )
        screening = compute_nighttime_screening_assessment(features)
        result = PhotoCheckResponse(
            er_id=er_id,
            image_width=features.orig_width,
            image_height=features.orig_height,
            potholes=potholes,
            road_users=road_users,
            weather=weather,
            day_night=day_night,
            low_light=LowLightFinding(
                screening_status=screening.screening_status,
                nighttime_risk_score=screening.nighttime_risk_score,
                low_visibility_index=score.score,
                visibility_tier=score.tier,
                mean_luminance=features.mean_luminance,
                michelson_contrast=features.michelson_contrast,
                laplacian_var=features.laplacian_var,
                dark_channel_mean=features.dark_channel_mean,
            ),
        )
        self.record(
            image_bytes,
            er_id=er_id,
            source=source,
            readings={
                "day_night": day_night.label,
                "day_night_confidence": day_night.confidence,
                "weather_class": weather.weather_class,
                "weather_confidence": weather.confidence,
                "low_visibility_index": score.score,
                "visibility_tier": score.tier,
                "screening_status": screening.screening_status,
                "pothole_count": potholes.count,
                "road_user_count": road_users.count,
            },
        )
        return result

    def record(self, image_bytes: bytes, *, er_id: Optional[int], source: PhotoSource, readings: dict[str, Any]) -> None:
        """Keep the readings, never the photo. A storage fault must not cost the caller their result."""
        try:
            self._observations.record_photo(
                image_sha256=hashlib.sha256(image_bytes).hexdigest(), er_id=er_id, source=source, readings=readings
            )
        except Exception:
            logger.exception("Could not store the readings of a photo check")

    def record_assessment(self, image_bytes: bytes, assessment: CentralRiskAssessment) -> None:
        """Count a photo that an official scored through the road assessment."""
        self.record(
            image_bytes,
            er_id=assessment.road_segment.ER_ID,
            source="authority",
            readings=readings_from_assessment(assessment),
        )
