"""Nighttime Hazard Detection System for SafeWay Twin (CPU inference).

Uses pretrained COCO YOLOv8n (``yolov8n.pt``) for road-user, traffic-control, and
animal/obstacle detection under nighttime conditions, combined with OpenCV
image-quality visibility screening from ``src/vision/image_quality.py``.

PROVENANCE & HONESTY:
- This module NEVER overwrites or replaces ``models/pothole/pothole_detector.*``.
- Because official ACDC ``gt_detection`` COCO instance bounding-box JSONs are not
  present in this environment, the pretrained COCO YOLOv8n detector is explicitly
  tagged ``trained_on_acdc=False`` and must NOT be represented as fine-tuned on ACDC.
- OpenCV brightness/luminance metrics are uncertified image-quality proxies and
  never overwrite verified source lighting metadata.
"""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path
from typing import Literal, Optional, Union

import cv2
import numpy as np
from pydantic import BaseModel, Field

from .image_quality import (
    ImageQualityFeatures,
    InterpretableVisibilityScore,
    compute_interpretable_low_visibility_score,
    decode_bgr_image,
    extract_image_quality_features,
)
from .pothole_detector import PotholeDetectorService

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PRETRAINED_YOLO_PATH = PROJECT_ROOT / "yolov8n.pt"
DEFAULT_POTHOLE_ONNX_PATH = PROJECT_ROOT / "models" / "pothole" / "pothole_detector.onnx"
DEFAULT_POTHOLE_PT_PATH = PROJECT_ROOT / "models" / "pothole" / "pothole_detector.pt"

# COCO class IDs relevant to nighttime road-user and hazard awareness
COCO_ROAD_HAZARD_GROUPS: dict[int, tuple[str, Literal["road_user", "traffic_control", "animal_obstacle"]]] = {
    0: ("person", "road_user"),
    1: ("bicycle", "road_user"),
    2: ("car", "road_user"),
    3: ("motorcycle", "road_user"),
    5: ("bus", "road_user"),
    6: ("train", "road_user"),
    7: ("truck", "road_user"),
    9: ("traffic light", "traffic_control"),
    11: ("stop sign", "traffic_control"),
    14: ("bird", "animal_obstacle"),
    15: ("cat", "animal_obstacle"),
    16: ("dog", "animal_obstacle"),
    17: ("horse", "animal_obstacle"),
    18: ("sheep", "animal_obstacle"),
    19: ("cow", "animal_obstacle"),
    20: ("elephant", "animal_obstacle"),
    21: ("bear", "animal_obstacle"),
}

TARGET_COCO_CLASS_IDS: list[int] = sorted(COCO_ROAD_HAZARD_GROUPS.keys())


class NighttimeHazardBox(BaseModel):
    """Single detected road user, traffic-control object, obstacle, or surface defect."""

    label: str
    class_id: int
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox_norm: list[float] = Field(
        ...,
        min_length=4,
        max_length=4,
        description="Normalized YOLO coordinates [xc, yc, width, height] in [0, 1].",
    )
    bbox_xyxy_px: list[float] = Field(
        ...,
        min_length=4,
        max_length=4,
        description="Pixel coordinates [x1, y1, x2, y2] in original image dimensions.",
    )
    hazard_group: Literal["road_user", "traffic_control", "animal_obstacle", "surface_defect"]
    source_model: str


class NighttimeImageCondition(BaseModel):
    """OpenCV visibility screening and lighting provenance for an input frame."""

    lighting: Literal["day", "night", "unknown"]
    lighting_source: str
    is_low_light_proxy: bool = Field(
        description="Uncertified image-brightness proxy flag (mean_luminance < 75/255)."
    )
    low_visibility_score: float = Field(..., ge=0.0, le=1.0)
    visibility_tier: Literal["good", "moderate", "poor", "severe"]
    mean_luminance: float = Field(..., ge=0.0, le=255.0)
    michelson_contrast: float = Field(..., ge=0.0, le=1.0)
    dark_channel_mean: float = Field(..., ge=0.0, le=1.0)
    laplacian_var: float = Field(..., ge=0.0)
    sobel_edge_density: float = Field(..., ge=0.0, le=1.0)
    is_brightness_certified_visibility: Literal[False] = False
    reasons: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "OpenCV luminance/contrast/dark-channel metrics are uncertified image-quality proxies "
        "and are NOT a certified measure of physical sight distance."
    )


class ProcessingLatencyBreakdown(BaseModel):
    """Per-stage CPU processing time breakdown in milliseconds."""

    total_ms: float = Field(..., ge=0.0)
    visibility_screening_ms: float = Field(..., ge=0.0)
    object_detection_ms: float = Field(..., ge=0.0)
    pothole_detection_ms: float = Field(default=0.0, ge=0.0)


class NighttimeModelProvenance(BaseModel):
    """Explicit training and validation provenance flags (anti-fabrication)."""

    model_name: str
    model_path: str
    device: str = "cpu"
    trained_on_acdc: Literal[False] = False
    nighttime_validation_status: str
    pothole_model_status: str
    notes: list[str] = Field(default_factory=list)


class NighttimeHazardDetectionResult(BaseModel):
    """Complete JSON-serializable result for nighttime road-user & hazard detection."""

    image_source: str
    image_width: int = Field(..., gt=0)
    image_height: int = Field(..., gt=0)
    detected_classes: list[str] = Field(default_factory=list)
    class_counts: dict[str, int] = Field(default_factory=dict)
    detection_count: int = Field(..., ge=0)
    detections: list[NighttimeHazardBox] = Field(default_factory=list)
    image_condition: NighttimeImageCondition
    processing_time_ms: ProcessingLatencyBreakdown
    model_provenance: NighttimeModelProvenance
    conf_threshold: float
    iou_threshold: float
    imgsz: int


def _ensure_writable_ultralytics_config() -> None:
    """Point Ultralytics config to a writable temp folder if not already configured."""
    if not os.environ.get("YOLO_CONFIG_DIR"):
        cfg_dir = Path(tempfile.gettempdir()) / "safeway_ultralytics_cfg"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        os.environ["YOLO_CONFIG_DIR"] = str(cfg_dir)


def annotate_nighttime_detections(
    bgr: np.ndarray,
    detections: list[NighttimeHazardBox],
    title: Optional[str] = None,
) -> np.ndarray:
    """Draw color-coded hazard boxes and labels onto a copy of a BGR image."""
    canvas = bgr.copy()
    colors = {
        "road_user": (0, 215, 255),        # amber-yellow
        "traffic_control": (255, 180, 0),  # cyan-blue
        "animal_obstacle": (0, 90, 255),   # orange-red
        "surface_defect": (220, 40, 255),  # magenta
    }
    for det in detections:
        x1, y1, x2, y2 = [int(round(v)) for v in det.bbox_xyxy_px]
        color = colors.get(det.hazard_group, (0, 255, 0))
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
        text = f"{det.label} {det.confidence:.2f}"
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
        ty = max(th + 4, y1)
        cv2.rectangle(canvas, (x1, ty - th - 6), (x1 + tw + 4, ty), color, -1)
        cv2.putText(canvas, text, (x1 + 2, ty - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)

    if title:
        cv2.rectangle(canvas, (0, 0), (canvas.shape[1], 34), (16, 18, 22), -1)
        cv2.putText(canvas, title, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (235, 240, 235), 2, cv2.LINE_AA)
    return canvas


class NighttimeHazardDetectorService:
    """CPU inference service for nighttime road-user & hazard detection.

    Combines:
    1. OpenCV visibility screening via ``src/vision/image_quality.py``.
    2. Pretrained COCO YOLOv8n (``yolov8n.pt``) road-user/traffic/animal detector.
    3. Optional secondary pothole detector (strictly read-only, never overwritten).
    """

    def __init__(
        self,
        model_path: Union[str, Path] = DEFAULT_PRETRAINED_YOLO_PATH,
        *,
        conf_threshold: float = 0.25,
        iou_threshold: float = 0.45,
        imgsz: int = 640,
        enable_pothole_secondary: bool = False,
        pothole_model_path: Optional[Union[str, Path]] = None,
    ) -> None:
        self.model_path = Path(model_path)
        self.conf_threshold = float(conf_threshold)
        self.iou_threshold = float(iou_threshold)
        self.imgsz = int(imgsz)
        self.enable_pothole_secondary = bool(enable_pothole_secondary)
        self._yolo = None
        self._pothole_detector: Optional[PotholeDetectorService] = None
        self._pothole_status = "disabled"

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Pretrained YOLOv8 weights not found at '{self.model_path}'. "
                "Never fabricating detections when weights are missing."
            )

        _ensure_writable_ultralytics_config()
        from ultralytics import YOLO

        self._yolo = YOLO(str(self.model_path))

        if self.enable_pothole_secondary:
            self._init_pothole_secondary(pothole_model_path)

    def _init_pothole_secondary(self, explicit_path: Optional[Union[str, Path]]) -> None:
        candidate: Optional[Path] = Path(explicit_path) if explicit_path else None
        if candidate is None:
            if DEFAULT_POTHOLE_ONNX_PATH.exists():
                candidate = DEFAULT_POTHOLE_ONNX_PATH
            elif DEFAULT_POTHOLE_PT_PATH.exists():
                candidate = DEFAULT_POTHOLE_PT_PATH

        if candidate is None or not candidate.exists():
            self._pothole_status = "unavailable_weights_missing"
            return

        try:
            self._pothole_detector = PotholeDetectorService(model_path=candidate)
            self._pothole_status = "loaded_unvalidated_night_baseline"
        except Exception as exc:
            self._pothole_detector = None
            self._pothole_status = f"unavailable_init_error:{type(exc).__name__}"

    def detect_image(
        self,
        image_input: Union[str, Path, bytes, np.ndarray],
        *,
        conf_threshold: Optional[float] = None,
        iou_threshold: Optional[float] = None,
        verified_lighting: Optional[Literal["day", "night", "unknown"]] = None,
        lighting_source: Optional[str] = None,
        include_pothole: Optional[bool] = None,
    ) -> NighttimeHazardDetectionResult:
        """Run visibility screening + road-user/hazard detection on a single image on CPU."""
        t_start = time.perf_counter()
        bgr, source_label = decode_bgr_image(image_input)
        h, w = bgr.shape[:2]

        # 1. Visibility & low-light screening (reusing image_quality.py directly)
        t_vis0 = time.perf_counter()
        iq: ImageQualityFeatures = extract_image_quality_features(bgr)
        # Do NOT fabricate verified night/day from brightness; honor caller's verified metadata only
        if verified_lighting in {"day", "night"}:
            lighting: Literal["day", "night", "unknown"] = verified_lighting
            l_source = lighting_source or "caller_verified_metadata"
        else:
            lighting = "unknown"
            l_source = "unverified_source_brightness_proxy_only"

        is_low_light_proxy = bool(iq.mean_luminance < 75.0)
        vis_score: InterpretableVisibilityScore = compute_interpretable_low_visibility_score(
            iq,
            weather_class=None,
            weather_confidence=0.0,
            lighting="night" if lighting == "night" else None,
        )
        vis_ms = (time.perf_counter() - t_vis0) * 1000.0

        reasons = list(vis_score.reasons)
        if is_low_light_proxy and lighting == "unknown":
            reasons.append(
                f"Low frame luminance ({iq.mean_luminance:.1f}/255) suggests possible low-light/nighttime scene "
                "(unverified image proxy; not an official label)."
            )

        image_condition = NighttimeImageCondition(
            lighting=lighting,
            lighting_source=l_source,
            is_low_light_proxy=is_low_light_proxy,
            low_visibility_score=vis_score.score,
            visibility_tier=vis_score.tier,
            mean_luminance=iq.mean_luminance,
            michelson_contrast=iq.michelson_contrast,
            dark_channel_mean=iq.dark_channel_mean,
            laplacian_var=iq.laplacian_var,
            sobel_edge_density=iq.sobel_edge_density,
            reasons=reasons,
        )

        # 2. Pretrained COCO YOLOv8n road-user/obstacle detection (CPU)
        conf = self.conf_threshold if conf_threshold is None else float(conf_threshold)
        iou = self.iou_threshold if iou_threshold is None else float(iou_threshold)

        t_det0 = time.perf_counter()
        results = self._yolo.predict(
            source=bgr,
            conf=conf,
            iou=iou,
            imgsz=self.imgsz,
            device="cpu",
            classes=TARGET_COCO_CLASS_IDS,
            verbose=False,
        )
        det_ms = (time.perf_counter() - t_det0) * 1000.0

        detections: list[NighttimeHazardBox] = []
        if results and results[0].boxes is not None and len(results[0].boxes) > 0:
            boxes = results[0].boxes
            xyxy_all = boxes.xyxy.cpu().numpy()
            conf_all = boxes.conf.cpu().numpy()
            cls_all = boxes.cls.cpu().numpy().astype(int)
            for xyxy, score, cid in zip(xyxy_all, conf_all, cls_all):
                if cid not in COCO_ROAD_HAZARD_GROUPS:
                    continue
                label, group = COCO_ROAD_HAZARD_GROUPS[cid]
                x1, y1, x2, y2 = [float(v) for v in xyxy]
                x1 = max(0.0, min(float(w), x1))
                x2 = max(0.0, min(float(w), x2))
                y1 = max(0.0, min(float(h), y1))
                y2 = max(0.0, min(float(h), y2))
                bw = max(0.0, x2 - x1)
                bh = max(0.0, y2 - y1)
                if bw <= 0.0 or bh <= 0.0:
                    continue
                xc = (x1 + x2) / (2.0 * w)
                yc = (y1 + y2) / (2.0 * h)
                detections.append(
                    NighttimeHazardBox(
                        label=label,
                        class_id=int(cid),
                        confidence=round(float(np.clip(score, 0.0, 1.0)), 4),
                        bbox_norm=[
                            round(float(np.clip(xc, 0.0, 1.0)), 6),
                            round(float(np.clip(yc, 0.0, 1.0)), 6),
                            round(float(np.clip(bw / w, 0.0, 1.0)), 6),
                            round(float(np.clip(bh / h, 0.0, 1.0)), 6),
                        ],
                        bbox_xyxy_px=[round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)],
                        hazard_group=group,
                        source_model="yolov8n_coco_pretrained",
                    )
                )

        # 3. Optional secondary pothole pass (never replaces pothole model)
        pothole_ms = 0.0
        run_pothole = self.enable_pothole_secondary if include_pothole is None else bool(include_pothole)
        if run_pothole and self._pothole_detector is not None:
            t_p0 = time.perf_counter()
            p_res = self._pothole_detector.detect_image(bgr)
            pothole_ms = (time.perf_counter() - t_p0) * 1000.0
            for ph in p_res.hazards:
                detections.append(
                    NighttimeHazardBox(
                        label="pothole",
                        class_id=ph.class_id,
                        confidence=round(float(ph.confidence), 4),
                        bbox_norm=list(ph.bbox_norm),
                        bbox_xyxy_px=list(ph.bbox_xyxy_px),
                        hazard_group="surface_defect",
                        source_model="pothole_detector_unvalidated_night",
                    )
                )

        detections.sort(key=lambda d: -d.confidence)
        class_counts: dict[str, int] = {}
        for d in detections:
            class_counts[d.label] = class_counts.get(d.label, 0) + 1

        total_ms = (time.perf_counter() - t_start) * 1000.0
        notes = [
            "Pretrained COCO YOLOv8n baseline (NOT fine-tuned on ACDC nighttime annotations).",
            "ACDC gt_detection COCO instance bounding-box JSONs are unavailable; semantic-mask baseline audit only.",
        ]
        if run_pothole and self._pothole_detector is not None:
            notes.append(
                "Secondary pothole detector ran as an unvalidated nighttime pass (trained on BharatPotHole baseline)."
            )

        return NighttimeHazardDetectionResult(
            image_source=source_label,
            image_width=int(w),
            image_height=int(h),
            detected_classes=sorted(class_counts.keys()),
            class_counts=class_counts,
            detection_count=len(detections),
            detections=detections,
            image_condition=image_condition,
            processing_time_ms=ProcessingLatencyBreakdown(
                total_ms=round(total_ms, 2),
                visibility_screening_ms=round(vis_ms, 2),
                object_detection_ms=round(det_ms, 2),
                pothole_detection_ms=round(pothole_ms, 2),
            ),
            model_provenance=NighttimeModelProvenance(
                model_name=self.model_path.stem,
                model_path=str(self.model_path),
                device="cpu",
                trained_on_acdc=False,
                nighttime_validation_status="pretrained_coco_baseline_not_finetuned_on_acdc",
                pothole_model_status=self._pothole_status,
                notes=notes,
            ),
            conf_threshold=conf,
            iou_threshold=iou,
            imgsz=self.imgsz,
        )
