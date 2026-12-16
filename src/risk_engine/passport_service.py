"""High-level Module 1 service for querying and displaying Road Safety Passports."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from src.geospatial.geometry import RoadGeometry, build_road_geometry
from src.geospatial.passport_repository import (
    DEFAULT_PASSPORT_PARQUET,
    RoadPassportRepository,
)

from .passport_explainer import (
    assess_data_completeness_and_confidence,
    explain_contributing_features,
    explain_intervention,
    normalize_existing_risk,
)
from .passport_models import (
    PassportFilterResult,
    RoadAttributes,
    RoadIdentifiers,
    RoadSafetyPassport,
)


def _record_to_passport(
    record: dict[str, Any],
    *,
    include_geometry: bool = True,
) -> RoadSafetyPassport:
    """Convert a raw repository record dictionary into a ``RoadSafetyPassport``."""
    identifiers = RoadIdentifiers(
        ER_ID=int(record["ER_ID"]),
        DRRP_ROAD_=record.get("DRRP_ROAD_"),
        STATE_ID=record.get("STATE_ID"),
        BLOCK_ID=record.get("BLOCK_ID"),
        DISTRICT_I=record.get("DISTRICT_I"),
        district_id=record.get("district_id"),
        district_imputed_flag=record.get("district_imputed_flag"),
        RoadName=record.get("RoadName"),
        RoadCatego=record.get("RoadCatego"),
        RoadOwner=record.get("RoadOwner"),
        split=record.get("split"),
    )

    attributes = RoadAttributes(
        length_m=record.get("length_m"),
        straight_dist_m=record.get("straight_dist_m"),
        sinuosity=record.get("sinuosity"),
        n_vertices=record.get("n_vertices"),
        vertex_density_per_km=record.get("vertex_density_per_km"),
        max_deflection_deg=record.get("max_deflection_deg"),
        mean_deflection_deg=record.get("mean_deflection_deg"),
        sharp_curve_count=record.get("sharp_curve_count"),
        hairpin_count=record.get("hairpin_count"),
        min_curve_radius_m=record.get("min_curve_radius_m"),
        design_speed_kmph=record.get("design_speed_kmph"),
        advisory_speed_kmph=record.get("advisory_speed_kmph"),
        speed_geometry_gap_kmph=record.get("speed_geometry_gap_kmph"),
        speed_incompatibility_ratio=record.get("speed_incompatibility_ratio"),
        osm_highway=record.get("osm_highway"),
        surface_clean=record.get("surface_clean"),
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
        school_zone_flag=record.get("school_zone_flag"),
        centroid_lon=record.get("centroid_lon"),
        centroid_lat=record.get("centroid_lat"),
    )

    geometry: RoadGeometry | None = None
    if include_geometry:
        geometry = build_road_geometry(
            record.get("geometry"),
            centroid_lon=record.get("centroid_lon"),
            centroid_lat=record.get("centroid_lat"),
        )

    score, tier, tier_known, is_high_or_crit, safety_note = normalize_existing_risk(
        record.get("passport_risk_score"),
        record.get("risk_tier"),
        record.get("is_high_or_critical"),
    )
    features = explain_contributing_features(record)
    intervention = explain_intervention(record.get("recommended_intervention"))
    # Always evaluate geometry quality from raw geometry if geometry wasn't built in list mode
    quality_geom = (
        geometry
        if geometry is not None
        else build_road_geometry(
            record.get("geometry"),
            centroid_lon=record.get("centroid_lon"),
            centroid_lat=record.get("centroid_lat"),
        )
    )
    data_quality = assess_data_completeness_and_confidence(record, quality_geom)

    return RoadSafetyPassport(
        identifiers=identifiers,
        geometry=geometry,
        attributes=attributes,
        passport_risk_score=score,
        risk_tier=tier,
        risk_tier_known=tier_known,
        is_high_or_critical=is_high_or_crit,
        safety_classification_note=safety_note,
        contributing_features=features,
        intervention=intervention,
        data_quality=data_quality,
    )


class RoadSafetyPassportService:
    """Service layer exposing Road Safety Passport lookup, filtering, and explanations."""

    def __init__(self, repository: RoadPassportRepository | None = None) -> None:
        self._repository = repository or RoadPassportRepository()

    @classmethod
    def from_parquet(
        cls,
        parquet_path: Path | str = DEFAULT_PASSPORT_PARQUET,
        *,
        eager: bool = False,
    ) -> RoadSafetyPassportService:
        """Create a service backed by a read-only ``RoadPassportRepository``."""
        repo = RoadPassportRepository(parquet_path=parquet_path, eager=eager)
        return cls(repository=repo)

    @property
    def repository(self) -> RoadPassportRepository:
        """Underlying road data repository."""
        return self._repository

    def get_by_er_id(self, er_id: int, *, include_geometry: bool = True) -> RoadSafetyPassport:
        """Retrieve a single Road Safety Passport by original ``ER_ID``."""
        record = self._repository.get_by_er_id(er_id, include_geometry=True)
        return _record_to_passport(record, include_geometry=include_geometry)

    def get_by_drrp_road_id(
        self,
        drrp_road_id: str,
        *,
        case_sensitive: bool = True,
        include_geometry: bool = True,
    ) -> list[RoadSafetyPassport]:
        """Retrieve Road Safety Passport(s) matching an original ``DRRP_ROAD_`` code."""
        records = self._repository.get_by_drrp_road_id(
            drrp_road_id,
            case_sensitive=case_sensitive,
            include_geometry=True,
        )
        return [_record_to_passport(rec, include_geometry=include_geometry) for rec in records]

    def lookup(
        self,
        road_identifier: int | str,
        *,
        include_geometry: bool = True,
    ) -> list[RoadSafetyPassport]:
        """Lookup Road Safety Passport(s) by ``ER_ID`` or ``DRRP_ROAD_``."""
        records = self._repository.lookup(road_identifier, include_geometry=True)
        return [_record_to_passport(rec, include_geometry=include_geometry) for rec in records]

    def filter_passports(
        self,
        *,
        district_id: int | None = None,
        original_district_id: int | float | None = None,
        risk_tier: str | Iterable[str] | None = None,
        school_zone_only: bool = False,
        split: str | None = None,
        limit: int = 100,
        offset: int = 0,
        include_geometry: bool = True,
    ) -> PassportFilterResult:
        """Filter Road Safety Passports by district, risk tier, school-zone flag, and split."""
        page = self._repository.filter_records(
            district_id=district_id,
            original_district_id=original_district_id,
            risk_tier=risk_tier,
            school_zone_only=school_zone_only,
            split=split,
            limit=limit,
            offset=offset,
            include_geometry=True,
        )
        items = [_record_to_passport(rec, include_geometry=include_geometry) for rec in page.records]
        return PassportFilterResult(
            total=page.total,
            limit=page.limit,
            offset=page.offset,
            items=items,
        )

    @staticmethod
    def format_passport(passport: RoadSafetyPassport) -> str:
        """Render a human-readable summary of a Road Safety Passport."""
        ids = passport.identifiers
        score_txt = (
            f"{passport.passport_risk_score:.2f} / 100"
            if passport.passport_risk_score is not None
            else "MISSING"
        )
        geom_txt = "Not included"
        if passport.geometry is not None:
            geom_txt = (
                f"{passport.geometry.geometry_type} ({passport.geometry.num_points} pts, "
                f"valid={passport.geometry.is_valid}, CRS={passport.geometry.crs}, "
                f"centroid={passport.geometry.centroid})"
            )

        lines = [
            f"=== Road Safety Passport | ER_ID={ids.ER_ID} | DRRP_ROAD_={ids.DRRP_ROAD_ or 'MISSING'} ===",
            f"Road Name   : {ids.RoadName} | Category={ids.RoadCatego} | Owner={ids.RoadOwner}",
            f"Admin       : STATE_ID={ids.STATE_ID}, BLOCK_ID={ids.BLOCK_ID}, DISTRICT_I={ids.DISTRICT_I}, district_id={ids.district_id} (imputed={ids.district_imputed_flag}), split={ids.split}",
            f"Geometry    : {geom_txt}",
            f"Risk Score  : {score_txt} | Risk Tier: {passport.risk_tier.value.upper()} (known={passport.risk_tier_known})",
            f"Intervention: {passport.intervention.title} [{passport.intervention.code}]",
            f"              {passport.intervention.description}",
            f"Completeness: {passport.data_quality.completeness_score:.1%} ({passport.data_quality.present_fields_count}/{passport.data_quality.total_tracked_fields} tracked fields present)",
            f"Confidence  : {passport.data_quality.confidence_level.value.upper()} ({passport.data_quality.confidence_score:.2f})",
            "Contributing Features:",
        ]
        for feat in passport.contributing_features:
            lines.append(
                f"  - [{feat.domain}] {feat.feature_name}={feat.value!r} "
                f"({feat.status}, {feat.impact_direction}): {feat.explanation}"
            )
        if passport.data_quality.confidence_reasons:
            lines.append("Data Quality Notes:")
            for reason in passport.data_quality.confidence_reasons:
                lines.append(f"  - {reason}")
        return "\n".join(lines)
