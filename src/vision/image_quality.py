"""OpenCV image-quality feature extraction and interpretable low-visibility scoring.

IMPORTANT: Image brightness/luminance and contrast metrics are uncertified
image-quality proxies and MUST NOT be treated as certified measurements of
actual physical road visibility or meteorological sight distance.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional, Union

import cv2
import numpy as np
from pydantic import BaseModel, Field

FEATURE_COLUMNS: list[str] = [
    "mean_luminance",
    "std_luminance",
    "p5_luminance",
    "p95_luminance",
    "michelson_contrast",
    "rms_contrast",
    "laplacian_var",
    "sobel_edge_density",
    "dark_channel_mean",
    "dark_channel_p90",
    "mean_saturation",
    "std_saturation",
    "blue_red_ratio",
    "gray_world_deviation",
    "low_visibility_index",
]


class ImageQualityFeatures(BaseModel):
    """OpenCV image-quality metrics aligned with IndiaScene365 visibility features."""

    orig_width: int = Field(..., gt=0)
    orig_height: int = Field(..., gt=0)
    mean_luminance: float = Field(..., ge=0.0, le=255.0)
    std_luminance: float = Field(..., ge=0.0)
    p5_luminance: float = Field(..., ge=0.0, le=255.0)
    p95_luminance: float = Field(..., ge=0.0, le=255.0)
    michelson_contrast: float = Field(..., ge=0.0, le=1.0)
    rms_contrast: float = Field(..., ge=0.0, le=1.0)
    laplacian_var: float = Field(..., ge=0.0)
    sobel_edge_density: float = Field(..., ge=0.0, le=1.0)
    dark_channel_mean: float = Field(..., ge=0.0, le=1.0)
    dark_channel_p90: float = Field(..., ge=0.0, le=1.0)
    mean_saturation: float = Field(..., ge=0.0, le=1.0)
    std_saturation: float = Field(..., ge=0.0, le=1.0)
    blue_red_ratio: float = Field(..., ge=0.0)
    gray_world_deviation: float = Field(..., ge=0.0)
    low_visibility_index: float = Field(..., ge=0.0, le=1.0)
    is_brightness_certified_visibility: Literal[False] = False

    def to_feature_vector(self) -> list[float]:
        """Return ordered feature vector matching FEATURE_COLUMNS."""
        return [float(getattr(self, col)) for col in FEATURE_COLUMNS]


class InterpretableVisibilityScore(BaseModel):
    """Transparent, decomposed low-visibility score with explicit uncertified disclaimer."""

    score: float = Field(..., ge=0.0, le=1.0)
    tier: Literal["good", "moderate", "poor", "severe"]
    haze_dark_channel_contrib: float = Field(..., ge=0.0, le=1.0)
    low_contrast_contrib: float = Field(..., ge=0.0, le=1.0)
    low_saturation_contrib: float = Field(..., ge=0.0, le=1.0)
    blur_degradation_contrib: float = Field(..., ge=0.0, le=1.0)
    weather_prior_contrib: float = Field(..., ge=0.0, le=1.0)
    lighting_penalty_contrib: float = Field(..., ge=0.0, le=1.0)
    reasons: list[str] = Field(..., min_length=1)
    is_certified_visibility_measurement: Literal[False] = False
    certification_disclaimer: str = (
        "OpenCV luminance, contrast, blur, and dark-channel metrics are uncertified image-quality "
        "proxies and are NOT a certified measure of actual road visibility."
    )


class NighttimeScreeningAssessment(BaseModel):
    """Non-certified OpenCV nighttime / low-light screening output (separate from weather)."""

    screening_status: Literal["likely_nighttime_or_low_light", "borderline_low_light", "likely_daytime"]
    nighttime_risk_score: float = Field(..., ge=0.0, le=1.0)
    mean_luminance: float = Field(..., ge=0.0, le=255.0)
    p95_luminance: float = Field(..., ge=0.0, le=255.0)
    michelson_contrast: float = Field(..., ge=0.0, le=1.0)
    rms_contrast: float = Field(..., ge=0.0, le=1.0)
    laplacian_var: float = Field(..., ge=0.0)
    sobel_edge_density: float = Field(..., ge=0.0, le=1.0)
    dark_channel_mean: float = Field(..., ge=0.0, le=1.0)
    low_visibility_index: float = Field(..., ge=0.0, le=1.0)
    screening_notes: list[str] = Field(..., min_length=1)
    is_verified_night_label: Literal[False] = False
    is_certified_visibility_measurement: Literal[False] = False
    disclaimer: str = (
        "Heuristic OpenCV low-light screening only; NOT a verified nighttime label "
        "and NOT a certified measurement of physical road visibility."
    )


def decode_bgr_image(image_input: Union[str, Path, bytes, np.ndarray]) -> tuple[np.ndarray, str]:
    """Decode BGR image from file path, raw bytes, or numpy ndarray."""
    if isinstance(image_input, np.ndarray):
        if image_input.ndim != 3 or image_input.shape[2] not in (3, 4):
            raise ValueError(f"Expected HxWx3/4 image array, got shape {image_input.shape}.")
        return image_input[:, :, :3].copy(), "<ndarray>"
    if isinstance(image_input, bytes):
        arr = np.frombuffer(image_input, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if bgr is None:
            raise ValueError("Failed to decode image bytes.")
        return bgr, "<bytes>"
    path = Path(image_input)
    if not path.exists():
        raise FileNotFoundError(f"Image file not found: {path}")
    bgr = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError(f"OpenCV failed to read image: {path}")
    return bgr, str(path)


def extract_image_quality_features(
    image_input: Union[str, Path, bytes, np.ndarray],
) -> ImageQualityFeatures:
    """Compute OpenCV luminance, contrast, blur, edge density, haze (dark channel), and color cast."""
    img, _ = decode_bgr_image(image_input)
    orig_h, orig_w = img.shape[:2]
    resized = cv2.resize(img, (640, 360), interpolation=cv2.INTER_AREA)

    ycrcb = cv2.cvtColor(resized, cv2.COLOR_BGR2YCrCb)
    y_chan = ycrcb[:, :, 0].astype(np.float32)
    mean_lum = float(np.mean(y_chan))
    std_lum = float(np.std(y_chan))
    p5_lum = float(np.percentile(y_chan, 5))
    p95_lum = float(np.percentile(y_chan, 95))
    michelson_contrast = float(np.clip((p95_lum - p5_lum) / (p95_lum + p5_lum + 1e-6), 0.0, 1.0))
    rms_contrast = float(np.clip(std_lum / 255.0, 0.0, 1.0))

    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    laplacian_var = float(max(0.0, cv2.Laplacian(gray, cv2.CV_64F).var()))

    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad_mag = np.sqrt(gx * gx + gy * gy)
    sobel_edge_density = float(np.clip(np.mean(grad_mag > 30.0), 0.0, 1.0))

    min_rgb = np.min(resized.astype(np.float32) / 255.0, axis=2)
    kernel = np.ones((15, 15), np.uint8)
    dark_channel = cv2.erode(min_rgb, kernel)
    dark_channel_mean = float(np.clip(np.mean(dark_channel), 0.0, 1.0))
    dark_channel_p90 = float(np.clip(np.percentile(dark_channel, 90), 0.0, 1.0))

    hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
    s_chan = hsv[:, :, 1].astype(np.float32) / 255.0
    mean_sat = float(np.clip(np.mean(s_chan), 0.0, 1.0))
    std_sat = float(np.clip(np.std(s_chan), 0.0, 1.0))

    b_mean, g_mean, r_mean = [float(np.mean(resized[:, :, c])) for c in range(3)]
    blue_red_ratio = float(b_mean / (r_mean + 1e-6))
    rgb_avg = (b_mean + g_mean + r_mean) / 3.0
    gray_world_dev = float(
        (abs(b_mean - rgb_avg) + abs(g_mean - rgb_avg) + abs(r_mean - rgb_avg)) / (3.0 * 255.0)
    )

    low_vis_index = float(
        np.clip(
            0.40 * dark_channel_mean
            + 0.35 * (1.0 - michelson_contrast)
            + 0.25 * (1.0 - min(1.0, mean_sat * 2.0)),
            0.0,
            1.0,
        )
    )

    return ImageQualityFeatures(
        orig_width=int(orig_w),
        orig_height=int(orig_h),
        mean_luminance=round(mean_lum, 3),
        std_luminance=round(std_lum, 3),
        p5_luminance=round(p5_lum, 3),
        p95_luminance=round(p95_lum, 3),
        michelson_contrast=round(michelson_contrast, 4),
        rms_contrast=round(rms_contrast, 4),
        laplacian_var=round(laplacian_var, 3),
        sobel_edge_density=round(sobel_edge_density, 4),
        dark_channel_mean=round(dark_channel_mean, 4),
        dark_channel_p90=round(dark_channel_p90, 4),
        mean_saturation=round(mean_sat, 4),
        std_saturation=round(std_sat, 4),
        blue_red_ratio=round(blue_red_ratio, 4),
        gray_world_deviation=round(gray_world_dev, 4),
        low_visibility_index=round(low_vis_index, 4),
    )


def compute_interpretable_low_visibility_score(
    features: ImageQualityFeatures,
    weather_class: Optional[str] = None,
    weather_confidence: float = 0.0,
    lighting: Optional[str] = None,
) -> InterpretableVisibilityScore:
    """Compute an interpretable, decomposed low-visibility score in [0, 1]."""
    haze_contrib = 0.28 * float(np.clip(features.dark_channel_mean, 0.0, 1.0))
    contrast_contrib = 0.25 * float(np.clip(1.0 - features.michelson_contrast, 0.0, 1.0))
    saturation_contrib = 0.12 * float(np.clip(1.0 - min(1.0, features.mean_saturation * 2.0), 0.0, 1.0))
    # Low Laplacian variance (< 400) indicates blur / raindrop smear / fog washout
    blur_norm = float(np.clip(1.0 - min(1.0, features.laplacian_var / 600.0), 0.0, 1.0))
    blur_contrib = 0.15 * blur_norm

    weather_weight = {"foggy": 0.15, "rainy": 0.10, "clear": 0.0}.get(str(weather_class), 0.0)
    weather_contrib = weather_weight * float(np.clip(weather_confidence, 0.0, 1.0))

    lighting_contrib = 0.15 if lighting == "night" else 0.0

    total_score = float(
        np.clip(
            haze_contrib + contrast_contrib + saturation_contrib + blur_contrib + weather_contrib + lighting_contrib,
            0.0,
            1.0,
        )
    )

    if total_score >= 0.65:
        tier: Literal["good", "moderate", "poor", "severe"] = "severe"
    elif total_score >= 0.45:
        tier = "poor"
    elif total_score >= 0.25:
        tier = "moderate"
    else:
        tier = "good"

    reasons: list[str] = []
    if features.dark_channel_mean >= 0.25:
        reasons.append(f"Elevated dark-channel haze proxy ({features.dark_channel_mean:.3f}).")
    if features.michelson_contrast <= 0.60:
        reasons.append(f"Reduced Michelson contrast ({features.michelson_contrast:.3f}).")
    if features.laplacian_var < 400.0:
        reasons.append(f"Low sharpness / high blur (Laplacian variance={features.laplacian_var:.1f}).")
    if weather_class in ("foggy", "rainy"):
        reasons.append(f"Adverse weather class '{weather_class}' (confidence={weather_confidence:.2f}).")
    if lighting == "night":
        reasons.append("Nighttime lighting condition increases visibility risk.")
    if not reasons:
        reasons.append(
            f"Image-quality proxies are nominal (contrast={features.michelson_contrast:.3f}, "
            f"sharpness={features.laplacian_var:.1f}); note that image metrics are not certified visibility."
        )

    return InterpretableVisibilityScore(
        score=round(total_score, 4),
        tier=tier,
        haze_dark_channel_contrib=round(haze_contrib, 4),
        low_contrast_contrib=round(contrast_contrib, 4),
        low_saturation_contrib=round(saturation_contrib, 4),
        blur_degradation_contrib=round(blur_contrib, 4),
        weather_prior_contrib=round(weather_contrib, 4),
        lighting_penalty_contrib=round(lighting_contrib, 4),
        reasons=reasons,
    )


def compute_nighttime_screening_assessment(
    features: ImageQualityFeatures,
) -> NighttimeScreeningAssessment:
    """Screen for nighttime / severe low-light conditions using OpenCV brightness, contrast, and sharpness."""
    notes: list[str] = []
    if features.mean_luminance < 60.0 and features.p95_luminance < 160.0:
        status: Literal["likely_nighttime_or_low_light", "borderline_low_light", "likely_daytime"] = (
            "likely_nighttime_or_low_light"
        )
        notes.append(
            f"Low mean luminance ({features.mean_luminance:.1f}/255) and bounded peak luminance "
            f"(p95={features.p95_luminance:.1f}) indicate nighttime or severe low-light conditions."
        )
    elif features.mean_luminance < 80.0:
        status = "borderline_low_light"
        notes.append(
            f"Moderate-low luminance ({features.mean_luminance:.1f}/255, p95={features.p95_luminance:.1f}) "
            "indicates dusk, heavy shadow, or headlight-glare low-light conditions."
        )
    else:
        status = "likely_daytime"
        notes.append(
            f"Mean luminance ({features.mean_luminance:.1f}/255) is consistent with daytime illumination."
        )

    if features.rms_contrast < 0.18:
        notes.append(f"Low RMS contrast ({features.rms_contrast:.3f}) reduces road-surface separability.")
    if features.laplacian_var < 300.0:
        notes.append(f"Reduced sharpness (Laplacian var={features.laplacian_var:.1f}) degrades hazard edges.")

    lum_term = float(np.clip((80.0 - features.mean_luminance) / 80.0, 0.0, 1.0))
    rms_term = float(np.clip((0.22 - features.rms_contrast) / 0.22, 0.0, 1.0))
    blur_term = float(np.clip((350.0 - features.laplacian_var) / 350.0, 0.0, 1.0))
    risk_score = float(np.clip(0.60 * lum_term + 0.25 * rms_term + 0.15 * blur_term, 0.0, 1.0))

    return NighttimeScreeningAssessment(
        screening_status=status,
        nighttime_risk_score=round(risk_score, 4),
        mean_luminance=features.mean_luminance,
        p95_luminance=features.p95_luminance,
        michelson_contrast=features.michelson_contrast,
        rms_contrast=features.rms_contrast,
        laplacian_var=features.laplacian_var,
        sobel_edge_density=features.sobel_edge_density,
        dark_channel_mean=features.dark_channel_mean,
        low_visibility_index=features.low_visibility_index,
        screening_notes=notes,
    )
