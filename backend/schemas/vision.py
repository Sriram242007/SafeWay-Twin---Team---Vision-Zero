"""Pydantic schemas for vision & visibility analysis (POST /api/vision/analyze)."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from src.vision.nighttime_hazard_detector import (
    NighttimeHazardBox,
    NighttimeImageCondition,
    NighttimeModelProvenance,
    ProcessingLatencyBreakdown,
)
from src.vision.pothole_detector import BoundingBoxDetection
from src.vision.visibility_analyzer import VisibilityMetrics


class VisionModelInfo(BaseModel):
    """Loaded pothole detector model metadata."""

    name: str
    version: str
    format: str


class VisionAnalyzeResponse(BaseModel):
    """Combined pothole detection and OpenCV visibility intelligence response."""

    model: VisionModelInfo
    pothole_count: int = Field(..., ge=0)
    hazards: list[BoundingBoxDetection] = Field(default_factory=list)
    weather_class: str
    low_visibility_index: float = Field(..., ge=0.0, le=1.0)
    visibility_metrics: VisibilityMetrics
    inference_latency_ms: float = Field(..., ge=0.0)
    er_id: Optional[int] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    assessment_notes: list[str] = Field(default_factory=list)


class NighttimeHazardAnalyzeResponse(BaseModel):
    """Nighttime road-user & hazard detection response for Driver and Authority endpoints."""

    detected_classes: list[str] = Field(default_factory=list)
    class_counts: dict[str, int] = Field(default_factory=dict)
    detection_count: int = Field(..., ge=0)
    detections: list[NighttimeHazardBox] = Field(default_factory=list)
    image_condition: NighttimeImageCondition
    processing_time_ms: ProcessingLatencyBreakdown
    model_provenance: NighttimeModelProvenance
    image_width: int = Field(..., gt=0)
    image_height: int = Field(..., gt=0)
    conf_threshold: float
    er_id: Optional[int] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    driver_alert_summary: str
