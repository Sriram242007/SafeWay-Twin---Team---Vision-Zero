# RoadGuard AI — REST API Contract (`v1`)

- **Base URL:** `/api/v1`
- **Protocol:** JSON over HTTPS (FastAPI + Pydantic)
- **Coordinate Reference System:** `EPSG:4326` (`[lon, lat]`) for all API payloads and GeoJSON responses
- **Speed Units:** `km/h` · **Distance Units:** `meters` · **Timestamps:** ISO-8601 UTC

---

## 1. Standard Error Envelope

All `4xx` / `5xx` responses return:
```json
{
  "error": {
    "code": "SEGMENT_NOT_FOUND",
    "message": "Road segment ER_ID 9999999 was not found.",
    "details": {}
  }
}
```

---

## 2. Health & System Status

### `GET /api/v1/health`
Returns service readiness and loaded model/passport index metadata.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "service": "roadguard-ai",
  "version": "1.0.0",
  "passports_loaded": 71049
}
```

---

## 3. Road Safety Passports (Core Innovation 1)

### `GET /api/v1/passports`
Query road segments by bounding box, district, risk tier, or school-zone flag.

**Query Parameters:**
- `bbox` (optional, string): `min_lon,min_lat,max_lon,max_lat`
- `district_id` (optional, int)
- `risk_tier` (optional, enum): `low | medium | high | critical`
- `school_zone_only` (optional, bool, default `false`)
- `limit` (optional, int, default `100`, max `1000`)
- `offset` (optional, int, default `0`)

**Response `200 OK`:**
```json
{
  "total": 12285,
  "limit": 100,
  "offset": 0,
  "items": [
    {
      "er_id": 1845258,
      "district_id": 478,
      "road_name": "Melarasampattu Road",
      "road_category": "RR(VR)",
      "surface_clean": "paved",
      "length_m": 1420.5,
      "min_curve_radius_m": 42.3,
      "design_speed_kmph": 40.0,
      "advisory_speed_kmph": 35.0,
      "speed_geometry_gap_kmph": 5.0,
      "school_zone_flag": 1,
      "passport_risk_score": 54.8,
      "risk_tier": "high",
      "recommended_intervention": "school_zone_rumble_strips_and_signage",
      "centroid": { "lat": 12.1452, "lon": 79.1234 }
    }
  ]
}
```

### `GET /api/v1/passports/{er_id}`
Returns the full Road Safety Passport record for a single `ER_ID`, including GeoJSON geometry, VRU exposure metrics, evidence confidence, and verification history.

---

## 4. Speed–Geometry Intelligence (Core Innovation 2)

### `POST /api/v1/speed/evaluate`
Evaluates whether observed GPS speed is compatible with road geometry and active weather/visibility conditions.

**Request Body:**
```json
{
  "lat": 12.1452,
  "lon": 79.1234,
  "observed_speed_kmph": 62.0,
  "er_id": 1845258,
  "weather_condition": "rainy"
}
```

**Response `200 OK`:**
```json
{
  "matched_er_id": 1845258,
  "design_speed_kmph": 40.0,
  "geometry_advisory_speed_kmph": 35.0,
  "weather_adjusted_advisory_speed_kmph": 25.0,
  "observed_speed_kmph": 62.0,
  "excess_speed_kmph": 37.0,
  "compatibility_status": "UNSAFE_CRITICAL",
  "voice_alert_code": "SHARP_CURVE_SLOW_DOWN",
  "recommended_speed_message": "Sharp curve ahead. Reduce speed to 25 km/h."
}
```

---

## 5. Camera Visibility & Hazard Assessment (Core Innovation 3)

### `POST /api/v1/vision/assess`
Accepts a dashcam/survey image (`multipart/form-data`: `file`, optional `lat`, `lon`, `er_id`) and returns OpenCV visibility metrics + YOLO nano hazard detections (`pothole`, `pedestrian`, `animal`, `sign_faded`).

**Response `200 OK`:**
```json
{
  "weather_class": "foggy",
  "low_visibility_index": 0.68,
  "visibility_metrics": {
    "mean_luminance": 94.2,
    "michelson_contrast": 0.41,
    "laplacian_var": 312.5,
    "dark_channel_mean": 0.48
  },
  "hazards": [
    {
      "label": "pothole",
      "confidence": 0.87,
      "bbox_norm": [0.52, 0.71, 0.14, 0.08]
    }
  ]
}
```

---

## 6. Dynamic Day–Night Risk Fusion (Core Innovation 3)

### `POST /api/v1/risk/score`
Computes real-time segment risk fusing static Road Safety Passport geometry, live weather/visibility, MoRTH priors, and recent vision/near-miss evidence.

**Request Body:**
```json
{
  "er_id": 1845258,
  "time_of_day": "night",
  "weather_class": "foggy",
  "low_visibility_index": 0.68,
  "recent_pothole_count": 2,
  "harsh_braking_events_7d": 4
}
```

**Response `200 OK`:**
```json
{
  "er_id": 1845258,
  "base_passport_score": 54.8,
  "dynamic_risk_score": 76.4,
  "dynamic_risk_tier": "critical",
  "contributing_factors": [
    "speed_geometry_gap",
    "low_visibility_fog_night",
    "school_zone_exposure",
    "pothole_cluster"
  ]
}
```

---

## 7. Budget-Aware Intervention Optimizer (Core Innovation 4)

### `POST /api/v1/interventions/optimize`
Ranks candidate road safety interventions across a district or corridor to maximize risk reduction within a fixed budget.

**Request Body:**
```json
{
  "district_id": 478,
  "budget_inr": 2500000,
  "max_segments": 50,
  "prioritize_school_zones": true
}
```

**Response `200 OK`:**
```json
{
  "district_id": 478,
  "budget_inr": 2500000,
  "allocated_inr": 2460000,
  "expected_risk_reduction_total": 412.5,
  "selected_interventions": [
    {
      "er_id": 1845258,
      "intervention_type": "school_zone_rumble_strips_and_signage",
      "estimated_cost_inr": 85000,
      "expected_risk_reduction": 18.4,
      "benefit_cost_ratio": 0.216
    }
  ]
}
```

---

## 8. Near-Miss Reporting & Closed-Loop Verification (Core Innovation 5)

### `POST /api/v1/reports/near-miss`
Submits a harsh-braking or community near-miss indicator linked to an `er_id` or `[lat, lon]`.

### `POST /api/v1/passports/{er_id}/verify`
Records corrective-action completion evidence (after-photo / inspection timestamp), updates verification status (`verified_corrected`), and triggers Passport risk re-scoring.

---

## 9. Authentication and Driver Access (implemented under `/api`, not `/api/v1`)

Drivers are anonymous. Road authority officials sign in with `POST /api/auth/login` and send `Authorization: Bearer <token>` on network, risk, vision and intervention routes. Accounts are created on the server with `python -m backend.manage_users add <username>`; there is no self-signup. The public driver screen uses `GET /api/driver/roads` and `GET /api/driver/roads/{er_id}`. Request and response shapes: `frontend/API.md`.
