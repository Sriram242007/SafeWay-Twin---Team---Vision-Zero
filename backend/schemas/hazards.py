"""Pydantic schemas for hazard reporting endpoints (POST /api/hazards)."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class HazardReportRequest(BaseModel):
    """Incoming hazard or near-miss field report."""

    hazard_type: str = Field(..., min_length=1, max_length=64)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    er_id: Optional[int] = Field(default=None, gt=0)
    description: Optional[str] = Field(default=None, max_length=1000)
    source: str = Field(default="driver_app", min_length=1, max_length=64)
    reported_at: Optional[str] = Field(default=None, max_length=64)


class HazardReportResponse(BaseModel):
    """Stored hazard report response."""

    report_id: str
    er_id: Optional[int] = None
    hazard_type: str
    lat: float
    lon: float
    description: Optional[str] = None
    source: str
    reported_at: str
    created_at: str
    status: str = "recorded"
