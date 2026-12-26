# Blackspot Zero — Risk Intelligence Engine Technical Report

**Date (UTC):** `2026-12-19`  
**Engine Version:** `1.0.0`  
**Core Package:** `src/risk_engine/` (`risk_models.py`, `risk_calculators.py`, `risk_intelligence.py`)  
**API Layer:** `backend/services/risk_intelligence_service.py`, `backend/schemas/risk.py`, `backend/routers/risk.py`  
**Test Suite:** `tests/test_risk_intelligence_engine.py`

---

## 1. Executive Summary

The **Blackspot Zero Risk Intelligence Engine** is a centralized, framework-agnostic assessment service that integrates all existing Blackspot Zero modules into a single auditable output envelope while preserving strict separation across risk dimensions:

1. `road_risk_score` — Static road-design risk derived exclusively from Road Safety Passport geometry, surface inventory, and VRU/school exposure.
2. `speed_risk_score` — Dynamic speed–geometry compatibility and static design-vs-advisory mismatch risk.
3. `current_hazard_assessment` — Transient point-in-time detections (YOLO potholes, optional nighttime road-user detections, and linked field hazard reports).
4. `visibility_assessment` — Separated lighting classification, non-certified OpenCV low-light screening, and OpenCV image-quality proxy indicators.
5. `weather_assessment` — Verified metadata or Random Forest ML weather classification (strictly separated from day/night lighting).
6. `data_confidence` — Multi-stream evidence completeness and provenance confidence across all 6 data streams.
7. `recommended_interventions` — Explainable engineering recommendations from Module 4 (`InterventionOptimizerService`) plus explicit follow-up actions for missing or unverified evidence streams.

### Non-Negotiable Safety & Integrity Guarantees

| Rule | How It Is Enforced |
| :--- | :--- |
| **Do not invent missing information** | Missing speed telemetry, missing pothole images, unavailable ML models, missing verified legal limits, and missing weather/lighting labels remain `None` or `"unknown"`. |
| **Do not treat missing data as low risk** | Missing static road factors are excluded from both numerator and denominator (never scored `0`). Missing telemetry returns `score=None`, `compatibility_status="UNKNOWN_NO_TELEMETRY"`. Unknown weather is never coerced to `"clear"`. |
| **Do not call the score accident probability** | Every score schema sets `is_accident_probability: Literal[False] = False` and documents `score_semantics="engineering_design_and_exposure_risk_index_not_accident_probability"`. |
| **Do not allow a single uploaded image to rewrite historical road risk** | Uploaded imagery flows exclusively into transient `current_hazard_assessment`, `visibility_assessment`, and `weather_assessment`. `RoadSafetyPassport.passport_risk_score` and `risk_tier` are asserted unmodified, and `modified_by_single_image=False` / `historical_road_risk_modified=False` are enforced at schema level. |

---

## 2. Architecture & Dependency Boundaries

Following `AGENTS.md`, domain modules in `src/risk_engine/` remain strictly framework-agnostic and never import from `backend/` or `frontend/`. Circular imports with `src/interventions/` (which imports `passport_models`) are avoided via lazy `__getattr__` exports in `src/risk_engine/__init__.py`.

```mermaid
flowchart LR
    P["Road Safety Passport<br/>(src/risk_engine/passport_service.py)"] --> E["RiskIntelligenceEngine<br/>(src/risk_engine/risk_intelligence.py)"]
    S["Speed-Geometry<br/>(SegmentEvaluationResult / IRC:73)"] --> E
    Y["YOLO Pothole Detector<br/>(PotholeDetectorService)"] --> E
    W["RF Weather Classifier<br/>(VisibilityInferenceService)"] --> E
    L["Day/Night Classifier<br/>(pluggable / verified metadata)"] --> E
    O["OpenCV Low-Light Screening<br/>(src/vision/image_quality.py)"] --> E
    N["Nighttime Road-User Detector<br/>(optional, trained_on_acdc tag)"] --> E
    E --> M4["Intervention Optimizer<br/>(src/interventions/)"]
    E --> API["FastAPI Adapter<br/>(backend/services/risk_intelligence_service.py)"]
```

### Key Files Added / Updated

- **Domain Models:** `src/risk_engine/risk_models.py`
- **Pure Risk Calculators:** `src/risk_engine/risk_calculators.py`
- **Central Orchestrator:** `src/risk_engine/risk_intelligence.py`
- **Lazy Package Exports:** `src/risk_engine/__init__.py`
- **Backend Schemas:** `backend/schemas/risk.py`, `backend/schemas/__init__.py`
- **Backend Service & Router:** `backend/services/risk_intelligence_service.py`, `backend/routers/risk.py`, `backend/routers/__init__.py`, `backend/services/container.py`, `backend/main.py`
- **API Contract:** `docs/api_contract.md`
- **Tests:** `tests/test_risk_intelligence_engine.py`

Protected baseline assets (`src/preprocessing/`, `data/processed/`, `tests/test_preprocessed_splits.py`) were not modified.

---

## 3. Calculation Specifications

All numeric risk indices are bounded to `[0, 100]` and are explicitly tagged `is_accident_probability = False`.

### 3.1 Static Road-Design Risk (`road_risk_score`)

Computed exclusively from `RoadSafetyPassport.attributes` across four weighted components:

| Component | Weight | Inputs | Notes |
| :--- | ---: | :--- | :--- |
| `horizontal_alignment` | `0.35` | `hairpin_count`, `sharp_curve_count`, `min_curve_radius_m`, `sinuosity` | Max-biased blend: `0.55 * max(parts) + 0.45 * mean(parts)`. |
| `speed_design_gap` | `0.25` | `speed_geometry_gap_kmph`, `speed_incompatibility_ratio` | `35 km/h` gap or `0.50` ratio maps to `100`. |
| `surface_condition` | `0.20` | `surface_clean` | `unpaved=75`, `gravel/mixed/semi_paved=55`, `paved=15`; `unknown`/missing excluded. |
| `vru_exposure` | `0.20` | `school_zone_flag`, `pop_within_250m`, `total_facilities_250m`, `nearest_habitation_m` | Max-biased blend: `0.60 * max(parts) + 0.40 * mean(parts)`. |

**Missing-data aggregation rule:**

$$
\text{score} = \frac{\sum_{i \in \text{observed}} w_i s_i}{\sum_{i \in \text{observed}} w_i}
$$

- If `available_weight == 0`, returns `score=None`, `risk_tier="unknown"`, `status="insufficient_data"`.
- If `0 < available_weight_ratio < 0.50`, returns `status="insufficient_data"`.
- If `0.50 <= available_weight_ratio < 1.0`, returns `status="partial"`.
- If `available_weight_ratio == 1.0`, returns `status="assessed"`.
- Tiers: `>= 65` (`critical`), `>= 45` (`high`), `>= 25` (`medium`), `< 25` (`low`).
- Original `passport_risk_score` and `risk_tier` are always preserved verbatim as `historical_passport_risk_score` and `historical_risk_tier`.

### 3.2 Speed–Geometry Compatibility (`speed_risk_score`)

- **Static mismatch score** (reported separately even without GPS telemetry): `0.55 * clamp(gap/35 * 100) + 0.45 * clamp(ratio/0.50 * 100)`.
- **No telemetry mode:** `evaluation_mode="static_only_no_telemetry"`, `compatibility_status="UNKNOWN_NO_TELEMETRY"`, `score=None` (never `0` / `SAFE`).
- **Dynamic mode:** Accepts either a pre-computed Module 2 `SegmentEvaluationResult` or raw `SpeedObservationInput`.
  - Verified legal limit requires **both** `verified_legal_speed_limit_kmph` and a non-empty `legal_limit_source`. Category design speed is never promoted to a legal limit (`category_design_speed_is_legal_limit=False`).
  - Advisory adjustments apply **only** when factors are known: `clear=1.00`, `rainy=0.80`, `foggy=0.75`, `day=1.00`, `night=0.85`, `unpaved=0.85`, rounded down to `5 km/h` steps (floor `10 km/h`).
  - Dynamic score combines excess speed over active advisory (`15 + 3.5 * excess` when `> 0`, `10` otherwise), legal-limit excess override (`max(..., 35 + 3.0 * legal_excess)`), high-risk curve approach boost (`min(20, count * 10)`), static mismatch boost (`min(15, static_mismatch_score * 0.15)`), and harsh braking boost (`min(15, events_7d * 3)`).

### 3.3 Current Hazard Assessment (`current_hazard_assessment`)

- Distinguishes `"not_provided"`, `"model_unavailable"`, and `"evaluated"` for the YOLO pothole detector.
- When not evaluated, `pothole_count=None` and `hazard_risk_score=None` (`status="unknown_not_assessed"`).
- When evaluated with detections: combines count (`min(45, count * 15)`), peak confidence (`min(20, max_conf * 20)`), normalized bbox area ratio (`min(20, area_ratio * 200)`), and high-confidence count (`>= 0.70`, `min(15, hc * 7.5)`).
- Optionally integrates `NighttimeHazardDetectionResult` (preserving `trained_on_acdc` provenance flag) and linked SQLite field hazard reports (`min(35, count * 12)`), plus `edge_erosion_detected` (`+20`).
- Zero detections in a single frame returns `status="no_hazards_detected_in_observation"` and `hazard_risk_score=0.0` explicitly scoped as `single_image_snapshot` (does not certify the full road segment defect-free).

### 3.4 Weather Assessment (`weather_assessment`)

Strictly separated from day/night lighting. Priority order:
1. **Verified metadata** (`VerifiedWeatherInput` with `is_verified=True` and source reference) -> `status="verified"`, `confidence=1.0`.
2. **Random Forest ML classifier** (`VisibilityAssessmentResult`) -> `status="ml_predicted_unverified"`, `is_verified=False`, preserving probabilities and cross-source caveat.
3. **Unavailable** -> `status="unavailable"`, `weather_class="unknown"`, `weather_risk_score=None`, `advisory_speed_multiplier=None`.

Risk indices (when known): `clear=5.0`, `rainy=55.0`, `foggy=70.0`.

### 3.5 Visibility Assessment (`visibility_assessment`)

Separates three distinct sub-objects:
- **`lighting`:** Verified metadata or dedicated day/night ML classifier only. **OpenCV brightness never upgrades `lighting_class` to a verified `"night"` label.**
- **`low_light_screening`:** Non-certified OpenCV screening (`compute_nighttime_screening_assessment`) with `is_verified_night_label=False`.
- **`opencv_indicators`:** 15+ image-quality proxy metrics (`mean_luminance`, `michelson_contrast`, `laplacian_var`, `dark_channel_mean`, `low_visibility_index`, etc.) with `is_certified_visibility_measurement=False`.
- Decomposed `visibility_risk_score` (`0–100`) wraps `compute_interpretable_low_visibility_score` from `src/vision/image_quality.py`.

### 3.6 Multi-Stream Data Confidence (`data_confidence`)

Weighted confidence across all 6 streams (**missing streams contribute `0.0`** to the denominator-normalized confidence score):

| Stream | Weight | Scoring |
| :--- | ---: | :--- |
| `road_safety_passport` | `0.30` | `passport.data_quality.confidence_score` |
| `speed_telemetry` | `0.18` | `0.80` base + `0.10` verified legal limit + `0.10` certified advisory (`None` if absent) |
| `pothole_detection` | `0.16` | `0.85` if evaluated (`None` if absent/unavailable) |
| `weather_classification` | `0.14` | `1.00` verified; `clamp(conf * 0.85, 0.35, 0.85)` ML (`None` if unavailable) |
| `lighting_classification` | `0.12` | `1.00` verified; `clamp(conf * 0.85, 0.35, 0.85)` ML (`None` if unavailable) |
| `opencv_visibility_screening` | `0.10` | `0.65` uncertified proxy (`None` if absent) |

Tiers: `high` (`>= 0.80` **and** zero missing streams), `medium` (`>= 0.50`), `low` (`< 0.50`).

### 3.7 Explainable Recommendations (`recommended_interventions`)

Delegates deficiency mapping and optional budget optimization directly to Module 4 (`map_deficiencies_to_interventions` / `optimize_action_plan`). Only evaluated live sub-inputs are forwarded (no invented zero excess/counts). Always preserves:
- `static_passport_intervention` (unmodified dataset code)
- Four separated Module 4 dimensions (`safety_priority`, `estimated_cost`, `engineering_feasibility`, `data_confidence`)
- `has_illustrative_costs` and `cost_disclaimer`
- `missing_evidence_actions` listing concrete follow-up actions for every absent/unverified stream.

---

## 4. FastAPI Integration

All new routes require authority authentication (`require_authority`) and are documented in `docs/api_contract.md`:

- `GET /api/roads/{segment_id}/assessment` — Query-parameter driven assessment combining passport, linked SQLite hazard reports, and optional live speed/weather/lighting/budget inputs.
- `POST /api/risk/assess` — Structured JSON endpoint accepting `RiskAssessRequest`.
- `POST /api/roads/{segment_id}/assessment/image` — Multipart upload endpoint executing loaded vision models transiently without rewriting historical road risk.

Existing `GET /api/roads/{segment_id}/risk` remains intact for full backward compatibility.

---

## 5. Model Artifact & Data Readiness Status (Honest Audit)

| Module | On-Disk Status | Operational Behavior in Engine |
| :--- | :--- | :--- |
| Road Safety Passport (`tn_road_safety_passport_full.parquet`) | Present (`71,049` segments, `38` districts) | Fully active |
| YOLO Pothole Detector (`models/pothole/pothole_detector.{onnx,pt}`) | Present (baseline 2-epoch CPU weights, low test recall `0.0797`, `mAP@50=0.0335`) | Runs when loaded; reports `model_unavailable` honestly if missing |
| Random Forest Weather Classifier (`models/visibility/weather_classifier.joblib`) | **Not present on disk** (only `model_metadata.json` exists) | Reports `status="unavailable"`, `weather_class="unknown"` when absent; integrates seamlessly when supplied or loaded |
| Day/Night ML Classifier | **No trained artifact on disk** (`data/processed/nighttime_classification/` features ready) | Optional pluggable callable in `RiskIntelligenceEngine`; falls back to verified metadata or `"unknown"` |
| OpenCV Low-Light Screening | Pure CPU OpenCV (`src/vision/image_quality.py`) | Fully active whenever an image is provided |
| Nighttime Hazard Detector (`yolov8n.pt`) | Present (COCO pretrained baseline, `trained_on_acdc=false`) | Optional opt-in (`include_nighttime=true`), preserves provenance flag |
| Intervention Optimizer | Pure Python (`src/interventions/`) | Fully active (illustrative planning cost disclaimer preserved) |

---

## 6. Verification Results

Executed using the installed Python 3.10.11 interpreter (`.venv` is not present in this workspace):

```text
python -m pytest tests/test_risk_intelligence_engine.py tests/test_backend_api.py tests/test_auth.py tests/test_critical_fixes.py tests/test_intervention_optimizer.py tests/test_road_safety_passport.py -v
```

- **Result:** **`78 passed in 38.94s`** (`0` failures).
  - `tests/test_risk_intelligence_engine.py`: `17` unit & integration tests covering static road risk, missing/unknown handling, non-accident-probability flags, dynamic speed-geometry compatibility, legal-limit provenance, unknown weather handling, pothole detections & unavailable model behavior, verified vs RF vs unavailable weather, low-light screening separation from verified lighting, data confidence weighting, single-image immutability, real parquet segment (`ER_ID=1081846`), and FastAPI endpoints (`401`, `200`, `404`, multipart image).
  - All existing runnable backend, auth, critical-fix, intervention optimizer, and passport tests passed without regression.

**Environment limitation noted honestly:** Full `python -m pytest` collection encounters `ModuleNotFoundError: No module named 'geopandas'` in two pre-existing test modules (`tests/test_speed_module.py` and `tests/test_visibility_intelligence.py`). The Risk Intelligence Engine itself does not require `geopandas` and operates cleanly using `pyarrow` + `shapely` + pure-Python projections.
