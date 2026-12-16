"""Unit and integration tests for Module 1: Road Safety Passport."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from shapely.geometry import LineString

from src.geospatial.geometry import DEFAULT_STORAGE_CRS, build_road_geometry
from src.geospatial.passport_repository import (
    DEFAULT_PASSPORT_PARQUET,
    InvalidRoadIdentifierError,
    PassportDatasetSchemaError,
    RoadNotFoundError,
    RoadPassportRepository,
)
from src.risk_engine.passport_models import ConfidenceLevel, RiskTier
from src.risk_engine.passport_service import RoadSafetyPassportService


@pytest.fixture(scope="module")
def real_service() -> RoadSafetyPassportService:
    """Shared read-only service backed by the processed Tamil Nadu passport dataset."""
    return RoadSafetyPassportService.from_parquet(DEFAULT_PASSPORT_PARQUET, eager=True)


def _write_synthetic_passport_parquet(path: Path, rows: list[dict]) -> Path:
    df = pd.DataFrame(rows)
    df.to_parquet(path, index=False)
    return path


# ---------------------------------------------------------------------------
# 1. Valid road lookup & filtering on the processed dataset
# ---------------------------------------------------------------------------


def test_valid_road_lookup_by_er_id_and_string(real_service: RoadSafetyPassportService) -> None:
    repo = real_service.repository
    assert len(repo) == 71049

    passport = real_service.get_by_er_id(1845258)
    assert passport.identifiers.ER_ID == 1845258
    assert passport.identifiers.DRRP_ROAD_ == "RR(VR)D-0144"
    assert passport.identifiers.RoadName == "Sirajpur To Ballabpur"
    assert passport.identifiers.district_id == 404
    assert passport.passport_risk_score == pytest.approx(38.55, abs=1e-6)
    assert passport.risk_tier == RiskTier.MEDIUM
    assert passport.risk_tier_known is True
    assert passport.is_high_or_critical is False
    assert passport.intervention.code == "school_zone_rumble_strips_and_signage"
    assert passport.intervention.is_known is True
    assert passport.geometry is not None
    assert passport.geometry.crs == DEFAULT_STORAGE_CRS
    assert passport.geometry.geometry_type == "LineString"
    assert passport.geometry.is_valid is True
    assert len(passport.contributing_features) > 0
    assert passport.data_quality.completeness_score == pytest.approx(1.0, abs=1e-6)
    assert passport.data_quality.confidence_level == ConfidenceLevel.HIGH

    # Lookup via string ER_ID preserves identical record without duplication
    via_str = real_service.lookup("1845258")
    assert len(via_str) == 1
    assert via_str[0].identifiers.ER_ID == 1845258


def test_valid_road_lookup_by_drrp_road_preserves_distinct_segments(
    real_service: RoadSafetyPassportService,
) -> None:
    matches = real_service.get_by_drrp_road_id("VR06")
    assert len(matches) >= 1
    er_ids = [m.identifiers.ER_ID for m in matches]
    assert 1000609 in er_ids
    # Original ER_IDs must all be unique (no duplicated records)
    assert len(er_ids) == len(set(er_ids))
    assert all(m.identifiers.DRRP_ROAD_ == "VR06" for m in matches)


def test_filtering_by_district_and_risk_tier(real_service: RoadSafetyPassportService) -> None:
    critical_page = real_service.filter_passports(risk_tier="critical", limit=10, offset=0)
    assert critical_page.total == 1137
    assert len(critical_page.items) == 10
    assert all(item.risk_tier == RiskTier.CRITICAL for item in critical_page.items)

    dist_page = real_service.filter_passports(district_id=550, risk_tier="critical", limit=20)
    assert dist_page.total > 0
    assert all(
        item.identifiers.district_id == 550 and item.risk_tier == RiskTier.CRITICAL
        for item in dist_page.items
    )


def test_processed_parquet_is_not_modified(real_service: RoadSafetyPassportService) -> None:
    before_stat = DEFAULT_PASSPORT_PARQUET.stat()
    _ = real_service.get_by_er_id(1081846)
    _ = real_service.filter_passports(district_id=404, risk_tier="high", limit=5)
    after_stat = DEFAULT_PASSPORT_PARQUET.stat()
    assert after_stat.st_mtime_ns == before_stat.st_mtime_ns
    assert after_stat.st_size == before_stat.st_size


# ---------------------------------------------------------------------------
# 2. Invalid road ID handling
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_er_id", [0, -10, True, "1845258", 3.14, None])
def test_invalid_er_id_raises_invalid_identifier(
    real_service: RoadSafetyPassportService, bad_er_id: object
) -> None:
    with pytest.raises(InvalidRoadIdentifierError):
        real_service.get_by_er_id(bad_er_id)  # type: ignore[arg-type]


def test_nonexistent_er_id_raises_not_found(real_service: RoadSafetyPassportService) -> None:
    with pytest.raises(RoadNotFoundError):
        real_service.get_by_er_id(999999999)


@pytest.mark.parametrize("bad_drrp", ["", "   ", None, 123])
def test_invalid_drrp_id_raises_invalid_identifier(
    real_service: RoadSafetyPassportService, bad_drrp: object
) -> None:
    with pytest.raises(InvalidRoadIdentifierError):
        real_service.get_by_drrp_road_id(bad_drrp)  # type: ignore[arg-type]


def test_nonexistent_drrp_id_raises_not_found(real_service: RoadSafetyPassportService) -> None:
    with pytest.raises(RoadNotFoundError):
        real_service.get_by_drrp_road_id("NON_EXISTENT_DRRP_CODE_XYZ")


# ---------------------------------------------------------------------------
# 3. Missing values & unknown attributes handling
# ---------------------------------------------------------------------------


def test_real_record_with_missing_and_unknown_fields(
    real_service: RoadSafetyPassportService,
) -> None:
    # ER_ID=1800077 has DISTRICT_I=None, DRRP_ROAD_=None, district_id=-1, RoadCatego='UNKNOWN'
    passport = real_service.get_by_er_id(1800077)
    assert passport.identifiers.DISTRICT_I is None
    assert passport.identifiers.DRRP_ROAD_ is None
    assert passport.identifiers.district_id == -1
    assert passport.identifiers.RoadCatego == "UNKNOWN"
    assert "DISTRICT_I" in passport.data_quality.missing_fields
    assert "DRRP_ROAD_" in passport.data_quality.missing_fields
    assert "district_id" in passport.data_quality.unknown_or_imputed_fields
    assert "RoadCatego" in passport.data_quality.unknown_or_imputed_fields
    assert passport.data_quality.completeness_score < 1.0
    assert passport.data_quality.confidence_score < 0.8

    # ER_ID=1000609 has unmatched surface ('unknown') and null surface_match_dist_m
    surf_unknown = real_service.get_by_er_id(1000609)
    assert surf_unknown.attributes.surface_clean == "unknown"
    assert surf_unknown.attributes.surface_match_dist_m is None
    surf_feat = next(
        f for f in surf_unknown.contributing_features if f.feature_name == "surface_clean"
    )
    assert surf_feat.status == "unknown"
    assert surf_feat.impact_direction == "unknown"


def test_missing_risk_score_is_not_artificially_generated(tmp_path: Path) -> None:
    line = LineString([(78.0, 11.0), (78.01, 11.01)])
    pq_path = _write_synthetic_passport_parquet(
        tmp_path / "missing_vals.parquet",
        [
            {
                "ER_ID": 777001,
                "STATE_ID": 31,
                "BLOCK_ID": 100,
                "DISTRICT_I": None,
                "DRRP_ROAD_": None,
                "RoadCatego": "UNKNOWN",
                "RoadName": "UNNAMED_ROAD",
                "RoadOwner": "UNKNOWN",
                "geometry": line.wkb,
                "district_imputed_flag": 1,
                "district_id": -1,
                "length_m": None,
                "min_curve_radius_m": None,
                "design_speed_kmph": None,
                "advisory_speed_kmph": None,
                "speed_geometry_gap_kmph": None,
                "surface_clean": "unknown",
                "osm_highway": "unmatched",
                "nearest_habitation_m": None,
                "pop_within_250m": None,
                "total_facilities_250m": None,
                "school_zone_flag": None,
                "passport_risk_score": None,
                "risk_tier": None,
                "is_high_or_critical": None,
                "recommended_intervention": None,
                "centroid_lon": 78.005,
                "centroid_lat": 11.005,
            }
        ],
    )
    service = RoadSafetyPassportService.from_parquet(pq_path)
    passport = service.get_by_er_id(777001)
    assert passport.passport_risk_score is None
    assert passport.risk_tier == RiskTier.UNKNOWN
    assert passport.risk_tier_known is False
    assert passport.is_high_or_critical is None
    assert passport.intervention.code == "unknown"
    assert passport.intervention.is_known is False
    assert passport.data_quality.confidence_level == ConfidenceLevel.LOW
    assert "passport_risk_score" in passport.data_quality.missing_fields


def test_duplicate_er_id_in_dataset_is_rejected(tmp_path: Path) -> None:
    line = LineString([(78.0, 11.0), (78.01, 11.01)])
    pq_path = _write_synthetic_passport_parquet(
        tmp_path / "dup.parquet",
        [
            {
                "ER_ID": 1001,
                "passport_risk_score": 30.0,
                "risk_tier": "medium",
                "recommended_intervention": "routine_monitoring",
                "geometry": line.wkb,
            },
            {
                "ER_ID": 1001,
                "passport_risk_score": 30.0,
                "risk_tier": "medium",
                "recommended_intervention": "routine_monitoring",
                "geometry": line.wkb,
            },
        ],
    )
    repo = RoadPassportRepository(pq_path)
    with pytest.raises(PassportDatasetSchemaError, match="duplicate ER_ID"):
        repo.load()


# ---------------------------------------------------------------------------
# 4. Risk tier handling (never silently classify unknown as safe)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("raw_tier", [None, "", "unknown", "UNKNOWN", "unrated", "N/A"])
def test_unknown_risk_tier_not_classified_as_safe(tmp_path: Path, raw_tier: object) -> None:
    line = LineString([(78.0, 11.0), (78.01, 11.01)])
    pq_path = _write_synthetic_passport_parquet(
        tmp_path / "unknown_tier.parquet",
        [
            {
                "ER_ID": 888001,
                "district_id": 404,
                "passport_risk_score": 12.0,
                "risk_tier": raw_tier,
                "recommended_intervention": "routine_monitoring",
                "geometry": line.wkb,
            }
        ],
    )
    service = RoadSafetyPassportService.from_parquet(pq_path)
    passport = service.get_by_er_id(888001)
    assert passport.risk_tier == RiskTier.UNKNOWN
    assert passport.risk_tier != RiskTier.LOW
    assert passport.risk_tier_known is False
    assert passport.is_high_or_critical is None
    assert "NOT classified as safe" in passport.safety_classification_note
    # Existing numeric score is preserved rather than overwritten
    assert passport.passport_risk_score == pytest.approx(12.0)

    # Filtering for 'low' must NOT return unknown-tier roads
    low_page = service.filter_passports(risk_tier="low")
    assert low_page.total == 0
    unknown_page = service.filter_passports(risk_tier="unknown")
    assert unknown_page.total == 1


def test_invalid_risk_tier_filter_raises_value_error(
    real_service: RoadSafetyPassportService,
) -> None:
    with pytest.raises(ValueError, match="Invalid risk_tier"):
        real_service.filter_passports(risk_tier="super_safe")


# ---------------------------------------------------------------------------
# 5. Geometry handling
# ---------------------------------------------------------------------------


def test_geometry_handling_valid_missing_empty_and_corrupt() -> None:
    line = LineString([(77.123456, 10.654321), (77.223456, 10.754321)])
    valid = build_road_geometry(line.wkb, centroid_lon=77.173456, centroid_lat=10.704321)
    assert valid.is_present is True
    assert valid.is_valid is True
    assert valid.is_empty is False
    assert valid.geometry_type == "LineString"
    assert valid.num_points == 2
    assert valid.geojson == {
        "type": "LineString",
        "coordinates": [[77.123456, 10.654321], [77.223456, 10.754321]],
    }
    assert valid.bounds == (77.123456, 10.654321, 77.223456, 10.754321)

    missing = build_road_geometry(None)
    assert missing.is_present is False
    assert missing.is_valid is False
    assert missing.is_empty is True
    assert missing.geometry_type == "Missing"
    assert missing.geojson is None

    empty = build_road_geometry("LINESTRING EMPTY")
    assert empty.is_present is True
    assert empty.is_valid is False
    assert empty.is_empty is True

    corrupt = build_road_geometry(b"\x00\x01\xffnot-valid-wkb")
    assert corrupt.is_present is True
    assert corrupt.is_valid is False
    assert corrupt.is_empty is True
    assert corrupt.geometry_type == "Invalid"
    assert corrupt.geojson is None

    self_intersecting = build_road_geometry(
        LineString([(0, 0), (1, 1), (0, 1), (1, 0), (0, 0)]).wkb
    )
    # LineStrings in OGC Simple Features can be valid even if self-crossing; polygons cannot
    bowtie_poly = build_road_geometry("POLYGON ((0 0, 1 1, 1 0, 0 1, 0 0))")
    assert self_intersecting.is_present is True
    assert bowtie_poly.is_present is True
    assert bowtie_poly.is_valid is False
