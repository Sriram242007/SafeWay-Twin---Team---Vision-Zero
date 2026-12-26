# Blackspot Zero — Standardized API Contract (`docs/API_CONTRACT.md`)

**Version:** `0.1.0`  
**Base Prefix:** `/api`  
**CRS Standard:** `EPSG:4326` (`[lon, lat]`) for API payloads & storage; `EPSG:32644` (UTM Zone 44N) for metric snapping (`150 m` max snap radius) and curvature/distance calculations.

---

## 1. Error Envelope

All error responses (`4xx`, `5xx`) return:

```json
{
  "error": {
    "code": "SEGMENT_NOT_FOUND",
    "message": "Human-readable description",
    "details": {}
  }
}
```

---

## 2. Public & Driver Endpoints (No Auth Required)

### `GET /api/health`
Returns service readiness and model availability.
- **Response (`200`):**
  ```json
  {
    "status": "ok",
    "service": "blackspot-zero",
    "version": "0.1.0",
    "environment": "development",
    "storage_backend": "parquet_sqlite",
    "total_segments": 71049,
    "pothole_model_loaded": true,
    "visibility_engine_ready": true
  }
  ```

### `POST /api/auth/login`
- **Request:** `{ "username": "...", "password": "..." }`
- **Response (`200`):** `{ "token": "<hmac-sha256-token>", "expires_in": 28800, "user": { "username": "...", "role": "authority", "display_name": "..." } }`

### `GET /api/driver/roads?limit=4`
Returns critical-tier road summaries (`limit` `1..10`) for the public Driver Access quick-pick interface.
- **Response (`200`):** `{ "items": [ { "er_id": 123, "road_name": "...", "risk_tier": "critical", "road_category": "...", "design_speed_kmph": 50.0, "geometry": { "type": "LineString", "coordinates": [[lon, lat], ...] } } ] }`

### `GET /api/driver/roads/{segment_id}`
Returns a single `DriverRoad` payload for map rendering and route simulation.

### `POST /api/speed/observe`
Evaluates GPS speed telemetry against matched road geometry (`EPSG:32644` `150 m` snap radius when `er_id` is omitted) and weather condition.
- **Request (`TelemetryPoint`):**
  ```json
  {
    "lat": 11.1271,
    "lon": 78.6569,
    "observed_speed_kmph": 64.0,
    "er_id": 123,
    "chainage_m": 150.0,
    "direction": "forward",
    "weather_condition": "day_clear",
    "timestamp_utc": "2026-12-17T12:00:00Z"
  }
  ```
- **Response (`200`):** `SegmentEvaluationResult` (`matched_er_id`, `road_name`, `snap_distance_m`, `chainage_m`, `design_speed_kmph`, `geometric_advisory_speed_kmph`, `weather_adjusted_advisory_speed_kmph`, `advisory_excess_kmph`, `weather_excess_kmph`, `upcoming_hazards`, `warnings`).

### `POST /api/hazards`
Submits a driver/field hazard report.
- **Request (`HazardReportRequest`):**
  ```json
  {
    "hazard_type": "pothole",
    "lat": 11.1271,
    "lon": 78.6569,
    "er_id": 123,
    "description": "Deep pothole near curve",
    "source": "driver_app",
    "reported_at": "2026-12-17T12:00:00Z"
  }
  ```
- **Response (`201`, `HazardReportResponse`):**
  ```json
  {
    "report_id": 1,
    "hazard_type": "pothole",
    "lat": 11.1271,
    "lon": 78.6569,
    "er_id": 123,
    "description": "Deep pothole near curve",
    "source": "driver_app",
    "status": "received",
    "reported_at": "2026-12-17T12:00:00Z",
    "created_at": "2026-12-17T12:00:01Z"
  }
  ```

---

## 3. Authority Endpoints (`Authorization: Bearer <token>`)

All authority endpoints require `role == "authority"`:
- `GET /api/auth/me` — Current authenticated `UserInfo`.
- `GET /api/hazards?er_id=&limit=100` — List submitted hazard reports (`list[HazardReportResponse]`).
- `GET /api/roads/summary` — Network summary (`total_segments`, `risk_tier_counts`, `road_category_counts`, `districts`, `school_zone_segments`, `visibility`).
- `GET /api/roads` — Paginated/filtered `RoadListResponse` (`bbox`, `district_id`, `road_category`, `risk_tier`, `school_zone_only`, `include_geometry`, `limit`, `offset`).
- `GET /api/roads/{segment_id}` — `RoadDetailResponse` (summary + raw passport attributes + `data_quality`).
- `GET /api/roads/{segment_id}/risk` — `RoadRiskBreakdownResponse` (`contributing_factors`, `confidence`, `evidence`, `reported_hazards_count`, `dynamic_risk_score`).
- `GET /api/roads/{segment_id}/assessment` — Centralized `CentralRiskAssessment` with optional query params (`observed_speed_kmph`, `direction`, `chainage_m`, `weather_class`, `weather_source`, `lighting_class`, `lighting_source`, `budget_inr`). Returns strictly separated `road_risk_score`, `speed_risk_score`, `current_hazard_assessment`, `visibility_assessment`, `weather_assessment`, `data_confidence`, and `recommended_interventions`.
- `POST /api/risk/assess` — Structured JSON `RiskAssessRequest` (`segment_id`, optional `speed_observation`, `verified_weather`, `lighting_input`, `pothole_detection_result`, `faded_sign_detected`, `edge_erosion_detected`, `include_field_hazards`, `budget_inr`) -> `CentralRiskAssessment`.
- `POST /api/roads/{segment_id}/assessment/image` — Multipart `file` (`JPEG`/`PNG`/`WebP`) + optional form inputs -> `CentralRiskAssessment`. Evaluates loaded vision models transiently without rewriting historical road-design risk.
- `POST /api/vision/analyze` — Multipart `file` (`JPEG`/`PNG`/`WebP`) + optional `er_id`, `lat`, `lon` -> `VisionAnalyzeResponse` (YOLOv8n/ONNX pothole detections + OpenCV/Random Forest visibility & weather analysis).
- `GET /api/interventions` — Non-routine intervention candidates (`RoadListResponse`).
- `POST /api/interventions/optimize` — `InterventionOptimizeRequest` (`district_id`, `budget_inr`, `max_segments`, `prioritize_school_zones`, `er_ids`, `allow_multiple_per_road`, `strategy`, `custom_costs`) -> `InterventionOptimizeResponse`.

## Added for driver photo checks, analytics and the improvement tracker

Errors use the same envelope as above. Full schemas: `backend/schemas/observations.py` and `/docs`.

### `POST /api/speed/observe` (additions)
Public. Optional request field `source`: `"gps"` or `"simulated"`. Only readings that carry it are stored (no coordinates).
The response adds `reported_hazards[]`: `{hazard_type, distance_m, report_count, latest_reported_at, is_verified: false}`.

### `POST /api/driver/photo-check` (public) and `POST /api/vision/photo-check` (official)
Multipart `file` (JPEG, PNG or WebP, up to 10 MB) and optional `er_id`. The photo is not stored.
Returns `er_id, image_width, image_height, potholes, road_users, weather, day_night, low_light`.
Each model finding has `status: "checked" | "unavailable"`. A model that is not installed is `unavailable`, never "nothing found".

### `GET /api/analytics/speed?source=gps|simulated&limit=` (official)
`readings_by_source`, `min_readings_for_hotspot`, `hotspots[]`, and `design_gap` (from passports, not traffic).

### `GET /api/analytics/visibility?limit=` (official)
Photo counts by day/night, weather, visibility and brightness, plus `roads[]` and `recent[]`.

### `/api/improvements` (official)
- `GET /api/improvements?er_id=` lists tracked work.
- `POST /api/improvements` `{er_id, category, note?, planned_cost_inr?}` returns 201.
- `PATCH /api/improvements/{id}/status` `{status: "planned" | "in_progress" | "completed"}`, one step at a time.
- `POST /api/improvements/{id}/photos` multipart `file`, `stage: "before" | "after"`.
- `POST /api/improvements/{id}/verify` `{outcome: "worked" | "partly_worked" | "not_worked", note}`; needs completed work and an after photo.
- `DELETE /api/improvements/{id}` returns 204, only for planned work.
