"""Unit and integration tests for the centralized Blackspot Zero Risk Intelligence Engine."""

from __future__ import annotations

import secrets
from types import SimpleNamespace
from typing import Any

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.security import AUTHORITY_ROLE, hash_password
from backend.services import build_service_container
from src.risk_engine import (
    AssessmentCompletenessStatus,
    ConfidenceLevel,
    HazardObservationScope,
    LightingClassificationInput,
    LightingSourceType,
    RiskAssessmentInput,
    RiskIntelligenceEngine,
    RiskTier,
    RoadAttributes,
    RoadIdentifiers,
    RoadSafetyPassport,
    RoadSafetyPassportService,
    SpeedEvaluationMode,
    SpeedObservationInput,
    VerifiedWeatherInput,
    WeatherSourceType,
    calculate_current_hazard_assessment,
    calculate_data_confidence,
    calculate_speed_risk,
    calculate_static_road_risk,
    calculate_visibility_assessment,
    calculate_weather_assessment,
)
from src.risk_engine.passport_models import DataCompletenessReport, InterventionRecommendation
from src.vision.image_quality import extract_image_quality_features
from src.vision.pothole_detector import BoundingBoxDetection, PotholeDetectionResult


def _make_passport(
    *,
    er_id: int = 999001,
    passport_risk_score: float | None = 62.5,
    risk_tier: RiskTier = RiskTier.HIGH,
    attrs_overrides: dict[str, Any] | None = None,
    confidence_score: float = 0.90,
    completeness_score: float = 0.95,
    missing_fields: list[str] | None = None,
    unknown_fields: list[str] | None = None,
) -> RoadSafetyPassport:
    base_attrs = dict(
        length_m=1200.0,
        straight_dist_m=800.0,
        sinuosity=1.50,
        n_vertices=35,
        vertex_density_per_km=29.1,
        max_deflection_deg=82.0,
        mean_deflection_deg=18.5,
        sharp_curve_count=4,
        hairpin_count=1,
        min_curve_radius_m=28.0,
        design_speed_kmph=50.0,
        advisory_speed_kmph=25.0,
        speed_geometry_gap_kmph=25.0,
        speed_incompatibility_ratio=0.50,
        osm_highway="unclassified",
        surface_clean="unpaved",
        surface_match_dist_m=5.0,
        surface_dl_preds=2,
        nearest_habitation_m=40.0,
        habitations_250m=3,
        pop_within_250m=950.0,
        edu_pmgsy_250m=1,
        medical_250m=0,
        agro_250m=1,
        transport_admin_250m=1,
        total_facilities_250m=3,
        osm_edu_150m=1,
        school_zone_flag=1,
        centroid_lon=78.65,
        centroid_lat=11.12,
    )
    if attrs_overrides:
        base_attrs.update(attrs_overrides)

    return RoadSafetyPassport(
        identifiers=RoadIdentifiers(
            ER_ID=er_id,
            DRRP_ROAD_="RR(ODR)TEST",
            district_id=550,
            RoadName="Test Rural Ghat Road",
            RoadCatego="RR(ODR)",
            RoadOwner="PR",
            split="test",
        ),
        attributes=RoadAttributes(**base_attrs),
        passport_risk_score=passport_risk_score,
        risk_tier=risk_tier,
        risk_tier_known=(risk_tier != RiskTier.UNKNOWN),
        is_high_or_critical=(risk_tier in {RiskTier.HIGH, RiskTier.CRITICAL}) if risk_tier != RiskTier.UNKNOWN else None,
        safety_classification_note="test",
        contributing_features=[],
        intervention=InterventionRecommendation(
            code="curve_chevron_signs_and_solar_studs",
            title="Curve Chevron Signs & Solar Studs",
            description="Static dataset recommendation",
            is_known=True,
        ),
        data_quality=DataCompletenessReport(
            completeness_score=completeness_score,
            present_fields_count=22,
            total_tracked_fields=24,
            missing_fields=missing_fields or [],
            unknown_or_imputed_fields=unknown_fields or [],
            confidence_score=confidence_score,
            confidence_level=ConfidenceLevel.HIGH if confidence_score >= 0.8 else ConfidenceLevel.MEDIUM,
            confidence_reasons=[],
        ),
    )


def _make_sample_image_bytes(brightness: int = 120) -> bytes:
    img = np.full((180, 240, 3), brightness, dtype=np.uint8)
    cv2.rectangle(img, (30, 50), (200, 150), (max(0, brightness - 40), brightness, min(255, brightness + 30)), -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


# ---------------------------------------------------------------------------
# 1. Static Road-Design Risk Tests
# ---------------------------------------------------------------------------


def test_static_road_risk_high_risk_complete_segment() -> None:
    passport = _make_passport()
    out = calculate_static_road_risk(passport)

    assert out.status == AssessmentCompletenessStatus.ASSESSED
    assert out.score is not None and out.score >= 65.0
    assert out.risk_tier == RiskTier.CRITICAL
    assert out.available_weight_ratio == pytest.approx(1.0)
    assert out.historical_passport_risk_score == pytest.approx(62.5)
    assert out.historical_risk_tier == RiskTier.HIGH
    assert out.missing_or_unknown_factors == []
    assert out.is_accident_probability is False
    assert out.modified_by_single_image is False
    assert len(out.components) == 4


def test_static_road_risk_low_risk_straight_paved_segment() -> None:
    passport = _make_passport(
        passport_risk_score=12.0,
        risk_tier=RiskTier.LOW,
        attrs_overrides=dict(
            sinuosity=1.01,
            sharp_curve_count=0,
            hairpin_count=0,
            min_curve_radius_m=500.0,
            speed_geometry_gap_kmph=0.0,
            speed_incompatibility_ratio=0.0,
            surface_clean="paved",
            school_zone_flag=0,
            pop_within_250m=0.0,
            total_facilities_250m=0,
            nearest_habitation_m=800.0,
        ),
    )
    out = calculate_static_road_risk(passport)

    assert out.status == AssessmentCompletenessStatus.ASSESSED
    assert out.score is not None and out.score < 20.0
    assert out.risk_tier == RiskTier.LOW
    assert out.is_accident_probability is False


def test_static_road_risk_never_treats_missing_or_unknown_as_low_risk() -> None:
    # Surface is 'unknown' and exposure missing -> excluded from denominator, NOT scored 0
    passport = _make_passport(
        passport_risk_score=None,
        risk_tier=RiskTier.UNKNOWN,
        attrs_overrides=dict(
            surface_clean="unknown",
            school_zone_flag=None,
            pop_within_250m=None,
            total_facilities_250m=None,
            nearest_habitation_m=None,
        ),
    )
    out = calculate_static_road_risk(passport)

    assert out.status == AssessmentCompletenessStatus.PARTIAL
    assert out.available_weight_ratio == pytest.approx(0.60)
    assert "surface_condition" in out.missing_or_unknown_factors
    assert "vru_exposure" in out.missing_or_unknown_factors
    surf_comp = next(c for c in out.components if c.name == "surface_condition")
    assert surf_comp.score is None
    assert surf_comp.status == "unknown"
    # Score over remaining high-risk alignment+gap MUST stay high (not diluted by 0s)
    assert out.score is not None and out.score >= 70.0


def test_static_road_risk_all_missing_returns_none_and_unknown() -> None:
    empty_passport = _make_passport(
        passport_risk_score=None,
        risk_tier=RiskTier.UNKNOWN,
        attrs_overrides={
            k: None
            for k in (
                "hairpin_count",
                "sharp_curve_count",
                "min_curve_radius_m",
                "sinuosity",
                "speed_geometry_gap_kmph",
                "speed_incompatibility_ratio",
                "surface_clean",
                "school_zone_flag",
                "pop_within_250m",
                "total_facilities_250m",
                "nearest_habitation_m",
            )
        },
    )
    out = calculate_static_road_risk(empty_passport)

    assert out.score is None
    assert out.risk_tier == RiskTier.UNKNOWN
    assert out.status == AssessmentCompletenessStatus.INSUFFICIENT_DATA
    assert out.available_weight_ratio == 0.0
    assert len(out.missing_or_unknown_factors) == 4


# ---------------------------------------------------------------------------
# 2. Speed-Geometry Compatibility Tests
# ---------------------------------------------------------------------------


def test_speed_risk_missing_telemetry_is_not_safe_or_zero() -> None:
    passport = _make_passport()
    out = calculate_speed_risk(passport)

    assert out.score is None
    assert out.dynamic_speed_available is False
    assert out.evaluation_mode == SpeedEvaluationMode.STATIC_ONLY_NO_TELEMETRY
    assert out.compatibility_status == "UNKNOWN_NO_TELEMETRY"
    # Static design mismatch is still transparently reported
    assert out.has_static_design_mismatch is True
    assert out.static_mismatch_score is not None and out.static_mismatch_score > 60.0
    assert out.category_design_speed_is_legal_limit is False
    assert out.legal_limit_status == "UNAVAILABLE"
    assert out.is_accident_probability is False


def test_speed_risk_dynamic_excess_with_weather_and_unpaved_adjustment() -> None:
    passport = _make_passport(attrs_overrides=dict(surface_clean="unpaved", advisory_speed_kmph=30.0))
    weather = calculate_weather_assessment(
        verified_weather=VerifiedWeatherInput(weather_class="foggy", source_reference="IMD_station_TN")
    )
    lighting = calculate_visibility_assessment(
        lighting_input=LightingClassificationInput(
            lighting_class="night",
            source_type=LightingSourceType.VERIFIED_METADATA,
            is_verified=True,
            source_reference="dashcam_clock_utc",
        )
    ).lighting

    obs = SpeedObservationInput(observed_speed_kmph=45.0, harsh_braking_events_7d=3)
    out = calculate_speed_risk(
        passport,
        speed_observation=obs,
        weather_assessment=weather,
        lighting_assessment=lighting,
    )

    assert out.evaluation_mode == SpeedEvaluationMode.DYNAMIC_TELEMETRY
    assert out.dynamic_speed_available is True
    assert out.weather_adjustment_applied is True
    # 30 * 0.75 (fog) * 0.85 (night) * 0.85 (unpaved) = 16.256 -> floor step 5 -> 15.0 km/h
    assert out.weather_surface_adjusted_advisory_kmph == pytest.approx(15.0)
    assert out.advisory_excess_kmph == pytest.approx(30.0)
    assert out.compatibility_status == "UNSAFE_CRITICAL"
    assert out.score is not None and out.score >= 80.0
    # Category design speed must NEVER become legal speed limit
    assert out.legal_limit_status == "UNAVAILABLE"
    assert out.verified_legal_speed_limit_kmph is None


def test_speed_risk_legal_limit_requires_source() -> None:
    passport = _make_passport(attrs_overrides=dict(surface_clean="paved", advisory_speed_kmph=40.0))
    obs_no_src = SpeedObservationInput(observed_speed_kmph=50.0, verified_legal_speed_limit_kmph=40.0)
    out1 = calculate_speed_risk(passport, speed_observation=obs_no_src)
    assert out1.legal_limit_status == "UNAVAILABLE"
    assert out1.verified_legal_speed_limit_kmph is None

    obs_with_src = SpeedObservationInput(
        observed_speed_kmph=58.0,
        verified_legal_speed_limit_kmph=40.0,
        legal_limit_source="TN_Highways_Gazette_2025",
    )
    out2 = calculate_speed_risk(passport, speed_observation=obs_with_src)
    assert out2.legal_limit_status == "VERIFIED"
    assert out2.legal_limit_excess_kmph == pytest.approx(18.0)
    assert out2.compatibility_status == "UNSAFE_CRITICAL"


def test_speed_risk_unknown_weather_does_not_claim_weather_adjustment() -> None:
    passport = _make_passport(attrs_overrides=dict(surface_clean="paved", advisory_speed_kmph=40.0))
    unknown_weather = calculate_weather_assessment()
    out = calculate_speed_risk(
        passport,
        speed_observation=SpeedObservationInput(observed_speed_kmph=35.0),
        weather_assessment=unknown_weather,
    )
    assert unknown_weather.weather_class == "unknown"
    assert out.weather_adjustment_applied is False
    assert out.compatibility_status == "SAFE"
    assert any("Weather unknown" in r for r in out.reasons)


# ---------------------------------------------------------------------------
# 3. Current Hazard Assessment (Potholes, Nighttime Road Users, Field Reports)
# ---------------------------------------------------------------------------


def test_hazard_assessment_not_provided_vs_model_unavailable() -> None:
    out_none = calculate_current_hazard_assessment()
    assert out_none.status == "unknown_not_assessed"
    assert out_none.pothole_detector_status == "not_provided"
    assert out_none.pothole_count is None
    assert out_none.hazard_risk_score is None
    assert out_none.modifies_historical_road_risk is False

    out_unavail = calculate_current_hazard_assessment(pothole_model_status="model_unavailable")
    assert out_unavail.status == "unknown_not_assessed"
    assert out_unavail.pothole_detector_status == "model_unavailable"
    assert out_unavail.pothole_count is None
    assert out_unavail.hazard_risk_score is None


def test_hazard_assessment_with_actual_pothole_detections_and_nighttime_summary() -> None:
    det_res = PotholeDetectionResult(
        image_source="<bytes>",
        image_width=640,
        image_height=480,
        pothole_count=2,
        hazards=[
            BoundingBoxDetection(
                confidence=0.82,
                bbox_norm=[0.5, 0.7, 0.2, 0.15],
                bbox_xyxy_px=[256.0, 300.0, 384.0, 372.0],
            ),
            BoundingBoxDetection(
                confidence=0.55,
                bbox_norm=[0.2, 0.6, 0.1, 0.1],
                bbox_xyxy_px=[96.0, 264.0, 160.0, 312.0],
            ),
        ],
        inference_latency_ms=14.2,
        model_format="onnx",
        model_path="models/pothole/pothole_detector.onnx",
        conf_threshold=0.25,
        iou_threshold=0.45,
    )
    night_res = SimpleNamespace(
        detection_count=2,
        class_counts={"person": 1, "car": 1},
        conf_threshold=0.25,
        model_provenance=SimpleNamespace(model_name="yolov8n-coco", trained_on_acdc=False),
    )

    out = calculate_current_hazard_assessment(
        pothole_detection_result=det_res,
        nighttime_detection_result=night_res,
        field_hazard_reports_count=1,
        field_hazard_report_types=["pothole"],
    )
    assert out.status == "hazards_detected"
    assert out.observation_scope == HazardObservationScope.COMBINED
    assert out.pothole_count == 2
    assert out.high_confidence_pothole_count == 1
    assert out.max_pothole_confidence == pytest.approx(0.82)
    assert out.total_bbox_area_ratio == pytest.approx(0.04, abs=1e-4)
    assert out.hazard_risk_score is not None and out.hazard_risk_score > 60.0
    assert out.nighttime_road_users is not None
    assert out.nighttime_road_users.trained_on_acdc is False
    assert out.modifies_historical_road_risk is False
    assert out.is_accident_probability is False


def test_hazard_assessment_zero_detected_snapshot_only() -> None:
    det_res = PotholeDetectionResult(
        image_source="<bytes>",
        image_width=640,
        image_height=480,
        pothole_count=0,
        hazards=[],
        inference_latency_ms=11.0,
        model_format="onnx",
        model_path="models/pothole/pothole_detector.onnx",
        conf_threshold=0.25,
        iou_threshold=0.45,
    )
    out = calculate_current_hazard_assessment(pothole_detection_result=det_res)
    assert out.status == "no_hazards_detected_in_observation"
    assert out.pothole_count == 0
    assert out.hazard_risk_score == 0.0
    assert out.observation_scope == HazardObservationScope.SINGLE_IMAGE_SNAPSHOT


# ---------------------------------------------------------------------------
# 4. Weather, Lighting, and OpenCV Visibility Tests
# ---------------------------------------------------------------------------


def test_weather_verified_vs_rf_vs_unavailable() -> None:
    w_unavail = calculate_weather_assessment(weather_model_status="model_unavailable")
    assert w_unavail.status == "unavailable"
    assert w_unavail.weather_class == "unknown"
    assert w_unavail.weather_risk_score is None
    assert w_unavail.advisory_speed_multiplier is None
    assert w_unavail.source_type == WeatherSourceType.NONE

    rf_mock = SimpleNamespace(
        weather_class="foggy",
        weather_confidence=0.91,
        weather_probabilities={"clear": 0.04, "foggy": 0.91, "rainy": 0.05},
        model_name="random_forest",
    )
    w_rf = calculate_weather_assessment(weather_assessment_result=rf_mock)
    assert w_rf.status == "ml_predicted_unverified"
    assert w_rf.weather_class == "foggy"
    assert w_rf.is_verified is False
    assert w_rf.source_type == WeatherSourceType.RANDOM_FOREST_CLASSIFIER
    assert w_rf.advisory_speed_multiplier == pytest.approx(0.75)

    w_ver = calculate_weather_assessment(
        verified_weather=VerifiedWeatherInput(weather_class="rainy", source_reference="IndiaScene365:Day2Rainy/Rainy")
    )
    assert w_ver.status == "verified"
    assert w_ver.is_verified is True
    assert w_ver.source_type == WeatherSourceType.VERIFIED_METADATA
    assert w_ver.confidence == 1.0


def test_visibility_low_light_screening_never_fabricates_verified_night_label() -> None:
    dark_img = _make_sample_image_bytes(brightness=25)
    features = extract_image_quality_features(dark_img)

    vis = calculate_visibility_assessment(image_quality_features=features)
    assert vis.low_light_screening.status == "evaluated"
    assert vis.low_light_screening.screening_status == "likely_nighttime_or_low_light"
    assert vis.low_light_screening.is_verified_night_label is False
    # Lighting MUST remain unknown when no verified metadata or day/night classifier provided
    assert vis.lighting.lighting_class == "unknown"
    assert vis.lighting.status == "unavailable"
    assert vis.lighting.is_verified is False
    assert vis.is_certified_visibility_measurement is False
    assert vis.opencv_indicators is not None
    assert vis.opencv_indicators.is_certified_visibility_measurement is False
    assert vis.visibility_risk_score is not None and 0.0 <= vis.visibility_risk_score <= 100.0
    assert vis.is_accident_probability is False


# ---------------------------------------------------------------------------
# 5. Data Confidence & Single-Image Immutability Tests
# ---------------------------------------------------------------------------


def test_data_confidence_drops_with_missing_streams_and_reaches_high_when_complete() -> None:
    passport = _make_passport(confidence_score=0.95, completeness_score=1.0)
    dark_features = extract_image_quality_features(_make_sample_image_bytes(brightness=40))

    # Minimal (only passport)
    eng_min = RiskIntelligenceEngine()
    a_min = eng_min.assess_segment(passport=passport)
    assert a_min.data_confidence.level == ConfidenceLevel.LOW
    assert len(a_min.data_confidence.missing_streams) == 5

    # Complete verified multi-stream
    det_res = PotholeDetectionResult(
        image_source="<bytes>",
        image_width=240,
        image_height=180,
        pothole_count=1,
        hazards=[
            BoundingBoxDetection(
                confidence=0.80,
                bbox_norm=[0.5, 0.5, 0.1, 0.1],
                bbox_xyxy_px=[108.0, 81.0, 132.0, 99.0],
            )
        ],
        inference_latency_ms=8.0,
        model_format="onnx",
        model_path="mock.onnx",
        conf_threshold=0.25,
        iou_threshold=0.45,
    )
    req_full = RiskAssessmentInput(
        speed_observation=SpeedObservationInput(
            observed_speed_kmph=35.0,
            verified_legal_speed_limit_kmph=40.0,
            legal_limit_source="TN_PWD",
            engineer_approved_advisory_speed_kmph=30.0,
            advisory_approved_by="AE_Trichy",
        ),
        pothole_detection_result=det_res,
        verified_weather=VerifiedWeatherInput(weather_class="clear", source_reference="IMD"),
        lighting_input=LightingClassificationInput(
            lighting_class="night",
            source_type=LightingSourceType.VERIFIED_METADATA,
            is_verified=True,
            source_reference="verified_timestamp",
        ),
        image_quality_features=dark_features,
    )
    a_full = eng_min.assess_segment(req_full, passport=passport)
    assert a_full.data_confidence.overall_score >= 0.80
    assert a_full.data_confidence.level == ConfidenceLevel.HIGH
    assert a_full.data_confidence.missing_streams == []
    assert "opencv_visibility_screening" in a_full.data_confidence.unverified_or_proxy_streams


def test_single_image_upload_never_rewrites_historical_road_risk() -> None:
    passport = _make_passport(passport_risk_score=18.5, risk_tier=RiskTier.LOW)

    class _FakePotholeDetector:
        def detect_image(self, _img: Any) -> PotholeDetectionResult:
            return PotholeDetectionResult(
                image_source="<bytes>",
                image_width=240,
                image_height=180,
                pothole_count=4,
                hazards=[
                    BoundingBoxDetection(
                        confidence=0.90,
                        bbox_norm=[0.3, 0.7, 0.25, 0.2],
                        bbox_xyxy_px=[42.0, 108.0, 102.0, 144.0],
                    )
                    for _ in range(4)
                ],
                inference_latency_ms=10.0,
                model_format="onnx",
                model_path="fake.onnx",
                conf_threshold=0.25,
                iou_threshold=0.45,
            )

    engine = RiskIntelligenceEngine(pothole_detector=_FakePotholeDetector())
    baseline = engine.assess_segment(passport=passport)
    with_img = engine.assess_segment(passport=passport, image_input=_make_sample_image_bytes(brightness=50))

    # Historical passport & static road risk MUST be byte-for-byte identical
    assert with_img.road_risk_score.score == baseline.road_risk_score.score
    assert with_img.road_risk_score.historical_passport_risk_score == pytest.approx(18.5)
    assert with_img.road_risk_score.historical_risk_tier == RiskTier.LOW
    assert with_img.historical_road_risk_modified is False
    assert passport.passport_risk_score == pytest.approx(18.5)
    assert passport.risk_tier == RiskTier.LOW
    # While transient current hazard assessment reflects the 4 detected potholes
    assert with_img.current_hazard_assessment.pothole_count == 4
    assert with_img.current_hazard_assessment.hazard_risk_score is not None
    assert with_img.current_hazard_assessment.hazard_risk_score > 70.0
    # And recommendations surface surface repair assessment
    cats = {item.category.value for item in with_img.recommended_interventions.items}
    assert "surface_damage_repair_assessment" in cats


# ---------------------------------------------------------------------------
# 6. Real Parquet Segment & FastAPI Backend Integration Tests
# ---------------------------------------------------------------------------


def test_engine_end_to_end_with_real_passport_segment() -> None:
    passport_svc = RoadSafetyPassportService.from_parquet()
    engine = RiskIntelligenceEngine(passport_service=passport_svc)
    assessment = engine.assess_segment(
        RiskAssessmentInput(
            er_id=1081846,
            speed_observation=SpeedObservationInput(observed_speed_kmph=52.0),
            budget_inr=150000.0,
        )
    )
    assert assessment.road_segment.ER_ID == 1081846
    assert assessment.road_risk_score.historical_passport_risk_score == pytest.approx(66.06)
    assert assessment.speed_risk_score.dynamic_speed_available is True
    assert assessment.current_hazard_assessment.pothole_count is None
    assert assessment.recommended_interventions.total_recommendations > 0
    assert assessment.recommended_interventions.selected_count is not None
    assert assessment.recommended_interventions.has_illustrative_costs is True
    assert "road_risk_score" in engine.format_assessment(assessment)


def test_backend_risk_intelligence_endpoints(tmp_path) -> None:
    settings = Settings(
        require_login=True,
        sqlite_db_path=tmp_path / "risk_test.db",
        vision_onnx_path=tmp_path / "missing.onnx",
        vision_pt_path=tmp_path / "missing.pt",
        weather_model_path=tmp_path / "missing_weather.joblib",
        day_night_model_path=tmp_path / "missing_day_night.joblib",
    )
    container = build_service_container(settings)
    app = create_app(settings, container=container)

    with TestClient(app) as client:
        # Requires authority auth
        unauth = client.get("/api/roads/1081846/assessment")
        assert unauth.status_code == 401

        password = secrets.token_urlsafe(16)
        container.user_store.create("risk_official", hash_password(password), AUTHORITY_ROLE)
        token = client.post(
            "/api/auth/login",
            json={"username": "risk_official", "password": password},
        ).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 1. GET /api/roads/{id}/assessment
        r_get = client.get("/api/roads/1081846/assessment?observed_speed_kmph=55", headers=headers)
        assert r_get.status_code == 200
        body = r_get.json()
        for key in (
            "road_risk_score",
            "speed_risk_score",
            "current_hazard_assessment",
            "visibility_assessment",
            "weather_assessment",
            "data_confidence",
            "recommended_interventions",
        ):
            assert key in body
        assert body["is_accident_probability"] is False
        assert body["historical_road_risk_modified"] is False
        assert body["road_risk_score"]["historical_passport_risk_score"] == pytest.approx(66.06)
        assert body["speed_risk_score"]["dynamic_speed_available"] is True

        # 2. POST /api/risk/assess
        r_post = client.post(
            "/api/risk/assess",
            json={
                "segment_id": "1081846",
                "verified_weather": {"weather_class": "rainy", "source_reference": "IMD_API"},
                "lighting_input": {
                    "lighting_class": "night",
                    "source_type": "verified_metadata",
                    "is_verified": True,
                    "source_reference": "field_log",
                },
                "budget_inr": 200000.0,
            },
            headers=headers,
        )
        assert r_post.status_code == 200
        b2 = r_post.json()
        assert b2["weather_assessment"]["status"] == "verified"
        assert b2["weather_assessment"]["weather_class"] == "rainy"
        assert b2["visibility_assessment"]["lighting"]["lighting_class"] == "night"
        assert b2["visibility_assessment"]["lighting"]["is_verified"] is True

        # 3. POST /api/roads/{id}/assessment/image (models unavailable -> honest nulls, no crash)
        img_bytes = _make_sample_image_bytes(brightness=30)
        r_img = client.post(
            "/api/roads/1081846/assessment/image",
            files={"file": ("night.png", img_bytes, "image/png")},
            headers=headers,
        )
        assert r_img.status_code == 200
        b3 = r_img.json()
        assert b3["road_risk_score"]["score"] == body["road_risk_score"]["score"]
        assert b3["current_hazard_assessment"]["pothole_detector_status"] == "model_unavailable"
        assert b3["current_hazard_assessment"]["pothole_count"] is None
        assert b3["weather_assessment"]["status"] == "unavailable"
        assert b3["weather_assessment"]["weather_class"] == "unknown"
        assert b3["visibility_assessment"]["low_light_screening"]["status"] == "evaluated"
        assert b3["visibility_assessment"]["lighting"]["lighting_class"] == "unknown"

        # 4. Unknown segment -> 404
        r_404 = client.get("/api/roads/999999999/assessment", headers=headers)
        assert r_404.status_code == 404


def test_day_night_classifier_integration_with_engine() -> None:
    from src.vision.day_night_classifier import DayNightClassifierService

    dn_svc = DayNightClassifierService()
    engine = RiskIntelligenceEngine(day_night_classifier=dn_svc.classify_image)
    passport = _make_passport(passport_risk_score=22.0, risk_tier=RiskTier.LOW)

    dark_img = _make_sample_image_bytes(brightness=20)
    res = engine.assess_segment(passport=passport, image_input=dark_img)
    assert res.visibility_assessment.lighting.lighting_class in {"day", "night"}
    assert res.visibility_assessment.lighting.is_verified is False
    assert res.visibility_assessment.lighting.source_type == LightingSourceType.DAY_NIGHT_CLASSIFIER
    assert res.visibility_assessment.lighting.status == "ml_predicted_unverified"
    assert res.road_risk_score.historical_passport_risk_score == pytest.approx(22.0)
