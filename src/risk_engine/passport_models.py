"""Pydantic v2 domain models for Module 1: Road Safety Passport."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.geospatial.geometry import RoadGeometry


class RiskTier(str, Enum):
    """Existing passport risk tiers plus explicit unknown fallback."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


class ConfidenceLevel(str, Enum):
    """Evidence confidence levels derived from field completeness and surface match."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class RoadIdentifiers(BaseModel):
    """Original and normalized road identifiers preserved from the processed dataset."""

    ER_ID: int
    DRRP_ROAD_: str | None = None
    STATE_ID: int | None = None
    BLOCK_ID: int | None = None
    DISTRICT_I: float | int | None = None
    district_id: int | None = None
    district_imputed_flag: int | None = None
    RoadName: str | None = None
    RoadCatego: str | None = None
    RoadOwner: str | None = None
    split: str | None = None


class RoadAttributes(BaseModel):
    """Observed road geometry metrics, speed-geometry, surface, and VRU attributes.

    All fields correspond directly to columns in ``tn_road_safety_passport_full.parquet``.
    """

    length_m: float | None = None
    straight_dist_m: float | None = None
    sinuosity: float | None = None
    n_vertices: int | None = None
    vertex_density_per_km: float | None = None
    max_deflection_deg: float | None = None
    mean_deflection_deg: float | None = None
    sharp_curve_count: int | None = None
    hairpin_count: int | None = None
    min_curve_radius_m: float | None = None
    design_speed_kmph: float | None = None
    advisory_speed_kmph: float | None = None
    speed_geometry_gap_kmph: float | None = None
    speed_incompatibility_ratio: float | None = None
    osm_highway: str | None = None
    surface_clean: str | None = None
    surface_match_dist_m: float | None = None
    surface_dl_preds: int | None = None
    nearest_habitation_m: float | None = None
    habitations_250m: int | None = None
    pop_within_250m: float | None = None
    edu_pmgsy_250m: int | None = None
    medical_250m: int | None = None
    agro_250m: int | None = None
    transport_admin_250m: int | None = None
    total_facilities_250m: int | None = None
    osm_edu_150m: int | None = None
    school_zone_flag: int | None = None
    centroid_lon: float | None = None
    centroid_lat: float | None = None


class ContributingFeature(BaseModel):
    """Structured explanation for an observed, imputed, unknown, or missing road feature."""

    feature_name: str
    domain: str
    value: Any
    unit: str | None = None
    status: Literal["observed", "imputed", "unknown", "missing"]
    impact_direction: Literal["risk_increasing", "elevated_attention", "neutral_or_baseline", "unknown"]
    explanation: str


class InterventionRecommendation(BaseModel):
    """Existing recommended intervention from the processed Road Safety Passport dataset."""

    code: str
    title: str
    description: str
    is_known: bool
    source: str = Field(default="existing_passport_dataset")


class DataCompletenessReport(BaseModel):
    """Field-level completeness and evidence confidence metrics for a road segment."""

    completeness_score: float = Field(ge=0.0, le=1.0)
    present_fields_count: int = Field(ge=0)
    total_tracked_fields: int = Field(ge=1)
    missing_fields: list[str] = Field(default_factory=list)
    unknown_or_imputed_fields: list[str] = Field(default_factory=list)
    confidence_score: float = Field(ge=0.0, le=1.0)
    confidence_level: ConfidenceLevel
    confidence_reasons: list[str] = Field(default_factory=list)


class RoadSafetyPassport(BaseModel):
    """Complete Module 1 Road Safety Passport view for a single road segment."""

    identifiers: RoadIdentifiers
    geometry: RoadGeometry | None = None
    attributes: RoadAttributes
    passport_risk_score: float | None = Field(
        default=None,
        description="Existing passport_risk_score from the dataset; never artificially generated.",
    )
    risk_tier: RiskTier
    risk_tier_known: bool
    is_high_or_critical: bool | None = Field(
        default=None,
        description="True for high/critical, False for low/medium, None when risk_tier is unknown.",
    )
    safety_classification_note: str
    contributing_features: list[ContributingFeature] = Field(default_factory=list)
    intervention: InterventionRecommendation
    data_quality: DataCompletenessReport


class PassportFilterResult(BaseModel):
    """Paginated query result returned by ``RoadSafetyPassportService.filter_passports``."""

    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    items: list[RoadSafetyPassport] = Field(default_factory=list)
