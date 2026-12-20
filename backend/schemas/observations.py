"""Schemas for driver alerts and photo checks, observed analytics, and the improvement tracker."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from src.interventions.models import InterventionCategory
from src.speed.schemas import SegmentEvaluationResult, TelemetryPoint
from src.vision.nighttime_hazard_detector import NighttimeHazardBox

SpeedSource = Literal["gps", "simulated"]
CheckStatus = Literal["checked", "unavailable"]
ImprovementStatus = Literal["planned", "in_progress", "completed", "verified"]
ImprovementOutcome = Literal["worked", "partly_worked", "not_worked"]


# ---------------------------------------------------------------------- driver


class DriverTelemetry(TelemetryPoint):
    """A speed reading. Only readings that say where they came from are kept for the analytics."""

    source: Optional[SpeedSource] = None


class ReportedHazardAhead(BaseModel):
    """Recent driver report further along the road. Never verified, so never presented as a detection."""

    hazard_type: str
    distance_m: float = Field(..., ge=0.0)
    report_count: int = Field(..., ge=1)
    latest_reported_at: str
    is_verified: Literal[False] = False


class DriverSpeedResponse(SegmentEvaluationResult):
    """Speed-geometry evaluation plus what other drivers reported ahead."""

    reported_hazards: list[ReportedHazardAhead] = Field(default_factory=list)


class PhotoFinding(BaseModel):
    """One model's share of a photo check. ``unavailable`` means it did not run, not that it found nothing."""

    status: CheckStatus
    reason: Optional[str] = None


class DetectionFinding(PhotoFinding):
    count: Optional[int] = Field(default=None, ge=0)
    detections: list[NighttimeHazardBox] = Field(default_factory=list)


class WeatherFinding(PhotoFinding):
    weather_class: Optional[Literal["clear", "foggy", "rainy"]] = None
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    probabilities: dict[str, float] = Field(default_factory=dict)


class DayNightFinding(PhotoFinding):
    label: Optional[Literal["day", "night", "unknown"]] = None
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    is_verified: Literal[False] = False


class LowLightFinding(BaseModel):
    """OpenCV brightness screening. It measures the photo and never certifies day, night or sight distance."""

    screening_status: Literal["likely_nighttime_or_low_light", "borderline_low_light", "likely_daytime"]
    nighttime_risk_score: float = Field(..., ge=0.0, le=1.0)
    low_visibility_index: float = Field(..., ge=0.0, le=1.0)
    visibility_tier: Literal["good", "moderate", "poor", "severe"]
    mean_luminance: float
    michelson_contrast: float
    laplacian_var: float
    dark_channel_mean: float


class PhotoCheckResponse(BaseModel):
    """Every vision model on one photo, each reported on its own."""

    er_id: Optional[int] = None
    image_width: int = Field(..., gt=0)
    image_height: int = Field(..., gt=0)
    potholes: DetectionFinding
    road_users: DetectionFinding
    weather: WeatherFinding
    day_night: DayNightFinding
    low_light: LowLightFinding


# ---------------------------------------------------------------------- analytics


class SpeedHotspot(BaseModel):
    """Observed speeds on one road against its weather-adjusted advisory."""

    er_id: int
    road_name: Optional[str] = None
    district_id: Optional[int] = None
    risk_tier: str
    readings: int = Field(..., ge=1)
    over_advisory_share: float = Field(..., ge=0.0, le=1.0)
    mean_speed_kmph: float
    p85_speed_kmph: float
    max_speed_kmph: float
    mean_excess_kmph: float
    enough_readings: bool


class SpeedGapBand(BaseModel):
    label: str
    segments: int = Field(..., ge=0)


class SpeedGapRoad(BaseModel):
    er_id: int
    road_name: Optional[str] = None
    district_id: Optional[int] = None
    risk_tier: str
    design_speed_kmph: float
    advisory_speed_kmph: float
    gap_kmph: float


class SpeedGapOverview(BaseModel):
    """Passport data only: category design speed against the estimated curve advisory."""

    segments_with_gap: int
    total_segments: int
    bands: list[SpeedGapBand]
    largest: list[SpeedGapRoad]


class SpeedAnalyticsResponse(BaseModel):
    source: SpeedSource
    readings_by_source: dict[str, int]
    min_readings_for_hotspot: int
    hotspots: list[SpeedHotspot]
    design_gap: Optional[SpeedGapOverview] = None


class CountItem(BaseModel):
    key: str
    count: int = Field(..., ge=0)


class VisibilityRoad(BaseModel):
    er_id: int
    road_name: Optional[str] = None
    photos: int
    mean_low_visibility_index: Optional[float] = None
    low_light_photos: int
    potholes_found: int


class PhotoCheckRow(BaseModel):
    er_id: Optional[int] = None
    road_name: Optional[str] = None
    source: Literal["driver", "authority"]
    day_night: Optional[str] = None
    day_night_confidence: Optional[float] = None
    weather_class: Optional[str] = None
    weather_confidence: Optional[float] = None
    low_visibility_index: Optional[float] = None
    visibility_tier: Optional[str] = None
    screening_status: Optional[str] = None
    pothole_count: Optional[int] = None
    road_user_count: Optional[int] = None
    checked_at: str


class VisibilityAnalyticsResponse(BaseModel):
    total_photos: int
    by_day_night: list[CountItem]
    by_weather: list[CountItem]
    by_visibility: list[CountItem]
    by_screening: list[CountItem]
    roads: list[VisibilityRoad]
    recent: list[PhotoCheckRow]


# ---------------------------------------------------------------------- improvements


class ImprovementCreate(BaseModel):
    er_id: int = Field(..., gt=0)
    category: InterventionCategory
    note: Optional[str] = Field(default=None, max_length=1000)
    planned_cost_inr: Optional[float] = Field(default=None, ge=0.0)


class ImprovementStatusUpdate(BaseModel):
    """Work moves one step at a time; ``verified`` is only reachable through the verify endpoint."""

    status: Literal["planned", "in_progress", "completed"]


class ImprovementVerify(BaseModel):
    outcome: ImprovementOutcome
    note: str = Field(..., min_length=10, max_length=1000, description="What the official saw on site.")


class ImprovementEvidence(BaseModel):
    evidence_id: str
    stage: Literal["before", "after"]
    readings: PhotoCheckResponse
    added_by: str
    added_at: str


class SpeedPeriod(BaseModel):
    readings: int = Field(..., ge=0)
    over_advisory_share: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    p85_speed_kmph: Optional[float] = None


class ImprovementComparison(BaseModel):
    """Counts either side of completion. Too few readings stay blank; nothing here is a crash forecast."""

    reports_before: int
    reports_after: int
    speed_before: SpeedPeriod
    speed_after: SpeedPeriod
    days_since_completion: Optional[float] = None


class Improvement(BaseModel):
    improvement_id: str
    er_id: int
    road_name: Optional[str] = None
    district_id: Optional[int] = None
    risk_tier: str
    passport_risk_score: Optional[float] = None
    category: str
    note: Optional[str] = None
    planned_cost_inr: Optional[float] = None
    status: ImprovementStatus
    created_by: str
    created_at: str
    completed_at: Optional[str] = None
    verified_by: Optional[str] = None
    verified_at: Optional[str] = None
    outcome: Optional[ImprovementOutcome] = None
    verification_note: Optional[str] = None
    evidence: list[ImprovementEvidence] = Field(default_factory=list)
    comparison: ImprovementComparison


class ImprovementList(BaseModel):
    items: list[Improvement]
