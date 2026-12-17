"""Module 3: SafeWay Twin Pothole Detection & Visibility Intelligence package."""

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
}


def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        import importlib

        mod = importlib.import_module(_LAZY_EXPORTS[name], __name__)
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "BoundingBoxDetection",
    "FEATURE_COLUMNS",
    "ImageQualityFeatures",
    "InterpretableVisibilityScore",
    "LatencyBenchmarkResult",
    "LightingCondition",
    "PotholeDetectionResult",
    "PotholeDetectorService",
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
