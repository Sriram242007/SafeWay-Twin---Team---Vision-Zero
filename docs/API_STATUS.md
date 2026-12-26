# Blackspot Zero — API & Backend Audit (`API_STATUS.md`)

---

## 1. Implemented FastAPI Endpoints (`backend/`)

App factory: `backend/main.py` (`create_app`). Global error envelope (`ErrorEnvelope`) registered in `backend/errors.py`.

| Method | Path | Auth | Handler / Router | Status & Notes |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | `backend/routers/health.py` | Returns `HealthResponse` (`blackspot-zero`, `0.1.0`, `storage_backend`, `pothole_model_loaded`, `visibility_engine_ready`). |
| `POST` | `/api/auth/login` | Public | `backend/routers/auth.py` | Returns `LoginResponse` (HMAC-SHA256 bearer token + `UserInfo`). |
| `GET` | `/api/auth/me` | Authority | `backend/routers/auth.py` | Returns `UserInfo`. |
| `GET` | `/api/driver/roads` | Public | `backend/routers/driver.py` | Returns `DriverRoadList` (critical-tier roads, `limit` 1..10). |
| `GET` | `/api/driver/roads/{segment_id}` | Public | `backend/routers/driver.py` | Returns `DriverRoad`. |
| `POST` | `/api/speed/observe` | Public | `backend/routers/speed.py` | Accepts `TelemetryPoint`, returns `SegmentEvaluationResult`. |
| `POST` | `/api/hazards` | Public | `backend/routers/hazards.py` | Returns `HazardReportResponse` (`201`, field `report_id`). |
| `GET` | `/api/hazards` | Authority | `backend/routers/hazards.py` | Returns `list[HazardReportResponse]` (unused by frontend). |
| `GET` | `/api/roads/summary` | Authority | `backend/routers/roads.py` | Returns `NetworkSummaryResponse` (`visibility` hardcoded `None`). |
| `GET` | `/api/roads` | Authority | `backend/routers/roads.py` | Returns `RoadListResponse` (bbox, district, category, tier, school zone filters). |
| `GET` | `/api/roads/{segment_id}` | Authority | `backend/routers/roads.py` | Returns `RoadDetailResponse` + `DataCompletenessReport`. |
| `GET` | `/api/roads/{segment_id}/risk` | Authority | `backend/routers/roads.py` | Returns `RoadRiskBreakdownResponse` (`dynamic_risk_score` always `None`). |
| `POST` | `/api/vision/analyze` | Authority | `backend/routers/vision.py` | Multipart `file` + optional `lat`, `lon`, `er_id`; returns `VisionAnalyzeResponse`. |
| `GET` | `/api/interventions` | Authority | `backend/routers/interventions.py` | Returns `RoadListResponse`. |
| `POST` | `/api/interventions/optimize` | Authority | `backend/routers/interventions.py` | Returns `InterventionOptimizeResponse` (efficacy/BCR fields `None`). |

---

## 2. `docs/api_contract.md` vs Implemented Backend

- **[HIGH] URL Prefix Drift:** `docs/api_contract.md` specifies `/api/v1/...`, whereas `backend/routers/*` and `frontend/src/api/client.js` use `/api/...` (matching `frontend/API.md`).
- **[HIGH] Unimplemented Contract Endpoints:**
  - `POST /api/v1/risk/score` — not implemented.
  - `POST /api/v1/passports/{er_id}/verify` — not implemented.
- **[HIGH] Renamed/Changed Endpoints:**
  - `GET /api/v1/passports` -> `GET /api/roads`
  - `POST /api/v1/speed/evaluate` -> `POST /api/speed/observe`
  - `POST /api/v1/vision/assess` -> `POST /api/vision/analyze` (only `pothole` class, not `pedestrian, animal, sign_faded`)
  - `POST /api/v1/reports/near-miss` -> `POST /api/hazards`

---

## 3. Backend Service Gaps

- **[CRITICAL] Vision Service:** `VisionApiService` (`backend/services/vision_service.py`) loads `PotholeDetectorService` (`models/pothole/pothole_detector.onnx` / `.pt`), but does **not** load `models/visibility/weather_classifier.joblib` (`VisibilityInferenceService`).
- **[HIGH] Speed Service:** `SpeedApiService` (`backend/services/speed_service.py`) bypasses `SpeedAnalyzer` and `RouteWarningEngine` (`src/speed/`), leaving `warnings=[]`, `verified_legal_speed_limit_kmph=None`, `engineer_approved_advisory_speed_kmph=None`, and omitting `SCHOOL_ZONE` hazards.
- **[HIGH] Risk Engine:** `data/processed/morth/morth_risk_priors.json` is never loaded; `dynamic_risk_score` is always `None`.
- **[HIGH] Intervention Service:** `InterventionApiService.optimize()` (`backend/services/intervention_service.py`) only passes `passport` into `RoadAssessmentInput`, ignoring live speed, visibility, surface damage, and hazard reports.
- **[HIGH] PostGIS Storage Split:** `SAFEWAY_DB_BACKEND=postgres_postgis` still instantiates SQLite `HazardReportStore` and `UserStore` in `backend/services/container.py`.
