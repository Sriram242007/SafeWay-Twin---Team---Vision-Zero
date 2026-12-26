"""Evaluation script for Blackspot Zero pothole detector on the untouched test split."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .pothole_detector import DEFAULT_CONFIG_PATH, PROJECT_ROOT, PotholeDetectorService, load_vision_config
from .train_pothole import verify_split_integrity


def _box_iou_xyxy(a: list[float], b: list[float]) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def _compute_onnx_confusion_matrix(
    detector: PotholeDetectorService,
    test_images_dir: Path,
    test_labels_dir: Path,
    conf_threshold: float = 0.08,
    iou_threshold: float = 0.45,
) -> np.ndarray:
    """Compute 2x2 [pothole, background] confusion matrix on the test split using ONNX CPU inference."""
    tp = 0
    fp = 0
    fn = 0
    for img_path in sorted(test_images_dir.glob("*.jpg")):
        res = detector.detect_image(img_path, conf_threshold=conf_threshold, iou_threshold=0.45)
        w, h = res.image_width, res.image_height

        lbl_path = test_labels_dir / f"{img_path.stem}.txt"
        gt_boxes: list[list[float]] = []
        if lbl_path.exists():
            for line in lbl_path.read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if len(parts) == 5:
                    xc, yc, bw, bh = [float(v) for v in parts[1:]]
                    gt_boxes.append([(xc - bw / 2) * w, (yc - bh / 2) * h, (xc + bw / 2) * w, (yc + bh / 2) * h])

        matched_gt: set[int] = set()
        for det in res.hazards:
            best_iou = 0.0
            best_idx = -1
            for gi, gt in enumerate(gt_boxes):
                if gi in matched_gt:
                    continue
                iou = _box_iou_xyxy(det.bbox_xyxy_px, gt)
                if iou > best_iou:
                    best_iou = iou
                    best_idx = gi
            if best_iou >= iou_threshold and best_idx >= 0:
                tp += 1
                matched_gt.add(best_idx)
            else:
                fp += 1
        fn += len(gt_boxes) - len(matched_gt)

    # Rows = Predicted [pothole, background], Cols = True [pothole, background]
    return np.array([[tp, fp], [fn, 0]], dtype=int)


def _save_confusion_matrix_plot(matrix: np.ndarray, class_names: list[str], out_png: Path) -> None:
    labels = [*class_names, "background"]
    fig, ax = plt.subplots(figsize=(5.5, 4.5), dpi=150)
    im = ax.imshow(matrix, interpolation="nearest", cmap="Blues")
    ax.figure.colorbar(im, ax=ax)
    ax.set(
        xticks=np.arange(len(labels)),
        yticks=np.arange(len(labels)),
        xticklabels=labels,
        yticklabels=labels,
        ylabel="Predicted",
        xlabel="True",
        title="Pothole Detector Confusion Matrix (Test Split)",
    )
    thresh = matrix.max() / 2.0 if matrix.size > 0 else 0.0
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            val = int(matrix[i, j])
            ax.text(
                j,
                i,
                f"{val}",
                ha="center",
                va="center",
                color="white" if val > thresh else "black",
            )
    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png)
    plt.close(fig)


def evaluate_on_test_split(
    model_path: Optional[Path | str] = None,
    config_path: Path | str = DEFAULT_CONFIG_PATH,
    latency_sample_size: int = 30,
) -> dict[str, Any]:
    """Evaluate exported detector on the untouched test split and measure CPU latency."""
    from ultralytics import YOLO

    cfg = load_vision_config(config_path)
    split_stats = verify_split_integrity(cfg)

    eval_cfg = cfg["evaluation"]
    exp_cfg = cfg["export"]
    ds_cfg = cfg["dataset"]

    pt_path = Path(model_path) if model_path is not None else PROJECT_ROOT / exp_cfg["exported_pt_path"]
    onnx_path = PROJECT_ROOT / exp_cfg["exported_onnx_path"]
    if not pt_path.exists():
        raise FileNotFoundError(f"Model weights not found at {pt_path}. Run train_pothole.py first.")

    data_yaml_path = PROJECT_ROOT / ds_cfg["data_yaml"]
    imgsz = int(exp_cfg.get("imgsz", 416))

    yolo = YOLO(str(pt_path))
    metrics = yolo.val(
        data=str(data_yaml_path),
        split=str(eval_cfg["test_split"]),
        imgsz=imgsz,
        batch=int(eval_cfg["batch"]),
        conf=float(eval_cfg["conf_threshold"]),
        iou=float(eval_cfg["iou_threshold"]),
        device="cpu",
        workers=0,
        plots=False,
        verbose=False,
    )

    precision = float(metrics.box.mp)
    recall = float(metrics.box.mr)
    map50 = float(metrics.box.map50)
    map50_95 = float(metrics.box.map)

    # Measure CPU image inference latency & compute confusion matrix using deployable ONNX service
    test_images_dir = PROJECT_ROOT / ds_cfg["root_dir"] / "test" / "images"
    test_labels_dir = PROJECT_ROOT / ds_cfg["root_dir"] / "test" / "labels"
    sample_images = sorted(test_images_dir.glob("*.jpg"))[: max(5, latency_sample_size)]
    infer_model_path = onnx_path if onnx_path.exists() else pt_path
    detector = PotholeDetectorService(model_path=infer_model_path, config_path=config_path)
    latency_stats = detector.benchmark_latency(sample_images, warmup_runs=3)

    cm_conf = float(eval_cfg.get("cm_conf_threshold", 0.08))
    cm_matrix = _compute_onnx_confusion_matrix(
        detector=detector,
        test_images_dir=test_images_dir,
        test_labels_dir=test_labels_dir,
        conf_threshold=cm_conf,
        iou_threshold=0.45,
    )

    cm_png = PROJECT_ROOT / eval_cfg["confusion_matrix_png"]
    _save_confusion_matrix_plot(cm_matrix, list(ds_cfg["class_names"]), cm_png)

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "dataset": {
            "name": ds_cfg["name"],
            "license": ds_cfg["license"],
            "split_evaluated": eval_cfg["test_split"],
            "split_integrity": split_stats,
        },
        "model": {
            "architecture": cfg["model"]["architecture"],
            "license": cfg["model"]["license"],
            "evaluated_weights": str(pt_path.relative_to(PROJECT_ROOT)),
            "deployable_onnx": str(onnx_path.relative_to(PROJECT_ROOT)) if onnx_path.exists() else None,
            "imgsz": imgsz,
            "device": "cpu",
        },
        "metrics": {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "mAP50": round(map50, 4),
            "mAP50_95": round(map50_95, 4),
        },
        "confusion_matrix": {
            "labels": [*ds_cfg["class_names"], "background"],
            "matrix": cm_matrix.tolist(),
            "tp": int(cm_matrix[0, 0]) if cm_matrix.shape == (2, 2) else None,
            "fp_background": int(cm_matrix[0, 1]) if cm_matrix.shape == (2, 2) else None,
            "fn_missed_pothole": int(cm_matrix[1, 0]) if cm_matrix.shape == (2, 2) else None,
            "plot_path": str(cm_png.relative_to(PROJECT_ROOT)),
        },
        "cpu_inference_latency": latency_stats.model_dump(mode="json"),
    }

    report_json = PROJECT_ROOT / eval_cfg["report_json"]
    report_md = PROJECT_ROOT / eval_cfg["report_md"]
    report_json.parent.mkdir(parents=True, exist_ok=True)
    report_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    md_lines = [
        "# Blackspot Zero — Pothole Detection Test Evaluation Report",
        "",
        f"- **Dataset:** {ds_cfg['name']} ({ds_cfg['license']}) — untouched `test` split (`{split_stats['test_images']}` images, `{split_stats['test_sessions']}` video sessions, `0` session/MD5 overlap)",
        f"- **Model:** `{cfg['model']['architecture']}` ({cfg['model']['license']}), `imgsz={imgsz}`, `device=cpu`",
        f"- **Deployable Inference Format:** `{latency_stats.model_format}` (`{infer_model_path.name}`)",
        "",
        "## Detection Metrics (Test Split)",
        "",
        "| Metric | Value |",
        "| :--- | ---: |",
        f"| Precision | {precision:.4f} |",
        f"| Recall | {recall:.4f} |",
        f"| mAP@50 | {map50:.4f} |",
        f"| mAP@50-95 | {map50_95:.4f} |",
        "",
        "## CPU Inference Latency",
        "",
        f"- **Mean:** {latency_stats.mean_ms:.2f} ms ({latency_stats.fps:.2f} FPS)",
        f"- **Median:** {latency_stats.median_ms:.2f} ms",
        f"- **P95:** {latency_stats.p95_ms:.2f} ms",
        "",
        f"Confusion matrix saved to `{cm_png.relative_to(PROJECT_ROOT)}`.",
    ]
    report_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate Blackspot Zero pothole detector on untouched test split.")
    parser.add_argument("--model", default=None, help="Optional path to .pt weights.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    parser.add_argument("--latency-samples", type=int, default=30)
    args = parser.parse_args()

    res = evaluate_on_test_split(
        model_path=args.model,
        config_path=args.config,
        latency_sample_size=args.latency_samples,
    )
    print(json.dumps(res, indent=2))
