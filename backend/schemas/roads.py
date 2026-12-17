"""Pydantic schemas for Road Safety Passport and Geospatial road endpoints."""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from src.risk_engine.passport_models import DataCompletenessReport


class CentroidPoint(BaseModel):
    """WGS84 centroid coordinate pair."""

    lat: float
    lon: float


class RoadListItem(BaseModel):
    """Road segment summary returned by GET /api/roads and GET /api/interventions."""

    er_id: int
    drrp_road_id: Optional[str] = None
    district_id: Optional[int] = None
    road_name: Optional[str] = None
    road_category: Optional[str] = None
    road_owner: Optional[str] = None
    surface_clean: Optional[str] = None
    length_m: Optional[float] = None
    min_curve_radius_m: Optional[float] = None
    design_speed_kmph: Optional[float] = None
    advisory_speed_kmph: Optional[float] = None
    speed_geometry_gap_kmph: Optional[float] = None
    speed_incompatibility_ratio: Optional[float] = None
    school_zone_flag: Optional[int] = None
    passport_risk_score: Optional[float] = None
    risk_tier: str
    recommended_intervention: Optional[str] = None
    centroid: Optional[CentroidPoint] = None
    geometry: Optional[dict[str, Any]] = None


class RoadListResponse(BaseModel):
    """Paginated list of road segments."""

    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)
    items: list[RoadListItem] = Field(default_factory=list)


class RoadDetailResponse(RoadListItem):
    """Full Road Safety Passport record preserving all dataset columns and GeoJSON geometry."""

    ER_ID: int
    STATE_ID: Optional[int] = None
    BLOCK_ID: Optional[int] = None
    DISTRICT_I: Optional[float | int] = None
    DRRP_ROAD_: Optional[str] = None
    RoadCatego: Optional[str] = None
    RoadName: Optional[str] = None
    RoadOwner: Optional[str] = None
    district_imputed_flag: Optional[int] = None
    straight_dist_m: Optional[float] = None
    sinuosity: Optional[float] = None
    n_vertices: Optional[int] = None
    vertex_density_per_km: Optional[float] = None
    max_deflection_deg: Optional[float] = None
    mean_deflection_deg: Optional[float] = None
    sharp_curve_count: Optional[int] = None
    hairpin_count: Optional[int] = None
    osm_highway: Optional[str] = None
    surface_match_dist_m: Optional[float] = None
    surface_dl_preds: Optional[int] = None
    nearest_habitation_m: Optional[float] = None
    habitations_250m: Optional[int] = None
    pop_within_250m: Optional[float] = None
    edu_pmgsy_250m: Optional[int] = None
    medical_250m: Optional[int] = None
    agro_250m: Optional[int] = None
    transport_admin_250m: Optional[int] = None
    total_facilities_250m: Optional[int] = None
    osm_edu_150m: Optional[int] = None
    is_high_or_critical: Optional[int] = None
    split: Optional[str] = None
    centroid_lon: Optional[float] = None
    centroid_lat: Optional[float] = None
    data_quality: DataCompletenessReport


class NetworkSummaryResponse(BaseModel):
    """Network-wide distributions and filter lists for Dashboard and Map."""

    total_segments: int
    risk_tier_distribution: dict[str, int]
    surface_distribution: dict[str, int]
    intervention_distribution: dict[str, int]
    school_zone_segments: int
    speed_incompatible_segments: int
    unique_districts: int
    districts: list[int]
    road_categories: list[str]
    visibility: Optional[dict[str, Any]] = None


class ContributingFactorDTO(BaseModel):
    """Structured explanation of a single road risk factor."""

    code: str
    label: str
    domain: str
    value: Any = None
    unit: Optional[str] = None
    status: Literal["observed", "imputed", "unknown", "missing"]
    impact_direction: str
    detail: str


class RiskConfidenceDTO(BaseModel):
    """Confidence and completeness breakdown for a segment's risk profile."""

    score: float = Field(..., ge=0.0, le=1.0)
    level: str
    completeness_score: float = Field(..., ge=0.0, le=1.0)
    missing_inputs: list[str] = Field(default_factory=list)
    unknown_or_imputed_fields: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class EvidenceItemDTO(BaseModel):
    """Provenance record for an underlying data source."""

    source: str
    label: str
    status: Literal["present", "missing", "unknown"]
    detail: str


class RoadRiskBreakdownResponse(BaseModel):
    """Detailed risk attribution, confidence, and evidence for GET /api/roads/{segment_id}/risk."""

    er_id: int
    passport_risk_score: Optional[float] = None
    risk_tier: str
    risk_tier_known: bool
    dynamic_risk_score: Optional[float] = None
    safety_classification_note: str
    contributing_factors: list[ContributingFactorDTO] = Field(default_factory=list)
    confidence: RiskConfidenceDTO
    evidence: list[EvidenceItemDTO] = Field(default_factory=list)
    reported_hazards_count: int = 0
