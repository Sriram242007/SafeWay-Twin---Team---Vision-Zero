# Blackspot Zero — Integration & Configuration Issues (`INTEGRATION_ISSUES.md`)

---

## 1. Frontend-Backend Integration (`frontend/` vs `backend/`)

- **[HIGH] Hazard Report Confirmation ID Mismatch:**
  - `frontend/src/pages/Driver.jsx` (line 318) checks `state.done?.hazard_id || state.done?.id`.
  - `backend/schemas/hazards.py` (`HazardReportResponse`, line 25) returns `report_id`. The confirmation ID is never displayed.
- **[HIGH] GPS Match Radius Mismatch (150 m vs ~2.2 km):**
  - `frontend/src/pages/Driver.jsx` (line 703) tells drivers `"Roads more than 150 m away won't match."`
  - `backend/services/speed_service.py` (line 225) calls `find_nearest_segment(max_distance_deg=0.02)` in `EPSG:4326` degrees (~2.2 km) instead of enforcing `150 m` in `EPSG:32644`.
- **[LOW] Dashboard `VisibilityPanel` Schema Mismatch:**
  - `backend/services/road_service.py` (line 112) hardcodes `visibility=None`.
  - When populated, `frontend/src/pages/Dashboard.jsx` (lines 168–203) expects `{ images_assessed, mean_low_visibility_index, class_distribution }`, whereas `frontend/API.md` (lines 89–90) specifies `{ segments_assessed, low_visibility_segments, by_condition }`.
- **[LOW] Stale `matchedRoad` State in `Driver.jsx`:**
  - `resetDrive()` (`frontend/src/pages/Driver.jsx`, lines 391–399) does not call `setMatchedRoad(null)`, leaving previous road geometry on `SegmentMap` when switching modes or restarting GPS.
- **[LOW] Numeric-Only `ER_ID` & Positive-Only `district_id`:**
  - `frontend/src/pages/Passport.jsx` (lines 41, 400) rejects non-numeric IDs (`/^\d+$/`), blocking `DRRP_ROAD_` identifiers supported by `backend/services/road_service.py`.
  - `frontend/src/pages/Planner.jsx` (line 126) and `frontend/src/pages/RiskMap.jsx` (line 122) strip `-` via `.replace(/\D/g, '')`, preventing manual entry of `-1` (unassigned district).
- **[LOW] Unused Backend Endpoint:**
  - `GET /api/hazards` (`backend/routers/hazards.py`) has no client method in `frontend/src/api/client.js` and no UI view.

---

## 2. CRS Assumptions

- **[HIGH] `EPSG:4326` Degree-Space Snapping:**
  - `ParquetRoadDataStore.find_nearest_segment()` and `PostGISRoadDataStore.find_nearest_segment()` (`backend/db/road_store.py:251-266, 433-452`) perform nearest-neighbor search and distance cutoffs in `EPSG:4326` degrees (`max_distance_deg=0.02`), inconsistent with metric `EPSG:32644` snapping (`150 m`) in `src/speed/speed_analyzer.py`.

---

## 3. Hardcoded Personal Windows Paths

- **[HIGH] `src/preprocessing/config.py` (lines 5–6, protected baseline):**
  - `RAW_DATASET_ROOT = Path(r"C:\Users\Sriram.S\Downloads\DataSet")`
  - `PROJECT_ROOT = Path(r"c:\Users\Sriram.S\SafeWay Twin")`
- **[HIGH] `tests/test_preprocessed_splits.py` (line 11, protected baseline):**
  - `PROCESSED_ROOT = Path(r"c:\Users\Sriram.S\SafeWay Twin\data\processed")`
- **[HIGH] `data/processed/bharatpothole_yolo/data.yaml` (line 1):**
  - `path: c:\Users\Sriram.S\SafeWay Twin\data\processed\bharatpothole_yolo`
- **[LOW] Training Run Logs & Metadata:**
  - `runs/pothole/yolov8n_baseline_e2_sz320/args.yaml` and `yolov8n_dev_e1_sz320/args.yaml` (lines 4, 15, 116) and `data/processed/*/visibility_features_*.csv` / `bharatpothole_manifest.csv` contain `C:\Users\Sriram.S\...`.

---

## 4. Environment Variables & Local Dependencies

- **[HIGH] Missing `.env` Files & `frontend/node_modules/`:**
  - Neither root `.env` nor `frontend/.env` / `frontend/.env.local` exists.
  - `frontend/node_modules/` is not installed (`npm install` has not been run).
- **[HIGH] Ephemeral Auth Secret:**
  - When `SAFEWAY_AUTH_SECRET` is unset, `backend/services/container.py` (line 61) generates a random `secrets.token_hex(32)` per process, invalidating active sessions on restart or across workers.
- **[LOW] `.env.example` Omissions:**
  - `SAFEWAY_SERVICE_NAME` and `SAFEWAY_VERSION` are read in `backend/config.py` (lines 76–77) but omitted from `.env.example`.
  - No env vars exist for `models/visibility/weather_classifier.joblib` or `data/processed/morth/morth_risk_priors.json`.

---

## 5. Repository Hygiene

- **[CRITICAL] `README.md` Merge Conflict Markers:**
  - Lines 1 (`<<<<<<< HEAD`), 76 (`=======`), and 78 (`>>>>>>> 95f9ef1bf230adf3731bad5e3961bee974ceecd4`).
