# Blackspot Zero — Model & Vision Audit (`MODEL_STATUS.md`)

---

## 1. Pothole Detection Model

### Live model (since 2026-12-25): YOLOv12n
- **Files:** `models/pothole/pothole_detector.pt` (15,939,016 bytes) and `pothole_detector.onnx` (10,521,751 bytes; input `[1, 3, 640, 640]`, output `[1, 5, 8400]`). The backend loads the ONNX file.
- **Validation (from the training record in the checkpoint):** precision `0.859`, recall `0.759`, mAP@50 `0.860`, mAP@50-95 `0.573`.
- **Limits:** these are the training set's own validation photos (`Pothole.yolov8`, not in this repo). On 662 Indian dashcam photos (BharatPotHole raw test split, `conf=0.25`, `IoU=0.5`) it reached precision `0.241` and recall `0.043`; the earlier baseline got `0.731` and `0.050` on the same photos. It needs training on Indian road photos. It gave a false pothole on one of six ACDC night samples.

Everything below describes the earlier YOLOv8n baseline, kept at `runs/pothole/yolov8n_baseline_e2_sz320/weights/best.pt`.

### Files & Architecture
- **Config:** `src/vision/pothole_config.yaml` (`dataset=BharatPotHole`, `nc=1`, `names=["pothole"]`, `architecture=yolov8n`, `pretrained_weights=yolov8n.pt`, `device=cpu`, `seed=42`).
- **Training/Export:** `src/vision/train_pothole.py` (`verify_split_integrity`, `_set_deterministic_seed`, `train_and_export`).
- **Evaluation:** `src/vision/evaluate_pothole.py` (`_box_iou_xyxy`, `_compute_onnx_confusion_matrix`, `_save_confusion_matrix_plot`, `evaluate_on_test_split`).
- **Inference:** `src/vision/pothole_detector.py` (`PotholeDetectorService`, `BoundingBoxDetection`, `PotholeDetectionResult`, `LatencyBenchmarkResult`).

### Checkpoints & Training Logs
- **Base weights:** `yolov8n.pt` (6,549,796 bytes, repo root).
- **Exported artifacts (`models/pothole/`):**
  - `pothole_detector.pt` (6,460,586 bytes)
  - `pothole_detector.onnx` (12,620,189 bytes; input `images: [1, 3, 320, 320] float32`, output `output0: [1, 5, 2100] float32`)
  - `model_metadata.json` (`mode="baseline"`, `epochs=2`, `imgsz=320`, `batch=16`, `fraction=1.0`, `seed=42`, `device="cpu"`, `timestamp_utc="2026-12-16T10:11:26.152615Z"`)
- **Run logs (`runs/pothole/`):**
  - `yolov8n_dev_e1_sz320/`: 1 epoch, `fraction=0.1`, `mAP50=0`, `mAP50-95=0`, `val/cls_loss=1658.37`.
  - `yolov8n_baseline_e2_sz320/`: 2 epochs, `fraction=1.0`. Epoch 2 val: `precision=0.08241`, `recall=0.04167`, `mAP50=0.01873`, `mAP50-95=0.0068`.

### Test Evaluation (`reports/pothole/test_evaluation_report.json`)
Evaluated on untouched `test` split (1,185 images, 47 sessions) using `pothole_detector.pt` (`imgsz=320`, `conf=0.001`, `iou=0.60`):
- **Precision:** `0.103` | **Recall:** `0.0797` | **mAP@50:** `0.0335` | **mAP@50-95:** `0.0095`
- **ONNX Confusion Matrix (`conf=0.08`, `iou=0.45`):** `TP=81`, `FP=511`, `FN=986` (`reports/pothole/confusion_matrix.png`).
- **CPU Latency (ONNX, 30 images):** Mean `11.49 ms` (`87.06 FPS`), P95 `12.57 ms`.

### Issues
- **[CRITICAL] Severely Undertrained:** 2 CPU epochs at `imgsz=320` is insufficient; at runtime `conf_threshold=0.25`, recall is near zero.
- **[LOW] Evaluation Config Drift:** `evaluate_pothole.py` uses `eval_cfg.get("cm_conf_threshold", 0.08)`, which is missing from `pothole_config.yaml`, and hardcodes `iou_threshold=0.45`.
- **[LOW] Artifact Hygiene:** Empty `runs/detect/val`, `val-2`, `val-3`, `val-4` directories remain.

---

## 2. Weather & Visibility Classifier (Random Forest)

### Files & Artifacts
- **Checkpoint:** `models/visibility/weather_classifier.joblib` (722,751 bytes) — dict bundle `['pipeline', 'model_name', 'feature_columns', 'classes', 'seed']` with `RandomForestClassifier(n_estimators=200, max_depth=10, random_state=42)`.
- **Metadata:** `models/visibility/model_metadata.json` (`dataset="IndiaScene365 (MD5-deduplicated)"`, `classes=["clear", "foggy", "rainy"]`).
- **Training:** `src/vision/visibility_classifier.py` (`train_and_evaluate_visibility`, `verify_indiascene_leakage`, `resolve_verified_source_labels`).
- **Runtime Inference:** `src/vision/inference.py` (`VisibilityInferenceService`) + `src/vision/image_quality.py` (`extract_image_quality_features`, 15 OpenCV features at `640x360`).

### Evaluation (`reports/visibility/visibility_evaluation_report.json`)
- **Validation (110 images):** `random_forest` selected (`val_macro_f1=1.0`, `val_accuracy=1.0`) over `gradient_boosting` (`0.9908`) and `logistic_regression` (`0.9816`).
- **Test Split (111 images, MD5-deduplicated):** Accuracy `0.991`, Macro F1 `0.991` (`clear=1.0`, `foggy=0.9722`, `rainy=1.0`).
- **Cross-Source Check (`Train A/B -> Test A/B`):** Macro F1 drops to **`0.8603`**, with **`foggy` recall = `0.5556`**.

### Issues
- **[CRITICAL] Unused in Backend:** `backend/services/vision_service.py` never loads `weather_classifier.joblib` or `VisibilityInferenceService`; it uses heuristic `VisibilityAnalyzerService` (`src/vision/visibility_analyzer.py`), whose thresholds (`dark_channel_mean >= 0.42 and michelson_contrast < 0.65`) fail on typical IndiaScene365 fog images (`dark_channel_mean ~ 0.2226`, `michelson_contrast ~ 0.9942`).
- **[HIGH] Cross-Source Generalization Drop:** `0.991` -> `0.8603` macro-F1 (`foggy` recall `0.5556`) indicates overfitting to source video/folder characteristics.

---

## 3. Nighttime Processing & ACDC Status

### ACDC Metadata & Image Availability
- `gt_detection/` is **not** in the repository (`src/preprocessing/config.py` points to `C:\Users\Sriram.S\Downloads\DataSet\gt_detection`).
- `data/processed/audits/gt_detection_summary.json` records `status: "METADATA_ONLY_MISSING_IMAGES"` (`800` train / `203` val / `500` test refs, including `378` `night` refs, **0 actual image files**).

### Conflicting OpenCV Visibility Implementations
1. **ML + Anti-Fabrication (`src/vision/image_quality.py` + `inference.py`):** Sets `lighting=LightingCondition.UNKNOWN` unless `verified_dataset` & `verified_source_id` are provided; refuses to infer `night` from brightness (`is_brightness_certified_visibility=False`).
2. **Heuristic (`src/vision/visibility_analyzer.py` — active in backend):** Infers `"night"` directly from `mean_luminance < 65.0` and adds `darkness_penalty` to `low_visibility_index`, duplicating feature extraction with different math.

### Issues
- **[CRITICAL] Zero Nighttime Training/Eval Data:** Both `IndiaScene365` (100% `day`) and `BharatPotHole` lack nighttime validation; `ACDC` images are absent.
- **[HIGH] Conflicting Visibility Logic:** `VisibilityAnalyzerService` contradicts `image_quality.py` / `inference.py` and duplicates OpenCV feature extraction.
