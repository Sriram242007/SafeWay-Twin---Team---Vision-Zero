"""Speed–Geometry Intelligence service wrapper for FastAPI routes."""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, Optional

import numpy as np
from shapely.geometry import LineString, Point
from shapely.ops import transform as shapely_transform

from backend.db.hazard_store import HazardReportStore
from backend.db.observation_store import ObservationStore
from backend.db.road_store import ParquetRoadDataStore, RoadDataStore
from backend.schemas.observations import DriverSpeedResponse, ReportedHazardAhead, SpeedSource
from src.geospatial.geometry import parse_geometry
from src.speed.route_warnings import RouteWarningEngine
from src.speed.schemas import (
    AdvisoryCertificationStatus,
    CompatibilityStatus,
    CurveHazard,
    GeoPoint,
    HazardType,
    LegalLimitStatus,
    SegmentEvaluationResult,
    SpeedComparisonResult,
    SpeedGeometryMismatch,
    TelemetryPoint,
    TravelDirection,
    UpcomingHazardDistance,
    WarningConfig,
    WarningSeverity,
)

logger = logging.getLogger(__name__)

# Reports older than this are no longer announced to drivers.
_REPORT_MAX_AGE = timedelta(days=30)
# Same-type reports this close together are announced as one hazard.
_REPORT_CLUSTER_M = 100.0
# Slower than this the vehicle is parked or in a queue, which says nothing about operating speed.
_MIN_RECORDED_KMPH = 5.0

# WGS84 ellipsoid constants for Transverse Mercator (UTM Zone 44N, EPSG:32644, lon0=81E)
_WGS84_A = 6378137.0
_WGS84_F = 1.0 / 298.257223563
_E2 = 2.0 * _WGS84_F - _WGS84_F * _WGS84_F
_EP2 = _E2 / (1.0 - _E2)
_K0 = 0.9996
_LON0_RAD = math.radians(81.0)


def _wgs84_to_utm44n(lon: float, lat: float) -> tuple[float, float]:
    """Project WGS84 (lon, lat) to UTM Zone 44N (EPSG:32644) meters without pyproj."""
    lat_r = math.radians(lat)
    lon_r = math.radians(lon)
    sin_lat = math.sin(lat_r)
    cos_lat = math.cos(lat_r)
    tan_lat = math.tan(lat_r)

    n = _WGS84_A / math.sqrt(1.0 - _E2 * sin_lat * sin_lat)
    t = tan_lat * tan_lat
    c = _EP2 * cos_lat * cos_lat
    a_term = cos_lat * (lon_r - _LON0_RAD)

    m = _WGS84_A * (
        (1.0 - _E2 / 4.0 - 3.0 * _E2**2 / 64.0 - 5.0 * _E2**3 / 256.0) * lat_r
        - (3.0 * _E2 / 8.0 + 3.0 * _E2**2 / 32.0 + 45.0 * _E2**3 / 1024.0) * math.sin(2.0 * lat_r)
        + (15.0 * _E2**2 / 256.0 + 45.0 * _E2**3 / 1024.0) * math.sin(4.0 * lat_r)
        - (35.0 * _E2**3 / 3072.0) * math.sin(6.0 * lat_r)
    )

    easting = 500000.0 + _K0 * n * (
        a_term
        + (1.0 - t + c) * (a_term**3) / 6.0
        + (5.0 - 18.0 * t + t * t + 72.0 * c - 58.0 * _EP2) * (a_term**5) / 120.0
    )
    northing = _K0 * (
        m
        + n
        * tan_lat
        * (
            (a_term**2) / 2.0
            + (5.0 - t + 9.0 * c + 4.0 * c * c) * (a_term**4) / 24.0
            + (61.0 - 58.0 * t + t * t + 600.0 * c - 330.0 * _EP2) * (a_term**6) / 720.0
        )
    )
    return easting, northing


def _utm44n_to_wgs84(easting: float, northing: float) -> tuple[float, float]:
    """Inverse project UTM Zone 44N (EPSG:32644) meters to WGS84 (lon, lat)."""
    e1 = (1.0 - math.sqrt(1.0 - _E2)) / (1.0 + math.sqrt(1.0 - _E2))
    x = easting - 500000.0
    m = northing / _K0
    mu = m / (_WGS84_A * (1.0 - _E2 / 4.0 - 3.0 * _E2**2 / 64.0 - 5.0 * _E2**3 / 256.0))

    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * e1**3 / 32.0) * math.sin(2.0 * mu)
        + (21.0 * e1**2 / 16.0 - 55.0 * e1**4 / 32.0) * math.sin(4.0 * mu)
        + (151.0 * e1**3 / 96.0) * math.sin(6.0 * mu)
    )
    sin_p1 = math.sin(phi1)
    cos_p1 = math.cos(phi1)
    tan_p1 = math.tan(phi1)

    n1 = _WGS84_A / math.sqrt(1.0 - _E2 * sin_p1 * sin_p1)
    r1 = _WGS84_A * (1.0 - _E2) / ((1.0 - _E2 * sin_p1 * sin_p1) ** 1.5)
    t1 = tan_p1 * tan_p1
    c1 = _EP2 * cos_p1 * cos_p1
    d = x / (n1 * _K0)

    lat = phi1 - (n1 * tan_p1 / r1) * (
        (d**2) / 2.0
        - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1 * c1 - 9.0 * _EP2) * (d**4) / 24.0
        + (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1 * t1 - 252.0 * _EP2 - 3.0 * c1 * c1)
        * (d**6)
        / 720.0
    )
    lon = _LON0_RAD + (
        d
        - (1.0 + 2.0 * t1 + c1) * (d**3) / 6.0
        + (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1 * c1 + 8.0 * _EP2 + 24.0 * t1 * t1)
        * (d**5)
        / 120.0
    ) / cos_p1
    return math.degrees(lon), math.degrees(lat)


def _circumradius_3pts(p1: np.ndarray, p2: np.ndarray, p3: np.ndarray) -> float:
    a = float(np.linalg.norm(p2 - p1))
    b = float(np.linalg.norm(p3 - p2))
    c = float(np.linalg.norm(p1 - p3))
    if a < 1e-3 or b < 1e-3 or c < 1e-3:
        return math.inf
    area2 = abs((p2[0] - p1[0]) * (p3[1] - p1[1]) - (p2[1] - p1[1]) * (p3[0] - p1[0]))
    if area2 < 1e-3:
        return math.inf
    return (a * b * c) / (2.0 * area2)


def _round_advisory(raw_kmph: float, cap_kmph: float, cfg: WarningConfig) -> float:
    step = cfg.advisory_rounding_step_kmph
    rounded = round(raw_kmph / step) * step
    return float(min(cap_kmph, max(cfg.min_advisory_speed_kmph, rounded)))


class SpeedApiService:
    """Evaluates TelemetryPoint against real road geometry and IRC:73 curve advisory speeds."""

    def __init__(
        self,
        road_store: RoadDataStore,
        config: WarningConfig | None = None,
        *,
        hazard_store: HazardReportStore | None = None,
        observations: ObservationStore | None = None,
    ) -> None:
        self._road_store = road_store
        self._config = config or WarningConfig()
        self._hazard_store = hazard_store
        self._observations = observations
        # Module 2's warning rules, fed by this service's own evaluation. Repeats are left to the client.
        self._warning_engine = RouteWarningEngine(
            analyzer=SimpleNamespace(evaluate=self._evaluate), config=self._config
        )
        self._curve_cache: dict[int, tuple[LineString, list[CurveHazard]]] = {}

    def _get_metric_and_curves(
        self,
        record: dict[str, Any],
    ) -> tuple[LineString, list[CurveHazard]]:
        er_id = int(record["ER_ID"])
        cached = self._curve_cache.get(er_id)
        if cached is not None:
            return cached

        wgs_geom = (
            self._road_store.get_shapely_geometry(er_id)
            if isinstance(self._road_store, ParquetRoadDataStore)
            else parse_geometry(record.get("geometry"))
        )
        if not isinstance(wgs_geom, LineString):
            raise ValueError(f"Segment ER_ID={er_id} does not have a valid LineString geometry.")

        metric_geom = shapely_transform(_wgs84_to_utm44n, wgs_geom)
        design_speed = float(record.get("design_speed_kmph") or 40.0)
        hazards: list[CurveHazard] = []

        if metric_geom.length > 0.5 and len(metric_geom.coords) >= 3:
            simplified = metric_geom.simplify(2.0, preserve_topology=True)
            coords = np.asarray(simplified.coords, dtype=np.float64)[:, :2]
            for i in range(max(0, len(coords) - 2)):
                v1 = coords[i + 1] - coords[i]
                v2 = coords[i + 2] - coords[i + 1]
                n1 = float(np.linalg.norm(v1))
                n2 = float(np.linalg.norm(v2))
                if n1 < 1.0 or n2 < 1.0:
                    continue
                cos_t = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
                deflection_deg = math.degrees(math.acos(cos_t))
                if deflection_deg < self._config.min_curve_analysis_angle_deg:
                    continue

                raw_r = _circumradius_3pts(coords[i], coords[i + 1], coords[i + 2])
                radius_m = 2000.0 if not math.isfinite(raw_r) else float(max(10.0, min(2000.0, raw_r)))
                if deflection_deg >= self._config.hairpin_angle_deg:
                    h_type = HazardType.HAIRPIN_CURVE
                elif deflection_deg >= self._config.sharp_curve_angle_deg or radius_m <= self._config.high_risk_curve_radius_m:
                    h_type = HazardType.SHARP_CURVE
                elif deflection_deg >= self._config.moderate_curve_angle_deg:
                    h_type = HazardType.MODERATE_CURVE
                else:
                    continue

                raw_adv = math.sqrt(127.0 * max(10.0, radius_m) * self._config.superelevation_plus_friction)
                est_adv = _round_advisory(raw_adv, design_speed, self._config)
                vx, vy = float(coords[i + 1][0]), float(coords[i + 1][1])
                ch = float(metric_geom.project(Point(vx, vy)))
                lon_h, lat_h = _utm44n_to_wgs84(vx, vy)
                hazards.append(
                    CurveHazard(
                        hazard_id=f"curve-{er_id}-{i + 1}",
                        er_id=er_id,
                        hazard_type=h_type,
                        chainage_m=round(ch, 2),
                        location=GeoPoint(lat=round(lat_h, 6), lon=round(lon_h, 6)),
                        deflection_deg=round(deflection_deg, 2),
                        curve_radius_m=round(radius_m, 2),
                        estimated_advisory_speed_kmph=est_adv,
                        engineer_approved_advisory_speed_kmph=None,
                        is_advisory_officially_certified=False,
                        description=(
                            f"{h_type.value.replace('_', ' ').title()} at chainage {ch:.0f}m "
                            f"(R={radius_m:.1f}m, deflection={deflection_deg:.1f} deg, "
                            f"estimated uncertified advisory={est_adv:.0f} km/h)."
                        ),
                    )
                )

        hazards.sort(key=lambda h: h.chainage_m)
        self._curve_cache[er_id] = (metric_geom, hazards)
        return metric_geom, hazards

    def observe(self, telemetry: TelemetryPoint) -> SegmentEvaluationResult:
        """Evaluate one speed reading and attach Module 2's advance warnings."""
        return self._warning_engine.evaluate_point(telemetry)

    def observe_driver(
        self, telemetry: TelemetryPoint, *, source: Optional[SpeedSource] = None
    ) -> DriverSpeedResponse:
        """``observe`` for the driver screen: adds reports ahead and, given a source, keeps the reading."""
        result = self.observe(telemetry)
        if source is not None:
            self._record(result, source)
        return DriverSpeedResponse(
            **result.model_dump(), reported_hazards=self._reports_ahead(result)
        )

    def _record(self, result: SegmentEvaluationResult, source: SpeedSource) -> None:
        """Keep road, speed and conditions only. A storage fault must not cost the driver a warning."""
        comp = result.speed_comparison
        if (
            self._observations is None
            or comp.observed_speed_kmph < _MIN_RECORDED_KMPH
            or result.snap_distance_m > self._config.max_snap_distance_m
        ):
            return
        try:
            self._observations.add_speed(
                er_id=result.matched_er_id,
                source=source,
                observed_speed_kmph=comp.observed_speed_kmph,
                advisory_speed_kmph=comp.compared_advisory_speed_kmph,
                adjusted_advisory_kmph=comp.weather_adjusted_advisory_speed_kmph,
                weather_condition=result.weather_condition.value,
                compatibility_status=result.compatibility_status.value,
            )
        except Exception:
            logger.exception("Could not store a speed reading")

    def _reports_ahead(self, result: SegmentEvaluationResult) -> list[ReportedHazardAhead]:
        """Recent driver reports further along this road, nearest first, with near-duplicates merged."""
        if self._hazard_store is None:
            return []
        reports = self._hazard_store.list_reports(er_id=result.matched_er_id, limit=200)
        if not reports:
            return []
        metric_geom, _ = self._get_metric_and_curves(self._road_store.get_by_er_id(result.matched_er_id))
        oldest = datetime.now(timezone.utc) - _REPORT_MAX_AGE
        ahead: list[tuple[float, dict[str, Any]]] = []
        for report in reports:
            if datetime.fromisoformat(report["created_at"].replace("Z", "+00:00")) < oldest:
                continue
            point = Point(_wgs84_to_utm44n(report["lon"], report["lat"]))
            if point.distance(metric_geom) > self._config.max_snap_distance_m:
                continue
            delta = float(metric_geom.project(point)) - result.chainage_m
            if result.direction == TravelDirection.REVERSE:
                delta = -delta
            if 0.0 <= delta <= self._config.lookahead_distance_m:
                ahead.append((delta, report))

        merged: list[ReportedHazardAhead] = []
        for delta, report in sorted(ahead, key=lambda pair: pair[0]):
            same = next(
                (
                    m
                    for m in merged
                    if m.hazard_type == report["hazard_type"] and delta - m.distance_m <= _REPORT_CLUSTER_M
                ),
                None,
            )
            if same is not None:
                same.report_count += 1
                same.latest_reported_at = max(same.latest_reported_at, report["created_at"])
                continue
            merged.append(
                ReportedHazardAhead(
                    hazard_type=report["hazard_type"],
                    distance_m=round(delta, 1),
                    report_count=1,
                    latest_reported_at=report["created_at"],
                )
            )
        return merged

    def _school_zone_ahead(
        self, record: dict[str, Any], *, total_len: float, chainage_m: float, forward: bool, v_mps: float | None
    ) -> Optional[UpcomingHazardDistance]:
        """The passport flags the whole road, not a spot, so Module 2 places the zone at its midpoint."""
        if int(record.get("school_zone_flag") or 0) != 1:
            return None
        middle = total_len * 0.5
        delta = middle - chainage_m if forward else chainage_m - middle
        if not 0.0 <= delta <= self._config.lookahead_distance_m:
            return None
        er_id = int(record["ER_ID"])
        lat, lon = record.get("centroid_lat"), record.get("centroid_lon")
        if lat is None or lon is None:
            return None
        return UpcomingHazardDistance(
            hazard_id=f"school-{er_id}",
            er_id=er_id,
            hazard_type=HazardType.SCHOOL_ZONE,
            distance_m=round(delta, 2),
            time_to_hazard_s=round(delta / v_mps, 2) if v_mps is not None else None,
            location=GeoPoint(lat=float(lat), lon=float(lon)),
            chainage_m=round(middle, 2),
            target_advisory_speed_kmph=None,
            is_target_officially_certified=False,
            is_high_risk_approach=False,
            reasons=["This road is flagged as a school zone; the school's exact position is not recorded."],
        )

    def _evaluate(self, telemetry: TelemetryPoint) -> SegmentEvaluationResult:
        """Evaluate observed GPS speed against matched road geometry and weather."""
        if telemetry.er_id is not None:
            record = self._road_store.get_by_er_id(int(telemetry.er_id))
        else:
            record = self._road_store.find_nearest_segment(
                lat=telemetry.lat,
                lon=telemetry.lon,
                max_distance_m=self._config.max_snap_distance_m,
            )

        er_id = int(record["ER_ID"])
        metric_geom, curves = self._get_metric_and_curves(record)
        total_len = float(metric_geom.length)

        gps_x, gps_y = _wgs84_to_utm44n(telemetry.lon, telemetry.lat)
        gps_pt = Point(gps_x, gps_y)
        snap_dist_m = round(float(gps_pt.distance(metric_geom)), 2)

        if telemetry.chainage_m is not None:
            chainage_m = max(0.0, min(total_len, float(telemetry.chainage_m)))
        else:
            chainage_m = round(float(metric_geom.project(gps_pt)), 2)

        design_speed = float(record.get("design_speed_kmph") or 40.0)
        geom_advisory = float(record.get("advisory_speed_kmph") or design_speed)
        surface_clean = str(record.get("surface_clean") or "unknown")
        weather = telemetry.weather_condition
        weather_factor = self._config.weather_speed_factors.get(weather.value, 1.0)
        surface_factor = self._config.unpaved_surface_factor if surface_clean.lower() == "unpaved" else 1.0
        weather_adj_advisory = _round_advisory(
            geom_advisory * weather_factor * surface_factor,
            design_speed,
            self._config,
        )

        obs_speed = float(telemetry.observed_speed_kmph)
        adv_excess = round(obs_speed - geom_advisory, 2)
        weather_excess = round(obs_speed - weather_adj_advisory, 2)

        # Upcoming hazards along travel direction
        v_mps = max(0.1, obs_speed / 3.6) if obs_speed > 0 else None
        upcoming: list[UpcomingHazardDistance] = []
        for c in curves:
            delta = (
                c.chainage_m - chainage_m
                if telemetry.direction == TravelDirection.FORWARD
                else chainage_m - c.chainage_m
            )
            if 0.0 <= delta <= self._config.lookahead_distance_m:
                tth = round(delta / v_mps, 2) if v_mps is not None else None
                upcoming.append(
                    UpcomingHazardDistance(
                        hazard_id=c.hazard_id,
                        er_id=er_id,
                        hazard_type=c.hazard_type,
                        distance_m=round(delta, 2),
                        time_to_hazard_s=tth,
                        location=c.location,
                        chainage_m=c.chainage_m,
                        curve_radius_m=c.curve_radius_m,
                        deflection_deg=c.deflection_deg,
                        target_advisory_speed_kmph=c.estimated_advisory_speed_kmph,
                        is_target_officially_certified=False,
                        is_high_risk_approach=obs_speed > c.estimated_advisory_speed_kmph + self._config.advisory_warning_excess_kmph,
                        reasons=[c.description],
                    )
                )
        upcoming.sort(key=lambda u: u.distance_m)
        # Curves have a measured position, so only they count as the next hazard and its distance.
        next_hazard = upcoming[0] if upcoming else None
        school = self._school_zone_ahead(
            record,
            total_len=total_len,
            chainage_m=chainage_m,
            forward=telemetry.direction == TravelDirection.FORWARD,
            v_mps=v_mps,
        )
        if school is not None:
            upcoming = sorted([*upcoming, school], key=lambda u: u.distance_m)

        # Determine compatibility status & voice alert code
        if weather_excess >= self._config.advisory_critical_excess_kmph:
            compat = CompatibilityStatus.UNSAFE_CRITICAL
            alert_code = "SHARP_CURVE_SLOW_DOWN" if next_hazard else "CRITICAL_SPEED_REDUCTION"
            msg = f"Critical excess speed. Reduce speed to {int(round(weather_adj_advisory))} km/h."
        elif weather_excess >= self._config.advisory_warning_excess_kmph:
            compat = CompatibilityStatus.UNSAFE_MODERATE
            alert_code = "REDUCE_SPEED_FOR_GEOMETRY"
            msg = f"Speed exceeds curve/weather advisory. Slow to {int(round(weather_adj_advisory))} km/h."
        elif weather_excess >= self._config.advisory_caution_excess_kmph:
            compat = CompatibilityStatus.CAUTION
            alert_code = "APPROACHING_CURVE_CAUTION"
            msg = f"Slightly above advisory speed ({int(round(weather_adj_advisory))} km/h)."
        else:
            compat = CompatibilityStatus.SAFE
            alert_code = "SPEED_SAFE"
            msg = f"Observed speed {obs_speed:.0f} km/h is within advisory ({weather_adj_advisory:.0f} km/h)."

        static_gap = float(record.get("speed_geometry_gap_kmph") or max(0.0, design_speed - geom_advisory))
        static_ratio = float(record.get("speed_incompatibility_ratio") or (static_gap / max(1.0, design_speed)))
        has_static = (
            static_gap >= self._config.static_mismatch_gap_kmph
            or static_ratio >= self._config.static_mismatch_ratio
        )

        speed_comparison = SpeedComparisonResult(
            observed_speed_kmph=round(obs_speed, 2),
            category_design_speed_kmph=round(design_speed, 2),
            verified_legal_speed_limit_kmph=None,
            legal_limit_status=LegalLimitStatus.UNAVAILABLE,
            legal_limit_source=None,
            legal_limit_excess_kmph=None,
            exceeds_verified_legal_limit=None,
            legal_limit_note="No verified statutory speed limit registered; legal limit unavailable.",
            engineer_approved_advisory_speed_kmph=None,
            advisory_approved_by=None,
            geometry_estimated_advisory_speed_kmph=round(geom_advisory, 2),
            compared_advisory_speed_kmph=round(geom_advisory, 2),
            weather_adjusted_advisory_speed_kmph=round(weather_adj_advisory, 2),
            advisory_speed_certification=AdvisoryCertificationStatus.ESTIMATED_UNCERTIFIED,
            is_advisory_officially_certified=False,
            advisory_excess_kmph=adv_excess,
            weather_adjusted_excess_kmph=weather_excess,
            exceeds_advisory_speed=adv_excess > 0.0,
            exceeds_weather_adjusted_advisory=weather_excess > 0.0,
            advisory_provenance_note="Geometry-derived IRC:73 curve advisory speed (uncertified estimate).",
        )

        if compat == CompatibilityStatus.UNSAFE_CRITICAL:
            mismatch_sev = WarningSeverity.CRITICAL
        elif compat == CompatibilityStatus.UNSAFE_MODERATE:
            mismatch_sev = WarningSeverity.WARNING
        elif compat == CompatibilityStatus.CAUTION or has_static:
            mismatch_sev = WarningSeverity.CAUTION
        else:
            mismatch_sev = WarningSeverity.INFO

        mismatch_reasons = [
            f"Static design vs geometry advisory gap is {static_gap:.1f} km/h (ratio {static_ratio:.2f}).",
            f"Dynamic speed excess over weather-adjusted advisory is {weather_excess:+.1f} km/h.",
        ]
        mismatch = SpeedGeometryMismatch(
            has_static_design_mismatch=has_static,
            has_legal_vs_advisory_mismatch=False,
            has_dynamic_speed_mismatch=weather_excess > 0.0,
            static_gap_kmph=round(static_gap, 2),
            static_incompatibility_ratio=round(static_ratio, 4),
            dynamic_excess_kmph=round(weather_excess, 2),
            mismatch_severity=mismatch_sev,
            reasons=mismatch_reasons,
        )

        return SegmentEvaluationResult(
            matched_er_id=er_id,
            road_name=str(record.get("RoadName") or f"Segment {er_id}"),
            road_category=str(record.get("RoadCatego") or "UNKNOWN"),
            vehicle_location=GeoPoint(lat=round(telemetry.lat, 6), lon=round(telemetry.lon, 6)),
            chainage_m=round(chainage_m, 2),
            snap_distance_m=snap_dist_m,
            direction=telemetry.direction,
            weather_condition=weather,
            speed_comparison=speed_comparison,
            mismatch=mismatch,
            next_hazard=next_hazard,
            distance_to_next_hazard_m=next_hazard.distance_m if next_hazard else None,
            upcoming_hazards=upcoming,
            high_risk_curve_approaches=[u for u in upcoming if u.is_high_risk_approach],
            compatibility_status=compat,
            voice_alert_code=alert_code,
            recommended_speed_message=msg,
            warnings=[],
            api_evaluate_payload={
                "matched_er_id": er_id,
                "observed_speed_kmph": round(obs_speed, 2),
                "weather_adjusted_advisory_speed_kmph": round(weather_adj_advisory, 2),
                "compatibility_status": compat.value,
            },
        )
