# API the frontend expects

The SafeWay Twin frontend calls these endpoints, served by `backend/` under `/api/...`. Note that the older
`docs/api_contract.md` still describes `/api/v1/...` paths for most of them.

## Who can call what

Drivers have no account. Road authority officials sign in and send `Authorization: Bearer <token>`.

| Open to anyone | Signed-in officials only |
|---|---|
| `GET /api/health` | `GET /api/roads`, `/summary`, `/{er_id}`, `/{er_id}/risk` |
| `POST /api/auth/login` | `GET /api/auth/me` |
| `GET /api/driver/roads`, `/roads/{er_id}` | `GET /api/interventions`, `POST /api/interventions/optimize` |
| `POST /api/speed/observe` | `POST /api/vision/analyze` |
| `POST /api/hazards` | `GET /api/hazards` |

A missing or expired token gets `401 AUTH_REQUIRED` or `401 INVALID_TOKEN`; the UI then returns to sign-in.

```json
// POST /api/auth/login
{ "username": "name", "password": "..." }
// 200
{ "token": "...", "expires_in": 28800, "user": { "username": "name", "role": "authority" } }
```

Wrong details give `401 BAD_CREDENTIALS`; five failures in five minutes give `429 TOO_MANY_ATTEMPTS`.

`GET /api/driver/roads` returns `{ "items": [{ "er_id", "road_name", "risk_tier" }] }` (a few critical roads).
`GET /api/driver/roads/{er_id}` returns those plus `road_category`, `design_speed_kmph` and GeoJSON `geometry`,
and nothing about population or facilities.

All responses are JSON. Coordinates are EPSG:4326 (`lon`, `lat`); times are UTC ISO-8601.

## Errors

Every error uses one envelope. The UI shows `message`, and treats `404`, `501`, `502`, `503` and `504`
(and network failures) as "not available yet" rather than a crash.

```json
{ "error": { "code": "SEGMENT_NOT_FOUND", "message": "Road segment ER_ID 42 was not found.", "details": { "er_id": 42 } } }
```

FastAPI's default validation body (`{"detail": [...]}`) is also understood, as `VALIDATION_ERROR`.

## Endpoints

| Method | Path | Used by | Status in the repo today |
|---|---|---|---|
| GET | `/api/health` | Sidebar status lamp | Data exists |
| GET | `/api/roads/summary` | Dashboard, map filters | Data exists. **Not in the backend brief: please add** |
| GET | `/api/roads` | Map, Dashboard watchlist, Driver quick picks | Data exists |
| GET | `/api/roads/{er_id}` | Passport, Driver | Data exists |
| GET | `/api/roads/{er_id}/risk` | Passport: contributing risks, confidence, evidence | Needs a factor breakdown |
| POST | `/api/speed/observe` | Driver | `src/speed` exists; `route_warnings.py` missing |
| POST | `/api/hazards` | Driver: report a hazard | Not built |
| POST | `/api/vision/analyze` | AI Inspection | Pothole model missing |
| GET | `/api/interventions` | Planner list | Data exists |
| POST | `/api/interventions/optimize` | Planner budget plan | Needs costs and effects per treatment |

### GET /api/health

```json
{ "status": "ok", "service": "safeway-twin", "version": "0.1.0", "passports_loaded": 71049 }
```

### GET /api/roads/summary

Network-wide counts, straight from `passport_split_summary.json` plus the filter lists.
`visibility` is `null` until the visibility module exists; the Dashboard then says "Awaiting vision module".

```json
{
  "total_segments": 71049,
  "risk_tier_distribution": { "low": 0, "medium": 0, "high": 0, "critical": 0 },
  "surface_distribution": { "paved": 0, "unpaved": 0, "unknown": 0 },
  "intervention_distribution": { "school_zone_rumble_strips_and_signage": 0 },
  "school_zone_segments": 0,
  "speed_incompatible_segments": 0,
  "unique_districts": 0,
  "districts": [27, 119],
  "road_categories": ["MDR", "ODR", "SH", "VR"],
  "visibility": null
}
```

(Zeros are placeholders for the shape; the real values come from the file.)

When the visibility module exists, `visibility` can be
`{ "segments_assessed": 0, "low_visibility_segments": 0, "by_condition": { "foggy": 0 } }`.

### GET /api/roads

Query: `bbox=min_lon,min_lat,max_lon,max_lat`, `district_id`, `road_category`, `risk_tier`
(`low|medium|high|critical`), `school_zone_only` (bool), `include_geometry` (bool), `limit` (1–1000), `offset`.
Sorted by `passport_risk_score`, highest first. The map asks for 1,000 at a time within the visible area.

```json
{
  "total": 2550, "limit": 1000, "offset": 0,
  "items": [{
    "er_id": 1026471, "district_id": 478,
    "road_name": "Musuri Thuraiyur Attur road", "road_category": "SH", "surface_clean": "paved",
    "length_m": 19900.0, "min_curve_radius_m": 31.0,
    "design_speed_kmph": 80, "advisory_speed_kmph": 30, "speed_geometry_gap_kmph": 50,
    "school_zone_flag": 1, "passport_risk_score": 68.4, "risk_tier": "critical",
    "recommended_intervention": "school_zone_rumble_strips_and_signage",
    "centroid": { "lat": 11.2, "lon": 78.6 },
    "geometry": { "type": "LineString", "coordinates": [[78.6, 11.2], [78.61, 11.21]] }
  }]
}
```

### GET /api/roads/{er_id}

Every passport column for one segment (all columns of `tn_road_safety_passport_full.parquet` except the raw
geometry), plus the list-item fields above with `geometry` as GeoJSON. `404 SEGMENT_NOT_FOUND` for an unknown ID.

### GET /api/roads/{er_id}/risk

Why the score is what it is. Every field is optional; the Passport shows what it gets and says what is missing.

```json
{
  "er_id": 1026471,
  "passport_risk_score": 68.4,
  "dynamic_risk_score": 71.0,
  "contributing_factors": [
    { "code": "sharp_curves", "label": "Sharp curves", "value": 7, "unit": "curves", "contribution": 18.5, "detail": "7 curves under 100 m radius" }
  ],
  "confidence": { "score": 0.72, "level": "medium", "missing_inputs": ["field_inspection"] },
  "evidence": [
    { "source": "pmgsy_drrp", "label": "Road geometry", "status": "present", "detail": "384 vertices" }
  ]
}
```

`contributing_factors` may also be plain strings. `confidence` may be a bare number (0–1 or 0–100).
Without `evidence`, the Passport lists which inputs the passport record itself has.

### POST /api/speed/observe

Body is the existing `src/speed/schemas.py` `TelemetryPoint`; the response is its `SegmentEvaluationResult`
(`model_dump(mode="json")`). The Driver page sends:

```json
{
  "lat": 11.5054, "lon": 76.4864, "observed_speed_kmph": 72.4,
  "er_id": 1017234, "chainage_m": 675, "direction": "forward",
  "timestamp_utc": "2026-12-16T12:54:00Z", "weather_condition": "day_clear"
}
```

`er_id` and `chainage_m` are sent only in simulated mode; live GPS sends position and speed only.
Fields the UI reads: `matched_er_id`, `road_name`, `chainage_m`, `snap_distance_m`, `compatibility_status`,
`voice_alert_code`, `recommended_speed_message`, `speed_comparison.*`, `next_hazard`, `upcoming_hazards[]`
(`hazard_id`, `hazard_type`, `distance_m`, `time_to_hazard_s`, `curve_radius_m`, `target_advisory_speed_kmph`,
`is_high_risk_approach`), `mismatch.*`.

### POST /api/hazards

```json
{
  "hazard_type": "pothole", "lat": 11.5054, "lon": 76.4864, "er_id": 1017234,
  "description": "deep pothole on the left lane", "source": "driver_app", "reported_at": "2026-12-16T12:54:00Z"
}
```

Reply `201` with the stored report (any JSON); the UI only shows "Reported".

### POST /api/vision/analyze

`multipart/form-data`: `file` (JPEG/PNG/WebP, the UI caps it at 10 MB) and optional `lat`, `lon`, `er_id`.
If the model is not loaded, answer `503 VISION_MODEL_UNAVAILABLE`.

```json
{
  "model": { "name": "yolov8n-pothole", "version": "1" },
  "hazards": [
    { "label": "pothole", "confidence": 0.87, "bbox_norm": [0.52, 0.71, 0.18, 0.09] }
  ],
  "weather_class": "day_clear",
  "low_visibility_index": 0.12,
  "visibility_metrics": { "brightness": 0.61, "contrast": 0.42 }
}
```

`bbox_norm` is YOLO order: `[x_center, y_center, width, height]`, each 0–1. `detections` is accepted in
place of `hazards`.

### GET /api/interventions

Query: `district_id`, `limit`. Segments whose recommendation is not `routine_monitoring`, highest score first.
Same item shape as `/api/roads`, wrapped as `{ "total": 0, "items": [...] }`.

### POST /api/interventions/optimize

```json
{ "budget_inr": 2500000, "district_id": 478, "max_segments": 50, "prioritize_school_zones": true }
```

```json
{
  "budget_inr": 2500000, "allocated_inr": 2380000, "expected_risk_reduction_total": 214.5,
  "selected_interventions": [
    {
      "priority_rank": 1, "er_id": 993946, "road_name": "Deevattipatti to Danishpet Bommidi Road",
      "risk_tier": "critical", "passport_risk_score": 83.7,
      "intervention_type": "school_zone_rumble_strips_and_signage",
      "estimated_cost_inr": 180000, "expected_risk_reduction": 22.1, "benefit_cost_ratio": 1.23
    }
  ]
}
```

Until the team supplies a cost and an effect for each treatment, answer `501 OPTIMIZER_NOT_CONFIGURED`.
The UI never invents these figures.
