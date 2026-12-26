"""CPU visibility inference service and road-segment integration for Blackspot Zero."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Literal, Optional, Union

import joblib
import numpy as np
from pydantic import BaseModel, Field

from src.speed import (
    RouteWarningEngine,
    SegmentEvaluationResult,
    SpeedAnalyzer,
    TelemetryPoint,
    WeatherCondition as SpeedWeatherCondition,
)

from .image_quality import (
    ImageQualityFeatures,
    InterpretableVisibilityScore,
    NighttimeScreeningAssessment,
    compute_interpretable_low_visibility_score,
    compute_nighttime_screening_assessment,
    extract_image_quality_features,
)
from .visibility_classifier import (
    DEFAULT_MODEL_PATH,
    LightingCondition,
    WeatherClass,
    resolve_verified_source_labels,
)


class VisibilityAssessmentResult(BaseModel):
    """Structured CPU visibility assessment separating lighting from weather."""

    image_source: str
    lighting: LightingCondition
    is_lighting_verified: bool
    lighting_provenance: str
    weather_class: WeatherClass
    weather_confidence: float = Field(..., ge=0.0, le=1.0)
    weather_probabilities: dict[str, float]
    speed_weather_condition: SpeedWeatherCondition
    image_quality: ImageQualityFeatures
    visibility_score: InterpretableVisibilityScore
    nighttime_screening: NighttimeScreeningAssessment
    is_brightness_certified_visibility: Literal[False] = False
    inference_latency_ms: float = Field(..., ge=0.0)
    device: str = "cpu"
    api_assess_payload: dict[str, Any] = Field(default_factory=dict)


class SegmentVisibilitySpeedIntegrationResult(BaseModel):
    """Integrated output combining vision visibility assessment with Module 2 road segment evaluation."""

    er_id: int
    road_name: str
    visibility_assessment: VisibilityAssessmentResult
    speed_evaluation: SegmentEvaluationResult


def map_to_speed_weather_condition(
    lighting: LightingCondition,
    weather: WeatherClass,
) -> SpeedWeatherCondition:
    """Map separated lighting + weather into Module 2 SpeedAnalyzer WeatherCondition."""
    if lighting == LightingCondition.NIGHT:
        if weather == WeatherClass.RAINY:
            return SpeedWeatherCondition.NIGHT_RAINY
        if weather == WeatherClass.FOGGY:
            return SpeedWeatherCondition.NIGHT_FOGGY
        return SpeedWeatherCondition.NIGHT

    if weather == WeatherClass.RAINY:
        return SpeedWeatherCondition.RAINY
    if weather == WeatherClass.FOGGY:
        return SpeedWeatherCondition.FOGGY
    return SpeedWeatherCondition.DAY_CLEAR


class VisibilityInferenceService:
    """CPU-only visibility & weather inference service with road-segment integration."""

    def __init__(self, model_path: Union[str, Path] = DEFAULT_MODEL_PATH) -> None:
        self.model_path = Path(model_path)
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Visibility classifier artifact not found at {self.model_path}. "
                "Run src/vision/visibility_classifier.py first."
            )
        bundle = joblib.load(self.model_path)
        self.pipeline = bundle["pipeline"]
        self.model_name: str = str(bundle["model_name"])
        self.feature_columns: list[str] = list(bundle["feature_columns"])
        self.classes: list[str] = list(bundle["classes"])

    def assess_image(
        self,
        image_input: Union[str, Path, bytes, np.ndarray],
        verified_dataset: Optional[str] = None,
        verified_source_id: Optional[str] = None,
    ) -> VisibilityAssessmentResult:
        """Run CPU OpenCV feature extraction, weather classification, and interpretable scoring."""
        t0 = time.perf_counter()
        features = extract_image_quality_features(image_input)
        vec = np.asarray([features.to_feature_vector()], dtype=np.float32)

        probs_arr = self.pipeline.predict_proba(vec)[0]
        probs = {cls: round(float(p), 4) for cls, p in zip(self.classes, probs_arr)}
        best_idx = int(np.argmax(probs_arr))
        pred_weather = WeatherClass(self.classes[best_idx])
        pred_conf = float(probs_arr[best_idx])

        # Lighting is strictly resolved from verified source labels (never fabricated)
        if verified_dataset and verified_source_id:
            src_lbl = resolve_verified_source_labels(verified_dataset, verified_source_id)
            lighting = src_lbl.lighting
            is_lighting_verified = src_lbl.is_lighting_verified
            lighting_prov = (
                f"Verified from {src_lbl.dataset_name} source label '{src_lbl.source_reference}'."
                if is_lighting_verified
                else f"No verified lighting label in {verified_dataset}; set to 'unknown'."
            )
        else:
            lighting = LightingCondition.UNKNOWN
            is_lighting_verified = False
            lighting_prov = (
                "No verified lighting source label provided; lighting kept 'unknown' "
                "(image brightness is not treated as a certified lighting or visibility measure)."
            )

        vis_score = compute_interpretable_low_visibility_score(
            features=features,
            weather_class=pred_weather.value,
            weather_confidence=pred_conf,
            lighting=lighting.value,
        )
        night_screen = compute_nighttime_screening_assessment(features)
        speed_weather = map_to_speed_weather_condition(lighting, pred_weather)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        source_str = str(image_input) if isinstance(image_input, (str, Path)) else "<memory>"
        api_weather = "day_clear" if pred_weather == WeatherClass.CLEAR else pred_weather.value
        api_payload = {
            "weather_class": api_weather,
            "low_visibility_index": vis_score.score,
            "visibility_metrics": {
                "mean_luminance": features.mean_luminance,
                "michelson_contrast": features.michelson_contrast,
                "laplacian_var": features.laplacian_var,
                "dark_channel_mean": features.dark_channel_mean,
            },
            "lighting": lighting.value,
            "is_lighting_verified": is_lighting_verified,
            "is_brightness_certified_visibility": False,
        }

        return VisibilityAssessmentResult(
            image_source=source_str,
            lighting=lighting,
            is_lighting_verified=is_lighting_verified,
            lighting_provenance=lighting_prov,
            weather_class=pred_weather,
            weather_confidence=round(pred_conf, 4),
            weather_probabilities=probs,
            speed_weather_condition=speed_weather,
            image_quality=features,
            visibility_score=vis_score,
            nighttime_screening=night_screen,
            inference_latency_ms=round(latency_ms, 2),
            device="cpu",
            api_assess_payload=api_payload,
        )

    def assess_and_evaluate_segment(
        self,
        image_input: Union[str, Path, bytes, np.ndarray],
        lat: float,
        lon: float,
        observed_speed_kmph: float,
        er_id: Optional[int] = None,
        speed_analyzer: Optional[SpeedAnalyzer] = None,
        warning_engine: Optional[RouteWarningEngine] = None,
        verified_dataset: Optional[str] = None,
        verified_source_id: Optional[str] = None,
    ) -> SegmentVisibilitySpeedIntegrationResult:
        """Integrate visibility assessment with Module 2 Speed-Geometry road segment evaluation."""
        vis = self.assess_image(
            image_input=image_input,
            verified_dataset=verified_dataset,
            verified_source_id=verified_source_id,
        )
        engine = warning_engine or RouteWarningEngine(analyzer=speed_analyzer or SpeedAnalyzer())
        telemetry = TelemetryPoint(
            lat=lat,
            lon=lon,
            observed_speed_kmph=observed_speed_kmph,
            er_id=er_id,
            weather_condition=vis.speed_weather_condition,
        )
        speed_eval = engine.evaluate_point(telemetry)
        return SegmentVisibilitySpeedIntegrationResult(
            er_id=speed_eval.matched_er_id,
            road_name=speed_eval.road_name,
            visibility_assessment=vis,
            speed_evaluation=speed_eval,
        )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run CPU visibility inference on a road image.")
    parser.add_argument("--image", required=True, help="Path to road image.")
    parser.add_argument("--dataset", default=None, help="Optional verified dataset name (e.g., indiascene365).")
    parser.add_argument("--source-id", default=None, help="Optional verified source folder/id.")
    args = parser.parse_args()

    svc = VisibilityInferenceService()
    res = svc.assess_image(args.image, verified_dataset=args.dataset, verified_source_id=args.source_id)
    print(json.dumps(res.model_dump(mode="json"), indent=2))
