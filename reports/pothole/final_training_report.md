# RoadGuard AI (SafeWay Twin) — Pothole Detection Improvement Report

**Date:** 2026-12-18  
**Architecture:** YOLOv8n (`yolov8n.pt` COCO-pretrained)  
**Dataset:** BharatPotHole (`6,988` unique images, `11,539` bounding boxes, video-session-grouped leak-free splits)  
**Hardware:** 13th Gen Intel Core i5-13420H (12 logical cores, CPU-only; `torch.cuda.is_available() == False`)  
**Production Safety:** Previous production checkpoints (`models/pothole/pothole_detector.pt` and `models/pothole/pothole_detector.onnx`) were **preserved untouched**. Candidate checkpoints were saved independently under `models/pothole/candidates/`.

---

## 1. Annotation Validation & Data Quality Audit

All `6,988` images and `6,988` label files across `train`, `val`, and `test` were audited without modifying any annotations:

| Split | Images | Label Files | Missing / Orphan Labels | Empty Annotations (Backgrounds) | Total Boxes | Invalid Boxes | Class IDs |
|---|---:|---:|---:|---:|---:|---:|---|
| `train` | 4,735 | 4,735 | 0 / 0 | 1,766 (37.3%) | 9,560 | 0 | `{0: 9560}` |
| `val` | 1,068 | 1,068 | 0 / 0 | 463 (43.4%) | 912 | 0 | `{0: 912}` |
| `test` | 1,185 | 1,185 | 0 / 0 | 649 (54.8%) | 1,067 | 0 | `{0: 1067}` |
| **Total** | **6,988** | **6,988** | **0 / 0** | **2,878 (41.2%)** | **11,539** | **0** | **`{0: 11539}`** |

### Key Data Quality Findings
- **`data.yaml` & Mapping:** Valid (`nc: 1`, `names: ['pothole']`), 100% 1:1 image-to-label stem mapping, all images `640x640`, zero unreadable images, zero out-of-bounds or malformed boxes.
- **Extreme Small-Object Dominance (Primary Accuracy Bottleneck):**
  - `89.7%` of `train` boxes (`8,575 / 9,560`), `88.4%` of `val` boxes (`806 / 912`), and `86.4%` of `test` boxes (`922 / 1,067`) occupy **< 1% of image area**.
  - `42.4%` of `train` boxes (`4,057 / 9,560`) have width or height **< 16 px** at native `640x640` (median box size in `train`: `38.2 x 19.0 px`). When downscaled to `320x320`, these become `< 8 px`, making them near-subpixel for YOLOv8n's `P3/8` stride.
- **Difficult Examples Identified:**
  - `26` crowded training frames with `> 20` boxes (up to `50` boxes/image).
  - Sub-4px micro-annotations (down to `0.5 x 0.5 px` in `train`) and high-aspect-ratio linear cracks/ruts (`AR > 10.0`).
  - High background-only ratio in `test` (`54.8%` empty frames vs `37.3%` in `train`).

---

## 2. Training Configuration & 320 vs 640 Comparison

Because no CUDA GPU is available locally (`CUDA: False`), we avoided multi-hour/multi-day CPU training and benchmarked `320` vs `640` throughput before running bounded, reproducible (`seed=42`) experiments strictly on `train` (with `val` used solely for checkpoint selection):

| Experiment | Mode | `imgsz` | `fraction` | Epochs | Wall Time | Best Val `mAP50` | Best Val `mAP50-95` |
|---|---|---:|---:|---:|---:|---:|---:|
| Previous Baseline | `baseline` | 320 | 1.00 | 2 | ~13m 00s | 0.01873 | 0.00680 |
| 640px Bounded Comparison | `improved_cpu_640` | 640 | 0.15 | 2 | 12m 30s | 0.00000 | 0.00000 |
| **Selected Candidate** | **`improved_cpu_320`** | **320** | **1.00** | **5 (best @ 4)** | **37m 31s** | **0.04942** | **0.01619** |

- **Why `improved_cpu_640` scored ~0 in 2 epochs @ 15%:** At `640x640`, CPU training is ~3.1x slower per image (`355.9s` vs `115.3s` for 10% 1-epoch benchmark), so 2 epochs at `15%` equals only `0.3` full-dataset passes — far too few gradient updates to converge. Full 30-epoch `640x640` training on CPU would require ~41 hours.
- **Why `improved_cpu_320` improved significantly:** Training on `100%` of `train` for `5` epochs with `cos_lr=True`, `warmup_epochs=1.0`, reduced `mosaic=0.5`, `scale=0.2`, and `patience=3` allowed the detector to converge smoothly, peaking at **Epoch 4** (`val` P=`0.1236`, R=`0.1415`, mAP50=`0.0494`, mAP50-95=`0.0162`).
- **Cloud GPU Config Prepared:** `src/vision/pothole_config.yaml` includes `improved_gpu_640` (`epochs=30`, `imgsz=640`, `patience=8`, `cos_lr=True`, `mosaic=0.3`, `scale=0.2`, `seed=42`) ready for immediate execution when a GPU is attached.

---

## 3. Held-Out Test Set Evaluation (Single Evaluation)

The validation-selected checkpoint (`models/pothole/candidates/yolov8n_improved_cpu_320_e5_sz320/pothole_detector.pt`, Epoch 4) was evaluated **once** on the untouched `test` split (`1,185` images, `1,067` ground-truth potholes) using identical protocol (`imgsz=320`, `conf=0.001`, `iou=0.60`):

| Metric | Baseline (`baseline_e2_sz320`) | Candidate (`improved_cpu_320`, Ep 4) | Absolute Delta | Relative Gain |
|---|---:|---:|---:|---:|
| **Precision** | 10.30% | **16.55%** | +6.25 pp | **+60.64%** |
| **Recall** | 7.97% | **13.21%** | +5.24 pp | **+65.80%** |
| **mAP50** | 3.35% | **6.46%** | +3.11 pp | **+92.88%** |
| **mAP50-95** | 0.95% | **2.01%** | +1.06 pp | **+111.05%** |

### Per-Class Detection Metrics (`test` split)
- **Class `0` (`pothole`):** Precision = `16.55%`, Recall = `13.21%`, mAP50 = `6.46%`, mAP50-95 = `2.01%`.

### Confusion Matrix (ONNX CPU Inference @ `conf=0.08`, `iou=0.45`)
Saved to `reports/pothole/final_confusion_matrix.png`:
- **True Positives (TP):** `215` (vs `81` baseline — **2.65x more potholes detected**)
- **False Positives (Background FP):** `1,478` (vs `511` baseline at low `conf=0.08` operating point)
- **False Negatives (Missed Potholes):** `852` (vs `986` baseline)

---

## 4. Deployment & Intel CPU Inference Benchmark

- **Exported Format:** ONNX (`opset=12`, `imgsz=320`, `12.04 MB`) at `models/pothole/candidates/yolov8n_improved_cpu_320_e5_sz320/pothole_detector.onnx`.
- **Runtime:** `onnxruntime 1.32.0` (`CPUExecutionProvider`) via `PotholeDetectorService` (`openvino` package is not installed in `.venv`).
- **Intel CPU Latency (`13th Gen Intel Core i5-13420H`, 30 test images, 3 warmup runs):**
  - **Mean:** `15.68 ms` (**63.76 FPS**)
  - **Median:** `15.59 ms`
  - **P95:** `16.50 ms`
  - **Min / Max:** `14.29 ms` / `21.01 ms`

---

## 5. Next Steps for Production Accuracy

To push `mAP50` from `6.46%` into production-grade territory (`> 40%`), run the prepared `improved_gpu_640` config on a cloud GPU:
```bash
python -m src.vision.train_pothole --mode improved_gpu_640
```
Training at native `640x640` for `30` epochs on GPU preserves the `<16 px` potholes that `320x320` downscaling discards while avoiding multi-day CPU runs.
