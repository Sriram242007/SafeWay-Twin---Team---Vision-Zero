"""CPU inference service for Blackspot Zero pothole detection (ONNX Runtime & PyTorch)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Iterable, Optional, Union

import cv2
import numpy as np
import yaml
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "pothole_config.yaml"


class BoundingBoxDetection(BaseModel):
    """Single pothole detection aligned with docs/api_contract.md Section 5."""

    label: str = "pothole"
    class_id: int = 0
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox_norm: list[float] = Field(
        ...,
        min_length=4,
        max_length=4,
        description="Normalized [xc, yc, width, height] in [0, 1].",
    )
    bbox_xyxy_px: list[float] = Field(
        ...,
        min_length=4,
        max_length=4,
        description="Pixel coordinates [x1, y1, x2, y2] in original image dimensions.",
    )


class PotholeDetectionResult(BaseModel):
    """Structured JSON-serializable result for single-image pothole inference."""

    image_source: str
    image_width: int = Field(..., gt=0)
    image_height: int = Field(..., gt=0)
    pothole_count: int = Field(..., ge=0)
    hazards: list[BoundingBoxDetection] = Field(default_factory=list)
    inference_latency_ms: float = Field(..., ge=0.0)
    model_format: str
    model_path: str
    device: str = "cpu"
    conf_threshold: float
    iou_threshold: float


class LatencyBenchmarkResult(BaseModel):
    """CPU image inference latency summary."""

    num_images: int = Field(..., gt=0)
    warmup_runs: int = Field(..., ge=0)
    model_format: str
    device: str = "cpu"
    mean_ms: float
    median_ms: float
    p95_ms: float
    min_ms: float
    max_ms: float
    fps: float


def load_vision_config(config_path: Path | str = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Load YAML configuration for pothole detection."""
    return yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))


def _decode_image(image_input: Union[str, Path, bytes, np.ndarray]) -> tuple[np.ndarray, str]:
    """Load BGR image from path, raw bytes, or numpy ndarray."""
    if isinstance(image_input, np.ndarray):
        if image_input.ndim != 3 or image_input.shape[2] not in (3, 4):
            raise ValueError(f"Expected HxWx3/4 image array, got shape {image_input.shape}.")
        bgr = image_input[:, :, :3].copy()
        return bgr, "<ndarray>"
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


def _letterbox(
    bgr: np.ndarray,
    new_shape: int,
) -> tuple[np.ndarray, float, tuple[float, float]]:
    """Resize and pad image to square (new_shape, new_shape) preserving aspect ratio."""
    h, w = bgr.shape[:2]
    scale = min(new_shape / h, new_shape / w)
    new_w, new_h = int(round(w * scale)), int(round(h * scale))
    resized = cv2.resize(bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    pad_w = (new_shape - new_w) / 2.0
    pad_h = (new_shape - new_h) / 2.0
    top, bottom = int(round(pad_h - 0.1)), int(round(pad_h + 0.1))
    left, right = int(round(pad_w - 0.1)), int(round(pad_w + 0.1))
    padded = cv2.copyMakeBorder(resized, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(114, 114, 114))
    return padded, scale, (pad_w, pad_h)


class PotholeDetectorService:
    """Deployable CPU inference service supporting ONNX Runtime and Ultralytics .pt weights."""

    def __init__(
        self,
        model_path: Optional[Union[str, Path]] = None,
        config_path: Union[str, Path] = DEFAULT_CONFIG_PATH,
        conf_threshold: Optional[float] = None,
        iou_threshold: Optional[float] = None,
    ) -> None:
        self.cfg = load_vision_config(config_path)
        inf_cfg = self.cfg["inference"]
        exp_cfg = self.cfg["export"]

        default_onnx = PROJECT_ROOT / exp_cfg["exported_onnx_path"]
        default_pt = PROJECT_ROOT / exp_cfg["exported_pt_path"]
        if model_path is not None:
            self.model_path = Path(model_path)
        elif default_onnx.exists():
            self.model_path = default_onnx
        else:
            self.model_path = default_pt

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Model artifact not found at {self.model_path}. Run src/vision/train_pothole.py first."
            )

        self.conf_threshold = float(conf_threshold if conf_threshold is not None else inf_cfg["conf_threshold"])
        self.iou_threshold = float(iou_threshold if iou_threshold is not None else inf_cfg["iou_threshold"])
        self.max_detections = int(inf_cfg.get("max_detections", 100))
        self.class_names: list[str] = list(self.cfg["dataset"]["class_names"])
        self.imgsz = int(exp_cfg.get("imgsz", 416))

        suffix = self.model_path.suffix.lower()
        if suffix == ".onnx":
            import onnxruntime as ort

            sess_opts = ort.SessionOptions()
            sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            self._session = ort.InferenceSession(
                str(self.model_path),
                sess_options=sess_opts,
                providers=["CPUExecutionProvider"],
            )
            self._input_name = self._session.get_inputs()[0].name
            in_shape = self._session.get_inputs()[0].shape
            if isinstance(in_shape[2], int) and in_shape[2] > 0:
                self.imgsz = int(in_shape[2])
            self._yolo_model = None
            self.model_format = "onnx"
        elif suffix == ".pt":
            from ultralytics import YOLO

            self._yolo_model = YOLO(str(self.model_path))
            self._session = None
            self._input_name = ""
            self.model_format = "pytorch"
        else:
            raise ValueError(f"Unsupported model format '{suffix}'. Expected '.onnx' or '.pt'.")

    def _infer_onnx(
        self,
        bgr: np.ndarray,
        conf_thres: float,
        iou_thres: float,
    ) -> list[BoundingBoxDetection]:
        assert self._session is not None
        orig_h, orig_w = bgr.shape[:2]
        padded, scale, (pad_w, pad_h) = _letterbox(bgr, self.imgsz)
        rgb = cv2.cvtColor(padded, cv2.COLOR_BGR2RGB)
        blob = np.transpose(rgb.astype(np.float32) / 255.0, (2, 0, 1))[None, ...]

        outputs = self._session.run(None, {self._input_name: blob})[0]
        preds = outputs[0]
        # YOLOv8 ONNX output shape is (4 + nc, N); transpose if needed
        if preds.shape[0] < preds.shape[1]:
            preds = preds.T

        boxes_cxcywh = preds[:, :4]
        class_scores = preds[:, 4:]
        class_ids = np.argmax(class_scores, axis=1)
        confidences = class_scores[np.arange(len(preds)), class_ids]

        mask = confidences >= conf_thres
        if not np.any(mask):
            return []

        boxes_cxcywh = boxes_cxcywh[mask]
        confidences = confidences[mask]
        class_ids = class_ids[mask]

        # Convert letterboxed [xc, yc, w, h] -> original pixel [x1, y1, w, h] for OpenCV NMS
        cx = (boxes_cxcywh[:, 0] - pad_w) / scale
        cy = (boxes_cxcywh[:, 1] - pad_h) / scale
        bw = boxes_cxcywh[:, 2] / scale
        bh = boxes_cxcywh[:, 3] / scale

        x1 = np.clip(cx - bw / 2.0, 0.0, float(orig_w))
        y1 = np.clip(cy - bh / 2.0, 0.0, float(orig_h))
        x2 = np.clip(cx + bw / 2.0, 0.0, float(orig_w))
        y2 = np.clip(cy + bh / 2.0, 0.0, float(orig_h))
        bw_clipped = np.maximum(0.0, x2 - x1)
        bh_clipped = np.maximum(0.0, y2 - y1)

        nms_boxes = np.column_stack([x1, y1, bw_clipped, bh_clipped]).tolist()
        indices = cv2.dnn.NMSBoxes(nms_boxes, confidences.tolist(), conf_thres, iou_thres)
        if len(indices) == 0:
            return []

        flat_indices = np.asarray(indices).reshape(-1)[: self.max_detections]
        detections: list[BoundingBoxDetection] = []
        for idx in flat_indices:
            bx1, by1, bw_i, bh_i = nms_boxes[idx]
            bx2, by2 = bx1 + bw_i, by1 + bh_i
            if bw_i <= 1.0 or bh_i <= 1.0:
                continue
            xc_n = float(np.clip((bx1 + bx2) / (2.0 * orig_w), 0.0, 1.0))
            yc_n = float(np.clip((by1 + by2) / (2.0 * orig_h), 0.0, 1.0))
            wn = float(np.clip(bw_i / orig_w, 1e-6, 1.0))
            hn = float(np.clip(bh_i / orig_h, 1e-6, 1.0))
            cid = int(class_ids[idx])
            label = self.class_names[cid] if cid < len(self.class_names) else f"class_{cid}"
            detections.append(
                BoundingBoxDetection(
                    label=label,
                    class_id=cid,
                    confidence=round(float(confidences[idx]), 4),
                    bbox_norm=[round(xc_n, 5), round(yc_n, 5), round(wn, 5), round(hn, 5)],
                    bbox_xyxy_px=[round(float(bx1), 2), round(float(by1), 2), round(float(bx2), 2), round(float(by2), 2)],
                )
            )
        detections.sort(key=lambda d: d.confidence, reverse=True)
        return detections

    def _infer_pytorch(
        self,
        bgr: np.ndarray,
        conf_thres: float,
        iou_thres: float,
    ) -> list[BoundingBoxDetection]:
        assert self._yolo_model is not None
        orig_h, orig_w = bgr.shape[:2]
        res = self._yolo_model.predict(
            source=bgr,
            imgsz=self.imgsz,
            conf=conf_thres,
            iou=iou_thres,
            device="cpu",
            verbose=False,
            max_det=self.max_detections,
        )[0]
        detections: list[BoundingBoxDetection] = []
        if res.boxes is None:
            return detections
        for box in res.boxes:
            xyxy = box.xyxy[0].cpu().numpy().tolist()
            conf = float(box.conf[0].cpu().item())
            cid = int(box.cls[0].cpu().item())
            bx1, by1, bx2, by2 = xyxy
            xc_n = float(np.clip((bx1 + bx2) / (2.0 * orig_w), 0.0, 1.0))
            yc_n = float(np.clip((by1 + by2) / (2.0 * orig_h), 0.0, 1.0))
            wn = float(np.clip((bx2 - bx1) / orig_w, 1e-6, 1.0))
            hn = float(np.clip((by2 - by1) / orig_h, 1e-6, 1.0))
            label = self.class_names[cid] if cid < len(self.class_names) else f"class_{cid}"
            detections.append(
                BoundingBoxDetection(
                    label=label,
                    class_id=cid,
                    confidence=round(conf, 4),
                    bbox_norm=[round(xc_n, 5), round(yc_n, 5), round(wn, 5), round(hn, 5)],
                    bbox_xyxy_px=[round(float(bx1), 2), round(float(by1), 2), round(float(bx2), 2), round(float(by2), 2)],
                )
            )
        detections.sort(key=lambda d: d.confidence, reverse=True)
        return detections

    def detect_image(
        self,
        image_input: Union[str, Path, bytes, np.ndarray],
        conf_threshold: Optional[float] = None,
        iou_threshold: Optional[float] = None,
    ) -> PotholeDetectionResult:
        """Run CPU pothole detection on a single image and measure inference latency."""
        bgr, source_label = _decode_image(image_input)
        orig_h, orig_w = bgr.shape[:2]
        conf = float(conf_threshold if conf_threshold is not None else self.conf_threshold)
        iou = float(iou_threshold if iou_threshold is not None else self.iou_threshold)

        t0 = time.perf_counter()
        if self.model_format == "onnx":
            hazards = self._infer_onnx(bgr, conf, iou)
        else:
            hazards = self._infer_pytorch(bgr, conf, iou)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        return PotholeDetectionResult(
            image_source=source_label,
            image_width=orig_w,
            image_height=orig_h,
            pothole_count=len(hazards),
            hazards=hazards,
            inference_latency_ms=round(latency_ms, 2),
            model_format=self.model_format,
            model_path=str(self.model_path),
            device="cpu",
            conf_threshold=conf,
            iou_threshold=iou,
        )

    def benchmark_latency(
        self,
        image_paths: Iterable[Union[str, Path]],
        warmup_runs: int = 3,
    ) -> LatencyBenchmarkResult:
        """Measure CPU image inference latency across a batch of images."""
        paths = [Path(p) for p in image_paths]
        if not paths:
            raise ValueError("image_paths must not be empty.")
        for p in paths[: min(warmup_runs, len(paths))]:
            self.detect_image(p)

        latencies = [self.detect_image(p).inference_latency_ms for p in paths]
        arr = np.asarray(latencies, dtype=np.float64)
        mean_ms = float(np.mean(arr))
        return LatencyBenchmarkResult(
            num_images=len(paths),
            warmup_runs=min(warmup_runs, len(paths)),
            model_format=self.model_format,
            device="cpu",
            mean_ms=round(mean_ms, 2),
            median_ms=round(float(np.median(arr)), 2),
            p95_ms=round(float(np.percentile(arr, 95)), 2),
            min_ms=round(float(np.min(arr)), 2),
            max_ms=round(float(np.max(arr)), 2),
            fps=round(1000.0 / max(mean_ms, 1e-6), 2),
        )

    def annotate_image(
        self,
        image_input: Union[str, Path, bytes, np.ndarray],
        result: PotholeDetectionResult,
        output_path: Union[str, Path],
    ) -> Path:
        """Render bounding boxes and confidence labels onto an image and save to output_path."""
        bgr, _ = _decode_image(image_input)
        annotated = bgr.copy()
        for det in result.hazards:
            x1, y1, x2, y2 = [int(round(v)) for v in det.bbox_xyxy_px]
            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 69, 255), 2)
            label = f"{det.label} {det.confidence:.2f}"
            cv2.putText(
                annotated,
                label,
                (x1, max(16, y1 - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 69, 255),
                2,
                cv2.LINE_AA,
            )
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out), annotated)
        return out


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run CPU pothole inference on an uploaded road image.")
    parser.add_argument("--image", required=True, help="Path to road image.")
    parser.add_argument("--model", default=None, help="Optional path to .onnx or .pt model.")
    parser.add_argument("--conf", type=float, default=None, help="Confidence threshold.")
    parser.add_argument("--save-annotated", default=None, help="Optional output path for annotated image.")
    args = parser.parse_args()

    svc = PotholeDetectorService(model_path=args.model, conf_threshold=args.conf)
    res = svc.detect_image(args.image)
    if args.save_annotated:
        svc.annotate_image(args.image, res, args.save_annotated)
    print(json.dumps(res.model_dump(mode="json"), indent=2))
