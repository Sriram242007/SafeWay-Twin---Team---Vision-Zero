"""Intervention catalog and cost schedule management with illustrative cost guardrails."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .models import (
    CostBasis,
    CostScheduleEntry,
    DeploymentHorizon,
    EngineeringFeasibilityAssessment,
    FeasibilityRating,
    InterventionCategory,
    InterventionCostEstimate,
)

ILLUSTRATIVE_COST_DISCLAIMER = (
    "Illustrative planning estimate only — not a supplier quote or tender rate; "
    "replace with verified local engineering estimates before procurement."
)


@dataclass(frozen=True)
class InterventionSpec:
    """Definition of an engineering inspection and candidate countermeasure package."""

    category: InterventionCategory
    title: str
    inspection_recommendation: str
    proposed_countermeasure_scope: str
    default_cost: CostScheduleEntry
    feasibility_rating: FeasibilityRating
    deployment_horizon: DeploymentHorizon
    implementation_complexity: str
    default_prerequisites: tuple[str, ...]


DEFAULT_INTERVENTION_CATALOG: dict[InterventionCategory, InterventionSpec] = {
    InterventionCategory.SIGNAGE_IMPROVEMENTS: InterventionSpec(
        category=InterventionCategory.SIGNAGE_IMPROVEMENTS,
        title="Signage & Hazard Delineation Improvements",
        inspection_recommendation=(
            "Inspect existing warning, curve chevron, school-zone, and advisory speed signage "
            "for visibility, mounting height, lateral clearance, and nighttime retroreflectivity."
        ),
        proposed_countermeasure_scope=(
            "Install or replace high-visibility warning/chevron signs, advisory speed plates, "
            "and object-marker hazard boards where sight-line audit confirms gaps."
        ),
        default_cost=CostScheduleEntry(
            base_cost_inr=35000.0,
            per_km_cost_inr=12000.0,
            is_verified_local_estimate=False,
            cost_source="Illustrative hackathon planning estimate (unverified)",
        ),
        feasibility_rating=FeasibilityRating.HIGH,
        deployment_horizon=DeploymentHorizon.QUICK_WIN_SHORT_TERM,
        implementation_complexity="low",
        default_prerequisites=(
            "Confirm sign placement sight-lines and non-encroaching shoulder offset during field visit.",
        ),
    ),
    InterventionCategory.REFLECTIVE_ROAD_STUDS: InterventionSpec(
        category=InterventionCategory.REFLECTIVE_ROAD_STUDS,
        title="Reflective & Solar Road Stud Delineation",
        inspection_recommendation=(
            "Inspect nighttime and low-visibility centerline/edge delineation along sharp curves, "
            "hairpins, and fog-prone stretches."
        ),
        proposed_countermeasure_scope=(
            "Deploy raised reflective pavement markers or solar road studs along curve approaches "
            "and edge lines to improve low-light alignment guidance."
        ),
        default_cost=CostScheduleEntry(
            base_cost_inr=45000.0,
            per_km_cost_inr=18000.0,
            is_verified_local_estimate=False,
            cost_source="Illustrative hackathon planning estimate (unverified)",
        ),
        feasibility_rating=FeasibilityRating.HIGH,
        deployment_horizon=DeploymentHorizon.QUICK_WIN_SHORT_TERM,
        implementation_complexity="low",
        default_prerequisites=(
            "Requires structurally sound paved surface for secure stud anchoring; verify pavement condition on-site.",
        ),
    ),
    InterventionCategory.LIGHTING_ASSESSMENT: InterventionSpec(
        category=InterventionCategory.LIGHTING_ASSESSMENT,
        title="Nighttime Lighting & Visibility Assessment",
        inspection_recommendation=(
            "Conduct nighttime illuminance, glare, and pedestrian-crossing visibility survey "
            "around inhabited corridors, schools, and sharp curves."
        ),
        proposed_countermeasure_scope=(
            "Scope targeted solar or grid-connected street lighting upgrades at verified dark-spot "
            "habitations, crossings, and high-severity curves."
        ),
        default_cost=CostScheduleEntry(
            base_cost_inr=120000.0,
            per_km_cost_inr=35000.0,
            is_verified_local_estimate=False,
            cost_source="Illustrative hackathon planning estimate (unverified)",
        ),
        feasibility_rating=FeasibilityRating.MODERATE,
        deployment_horizon=DeploymentHorizon.MEDIUM_TERM_ENGINEERING,
        implementation_complexity="medium",
        default_prerequisites=(
            "Verify solar insolation/shading or local grid feeder availability and pole setback clearance.",
        ),
    ),
    InterventionCategory.SHOULDER_IMPROVEMENT_ASSESSMENT: InterventionSpec(
        category=InterventionCategory.SHOULDER_IMPROVEMENT_ASSESSMENT,
        title="Shoulder & Pedestrian Refuge Improvement Assessment",
        inspection_recommendation=(
            "Perform cross-section field survey of shoulder width, edge drop-off severity, roadside "
            "drainage, and pedestrian/VRU walking space near habitations and schools."
        ),
        proposed_countermeasure_scope=(
            "Scope earthen shoulder stabilization, paved pedestrian shoulders, or edge-drop repair "
            "along high-VRU rural corridors."
        ),
        default_cost=CostScheduleEntry(
            base_cost_inr=160000.0,
            per_km_cost_inr=55000.0,
            is_verified_local_estimate=False,
            cost_source="Illustrative hackathon planning estimate (unverified)",
        ),
        feasibility_rating=FeasibilityRating.REQUIRES_FIELD_STUDY,
        deployment_horizon=DeploymentHorizon.CAPITAL_WORKS_REVIEW,
        implementation_complexity="high",
        default_prerequisites=(
            "Verify right-of-way (ROW) boundaries, utility poles, and roadside drainage constraints on-site.",
        ),
    ),
    InterventionCategory.JUNCTION_AND_CURVE_SAFETY_REVIEW: InterventionSpec(
        category=InterventionCategory.JUNCTION_AND_CURVE_SAFETY_REVIEW,
        title="Junction & Curve Geometry Safety Review",
        inspection_recommendation=(
            "Conduct dedicated engineering sight-distance, superelevation, vegetation clearance, "
            "and junction conflict-point review at tight curves, hairpins, and facility access points."
        ),
        proposed_countermeasure_scope=(
            "Address sight-triangle obstructions, curve warning treatments, and junction channelization/markings "
            "identified during geometric field inspection."
        ),
        default_cost=CostScheduleEntry(
            base_cost_inr=70000.0,
            per_km_cost_inr=15000.0,
            is_verified_local_estimate=False,
            cost_source="Illustrative hackathon planning estimate (unverified)",
        ),
        feasibility_rating=FeasibilityRating.MODERATE,
        deployment_horizon=DeploymentHorizon.MEDIUM_TERM_ENGINEERING,
        implementation_complexity="medium",
        default_prerequisites=(
            "Requires field measurement of stopping sight distance, curve superelevation, and access-point traffic.",
        ),
    ),
    InterventionCategory.SPEED_MANAGEMENT_MEASURES: InterventionSpec(
        category=InterventionCategory.SPEED_MANAGEMENT_MEASURES,
        title="Speed-Management & Traffic Calming Package",
        inspection_recommendation=(
            "Inspect approach speed transitions, school-zone approaches, and curve-entry braking zones "
            "to validate speed-calming suitability."
        ),
        proposed_countermeasure_scope=(
            "Evaluate transverse rumble strips, optical speed-reduction bar markings, and school-zone "
            "speed-transition signage where speed excess or speed-geometry mismatch is observed."
        ),
        default_cost=CostScheduleEntry(
            base_cost_inr=60000.0,
            per_km_cost_inr=15000.0,
            is_verified_local_estimate=False,
            cost_source="Illustrative hackathon planning estimate (unverified)",
        ),
        feasibility_rating=FeasibilityRating.HIGH,
        deployment_horizon=DeploymentHorizon.QUICK_WIN_SHORT_TERM,
        implementation_complexity="low",
        default_prerequisites=(
            "Confirm approach sight distance, drainage flow, and emergency-vehicle clearance before installing raised calming.",
        ),
    ),
    InterventionCategory.SURFACE_DAMAGE_REPAIR_ASSESSMENT: InterventionSpec(
        category=InterventionCategory.SURFACE_DAMAGE_REPAIR_ASSESSMENT,
        title="Surface Damage & Pavement Repair Assessment",
        inspection_recommendation=(
            "Carry out pavement distress and drainage inspection at pothole clusters, edge breakages, "
            "or unpaved/unknown-surface segments."
        ),
        proposed_countermeasure_scope=(
            "Prioritize localized pothole patching, edge stabilization, or surface rehabilitation scoping "
            "informed by field distress verification."
        ),
        default_cost=CostScheduleEntry(
            base_cost_inr=95000.0,
            per_km_cost_inr=40000.0,
            is_verified_local_estimate=False,
            cost_source="Illustrative hackathon planning estimate (unverified)",
        ),
        feasibility_rating=FeasibilityRating.MODERATE,
        deployment_horizon=DeploymentHorizon.MEDIUM_TERM_ENGINEERING,
        implementation_complexity="medium",
        default_prerequisites=(
            "Confirm sub-base moisture, drainage defects, and actual distressed area before work-order estimation.",
        ),
    ),
}


def build_cost_estimate(
    category: InterventionCategory,
    *,
    length_m: float | None = None,
    custom_costs: Mapping[InterventionCategory, CostScheduleEntry] | None = None,
) -> InterventionCostEstimate:
    """Compute segmented cost estimate while strictly tagging illustrative vs verified local provenance."""
    spec = DEFAULT_INTERVENTION_CATALOG[category]
    entry = custom_costs[category] if custom_costs and category in custom_costs else spec.default_cost

    length_km = max(0.25, (length_m / 1000.0)) if length_m is not None and length_m > 0.0 else 1.0
    # Cap length scaling at 10 km for planning stability so long segments still report transparent scaling
    effective_km = min(10.0, length_km)
    total_cost = round(float(entry.base_cost_inr) + float(entry.per_km_cost_inr) * effective_km, 2)

    if entry.is_verified_local_estimate:
        basis = CostBasis.VERIFIED_LOCAL_ESTIMATE
        is_illustrative = False
        disclaimer = f"Verified local estimate from source: {entry.cost_source}."
    else:
        basis = CostBasis.ILLUSTRATIVE_PLANNING_ESTIMATE
        is_illustrative = True
        disclaimer = ILLUSTRATIVE_COST_DISCLAIMER

    length_note = (
        f"base INR {entry.base_cost_inr:,.0f} + INR {entry.per_km_cost_inr:,.0f}/km x {effective_km:.2f} km"
        if length_m is not None
        else f"base INR {entry.base_cost_inr:,.0f} + INR {entry.per_km_cost_inr:,.0f}/km (1.00 km default when length_m missing)"
    )

    return InterventionCostEstimate(
        estimated_cost_inr=total_cost,
        is_illustrative=is_illustrative,
        cost_basis=basis,
        cost_source=entry.cost_source,
        cost_disclaimer=disclaimer,
        scaling_note=length_note,
    )


def build_feasibility_assessment(
    category: InterventionCategory,
    *,
    surface_clean: str | None = None,
    road_category: str | None = None,
    pothole_count: int = 0,
    extra_prerequisites: list[str] | None = None,
) -> EngineeringFeasibilityAssessment:
    """Build separated engineering feasibility assessment with site-level prerequisites."""
    spec = DEFAULT_INTERVENTION_CATALOG[category]
    rating = spec.feasibility_rating
    horizon = spec.deployment_horizon
    complexity = spec.implementation_complexity
    prerequisites = list(spec.default_prerequisites)

    surface_norm = (surface_clean or "").strip().lower()
    if category == InterventionCategory.REFLECTIVE_ROAD_STUDS and surface_norm in {"unpaved", "unknown", ""}:
        rating = FeasibilityRating.REQUIRES_FIELD_STUDY
        complexity = "medium"
        prerequisites.append(
            f"Surface condition is '{surface_clean or 'missing'}'; road studs require paved surface verification."
        )

    if category == InterventionCategory.SPEED_MANAGEMENT_MEASURES and pothole_count > 0:
        prerequisites.append(
            f"Surface damage detected ({pothole_count} pothole(s)); patch pavement before installing markings/rumble strips."
        )

    if road_category and road_category.strip().upper() in {"NH", "SH"}:
        prerequisites.append(
            f"Higher-hierarchy corridor ({road_category}); coordinate design review with relevant highway authority."
        )

    if extra_prerequisites:
        prerequisites.extend(extra_prerequisites)

    return EngineeringFeasibilityAssessment(
        feasibility_rating=rating,
        deployment_horizon=horizon,
        implementation_complexity=complexity,
        field_inspection_required=True,
        site_constraints_and_prerequisites=prerequisites,
    )
