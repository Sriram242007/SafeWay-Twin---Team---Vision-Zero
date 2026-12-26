"""Honest CPU baseline evaluation of pretrained COCO YOLOv8n on ACDC night/val.

IMPORTANT:
Because official ACDC ``gt_detection`` instance bounding-box JSON files are NOT
present in this workspace or in ``D:\\Downloads\\gt trainval``, this script does
NOT fabricate instance-level mAP50 / mAP50-95. Instead it records those official
metrics as ``null`` and performs a verified semantic-mask-backed audit against the
official Cityscapes ``*_gt_labelIds.png`` masks on the 106 ACDC ``night/val`` frames.

Outputs:
- reports/nighttime_hazard/nighttime_hazard_evaluation_metrics.json
- reports/nighttime_hazard/nighttime_hazard_evaluation_report.md
- reports/nighttime_hazard/examples/*.png (real FP and FN visual examples)
"""

from __future__ import annotations

import argparse
import json
import platform
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pandas as pd

from .nighttime_hazard_detector import (
    DEFAULT_PRETRAINED_YOLO_PATH,
    NighttimeHazardBox,
    NighttimeHazardDetectorService,
    annotate_nighttime_detections,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_NIGHT_MANIFEST = PROJECT_ROOT / "data" / "processed" / "nighttime_hazard_detection" / "nighttime_manifest.csv"
DEFAULT_REPORT_DIR = PROJECT_ROOT / "reports" / "nighttime_hazard"

# Exact semantic labelId mappings (Cityscapes / ACDC) for COCO classes
COCO_TO_CITYSCAPES_IDS: dict[str, tuple[int, ...]] = {
    "person": (24, 25),       # COCO person encompasses pedestrians + riders
    "bicycle": (33,),
    "car": (26,),
    "motorcycle": (32,),
    "bus": (28,),
    "truck": (27,),
    "train": (31,),
    "traffic light": (19,),
    "stop sign": (20,),       # Subset of Cityscapes traffic sign
}

MIN_MASK_PRESENCE_PIXELS = 400
MIN_BOX_MASK_HIT_RATIO = 0.10


def _mask_overlap_ratio(mask: np.ndarray, class_ids: tuple[int, ...], xyxy: list[float]) -> float:
    h, w = mask.shape[:2]
    x1 = max(0, min(w - 1, int(round(xyxy[0]))))
    y1 = max(0, min(h - 1, int(round(xyxy[1]))))
    x2 = max(x1 + 1, min(w, int(round(xyxy[2]))))
    y2 = max(y1 + 1, min(h, int(round(xyxy[3]))))
    crop = mask[y1:y2, x1:x2]
    if crop.size == 0:
        return 0.0
    hit = np.isin(crop, class_ids)
    return float(np.mean(hit))


def run_nighttime_baseline_evaluation(
    manifest_path: Path = DEFAULT_NIGHT_MANIFEST,
    model_path: Path = DEFAULT_PRETRAINED_YOLO_PATH,
    report_dir: Path = DEFAULT_REPORT_DIR,
    *,
    conf_threshold: float = 0.25,
    iou_threshold: float = 0.45,
    imgsz: int = 640,
    max_examples: int = 3,
) -> dict[str, Any]:
    """Evaluate pretrained COCO YOLOv8n on ACDC night/val with semantic-mask cross-checks."""
    report_dir = Path(report_dir)
    examples_dir = report_dir / "examples"
    examples_dir.mkdir(parents=True, exist_ok=True)

    manifest = pd.read_csv(
        manifest_path,
        dtype={"frame_id": str, "sequence": str},
        keep_default_na=False,
    )
    val_df = manifest[
        (manifest["split"] == "val")
        & (manifest["image_exists"].astype(str).str.lower() == "true")
        & (manifest["has_semantic_mask_gt"].astype(str).str.lower() == "true")
    ].copy()
    if val_df.empty:
        raise RuntimeError(f"No valid ACDC night/val rows with semantic masks found in {manifest_path}.")

    detector = NighttimeHazardDetectorService(
        model_path=model_path,
        conf_threshold=conf_threshold,
        iou_threshold=iou_threshold,
        imgsz=imgsz,
        enable_pothole_secondary=False,
    )

    # Per-class tracking
    img_tp = Counter()
    img_fp = Counter()
    img_fn = Counter()
    box_total = Counter()
    box_mask_hit = Counter()
    box_mask_miss = Counter()
    confs_by_class: dict[str, list[float]] = defaultdict(list)

    total_latencies: list[float] = []
    det_latencies: list[float] = []
    vis_latencies: list[float] = []
    lum_values: list[float] = []
    vis_scores: list[float] = []

    fp_candidates: list[dict[str, Any]] = []
    fn_candidates: list[dict[str, Any]] = []

    for _, row in val_df.iterrows():
        img_path = Path(str(row["image_path"]))
        mask_path = Path(str(row["semantic_mask_path"]))
        bgr = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
        mask = cv2.imread(str(mask_path), cv2.IMREAD_UNCHANGED)
        if bgr is None or mask is None:
            continue

        res = detector.detect_image(
            bgr,
            verified_lighting="night",
            lighting_source="ACDC_official_night_val",
        )
        total_latencies.append(res.processing_time_ms.total_ms)
        det_latencies.append(res.processing_time_ms.object_detection_ms)
        vis_latencies.append(res.processing_time_ms.visibility_screening_ms)
        lum_values.append(res.image_condition.mean_luminance)
        vis_scores.append(res.image_condition.low_visibility_score)

        # Ground-truth image-level semantic presence
        unique_ids, counts = np.unique(mask, return_counts=True)
        px_map = {int(k): int(v) for k, v in zip(unique_ids, counts)}
        gt_present = {
            cls_name: sum(px_map.get(cid, 0) for cid in cids)
            for cls_name, cids in COCO_TO_CITYSCAPES_IDS.items()
        }

        pred_classes_seen: set[str] = set()
        zero_hit_boxes: list[NighttimeHazardBox] = []

        for det in res.detections:
            cls_name = det.label
            confs_by_class[cls_name].append(det.confidence)
            if cls_name not in COCO_TO_CITYSCAPES_IDS:
                continue
            pred_classes_seen.add(cls_name)
            box_total[cls_name] += 1
            overlap = _mask_overlap_ratio(mask, COCO_TO_CITYSCAPES_IDS[cls_name], det.bbox_xyxy_px)
            if overlap >= MIN_BOX_MASK_HIT_RATIO:
                box_mask_hit[cls_name] += 1
            else:
                box_mask_miss[cls_name] += 1
                zero_hit_boxes.append(det)

        for cls_name in COCO_TO_CITYSCAPES_IDS:
            has_gt = gt_present[cls_name] >= MIN_MASK_PRESENCE_PIXELS
            has_pred = cls_name in pred_classes_seen
            if has_gt and has_pred:
                img_tp[cls_name] += 1
            elif not has_gt and has_pred:
                img_fp[cls_name] += 1
            elif has_gt and not has_pred:
                img_fn[cls_name] += 1

        if zero_hit_boxes:
            worst_conf = max(b.confidence for b in zero_hit_boxes)
            fp_candidates.append(
                {
                    "filename": str(row["filename"]),
                    "image_path": str(img_path),
                    "mean_luminance": res.image_condition.mean_luminance,
                    "worst_fp_conf": worst_conf,
                    "fp_boxes": [b.model_dump() for b in zero_hit_boxes],
                    "fp_labels": [b.label for b in zero_hit_boxes],
                    "_bgr": bgr,
                    "_boxes": zero_hit_boxes,
                }
            )

        # False negative candidate: substantial person or car pixels present, zero predictions for it
        missed_major = {}
        for major_cls in ("person", "car", "bus", "truck", "bicycle", "motorcycle"):
            px = gt_present[major_cls]
            if px >= 3000 and major_cls not in pred_classes_seen:
                missed_major[major_cls] = px
        if missed_major:
            fn_candidates.append(
                {
                    "filename": str(row["filename"]),
                    "image_path": str(img_path),
                    "mean_luminance": res.image_condition.mean_luminance,
                    "missed_classes_px": missed_major,
                    "total_missed_px": sum(missed_major.values()),
                    "_bgr": bgr,
                    "_boxes": res.detections,
                }
            )

    # Save top false-positive visual examples
    fp_candidates.sort(key=lambda x: (-len(x["fp_boxes"]), -x["worst_fp_conf"]))
    saved_fp_examples: list[dict[str, Any]] = []
    for idx, item in enumerate(fp_candidates[:max_examples], start=1):
        out_name = f"fp_example_{idx}_{Path(item['filename']).stem}.jpg"
        out_path = examples_dir / out_name
        title = f"FP Example {idx}: {item['filename']} (lum={item['mean_luminance']:.1f}, boxes w/ <10% mask hit)"
        ann = annotate_nighttime_detections(item["_bgr"], item["_boxes"], title=title)
        cv2.imwrite(str(out_path), ann, [cv2.IMWRITE_JPEG_QUALITY, 90])
        saved_fp_examples.append(
            {
                "filename": item["filename"],
                "annotated_image": str(out_path),
                "mean_luminance": item["mean_luminance"],
                "fp_labels": item["fp_labels"],
                "worst_fp_conf": item["worst_fp_conf"],
                "num_low_overlap_boxes": len(item["fp_boxes"]),
            }
        )

    # Save top false-negative visual examples
    fn_candidates.sort(key=lambda x: -x["total_missed_px"])
    saved_fn_examples: list[dict[str, Any]] = []
    for idx, item in enumerate(fn_candidates[:max_examples], start=1):
        out_name = f"fn_example_{idx}_{Path(item['filename']).stem}.jpg"
        out_path = examples_dir / out_name
        missed_str = ", ".join(f"{k}:{v}px" for k, v in item["missed_classes_px"].items())
        title = f"FN Example {idx}: {item['filename']} (lum={item['mean_luminance']:.1f}, missed: {missed_str})"
        ann = annotate_nighttime_detections(item["_bgr"], item["_boxes"], title=title)
        cv2.imwrite(str(out_path), ann, [cv2.IMWRITE_JPEG_QUALITY, 90])
        saved_fn_examples.append(
            {
                "filename": item["filename"],
                "annotated_image": str(out_path),
                "mean_luminance": item["mean_luminance"],
                "missed_classes_px": item["missed_classes_px"],
            }
        )

    per_class: dict[str, dict[str, Any]] = {}
    for cls_name in COCO_TO_CITYSCAPES_IDS:
        tp, fp, fn = img_tp[cls_name], img_fp[cls_name], img_fn[cls_name]
        b_tot = box_total[cls_name]
        b_hit = box_mask_hit[cls_name]
        img_prec = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
        img_rec = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
        box_prec_proxy = round(b_hit / b_tot, 4) if b_tot > 0 else None
        cs = confs_by_class.get(cls_name, [])
        per_class[cls_name] = {
            "gt_images_present": int(tp + fn),
            "image_level_tp": int(tp),
            "image_level_fp": int(fp),
            "image_level_fn": int(fn),
            "image_level_presence_precision": img_prec,
            "image_level_presence_recall": img_rec,
            "predicted_boxes": int(b_tot),
            "boxes_hitting_mask_ge10pct": int(b_hit),
            "boxes_missing_mask_lt10pct": int(box_mask_miss[cls_name]),
            "box_over_mask_precision_proxy": box_prec_proxy,
            "mean_confidence": round(float(np.mean(cs)), 4) if cs else None,
        }

    # Latency statistics
    lat_arr = np.array(total_latencies, dtype=np.float64)
    det_arr = np.array(det_latencies, dtype=np.float64)
    vis_arr = np.array(vis_latencies, dtype=np.float64)
    mean_total_ms = float(np.mean(lat_arr)) if len(lat_arr) else 0.0

    metrics: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "dataset": {
            "name": "ACDC night/val (official geographical split)",
            "num_images_evaluated": int(len(total_latencies)),
            "official_instance_bbox_gt_available": False,
            "semantic_mask_gt_used_for_audit": True,
            "min_mask_presence_pixels": MIN_MASK_PRESENCE_PIXELS,
            "min_box_mask_hit_ratio": MIN_BOX_MASK_HIT_RATIO,
        },
        "model": {
            "name": "yolov8n (COCO-80 pretrained baseline)",
            "weights_path": str(model_path),
            "trained_on_acdc": False,
            "device": "cpu",
            "cpu_info": platform.processor(),
            "imgsz": imgsz,
            "conf_threshold": conf_threshold,
            "iou_threshold": iou_threshold,
            "pothole_model_overwritten": False,
        },
        "official_instance_detection_metrics": {
            "precision": None,
            "recall": None,
            "mAP50": None,
            "mAP50_95": None,
            "reason": (
                "Unavailable: official ACDC gt_detection COCO instance bounding-box JSONs are not present. "
                "Semantic segmentation masks (*_gt_labelIds.png) cannot produce verified instance-level mAP."
            ),
        },
        "semantic_mask_audit_per_class": per_class,
        "image_condition_summary": {
            "mean_luminance_avg": round(float(np.mean(lum_values)), 2),
            "mean_luminance_min": round(float(np.min(lum_values)), 2),
            "mean_luminance_max": round(float(np.max(lum_values)), 2),
            "low_visibility_score_avg": round(float(np.mean(vis_scores)), 4),
        },
        "cpu_latency_ms": {
            "total_mean_ms": round(mean_total_ms, 2),
            "total_median_ms": round(float(np.median(lat_arr)), 2),
            "total_p95_ms": round(float(np.percentile(lat_arr, 95)), 2),
            "total_min_ms": round(float(np.min(lat_arr)), 2),
            "total_max_ms": round(float(np.max(lat_arr)), 2),
            "object_detection_mean_ms": round(float(np.mean(det_arr)), 2),
            "visibility_screening_mean_ms": round(float(np.mean(vis_arr)), 2),
            "effective_fps": round(1000.0 / max(1e-3, mean_total_ms), 2),
        },
        "false_positive_examples": saved_fp_examples,
        "false_negative_examples": saved_fn_examples,
        "total_fp_candidate_frames": int(len(fp_candidates)),
        "total_fn_candidate_frames": int(len(fn_candidates)),
    }

    (report_dir / "nighttime_hazard_evaluation_metrics.json").write_text(
        json.dumps(metrics, indent=2), encoding="utf-8"
    )
    _write_markdown_report(metrics, report_dir / "nighttime_hazard_evaluation_report.md")
    return metrics


def _write_markdown_report(metrics: dict[str, Any], out_path: Path) -> None:
    lat = metrics["cpu_latency_ms"]
    ds = metrics["dataset"]
    cond = metrics["image_condition_summary"]

    lines = [
        "# Blackspot Zero — Nighttime Hazard Detection Baseline Evaluation",
        "",
        f"**Timestamp (UTC):** `{metrics['timestamp_utc']}`  ",
        f"**Dataset:** `{ds['name']}` (`{ds['num_images_evaluated']}` images)  ",
        f"**Model:** `{metrics['model']['name']}` (`trained_on_acdc: false`, `device: cpu`, `imgsz={metrics['model']['imgsz']}`)  ",
        f"**CPU:** `{metrics['model']['cpu_info']}`",
        "",
        "---",
        "",
        "## 1. Provenance & Official Instance Metrics Status",
        "",
        "- **Official ACDC `gt_detection` COCO JSONs:** **Not available** in workspace or `D:\\Downloads\\gt trainval`.",
        "- **`D:\\Downloads\\gt trainval` Contents:** Pixel-level Cityscapes semantic segmentation masks (`*_gt_labelIds.png`) for `train` (`400`) and `val` (`106`); `test` (`500`) GT is withheld by the official ACDC benchmark.",
        "- **Instance Bounding Boxes Fabricated?** **No.** Adjacent cars/pedestrians merge in semantic masks, so boxes were never synthesized.",
        "- **Existing Pothole Model Modified?** **No.** `models/pothole/pothole_detector.*` remains untouched.",
        "",
        "| Official Instance Metric | Value | Status |",
        "| :--- | :--- | :--- |",
        "| Precision | `N/A` | Unavailable (no instance bbox GT JSON) |",
        "| Recall | `N/A` | Unavailable (no instance bbox GT JSON) |",
        "| mAP@50 | `N/A` | Unavailable (no instance bbox GT JSON) |",
        "| mAP@50-95 | `N/A` | Unavailable (no instance bbox GT JSON) |",
        "",
        "---",
        "",
        "## 2. Semantic-Mask-Backed Nighttime Audit (`ACDC night/val`, `106` Images)",
        "",
        "Per-class audit comparing **pretrained COCO YOLOv8n** predictions against verified Cityscapes `*_gt_labelIds.png` masks (`presence >= 400 px`, `box mask hit >= 10%` of predicted box area).",
        "",
        "> **Note:** These are *audit proxies* for semantic presence and false-positive localization—**not** official COCO instance-level mAP.",
        "",
        "| Class | GT Imgs | Img TP | Img FP | Img FN | Img Prec | Img Rec | Pred Boxes | Mask Hit (`>=10%`) | Box/Mask Prec | Mean Conf |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cls_name, d in metrics["semantic_mask_audit_per_class"].items():
        ip = f"{d['image_level_presence_precision']:.3f}" if d["image_level_presence_precision"] is not None else "—"
        ir = f"{d['image_level_presence_recall']:.3f}" if d["image_level_presence_recall"] is not None else "—"
        bp = f"{d['box_over_mask_precision_proxy']:.3f}" if d["box_over_mask_precision_proxy"] is not None else "—"
        mc = f"{d['mean_confidence']:.3f}" if d["mean_confidence"] is not None else "—"
        lines.append(
            f"| `{cls_name}` | {d['gt_images_present']} | {d['image_level_tp']} | {d['image_level_fp']} | "
            f"{d['image_level_fn']} | {ip} | {ir} | {d['predicted_boxes']} | {d['boxes_hitting_mask_ge10pct']} | {bp} | {mc} |"
        )

    lines += [
        "",
        "---",
        "",
        "## 3. Image Condition & CPU Latency Summary",
        "",
        f"- **Night/Val Luminance:** mean `{cond['mean_luminance_avg']}/255` (range `{cond['mean_luminance_min']}–{cond['mean_luminance_max']}`), mean low-visibility score `{cond['low_visibility_score_avg']}`.",
        f"- **Total CPU Latency (OpenCV screening + YOLOv8n-640):** mean **`{lat['total_mean_ms']} ms`**, median `{lat['total_median_ms']} ms`, P95 `{lat['total_p95_ms']} ms` (**`{lat['effective_fps']} FPS`**).",
        f"  - Visibility screening: `{lat['visibility_screening_mean_ms']} ms`",
        f"  - YOLOv8n object detection: `{lat['object_detection_mean_ms']} ms`",
        "",
        "---",
        "",
        "## 4. False-Positive & False-Negative Examples",
        "",
        f"- **Frames with low-overlap (`<10%` mask hit) boxes (FP candidates):** `{metrics['total_fp_candidate_frames']}`",
    ]
    for ex in metrics["false_positive_examples"]:
        lines.append(
            f"  - `{ex['filename']}` (lum=`{ex['mean_luminance']}`, labels=`{ex['fp_labels']}`, worst_conf=`{ex['worst_fp_conf']}`) -> `{ex['annotated_image']}`"
        )
    lines.append(f"- **Frames with substantial missed road users (`>=3,000 px`, FN candidates):** `{metrics['total_fn_candidate_frames']}`")
    for ex in metrics["false_negative_examples"]:
        lines.append(
            f"  - `{ex['filename']}` (lum=`{ex['mean_luminance']}`, missed=`{ex['missed_classes_px']}`) -> `{ex['annotated_image']}`"
        )

    lines += [
        "",
        "---",
        "",
        "## 5. Plan for Collecting & Annotating Indian Nighttime Road Images",
        "",
        "Because ACDC represents European (Swiss) urban/highway scenes and lacks instance-level Indian rural hazards (potholes, stray cattle, unlit auto-rickshaws, faded signage), the next data milestone is:",
        "",
        "1. **Capture Scope (Tamil Nadu rural & highway corridors):**",
        "   - Target `1,500–2,500` frames across `30+` distinct video sessions (dry night, unlit rural stretches, rain glare, foggy ghats, oncoming high-beam glare).",
        "   - Mount 1080p dashcam at consistent windshield height; record GPS coordinates + timestamp metadata.",
        "2. **Annotation Taxonomy (YOLO / COCO instance bboxes):**",
        "   - Road users: `person`, `bicycle`, `two_wheeler` (motorcycle/scooter), `auto_rickshaw`, `car`, `bus`, `truck`.",
        "   - Rural hazards: `pothole`, `cattle_animal`, `dog`, `unmarked_speed_breaker`, `barricade_debris`, `faded_sign`.",
        "3. **Leak-Free Split Policy:**",
        "   - Group strictly by **video session ID and district** (`70%` train / `15%` val / `15%` test) with `0` session overlap and `0` MD5 overlap.",
        "4. **Quality Assurance:**",
        "   - Double-annotate `10%` of frames to track inter-annotator IoU (`>= 0.70` target).",
        "   - Explicitly tag `occluded`, `headlight_glare`, and `low_contrast` flags instead of discarding hard frames.",
        "5. **Fine-Tuning & Promotion Gate:**",
        "   - Train separately on a GPU (`imgsz=640`, early stopping, seed=42), evaluate **once** on the held-out Indian nighttime test set, and export ONNX/OpenVINO only if nighttime recall & precision beat this pretrained baseline.",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate pretrained COCO YOLOv8n on ACDC night/val.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_NIGHT_MANIFEST)
    parser.add_argument("--model", type=Path, default=DEFAULT_PRETRAINED_YOLO_PATH)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()
    out = run_nighttime_baseline_evaluation(
        manifest_path=args.manifest,
        model_path=args.model,
        report_dir=args.report_dir,
        conf_threshold=args.conf,
        imgsz=args.imgsz,
    )
    print(json.dumps(out["cpu_latency_ms"], indent=2))
    print(json.dumps(out["semantic_mask_audit_per_class"], indent=2))
