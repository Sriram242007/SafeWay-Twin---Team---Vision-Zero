"""Common Pydantic schemas for health checks and standard error envelopes."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Standardized error detail body."""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorEnvelope(BaseModel):
    """Top-level error envelope returned for 4xx/5xx responses."""

    error: ErrorDetail


class HealthResponse(BaseModel):
    """Service readiness, dataset count, and storage/model status."""

    status: str = "ok"
    service: str
    version: str
    passports_loaded: int = Field(..., ge=0)
    storage_backend: str
    pothole_model_loaded: bool
    nighttime_detector_loaded: bool = False
    visibility_engine_ready: bool = True
    weather_model_loaded: bool = False
    day_night_model_loaded: bool = False
