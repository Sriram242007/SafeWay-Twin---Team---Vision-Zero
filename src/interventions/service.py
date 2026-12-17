"""High-level Module 4 service integrating Passport, Speed, Vision, and Cost inputs."""

from __future__ import annotations

from typing import Any, Mapping, Optional

from src.risk_engine.passport_service import RoadSafetyPassportService

from .mapper import (
    detect_road_deficiencies,
    map_deficiencies_to_interventions,
    speed_input_from_evaluation,
    surface_input_from_pothole_detection,
)
from .models import (
    ActionPlanResult,
    CandidateIntervention,
    CostScheduleEntry,
    ExposureInput,
    InterventionCategory,
    OptimizationStrategy,
    RoadAssessmentInput,
    SpeedRiskInput,
    SurfaceDamageInput,
    VisibilityFindingsInput,
)
from .optimizer import optimize_action_plan


class InterventionOptimizerService:
    """Service layer for deficiency-to-inspection mapping and budget-aware action planning."""

    def __init__(
        self,
        passport_service: Optional[RoadSafetyPassportService] = None,
        default_custom_costs: Optional[Mapping[InterventionCategory, CostScheduleEntry]] = None,
    ) -> None:
        self._passport_service = passport_service
        self._default_custom_costs = dict(default_custom_costs) if default_custom_costs else None

    @property
    def passport_service(self) -> Optional[RoadSafetyPassportService]:
        """Optional Module 1 Road Safety Passport service used for ER_ID/district enrichment."""
        return self._passport_service

    def build_assessment_from_er_id(
        self,
        er_id: int,
        *,
        speed_risk: Optional[SpeedRiskInput] = None,
        speed_evaluation_result: Any = None,
        visibility_findings: Optional[VisibilityFindingsInput] = None,
        surface_damage: Optional[SurfaceDamageInput] = None,
        pothole_detection_result: Any = None,
        exposure_override: Optional[ExposureInput] = None,
    ) -> RoadAssessmentInput:
        """Assemble a ``RoadAssessmentInput`` using Module 1 Passport data and live findings."""
        if self._passport_service is None:
            raise RuntimeError(
                "passport_service is not configured; pass a RoadSafetyPassportService or supply RoadAssessmentInput directly."
            )

        passport = self._passport_service.get_by_er_id(er_id, include_geometry=True)
        resolved_speed = speed_risk
        if resolved_speed is None and speed_evaluation_result is not None:
            resolved_speed = speed_input_from_evaluation(speed_evaluation_result)

        resolved_surface = surface_damage
        if resolved_surface is None and pothole_detection_result is not None:
            resolved_surface = surface_input_from_pothole_detection(
                pothole_detection_result,
                surface_condition=passport.attributes.surface_clean,
            )

        return RoadAssessmentInput(
            er_id=passport.identifiers.ER_ID,
            passport=passport,
            speed_risk=resolved_speed,
            visibility_findings=visibility_findings,
            surface_damage=resolved_surface,
            exposure=exposure_override,
        )

    def recommend_for_road(
        self,
        assessment: RoadAssessmentInput,
        *,
        custom_costs: Optional[Mapping[InterventionCategory, CostScheduleEntry]] = None,
    ) -> list[CandidateIntervention]:
        """Map deficiencies on a single road segment to ranked engineering recommendations."""
        costs = custom_costs if custom_costs is not None else self._default_custom_costs
        return map_deficiencies_to_interventions(assessment, custom_costs=costs)

    def optimize_budget(
        self,
        assessments: list[RoadAssessmentInput],
        budget_inr: float,
        *,
        custom_costs: Optional[Mapping[InterventionCategory, CostScheduleEntry]] = None,
        strategy: OptimizationStrategy = OptimizationStrategy.KNAPSACK_PRIORITY,
        allow_multiple_per_road: bool = True,
    ) -> ActionPlanResult:
        """Generate a budget-aware candidate action plan across evaluated road segments."""
        costs = custom_costs if custom_costs is not None else self._default_custom_costs
        return optimize_action_plan(
            assessments,
            budget_inr,
            custom_costs=costs,
            strategy=strategy,
            allow_multiple_per_road=allow_multiple_per_road,
        )

    def optimize_district(
        self,
        district_id: int,
        budget_inr: float,
        *,
        risk_tier: str | list[str] | None = ("critical", "high"),
        max_roads: int = 25,
        custom_costs: Optional[Mapping[InterventionCategory, CostScheduleEntry]] = None,
        strategy: OptimizationStrategy = OptimizationStrategy.KNAPSACK_PRIORITY,
        allow_multiple_per_road: bool = True,
    ) -> ActionPlanResult:
        """Fetch top-risk segments for a district from Module 1 and build a budget-aware plan."""
        if self._passport_service is None:
            raise RuntimeError("passport_service is required to query district segments.")

        page = self._passport_service.filter_passports(
            district_id=district_id,
            risk_tier=risk_tier,
            limit=max(1, max_roads * 4),
            offset=0,
            include_geometry=True,
        )
        if not page.items:
            raise ValueError(
                f"No road segments found for district_id={district_id} with risk_tier={risk_tier!r}."
            )

        sorted_passports = sorted(
            page.items,
            key=lambda p: (-(p.passport_risk_score or 0.0), p.identifiers.ER_ID),
        )[:max_roads]
        assessments = [
            RoadAssessmentInput(er_id=p.identifiers.ER_ID, passport=p)
            for p in sorted_passports
        ]
        return self.optimize_budget(
            assessments,
            budget_inr,
            custom_costs=custom_costs,
            strategy=strategy,
            allow_multiple_per_road=allow_multiple_per_road,
        )

    @staticmethod
    def format_action_plan(plan: ActionPlanResult) -> str:
        """Render a human-readable report clearly separating all four decision dimensions."""
        lines = [
            "=== Road Safety Intervention Action Plan (Module 4) ===",
            f"Budget      : INR {plan.budget_inr:,.2f}",
            f"Allocated   : INR {plan.allocated_inr:,.2f} ({plan.budget_utilization_pct:.1f}% used)",
            f"Remaining   : INR {plan.remaining_budget_inr:,.2f}",
            f"Strategy    : {plan.strategy.value} (allow_multiple_per_road={plan.allow_multiple_per_road})",
            f"Candidates  : {plan.selected_count} selected / {plan.deferred_count} deferred (total {plan.total_candidates_evaluated})",
            f"Cost Notice : {plan.cost_disclaimer}",
            "",
            "--- Selected Candidate Interventions ---",
        ]
        if not plan.selected_actions:
            lines.append("  (None fit within the available budget.)")
        for action in plan.selected_actions:
            cost_tag = "ILLUSTRATIVE" if action.estimated_cost.is_illustrative else "VERIFIED_LOCAL"
            lines.append(
                f"[Rank #{action.safety_priority.priority_rank}] ER_ID={action.er_id} "
                f"({action.road_name or 'UNNAMED_ROAD'}, District={action.district_id}) -> {action.title} [{action.category.value}]"
            )
            lines.append(
                f"  1) Safety Priority       : {action.safety_priority.priority_score:.2f}/100 ({action.safety_priority.priority_tier.value.upper()}) | "
                f"Deficiencies: {', '.join(d.deficiency_code for d in action.safety_priority.driving_deficiencies)}"
            )
            lines.append(
                f"  2) Estimated Cost        : INR {action.estimated_cost.estimated_cost_inr:,.2f} [{cost_tag}] ({action.estimated_cost.scaling_note})"
            )
            lines.append(
                f"  3) Engineering Feasibility: {action.engineering_feasibility.feasibility_rating.value.upper()} | "
                f"Horizon={action.engineering_feasibility.deployment_horizon.value} | "
                f"Complexity={action.engineering_feasibility.implementation_complexity}"
            )
            lines.append(
                f"  4) Data Confidence       : {action.data_confidence.confidence_level.value.upper()} ({action.data_confidence.confidence_score:.2f}) | "
                f"Streams={', '.join(action.data_confidence.available_input_streams)}"
            )
            lines.append(f"     Inspection Action     : {action.inspection_recommendation}")

        lines.append("")
        lines.append("--- Road-Level Rollup ---")
        for rs in plan.road_summaries:
            sel = ", ".join(c.value for c in rs.selected_categories) or "none"
            lines.append(
                f"  ER_ID={rs.er_id} ({rs.road_name or 'UNNAMED_ROAD'}): "
                f"Passport={rs.passport_risk_score} ({rs.passport_risk_tier.value if rs.passport_risk_tier else 'n/a'}), "
                f"TopPriority={rs.highest_priority_score:.2f}, Confidence={rs.data_confidence_level.value.upper()}, "
                f"Selected=[{sel}], Allocated=INR {rs.allocated_cost_inr:,.2f}"
            )

        if plan.deferred_actions:
            lines.append("")
            lines.append(f"--- Deferred Candidate Interventions ({len(plan.deferred_actions)}) ---")
            for d in plan.deferred_actions[:8]:
                lines.append(
                    f"  [Rank #{d.safety_priority.priority_rank}] ER_ID={d.er_id} {d.category.value} | "
                    f"Priority={d.safety_priority.priority_score:.2f} | "
                    f"Cost=INR {d.estimated_cost.estimated_cost_inr:,.2f} | Reason={d.deferral_reason}"
                )
            if len(plan.deferred_actions) > 8:
                lines.append(f"  ... ({len(plan.deferred_actions) - 8} additional deferred items)")

        return "\n".join(lines)

    @staticmethod
    def list_deficiencies(assessment: RoadAssessmentInput):
        """Expose deficiency detection directly for diagnostics."""
        return detect_road_deficiencies(assessment)
