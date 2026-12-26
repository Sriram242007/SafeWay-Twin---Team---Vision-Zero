"""Centralized Blackspot Zero Risk Intelligence Engine.

Coordinates existing domain modules WITHOUT altering historical road risk or
fabricating missing values:
- Module 1: Road Safety Passport (``RoadSafetyPassportService``)
- Module 2: Speed-Geometry Intelligence (``SegmentEvaluationResult`` or IRC:73 check)
- Module 3: YOLO Pothole Detector (``PotholeDetectorService``)
- Module 3: Random Forest Weather Classifier (``VisibilityInferenceService``)
- Module 3: Day/Night Classifier (optional pluggable callable / verified metadata)
- Module 3: OpenCV Low-Light Screening (``extract_image_quality_features`` + screening)
- Module 4: Intervention Optimizer (``map_deficiencies_to_interventions`` / ``optimize_action_plan``)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Optional, Union

import numpy as np

from src.risk_engine.passport_models import RoadSafetyPassport
from src.risk_engine.passport_service import RoadSafetyPassportService, _record_to_passport
from src.vision.image_quality import (
    ImageQualityFeatures,
    compute_nighttime_screening_assessment,
    extract_image_quality_features,
)

from .risk_calculators import (
    build_explainable_recommendations,
    calculate_current_hazard_assessment,
    calculate_data_confidence,
    calculate_speed_risk,
    calculate_static_road_risk,
    calculate_visibility_assessment,
    calculate_weather_assessment,
)
from .risk_models import (
    CentralRiskAssessment,
    LightingClassificationInput,
    RiskAssessmentInput,
)

ImageInput = Union[bytes, np.ndarray, str]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class RiskIntelligenceEngine:
    """Central orchestrator producing strictly separated, explainable risk assessments."""

    def __init__(
        self,
        passport_service: Optional[RoadSafetyPassportService] = None,
        *,
        pothole_detector: Optional[Any] = None,
        weather_classifier: Optional[Any] = None,
        day_night_classifier: Optional[Callable[[ImageInput], LightingClassificationInput]] = None,
        nighttime_detector: Optional[Any] = None,
    ) -> None:
        self._passport_service = passport_service
        self._pothole_detector = pothole_detector
        self._weather_classifier = weather_classifier
        self._day_night_classifier = day_night_classifier
        self._nighttime_detector = nighttime_detector

    @property
    def passport_service(self) -> Optional[RoadSafetyPassportService]:
        return self._passport_service

    def retrieve_passport(
        self,
        *,
        passport: Optional[RoadSafetyPassport] = None,
        record: Optional[dict[str, Any]] = None,
        er_id: Optional[int] = None,
        drrp_road_id: Optional[str] = None,
    ) -> RoadSafetyPassport:
        """Retrieve a Road Safety Passport from an object, raw record, ER_ID, or DRRP_ROAD_ code."""
        if passport is not None:
            return passport
        if record is not None:
            return _record_to_passport(record, include_geometry=True)
        if self._passport_service is None:
            raise RuntimeError(
                "passport_service is required to retrieve a road segment by ER_ID or DRRP_ROAD_."
            )
        if er_id is not None:
            return self._passport_service.get_by_er_id(int(er_id), include_geometry=True)
        if drrp_road_id is not None:
            matches = self._passport_service.get_by_drrp_road_id(drrp_road_id, include_geometry=True)
            if not matches:
                raise LookupError(f"No road segment found for DRRP_ROAD_='{drrp_road_id}'.")
            return matches[0]
        raise ValueError("Provide one of: passport, record, er_id, or drrp_road_id.")

    def _run_image_modules(
        self,
        image_input: ImageInput,
        request: RiskAssessmentInput,
        *,
        verified_dataset: Optional[str] = None,
        verified_source_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Run available vision modules on a single uploaded image without fabricating outputs."""
        updates: dict[str, Any] = {}

        # 1. OpenCV image-quality features & low-light screening (always deterministic CPU)
        if request.image_quality_features is None:
            features: ImageQualityFeatures = extract_image_quality_features(image_input)
            updates["image_quality_features"] = features
            updates["low_light_screening_result"] = compute_nighttime_screening_assessment(features)

        # 2. YOLO pothole detector (only if loaded; never fabricate detections)
        if request.pothole_detection_result is None:
            if self._pothole_detector is not None:
                try:
                    updates["pothole_detection_result"] = self._pothole_detector.detect_image(image_input)
                    updates["pothole_model_status"] = "evaluated"
                except Exception as exc:
                    updates["pothole_model_status"] = "model_unavailable"
                    updates["pothole_model_note"] = f"Pothole detector failed during inference: {exc}"
            else:
                updates["pothole_model_status"] = "model_unavailable"
                updates["pothole_model_note"] = (
                    "YOLO pothole detector is not loaded; no detections were fabricated."
                )

        # 3. Random Forest weather classifier (only if loaded; never fabricate "clear")
        if request.weather_assessment_result is None and request.verified_weather is None:
            if self._weather_classifier is not None:
                try:
                    updates["weather_assessment_result"] = self._weather_classifier.assess_image(
                        image_input,
                        verified_dataset=verified_dataset,
                        verified_source_id=verified_source_id,
                    )
                    updates["weather_model_status"] = "evaluated"
                except Exception as exc:
                    updates["weather_model_status"] = "model_unavailable"
                    updates["weather_model_note"] = f"Weather classifier failed during inference: {exc}"
            else:
                updates["weather_model_status"] = "model_unavailable"
                updates["weather_model_note"] = (
                    "Random Forest weather classifier artifact is not loaded; weather kept 'unknown'."
                )

        # 4. Day/Night classifier (optional pluggable ML classifier; distinct from OpenCV screening)
        if request.lighting_input is None and self._day_night_classifier is not None:
            try:
                updates["lighting_input"] = self._day_night_classifier(image_input)
            except Exception:
                # Leave lighting unset -> resolved as 'unknown' rather than guessed from brightness
                pass

        # 5. Optional nighttime road-user/obstacle detector
        if request.nighttime_detection_result is None and self._nighttime_detector is not None:
            try:
                verified_lighting = (
                    request.lighting_input.lighting_class
                    if (request.lighting_input and request.lighting_input.is_verified)
                    else None
                )
                updates["nighttime_detection_result"] = self._nighttime_detector.detect_image(
                    image_input,
                    verified_lighting=verified_lighting,
                    include_pothole=False,
                )
            except Exception:
                pass

        return updates

    def assess_segment(
        self,
        request: Optional[RiskAssessmentInput] = None,
        *,
        passport: Optional[RoadSafetyPassport] = None,
        record: Optional[dict[str, Any]] = None,
        er_id: Optional[int] = None,
        drrp_road_id: Optional[str] = None,
        image_input: Optional[ImageInput] = None,
        verified_dataset: Optional[str] = None,
        verified_source_id: Optional[str] = None,
    ) -> CentralRiskAssessment:
        """Produce a complete, strictly separated risk assessment for one road segment.

        A single uploaded image (``image_input``) is evaluated transiently and NEVER
        mutates the underlying ``RoadSafetyPassport`` or historical ``passport_risk_score``.
        """
        req = request or RiskAssessmentInput()
        resolved_passport = self.retrieve_passport(
            passport=passport,
            record=record,
            er_id=er_id if er_id is not None else req.er_id,
            drrp_road_id=drrp_road_id if drrp_road_id is not None else req.drrp_road_id,
        )

        # Snapshot original passport values so callers can audit immutability
        orig_score = resolved_passport.passport_risk_score
        orig_tier = resolved_passport.risk_tier

        # Run vision modules strictly into a copy of request fields
        if image_input is not None:
            vision_updates = self._run_image_modules(
                image_input,
                req,
                verified_dataset=verified_dataset,
                verified_source_id=verified_source_id,
            )
            req = req.model_copy(update=vision_updates)

        # 1. Static road-design risk (NEVER influenced by image_input!)
        road_risk = calculate_static_road_risk(resolved_passport)

        # 2. Weather assessment (strictly separated from lighting)
        weather = calculate_weather_assessment(
            verified_weather=req.verified_weather,
            weather_assessment_result=req.weather_assessment_result,
            weather_model_status=req.weather_model_status,
            weather_model_note=req.weather_model_note,
        )

        # 3. Visibility assessment (lighting + OpenCV screening + image indicators)
        visibility = calculate_visibility_assessment(
            lighting_input=req.lighting_input,
            weather_assessment_result=req.weather_assessment_result,
            weather_assessment=weather,
            image_quality_features=req.image_quality_features,
            low_light_screening_result=req.low_light_screening_result,
            faded_sign_detected=req.faded_sign_detected,
        )

        # 4. Speed-geometry compatibility risk (separate from road-design risk)
        speed_risk = calculate_speed_risk(
            resolved_passport,
            speed_observation=req.speed_observation,
            speed_evaluation_result=req.speed_evaluation_result,
            weather_assessment=weather,
            lighting_assessment=visibility.lighting,
        )

        # 5. Current point-in-time hazard detections
        hazards = calculate_current_hazard_assessment(
            pothole_detection_result=req.pothole_detection_result,
            pothole_model_status=req.pothole_model_status,
            pothole_model_note=req.pothole_model_note,
            nighttime_detection_result=req.nighttime_detection_result,
            field_hazard_reports_count=req.field_hazard_reports_count,
            field_hazard_report_types=req.field_hazard_report_types,
            edge_erosion_detected=req.edge_erosion_detected,
        )

        # 6. Multi-stream data confidence
        confidence = calculate_data_confidence(
            passport=resolved_passport,
            speed_risk=speed_risk,
            hazard_assessment=hazards,
            weather_assessment=weather,
            visibility_assessment=visibility,
        )

        # 7. Explainable recommendations via Module 4 Intervention Optimizer
        recommendations = build_explainable_recommendations(
            passport=resolved_passport,
            speed_risk=speed_risk,
            hazard_assessment=hazards,
            weather_assessment=weather,
            visibility_assessment=visibility,
            data_confidence=confidence,
            custom_costs=req.custom_costs,
            budget_inr=req.budget_inr,
        )

        # Defensive assertion: historical passport risk is untouched
        assert resolved_passport.passport_risk_score == orig_score
        assert resolved_passport.risk_tier == orig_tier

        geom = resolved_passport.geometry
        geometry_summary = {
            "is_present": bool(geom is not None and geom.is_present),
            "is_valid": bool(geom is not None and geom.is_valid),
            "geometry_type": geom.geometry_type if geom is not None else None,
            "num_points": geom.num_points if geom is not None else 0,
            "crs": geom.crs if geom is not None else "EPSG:4326",
            "centroid": geom.centroid if geom is not None else None,
            "length_m": resolved_passport.attributes.length_m,
        }

        return CentralRiskAssessment(
            assessed_at_utc=_utc_now_iso(),
            road_segment=resolved_passport.identifiers,
            geometry_summary=geometry_summary,
            road_risk_score=road_risk,
            speed_risk_score=speed_risk,
            current_hazard_assessment=hazards,
            visibility_assessment=visibility,
            weather_assessment=weather,
            data_confidence=confidence,
            recommended_interventions=recommendations,
        )

    def format_assessment(self, assessment: CentralRiskAssessment) -> str:
        """Render a concise human-readable summary of all 7 separated outputs."""
        rs = assessment.road_segment
        rr = assessment.road_risk_score
        sr = assessment.speed_risk_score
        hz = assessment.current_hazard_assessment
        ws = assessment.weather_assessment
        vs = assessment.visibility_assessment
        dc = assessment.data_confidence
        ri = assessment.recommended_interventions

        lines = [
            f"=== Blackspot Zero Risk Intelligence Engine | ER_ID={rs.ER_ID} ({rs.RoadName or 'UNNAMED'}) ===",
            f"1. road_risk_score           : {rr.score if rr.score is not None else 'N/A'} / 100 (tier={rr.risk_tier.value}, status={rr.status.value}, historical={rr.historical_passport_risk_score}, not_accident_prob={not rr.is_accident_probability})",
            f"2. speed_risk_score          : {sr.score if sr.score is not None else 'N/A'} / 100 (mode={sr.evaluation_mode.value}, compat={sr.compatibility_status}, static_mismatch={sr.static_mismatch_score})",
            f"3. current_hazard_assessment : {hz.status} (scope={hz.observation_scope.value}, pothole_count={hz.pothole_count}, detector={hz.pothole_detector_status}, hazard_score={hz.hazard_risk_score})",
            f"4. visibility_assessment     : {vs.visibility_risk_score if vs.visibility_risk_score is not None else 'N/A'} / 100 (tier={vs.visibility_tier}, lighting={vs.lighting.lighting_class} [{vs.lighting.status}], screening={vs.low_light_screening.screening_status})",
            f"5. weather_assessment        : {ws.weather_class} (status={ws.status}, source={ws.source_type.value}, risk_score={ws.weather_risk_score})",
            f"6. data_confidence           : {dc.overall_score:.2f} ({dc.level.value.upper()}) | missing={dc.missing_streams}",
            f"7. recommended_interventions : {ri.total_recommendations} recommendation(s), {len(ri.missing_evidence_actions)} evidence-gap action(s)",
        ]
        return "\n".join(lines)
