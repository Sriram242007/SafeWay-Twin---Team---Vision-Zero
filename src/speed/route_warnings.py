"""Configurable advance warning engine and route simulation mode for Module 2."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Union

from pyproj import Transformer

from .schemas import (
    AdvanceWarningEvent,
    AdvisoryCertificationStatus,
    GeoPoint,
    HazardType,
    ReferenceSpeedType,
    RoadGeometryProfile,
    RouteSimulationResult,
    RouteSimulationWaypointResult,
    SegmentEvaluationResult,
    TelemetryPoint,
    TravelDirection,
    UpcomingHazardDistance,
    WarningConfig,
    WarningSeverity,
    WarningStage,
    WarningType,
    WeatherCondition,
)
from .speed_analyzer import SpeedAnalyzer, TN_METRIC_CRS, WGS84_CRS

_METRIC_TO_WGS84 = Transformer.from_crs(TN_METRIC_CRS, WGS84_CRS, always_xy=True)

SpeedSchedule = Union[float, Callable[[float, RoadGeometryProfile], float]]


def _utc_iso_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class RouteWarningEngine:
    """Stateful configurable warning generator with advance-stage tracking and cooldown deduplication."""

    def __init__(
        self,
        analyzer: Optional[SpeedAnalyzer] = None,
        config: Optional[WarningConfig] = None,
    ) -> None:
        self.analyzer = analyzer or SpeedAnalyzer(config=config)
        self.config = config or self.analyzer.config
        self._event_seq = 0
        self._last_emitted_distance: dict[tuple[int, str, str, str], float] = {}

    def reset_cooldowns(self) -> None:
        """Reset route deduplication state."""
        self._last_emitted_distance.clear()

    def _next_event_id(self) -> str:
        self._event_seq += 1
        return f"warn-{self._event_seq:05d}"

    def _should_emit(
        self,
        er_id: int,
        warning_type: WarningType,
        stage: WarningStage,
        hazard_key: str,
        route_distance_m: Optional[float],
    ) -> bool:
        if route_distance_m is None or self.config.deduplicate_cooldown_m <= 0.0:
            return True
        dedup_key = (er_id, warning_type.value, stage.value, hazard_key)
        prev_dist = self._last_emitted_distance.get(dedup_key)
        if prev_dist is not None and abs(route_distance_m - prev_dist) < self.config.deduplicate_cooldown_m:
            return False
        self._last_emitted_distance[dedup_key] = route_distance_m
        return True

    def _classify_stage(self, distance_m: Optional[float], tth_s: Optional[float]) -> WarningStage:
        if distance_m is None:
            return WarningStage.ON_HAZARD
        if distance_m <= 15.0:
            return WarningStage.ON_HAZARD
        if distance_m <= self.config.imminent_warning_distance_m or (
            tth_s is not None and tth_s <= self.config.imminent_tth_s
        ):
            return WarningStage.IMMINENT
        if distance_m <= self.config.urgent_warning_distance_m or (
            tth_s is not None and tth_s <= self.config.urgent_tth_s
        ):
            return WarningStage.URGENT
        return WarningStage.ADVANCE

    def _within_advance_horizon(self, hazard: UpcomingHazardDistance) -> bool:
        if hazard.distance_m <= self.config.advance_warning_distance_m:
            return True
        if hazard.time_to_hazard_s is not None and hazard.time_to_hazard_s <= self.config.advance_tth_s:
            return True
        return False

    def _advisory_ref_type(self, is_certified: bool, weather: WeatherCondition) -> ReferenceSpeedType:
        if is_certified:
            return ReferenceSpeedType.ENGINEER_APPROVED_ADVISORY
        if self.config.use_weather_adjusted_advisory_for_warnings and weather != WeatherCondition.DAY_CLEAR:
            return ReferenceSpeedType.WEATHER_ADJUSTED_ADVISORY_UNCERTIFIED
        return ReferenceSpeedType.ESTIMATED_CURVE_ADVISORY_UNCERTIFIED

    def evaluate_point(
        self,
        telemetry: TelemetryPoint,
        route_distance_m: Optional[float] = None,
    ) -> SegmentEvaluationResult:
        """Evaluate telemetry and generate structured advance warning events with explicit reasons."""
        result = self.analyzer.evaluate(telemetry)
        ts = telemetry.timestamp_utc or _utc_iso_now()
        comp = result.speed_comparison
        warnings: list[AdvanceWarningEvent] = []

        # 1. Verified legal speed limit exceedance (never triggered without a verified legal limit)
        if (
            self.config.enable_legal_limit_warnings
            and comp.verified_legal_speed_limit_kmph is not None
            and comp.exceeds_verified_legal_limit
            and comp.legal_limit_excess_kmph is not None
        ):
            severity = (
                WarningSeverity.CRITICAL
                if comp.legal_limit_excess_kmph >= self.config.legal_limit_critical_excess_kmph
                else WarningSeverity.WARNING
            )
            stage = WarningStage.ON_HAZARD
            if self._should_emit(
                result.matched_er_id, WarningType.LEGAL_SPEED_LIMIT_EXCEEDED, stage, "legal", route_distance_m
            ):
                warnings.append(
                    AdvanceWarningEvent(
                        event_id=self._next_event_id(),
                        timestamp_utc=ts,
                        er_id=result.matched_er_id,
                        road_name=result.road_name,
                        warning_type=WarningType.LEGAL_SPEED_LIMIT_EXCEEDED,
                        severity=severity,
                        stage=stage,
                        distance_to_hazard_m=0.0,
                        time_to_hazard_s=0.0,
                        observed_speed_kmph=comp.observed_speed_kmph,
                        reference_speed_kmph=comp.verified_legal_speed_limit_kmph,
                        excess_speed_kmph=comp.legal_limit_excess_kmph,
                        reference_speed_type=ReferenceSpeedType.VERIFIED_LEGAL_LIMIT,
                        is_reference_officially_certified=True,
                        reasons=[
                            f"Observed GPS speed ({comp.observed_speed_kmph:.1f} km/h) exceeds verified legal speed limit "
                            f"({comp.verified_legal_speed_limit_kmph:.1f} km/h) by {comp.legal_limit_excess_kmph:.1f} km/h.",
                            f"Legal speed limit source: {comp.legal_limit_source}.",
                        ],
                        reason_codes=["VERIFIED_LEGAL_LIMIT_EXCEEDED"],
                        recommended_action=(
                            f"Reduce speed immediately to {comp.verified_legal_speed_limit_kmph:.0f} km/h or below."
                        ),
                        voice_alert_code="LEGAL_SPEED_LIMIT_EXCEEDED",
                        vehicle_location=result.vehicle_location,
                        hazard_location=result.vehicle_location,
                    )
                )

        # 2. High-risk curve approach advance warnings
        if self.config.enable_curve_approach_warnings:
            for curve in result.high_risk_curve_approaches:
                if not self._within_advance_horizon(curve):
                    continue
                target_speed = curve.target_advisory_speed_kmph or comp.compared_advisory_speed_kmph
                excess = round(comp.observed_speed_kmph - target_speed, 2)
                stage = self._classify_stage(curve.distance_m, curve.time_to_hazard_s)
                if excess >= self.config.advisory_critical_excess_kmph or stage in (
                    WarningStage.IMMINENT,
                    WarningStage.ON_HAZARD,
                ):
                    severity = WarningSeverity.CRITICAL
                elif excess >= self.config.advisory_warning_excess_kmph or stage == WarningStage.URGENT:
                    severity = WarningSeverity.WARNING
                else:
                    severity = WarningSeverity.CAUTION

                ref_type = self._advisory_ref_type(curve.is_target_officially_certified, result.weather_condition)
                cert_note = (
                    "Engineer-approved advisory speed."
                    if curve.is_target_officially_certified
                    else "Geometry-estimated curve advisory speed (IRC:73 estimate; NOT officially certified)."
                )
                reasons = list(curve.reasons) + [cert_note]

                if self._should_emit(
                    result.matched_er_id, WarningType.HIGH_RISK_CURVE_APPROACH, stage, curve.hazard_id, route_distance_m
                ):
                    warnings.append(
                        AdvanceWarningEvent(
                            event_id=self._next_event_id(),
                            timestamp_utc=ts,
                            er_id=result.matched_er_id,
                            road_name=result.road_name,
                            warning_type=WarningType.HIGH_RISK_CURVE_APPROACH,
                            severity=severity,
                            stage=stage,
                            distance_to_hazard_m=curve.distance_m,
                            time_to_hazard_s=curve.time_to_hazard_s,
                            observed_speed_kmph=comp.observed_speed_kmph,
                            reference_speed_kmph=target_speed,
                            excess_speed_kmph=excess,
                            reference_speed_type=ref_type,
                            is_reference_officially_certified=curve.is_target_officially_certified,
                            reasons=reasons,
                            reason_codes=["HIGH_RISK_CURVE_APPROACH", curve.hazard_type.value],
                            recommended_action=(
                                f"Decelerate to {target_speed:.0f} km/h before curve in {curve.distance_m:.0f}m."
                            ),
                            voice_alert_code="SHARP_CURVE_SLOW_DOWN",
                            vehicle_location=result.vehicle_location,
                            hazard_location=curve.location,
                        )
                    )

        # 3. Segment advisory speed exceedance
        active_advisory = (
            comp.weather_adjusted_advisory_speed_kmph
            if self.config.use_weather_adjusted_advisory_for_warnings
            else comp.compared_advisory_speed_kmph
        )
        adv_excess = round(comp.observed_speed_kmph - active_advisory, 2)
        if self.config.enable_advisory_warnings and adv_excess >= self.config.advisory_caution_excess_kmph:
            if adv_excess >= self.config.advisory_critical_excess_kmph:
                severity = WarningSeverity.CRITICAL
            elif adv_excess >= self.config.advisory_warning_excess_kmph:
                severity = WarningSeverity.WARNING
            else:
                severity = WarningSeverity.CAUTION

            ref_type = self._advisory_ref_type(comp.is_advisory_officially_certified, result.weather_condition)
            stage = WarningStage.ON_HAZARD
            if self._should_emit(
                result.matched_er_id, WarningType.ADVISORY_SPEED_EXCEEDED, stage, "segment-advisory", route_distance_m
            ):
                warnings.append(
                    AdvanceWarningEvent(
                        event_id=self._next_event_id(),
                        timestamp_utc=ts,
                        er_id=result.matched_er_id,
                        road_name=result.road_name,
                        warning_type=WarningType.ADVISORY_SPEED_EXCEEDED,
                        severity=severity,
                        stage=stage,
                        distance_to_hazard_m=result.distance_to_next_hazard_m,
                        time_to_hazard_s=result.next_hazard.time_to_hazard_s if result.next_hazard else None,
                        observed_speed_kmph=comp.observed_speed_kmph,
                        reference_speed_kmph=active_advisory,
                        excess_speed_kmph=adv_excess,
                        reference_speed_type=ref_type,
                        is_reference_officially_certified=comp.is_advisory_officially_certified,
                        reasons=[
                            f"Observed GPS speed ({comp.observed_speed_kmph:.1f} km/h) exceeds active advisory speed "
                            f"({active_advisory:.1f} km/h) by {adv_excess:.1f} km/h.",
                            comp.advisory_provenance_note,
                        ],
                        reason_codes=["ADVISORY_SPEED_EXCEEDED"],
                        recommended_action=f"Reduce speed to {active_advisory:.0f} km/h.",
                        voice_alert_code="ADVISORY_SPEED_EXCEEDED",
                        vehicle_location=result.vehicle_location,
                        hazard_location=result.next_hazard.location if result.next_hazard else None,
                    )
                )

        # 4. Speed–geometry mismatch warning
        mismatch = result.mismatch
        if self.config.enable_mismatch_warnings and (
            mismatch.has_dynamic_speed_mismatch
            or mismatch.has_legal_vs_advisory_mismatch
            or (mismatch.has_static_design_mismatch and adv_excess > 0.0)
        ):
            stage = WarningStage.ADVANCE if result.next_hazard else WarningStage.ON_HAZARD
            ref_type = self._advisory_ref_type(comp.is_advisory_officially_certified, result.weather_condition)
            if self._should_emit(
                result.matched_er_id, WarningType.SPEED_GEOMETRY_MISMATCH, stage, "mismatch", route_distance_m
            ):
                warnings.append(
                    AdvanceWarningEvent(
                        event_id=self._next_event_id(),
                        timestamp_utc=ts,
                        er_id=result.matched_er_id,
                        road_name=result.road_name,
                        warning_type=WarningType.SPEED_GEOMETRY_MISMATCH,
                        severity=mismatch.mismatch_severity,
                        stage=stage,
                        distance_to_hazard_m=result.distance_to_next_hazard_m,
                        time_to_hazard_s=result.next_hazard.time_to_hazard_s if result.next_hazard else None,
                        observed_speed_kmph=comp.observed_speed_kmph,
                        reference_speed_kmph=active_advisory,
                        excess_speed_kmph=adv_excess,
                        reference_speed_type=ref_type,
                        is_reference_officially_certified=comp.is_advisory_officially_certified,
                        reasons=list(mismatch.reasons),
                        reason_codes=["SPEED_GEOMETRY_MISMATCH"],
                        recommended_action=(
                            f"Road geometry does not support current speed; target {active_advisory:.0f} km/h."
                        ),
                        voice_alert_code="SPEED_GEOMETRY_MISMATCH",
                        vehicle_location=result.vehicle_location,
                        hazard_location=result.next_hazard.location if result.next_hazard else None,
                    )
                )

        # 5. School zone advance warning
        if self.config.enable_school_zone_warnings:
            for hz in result.upcoming_hazards:
                if hz.hazard_type != HazardType.SCHOOL_ZONE or not self._within_advance_horizon(hz):
                    continue
                stage = self._classify_stage(hz.distance_m, hz.time_to_hazard_s)
                ref_type = self._advisory_ref_type(comp.is_advisory_officially_certified, result.weather_condition)
                if self._should_emit(
                    result.matched_er_id, WarningType.SCHOOL_ZONE_APPROACH, stage, hz.hazard_id, route_distance_m
                ):
                    warnings.append(
                        AdvanceWarningEvent(
                            event_id=self._next_event_id(),
                            timestamp_utc=ts,
                            er_id=result.matched_er_id,
                            road_name=result.road_name,
                            warning_type=WarningType.SCHOOL_ZONE_APPROACH,
                            severity=WarningSeverity.CAUTION,
                            stage=stage,
                            distance_to_hazard_m=hz.distance_m,
                            time_to_hazard_s=hz.time_to_hazard_s,
                            observed_speed_kmph=comp.observed_speed_kmph,
                            reference_speed_kmph=active_advisory,
                            excess_speed_kmph=adv_excess,
                            reference_speed_type=ref_type,
                            is_reference_officially_certified=comp.is_advisory_officially_certified,
                            reasons=list(hz.reasons),
                            reason_codes=["SCHOOL_ZONE_APPROACH"],
                            recommended_action="School zone ahead: exercise caution and watch for pedestrians.",
                            voice_alert_code="SCHOOL_ZONE_AHEAD",
                            vehicle_location=result.vehicle_location,
                            hazard_location=hz.location,
                        )
                    )

        return result.model_copy(update={"warnings": warnings})

    @staticmethod
    def warnings_to_json(warnings: list[AdvanceWarningEvent], indent: int = 2) -> str:
        """Serialize warning events to structured JSON."""
        return json.dumps([w.model_dump(mode="json") for w in warnings], indent=indent)


def _build_simulation_summary(
    scenario_name: str,
    er_ids: list[int],
    direction: TravelDirection,
    weather_condition: WeatherCondition,
    waypoint_results: list[RouteSimulationWaypointResult],
    all_warnings: list[AdvanceWarningEvent],
    total_distance_m: float,
) -> RouteSimulationResult:
    type_counts = Counter(w.warning_type.value for w in all_warnings)
    sev_counts = Counter(w.severity.value for w in all_warnings)
    dists = [wp.distance_to_next_hazard_m for wp in waypoint_results if wp.distance_to_next_hazard_m is not None]
    max_obs = max((wp.observed_speed_kmph for wp in waypoint_results), default=0.0)
    max_exc = max((w.excess_speed_kmph for w in all_warnings), default=0.0)

    return RouteSimulationResult(
        scenario_name=scenario_name,
        er_ids=er_ids,
        direction=direction,
        weather_condition=weather_condition,
        total_waypoints=len(waypoint_results),
        total_distance_m=round(total_distance_m, 2),
        total_warnings=len(all_warnings),
        warnings_by_type=dict(type_counts),
        warnings_by_severity=dict(sev_counts),
        min_distance_to_hazard_m=min(dists) if dists else None,
        max_observed_speed_kmph=round(max_obs, 2),
        max_excess_speed_kmph=round(max_exc, 2),
        legal_limit_violations=type_counts.get(WarningType.LEGAL_SPEED_LIMIT_EXCEEDED.value, 0),
        advisory_violations=type_counts.get(WarningType.ADVISORY_SPEED_EXCEEDED.value, 0),
        high_risk_curve_approaches_count=type_counts.get(WarningType.HIGH_RISK_CURVE_APPROACH.value, 0),
        waypoints=waypoint_results,
        warning_events=all_warnings,
    )


def simulate_route(
    engine: RouteWarningEngine,
    er_ids: list[int],
    speed_kmph: SpeedSchedule,
    step_distance_m: float = 50.0,
    direction: TravelDirection = TravelDirection.FORWARD,
    weather_condition: WeatherCondition = WeatherCondition.DAY_CLEAR,
    scenario_name: str = "route_simulation",
    start_time_utc: Optional[datetime] = None,
    max_distance_m: Optional[float] = None,
) -> RouteSimulationResult:
    """Route simulation mode: traverse Road Safety Passport segments and emit structured JSON warnings."""
    if not er_ids:
        raise ValueError("er_ids must contain at least one ER_ID.")
    if step_distance_m <= 0.0:
        raise ValueError("step_distance_m must be positive.")

    engine.reset_cooldowns()
    current_time = start_time_utc or datetime.now(timezone.utc)
    cumulative_dist_m = 0.0
    step_idx = 0

    waypoint_results: list[RouteSimulationWaypointResult] = []
    all_warnings: list[AdvanceWarningEvent] = []

    for er_id in er_ids:
        road_profile = engine.analyzer.get_road_geometry_profile(er_id)
        metric_geom = engine.analyzer.repository.get_metric_geometry(er_id)
        seg_len = float(metric_geom.length)

        if direction == TravelDirection.FORWARD:
            chainages = []
            pos = 0.0
            while pos < seg_len:
                chainages.append(pos)
                pos += step_distance_m
            chainages.append(seg_len)
        else:
            chainages = []
            pos = seg_len
            while pos > 0.0:
                chainages.append(pos)
                pos -= step_distance_m
            chainages.append(0.0)

        prev_ch: Optional[float] = None
        for ch in chainages:
            if prev_ch is not None:
                step_delta = abs(ch - prev_ch)
                cumulative_dist_m += step_delta
            else:
                step_delta = 0.0
            prev_ch = ch

            if max_distance_m is not None and cumulative_dist_m > max_distance_m:
                break

            obs_speed = float(speed_kmph(cumulative_dist_m, road_profile) if callable(speed_kmph) else speed_kmph)
            if step_delta > 0.0 and obs_speed > 0.1:
                current_time = current_time + timedelta(seconds=step_delta / (obs_speed / 3.6))

            pt_m = metric_geom.interpolate(ch)
            lon, lat = _METRIC_TO_WGS84.transform(pt_m.x, pt_m.y)
            telemetry = TelemetryPoint(
                lat=round(float(lat), 6),
                lon=round(float(lon), 6),
                observed_speed_kmph=obs_speed,
                er_id=er_id,
                direction=direction,
                weather_condition=weather_condition,
                timestamp_utc=current_time.isoformat().replace("+00:00", "Z"),
                chainage_m=ch,
            )

            eval_res = engine.evaluate_point(telemetry, route_distance_m=cumulative_dist_m)
            comp = eval_res.speed_comparison

            waypoint_results.append(
                RouteSimulationWaypointResult(
                    step_index=step_idx,
                    timestamp_utc=telemetry.timestamp_utc or _utc_iso_now(),
                    er_id=er_id,
                    road_name=eval_res.road_name,
                    route_distance_m=round(cumulative_dist_m, 2),
                    segment_chainage_m=eval_res.chainage_m,
                    location=eval_res.vehicle_location,
                    observed_speed_kmph=obs_speed,
                    compatibility_status=eval_res.compatibility_status,
                    distance_to_next_hazard_m=eval_res.distance_to_next_hazard_m,
                    next_hazard_type=eval_res.next_hazard.hazard_type if eval_res.next_hazard else None,
                    verified_legal_speed_limit_kmph=comp.verified_legal_speed_limit_kmph,
                    compared_advisory_speed_kmph=comp.compared_advisory_speed_kmph,
                    is_advisory_officially_certified=comp.is_advisory_officially_certified,
                    warnings_triggered=eval_res.warnings,
                )
            )
            all_warnings.extend(eval_res.warnings)
            step_idx += 1

    return _build_simulation_summary(
        scenario_name=scenario_name,
        er_ids=er_ids,
        direction=direction,
        weather_condition=weather_condition,
        waypoint_results=waypoint_results,
        all_warnings=all_warnings,
        total_distance_m=cumulative_dist_m,
    )


def simulate_telemetry_trace(
    engine: RouteWarningEngine,
    telemetry_points: list[TelemetryPoint],
    scenario_name: str = "telemetry_trace_simulation",
) -> RouteSimulationResult:
    """Simulate a route from an explicit sequence of GPS telemetry points."""
    if not telemetry_points:
        raise ValueError("telemetry_points must contain at least one observation.")

    engine.reset_cooldowns()
    waypoint_results: list[RouteSimulationWaypointResult] = []
    all_warnings: list[AdvanceWarningEvent] = []
    er_ids_seen: list[int] = []
    cumulative_dist_m = 0.0
    prev_loc: Optional[GeoPoint] = None

    for idx, tp in enumerate(telemetry_points):
        eval_res = engine.evaluate_point(tp, route_distance_m=cumulative_dist_m)
        if eval_res.matched_er_id not in er_ids_seen:
            er_ids_seen.append(eval_res.matched_er_id)

        if prev_loc is not None:
            # Approximate step distance via metric projection if same segment, else Euclidean fallback
            from .speed_analyzer import _WGS84_TO_METRIC

            x1, y1 = _WGS84_TO_METRIC.transform(prev_loc.lon, prev_loc.lat)
            x2, y2 = _WGS84_TO_METRIC.transform(eval_res.vehicle_location.lon, eval_res.vehicle_location.lat)
            cumulative_dist_m += ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        prev_loc = eval_res.vehicle_location

        comp = eval_res.speed_comparison
        waypoint_results.append(
            RouteSimulationWaypointResult(
                step_index=idx,
                timestamp_utc=tp.timestamp_utc or _utc_iso_now(),
                er_id=eval_res.matched_er_id,
                road_name=eval_res.road_name,
                route_distance_m=round(cumulative_dist_m, 2),
                segment_chainage_m=eval_res.chainage_m,
                location=eval_res.vehicle_location,
                observed_speed_kmph=tp.observed_speed_kmph,
                compatibility_status=eval_res.compatibility_status,
                distance_to_next_hazard_m=eval_res.distance_to_next_hazard_m,
                next_hazard_type=eval_res.next_hazard.hazard_type if eval_res.next_hazard else None,
                verified_legal_speed_limit_kmph=comp.verified_legal_speed_limit_kmph,
                compared_advisory_speed_kmph=comp.compared_advisory_speed_kmph,
                is_advisory_officially_certified=comp.is_advisory_officially_certified,
                warnings_triggered=eval_res.warnings,
            )
        )
        all_warnings.extend(eval_res.warnings)

    return _build_simulation_summary(
        scenario_name=scenario_name,
        er_ids=er_ids_seen,
        direction=telemetry_points[0].direction,
        weather_condition=telemetry_points[0].weather_condition,
        waypoint_results=waypoint_results,
        all_warnings=all_warnings,
        total_distance_m=cumulative_dist_m,
    )
