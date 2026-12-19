"""Pydantic request schema for centralized Risk Intelligence Engine endpoints."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from src.risk_engine.risk_models import (
    LightingClassificationInput,
    SpeedObservationInput,
    VerifiedWeatherInput,
)
from src.vision.pothole_detector import PotholeDetectionResult


class RiskAssessRequest(BaseModel):
    """JSON payload for POST /api/risk/assess."""

    segment_id: str = Field(..., min_length=1, description="Original ER_ID or DRRP_ROAD_ code.")
    speed_observation: Optional[SpeedObservationInput] = None
    verified_weather: Optional[VerifiedWeatherInput] = None
    lighting_input: Optional[LightingClassificationInput] = None
    pothole_detection_result: Optional[PotholeDetectionResult] = None
    faded_sign_detected: Optional[bool] = None
    edge_erosion_detected: Optional[bool] = None
    include_field_hazards: bool = True
    budget_inr: Optional[float] = Field(default=None, ge=0.0)
