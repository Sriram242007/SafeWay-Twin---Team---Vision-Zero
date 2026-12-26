"""Pydantic v2 schemas for the Centralized Blackspot Zero Risk Intelligence Engine.

Design guarantees:
- All scores are transparent engineering risk indices, NEVER accident probabilities.
- Missing or unavailable inputs are represented explicitly as ``None`` / ``"unknown"``
  and are NEVER coerced to zero / low risk.
- Single-image observations are strictly isolated in ``current_hazard_assessment`` /
  ``visibility_assessment`` / ``weather_assessment`` and NEVER rewrite historical
  road-design risk stored in ``road_risk_score``.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from src.interventions.models import CandidateIntervention, CostScheduleEntry, InterventionCategory
from src.risk_engine.passport_models import (
    ConfidenceLevel,
    InterventionRecommendation,
    RiskTier,
    RoadIdentifiers,
)
from src.vision.image_quality import ImageQualityFeatures
from src.vision.pothole_detector import BoundingBoxDetection


class AssessmentCompletenessStatus(str, Enum):
    """Coverage status for a computed risk component."""

    ASSESSED = "assessed"
    PARTIAL = "partial"
    INSUFFICIENT_DATA = "insufficient_data"


class SpeedEvaluationMode(str, Enum):
    """Mode used to evaluate speed-geometry compatibility."""

    DYNAMIC_TELEMETRY = "dynamic_telemetry"
    STATIC_ONLY_NO_TELEMETRY = "static_only_no_telemetry"
    UNAVAILABLE = "unavailable"


class HazardObservationScope(str, Enum):
    """Provenance scope of current hazard observations."""

    SINGLE_IMAGE_SNAPSHOT = "single_image_snapshot"
    FIELD_REPORTS_ONLY = "field_reports_only"
    COMBINED = "combined"
    NONE = "none"


class WeatherSourceType(str, Enum):
    """Source classification for weather information."""

    VERIFIED_METADATA = "verified_metadata"
    RANDOM_FOREST_CLASSIFIER = "random_forest_classifier"
    HEURISTIC_OPENCV = "heuristic_opencv"
    NONE = "none"


class LightingSourceType(str, Enum):
    """Source classification for day/night lighting information."""

    VERIFIED_METADATA = "verified_metadata"
    DAY_NIGHT_CLASSIFIER = "day_night_classifier"
    NONE = "none"


# ---------------------------------------------------------------------------
# Request / Input Schemas
# ---------------------------------------------------------------------------


class VerifiedWeatherInput(BaseModel):
    """Externally verified weather observation (e.g. station/dataset metadata)."""

    weather_class: Literal["clear", "foggy", "rainy"]
    source_reference: str = Field(..., min_length=1)
    is_verified: bool = True


class LightingClassificationInput(BaseModel):
    """Day/night classification input from verified metadata or a dedicated ML classifier."""

    lighting_class: Literal["day", "night", "unknown"]
    source_type: LightingSourceType = LightingSourceType.VERIFIED_METADATA
    is_verified: bool = False
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    model_name: Optional[str] = None
    source_reference: Optional[str] = None


class SpeedObservationInput(BaseModel):
    """Optional live GPS speed observation for dynamic speed-geometry evaluation."""

    observed_speed_kmph: float = Field(..., ge=0.0, le=300.0)
    direction: Literal["forward", "reverse"] = "forward"
    chainage_m: Optional[float] = Field(default=None, ge=0.0)
    verified_legal_speed_limit_kmph: Optional[float] = Field(default=None, gt=0.0)
    legal_limit_source: Optional[str] = None
    engineer_approved_advisory_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    advisory_approved_by: Optional[str] = None
    harsh_braking_events_7d: Optional[int] = Field(default=None, ge=0)
    timestamp_utc: Optional[str] = None


class NighttimeRoadUserSummary(BaseModel):
    """Summary of optional nighttime road-user/obstacle detector outputs."""

    detection_count: int = Field(..., ge=0)
    class_counts: dict[str, int] = Field(default_factory=dict)
    model_name: Optional[str] = None
    trained_on_acdc: Optional[bool] = None
    conf_threshold: Optional[float] = None
    notes: list[str] = Field(default_factory=list)


class RiskAssessmentInput(BaseModel):
    """Unified, optional multi-module inputs for a single risk assessment call."""

    er_id: Optional[int] = Field(default=None, gt=0)
    drrp_road_id: Optional[str] = None
    speed_observation: Optional[SpeedObservationInput] = None
    speed_evaluation_result: Optional[Any] = Field(
        default=None,
        description="Optional pre-computed Module 2 SegmentEvaluationResult.",
    )
    pothole_detection_result: Optional[Any] = Field(
        default=None,
        description="Optional pre-computed Module 3 PotholeDetectionResult.",
    )
    pothole_model_status: Optional[Literal["evaluated", "not_provided", "model_unavailable"]] = None
    pothole_model_note: Optional[str] = None
    nighttime_detection_result: Optional[Any] = Field(
        default=None,
        description="Optional pre-computed NighttimeHazardDetectionResult.",
    )
    field_hazard_reports_count: Optional[int] = Field(default=None, ge=0)
    field_hazard_report_types: list[str] = Field(default_factory=list)
    verified_weather: Optional[VerifiedWeatherInput] = None
    weather_assessment_result: Optional[Any] = Field(
        default=None,
        description="Optional pre-computed VisibilityAssessmentResult from VisibilityInferenceService.",
    )
    weather_model_status: Optional[Literal["evaluated", "not_provided", "model_unavailable"]] = None
    weather_model_note: Optional[str] = None
    lighting_input: Optional[LightingClassificationInput] = None
    image_quality_features: Optional[ImageQualityFeatures] = None
    low_light_screening_result: Optional[Any] = Field(
        default=None,
        description="Optional pre-computed NighttimeScreeningAssessment.",
    )
    faded_sign_detected: Optional[bool] = None
    edge_erosion_detected: Optional[bool] = None
    custom_costs: Optional[dict[InterventionCategory, CostScheduleEntry]] = None
    budget_inr: Optional[float] = Field(default=None, ge=0.0)


# ---------------------------------------------------------------------------
# Separated Output Component Schemas (7 Required Top-Level Sections)
# ---------------------------------------------------------------------------


class RoadRiskComponent(BaseModel):
    """Single interpretable sub-factor of static road-design risk."""

    name: str
    score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    weight: float = Field(..., ge=0.0, le=1.0)
    status: Literal["observed", "unknown", "missing"]
    detail: str


class RoadRiskScoreOutput(BaseModel):
    """Output 1: Static road-design risk (immutable against single-image uploads)."""

    score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Composite static road-design risk index (0-100); None if insufficient data.",
    )
    risk_tier: RiskTier = RiskTier.UNKNOWN
    status: AssessmentCompletenessStatus
    historical_passport_risk_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Unmodified historical passport_risk_score from the processed dataset.",
    )
    historical_risk_tier: RiskTier = RiskTier.UNKNOWN
    available_weight_ratio: float = Field(..., ge=0.0, le=1.0)
    components: list[RoadRiskComponent] = Field(default_factory=list)
    missing_or_unknown_factors: list[str] = Field(default_factory=list)
    is_accident_probability: Literal[False] = False
    score_semantics: str = "engineering_design_and_exposure_risk_index_not_accident_probability"
    modified_by_single_image: Literal[False] = False
    immutable_historical_note: str = (
        "Static road-design risk is derived solely from road geometry, surface inventory, and "
        "VRU/school exposure. A single uploaded image never rewrites historical road risk."
    )


class SpeedRiskScoreOutput(BaseModel):
    """Output 2: Speed-geometry compatibility and dynamic speed excess risk."""

    score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Dynamic speed-geometry risk index (0-100); None when GPS speed telemetry is missing.",
    )
    static_mismatch_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Static design-vs-curve advisory mismatch index (0-100); separate from live speed.",
    )
    evaluation_mode: SpeedEvaluationMode
    compatibility_status: Literal[
        "SAFE",
        "CAUTION",
        "UNSAFE_MODERATE",
        "UNSAFE_CRITICAL",
        "UNKNOWN_NO_TELEMETRY",
        "INSUFFICIENT_DATA",
    ]
    dynamic_speed_available: bool = False
    observed_speed_kmph: Optional[float] = Field(default=None, ge=0.0)
    category_design_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    category_design_speed_is_legal_limit: Literal[False] = False
    verified_legal_speed_limit_kmph: Optional[float] = Field(default=None, gt=0.0)
    legal_limit_status: Literal["VERIFIED", "UNAVAILABLE"] = "UNAVAILABLE"
    legal_limit_excess_kmph: Optional[float] = None
    engineer_approved_advisory_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    geometry_estimated_advisory_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    active_advisory_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    advisory_is_officially_certified: bool = False
    weather_surface_adjusted_advisory_kmph: Optional[float] = Field(default=None, gt=0.0)
    weather_adjustment_applied: bool = False
    advisory_excess_kmph: Optional[float] = None
    static_speed_geometry_gap_kmph: Optional[float] = Field(default=None, ge=0.0)
    static_incompatibility_ratio: Optional[float] = Field(default=None, ge=0.0)
    has_static_design_mismatch: Optional[bool] = None
    has_dynamic_speed_mismatch: Optional[bool] = None
    high_risk_curve_approaches_count: Optional[int] = Field(default=None, ge=0)
    harsh_braking_events_7d: Optional[int] = Field(default=None, ge=0)
    is_accident_probability: Literal[False] = False
    reasons: list[str] = Field(default_factory=list)


class CurrentHazardAssessmentOutput(BaseModel):
    """Output 3: Point-in-time hazard detections (potholes, obstacles, field reports)."""

    status: Literal[
        "hazards_detected",
        "no_hazards_detected_in_observation",
        "unknown_not_assessed",
    ]
    observation_scope: HazardObservationScope
    hazard_risk_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Transient hazard severity index (0-100); None when no hazard observation is available.",
    )
    pothole_detector_status: Literal["evaluated", "not_provided", "model_unavailable"]
    pothole_count: Optional[int] = Field(
        default=None,
        ge=0,
        description="Actual detected pothole count; None if detector did not run (never defaulted to 0).",
    )
    high_confidence_pothole_count: Optional[int] = Field(default=None, ge=0)
    max_pothole_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    total_bbox_area_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    pothole_detections: list[BoundingBoxDetection] = Field(default_factory=list)
    pothole_model_format: Optional[str] = None
    nighttime_road_users: Optional[NighttimeRoadUserSummary] = None
    field_hazard_reports_count: Optional[int] = Field(default=None, ge=0)
    field_hazard_report_types: list[str] = Field(default_factory=list)
    edge_erosion_detected: Optional[bool] = None
    modifies_historical_road_risk: Literal[False] = False
    is_accident_probability: Literal[False] = False
    notes: list[str] = Field(default_factory=list)


class WeatherAssessmentOutput(BaseModel):
    """Output 4: Weather classification strictly separated from day/night lighting."""

    status: Literal["verified", "ml_predicted_unverified", "heuristic_unverified", "unavailable"]
    weather_class: Literal["clear", "foggy", "rainy", "unknown"]
    is_verified: bool = False
    source_type: WeatherSourceType
    model_name: Optional[str] = None
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    probabilities: Optional[dict[str, float]] = None
    weather_risk_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Weather-related surface/visibility index (0-100); None when unknown.",
    )
    advisory_speed_multiplier: Optional[float] = Field(
        default=None,
        gt=0.0,
        le=1.0,
        description="Derived speed multiplier for weather; None when weather is unknown.",
    )
    is_accident_probability: Literal[False] = False
    provenance_note: str


class LightingAssessmentOutput(BaseModel):
    """Lighting classification sub-object (strictly separated from weather & brightness heuristics)."""

    lighting_class: Literal["day", "night", "unknown"]
    status: Literal["verified", "ml_predicted_unverified", "unavailable"]
    is_verified: bool = False
    source_type: LightingSourceType
    model_name: Optional[str] = None
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    provenance_note: str


class LowLightScreeningOutput(BaseModel):
    """Non-certified OpenCV low-light screening sub-object."""

    status: Literal["evaluated", "unavailable"]
    screening_status: Optional[
        Literal["likely_nighttime_or_low_light", "borderline_low_light", "likely_daytime"]
    ] = None
    nighttime_risk_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    is_verified_night_label: Literal[False] = False
    screening_notes: list[str] = Field(default_factory=list)


class OpenCVVisibilityIndicators(BaseModel):
    """Raw OpenCV image-quality proxy indicators (not certified physical visibility)."""

    orig_width: int
    orig_height: int
    mean_luminance: float
    std_luminance: float
    p5_luminance: float
    p95_luminance: float
    michelson_contrast: float
    rms_contrast: float
    laplacian_var: float
    sobel_edge_density: float
    dark_channel_mean: float
    dark_channel_p90: float
    mean_saturation: float
    std_saturation: float
    blue_red_ratio: float
    gray_world_deviation: float
    low_visibility_index: float
    is_certified_visibility_measurement: Literal[False] = False


class VisibilityAssessmentOutput(BaseModel):
    """Output 5: Combined lighting classification, OpenCV screening, and image-quality indicators."""

    status: Literal["assessed", "partial", "unavailable"]
    visibility_risk_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Uncertified image-quality low-visibility risk index (0-100); None if unavailable.",
    )
    visibility_tier: Literal["good", "moderate", "poor", "severe", "unknown"]
    lighting: LightingAssessmentOutput
    low_light_screening: LowLightScreeningOutput
    opencv_indicators: Optional[OpenCVVisibilityIndicators] = None
    component_contributions: Optional[dict[str, float]] = None
    faded_sign_detected: Optional[bool] = None
    is_certified_visibility_measurement: Literal[False] = False
    is_accident_probability: Literal[False] = False
    certification_disclaimer: str = (
        "OpenCV luminance, contrast, blur, and dark-channel indicators are uncertified image-quality "
        "proxies and are NOT certified measurements of physical road visibility or sight distance."
    )
    notes: list[str] = Field(default_factory=list)


class DataConfidenceOutput(BaseModel):
    """Output 6: Transparent multi-stream evidence confidence report."""

    overall_score: float = Field(..., ge=0.0, le=1.0)
    level: ConfidenceLevel
    passport_completeness_score: float = Field(..., ge=0.0, le=1.0)
    stream_scores: dict[str, Optional[float]] = Field(default_factory=dict)
    available_streams: list[str] = Field(default_factory=list)
    missing_streams: list[str] = Field(default_factory=list)
    unverified_or_proxy_streams: list[str] = Field(default_factory=list)
    missing_passport_fields: list[str] = Field(default_factory=list)
    unknown_or_imputed_passport_fields: list[str] = Field(default_factory=list)
    confidence_notes: list[str] = Field(default_factory=list)


class MissingEvidenceAction(BaseModel):
    """Explainable follow-up action generated when a required evidence stream is absent or unverified."""

    stream: str
    severity: Literal["high", "medium", "low"]
    action: str
    reason: str


class RecommendedInterventionsOutput(BaseModel):
    """Output 7: Explainable engineering recommendations from Module 4 + evidence-gap actions."""

    total_recommendations: int = Field(..., ge=0)
    static_passport_intervention: InterventionRecommendation
    items: list[CandidateIntervention] = Field(default_factory=list)
    missing_evidence_actions: list[MissingEvidenceAction] = Field(default_factory=list)
    budget_inr: Optional[float] = None
    selected_count: Optional[int] = None
    deferred_count: Optional[int] = None
    has_illustrative_costs: bool = True
    cost_disclaimer: str


# ---------------------------------------------------------------------------
# Centralized Response Envelope
# ---------------------------------------------------------------------------


class CentralRiskAssessment(BaseModel):
    """Complete, strictly separated output of the Blackspot Zero Risk Intelligence Engine."""

    assessed_at_utc: str
    engine_version: str = "1.0.0"
    road_segment: RoadIdentifiers
    geometry_summary: dict[str, Any] = Field(default_factory=dict)

    # Strictly separated outputs (per specification)
    road_risk_score: RoadRiskScoreOutput
    speed_risk_score: SpeedRiskScoreOutput
    current_hazard_assessment: CurrentHazardAssessmentOutput
    visibility_assessment: VisibilityAssessmentOutput
    weather_assessment: WeatherAssessmentOutput
    data_confidence: DataConfidenceOutput
    recommended_interventions: RecommendedInterventionsOutput

    # Top-level safety & semantics guardrails
    is_accident_probability: Literal[False] = False
    historical_road_risk_modified: Literal[False] = False
    disclaimer: str = (
        "All Blackspot Zero risk scores are transparent engineering risk indices (0-100), "
        "NOT accident probabilities. Missing data is never treated as low risk, and single-image "
        "observations never rewrite historical road-design risk."
    )
