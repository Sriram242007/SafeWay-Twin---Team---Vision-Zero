"""Module 3: SafeWay Twin Pothole Detection & Visibility Intelligence package."""

from .image_quality import (
    FEATURE_COLUMNS,
    ImageQualityFeatures,
    InterpretableVisibilityScore,
    compute_interpretable_low_visibility_score,
    extract_image_quality_features,
)
from .inference import (
    SegmentVisibilitySpeedIntegrationResult,
    VisibilityAssessmentResult,
    VisibilityInferenceService,
    map_to_speed_weather_condition,
)
from .pothole_detector import (
    BoundingBoxDetection,
    LatencyBenchmarkResult,
    PotholeDetectionResult,
    PotholeDetectorService,
)
from .visibility_classifier import (
    LightingCondition,
    VerifiedSourceLabel,
    WeatherClass,
    resolve_verified_source_labels,
)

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
    "VisibilityAssessmentResult",
    "VisibilityInferenceService",
    "WeatherClass",
    "compute_interpretable_low_visibility_score",
    "extract_image_quality_features",
    "map_to_speed_weather_condition",
    "resolve_verified_source_labels",
]
