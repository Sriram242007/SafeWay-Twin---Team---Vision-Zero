"""Module 2: Speed–Geometry Intelligence package for RoadGuard AI (SafeWay Twin)."""

from .schemas import (
    AdvanceWarningEvent,
    AdvisoryCertificationStatus,
    CompatibilityStatus,
    CurveHazard,
    GeoPoint,
    HazardType,
    LegalLimitStatus,
    ReferenceSpeedType,
    RoadGeometryProfile,
    RouteSimulationResult,
    RouteSimulationWaypointResult,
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
    WarningStage,
    WarningType,
    WeatherCondition,
)

_LAZY_EXPORTS = {
    "RouteWarningEngine": ".route_warnings",
    "simulate_route": ".route_warnings",
    "PassportSpeedRepository": ".speed_analyzer",
    "SpeedAnalyzer": ".speed_analyzer",
    "SpeedProfileRegistry": ".speed_analyzer",
}


def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        import importlib

        mod = importlib.import_module(_LAZY_EXPORTS[name], __name__)
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    "AdvanceWarningEvent",
    "AdvisoryCertificationStatus",
    "CompatibilityStatus",
    "CurveHazard",
    "GeoPoint",
    "HazardType",
    "LegalLimitStatus",
    "PassportSpeedRepository",
    "ReferenceSpeedType",
    "RoadGeometryProfile",
    "RouteSimulationResult",
    "RouteSimulationWaypointResult",
    "RouteWarningEngine",
    "SegmentEvaluationResult",
    "SegmentSpeedProfile",
    "SpeedAnalyzer",
    "SpeedComparisonResult",
    "SpeedGeometryMismatch",
    "SpeedProfileRegistry",
    "SpeedProfileZone",
    "TelemetryPoint",
    "TravelDirection",
    "UpcomingHazardDistance",
    "WarningConfig",
    "WarningSeverity",
    "WarningStage",
    "WarningType",
    "WeatherCondition",
    "simulate_route",
]
