# AGENTS.md — RoadGuard AI (SafeWay Twin Repository)

This file defines mandatory architectural, data-integrity, and engineering rules for all contributors and AI coding agents working in this repository.

---

## 1. Repository Identity & Scope

- **Project Name:** RoadGuard AI
- **Repository Root:** `SafeWay Twin`
- **Mission:** Proactive rural road and highway safety platform combining Road Safety Passports, Speed–Geometry Intelligence, Dynamic Day–Night Visibility & Hazard Vision, Budget-Aware Intervention Optimization, and Closed-Loop Safety Verification.

---

## 2. Protected Baseline Assets (DO NOT ALTER WITHOUT EXPLICIT APPROVAL)

The preprocessing phase is complete and verified. Contributors and agents **MUST NOT**:
- Rewrite, rename, move, or delete files in `src/preprocessing/` (`__init__.py`, `config.py`, `audit_sources.py`, `preprocess_morth.py`, `preprocess_bharatpothole.py`, `preprocess_indiascene365.py`, `preprocess_geospatial_passport.py`, `run_all.py`).
- Modify, overwrite, or delete files inside `data/processed/`.
- Delete or weaken assertions in `tests/test_preprocessed_splits.py`.

---

## 3. Strict Data & ML Hygiene Rules

1. **Zero Data Leakage:**
   - **Road Safety Passport (`tn_road_safety_passport_*`)**: Must use the precomputed **district-grouped** `train` / `val` / `test` splits (`38` districts, `0` district overlap). Never perform random row-level splits.
   - **BharatPotHole (`bharatpothole_yolo/`)**: Must use the precomputed **video-session-grouped** splits (`162` sessions, `0` session overlap, `0` MD5 overlap). Never revert to raw Roboflow frame splits.
   - **IndiaScene365 (`indiascene365_weather/`)**: Must use the MD5-deduplicated (`736` unique images) stratified splits.
2. **Excluded / Metadata-Only Sources:**
   - `gcc-states.gpkg` covers the Arabian Peninsula / GCC states (`lon [34.4965, 59.8364]`, `lat [16.1559, 32.7387]`, `0` overlap with India) and **must never** be ingested into Indian road safety models.
   - `gt_detection/*.json` is annotation metadata only (image binaries are absent); use only for schema/class reference.
3. **Dataset Manifest:** Keep `data/dataset_manifest.template.yaml` updated when schema versions change. Never commit raw or processed binaries (`*.parquet`, `*.jpg`, `*.png`, `*.gpkg`, `*.shp`) to Git.

---

## 4. Architectural Boundaries

- **`src/preprocessing/`**: Completed ETL, auditing, feature engineering, and leak-free split generation.
- **`src/geospatial/`**: Spatial queries, OSMnx/GeoPandas/Shapely road segmentation, map-matching, and PostGIS adapters.
- **`src/speed/`**: Speed–Geometry Intelligence (IRC:73 advisory speed computation, GPS speed comparison, harsh-braking indicators).
- **`src/vision/`**: OpenCV visibility/low-light scoring and YOLO nano / OpenVINO hazard & pothole inference.
- **`src/risk_engine/`**: Dynamic Day–Night Risk Assessment, Road Safety Passport scoring, and MoRTH risk calibration.
- **`src/interventions/`**: Budget-Aware Intervention Optimizer and Closed-Loop Safety Verification logic.
- **`backend/`**: FastAPI service layer, Pydantic DTOs conforming strictly to `docs/api_contract.md`, and database/auth wiring.
- **`frontend/`**: React + Vite + Leaflet driver alerts and authority decision-support dashboard.

**Dependency Direction Rule:** `backend/` imports from `src/*` domain modules; `src/*` domain modules must remain framework-agnostic and **must never** import from `backend/` or `frontend/`.

---

## 5. Security, Secrets & Quality Gates

- **Secrets:** Never commit `.env`, API keys, DB credentials, or certificates (`*.pem`, `*.key`). Use `.env.example` for variable templates.
- **API Contract First:** Any new backend endpoint or payload change must match `docs/api_contract.md`.
- **Verification Gate:** Run `.venv\Scripts\python.exe -m pytest` before concluding any task. Report exact test counts and any failures honestly.
- **Code Quality:** Preserve existing comments/docstrings, keep functions small and single-purpose, avoid duplicated logic, and use UTC/metric units (`m`, `km/h`, `EPSG:4326` for storage/API, `EPSG:32644` for metric TN computations).
