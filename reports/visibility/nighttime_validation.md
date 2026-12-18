# RoadGuard AI (SafeWay Twin) — Nighttime & Low-Light Screening Validation

**Date:** 2026-12-18  
**ACDC Image Binaries:** Absent (`METADATA_ONLY_MISSING_IMAGES` — verified `0` ACDC image files in workspace)  
**Nighttime Classifier Trained:** None (no verified nighttime training image binaries exist; daytime `IndiaScene365` images are never relabeled as nighttime)

---

## 1. Dataset & Label Separation Audit

- **IndiaScene365 (`736` images):** All `736` images originate from `Day2Rainy/Day`, `Day2Rainy/Rainy`, and `Day2fog/foggy` and carry verified `lighting = "day"`. They are **never** treated as nighttime images.
- **ACDC (`gt_detection`):** Only JSON annotation metadata exists (`200` train, `53` val, `125` test `night/*` path references). No pixel binaries exist, so no nighttime classifier was trained.
- **Label Separation:** `LightingCondition` (`day` / `night` / `unknown`) is strictly separated from `WeatherClass` (`clear` / `foggy` / `rainy`) and from heuristic `NighttimeScreeningAssessment`.

---

## 2. OpenCV Nighttime Screening Design

Implemented in `src/vision/image_quality.py` (`compute_nighttime_screening_assessment`) and exposed as `VisibilityAssessmentResult.nighttime_screening` in `src/vision/inference.py`:

- **Indicators Computed:**
  - **Brightness:** `mean_luminance` (YCrCb Y-channel mean) and `p95_luminance`
  - **Contrast:** `michelson_contrast` and `rms_contrast`
  - **Sharpness:** `laplacian_var` and `sobel_edge_density`
  - **Low-Visibility Proxies:** `dark_channel_mean` and `low_visibility_index`
- **Screening Tiers:**
  - `likely_nighttime_or_low_light`: `mean_luminance < 60.0` and `p95_luminance < 160.0`
  - `borderline_low_light`: `60.0 <= mean_luminance < 80.0` (or `mean_luminance < 60.0` with `p95_luminance >= 160.0` glare)
  - `likely_daytime`: `mean_luminance >= 80.0`
- **Explicit Guardrails:** `is_verified_night_label = False`, `is_certified_visibility_measurement = False`. OpenCV brightness is never claimed as certified road visibility.

---

## 3. Validation on Actual Nighttime/Dusk vs Daytime Road Images (CPU)

Tested via `VisibilityInferenceService.assess_image()` on `BharatPotHole` test dashcam frames (including `2025-04-30 19:07` evening/nighttime frames) and `IndiaScene365` daytime test frames:

| Sample | Source / Timestamp | `lighting` (Verified) | `weather_class` (Separate) | `nighttime_screening` Status | `nighttime_risk_score` | `mean_luminance` | `rms_contrast` | `laplacian_var` | CPU Latency |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| `night_dashcam_1` | `20250430190719_...00042` | `unknown` | `foggy` (0.49) | **`likely_nighttime_or_low_light`** | 0.3519 | 44.24 | 0.1470 | 348.2 | 66.97 ms |
| `night_dashcam_2` | `20250430190719_...00044` | `unknown` | `foggy` (0.535) | **`likely_nighttime_or_low_light`** | 0.3167 | 48.98 | 0.1708 | 284.4 | 44.31 ms |
| `night_dashcam_3` | `20250430190719_...00097` | `unknown` | `rainy` (0.505) | **`likely_nighttime_or_low_light`** | 0.4617 | 38.55 | 0.1498 | 184.2 | 44.08 ms |
| `day_dashcam_1` | `20250404112203_...00002` | `unknown` | `clear` (0.895) | `likely_daytime` | 0.0000 | 124.52 | 0.2565 | 3569.5 | 44.58 ms |
| `indiascene_foggy` | `Day2fog/foggy/Test B` | `day` (verified) | `foggy` (1.00) | `likely_daytime` | 0.0000 | 100.88 | 0.2711 | 406.5 | 59.42 ms |
| `indiascene_rainy` | `Day2Rainy/Rainy/Test B` | `day` (verified) | `rainy` (1.00) | `likely_daytime` | 0.0407 | 117.76 | 0.3061 | 255.0 | 75.96 ms |

All three actual low-light/nighttime dashcam frames were cleanly flagged as `likely_nighttime_or_low_light` while keeping `lighting = "unknown"` (`is_verified_night_label = False`), `is_certified_visibility = False`, and `weather_class` as a separate output.
