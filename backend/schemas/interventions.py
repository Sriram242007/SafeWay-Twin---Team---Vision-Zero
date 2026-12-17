"""Pydantic schemas for Module 4 intervention listing and budget optimization routes."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from src.interventions.models import (
    CostScheduleEntry,
    EngineeringFeasibilityAssessment,
    InterventionCategory,
    InterventionCostEstimate,
    InterventionDataConfidence,
    OptimizationStrategy,
    RoadOptimizationSummary,
    SafetyPriorityAssessment,
)


class InterventionOptimizeRequest(BaseModel):
    """Request body for POST /api/interventions/optimize."""

    budget_inr: float = Field(..., gt=0.0, description="Available intervention budget in INR.")
    district_id: Optional[int] = Field(default=None, description="Optional district filter.")
    er_ids: Optional[list[int]] = Field(
        default=None,
        description="Optional explicit list of road ER_IDs to optimize over.",
    )
    max_segments: int = Field(default=50, ge=1, le=1000)
    prioritize_school_zones: bool = Field(default=True)
    allow_multiple_per_road: bool = Field(default=False)
    strategy: OptimizationStrategy = Field(default=OptimizationStrategy.KNAPSACK_PRIORITY)
    custom_costs: Optional[dict[InterventionCategory, CostScheduleEntry]] = Field(default=None)


class SelectedInterventionItem(BaseModel):
    """Budget-selected intervention item preserving frontend + Module 4 separated pillars."""

    priority_rank: int = Field(..., ge=1)
    er_id: int
    drrp_road_id: Optional[str] = None
    road_name: Optional[str] = None
    district_id: Optional[int] = None
    risk_tier: str
    passport_risk_score: Optional[float] = None
    intervention_type: str
    category: InterventionCategory
    title: str
    inspection_recommendation: str
    estimated_cost_inr: float = Field(..., ge=0.0)
    # Explicitly null unless verified reduction studies exist (never fabricated)
    expected_risk_reduction: Optional[float] = None
    benefit_cost_ratio: Optional[float] = None

    # Strictly separated Module 4 dimensions
    safety_priority: SafetyPriorityAssessment
    estimated_cost: InterventionCostEstimate
    engineering_feasibility: EngineeringFeasibilityAssessment
    data_confidence: InterventionDataConfidence


class DeferredInterventionItem(BaseModel):
    """Candidate intervention not selected within budget."""

    priority_rank: int
    er_id: int
    road_name: Optional[str] = None
    category: InterventionCategory
    title: str
    priority_score: float
    estimated_cost_inr: float
    is_illustrative: bool
    deferral_reason: str


class InterventionOptimizeResponse(BaseModel):
    """Budget-aware candidate action plan returned by POST /api/interventions/optimize."""

    budget_inr: float
    allocated_inr: float
    remaining_budget_inr: float
    budget_utilization_pct: float
    strategy: OptimizationStrategy
    allow_multiple_per_road: bool
    has_illustrative_costs: bool
    cost_disclaimer: str
    expected_risk_reduction_total: Optional[float] = None
    selected_interventions: list[SelectedInterventionItem] = Field(default_factory=list)
    deferred_interventions: list[DeferredInterventionItem] = Field(default_factory=list)
    road_summaries: list[RoadOptimizationSummary] = Field(default_factory=list)
    optimization_notes: list[str] = Field(default_factory=list)
