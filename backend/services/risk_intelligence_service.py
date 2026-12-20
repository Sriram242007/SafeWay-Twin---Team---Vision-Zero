"""Application service wiring the centralized RiskIntelligenceEngine into FastAPI."""

from __future__ import annotations

import logging
from typing import Literal, Optional

from backend.config import Settings
from backend.db.hazard_store import HazardReportStore
from backend.db.road_store import RoadDataStore
from backend.errors import ApiServiceError
from backend.schemas.risk import RiskAssessRequest
from backend.services.nighttime_service import NighttimeHazardApiService
from backend.services.road_service import parse_segment_identifier
from backend.services.speed_service import SpeedApiService
from backend.services.vision_service import VisionApiService
from src.risk_engine import (
    CentralRiskAssessment,
    LightingClassificationInput,
    LightingSourceType,
    RiskAssessmentInput,
    RiskIntelligenceEngine,
    SpeedObservationInput,
    VerifiedWeatherInput,
)
from src.risk_engine.passport_service import _record_to_passport
from src.speed.schemas import TelemetryPoint, TravelDirection, WeatherCondition as SpeedWeatherCondition

logger = logging.getLogger(__name__)
ALLOWED_MEDIA_TYPES = frozenset({"image/jpeg", "image/jpg", "image/png", "image/webp"})


def _map_speed_weather(
    verified_weather: Optional[VerifiedWeatherInput],
    lighting_input: Optional[LightingClassificationInput],
) -> SpeedWeatherCondition:
    w = verified_weather.weather_class if (verified_weather and verified_weather.is_verified) else None
    l = lighting_input.lighting_class if lighting_input else None
    if l == "night":
        if w == "rainy":
            return SpeedWeatherCondition.NIGHT_RAINY
        if w == "foggy":
            return SpeedWeatherCondition.NIGHT_FOGGY
        return SpeedWeatherCondition.NIGHT
    if w == "rainy":
        return SpeedWeatherCondition.RAINY
    if w == "foggy":
        return SpeedWeatherCondition.FOGGY
    return SpeedWeatherCondition.DAY_CLEAR


class RiskIntelligenceApiService:
    """Thin FastAPI adapter over ``src.risk_engine.RiskIntelligenceEngine``."""

    def __init__(
        self,
        settings: Settings,
        road_store: RoadDataStore,
        hazard_store: HazardReportStore,
        speed_service: SpeedApiService,
        vision_service: VisionApiService,
        nighttime_service: NighttimeHazardApiService,
    ) -> None:
        self._settings = settings
        self._road_store = road_store
        self._hazard_store = hazard_store
        self._speed_service = speed_service
        self._vision_service = vision_service
        self._nighttime_service = nighttime_service
        self._day_night_classifier = None
        if settings.day_night_model_path.exists():
            try:
                from src.vision.day_night_classifier import DayNightClassifierService

                self._day_night_classifier = DayNightClassifierService(settings.day_night_model_path)
            except Exception:
                logger.exception("Day/night classifier file exists but could not be loaded")
                self._day_night_classifier = None

    @property
    def day_night_classifier(self):
        """The loaded ``DayNightClassifierService``, or ``None`` when its model file is missing."""
        return self._day_night_classifier

    def _build_engine(self, *, include_nighttime: bool = False) -> RiskIntelligenceEngine:
        """Build engine reusing already-loaded detector/classifier instances (no extra model loads)."""
        night_det = None
        if include_nighttime and self._nighttime_service._detector is not None:  # noqa: SLF001
            night_det = self._nighttime_service._detector  # noqa: SLF001
        dn_fn = self._day_night_classifier.classify_image if self._day_night_classifier is not None else None
        return RiskIntelligenceEngine(
            pothole_detector=self._vision_service._detector,  # noqa: SLF001
            weather_classifier=self._vision_service._weather_classifier,  # noqa: SLF001
            day_night_classifier=dn_fn,
            nighttime_detector=night_det,
        )

    def _resolve_passport_and_hazards(
        self,
        segment_id: str,
        *,
        include_field_hazards: bool = True,
    ):
        parsed_id = parse_segment_identifier(segment_id)
        matches = self._road_store.lookup(parsed_id)
        record = matches[0]
        passport = _record_to_passport(record, include_geometry=True)
        er_id = passport.identifiers.ER_ID

        hazard_count: Optional[int] = None
        hazard_types: list[str] = []
        if include_field_hazards:
            reports = self._hazard_store.list_reports(er_id=er_id, limit=100)
            hazard_count = self._hazard_store.count_for_segment(er_id)
            hazard_types = sorted({str(r.get("hazard_type", "unknown")) for r in reports})

        return passport, hazard_count, hazard_types

    def _evaluate_speed_if_possible(
        self,
        passport,
        speed_obs: Optional[SpeedObservationInput],
        verified_weather: Optional[VerifiedWeatherInput],
        lighting_input: Optional[LightingClassificationInput],
    ):
        if speed_obs is None:
            return None
        # Only delegate to SpeedApiService when segment has centroid/geometry coordinates
        # AND no verified legal/engineer override was passed (otherwise calculator uses overrides).
        if (
            speed_obs.verified_legal_speed_limit_kmph is not None
            or speed_obs.engineer_approved_advisory_speed_kmph is not None
        ):
            return None
        lat = passport.attributes.centroid_lat
        lon = passport.attributes.centroid_lon
        if lat is None or lon is None:
            return None
        try:
            telemetry = TelemetryPoint(
                lat=float(lat),
                lon=float(lon),
                observed_speed_kmph=speed_obs.observed_speed_kmph,
                er_id=passport.identifiers.ER_ID,
                direction=TravelDirection(speed_obs.direction),
                weather_condition=_map_speed_weather(verified_weather, lighting_input),
                chainage_m=speed_obs.chainage_m,
                timestamp_utc=speed_obs.timestamp_utc,
            )
            return self._speed_service.observe(telemetry)
        except Exception:
            return None

    def assess_json(self, req: RiskAssessRequest) -> CentralRiskAssessment:
        """Execute centralized risk assessment from JSON inputs (no image upload)."""
        passport, hazard_count, hazard_types = self._resolve_passport_and_hazards(
            req.segment_id,
            include_field_hazards=req.include_field_hazards,
        )
        speed_eval = self._evaluate_speed_if_possible(
            passport,
            req.speed_observation,
            req.verified_weather,
            req.lighting_input,
        )
        engine_input = RiskAssessmentInput(
            er_id=passport.identifiers.ER_ID,
            speed_observation=req.speed_observation,
            speed_evaluation_result=speed_eval,
            pothole_detection_result=req.pothole_detection_result,
            field_hazard_reports_count=hazard_count,
            field_hazard_report_types=hazard_types,
            verified_weather=req.verified_weather,
            lighting_input=req.lighting_input,
            faded_sign_detected=req.faded_sign_detected,
            edge_erosion_detected=req.edge_erosion_detected,
            budget_inr=req.budget_inr,
        )
        return self._build_engine().assess_segment(engine_input, passport=passport)

    def assess_query(
        self,
        segment_id: str,
        *,
        observed_speed_kmph: Optional[float] = None,
        direction: Literal["forward", "reverse"] = "forward",
        chainage_m: Optional[float] = None,
        weather_class: Optional[Literal["clear", "foggy", "rainy"]] = None,
        weather_source: Optional[str] = None,
        lighting_class: Optional[Literal["day", "night", "unknown"]] = None,
        lighting_source: Optional[str] = None,
        budget_inr: Optional[float] = None,
    ) -> CentralRiskAssessment:
        """Convenience GET wrapper constructing a ``RiskAssessRequest`` from query params."""
        speed_obs = (
            SpeedObservationInput(
                observed_speed_kmph=observed_speed_kmph,
                direction=direction,
                chainage_m=chainage_m,
            )
            if observed_speed_kmph is not None
            else None
        )
        verified_weather = (
            VerifiedWeatherInput(
                weather_class=weather_class,
                source_reference=weather_source.strip(),
                is_verified=True,
            )
            if (weather_class is not None and weather_source and weather_source.strip())
            else None
        )
        lighting_in = (
            LightingClassificationInput(
                lighting_class=lighting_class,
                source_type=LightingSourceType.VERIFIED_METADATA,
                is_verified=bool(lighting_source and lighting_source.strip() and lighting_class != "unknown"),
                source_reference=lighting_source.strip() if lighting_source else None,
            )
            if lighting_class is not None
            else None
        )
        return self.assess_json(
            RiskAssessRequest(
                segment_id=segment_id,
                speed_observation=speed_obs,
                verified_weather=verified_weather,
                lighting_input=lighting_in,
                budget_inr=budget_inr,
            )
        )

    def assess_with_image(
        self,
        segment_id: str,
        *,
        image_bytes: bytes,
        content_type: Optional[str],
        observed_speed_kmph: Optional[float] = None,
        direction: Literal["forward", "reverse"] = "forward",
        chainage_m: Optional[float] = None,
        weather_class: Optional[Literal["clear", "foggy", "rainy"]] = None,
        weather_source: Optional[str] = None,
        lighting_class: Optional[Literal["day", "night", "unknown"]] = None,
        lighting_source: Optional[str] = None,
        budget_inr: Optional[float] = None,
        include_nighttime: bool = False,
    ) -> CentralRiskAssessment:
        """Assess a segment with a single uploaded image without rewriting historical road risk."""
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

        passport, hazard_count, hazard_types = self._resolve_passport_and_hazards(segment_id)
        speed_obs = (
            SpeedObservationInput(
                observed_speed_kmph=observed_speed_kmph,
                direction=direction,
                chainage_m=chainage_m,
            )
            if observed_speed_kmph is not None
            else None
        )
        verified_weather = (
            VerifiedWeatherInput(
                weather_class=weather_class,
                source_reference=weather_source.strip(),
                is_verified=True,
            )
            if (weather_class is not None and weather_source and weather_source.strip())
            else None
        )
        lighting_in = (
            LightingClassificationInput(
                lighting_class=lighting_class,
                source_type=LightingSourceType.VERIFIED_METADATA,
                is_verified=bool(lighting_source and lighting_source.strip() and lighting_class != "unknown"),
                source_reference=lighting_source.strip() if lighting_source else None,
            )
            if lighting_class is not None
            else None
        )

        speed_eval = self._evaluate_speed_if_possible(passport, speed_obs, verified_weather, lighting_in)
        engine_input = RiskAssessmentInput(
            er_id=passport.identifiers.ER_ID,
            speed_observation=speed_obs,
            speed_evaluation_result=speed_eval,
            field_hazard_reports_count=hazard_count,
            field_hazard_report_types=hazard_types,
            verified_weather=verified_weather,
            lighting_input=lighting_in,
            budget_inr=budget_inr,
        )
        try:
            return self._build_engine(include_nighttime=include_nighttime).assess_segment(
                engine_input,
                passport=passport,
                image_input=image_bytes,
            )
        except ValueError as exc:
            raise ApiServiceError(
                status_code=400,
                code="INVALID_IMAGE",
                message=str(exc),
            ) from exc
