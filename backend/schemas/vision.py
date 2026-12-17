"""Pydantic schemas for vision & visibility analysis (POST /api/vision/analyze)."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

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
