"""Core Speed–Geometry Intelligence engine backed by validated Road Safety Passport data."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Iterable, Optional

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely import STRtree, transform as shapely_transform_coords
from shapely.geometry import LineString, Point

from .schemas import (
    AdvisoryCertificationStatus,
    CompatibilityStatus,
    CurveHazard,
    GeoPoint,
    HazardType,
    LegalLimitStatus,
    RoadGeometryProfile,
    SegmentEvaluationResult,
    SegmentSpeedProfile,
    SpeedComparisonResult,
    SpeedGeometryMismatch,
    SpeedProfileZone,
    TelemetryPoint,
    TravelDirection,
    UpcomingHazardDistance,
    WarningConfig,
    WarningSeverity,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PASSPORT_PARQUET = (
    PROJECT_ROOT / "data" / "processed" / "road_safety_passport" / "tn_road_safety_passport_full.parquet"
)
WGS84_CRS = "EPSG:4326"
TN_METRIC_CRS = "EPSG:32644"

PASSPORT_REQUIRED_COLUMNS = [
    "ER_ID",
    "RoadName",
    "RoadCatego",
    "district_id",
    "surface_clean",
    "length_m",
    "min_curve_radius_m",
    "sharp_curve_count",
    "hairpin_count",
    "max_deflection_deg",
    "sinuosity",
    "school_zone_flag",
    "passport_risk_score",
    "risk_tier",
    "design_speed_kmph",
    "advisory_speed_kmph",
    "speed_geometry_gap_kmph",
    "speed_incompatibility_ratio",
    "centroid_lon",
    "centroid_lat",
    "geometry",
]

_WGS84_TO_METRIC = Transformer.from_crs(WGS84_CRS, TN_METRIC_CRS, always_xy=True)
_METRIC_TO_WGS84 = Transformer.from_crs(TN_METRIC_CRS, WGS84_CRS, always_xy=True)


def _to_metric(geom: LineString | Point) -> LineString | Point:
    def _transform_fn(coords: np.ndarray) -> np.ndarray:
        x, y = _WGS84_TO_METRIC.transform(coords[:, 0], coords[:, 1])
        return np.column_stack([x, y])

    return shapely_transform_coords(geom, _transform_fn)


def _to_wgs84_point(x: float, y: float) -> GeoPoint:
    lon, lat = _METRIC_TO_WGS84.transform(x, y)
    return GeoPoint(lat=round(float(lat), 6), lon=round(float(lon), 6))


def _circumradius_3pts(p1: np.ndarray, p2: np.ndarray, p3: np.ndarray) -> float:
    """Compute circumradius through 3 2D points; returns inf when collinear."""
    a = float(np.linalg.norm(p2 - p1))
    b = float(np.linalg.norm(p3 - p2))
    c = float(np.linalg.norm(p1 - p3))
    if a < 1e-3 or b < 1e-3 or c < 1e-3:
        return math.inf
    area2 = abs((p2[0] - p1[0]) * (p3[1] - p1[1]) - (p2[1] - p1[1]) * (p3[0] - p1[0]))
    if area2 < 1e-3:
        return math.inf
    return (a * b * c) / (2.0 * area2)


def _estimate_curve_advisory_speed(
    radius_m: float,
    cap_speed_kmph: float,
    config: WarningConfig,
) -> float:
    """Estimate curve advisory speed via IRC:73 V = sqrt(127 * R * (e + f))."""
    raw = math.sqrt(127.0 * max(10.0, radius_m) * config.superelevation_plus_friction)
    step = config.advisory_rounding_step_kmph
    rounded = round(raw / step) * step
    return float(min(cap_speed_kmph, max(config.min_advisory_speed_kmph, rounded)))


def extract_curve_hazards(
    er_id: int,
    metric_geom: LineString,
    category_design_speed_kmph: float,
    config: WarningConfig,
) -> list[CurveHazard]:
    """Extract localized curve hazards and chainages from a metric EPSG:32644 LineString."""
    if metric_geom.length <= 0.5 or len(metric_geom.coords) < 3:
        return []

    simplified = metric_geom.simplify(2.0, preserve_topology=True)
    coords = np.asarray(simplified.coords, dtype=np.float64)[:, :2]
    if len(coords) < 3:
        return []

    hazards: list[CurveHazard] = []
    for i in range(len(coords) - 2):
        v1 = coords[i + 1] - coords[i]
        v2 = coords[i + 2] - coords[i + 1]
        n1 = float(np.linalg.norm(v1))
        n2 = float(np.linalg.norm(v2))
        if n1 < 1.0 or n2 < 1.0:
            continue

        cos_t = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
        deflection_deg = math.degrees(math.acos(cos_t))
        if deflection_deg < config.min_curve_analysis_angle_deg:
            continue

        raw_radius = _circumradius_3pts(coords[i], coords[i + 1], coords[i + 2])
        radius_m = 2000.0 if not math.isfinite(raw_radius) else float(max(10.0, min(2000.0, raw_radius)))

        if deflection_deg >= config.hairpin_angle_deg:
            hazard_type = HazardType.HAIRPIN_CURVE
        elif deflection_deg >= config.sharp_curve_angle_deg or radius_m <= config.high_risk_curve_radius_m:
            hazard_type = HazardType.SHARP_CURVE
        elif deflection_deg >= config.moderate_curve_angle_deg:
            hazard_type = HazardType.MODERATE_CURVE
        else:
            continue

        est_advisory = _estimate_curve_advisory_speed(radius_m, category_design_speed_kmph, config)
        vertex_pt = coords[i + 1]
        chainage_m = float(metric_geom.project(Point(vertex_pt[0], vertex_pt[1])))
        wgs_pt = _to_wgs84_point(float(vertex_pt[0]), float(vertex_pt[1]))

        hazards.append(
            CurveHazard(
                hazard_id=f"curve-{er_id}-{i + 1}",
                er_id=er_id,
                hazard_type=hazard_type,
                chainage_m=round(chainage_m, 2),
                location=wgs_pt,
                deflection_deg=round(deflection_deg, 2),
                curve_radius_m=round(radius_m, 2),
                estimated_advisory_speed_kmph=est_advisory,
                engineer_approved_advisory_speed_kmph=None,
                is_advisory_officially_certified=False,
                description=(
                    f"{hazard_type.value.replace('_', ' ').title()} at chainage {chainage_m:.0f}m "
                    f"(R={radius_m:.1f}m, deflection={deflection_deg:.1f} deg, "
                    f"estimated uncertified advisory={est_advisory:.0f} km/h)."
                ),
            )
        )

    hazards.sort(key=lambda h: h.chainage_m)
    return hazards


class SpeedProfileRegistry:
    """In-memory registry for road segment-based speed profiles (legal & engineer-approved overrides)."""

    def __init__(self, profiles: Optional[Iterable[SegmentSpeedProfile]] = None) -> None:
        self._profiles: dict[int, SegmentSpeedProfile] = {}
        if profiles:
            self.register_many(profiles)

    def register(self, profile: SegmentSpeedProfile) -> None:
        """Register or replace a segment speed profile."""
        self._profiles[int(profile.er_id)] = profile

    def register_many(self, profiles: Iterable[SegmentSpeedProfile]) -> None:
        """Register multiple segment speed profiles."""
        for prof in profiles:
            self.register(prof)

    def get(self, er_id: int) -> Optional[SegmentSpeedProfile]:
        """Return the registered speed profile for er_id, if any."""
        return self._profiles.get(int(er_id))

    def resolve_at_chainage(
        self,
        er_id: int,
        chainage_m: float,
    ) -> tuple[Optional[float], Optional[str], Optional[float], Optional[str], Optional[SpeedProfileZone]]:
        """Resolve active verified legal limit and engineer-approved advisory speed at chainage_m."""
        prof = self.get(er_id)
        if prof is None:
            return None, None, None, None, None

        legal_limit = prof.verified_legal_speed_limit_kmph if prof.legal_limit_verified else None
        legal_source = prof.legal_limit_source if prof.legal_limit_verified else None
        approved_advisory = prof.engineer_approved_advisory_speed_kmph
        approved_by = prof.advisory_approved_by

        active_zone: Optional[SpeedProfileZone] = None
        for zone in prof.zones:
            if zone.start_chainage_m <= chainage_m <= zone.end_chainage_m:
                active_zone = zone
                if zone.legal_limit_verified and zone.verified_legal_speed_limit_kmph is not None:
                    legal_limit = zone.verified_legal_speed_limit_kmph
                    legal_source = zone.legal_limit_source
                if zone.engineer_approved_advisory_speed_kmph is not None:
                    approved_advisory = zone.engineer_approved_advisory_speed_kmph
                    approved_by = zone.advisory_approved_by
                break

        return legal_limit, legal_source, approved_advisory, approved_by, active_zone


class PassportSpeedRepository:
    """Lazy-loading repository over the validated Road Safety Passport GeoParquet dataset."""

    def __init__(
        self,
        parquet_path: Path | str = DEFAULT_PASSPORT_PARQUET,
        gdf: Optional[gpd.GeoDataFrame] = None,
    ) -> None:
        self.parquet_path = Path(parquet_path)
        self._gdf: Optional[gpd.GeoDataFrame] = None
        self._row_by_er_id: dict[int, pd.Series] = {}
        self._wgs_geom_by_er_id: dict[int, LineString] = {}
        self._metric_geom_by_er_id: dict[int, LineString] = {}
        self._er_ids_ordered: list[int] = []
        self._metric_tree: Optional[STRtree] = None
        if gdf is not None:
            self._ingest_geodataframe(gdf)

    @classmethod
    def from_er_ids(
        cls,
        er_ids: Iterable[int],
        parquet_path: Path | str = DEFAULT_PASSPORT_PARQUET,
    ) -> "PassportSpeedRepository":
        """Load only specific ER_ID rows from the validated GeoParquet for fast startup."""
        id_list = [int(x) for x in er_ids]
        gdf = gpd.read_parquet(
            parquet_path,
            columns=PASSPORT_REQUIRED_COLUMNS,
            filters=[("ER_ID", "in", id_list)],
        )
        return cls(parquet_path=parquet_path, gdf=gdf)

    def _ensure_loaded(self) -> None:
        if self._gdf is not None:
            return
        if not self.parquet_path.exists():
            raise FileNotFoundError(f"Road Safety Passport GeoParquet not found: {self.parquet_path}")
        gdf = gpd.read_parquet(self.parquet_path, columns=PASSPORT_REQUIRED_COLUMNS)
        self._ingest_geodataframe(gdf)

    def _ingest_geodataframe(self, gdf: gpd.GeoDataFrame) -> None:
        if gdf.crs is None:
            gdf = gdf.set_crs(WGS84_CRS)
        elif str(gdf.crs) != WGS84_CRS:
            gdf = gdf.to_crs(WGS84_CRS)

        self._gdf = gdf.reset_index(drop=True)
        self._row_by_er_id = {}
        self._wgs_geom_by_er_id = {}
        self._er_ids_ordered = []
        for idx, row in self._gdf.iterrows():
            er_id = int(row["ER_ID"])
            geom = row["geometry"]
            if not isinstance(geom, LineString):
                continue
            self._row_by_er_id[er_id] = row
            self._wgs_geom_by_er_id[er_id] = geom
            self._er_ids_ordered.append(er_id)

    def _ensure_spatial_index(self) -> None:
        self._ensure_loaded()
        if self._metric_tree is not None:
            return
        metric_geoms = [self.get_metric_geometry(er_id) for er_id in self._er_ids_ordered]
        self._metric_tree = STRtree(metric_geoms)

    def has_segment(self, er_id: int) -> bool:
        self._ensure_loaded()
        return int(er_id) in self._row_by_er_id

    def get_row(self, er_id: int) -> pd.Series:
        self._ensure_loaded()
        key = int(er_id)
        if key not in self._row_by_er_id:
            raise KeyError(f"Road segment ER_ID {er_id} not found in Road Safety Passport data.")
        return self._row_by_er_id[key]

    def get_wgs84_geometry(self, er_id: int) -> LineString:
        self._ensure_loaded()
        key = int(er_id)
        if key not in self._wgs_geom_by_er_id:
            raise KeyError(f"Road segment ER_ID {er_id} not found in Road Safety Passport data.")
        return self._wgs_geom_by_er_id[key]

    def get_metric_geometry(self, er_id: int) -> LineString:
        key = int(er_id)
        if key not in self._metric_geom_by_er_id:
            wgs = self.get_wgs84_geometry(key)
            metric = _to_metric(wgs)
            if not isinstance(metric, LineString):
                raise TypeError(f"Expected LineString geometry for ER_ID {er_id}.")
            self._metric_geom_by_er_id[key] = metric
        return self._metric_geom_by_er_id[key]

    def find_nearest_segment(
        self,
        lat: float,
        lon: float,
        max_distance_m: float = 150.0,
    ) -> tuple[int, float, float]:
        """Map-match a WGS84 (lat, lon) coordinate to the nearest ER_ID in EPSG:32644.

        Returns (er_id, chainage_m, snap_distance_m).
        """
        self._ensure_spatial_index()
        assert self._metric_tree is not None
        x, y = _WGS84_TO_METRIC.transform(lon, lat)
        pt_m = Point(x, y)
        nearest_idx = int(self._metric_tree.nearest(pt_m))
        er_id = self._er_ids_ordered[nearest_idx]
        metric_geom = self.get_metric_geometry(er_id)
        snap_dist_m = float(metric_geom.distance(pt_m))
        if snap_dist_m > max_distance_m:
            raise ValueError(
                f"No Road Safety Passport segment within {max_distance_m:.1f}m of ({lat:.6f}, {lon:.6f}); "
                f"nearest ER_ID {er_id} is {snap_dist_m:.1f}m away."
            )
        chainage_m = float(metric_geom.project(pt_m))
        return er_id, chainage_m, snap_dist_m


class SpeedAnalyzer:
    """Module 2 Speed–Geometry Intelligence analyzer."""

    def __init__(
        self,
        repository: Optional[PassportSpeedRepository] = None,
        profile_registry: Optional[SpeedProfileRegistry] = None,
        config: Optional[WarningConfig] = None,
    ) -> None:
        self.repository = repository or PassportSpeedRepository()
        self.profile_registry = profile_registry or SpeedProfileRegistry()
        self.config = config or WarningConfig()
        self._geometry_cache: dict[int, RoadGeometryProfile] = {}

    def get_road_geometry_profile(self, er_id: int) -> RoadGeometryProfile:
        """Requirement 1: Retrieve road geometry and advisory speed profile from Passport data."""
        key = int(er_id)
        if key not in self._geometry_cache:
            row = self.repository.get_row(key)
            wgs_geom = self.repository.get_wgs84_geometry(key)
            metric_geom = self.repository.get_metric_geometry(key)
            design_speed = float(row["design_speed_kmph"])

            hazards = extract_curve_hazards(
                er_id=key,
                metric_geom=metric_geom,
                category_design_speed_kmph=design_speed,
                config=self.config,
            )

            coords_wgs84 = [(round(float(x), 6), round(float(y), 6)) for x, y in wgs_geom.coords]
            self._geometry_cache[key] = RoadGeometryProfile(
                er_id=key,
                road_name=str(row["RoadName"]),
                road_category=str(row["RoadCatego"]),
                district_id=int(row["district_id"]),
                surface_clean=str(row["surface_clean"]),
                length_m=float(row["length_m"]),
                min_curve_radius_m=float(row["min_curve_radius_m"]),
                sharp_curve_count=int(row["sharp_curve_count"]),
                hairpin_count=int(row["hairpin_count"]),
                max_deflection_deg=float(row["max_deflection_deg"]),
                sinuosity=float(row["sinuosity"]),
                school_zone_flag=int(row["school_zone_flag"]),
                passport_risk_score=float(row["passport_risk_score"]),
                risk_tier=str(row["risk_tier"]),
                category_design_speed_kmph=design_speed,
                passport_estimated_advisory_speed_kmph=float(row["advisory_speed_kmph"]),
                speed_geometry_gap_kmph=float(row["speed_geometry_gap_kmph"]),
                speed_incompatibility_ratio=float(row["speed_incompatibility_ratio"]),
                centroid=GeoPoint(lat=float(row["centroid_lat"]), lon=float(row["centroid_lon"])),
                coordinates_wgs84=coords_wgs84,
                curve_hazards=hazards,
            )

        base_profile = self._geometry_cache[key]
        seg_speed_profile = self.profile_registry.get(key)
        if seg_speed_profile is None:
            return base_profile

        # Apply engineer-approved advisory overrides to curve hazards without mutating cached base
        updated_hazards: list[CurveHazard] = []
        for h in base_profile.curve_hazards:
            _, _, approved_adv, _, _ = self.profile_registry.resolve_at_chainage(key, h.chainage_m)
            if approved_adv is not None:
                updated_hazards.append(
                    h.model_copy(
                        update={
                            "engineer_approved_advisory_speed_kmph": approved_adv,
                            "is_advisory_officially_certified": True,
                        }
                    )
                )
            else:
                updated_hazards.append(h)

        return base_profile.model_copy(update={"curve_hazards": updated_hazards})

    def match_telemetry(self, telemetry: TelemetryPoint) -> tuple[int, float, float]:
        """Resolve ER_ID, along-segment metric chainage_m, and lateral snap distance."""
        if telemetry.er_id is not None:
            er_id = int(telemetry.er_id)
            metric_geom = self.repository.get_metric_geometry(er_id)
            if telemetry.chainage_m is not None:
                chainage_m = float(np.clip(telemetry.chainage_m, 0.0, metric_geom.length))
                return er_id, chainage_m, 0.0
            x, y = _WGS84_TO_METRIC.transform(telemetry.lon, telemetry.lat)
            pt_m = Point(x, y)
            chainage_m = float(metric_geom.project(pt_m))
            snap_dist_m = float(metric_geom.distance(pt_m))
            return er_id, chainage_m, snap_dist_m

        return self.repository.find_nearest_segment(
            lat=telemetry.lat,
            lon=telemetry.lon,
            max_distance_m=self.config.max_snap_distance_m,
        )

    def _compute_weather_adjusted_advisory(
        self,
        base_advisory_kmph: float,
        weather_condition: WeatherCondition,
        surface_clean: str,
    ) -> float:
        weather_factor = self.config.weather_speed_factors.get(weather_condition.value, 1.0)
        surface_factor = self.config.unpaved_surface_factor if surface_clean == "unpaved" else 1.0
        combined = weather_factor * surface_factor
        if combined >= 0.999:
            return float(base_advisory_kmph)
        step = self.config.advisory_rounding_step_kmph
        adjusted = math.floor((base_advisory_kmph * combined) / step + 1e-6) * step
        return float(max(10.0, min(base_advisory_kmph, adjusted)))

    def compare_speeds(
        self,
        road_profile: RoadGeometryProfile,
        observed_speed_kmph: float,
        chainage_m: float,
        weather_condition: WeatherCondition,
        local_estimated_advisory_kmph: Optional[float] = None,
    ) -> SpeedComparisonResult:
        """Requirement 2: Compare GPS speed against verified legal limit & advisory speed."""
        (
            verified_legal_limit,
            legal_source,
            approved_advisory,
            approved_by,
            _,
        ) = self.profile_registry.resolve_at_chainage(road_profile.er_id, chainage_m)

        # 2a. Verified legal speed limit (never invented or defaulted from category design speed)
        if verified_legal_limit is not None:
            legal_status = LegalLimitStatus.VERIFIED
            legal_excess = round(observed_speed_kmph - verified_legal_limit, 2)
            exceeds_legal: Optional[bool] = legal_excess > self.config.legal_limit_warning_margin_kmph
            legal_note = (
                f"Verified legal speed limit of {verified_legal_limit:.1f} km/h "
                f"(source: {legal_source})."
            )
        else:
            legal_status = LegalLimitStatus.UNAVAILABLE
            legal_excess = None
            exceeds_legal = None
            legal_note = (
                "No verified legal speed limit is available for this segment; "
                f"category design speed ({road_profile.category_design_speed_kmph:.1f} km/h) "
                "is an engineering reference only and is NOT treated as a legal speed limit."
            )

        # 2b. Engineer-approved advisory speed vs uncertified geometry-estimated advisory speed
        geom_est_advisory = (
            local_estimated_advisory_kmph
            if local_estimated_advisory_kmph is not None
            else road_profile.passport_estimated_advisory_speed_kmph
        )

        if approved_advisory is not None:
            compared_advisory = float(approved_advisory)
            cert_status = AdvisoryCertificationStatus.ENGINEER_APPROVED
            is_certified = True
            advisory_note = (
                f"Using engineer-approved advisory speed of {compared_advisory:.1f} km/h "
                f"(approved by: {approved_by})."
            )
        else:
            compared_advisory = float(geom_est_advisory)
            cert_status = AdvisoryCertificationStatus.ESTIMATED_UNCERTIFIED
            is_certified = False
            advisory_note = (
                f"Using geometry-estimated curve advisory speed of {compared_advisory:.1f} km/h "
                "(IRC:73 physics estimate from Road Safety Passport; NOT officially certified)."
            )

        weather_adj_advisory = self._compute_weather_adjusted_advisory(
            base_advisory_kmph=compared_advisory,
            weather_condition=weather_condition,
            surface_clean=road_profile.surface_clean,
        )

        advisory_excess = round(observed_speed_kmph - compared_advisory, 2)
        weather_excess = round(observed_speed_kmph - weather_adj_advisory, 2)

        return SpeedComparisonResult(
            observed_speed_kmph=round(observed_speed_kmph, 2),
            category_design_speed_kmph=road_profile.category_design_speed_kmph,
            verified_legal_speed_limit_kmph=verified_legal_limit,
            legal_limit_status=legal_status,
            legal_limit_source=legal_source,
            legal_limit_excess_kmph=legal_excess,
            exceeds_verified_legal_limit=exceeds_legal,
            legal_limit_note=legal_note,
            engineer_approved_advisory_speed_kmph=approved_advisory,
            advisory_approved_by=approved_by,
            geometry_estimated_advisory_speed_kmph=round(geom_est_advisory, 2),
            compared_advisory_speed_kmph=round(compared_advisory, 2),
            weather_adjusted_advisory_speed_kmph=round(weather_adj_advisory, 2),
            advisory_speed_certification=cert_status,
            is_advisory_officially_certified=is_certified,
            advisory_excess_kmph=advisory_excess,
            weather_adjusted_excess_kmph=weather_excess,
            exceeds_advisory_speed=advisory_excess > 0.0,
            exceeds_weather_adjusted_advisory=weather_excess > 0.0,
            advisory_provenance_note=advisory_note,
        )

    def assess_speed_geometry_mismatch(
        self,
        road_profile: RoadGeometryProfile,
        speed_comparison: SpeedComparisonResult,
    ) -> SpeedGeometryMismatch:
        """Requirement 3: Identify static and dynamic speed-geometry mismatches."""
        static_gap = road_profile.speed_geometry_gap_kmph
        static_ratio = road_profile.speed_incompatibility_ratio

        has_static = (
            static_gap >= self.config.static_mismatch_gap_kmph
            or static_ratio >= self.config.static_mismatch_ratio
        )
        has_legal_vs_advisory = (
            speed_comparison.verified_legal_speed_limit_kmph is not None
            and speed_comparison.verified_legal_speed_limit_kmph > speed_comparison.compared_advisory_speed_kmph
        )

        active_advisory = (
            speed_comparison.weather_adjusted_advisory_speed_kmph
            if self.config.use_weather_adjusted_advisory_for_warnings
            else speed_comparison.compared_advisory_speed_kmph
        )
        dynamic_excess = round(speed_comparison.observed_speed_kmph - active_advisory, 2)
        has_dynamic = dynamic_excess >= self.config.advisory_caution_excess_kmph

        reasons: list[str] = []
        if has_static:
            reasons.append(
                f"Static road-design mismatch: road category '{road_profile.road_category}' reference design speed "
                f"({road_profile.category_design_speed_kmph:.0f} km/h) exceeds geometry-estimated advisory speed "
                f"({road_profile.passport_estimated_advisory_speed_kmph:.0f} km/h, uncertified) by "
                f"{static_gap:.0f} km/h (min curve radius {road_profile.min_curve_radius_m:.1f}m)."
            )
        if has_legal_vs_advisory and speed_comparison.verified_legal_speed_limit_kmph is not None:
            reasons.append(
                f"Legal-vs-geometry mismatch: verified legal limit ({speed_comparison.verified_legal_speed_limit_kmph:.0f} km/h) "
                f"is higher than curve advisory speed ({speed_comparison.compared_advisory_speed_kmph:.0f} km/h)."
            )
        if has_dynamic:
            reasons.append(
                f"Dynamic speed-geometry mismatch: observed GPS speed ({speed_comparison.observed_speed_kmph:.1f} km/h) "
                f"exceeds active advisory speed ({active_advisory:.1f} km/h) by {dynamic_excess:.1f} km/h."
            )
        if not reasons:
            reasons.append(
                f"No speed-geometry mismatch detected: observed speed ({speed_comparison.observed_speed_kmph:.1f} km/h) "
                f"is compatible with segment geometry (advisory {active_advisory:.1f} km/h)."
            )

        if dynamic_excess >= self.config.advisory_critical_excess_kmph:
            severity = WarningSeverity.CRITICAL
        elif dynamic_excess >= self.config.advisory_warning_excess_kmph or (has_static and has_dynamic):
            severity = WarningSeverity.WARNING
        elif has_dynamic or has_static or has_legal_vs_advisory:
            severity = WarningSeverity.CAUTION
        else:
            severity = WarningSeverity.INFO

        return SpeedGeometryMismatch(
            has_static_design_mismatch=has_static,
            has_legal_vs_advisory_mismatch=has_legal_vs_advisory,
            has_dynamic_speed_mismatch=has_dynamic,
            static_gap_kmph=round(static_gap, 2),
            static_incompatibility_ratio=round(static_ratio, 4),
            dynamic_excess_kmph=dynamic_excess,
            mismatch_severity=severity,
            reasons=reasons,
        )

    def _compute_required_braking_distance_m(
        self,
        observed_speed_kmph: float,
        target_speed_kmph: float,
    ) -> float:
        """Compute reaction + comfortable braking distance from observed_speed to target_speed."""
        v0 = observed_speed_kmph / 3.6
        vc = target_speed_kmph / 3.6
        reaction_dist = v0 * self.config.driver_reaction_time_s
        if v0 <= vc:
            return round(reaction_dist, 2)
        decel_dist = (v0 * v0 - vc * vc) / (2.0 * self.config.comfortable_decel_mps2)
        return round(reaction_dist + decel_dist, 2)

    def compute_upcoming_hazards(
        self,
        road_profile: RoadGeometryProfile,
        chainage_m: float,
        direction: TravelDirection,
        observed_speed_kmph: float,
        weather_condition: WeatherCondition,
    ) -> list[UpcomingHazardDistance]:
        """Requirements 4 & 5: Distance to upcoming hazards and high-risk curve approach detection."""
        upcoming: list[UpcomingHazardDistance] = []
        v_mps = observed_speed_kmph / 3.6
        lookahead = self.config.lookahead_distance_m

        def _forward_distance(target_chainage_m: float) -> Optional[float]:
            if direction == TravelDirection.FORWARD:
                delta = target_chainage_m - chainage_m
            else:
                delta = chainage_m - target_chainage_m
            if 0.0 <= delta <= lookahead:
                return float(delta)
            return None

        # 1. Curve hazards extracted from Road Safety Passport geometry
        for ch in road_profile.curve_hazards:
            dist_m = _forward_distance(ch.chainage_m)
            if dist_m is None:
                continue

            base_target = (
                ch.engineer_approved_advisory_speed_kmph
                if ch.engineer_approved_advisory_speed_kmph is not None
                else ch.estimated_advisory_speed_kmph
            )
            target_advisory = (
                self._compute_weather_adjusted_advisory(base_target, weather_condition, road_profile.surface_clean)
                if self.config.use_weather_adjusted_advisory_for_warnings
                else base_target
            )

            tth = round(dist_m / v_mps, 2) if v_mps > 0.1 else None
            req_brake_m = self._compute_required_braking_distance_m(observed_speed_kmph, target_advisory)

            is_severe_curve = (
                ch.hazard_type in (HazardType.HAIRPIN_CURVE, HazardType.SHARP_CURVE)
                or ch.curve_radius_m <= self.config.high_risk_curve_radius_m
            )
            exceeds_curve_target = observed_speed_kmph > target_advisory + self.config.advisory_caution_excess_kmph
            insufficient_stopping_margin = (
                exceeds_curve_target
                and req_brake_m * self.config.braking_safety_margin_factor >= max(dist_m, 1.0)
            )
            is_high_risk = bool(is_severe_curve and (exceeds_curve_target or insufficient_stopping_margin))

            cert_label = (
                "engineer-approved advisory"
                if ch.is_advisory_officially_certified
                else "geometry-estimated uncertified advisory"
            )
            reasons = [
                f"{ch.hazard_type.value.replace('_', ' ').title()} ahead at {dist_m:.1f}m "
                f"(radius={ch.curve_radius_m:.1f}m, deflection={ch.deflection_deg:.1f} deg).",
                f"Target curve speed is {target_advisory:.1f} km/h ({cert_label}); "
                f"current GPS speed is {observed_speed_kmph:.1f} km/h.",
            ]
            if is_high_risk:
                reasons.append(
                    f"High-risk curve approach: deceleration distance needed ({req_brake_m:.1f}m) vs "
                    f"remaining distance ({dist_m:.1f}m) with {max(0.0, observed_speed_kmph - target_advisory):.1f} km/h excess."
                )

            upcoming.append(
                UpcomingHazardDistance(
                    hazard_id=ch.hazard_id,
                    er_id=road_profile.er_id,
                    hazard_type=ch.hazard_type,
                    distance_m=round(dist_m, 2),
                    time_to_hazard_s=tth,
                    required_deceleration_distance_m=req_brake_m,
                    location=ch.location,
                    chainage_m=ch.chainage_m,
                    curve_radius_m=ch.curve_radius_m,
                    deflection_deg=ch.deflection_deg,
                    target_advisory_speed_kmph=round(target_advisory, 2),
                    is_target_officially_certified=ch.is_advisory_officially_certified,
                    is_high_risk_approach=is_high_risk,
                    reasons=reasons,
                )
            )

        # 2. School zone hazard (if segment flagged in Road Safety Passport)
        if road_profile.school_zone_flag == 1:
            school_chainage = road_profile.length_m * 0.5
            dist_m = _forward_distance(school_chainage)
            if dist_m is not None:
                tth = round(dist_m / v_mps, 2) if v_mps > 0.1 else None
                upcoming.append(
                    UpcomingHazardDistance(
                        hazard_id=f"school-{road_profile.er_id}",
                        er_id=road_profile.er_id,
                        hazard_type=HazardType.SCHOOL_ZONE,
                        distance_m=round(dist_m, 2),
                        time_to_hazard_s=tth,
                        required_deceleration_distance_m=None,
                        location=road_profile.centroid,
                        chainage_m=round(school_chainage, 2),
                        target_advisory_speed_kmph=None,
                        is_target_officially_certified=False,
                        is_high_risk_approach=False,
                        reasons=[
                            f"School zone flagged on Road Safety Passport segment {road_profile.er_id} "
                            f"approx. {dist_m:.1f}m ahead."
                        ],
                    )
                )

        # 3. Upcoming verified legal speed zone drop (if defined in segment speed profile)
        seg_prof = self.profile_registry.get(road_profile.er_id)
        if seg_prof is not None:
            for zone in seg_prof.zones:
                if not zone.legal_limit_verified or zone.verified_legal_speed_limit_kmph is None:
                    continue
                target_ch = zone.start_chainage_m if direction == TravelDirection.FORWARD else zone.end_chainage_m
                dist_m = _forward_distance(target_ch)
                if dist_m is not None and observed_speed_kmph > zone.verified_legal_speed_limit_kmph:
                    tth = round(dist_m / v_mps, 2) if v_mps > 0.1 else None
                    req_brake_m = self._compute_required_braking_distance_m(
                        observed_speed_kmph, zone.verified_legal_speed_limit_kmph
                    )
                    metric_geom = self.repository.get_metric_geometry(road_profile.er_id)
                    pt_m = metric_geom.interpolate(min(max(target_ch, 0.0), metric_geom.length))
                    upcoming.append(
                        UpcomingHazardDistance(
                            hazard_id=f"legal-zone-{road_profile.er_id}-{zone.zone_id}",
                            er_id=road_profile.er_id,
                            hazard_type=HazardType.LEGAL_SPEED_ZONE,
                            distance_m=round(dist_m, 2),
                            time_to_hazard_s=tth,
                            required_deceleration_distance_m=req_brake_m,
                            location=_to_wgs84_point(pt_m.x, pt_m.y),
                            chainage_m=round(target_ch, 2),
                            target_advisory_speed_kmph=zone.verified_legal_speed_limit_kmph,
                            is_target_officially_certified=True,
                            is_high_risk_approach=False,
                            reasons=[
                                f"Verified legal speed zone ({zone.verified_legal_speed_limit_kmph:.0f} km/h, "
                                f"source: {zone.legal_limit_source}) starts in {dist_m:.1f}m."
                            ],
                        )
                    )

        upcoming.sort(key=lambda u: u.distance_m)
        return upcoming

    def _determine_compatibility_status(
        self,
        speed_comparison: SpeedComparisonResult,
        high_risk_approaches: list[UpcomingHazardDistance],
    ) -> tuple[CompatibilityStatus, str, str]:
        """Classify overall compatibility status and API-contract-aligned message."""
        legal_excess = speed_comparison.legal_limit_excess_kmph or 0.0
        active_advisory = (
            speed_comparison.weather_adjusted_advisory_speed_kmph
            if self.config.use_weather_adjusted_advisory_for_warnings
            else speed_comparison.compared_advisory_speed_kmph
        )
        adv_excess = round(speed_comparison.observed_speed_kmph - active_advisory, 2)

        if (
            adv_excess >= self.config.advisory_critical_excess_kmph
            or legal_excess >= self.config.legal_limit_critical_excess_kmph
            or any(h.is_high_risk_approach and h.distance_m <= self.config.urgent_warning_distance_m for h in high_risk_approaches)
        ):
            status = CompatibilityStatus.UNSAFE_CRITICAL
            if high_risk_approaches:
                code = "SHARP_CURVE_SLOW_DOWN"
                msg = (
                    f"High-risk curve ahead in {high_risk_approaches[0].distance_m:.0f}m. "
                    f"Reduce speed to {active_advisory:.0f} km/h."
                )
            elif speed_comparison.exceeds_verified_legal_limit:
                code = "LEGAL_SPEED_LIMIT_CRITICAL"
                msg = (
                    f"Exceeding verified legal speed limit ({speed_comparison.verified_legal_speed_limit_kmph:.0f} km/h). "
                    f"Slow down immediately."
                )
            else:
                code = "SPEED_GEOMETRY_CRITICAL"
                msg = f"Unsafe speed for road geometry. Reduce speed to {active_advisory:.0f} km/h."
        elif (
            adv_excess >= self.config.advisory_warning_excess_kmph
            or bool(speed_comparison.exceeds_verified_legal_limit)
            or bool(high_risk_approaches)
        ):
            status = CompatibilityStatus.UNSAFE_MODERATE
            if speed_comparison.exceeds_verified_legal_limit:
                code = "LEGAL_SPEED_LIMIT_EXCEEDED"
                msg = (
                    f"Reduce speed to verified legal limit of "
                    f"{speed_comparison.verified_legal_speed_limit_kmph:.0f} km/h."
                )
            elif high_risk_approaches:
                code = "CURVE_APPROACH_CAUTION"
                msg = (
                    f"Curve ahead in {high_risk_approaches[0].distance_m:.0f}m. "
                    f"Recommended speed {active_advisory:.0f} km/h."
                )
            else:
                code = "ADVISORY_SPEED_EXCEEDED"
                msg = f"Reduce speed toward {active_advisory:.0f} km/h advisory."
        elif adv_excess >= self.config.advisory_caution_excess_kmph:
            status = CompatibilityStatus.CAUTION
            code = "SPEED_CAUTION"
            msg = f"Approaching advisory speed threshold ({active_advisory:.0f} km/h)."
        else:
            status = CompatibilityStatus.SAFE
            code = "SPEED_SAFE"
            msg = "Vehicle speed is compatible with road geometry."

        return status, code, msg

    def evaluate(self, telemetry: TelemetryPoint) -> SegmentEvaluationResult:
        """Run full Speed–Geometry Intelligence analysis for a single GPS telemetry point."""
        er_id, chainage_m, snap_dist_m = self.match_telemetry(telemetry)
        road_profile = self.get_road_geometry_profile(er_id)

        # Check upcoming hazards first to identify any immediate local curve advisory target
        upcoming = self.compute_upcoming_hazards(
            road_profile=road_profile,
            chainage_m=chainage_m,
            direction=telemetry.direction,
            observed_speed_kmph=telemetry.observed_speed_kmph,
            weather_condition=telemetry.weather_condition,
        )
        high_risk_approaches = [u for u in upcoming if u.is_high_risk_approach]

        # Local advisory speed considers imminent curve within urgent threshold (unadjusted base)
        urgent_hazard_ids = {
            u.hazard_id
            for u in upcoming
            if u.hazard_type in (HazardType.HAIRPIN_CURVE, HazardType.SHARP_CURVE, HazardType.MODERATE_CURVE)
            and u.distance_m <= self.config.urgent_warning_distance_m
        }
        local_curve_targets = [
            ch.estimated_advisory_speed_kmph
            for ch in road_profile.curve_hazards
            if ch.hazard_id in urgent_hazard_ids
        ]
        local_est_advisory = (
            min([road_profile.passport_estimated_advisory_speed_kmph, *local_curve_targets])
            if local_curve_targets
            else road_profile.passport_estimated_advisory_speed_kmph
        )

        speed_comparison = self.compare_speeds(
            road_profile=road_profile,
            observed_speed_kmph=telemetry.observed_speed_kmph,
            chainage_m=chainage_m,
            weather_condition=telemetry.weather_condition,
            local_estimated_advisory_kmph=local_est_advisory,
        )
        mismatch = self.assess_speed_geometry_mismatch(road_profile, speed_comparison)
        status, voice_code, message = self._determine_compatibility_status(speed_comparison, high_risk_approaches)

        next_hazard = upcoming[0] if upcoming else None
        dist_next = next_hazard.distance_m if next_hazard is not None else None

        api_payload = {
            "matched_er_id": er_id,
            "design_speed_kmph": road_profile.category_design_speed_kmph,
            "geometry_advisory_speed_kmph": speed_comparison.geometry_estimated_advisory_speed_kmph,
            "weather_adjusted_advisory_speed_kmph": speed_comparison.weather_adjusted_advisory_speed_kmph,
            "observed_speed_kmph": speed_comparison.observed_speed_kmph,
            "excess_speed_kmph": max(0.0, speed_comparison.weather_adjusted_excess_kmph),
            "compatibility_status": status.value,
            "voice_alert_code": voice_code,
            "recommended_speed_message": message,
        }

        return SegmentEvaluationResult(
            matched_er_id=er_id,
            road_name=road_profile.road_name,
            road_category=road_profile.road_category,
            vehicle_location=GeoPoint(lat=telemetry.lat, lon=telemetry.lon),
            chainage_m=round(chainage_m, 2),
            snap_distance_m=round(snap_dist_m, 2),
            direction=telemetry.direction,
            weather_condition=telemetry.weather_condition,
            speed_comparison=speed_comparison,
            mismatch=mismatch,
            next_hazard=next_hazard,
            distance_to_next_hazard_m=dist_next,
            upcoming_hazards=upcoming,
            high_risk_curve_approaches=high_risk_approaches,
            compatibility_status=status,
            voice_alert_code=voice_code,
            recommended_speed_message=message,
            warnings=[],
            api_evaluate_payload=api_payload,
        )
