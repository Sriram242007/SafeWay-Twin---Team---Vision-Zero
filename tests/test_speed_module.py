"""Unit and scenario tests for Module 2: Speed–Geometry Intelligence."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from src.speed import (
    AdvisoryCertificationStatus,
    CompatibilityStatus,
    LegalLimitStatus,
    PassportSpeedRepository,
    ReferenceSpeedType,
    RouteWarningEngine,
    SegmentSpeedProfile,
    SpeedAnalyzer,
    SpeedProfileRegistry,
    SpeedProfileZone,
    TelemetryPoint,
    TravelDirection,
    WarningConfig,
    WarningSeverity,
    WarningType,
    WeatherCondition,
    simulate_route,
)

# Real ER_IDs from validated data/processed/road_safety_passport/tn_road_safety_passport_full.parquet
STRAIGHT_ER_ID = 1061566  # Vadagal- Kodamurutty Road (length=2962.74m, sharp=0, gap=0, adv=40)
SHARP_CURVE_ER_ID = 1044404  # Melarasampattu Road to Kathari Kuppam (length=2388.92m, sharp=7, minR=10m, adv=15)
HAIRPIN_ER_ID = 1722807  # Elangadambanoor kothamangalam Road (length=2463.6m, sharp=17, hairpin=2, adv=20)


@pytest.fixture(scope="module")
def sample_repo() -> PassportSpeedRepository:
    """Fast fixture loading the 3 real Road Safety Passport segments."""
    return PassportSpeedRepository.from_er_ids([STRAIGHT_ER_ID, SHARP_CURVE_ER_ID, HAIRPIN_ER_ID])


def test_scenario_1_safe_straight_road(sample_repo: PassportSpeedRepository) -> None:
    """Scenario 1: Safe straight road produces zero warnings and never invents a legal limit."""
    analyzer = SpeedAnalyzer(repository=sample_repo)
    engine = RouteWarningEngine(analyzer=analyzer)

    sim = simulate_route(
        engine=engine,
        er_ids=[STRAIGHT_ER_ID],
        speed_kmph=30.0,
        step_distance_m=200.0,
        scenario_name="safe_straight_road",
    )

    assert sim.total_waypoints > 5
    assert sim.total_warnings == 0
    assert sim.legal_limit_violations == 0
    assert sim.advisory_violations == 0
    assert sim.high_risk_curve_approaches_count == 0
    assert all(wp.compatibility_status == CompatibilityStatus.SAFE for wp in sim.waypoints)
    assert all(wp.verified_legal_speed_limit_kmph is None for wp in sim.waypoints)
    assert all(wp.is_advisory_officially_certified is False for wp in sim.waypoints)

    payload = json.loads(sim.model_dump_json())
    assert payload["scenario_name"] == "safe_straight_road"
    assert payload["warning_events"] == []


def test_scenario_2_approaching_sharp_curve(sample_repo: PassportSpeedRepository) -> None:
    """Scenario 2: Vehicle approaching sharp curves triggers advance warnings with reasons & uncertified tag."""
    analyzer = SpeedAnalyzer(repository=sample_repo)
    engine = RouteWarningEngine(analyzer=analyzer)

    sim = simulate_route(
        engine=engine,
        er_ids=[SHARP_CURVE_ER_ID],
        speed_kmph=48.0,  # > 40 km/h category design speed and >> 15 km/h curve advisory
        step_distance_m=40.0,
        scenario_name="approaching_sharp_curve",
    )

    assert sim.total_warnings > 0
    assert sim.high_risk_curve_approaches_count > 0
    assert sim.advisory_violations > 0
    # Guardrail: category design speed (40 km/h) must NOT be treated as a legal speed limit!
    assert sim.legal_limit_violations == 0

    warnings_json = json.loads(engine.warnings_to_json(sim.warning_events))
    assert len(warnings_json) == sim.total_warnings

    curve_warnings = [
        w for w in sim.warning_events if w.warning_type == WarningType.HIGH_RISK_CURVE_APPROACH
    ]
    assert len(curve_warnings) > 0
    for w in curve_warnings:
        assert len(w.reasons) >= 1
        assert w.distance_to_hazard_m is not None
        assert w.is_reference_officially_certified is False
        assert w.reference_speed_type == ReferenceSpeedType.ESTIMATED_CURVE_ADVISORY_UNCERTIFIED

    mismatch_warnings = [
        w for w in sim.warning_events if w.warning_type == WarningType.SPEED_GEOMETRY_MISMATCH
    ]
    assert len(mismatch_warnings) > 0
    assert any("Static road-design mismatch" in r for w in mismatch_warnings for r in w.reasons)


def test_scenario_3_exceeding_verified_speed_limit(sample_repo: PassportSpeedRepository) -> None:
    """Scenario 3: Vehicle exceeding a verified legal limit & engineer-approved advisory emits structured JSON."""
    registry = SpeedProfileRegistry(
        [
            SegmentSpeedProfile(
                er_id=STRAIGHT_ER_ID,
                verified_legal_speed_limit_kmph=40.0,
                legal_limit_verified=True,
                legal_limit_source="TN_HIGHWAYS_GAZETTE_2025",
                engineer_approved_advisory_speed_kmph=35.0,
                advisory_approved_by="PWD_DISTRICT_ENGINEER",
            )
        ]
    )
    analyzer = SpeedAnalyzer(repository=sample_repo, profile_registry=registry)
    engine = RouteWarningEngine(analyzer=analyzer)

    sim = simulate_route(
        engine=engine,
        er_ids=[STRAIGHT_ER_ID],
        speed_kmph=62.0,
        step_distance_m=250.0,
        scenario_name="exceeding_verified_speed_limit",
    )

    assert sim.legal_limit_violations > 0
    assert sim.advisory_violations > 0

    legal_warnings = [
        w for w in sim.warning_events if w.warning_type == WarningType.LEGAL_SPEED_LIMIT_EXCEEDED
    ]
    assert len(legal_warnings) > 0
    for lw in legal_warnings:
        assert lw.severity == WarningSeverity.CRITICAL  # 62 - 40 = 22 >= 15
        assert lw.reference_speed_kmph == 40.0
        assert lw.excess_speed_kmph == 22.0
        assert lw.reference_speed_type == ReferenceSpeedType.VERIFIED_LEGAL_LIMIT
        assert lw.is_reference_officially_certified is True
        assert any("TN_HIGHWAYS_GAZETTE_2025" in r for r in lw.reasons)

    adv_warnings = [w for w in sim.warning_events if w.warning_type == WarningType.ADVISORY_SPEED_EXCEEDED]
    assert len(adv_warnings) > 0
    assert adv_warnings[0].reference_speed_type == ReferenceSpeedType.ENGINEER_APPROVED_ADVISORY
    assert adv_warnings[0].is_reference_officially_certified is True

    parsed = json.loads(sim.model_dump_json())
    assert parsed["legal_limit_violations"] == len(legal_warnings)


def test_guardrails_never_invent_legal_limits_or_certify_estimates(sample_repo: PassportSpeedRepository) -> None:
    """Verify negative constraints at schema and analyzer levels."""
    with pytest.raises(ValidationError):
        SegmentSpeedProfile(
            er_id=STRAIGHT_ER_ID,
            verified_legal_speed_limit_kmph=50.0,
            legal_limit_verified=False,  # Invalid: unverified legal limit
            legal_limit_source="GUESS",
        )

    with pytest.raises(ValidationError):
        SegmentSpeedProfile(
            er_id=STRAIGHT_ER_ID,
            engineer_approved_advisory_speed_kmph=30.0,
            advisory_approved_by=None,  # Invalid: missing approver
        )

    analyzer = SpeedAnalyzer(repository=sample_repo)
    profile = analyzer.get_road_geometry_profile(HAIRPIN_ER_ID)
    assert profile.category_design_speed_is_legal_limit is False
    assert profile.passport_advisory_is_officially_certified is False
    assert len(profile.curve_hazards) > 0
    assert all(ch.is_advisory_officially_certified is False for ch in profile.curve_hazards)

    # Even at 90 km/h on a road without a verified legal limit, legal_limit_status stays UNAVAILABLE
    road_pt = profile.coordinates_wgs84[0]
    res = analyzer.evaluate(
        TelemetryPoint(lat=road_pt[1], lon=road_pt[0], observed_speed_kmph=90.0, er_id=HAIRPIN_ER_ID)
    )
    assert res.speed_comparison.legal_limit_status == LegalLimitStatus.UNAVAILABLE
    assert res.speed_comparison.verified_legal_speed_limit_kmph is None
    assert res.speed_comparison.exceeds_verified_legal_limit is None
    assert res.speed_comparison.advisory_speed_certification == AdvisoryCertificationStatus.ESTIMATED_UNCERTIFIED
    assert res.speed_comparison.is_advisory_officially_certified is False


def test_segment_speed_profile_zones_and_weather_adjustment(sample_repo: PassportSpeedRepository) -> None:
    """Verify sub-segment chainage speed zones and rainy weather advisory reduction."""
    registry = SpeedProfileRegistry(
        [
            SegmentSpeedProfile(
                er_id=STRAIGHT_ER_ID,
                zones=[
                    SpeedProfileZone(
                        zone_id="village-school-zone",
                        start_chainage_m=500.0,
                        end_chainage_m=900.0,
                        verified_legal_speed_limit_kmph=30.0,
                        legal_limit_verified=True,
                        legal_limit_source="SCHOOL_ZONE_ORDER_2025",
                        engineer_approved_advisory_speed_kmph=25.0,
                        advisory_approved_by="DE_RURAL_ROADS",
                    )
                ],
            )
        ]
    )
    analyzer = SpeedAnalyzer(repository=sample_repo, profile_registry=registry)
    profile = analyzer.get_road_geometry_profile(STRAIGHT_ER_ID)
    pt = profile.coordinates_wgs84[0]

    # Outside zone (chainage 100m): no legal limit
    out_res = analyzer.evaluate(
        TelemetryPoint(lat=pt[1], lon=pt[0], observed_speed_kmph=35.0, er_id=STRAIGHT_ER_ID, chainage_m=100.0)
    )
    assert out_res.speed_comparison.legal_limit_status == LegalLimitStatus.UNAVAILABLE

    # Inside zone (chainage 700m) + rainy weather
    in_res = analyzer.evaluate(
        TelemetryPoint(
            lat=pt[1],
            lon=pt[0],
            observed_speed_kmph=35.0,
            er_id=STRAIGHT_ER_ID,
            chainage_m=700.0,
            weather_condition=WeatherCondition.RAINY,
        )
    )
    assert in_res.speed_comparison.legal_limit_status == LegalLimitStatus.VERIFIED
    assert in_res.speed_comparison.verified_legal_speed_limit_kmph == 30.0
    assert in_res.speed_comparison.exceeds_verified_legal_limit is True
    assert in_res.speed_comparison.weather_adjusted_advisory_speed_kmph < 25.0
    assert in_res.api_evaluate_payload["matched_er_id"] == STRAIGHT_ER_ID


def test_configurable_warning_system_and_gps_map_matching(sample_repo: PassportSpeedRepository) -> None:
    """Verify configurable warning toggles and STRtree GPS map-matching without er_id."""
    cfg = WarningConfig(
        enable_mismatch_warnings=False,
        enable_advisory_warnings=False,
        advisory_warning_excess_kmph=25.0,
    )
    analyzer = SpeedAnalyzer(repository=sample_repo, config=cfg)
    engine = RouteWarningEngine(analyzer=analyzer, config=cfg)

    profile = analyzer.get_road_geometry_profile(SHARP_CURVE_ER_ID)
    mid_coord = profile.coordinates_wgs84[len(profile.coordinates_wgs84) // 2]

    # No er_id supplied -> map-matched via STRtree in EPSG:32644
    res = engine.evaluate_point(
        TelemetryPoint(
            lat=mid_coord[1],
            lon=mid_coord[0],
            observed_speed_kmph=50.0,
            direction=TravelDirection.FORWARD,
        )
    )
    assert res.matched_er_id == SHARP_CURVE_ER_ID
    assert res.snap_distance_m < 5.0
    # Toggled-off warning types must not appear
    assert all(
        w.warning_type not in (WarningType.SPEED_GEOMETRY_MISMATCH, WarningType.ADVISORY_SPEED_EXCEEDED)
        for w in res.warnings
    )
