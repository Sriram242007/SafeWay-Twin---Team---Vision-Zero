# RoadGuard AI (SafeWay Twin) — Weather & Visibility Final Evaluation

**Date:** 2026-12-18  
**Dataset:** IndiaScene365 (MD5-deduplicated: `736` unique daytime images — `515` train / `110` val / `111` test, `0` MD5 overlap)  
**ACDC Status:** `METADATA_ONLY_MISSING_IMAGES` (zero image binaries present; metadata only)  
**Production Artifact:** `models/visibility/weather_classifier.joblib` (`RandomForestClassifier(n_estimators=200, max_depth=10, random_state=42)`)

---

## 1. Existing Classifier, Feature Order & Preprocessing Audit

- **Saved Artifact Inspection (`models/visibility/weather_classifier.joblib`):**
  - `model_name`: `random_forest`
  - `pipeline` steps: `['clf']` (`RandomForestClassifier`, tree-based, no `StandardScaler` required; `logistic_regression` candidate uses `StandardScaler`).
  - `classes`: `['clear', 'foggy', 'rainy']`
  - `seed`: `42`
- **Feature Column Order Verification:**
  - The IndiaScene365 feature CSVs (`visibility_features_*.csv`) store `17` numeric image columns: `orig_width`, `orig_height`, plus `15` resolution-invariant OpenCV quality/haze/color features (`FEATURE_COLUMNS` in `src/vision/image_quality.py`).
  - `bundle["feature_columns"]` matches `FEATURE_COLUMNS` **1:1 in exact order** (`15` features) and matches `models/visibility/model_metadata.json` (`orig_width` and `orig_height` are intentionally excluded so inference is resolution-agnostic).

---

## 2. Per-Class Confusion & Root-Cause Analysis of Fog Recall

### 2.1 Held-Out MD5-Deduplicated Test Split (`111` images)
- **Accuracy:** `99.10%` | **Macro F1:** `0.9910` | **Weighted F1:** `0.9910`
- **Per-Class Recall:** `clear = 1.0000` (`37/37`), `foggy = 0.9722` (`35/36`), `rainy = 1.0000` (`38/38`)
- **Confusion Matrix (`rows=true, cols=pred [clear, foggy, rainy]`):**
  ```
  [[37,  0,  0],
   [ 0, 35,  1],
   [ 0,  0, 38]]
  ```

### 2.2 Cross-Source Generalization (`Train A/B` 600 imgs -> `Test A/B` 136 imgs)
- **Cross-Source Macro F1:** `0.8603`
- **Per-Class Recall:** `clear = 1.0000` (`48/48`), `foggy = 0.5556` (`20/36`), `rainy = 1.0000` (`52/52`)
- **Confusion Matrix (`rows=true, cols=pred [clear, foggy, rainy]`):**
  ```
  [[48,  0,  0],
   [ 0, 20, 16],
   [ 0,  0, 52]]
  ```
- **Why Cross-Source Fog Recall is 55.56%:**
  - All `16` misclassified `Day2fog/foggy/Test B` images (`0101.png`–`1616.png`) are consecutive dense-fog frames whose global OpenCV statistics closely match `Day2Rainy/Rainy/Train B` rather than `Day2fog/foggy/Train B`:
    - `mean_saturation`: `0.1195` (misclassified fog) vs `0.0970` (rainy Train B) vs `0.3088` (correctly classified fog)
    - `dark_channel_mean`: `0.3134` (misclassified fog) vs `0.3351` (rainy Train B) vs `0.1572` (correctly classified fog)
    - `dark_channel_p90`: `0.7792` (misclassified fog) vs `0.7929` (rainy Train B) vs `0.4249` (correctly classified fog)
    - `blue_red_ratio`: `0.9768` (misclassified fog) vs `0.9805` (rainy Train B) vs `1.0341` (correctly classified fog)
    - `laplacian_var`: `167.8` (misclassified fog) vs `239.5` (rainy Train B) vs `560.6` (correctly classified fog)
  - Because `Day2fog/foggy/Train B` lacks dense desaturated fog sequences of this type, **every** global-feature classifier trained on `Train A/B` maps these `16` frames to `rainy`.

---

## 3. Model Comparison (Original Splits Preserved)

| Model | Val Macro-F1 | Val Acc | Test Macro-F1 | Test Fog Recall | Cross-Source Macro-F1 | Cross-Source Fog Recall |
|---|---:|---:|---:|---:|---:|---:|
| `random_forest` (Selected) | **1.0000** | **1.0000** | **0.9910** | **0.9722** | 0.8603 | 0.5556 |
| `extra_trees` | 1.0000 | 1.0000 | 0.9910 | 0.9722 | 0.8603 | 0.5556 |
| `mlp_64_32` | 1.0000 | 1.0000 | 0.9910 | 0.9722 | 0.8603 | 0.5556 |
| `gradient_boosting` | 0.9908 | 0.9909 | 0.9910 | 0.9722 | 0.8603 | 0.5556 |
| `svm_rbf` | 0.9908 | 0.9909 | 0.9819 | 0.9444 | 0.8603 | 0.5556 |
| `hist_gradient_boosting` | 0.9817 | 0.9818 | 0.9910 | 0.9722 | 0.8603 | 0.5556 |
| `logistic_regression` | 0.9816 | 0.9818 | 0.9910 | 0.9722 | 0.8603 | 0.5556 |

All 7 model families converge to identical cross-source fog recall (`0.5556`), confirming that improving cross-source dense-fog generalization requires diverse multi-source fog training data (e.g., dense grey-haze sequences) rather than swapping tabular classifiers. `random_forest` remains the optimal CPU-deployable selection (`1.0000` val macro-F1, `0.9910` test macro-F1).

---

## 4. Model Integration & CPU Inference

- `VisibilityInferenceService` (`src/vision/inference.py`) runs end-to-end on CPU (`~44–76 ms` per image) and outputs **separate** structured fields:
  1. `weather_class` + `weather_probabilities` (from `RandomForestClassifier`).
  2. `lighting` + `is_lighting_verified` (strictly from verified source metadata; `unknown` if unverified).
  3. `nighttime_screening` (`NighttimeScreeningAssessment`, heuristic OpenCV low-light screening with `is_verified_night_label=False` and `is_certified_visibility_measurement=False`).
  4. `visibility_score` (`InterpretableVisibilityScore`, with explicit disclaimer that OpenCV brightness/contrast are uncertified proxies, not certified road visibility).
