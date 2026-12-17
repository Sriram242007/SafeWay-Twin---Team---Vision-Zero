"""Module 3: SafeWay Twin Pothole Detection & Vision package."""

from .pothole_detector import (
    BoundingBoxDetection,
    LatencyBenchmarkResult,
    PotholeDetectionResult,
    PotholeDetectorService,
)

__all__ = [
    "BoundingBoxDetection",
    "LatencyBenchmarkResult",
    "PotholeDetectionResult",
    "PotholeDetectorService",
]
