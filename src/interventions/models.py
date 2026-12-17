"""Pydantic v2 schemas for Module 4: Road Safety Intervention Optimizer."""

from __future__ import annotations

import math
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from src.risk_engine.passport_models import ConfidenceLevel, RiskTier, RoadSafetyPassport


class InterventionCategory(str, Enum):
    """Engineering inspection and countermeasure categories supported by Module 4."""

    SIGNAGE_IMPROVEMENTS = "signage_improvements"
    REFLECTIVE_ROAD_STUDS = "reflective_road_studs"
    LIGHTING_ASSESSMENT = "lighting_assessment"
    SHOULDER_IMPROVEMENT_ASSESSMENT = "shoulder_improvement_assessment"
    JUNCTION_AND_CURVE_SAFETY_REVIEW = "junction_and_curve_safety_review"
    SPEED_MANAGEMENT_MEASURES = "speed_management_measures"
    SURFACE_DAMAGE_REPAIR_ASSESSMENT = "surface_damage_repair_assessment"


class PriorityTier(str, Enum):
    """Safety priority tier derived strictly from observed deficiency urgency."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class FeasibilityRating(str, Enum):
    """Engineering implementation feasibility classification."""

    HIGH = "high"
    MODERATE = "moderate"
    REQUIRES_FIELD_STUDY = "requires_field_study"


class DeploymentHorizon(str, Enum):
    """Indicative engineering deployment timeframe."""

    QUICK_WIN_SHORT_TERM = "quick_win_short_term"
    MEDIUM_TERM_ENGINEERING = "medium_term_engineering"
    CAPITAL_WORKS_REVIEW = "capital_works_review"


class CostBasis(str, Enum):
    """Provenance classification for intervention cost estimates."""

    ILLUSTRATIVE_PLANNING_ESTIMATE = "illustrative_planning_estimate"
    VERIFIED_LOCAL_ESTIMATE = "verified_local_estimate"


class OptimizationStrategy(str, Enum):
    """Budget selection strategy for generating the candidate action plan."""

    KNAPSACK_PRIORITY = "knapsack_priority"
    PRIORITY_GREEDY = "priority_greedy"


# ---------------------------------------------------------------------------
# Input Schemas (7 explicit inputs)
# ---------------------------------------------------------------------------


class DesignRiskInput(BaseModel):
    """Static road geometry and design deficiency indicators."""

    passport_risk_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    risk_tier: Optional[RiskTier] = None
    length_m: Optional[float] = Field(default=None, gt=0.0)
    min_curve_radius_m: Optional[float] = Field(default=None, gt=0.0)
    sharp_curve_count: Optional[int] = Field(default=None, ge=0)
    hairpin_count: Optional[int] = Field(default=None, ge=0)
    max_deflection_deg: Optional[float] = Field(default=None, ge=0.0)
    sinuosity: Optional[float] = Field(default=None, ge=1.0)
    design_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    advisory_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    speed_geometry_gap_kmph: Optional[float] = Field(default=None, ge=0.0)
    speed_incompatibility_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    surface_clean: Optional[str] = None
    road_category: Optional[str] = None
    existing_recommended_intervention: Optional[str] = None


class SpeedRiskInput(BaseModel):
    """Dynamic/observed vehicle speed risk indicators."""

    observed_speed_kmph: Optional[float] = Field(default=None, ge=0.0)
    advisory_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    excess_speed_kmph: Optional[float] = None
    compatibility_status: Optional[str] = None
    harsh_braking_events_7d: int = Field(default=0, ge=0)
    speed_warnings_count: int = Field(default=0, ge=0)
    has_speed_geometry_mismatch: Optional[bool] = None


class VisibilityFindingsInput(BaseModel):
    """Day-night, weather, and signage visibility findings."""

    weather_class: Optional[str] = None
    low_visibility_index: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    mean_luminance: Optional[float] = Field(default=None, ge=0.0)
    michelson_contrast: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    dark_channel_mean: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    faded_sign_detected: bool = False
    poor_night_lighting: bool = False


class SurfaceDamageInput(BaseModel):
    """Surface defect and pothole detection findings."""

    pothole_count: int = Field(default=0, ge=0)
    high_severity_pothole_count: int = Field(default=0, ge=0)
    max_detection_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    edge_erosion_detected: bool = False
    surface_condition: Optional[str] = None


class ExposureInput(BaseModel):
    """Habitation, vulnerable road user (VRU), and school/facility exposure."""

    school_zone_flag: Optional[int] = Field(default=None, ge=0, le=1)
    edu_pmgsy_250m: Optional[int] = Field(default=None, ge=0)
    osm_edu_150m: Optional[int] = Field(default=None, ge=0)
    nearest_habitation_m: Optional[float] = Field(default=None, ge=0.0)
    habitations_250m: Optional[int] = Field(default=None, ge=0)
    pop_within_250m: Optional[float] = Field(default=None, ge=0.0)
    total_facilities_250m: Optional[int] = Field(default=None, ge=0)
    transport_admin_250m: Optional[int] = Field(default=None, ge=0)
    medical_250m: Optional[int] = Field(default=None, ge=0)


class CostScheduleEntry(BaseModel):
    """Cost schedule input for a specific intervention category.

    Costs default to illustrative planning estimates unless explicitly marked
    ``is_verified_local_estimate=True`` with a non-empty local ``cost_source``.
    """

    base_cost_inr: float = Field(..., ge=0.0)
    per_km_cost_inr: float = Field(default=0.0, ge=0.0)
    is_verified_local_estimate: bool = False
    cost_source: str = Field(
        default="Illustrative hackathon planning schedule (unverified)",
        min_length=1,
    )
    notes: Optional[str] = None

    @model_validator(mode="after")
    def _validate_cost_provenance(self) -> "CostScheduleEntry":
        if math.isnan(self.base_cost_inr) or math.isinf(self.base_cost_inr):
            raise ValueError("base_cost_inr must be finite.")
        if math.isnan(self.per_km_cost_inr) or math.isinf(self.per_km_cost_inr):
            raise ValueError("per_km_cost_inr must be finite.")
        if self.is_verified_local_estimate and (
            not self.cost_source.strip()
            or "illustrative" in self.cost_source.strip().lower()
        ):
            raise ValueError(
                "Verified local cost estimates require a concrete local cost_source (e.g. 'District PWD SoR')."
            )
        return self


class RoadAssessmentInput(BaseModel):
    """Aggregated multi-module inputs for optimizing interventions on a single road segment."""

    er_id: int = Field(..., gt=0)
    drrp_road_id: Optional[str] = None
    road_name: Optional[str] = None
    district_id: Optional[int] = None
    passport: Optional[RoadSafetyPassport] = None
    design_risk: Optional[DesignRiskInput] = None
    speed_risk: Optional[SpeedRiskInput] = None
    visibility_findings: Optional[VisibilityFindingsInput] = None
    surface_damage: Optional[SurfaceDamageInput] = None
    exposure: Optional[ExposureInput] = None

    @model_validator(mode="after")
    def _populate_from_passport(self) -> "RoadAssessmentInput":
        """Auto-populate static design, exposure, and surface context from Passport when supplied."""
        if self.passport is None:
            return self

        ids = self.passport.identifiers
        attrs = self.passport.attributes

        if ids.ER_ID != self.er_id:
            raise ValueError(
                f"RoadAssessmentInput.er_id ({self.er_id}) does not match passport.identifiers.ER_ID ({ids.ER_ID})."
            )
        if self.drrp_road_id is None:
            self.drrp_road_id = ids.DRRP_ROAD_
        if self.road_name is None:
            self.road_name = ids.RoadName
        if self.district_id is None:
            self.district_id = ids.district_id

        if self.design_risk is None:
            self.design_risk = DesignRiskInput(
                passport_risk_score=self.passport.passport_risk_score,
                risk_tier=self.passport.risk_tier,
                length_m=attrs.length_m,
                min_curve_radius_m=attrs.min_curve_radius_m,
                sharp_curve_count=attrs.sharp_curve_count,
                hairpin_count=attrs.hairpin_count,
                max_deflection_deg=attrs.max_deflection_deg,
                sinuosity=attrs.sinuosity,
                design_speed_kmph=attrs.design_speed_kmph,
                advisory_speed_kmph=attrs.advisory_speed_kmph,
                speed_geometry_gap_kmph=attrs.speed_geometry_gap_kmph,
                speed_incompatibility_ratio=attrs.speed_incompatibility_ratio,
                surface_clean=attrs.surface_clean,
                road_category=ids.RoadCatego,
                existing_recommended_intervention=self.passport.intervention.code
                if self.passport.intervention.is_known
                else None,
            )

        if self.exposure is None:
            self.exposure = ExposureInput(
                school_zone_flag=attrs.school_zone_flag,
                edu_pmgsy_250m=attrs.edu_pmgsy_250m,
                osm_edu_150m=attrs.osm_edu_150m,
                nearest_habitation_m=attrs.nearest_habitation_m,
                habitations_250m=attrs.habitations_250m,
                pop_within_250m=attrs.pop_within_250m,
                total_facilities_250m=attrs.total_facilities_250m,
                transport_admin_250m=attrs.transport_admin_250m,
                medical_250m=attrs.medical_250m,
            )

        if self.surface_damage is None and attrs.surface_clean is not None:
            self.surface_damage = SurfaceDamageInput(surface_condition=attrs.surface_clean)

        return self


# ---------------------------------------------------------------------------
# Output Schemas (Strictly Separating Safety Priority, Cost, Feasibility, Confidence)
# ---------------------------------------------------------------------------


class RoadDeficiency(BaseModel):
    """Specific deficiency identified from available road evidence."""

    deficiency_code: str
    domain: str
    severity: Literal["critical", "high", "moderate", "unknown_risk"]
    evidence_summary: str


class SafetyPriorityAssessment(BaseModel):
    """Dimension 1: Safety urgency & deficiency rationale (never mixed with cost)."""

    priority_score: float = Field(..., ge=0.0, le=100.0)
    priority_tier: PriorityTier
    priority_rank: int = Field(default=1, ge=1)
    driving_deficiencies: list[RoadDeficiency] = Field(default_factory=list)
    priority_rationale: str


class InterventionCostEstimate(BaseModel):
    """Dimension 2: Financial cost estimate with explicit illustrative/verified provenance."""

    estimated_cost_inr: float = Field(..., ge=0.0)
    currency: Literal["INR"] = "INR"
    is_illustrative: bool = True
    cost_basis: CostBasis = CostBasis.ILLUSTRATIVE_PLANNING_ESTIMATE
    cost_source: str
    cost_disclaimer: str
    scaling_note: str


class EngineeringFeasibilityAssessment(BaseModel):
    """Dimension 3: Field deployability, complexity, and engineering prerequisites."""

    feasibility_rating: FeasibilityRating
    deployment_horizon: DeploymentHorizon
    implementation_complexity: Literal["low", "medium", "high"]
    field_inspection_required: bool = True
    site_constraints_and_prerequisites: list[str] = Field(default_factory=list)


class InterventionDataConfidence(BaseModel):
    """Dimension 4: Evidence completeness and confidence supporting the recommendation."""

    confidence_score: float = Field(..., ge=0.0, le=1.0)
    confidence_level: ConfidenceLevel
    available_input_streams: list[str] = Field(default_factory=list)
    missing_or_unknown_inputs: list[str] = Field(default_factory=list)
    confidence_notes: list[str] = Field(default_factory=list)


class CandidateIntervention(BaseModel):
    """Single recommended engineering inspection/intervention with 4 separated dimensions."""

    er_id: int
    drrp_road_id: Optional[str] = None
    road_name: Optional[str] = None
    district_id: Optional[int] = None
    category: InterventionCategory
    title: str
    inspection_recommendation: str
    proposed_countermeasure_scope: str

    # Four strictly separated assessment dimensions
    safety_priority: SafetyPriorityAssessment
    estimated_cost: InterventionCostEstimate
    engineering_feasibility: EngineeringFeasibilityAssessment
    data_confidence: InterventionDataConfidence

    # Explicit disclaimer: no fabricated crash reduction % or official standard certifications
    effectiveness_note: str = Field(
        default=(
            "Candidate engineering inspection & countermeasure package; no synthetic crash-reduction "
            "percentage or official design-standard certification is claimed."
        )
    )
    selected_for_action_plan: Optional[bool] = None
    deferral_reason: Optional[str] = None


class RoadOptimizationSummary(BaseModel):
    """Per-road rollup inside a budget-aware action plan."""

    er_id: int
    drrp_road_id: Optional[str] = None
    road_name: Optional[str] = None
    district_id: Optional[int] = None
    passport_risk_score: Optional[float] = None
    passport_risk_tier: Optional[RiskTier] = None
    highest_priority_score: float = Field(ge=0.0, le=100.0)
    data_confidence_level: ConfidenceLevel
    identified_deficiencies: list[str] = Field(default_factory=list)
    selected_categories: list[InterventionCategory] = Field(default_factory=list)
    deferred_categories: list[InterventionCategory] = Field(default_factory=list)
    allocated_cost_inr: float = Field(default=0.0, ge=0.0)


class ActionPlanResult(BaseModel):
    """Budget-aware candidate action plan across one or more evaluated road segments."""

    budget_inr: float = Field(..., ge=0.0)
    allocated_inr: float = Field(..., ge=0.0)
    remaining_budget_inr: float = Field(..., ge=0.0)
    budget_utilization_pct: float = Field(..., ge=0.0, le=100.0)
    strategy: OptimizationStrategy
    allow_multiple_per_road: bool
    total_candidates_evaluated: int = Field(..., ge=0)
    selected_count: int = Field(..., ge=0)
    deferred_count: int = Field(..., ge=0)
    has_illustrative_costs: bool = True
    cost_disclaimer: str
    selected_actions: list[CandidateIntervention] = Field(default_factory=list)
    deferred_actions: list[CandidateIntervention] = Field(default_factory=list)
    road_summaries: list[RoadOptimizationSummary] = Field(default_factory=list)
    optimization_notes: list[str] = Field(default_factory=list)
