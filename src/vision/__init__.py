"""Module 3: Blackspot Zero Pothole Detection & Visibility Intelligence package."""

from .image_quality import (
    FEATURE_COLUMNS,
    ImageQualityFeatures,
    InterpretableVisibilityScore,
    compute_interpretable_low_visibility_score,
    extract_image_quality_features,
)
from .pothole_detector import (
    BoundingBoxDetection,
    LatencyBenchmarkResult,
    PotholeDetectionResult,
    PotholeDetectorService,
)
from .visibility_analyzer import (
    VisibilityAnalysisResult,
    VisibilityAnalyzerService,
    VisibilityMetrics,
)
from .visibility_classifier import (
    LightingCondition,
    VerifiedSourceLabel,
    WeatherClass,
    resolve_verified_source_labels,
)

_LAZY_EXPORTS = {
    "SegmentVisibilitySpeedIntegrationResult": ".inference",
    "VisibilityAssessmentResult": ".inference",
    "VisibilityInferenceService": ".inference",
    "map_to_speed_weather_condition": ".inference",
    "NighttimeHazardBox": ".nighttime_hazard_detector",
    "NighttimeHazardDetectionResult": ".nighttime_hazard_detector",
    "NighttimeHazardDetectorService": ".nighttime_hazard_detector",
    "NighttimeImageCondition": ".nighttime_hazard_detector",
    "NighttimeModelProvenance": ".nighttime_hazard_detector",
    "ProcessingLatencyBreakdown": ".nighttime_hazard_detector",
    "DayNightClassifierService": ".day_night_classifier",
}


def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        import importlib

        mod = importlib.import_module(_LAZY_EXPORTS[name], __name__)
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "BoundingBoxDetection",
    "DayNightClassifierService",
    "FEATURE_COLUMNS",
    "ImageQualityFeatures",
    "InterpretableVisibilityScore",
    "LatencyBenchmarkResult",
    "LightingCondition",
    "NighttimeHazardBox",
    "NighttimeHazardDetectionResult",
    "NighttimeHazardDetectorService",
    "NighttimeImageCondition",
    "NighttimeModelProvenance",
    "PotholeDetectionResult",
    "PotholeDetectorService",
    "ProcessingLatencyBreakdown",
    "SegmentVisibilitySpeedIntegrationResult",
    "VerifiedSourceLabel",
    "VisibilityAnalysisResult",
    "VisibilityAnalyzerService",
    "VisibilityAssessmentResult",
    "VisibilityInferenceService",
    "VisibilityMetrics",
    "WeatherClass",
    "compute_interpretable_low_visibility_score",
    "extract_image_quality_features",
    "map_to_speed_weather_condition",
    "resolve_verified_source_labels",
]
