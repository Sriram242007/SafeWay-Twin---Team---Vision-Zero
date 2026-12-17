"""Road Safety Passport and Geospatial orchestration service for API routes."""

from __future__ import annotations

from typing import Any

from backend.db.hazard_store import HazardReportStore
from backend.db.road_store import RoadDataStore
from backend.schemas.roads import (
    CentroidPoint,
    ContributingFactorDTO,
    EvidenceItemDTO,
    NetworkSummaryResponse,
    RiskConfidenceDTO,
    RoadDetailResponse,
    RoadListItem,
    RoadListResponse,
    RoadRiskBreakdownResponse,
)
from src.geospatial.geometry import build_road_geometry
from src.geospatial.passport_repository import InvalidRoadIdentifierError, _normalize_risk_tier_value
from src.risk_engine.passport_models import RoadSafetyPassport
from src.risk_engine.passport_service import _record_to_passport


def parse_bbox(bbox_raw: str | None) -> tuple[float, float, float, float] | None:
    """Parse and validate a 'min_lon,min_lat,max_lon,max_lat' bounding box string."""
    if bbox_raw is None or not bbox_raw.strip():
        return None
    parts = [p.strip() for p in bbox_raw.split(",")]
    if len(parts) != 4:
        raise ValueError(
            "bbox must have exactly 4 comma-separated floats: min_lon,min_lat,max_lon,max_lat."
        )
    try:
        min_lon, min_lat, max_lon, max_lat = (float(p) for p in parts)
    except ValueError as exc:
        raise ValueError("bbox coordinates must be valid numeric floats.") from exc

    if not (-180.0 <= min_lon <= max_lon <= 180.0) or not (-90.0 <= min_lat <= max_lat <= 90.0):
        raise ValueError(
            "bbox coordinates out of WGS84 range or min exceeds max (min_lon<=max_lon, min_lat<=max_lat)."
        )
    return min_lon, min_lat, max_lon, max_lat


def parse_segment_identifier(raw_id: str) -> int | str:
    """Validate incoming path segment_id as either a positive integer ER_ID or DRRP_ROAD_ code."""
    cleaned = raw_id.strip()
    if not cleaned:
        raise InvalidRoadIdentifierError("Road segment identifier cannot be empty.")
    if cleaned.lstrip("+-").isdigit():
        val = int(cleaned)
        if val <= 0:
            raise InvalidRoadIdentifierError(f"ER_ID must be a positive integer, got {val}.")
        return val
    return cleaned


def _record_to_list_item(record: dict[str, Any], *, include_geometry: bool) -> RoadListItem:
    c_lon = record.get("centroid_lon")
    c_lat = record.get("centroid_lat")
    centroid = (
        CentroidPoint(lat=float(c_lat), lon=float(c_lon))
        if c_lon is not None and c_lat is not None
        else None
    )

    geojson: dict[str, Any] | None = None
    if include_geometry and record.get("geometry") is not None:
        geom = build_road_geometry(
            record.get("geometry"),
            centroid_lon=c_lon,
            centroid_lat=c_lat,
        )
        geojson = geom.geojson
        if centroid is None and geom.centroid is not None:
            centroid = CentroidPoint(**geom.centroid)

    return RoadListItem(
        er_id=int(record["ER_ID"]),
        drrp_road_id=record.get("DRRP_ROAD_"),
        district_id=record.get("district_id"),
        road_name=record.get("RoadName"),
        road_category=record.get("RoadCatego"),
        road_owner=record.get("RoadOwner"),
        surface_clean=record.get("surface_clean"),
        length_m=record.get("length_m"),
        min_curve_radius_m=record.get("min_curve_radius_m"),
        design_speed_kmph=record.get("design_speed_kmph"),
        advisory_speed_kmph=record.get("advisory_speed_kmph"),
        speed_geometry_gap_kmph=record.get("speed_geometry_gap_kmph"),
        speed_incompatibility_ratio=record.get("speed_incompatibility_ratio"),
        school_zone_flag=record.get("school_zone_flag"),
        passport_risk_score=record.get("passport_risk_score"),
        risk_tier=_normalize_risk_tier_value(record.get("risk_tier")),
        recommended_intervention=record.get("recommended_intervention"),
        centroid=centroid,
        geometry=geojson,
    )


class RoadApiService:
    """Application service coordinating RoadDataStore, Module 1 Passports, and Hazard reports."""

    def __init__(self, road_store: RoadDataStore, hazard_store: HazardReportStore) -> None:
        self._road_store = road_store
        self._hazard_store = hazard_store

    def get_summary(self) -> NetworkSummaryResponse:
        summary = self._road_store.get_summary()
        return NetworkSummaryResponse(**summary, visibility=None)

    def list_roads(
        self,
        *,
        bbox: str | None = None,
        district_id: int | None = None,
        road_category: str | None = None,
        risk_tier: str | None = None,
        school_zone_only: bool = False,
        include_geometry: bool = True,
        limit: int = 100,
        offset: int = 0,
    ) -> RoadListResponse:
        parsed_bbox = parse_bbox(bbox)
        page = self._road_store.query_roads(
            bbox=parsed_bbox,
            district_id=district_id,
            road_category=road_category,
            risk_tier=risk_tier,
            school_zone_only=school_zone_only,
            limit=limit,
            offset=offset,
            include_geometry=include_geometry,
        )
        items = [_record_to_list_item(rec, include_geometry=include_geometry) for rec in page.records]
        return RoadListResponse(
            total=page.total,
            limit=page.limit,
            offset=page.offset,
            items=items,
        )

    def _resolve_record_and_passport(self, segment_id: str) -> tuple[dict[str, Any], RoadSafetyPassport]:
        parsed_id = parse_segment_identifier(segment_id)
        matches = self._road_store.lookup(parsed_id)
        record = matches[0]
        passport = _record_to_passport(record, include_geometry=True)
        return record, passport

    def get_road_detail(self, segment_id: str) -> RoadDetailResponse:
        record, passport = self._resolve_record_and_passport(segment_id)
        list_item = _record_to_list_item(record, include_geometry=True)
        return RoadDetailResponse(
            **list_item.model_dump(),
            ER_ID=int(record["ER_ID"]),
            STATE_ID=record.get("STATE_ID"),
            BLOCK_ID=record.get("BLOCK_ID"),
            DISTRICT_I=record.get("DISTRICT_I"),
            DRRP_ROAD_=record.get("DRRP_ROAD_"),
            RoadCatego=record.get("RoadCatego"),
            RoadName=record.get("RoadName"),
            RoadOwner=record.get("RoadOwner"),
            district_imputed_flag=record.get("district_imputed_flag"),
            straight_dist_m=record.get("straight_dist_m"),
            sinuosity=record.get("sinuosity"),
            n_vertices=record.get("n_vertices"),
            vertex_density_per_km=record.get("vertex_density_per_km"),
            max_deflection_deg=record.get("max_deflection_deg"),
            mean_deflection_deg=record.get("mean_deflection_deg"),
            sharp_curve_count=record.get("sharp_curve_count"),
            hairpin_count=record.get("hairpin_count"),
            osm_highway=record.get("osm_highway"),
            surface_match_dist_m=record.get("surface_match_dist_m"),
            surface_dl_preds=record.get("surface_dl_preds"),
            nearest_habitation_m=record.get("nearest_habitation_m"),
            habitations_250m=record.get("habitations_250m"),
            pop_within_250m=record.get("pop_within_250m"),
            edu_pmgsy_250m=record.get("edu_pmgsy_250m"),
            medical_250m=record.get("medical_250m"),
            agro_250m=record.get("agro_250m"),
            transport_admin_250m=record.get("transport_admin_250m"),
            total_facilities_250m=record.get("total_facilities_250m"),
            osm_edu_150m=record.get("osm_edu_150m"),
            is_high_or_critical=record.get("is_high_or_critical"),
            split=record.get("split"),
            centroid_lon=record.get("centroid_lon"),
            centroid_lat=record.get("centroid_lat"),
            data_quality=passport.data_quality,
        )

    def get_road_risk(self, segment_id: str) -> RoadRiskBreakdownResponse:
        record, passport = self._resolve_record_and_passport(segment_id)
        er_id = passport.identifiers.ER_ID
        hazards_cnt = self._hazard_store.count_for_segment(er_id)

        factors = [
            ContributingFactorDTO(
                code=feat.feature_name,
                label=feat.feature_name.replace("_", " ").title(),
                domain=feat.domain,
                value=feat.value,
                unit=feat.unit,
                status=feat.status,
                impact_direction=feat.impact_direction,
                detail=feat.explanation,
            )
            for feat in passport.contributing_features
        ]

        surface_known = (
            passport.attributes.surface_clean is not None
            and passport.attributes.surface_clean.lower() != "unknown"
        )
        osm_known = (
            passport.attributes.osm_highway is not None
            and passport.attributes.osm_highway.lower() != "unmatched"
        )
        geom_ok = passport.geometry is not None and passport.geometry.is_valid

        evidence = [
            EvidenceItemDTO(
                source="pmgsy_drrp",
                label="Road geometry & alignment",
                status="present" if geom_ok else "missing",
                detail=(
                    f"{record.get('n_vertices')} vertices, length {record.get('length_m')} m"
                    if geom_ok
                    else "LineString geometry missing or invalid"
                ),
            ),
            EvidenceItemDTO(
                source="heigit_osm",
                label="Surface & OSM classification",
                status="present" if surface_known else "unknown",
                detail=(
                    f"Surface '{passport.attributes.surface_clean}' (OSM '{passport.attributes.osm_highway}')"
                    if surface_known
                    else "No HeiGIT/OSM surface match within 30 m"
                ),
            ),
            EvidenceItemDTO(
                source="pmgsy_osm_vru",
                label="Habitation & school exposure",
                status="present" if passport.attributes.habitations_250m is not None else "missing",
                detail=(
                    f"{passport.attributes.habitations_250m or 0} habitations, "
                    f"{passport.attributes.total_facilities_250m or 0} facilities within 250 m"
                ),
            ),
            EvidenceItemDTO(
                source="field_reports",
                label="Field hazard reports",
                status="present" if hazards_cnt > 0 else "missing",
                detail=(
                    f"{hazards_cnt} recorded hazard report(s) linked to ER_ID {er_id}"
                    if hazards_cnt > 0
                    else "No field hazard reports submitted yet"
                ),
            ),
        ]
        if not osm_known and surface_known:
            evidence[1].detail = f"Surface '{passport.attributes.surface_clean}'"

        dq = passport.data_quality
        confidence = RiskConfidenceDTO(
            score=dq.confidence_score,
            level=dq.confidence_level.value,
            completeness_score=dq.completeness_score,
            missing_inputs=dq.missing_fields,
            unknown_or_imputed_fields=dq.unknown_or_imputed_fields,
            notes=dq.confidence_reasons,
        )

        return RoadRiskBreakdownResponse(
            er_id=er_id,
            passport_risk_score=passport.passport_risk_score,
            risk_tier=passport.risk_tier.value,
            risk_tier_known=passport.risk_tier_known,
            dynamic_risk_score=None,
            safety_classification_note=passport.safety_classification_note,
            contributing_factors=factors,
            confidence=confidence,
            evidence=evidence,
            reported_hazards_count=hazards_cnt,
        )
