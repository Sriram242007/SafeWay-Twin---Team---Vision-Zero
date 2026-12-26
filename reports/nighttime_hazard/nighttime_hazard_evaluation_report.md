# Blackspot Zero — Nighttime Hazard Detection Baseline Evaluation

**Timestamp (UTC):** `2026-12-19T05:10:09.537051Z`  
**Dataset:** `ACDC night/val (official geographical split)` (`106` images)  
**Model:** `yolov8n (COCO-80 pretrained baseline)` (`trained_on_acdc: false`, `device: cpu`, `imgsz=640`)  
**CPU:** `AMD64 Family 23 Model 24 Stepping 1, AuthenticAMD`

---

## 1. Provenance & Official Instance Metrics Status

- **Official ACDC `gt_detection` COCO JSONs:** **Not available** in workspace or `D:\Downloads\gt trainval`.
- **`D:\Downloads\gt trainval` Contents:** Pixel-level Cityscapes semantic segmentation masks (`*_gt_labelIds.png`) for `train` (`400`) and `val` (`106`); `test` (`500`) GT is withheld by the official ACDC benchmark.
- **Instance Bounding Boxes Fabricated?** **No.** Adjacent cars/pedestrians merge in semantic masks, so boxes were never synthesized.
- **Existing Pothole Model Modified?** **No.** `models/pothole/pothole_detector.*` remains untouched.

| Official Instance Metric | Value | Status |
| :--- | :--- | :--- |
| Precision | `N/A` | Unavailable (no instance bbox GT JSON) |
| Recall | `N/A` | Unavailable (no instance bbox GT JSON) |
| mAP@50 | `N/A` | Unavailable (no instance bbox GT JSON) |
| mAP@50-95 | `N/A` | Unavailable (no instance bbox GT JSON) |

---

## 2. Semantic-Mask-Backed Nighttime Audit (`ACDC night/val`, `106` Images)

Per-class audit comparing **pretrained COCO YOLOv8n** predictions against verified Cityscapes `*_gt_labelIds.png` masks (`presence >= 400 px`, `box mask hit >= 10%` of predicted box area).

> **Note:** These are *audit proxies* for semantic presence and false-positive localization—**not** official COCO instance-level mAP.

| Class | GT Imgs | Img TP | Img FP | Img FN | Img Prec | Img Rec | Pred Boxes | Mask Hit (`>=10%`) | Box/Mask Prec | Mean Conf |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `person` | 56 | 19 | 5 | 37 | 0.792 | 0.339 | 38 | 30 | 0.789 | 0.480 |
| `bicycle` | 26 | 2 | 0 | 24 | 1.000 | 0.077 | 2 | 2 | 1.000 | 0.355 |
| `car` | 88 | 64 | 2 | 24 | 0.970 | 0.727 | 116 | 98 | 0.845 | 0.463 |
| `motorcycle` | 13 | 0 | 1 | 13 | 0.000 | 0.000 | 1 | 0 | 0.000 | 0.386 |
| `bus` | 0 | 0 | 4 | 0 | 0.000 | — | 4 | 0 | 0.000 | 0.554 |
| `truck` | 7 | 1 | 3 | 6 | 0.250 | 0.143 | 4 | 1 | 0.250 | 0.418 |
| `train` | 20 | 7 | 3 | 13 | 0.700 | 0.350 | 10 | 7 | 0.700 | 0.606 |
| `traffic light` | 16 | 6 | 8 | 10 | 0.429 | 0.375 | 24 | 13 | 0.542 | 0.418 |
| `stop sign` | 95 | 1 | 0 | 94 | 1.000 | 0.011 | 1 | 1 | 1.000 | 0.392 |

---

## 3. Image Condition & CPU Latency Summary

- **Night/Val Luminance:** mean `41.6/255` (range `11.43–75.99`), mean low-visibility score `0.2923`.
- **Total CPU Latency (OpenCV screening + YOLOv8n-640):** mean **`951.91 ms`**, median `570.51 ms`, P95 `3251.59 ms` (**`1.05 FPS`**).
  - Visibility screening: `128.85 ms`
  - YOLOv8n object detection: `816.45 ms`

---

## 4. False-Positive & False-Negative Examples

- **Frames with low-overlap (`<10%` mask hit) boxes (FP candidates):** `39`
  - `GOPR0356_frame_000488_rgb_anon.png` (lum=`31.052`, labels=`['person', 'person', 'person']`, worst_conf=`0.4401`) -> `D:\Road Safety Hackathon\SafeWay-Twin---Team---Vision-Zero\reports\nighttime_hazard\examples\fp_example_1_GOPR0356_frame_000488_rgb_anon.jpg`
  - `GOPR0351_frame_000124_rgb_anon.png` (lum=`54.251`, labels=`['bus', 'car']`, worst_conf=`0.8668`) -> `D:\Road Safety Hackathon\SafeWay-Twin---Team---Vision-Zero\reports\nighttime_hazard\examples\fp_example_2_GOPR0351_frame_000124_rgb_anon.jpg`
  - `GOPR0356_frame_000479_rgb_anon.png` (lum=`23.362`, labels=`['train', 'person']`, worst_conf=`0.7318`) -> `D:\Road Safety Hackathon\SafeWay-Twin---Team---Vision-Zero\reports\nighttime_hazard\examples\fp_example_3_GOPR0356_frame_000479_rgb_anon.jpg`
- **Frames with substantial missed road users (`>=3,000 px`, FN candidates):** `32`
  - `GOPR0351_frame_000141_rgb_anon.png` (lum=`46.288`, missed=`{'bicycle': 132914}`) -> `D:\Road Safety Hackathon\SafeWay-Twin---Team---Vision-Zero\reports\nighttime_hazard\examples\fn_example_1_GOPR0351_frame_000141_rgb_anon.jpg`
  - `GOPR0356_frame_000452_rgb_anon.png` (lum=`58.16`, missed=`{'person': 50560}`) -> `D:\Road Safety Hackathon\SafeWay-Twin---Team---Vision-Zero\reports\nighttime_hazard\examples\fn_example_2_GOPR0356_frame_000452_rgb_anon.jpg`
  - `GOPR0356_frame_000464_rgb_anon.png` (lum=`30.22`, missed=`{'person': 3621, 'bicycle': 31981, 'motorcycle': 4075}`) -> `D:\Road Safety Hackathon\SafeWay-Twin---Team---Vision-Zero\reports\nighttime_hazard\examples\fn_example_3_GOPR0356_frame_000464_rgb_anon.jpg`

---

## 5. Plan for Collecting & Annotating Indian Nighttime Road Images

Because ACDC represents European (Swiss) urban/highway scenes and lacks instance-level Indian rural hazards (potholes, stray cattle, unlit auto-rickshaws, faded signage), the next data milestone is:

1. **Capture Scope (Tamil Nadu rural & highway corridors):**
   - Target `1,500–2,500` frames across `30+` distinct video sessions (dry night, unlit rural stretches, rain glare, foggy ghats, oncoming high-beam glare).
   - Mount 1080p dashcam at consistent windshield height; record GPS coordinates + timestamp metadata.
2. **Annotation Taxonomy (YOLO / COCO instance bboxes):**
   - Road users: `person`, `bicycle`, `two_wheeler` (motorcycle/scooter), `auto_rickshaw`, `car`, `bus`, `truck`.
   - Rural hazards: `pothole`, `cattle_animal`, `dog`, `unmarked_speed_breaker`, `barricade_debris`, `faded_sign`.
3. **Leak-Free Split Policy:**
   - Group strictly by **video session ID and district** (`70%` train / `15%` val / `15%` test) with `0` session overlap and `0` MD5 overlap.
4. **Quality Assurance:**
   - Double-annotate `10%` of frames to track inter-annotator IoU (`>= 0.70` target).
   - Explicitly tag `occluded`, `headlight_glare`, and `low_contrast` flags instead of discarding hard frames.
5. **Fine-Tuning & Promotion Gate:**
   - Train separately on a GPU (`imgsz=640`, early stopping, seed=42), evaluate **once** on the held-out Indian nighttime test set, and export ONNX/OpenVINO only if nighttime recall & precision beat this pretrained baseline.
