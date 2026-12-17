"""OpenCV-based road visibility intelligence service aligned with IndiaScene365 features."""

from __future__ import annotations

from typing import Union

import cv2
import numpy as np
from pydantic import BaseModel, Field


class VisibilityMetrics(BaseModel):
    """Quantitative OpenCV visibility metrics extracted from a road image."""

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
    std_saturation: float = Field(..., ge=0.0)
    blue_red_ratio: float = Field(..., ge=0.0)
    gray_world_deviation: float = Field(..., ge=0.0, le=1.0)
    brightness: float = Field(..., ge=0.0, le=1.0, description="Normalized mean luminance [0, 1].")
    contrast: float = Field(..., ge=0.0, le=1.0, description="Michelson contrast alias [0, 1].")


class VisibilityAnalysisResult(BaseModel):
    """Structured visibility classification and low-visibility risk score."""

    weather_class: str = Field(description="Classified condition: day_clear, night, foggy, or rainy.")
    low_visibility_index: float = Field(..., ge=0.0, le=1.0)
    visibility_metrics: VisibilityMetrics
    assessment_notes: list[str] = Field(default_factory=list)


def _decode_bgr(image_input: Union[bytes, np.ndarray]) -> np.ndarray:
    if isinstance(image_input, np.ndarray):
        if image_input.ndim != 3 or image_input.shape[2] not in (3, 4):
            raise ValueError(f"Expected HxWx3/4 image array, got shape {image_input.shape}.")
        return image_input[:, :, :3].copy()
    if isinstance(image_input, (bytes, bytearray)):
        arr = np.frombuffer(bytes(image_input), dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if bgr is None:
            raise ValueError("Unable to decode uploaded image bytes.")
        return bgr
    raise TypeError(f"Unsupported image input type: {type(image_input).__name__}")


def classify_visibility_condition(metrics: VisibilityMetrics, low_vis_index: float) -> tuple[str, list[str]]:
    """Classify day/night/fog/rain visibility state from OpenCV features."""
    notes: list[str] = []
    if metrics.mean_luminance < 65.0:
        notes.append(f"Low luminance ({metrics.mean_luminance:.1f}/255) indicates nighttime or severe underexposure.")
        if metrics.dark_channel_mean >= 0.35 or metrics.michelson_contrast < 0.45:
            notes.append("Low contrast combined with dark scene elevates nighttime visibility hazard.")
        return "night", notes

    if metrics.dark_channel_mean >= 0.42 and metrics.michelson_contrast < 0.65:
        notes.append(
            f"Elevated dark-channel haze ({metrics.dark_channel_mean:.2f}) and reduced contrast ({metrics.michelson_contrast:.2f})."
        )
        return "foggy", notes

    if low_vis_index >= 0.45 or (metrics.laplacian_var < 120.0 and metrics.mean_saturation < 0.25):
        notes.append(
            f"Reduced edge sharpness/saturation (low_visibility_index={low_vis_index:.2f}) consistent with wet/rainy glare or mist."
        )
        return "rainy", notes

    notes.append("Adequate daytime luminance and contrast observed.")
    return "day_clear", notes


class VisibilityAnalyzerService:
    """Stateless OpenCV visibility assessment service (framework-agnostic)."""

    def analyze_image(self, image_input: Union[bytes, np.ndarray]) -> VisibilityAnalysisResult:
        """Compute IndiaScene365-aligned OpenCV visibility metrics and condition label."""
        bgr = _decode_bgr(image_input)
        orig_h, orig_w = bgr.shape[:2]
        resized = cv2.resize(bgr, (640, 360), interpolation=cv2.INTER_AREA)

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
        sobel_edge_density = float(np.mean(grad_mag > 30.0))

        min_rgb = np.min(resized.astype(np.float32) / 255.0, axis=2)
        kernel = np.ones((15, 15), np.uint8)
        dark_channel = cv2.erode(min_rgb, kernel)
        dark_channel_mean = float(np.clip(np.mean(dark_channel), 0.0, 1.0))
        dark_channel_p90 = float(np.clip(np.percentile(dark_channel, 90), 0.0, 1.0))

        hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
        s_chan = hsv[:, :, 1].astype(np.float32) / 255.0
        mean_sat = float(np.clip(np.mean(s_chan), 0.0, 1.0))
        std_sat = float(np.std(s_chan))

        b_mean, g_mean, r_mean = [float(np.mean(resized[:, :, c])) for c in range(3)]
        blue_red_ratio = float(b_mean / (r_mean + 1e-6))
        rgb_avg = (b_mean + g_mean + r_mean) / 3.0
        gray_world_dev = float(
            np.clip(
                (abs(b_mean - rgb_avg) + abs(g_mean - rgb_avg) + abs(r_mean - rgb_avg)) / (3.0 * 255.0),
                0.0,
                1.0,
            )
        )

        # Incorporate low-light darkness penalty alongside haze/contrast index
        darkness_penalty = max(0.0, (70.0 - mean_lum) / 70.0) * 0.45
        raw_lvi = (
            0.40 * dark_channel_mean
            + 0.35 * (1.0 - michelson_contrast)
            + 0.25 * (1.0 - min(1.0, mean_sat * 2.0))
            + darkness_penalty
        )
        low_vis_index = round(float(np.clip(raw_lvi, 0.0, 1.0)), 4)

        metrics = VisibilityMetrics(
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
            brightness=round(float(np.clip(mean_lum / 255.0, 0.0, 1.0)), 4),
            contrast=round(michelson_contrast, 4),
        )
        weather_class, notes = classify_visibility_condition(metrics, low_vis_index)
        return VisibilityAnalysisResult(
            weather_class=weather_class,
            low_visibility_index=low_vis_index,
            visibility_metrics=metrics,
            assessment_notes=notes,
        )
