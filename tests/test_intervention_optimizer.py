"""Unit and integration tests for Module 4: Road Safety Intervention Optimizer."""

from __future__ import annotations

import pytest

from src.interventions import (
    CostBasis,
    CostScheduleEntry,
    DesignRiskInput,
    ExposureInput,
    FeasibilityRating,
    InterventionCategory,
    InterventionOptimizerService,
    OptimizationStrategy,
    RoadAssessmentInput,
    SpeedRiskInput,
    SurfaceDamageInput,
    VisibilityFindingsInput,
    speed_input_from_evaluation,
    surface_input_from_pothole_detection,
)
from src.risk_engine import ConfidenceLevel, RiskTier, RoadSafetyPassportService


@pytest.fixture(scope="module")
def passport_service() -> RoadSafetyPassportService:
    return RoadSafetyPassportService.from_parquet(eager=True)


def _rich_deficient_assessment(er_id: int = 900001) -> RoadAssessmentInput:
    return RoadAssessmentInput(
        er_id=er_id,
        road_name="Test Ghat School Corridor",
        district_id=550,
        design_risk=DesignRiskInput(
            passport_risk_score=72.0,
            risk_tier=RiskTier.CRITICAL,
            length_m=3200.0,
            min_curve_radius_m=18.5,
            sharp_curve_count=8,
            hairpin_count=2,
            sinuosity=1.45,
            design_speed_kmph=50.0,
            advisory_speed_kmph=20.0,
            speed_geometry_gap_kmph=30.0,
            speed_incompatibility_ratio=0.60,
            surface_clean="unpaved",
            road_category="RR(ODR)",
        ),
        speed_risk=SpeedRiskInput(
            observed_speed_kmph=64.0,
            advisory_speed_kmph=20.0,
            excess_speed_kmph=44.0,
            compatibility_status="UNSAFE_CRITICAL",
            harsh_braking_events_7d=5,
            has_speed_geometry_mismatch=True,
        ),
        visibility_findings=VisibilityFindingsInput(
            weather_class="night_foggy",
            low_visibility_index=0.78,
            mean_luminance=38.0,
            faded_sign_detected=True,
            poor_night_lighting=True,
        ),
        surface_damage=SurfaceDamageInput(
            pothole_count=6,
            high_severity_pothole_count=3,
            max_detection_confidence=0.91,
            edge_erosion_detected=True,
            surface_condition="unpaved",
        ),
        exposure=ExposureInput(
            school_zone_flag=1,
            edu_pmgsy_250m=2,
            osm_edu_150m=1,
            nearest_habitation_m=12.0,
            habitations_250m=4,
            pop_within_250m=2150.0,
            total_facilities_250m=5,
            transport_admin_250m=2,
        ),
    )


def test_maps_all_required_engineering_categories() -> None:
    svc = InterventionOptimizerService()
    candidates = svc.recommend_for_road(_rich_deficient_assessment())
    categories = {c.category for c in candidates}

    assert categories == {
        InterventionCategory.SIGNAGE_IMPROVEMENTS,
        InterventionCategory.REFLECTIVE_ROAD_STUDS,
        InterventionCategory.LIGHTING_ASSESSMENT,
        InterventionCategory.SHOULDER_IMPROVEMENT_ASSESSMENT,
        InterventionCategory.JUNCTION_AND_CURVE_SAFETY_REVIEW,
        InterventionCategory.SPEED_MANAGEMENT_MEASURES,
        InterventionCategory.SURFACE_DAMAGE_REPAIR_ASSESSMENT,
    }

    # Priority ranks are contiguous 1..N sorted descending by priority_score
    scores = [c.safety_priority.priority_score for c in candidates]
    assert scores == sorted(scores, reverse=True)
    assert [c.safety_priority.priority_rank for c in candidates] == list(range(1, len(candidates) + 1))

    # Reflective studs on unpaved road must require field study rather than assuming high feasibility
    stud_item = next(c for c in candidates if c.category == InterventionCategory.REFLECTIVE_ROAD_STUDS)
    assert stud_item.engineering_feasibility.feasibility_rating == FeasibilityRating.REQUIRES_FIELD_STUDY


def test_separates_priority_cost_feasibility_and_confidence() -> None:
    svc = InterventionOptimizerService()
    assessment = _rich_deficient_assessment()
    default_recs = svc.recommend_for_road(assessment)

    custom_costs = {
        InterventionCategory.SIGNAGE_IMPROVEMENTS: CostScheduleEntry(
            base_cost_inr=999000.0,
            per_km_cost_inr=0.0,
            is_verified_local_estimate=True,
            cost_source="Salem PWD Schedule of Rates 2026",
        )
    }
    custom_recs = svc.recommend_for_road(assessment, custom_costs=custom_costs)

    def_sign = next(c for c in default_recs if c.category == InterventionCategory.SIGNAGE_IMPROVEMENTS)
    cus_sign = next(c for c in custom_recs if c.category == InterventionCategory.SIGNAGE_IMPROVEMENTS)

    # Cost change must NOT alter safety priority score
    assert cus_sign.safety_priority.priority_score == def_sign.safety_priority.priority_score
    assert def_sign.estimated_cost.is_illustrative is True
    assert def_sign.estimated_cost.cost_basis == CostBasis.ILLUSTRATIVE_PLANNING_ESTIMATE
    assert cus_sign.estimated_cost.is_illustrative is False
    assert cus_sign.estimated_cost.cost_basis == CostBasis.VERIFIED_LOCAL_ESTIMATE
    assert cus_sign.estimated_cost.estimated_cost_inr == pytest.approx(999000.0)


def test_verified_cost_requires_concrete_local_source() -> None:
    with pytest.raises(ValueError, match="concrete local cost_source"):
        CostScheduleEntry(
            base_cost_inr=50000.0,
            is_verified_local_estimate=True,
            cost_source="Illustrative planning estimate",
        )


def test_unknown_inputs_reduce_confidence_and_never_mark_safe() -> None:
    svc = InterventionOptimizerService()
    sparse_unknown = RoadAssessmentInput(
        er_id=900002,
        design_risk=DesignRiskInput(
            passport_risk_score=None,
            risk_tier=RiskTier.UNKNOWN,
            surface_clean="unknown",
        ),
    )
    recs = svc.recommend_for_road(sparse_unknown)
    assert len(recs) >= 1
    first = recs[0]
    assert first.data_confidence.confidence_level == ConfidenceLevel.LOW
    assert "speed_risk_telemetry" in first.data_confidence.missing_or_unknown_inputs
    assert "visibility_findings" in first.data_confidence.missing_or_unknown_inputs
    assert any(
        d.deficiency_code == "ELEVATED_OR_UNKNOWN_PASSPORT_RISK"
        for d in first.safety_priority.driving_deficiencies
    )


def test_module2_and_module3_adapters() -> None:
    speed_in = speed_input_from_evaluation(
        {
            "overall_compatibility": "UNSAFE_CRITICAL",
            "speed_comparison": {
                "observed_speed_kmph": 68.0,
                "compared_advisory_speed_kmph": 25.0,
                "weather_adjusted_excess_kmph": 43.0,
            },
            "speed_geometry_mismatch": {"has_dynamic_speed_mismatch": True},
            "warnings": [{"code": "HIGH_RISK_CURVE_APPROACH"}],
        }
    )
    assert speed_in.compatibility_status == "UNSAFE_CRITICAL"
    assert speed_in.excess_speed_kmph == pytest.approx(43.0)
    assert speed_in.speed_warnings_count == 1

    surf_in = surface_input_from_pothole_detection(
        {
            "pothole_count": 3,
            "hazards": [
                {"confidence": 0.88},
                {"confidence": 0.62},
                {"confidence": 0.79},
            ],
        },
        surface_condition="paved",
    )
    assert surf_in.pothole_count == 3
    assert surf_in.high_severity_pothole_count == 2
    assert surf_in.max_detection_confidence == pytest.approx(0.88)


def test_budget_optimization_constraints_and_edge_cases() -> None:
    svc = InterventionOptimizerService()
    r1 = _rich_deficient_assessment(er_id=900011)
    r2 = RoadAssessmentInput(
        er_id=900012,
        road_name="Village School Connector",
        district_id=404,
        design_risk=DesignRiskInput(
            passport_risk_score=48.0,
            risk_tier=RiskTier.HIGH,
            length_m=1500.0,
            sharp_curve_count=4,
            min_curve_radius_m=32.0,
            speed_geometry_gap_kmph=15.0,
            surface_clean="paved",
        ),
        exposure=ExposureInput(school_zone_flag=1, edu_pmgsy_250m=1, pop_within_250m=750.0),
    )

    # Zero budget selects nothing and defers everything cleanly
    zero_plan = svc.optimize_budget([r1, r2], budget_inr=0.0)
    assert zero_plan.allocated_inr == 0.0
    assert zero_plan.selected_count == 0
    assert zero_plan.deferred_count == zero_plan.total_candidates_evaluated

    # Limited budget with one package per road spreads interventions across both roads
    plan = svc.optimize_budget(
        [r1, r2],
        budget_inr=200000.0,
        strategy=OptimizationStrategy.PRIORITY_GREEDY,
        allow_multiple_per_road=False,
    )
    assert plan.allocated_inr <= 200000.0
    assert plan.remaining_budget_inr == pytest.approx(200000.0 - plan.allocated_inr)
    selected_roads = [a.er_id for a in plan.selected_actions]
    assert len(selected_roads) == len(set(selected_roads))
    assert plan.has_illustrative_costs is True
    assert "Illustrative planning estimate only" in plan.cost_disclaimer

    with pytest.raises(ValueError, match="budget_inr"):
        svc.optimize_budget([r1], budget_inr=-500.0)
    with pytest.raises(ValueError, match="Duplicate RoadAssessmentInput"):
        svc.optimize_budget([r1, r1], budget_inr=100000.0)


def test_integration_real_passport_roads_and_district_plan(
    passport_service: RoadSafetyPassportService,
) -> None:
    svc = InterventionOptimizerService(passport_service=passport_service)

    a1 = svc.build_assessment_from_er_id(
        1081846,
        speed_risk=SpeedRiskInput(
            observed_speed_kmph=55.0,
            advisory_speed_kmph=20.0,
            excess_speed_kmph=35.0,
            compatibility_status="UNSAFE_CRITICAL",
            harsh_braking_events_7d=4,
        ),
        visibility_findings=VisibilityFindingsInput(
            weather_class="night_foggy",
            low_visibility_index=0.72,
            poor_night_lighting=True,
        ),
        surface_damage=SurfaceDamageInput(pothole_count=3, high_severity_pothole_count=1),
    )
    a2 = svc.build_assessment_from_er_id(
        1845258,
        speed_risk=SpeedRiskInput(
            observed_speed_kmph=52.0,
            advisory_speed_kmph=40.0,
            excess_speed_kmph=12.0,
            compatibility_status="UNSAFE_MODERATE",
        ),
    )
    a3 = svc.build_assessment_from_er_id(1087222)

    plan = svc.optimize_budget([a1, a2, a3], budget_inr=300000.0, allow_multiple_per_road=False)
    assert plan.allocated_inr <= 300000.0
    assert plan.selected_count >= 2
    assert len(plan.road_summaries) == 3

    district_plan = svc.optimize_district(district_id=550, budget_inr=250000.0, max_roads=5)
    assert district_plan.allocated_inr <= 250000.0
    assert district_plan.selected_count >= 1
    rendered = svc.format_action_plan(district_plan)
    assert "ILLUSTRATIVE" in rendered
