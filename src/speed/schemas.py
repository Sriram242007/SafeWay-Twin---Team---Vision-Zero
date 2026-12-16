"""Pydantic v2 schemas for Module 2: Speed–Geometry Intelligence."""

from __future__ import annotations

from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator


class WeatherCondition(str, Enum):
    """Supported weather and lighting conditions affecting surface friction and sight distance."""

    DAY_CLEAR = "day_clear"
    RAINY = "rainy"
    FOGGY = "foggy"
    NIGHT = "night"
    NIGHT_RAINY = "night_rainy"
    NIGHT_FOGGY = "night_foggy"


class CompatibilityStatus(str, Enum):
    """Overall speed-geometry compatibility classification."""

    SAFE = "SAFE"
    CAUTION = "CAUTION"
    UNSAFE_MODERATE = "UNSAFE_MODERATE"
    UNSAFE_CRITICAL = "UNSAFE_CRITICAL"


class LegalLimitStatus(str, Enum):
    """Provenance status of a segment's legal speed limit."""

    VERIFIED = "VERIFIED"
    UNAVAILABLE = "UNAVAILABLE"


class AdvisoryCertificationStatus(str, Enum):
    """Certification status of an advisory speed value."""

    ENGINEER_APPROVED = "ENGINEER_APPROVED"
    ESTIMATED_UNCERTIFIED = "ESTIMATED_UNCERTIFIED"


class HazardType(str, Enum):
    """Types of upcoming road-geometry or operational hazards."""

    HAIRPIN_CURVE = "HAIRPIN_CURVE"
    SHARP_CURVE = "SHARP_CURVE"
    MODERATE_CURVE = "MODERATE_CURVE"
    SPEED_GEOMETRY_MISMATCH = "SPEED_GEOMETRY_MISMATCH"
    SCHOOL_ZONE = "SCHOOL_ZONE"
    LEGAL_SPEED_ZONE = "LEGAL_SPEED_ZONE"


class WarningType(str, Enum):
    """Structured warning event categories."""

    LEGAL_SPEED_LIMIT_EXCEEDED = "LEGAL_SPEED_LIMIT_EXCEEDED"
    ADVISORY_SPEED_EXCEEDED = "ADVISORY_SPEED_EXCEEDED"
    HIGH_RISK_CURVE_APPROACH = "HIGH_RISK_CURVE_APPROACH"
    SPEED_GEOMETRY_MISMATCH = "SPEED_GEOMETRY_MISMATCH"
    SCHOOL_ZONE_APPROACH = "SCHOOL_ZONE_APPROACH"


class WarningSeverity(str, Enum):
    """Warning severity levels."""

    INFO = "INFO"
    CAUTION = "CAUTION"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class WarningStage(str, Enum):
    """Spatial/temporal proximity stage for advance warnings."""

    ADVANCE = "ADVANCE"
    URGENT = "URGENT"
    IMMINENT = "IMMINENT"
    ON_HAZARD = "ON_HAZARD"


class ReferenceSpeedType(str, Enum):
    """Exact type and certification of the speed threshold used in a warning."""

    VERIFIED_LEGAL_LIMIT = "VERIFIED_LEGAL_LIMIT"
    ENGINEER_APPROVED_ADVISORY = "ENGINEER_APPROVED_ADVISORY"
    ESTIMATED_CURVE_ADVISORY_UNCERTIFIED = "ESTIMATED_CURVE_ADVISORY_UNCERTIFIED"
    WEATHER_ADJUSTED_ADVISORY_UNCERTIFIED = "WEATHER_ADJUSTED_ADVISORY_UNCERTIFIED"


class TravelDirection(str, Enum):
    """Travel direction along a road segment geometry."""

    FORWARD = "forward"
    REVERSE = "reverse"


class GeoPoint(BaseModel):
    """WGS84 geographic point (EPSG:4326)."""

    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)


class CurveHazard(BaseModel):
    """A localized curve hazard extracted from a Road Safety Passport segment."""

    hazard_id: str
    er_id: int
    hazard_type: HazardType
    chainage_m: float = Field(..., ge=0.0)
    location: GeoPoint
    deflection_deg: float = Field(..., ge=0.0)
    curve_radius_m: float = Field(..., gt=0.0)
    estimated_advisory_speed_kmph: float = Field(..., gt=0.0)
    engineer_approved_advisory_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    is_advisory_officially_certified: bool = False
    description: str


class RoadGeometryProfile(BaseModel):
    """Road geometry and speed metadata retrieved from validated Road Safety Passport data."""

    er_id: int
    road_name: str
    road_category: str
    district_id: int
    surface_clean: str
    length_m: float = Field(..., gt=0.0)
    min_curve_radius_m: float = Field(..., gt=0.0)
    sharp_curve_count: int = Field(..., ge=0)
    hairpin_count: int = Field(..., ge=0)
    max_deflection_deg: float = Field(..., ge=0.0)
    sinuosity: float = Field(..., ge=1.0)
    school_zone_flag: int = Field(..., ge=0, le=1)
    passport_risk_score: float = Field(..., ge=0.0, le=100.0)
    risk_tier: str
    category_design_speed_kmph: float = Field(
        ...,
        gt=0.0,
        description="Road-category engineering reference speed. Never treated as a legally posted speed limit.",
    )
    category_design_speed_is_legal_limit: Literal[False] = False
    passport_estimated_advisory_speed_kmph: float = Field(
        ...,
        gt=0.0,
        description="Geometry-estimated curve advisory speed from Road Safety Passport (IRC:73 formula).",
    )
    passport_advisory_is_officially_certified: Literal[False] = False
    speed_geometry_gap_kmph: float = Field(..., ge=0.0)
    speed_incompatibility_ratio: float = Field(..., ge=0.0)
    centroid: GeoPoint
    coordinates_wgs84: list[tuple[float, float]] = Field(
        ...,
        min_length=2,
        description="LineString coordinates in EPSG:4326 as (lon, lat) pairs.",
    )
    curve_hazards: list[CurveHazard] = Field(default_factory=list)


class SpeedProfileZone(BaseModel):
    """Sub-segment speed profile override for a specific chainage range [start_m, end_m]."""

    zone_id: str
    start_chainage_m: float = Field(..., ge=0.0)
    end_chainage_m: float = Field(..., gt=0.0)
    verified_legal_speed_limit_kmph: Optional[float] = Field(default=None, gt=0.0)
    legal_limit_verified: bool = False
    legal_limit_source: Optional[str] = None
    engineer_approved_advisory_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    advisory_approved_by: Optional[str] = None
    reason_note: Optional[str] = None

    @model_validator(mode="after")
    def _validate_zone(self) -> "SpeedProfileZone":
        if self.end_chainage_m <= self.start_chainage_m:
            raise ValueError("end_chainage_m must be strictly greater than start_chainage_m.")
        if self.verified_legal_speed_limit_kmph is not None:
            if not self.legal_limit_verified:
                raise ValueError(
                    "verified_legal_speed_limit_kmph requires legal_limit_verified=True; never invent unverified limits."
                )
            if not self.legal_limit_source or not self.legal_limit_source.strip():
                raise ValueError("verified_legal_speed_limit_kmph requires a non-empty legal_limit_source.")
        if self.legal_limit_verified and self.verified_legal_speed_limit_kmph is None:
            raise ValueError("legal_limit_verified=True requires verified_legal_speed_limit_kmph.")
        if self.engineer_approved_advisory_speed_kmph is not None:
            if not self.advisory_approved_by or not self.advisory_approved_by.strip():
                raise ValueError("engineer_approved_advisory_speed_kmph requires a non-empty advisory_approved_by.")
        return self


class SegmentSpeedProfile(BaseModel):
    """Road segment-based speed profile carrying optional verified legal and engineer-approved speeds."""

    er_id: int
    verified_legal_speed_limit_kmph: Optional[float] = Field(default=None, gt=0.0)
    legal_limit_verified: bool = False
    legal_limit_source: Optional[str] = None
    engineer_approved_advisory_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    advisory_approved_by: Optional[str] = None
    zones: list[SpeedProfileZone] = Field(default_factory=list)
    notes: Optional[str] = None

    @model_validator(mode="after")
    def _validate_profile(self) -> "SegmentSpeedProfile":
        if self.verified_legal_speed_limit_kmph is not None:
            if not self.legal_limit_verified:
                raise ValueError(
                    "verified_legal_speed_limit_kmph requires legal_limit_verified=True; never invent unverified limits."
                )
            if not self.legal_limit_source or not self.legal_limit_source.strip():
                raise ValueError("verified_legal_speed_limit_kmph requires a non-empty legal_limit_source.")
        if self.legal_limit_verified and self.verified_legal_speed_limit_kmph is None:
            raise ValueError("legal_limit_verified=True requires verified_legal_speed_limit_kmph.")
        if self.engineer_approved_advisory_speed_kmph is not None:
            if not self.advisory_approved_by or not self.advisory_approved_by.strip():
                raise ValueError("engineer_approved_advisory_speed_kmph requires a non-empty advisory_approved_by.")
        return self


class WarningConfig(BaseModel):
    """Configurable thresholds and policy switches for the Module 2 warning system."""

    # Geometry & curve classification constants (IRC:73 aligned)
    superelevation_plus_friction: float = Field(default=0.22, gt=0.05, le=0.5)
    min_curve_analysis_angle_deg: float = Field(default=8.0, ge=1.0, le=45.0)
    moderate_curve_angle_deg: float = Field(default=15.0, ge=5.0, le=60.0)
    sharp_curve_angle_deg: float = Field(default=30.0, ge=10.0, le=90.0)
    hairpin_angle_deg: float = Field(default=75.0, ge=45.0, le=175.0)
    high_risk_curve_radius_m: float = Field(default=60.0, gt=0.0)
    min_advisory_speed_kmph: float = Field(default=15.0, ge=5.0, le=40.0)
    advisory_rounding_step_kmph: float = Field(default=5.0, gt=0.0)

    # Speed excess thresholds (km/h)
    legal_limit_warning_margin_kmph: float = Field(default=0.0, ge=0.0)
    legal_limit_critical_excess_kmph: float = Field(default=15.0, gt=0.0)
    advisory_caution_excess_kmph: float = Field(default=1.0, ge=0.0)
    advisory_warning_excess_kmph: float = Field(default=8.0, gt=0.0)
    advisory_critical_excess_kmph: float = Field(default=18.0, gt=0.0)

    # Static & dynamic speed-geometry mismatch thresholds
    static_mismatch_gap_kmph: float = Field(default=10.0, ge=0.0)
    static_mismatch_ratio: float = Field(default=0.20, ge=0.0, le=1.0)

    # Lookahead & advance warning thresholds
    lookahead_distance_m: float = Field(default=350.0, gt=0.0)
    advance_warning_distance_m: float = Field(default=250.0, gt=0.0)
    urgent_warning_distance_m: float = Field(default=120.0, gt=0.0)
    imminent_warning_distance_m: float = Field(default=50.0, gt=0.0)
    advance_tth_s: float = Field(default=12.0, gt=0.0)
    urgent_tth_s: float = Field(default=6.0, gt=0.0)
    imminent_tth_s: float = Field(default=3.0, gt=0.0)

    # Vehicle deceleration model for curve approach risk
    driver_reaction_time_s: float = Field(default=1.5, ge=0.5, le=4.0)
    comfortable_decel_mps2: float = Field(default=2.5, gt=0.5, le=6.0)
    braking_safety_margin_factor: float = Field(default=1.15, ge=1.0, le=2.0)

    # Weather & surface factors applied only to derived weather-adjusted advisory estimate
    weather_speed_factors: dict[str, float] = Field(
        default_factory=lambda: {
            WeatherCondition.DAY_CLEAR.value: 1.00,
            WeatherCondition.RAINY.value: 0.80,
            WeatherCondition.FOGGY.value: 0.75,
            WeatherCondition.NIGHT.value: 0.85,
            WeatherCondition.NIGHT_RAINY.value: 0.70,
            WeatherCondition.NIGHT_FOGGY.value: 0.65,
        }
    )
    unpaved_surface_factor: float = Field(default=0.85, gt=0.4, le=1.0)
    use_weather_adjusted_advisory_for_warnings: bool = True

    # Feature toggles & deduplication
    enable_legal_limit_warnings: bool = True
    enable_advisory_warnings: bool = True
    enable_curve_approach_warnings: bool = True
    enable_mismatch_warnings: bool = True
    enable_school_zone_warnings: bool = True
    deduplicate_cooldown_m: float = Field(default=75.0, ge=0.0)
    max_snap_distance_m: float = Field(default=150.0, gt=0.0)


class SpeedComparisonResult(BaseModel):
    """Comparison of GPS vehicle speed against verified legal limits and advisory speeds."""

    observed_speed_kmph: float = Field(..., ge=0.0)
    category_design_speed_kmph: float = Field(..., gt=0.0)
    category_design_speed_is_legal_limit: Literal[False] = False

    verified_legal_speed_limit_kmph: Optional[float] = Field(default=None, gt=0.0)
    legal_limit_status: LegalLimitStatus
    legal_limit_source: Optional[str] = None
    legal_limit_excess_kmph: Optional[float] = None
    exceeds_verified_legal_limit: Optional[bool] = None
    legal_limit_note: str

    engineer_approved_advisory_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    advisory_approved_by: Optional[str] = None
    geometry_estimated_advisory_speed_kmph: float = Field(..., gt=0.0)
    compared_advisory_speed_kmph: float = Field(..., gt=0.0)
    weather_adjusted_advisory_speed_kmph: float = Field(..., gt=0.0)
    advisory_speed_certification: AdvisoryCertificationStatus
    is_advisory_officially_certified: bool
    advisory_excess_kmph: float
    weather_adjusted_excess_kmph: float
    exceeds_advisory_speed: bool
    exceeds_weather_adjusted_advisory: bool
    advisory_provenance_note: str


class SpeedGeometryMismatch(BaseModel):
    """Assessment of static (road-design) and dynamic (vehicle-speed) speed-geometry mismatches."""

    has_static_design_mismatch: bool
    has_legal_vs_advisory_mismatch: bool
    has_dynamic_speed_mismatch: bool
    static_gap_kmph: float = Field(..., ge=0.0)
    static_incompatibility_ratio: float = Field(..., ge=0.0)
    dynamic_excess_kmph: float
    mismatch_severity: WarningSeverity
    reasons: list[str] = Field(..., min_length=1)


class UpcomingHazardDistance(BaseModel):
    """Distance, physics braking requirement, and risk assessment for an upcoming hazard."""

    hazard_id: str
    er_id: int
    hazard_type: HazardType
    distance_m: float = Field(..., ge=0.0)
    time_to_hazard_s: Optional[float] = Field(default=None, ge=0.0)
    required_deceleration_distance_m: Optional[float] = Field(default=None, ge=0.0)
    location: GeoPoint
    chainage_m: float = Field(..., ge=0.0)
    curve_radius_m: Optional[float] = Field(default=None, gt=0.0)
    deflection_deg: Optional[float] = Field(default=None, ge=0.0)
    target_advisory_speed_kmph: Optional[float] = Field(default=None, gt=0.0)
    is_target_officially_certified: bool = False
    is_high_risk_approach: bool = False
    reasons: list[str] = Field(default_factory=list)


class AdvanceWarningEvent(BaseModel):
    """Structured warning event with mandatory reasons and explicit threshold provenance."""

    event_id: str
    timestamp_utc: str
    er_id: int
    road_name: str
    warning_type: WarningType
    severity: WarningSeverity
    stage: WarningStage
    distance_to_hazard_m: Optional[float] = Field(default=None, ge=0.0)
    time_to_hazard_s: Optional[float] = Field(default=None, ge=0.0)
    observed_speed_kmph: float = Field(..., ge=0.0)
    reference_speed_kmph: float = Field(..., gt=0.0)
    excess_speed_kmph: float
    reference_speed_type: ReferenceSpeedType
    is_reference_officially_certified: bool
    reasons: list[str] = Field(..., min_length=1)
    reason_codes: list[str] = Field(default_factory=list)
    recommended_action: str
    voice_alert_code: str
    vehicle_location: GeoPoint
    hazard_location: Optional[GeoPoint] = None


class TelemetryPoint(BaseModel):
    """Single GPS telemetry input observation."""

    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    observed_speed_kmph: float = Field(..., ge=0.0, le=300.0)
    er_id: Optional[int] = None
    direction: TravelDirection = TravelDirection.FORWARD
    weather_condition: WeatherCondition = WeatherCondition.DAY_CLEAR
    timestamp_utc: Optional[str] = None
    chainage_m: Optional[float] = Field(default=None, ge=0.0)


class SegmentEvaluationResult(BaseModel):
    """Complete Module 2 speed-geometry evaluation for a vehicle observation."""

    matched_er_id: int
    road_name: str
    road_category: str
    vehicle_location: GeoPoint
    chainage_m: float = Field(..., ge=0.0)
    snap_distance_m: float = Field(..., ge=0.0)
    direction: TravelDirection
    weather_condition: WeatherCondition
    speed_comparison: SpeedComparisonResult
    mismatch: SpeedGeometryMismatch
    next_hazard: Optional[UpcomingHazardDistance] = None
    distance_to_next_hazard_m: Optional[float] = None
    upcoming_hazards: list[UpcomingHazardDistance] = Field(default_factory=list)
    high_risk_curve_approaches: list[UpcomingHazardDistance] = Field(default_factory=list)
    compatibility_status: CompatibilityStatus
    voice_alert_code: str
    recommended_speed_message: str
    warnings: list[AdvanceWarningEvent] = Field(default_factory=list)
    api_evaluate_payload: dict = Field(default_factory=dict)


class RouteSimulationWaypointResult(BaseModel):
    """Evaluation summary for one simulated waypoint along a route."""

    step_index: int
    timestamp_utc: str
    er_id: int
    road_name: str
    route_distance_m: float = Field(..., ge=0.0)
    segment_chainage_m: float = Field(..., ge=0.0)
    location: GeoPoint
    observed_speed_kmph: float = Field(..., ge=0.0)
    compatibility_status: CompatibilityStatus
    distance_to_next_hazard_m: Optional[float] = Field(default=None, ge=0.0)
    next_hazard_type: Optional[HazardType] = None
    verified_legal_speed_limit_kmph: Optional[float] = None
    compared_advisory_speed_kmph: float
    is_advisory_officially_certified: bool
    warnings_triggered: list[AdvanceWarningEvent] = Field(default_factory=list)


class RouteSimulationResult(BaseModel):
    """Structured JSON-serializable output of a route simulation run."""

    scenario_name: str
    er_ids: list[int]
    direction: TravelDirection
    weather_condition: WeatherCondition
    total_waypoints: int
    total_distance_m: float = Field(..., ge=0.0)
    total_warnings: int = Field(..., ge=0)
    warnings_by_type: dict[str, int] = Field(default_factory=dict)
    warnings_by_severity: dict[str, int] = Field(default_factory=dict)
    min_distance_to_hazard_m: Optional[float] = None
    max_observed_speed_kmph: float = Field(..., ge=0.0)
    max_excess_speed_kmph: float = 0.0
    legal_limit_violations: int = Field(..., ge=0)
    advisory_violations: int = Field(..., ge=0)
    high_risk_curve_approaches_count: int = Field(..., ge=0)
    waypoints: list[RouteSimulationWaypointResult] = Field(default_factory=list)
    warning_events: list[AdvanceWarningEvent] = Field(default_factory=list)
