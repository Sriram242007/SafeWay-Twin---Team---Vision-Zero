# Blackspot Zero — Final Project Audit

**Audit Date:** 2026-12-17  
**Scope:** Full-repository audit of ML models, nighttime/vision processing, FastAPI backend, domain modules (`src/`), React frontend, and configuration/hygiene.  
**Constraint:** Read-only audit; no existing implementation files were modified.

---

## Executive Summary

Blackspot Zero has a working end-to-end skeleton across its FastAPI backend (`backend/`), React + Vite + Leaflet frontend (`frontend/`), and domain modules (`src/`). However, **4 CRITICAL** and **10 HIGH** issues currently block production/hackathon readiness:

- **Pothole detection is severely undertrained** (`mAP@50 = 0.0335`, `recall = 0.0797` after 2 CPU epochs).
- **Backend vision service ignores the trained weather ML model** (`models/visibility/weather_classifier.joblib`) and instead runs a heuristic OpenCV analyzer (`VisibilityAnalyzerService`) that conflicts with IndiaScene365 distributions.
- **Zero nighttime images exist** in any training or evaluation dataset (`ACDC` is `METADATA_ONLY_MISSING_IMAGES`).
- **Live GPS map-matching** in the backend runs in `EPSG:4326` degrees (`~2.2 km` cutoff) instead of `EPSG:32644` meters (`150 m` limit), and `SpeedApiService` bypasses `SpeedAnalyzer` / `RouteWarningEngine`.
- **`README.md` has unresolved Git merge conflict markers** (lines 1, 76, 78).

---

## Issue Classification Summary

### CRITICAL
1. **Severely Undertrained Pothole Detector** — `models/pothole/pothole_detector.pt` / `.onnx` trained for only 2 epochs (`imgsz=320`, CPU), yielding test `mAP@50 = 0.0335`, `mAP@50-95 = 0.0095`, `precision = 0.1030`, `recall = 0.0797` (`TP=81, FP=511, FN=986` at `conf=0.08`). See [MODEL_STATUS.md](./MODEL_STATUS.md).
2. **Backend Vision Service Bypasses Trained Weather ML Model** — `backend/services/vision_service.py` (`VisionApiService`) uses heuristic `VisibilityAnalyzerService` (`src/vision/visibility_analyzer.py`) instead of `VisibilityInferenceService` (`models/visibility/weather_classifier.joblib`). See [MODEL_STATUS.md](./MODEL_STATUS.md) & [INTEGRATION_ISSUES.md](./INTEGRATION_ISSUES.md).
3. **Zero Nighttime Training/Evaluation Data** — `ACDC` (`gt_detection/`) has 0 image binaries (`METADATA_ONLY_MISSING_IMAGES`), and `IndiaScene365` is 100% `day`. Neither pothole nor weather models are validated on nighttime imagery. See [MODEL_STATUS.md](./MODEL_STATUS.md).
4. **Unresolved Merge Conflicts in `README.md`** — Lines 1 (`<<<<<<< HEAD`), 76 (`=======`), and 78 (`>>>>>>> 95f9ef1bf230adf3731bad5e3961bee974ceecd4`) contain raw conflict markers.

### HIGH
5. **GPS Map-Matching Runs in `EPSG:4326` Degrees Instead of `EPSG:32644` Meters** — `ParquetRoadDataStore.find_nearest_segment()` and `PostGISRoadDataStore.find_nearest_segment()` (`backend/db/road_store.py`) use `max_distance_deg=0.02` (~2.2 km), contradicting `Driver.jsx` ("Roads more than 150 m away won't match") and `WarningConfig.max_snap_distance_m = 150.0`.
6. **`SpeedApiService` Bypasses `SpeedAnalyzer` & `RouteWarningEngine`** — `backend/services/speed_service.py` re-implements projection locally, leaving `warnings=[]`, `verified_legal_speed_limit_kmph=None`, `engineer_approved_advisory_speed_kmph=None`, and omitting `SCHOOL_ZONE` / `required_deceleration_distance_m`.
7. **Dynamic Risk Engine & MoRTH Priors Not Wired** — `data/processed/morth/morth_risk_priors.json` is never loaded; `RoadRiskBreakdownResponse.dynamic_risk_score` is always `None`; `POST /api/v1/risk/score` is unimplemented.
8. **Intervention Optimizer Ignores Live Signals** — `InterventionApiService.optimize()` (`backend/services/intervention_service.py`) only populates `passport` on `RoadAssessmentInput`, ignoring `speed_risk`, `visibility_findings`, `surface_damage`, and `hazard_store`.
9. **API Contract Drift (`docs/api_contract.md` vs `backend/` & `frontend/`)** — `docs/api_contract.md` specifies `/api/v1/...` routes and schemas that do not match the implemented `/api/...` routes. See [API_STATUS.md](./API_STATUS.md).
10. **Hazard Report Response Field Mismatch** — `frontend/src/pages/Driver.jsx` (line 318) checks `state.done?.hazard_id || state.done?.id`, but `backend/schemas/hazards.py` returns `report_id`.
11. **Weather Cross-Source Generalization Drop** — `weather_classifier.joblib` scores `0.991` macro-F1 on MD5-deduplicated split but drops to `0.8603` macro-F1 (`foggy` recall `0.5556`) on source-grouped `Train A/B -> Test A/B`.
12. **Hardcoded Personal Windows Paths** — `src/preprocessing/config.py` (lines 5–6, protected baseline), `tests/test_preprocessed_splits.py` (line 11, protected baseline), `data/processed/bharatpothole_yolo/data.yaml` (line 1), and `runs/pothole/*/args.yaml` contain `C:\Users\Sriram.S\...`.
13. **Missing `.env` / `node_modules` & Ephemeral Auth Secret** — No `.env` or `frontend/.env.local` exists; `frontend/node_modules/` is not installed; unset `SAFEWAY_AUTH_SECRET` falls back to ephemeral `secrets.token_hex(32)` per process.
14. **PostGIS Mode Still Uses SQLite for Users & Hazards** — `backend/services/container.py` always instantiates SQLite `HazardReportStore` and `UserStore` even when `SAFEWAY_DB_BACKEND=postgres_postgis`.

### LOW
15. **Dashboard `VisibilityPanel` Schema Mismatch** — `GET /api/roads/summary` hardcodes `visibility=None`; `Dashboard.jsx` expects `{ images_assessed, mean_low_visibility_index, class_distribution }` while `frontend/API.md` specifies `{ segments_assessed, low_visibility_segments, by_condition }`.
16. **Stale `matchedRoad` State in `Driver.jsx`** — `resetDrive()` does not clear `matchedRoad`.
17. **Numeric-Only `ER_ID` & Positive-Only `district_id` in Frontend** — `Passport.jsx` rejects `DRRP_ROAD_` string IDs; `Planner.jsx` / `RiskMap.jsx` strip `-` from `district_id`.
18. **Unused `GET /api/hazards` Endpoint** — Implemented in `backend/routers/hazards.py` but not wired in `frontend/src/api/client.js`.
19. **Missing Env Vars in `.env.example`** — `SAFEWAY_SERVICE_NAME` and `SAFEWAY_VERSION` are read in `backend/config.py` but omitted from `.env.example`.
20. **Empty `runs/detect/val*` Directories** — Leftover empty folders from `yolo.val()`.

---

## Detailed Reports
- [MODEL_STATUS.md](./MODEL_STATUS.md) — Pothole, Weather, and Nighttime/ACDC audit.
- [API_STATUS.md](./API_STATUS.md) — FastAPI endpoints, `docs/api_contract.md` drift, and backend services.
- [INTEGRATION_ISSUES.md](./INTEGRATION_ISSUES.md) — Frontend-backend mismatches, CRS, paths, and environment gaps.
