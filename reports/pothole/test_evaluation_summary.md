# Blackspot Zero — Pothole Detection Test Evaluation Report

- **Dataset:** BharatPotHole (CC BY 4.0) — untouched `test` split (`1185` images, `47` video sessions, `0` session/MD5 overlap)
- **Model:** `yolov8n` (AGPL-3.0 (Ultralytics)), `imgsz=320`, `device=cpu`
- **Deployable Inference Format:** `onnx` (`pothole_detector.onnx`)

## Detection Metrics (Test Split)

| Metric | Value |
| :--- | ---: |
| Precision | 0.1030 |
| Recall | 0.0797 |
| mAP@50 | 0.0335 |
| mAP@50-95 | 0.0095 |

## CPU Inference Latency

- **Mean:** 11.49 ms (87.06 FPS)
- **Median:** 11.35 ms
- **P95:** 12.57 ms

Confusion matrix saved to `reports\pothole\confusion_matrix.png`.
