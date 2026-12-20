# Frontend and backend integration (20 December 2026)

## Pages and the endpoints behind them

| Page | Endpoints | Access |
|---|---|---|
| `/login` | `POST /api/auth/login`, `GET /api/auth/me` | Public |
| `/drive/live` | `GET /api/driver/roads`, `GET /api/driver/roads/{id}`, `POST /api/speed/observe` | Public |
| `/drive/photo` | `POST /api/driver/photo-check` | Public |
| `/drive/report` | `POST /api/hazards` | Public |
| `/drive/settings` | none (browser speech, saved on the device) | Public |
| `/`, `/map`, `/passport` | roads, summary, risk and assessment endpoints | Official |
| `/inspect` | `POST /api/vision/photo-check`, `/api/vision/night-hazards`, `/api/vision/analyze`, `/api/roads/{id}/assessment/image` | Official |
| `/speed` | `GET /api/analytics/speed` | Official |
| `/visibility` | `GET /api/analytics/visibility` | Official |
| `/plan` | `GET /api/interventions`, `POST /api/interventions/optimize` | Official |
| `/verify` | `/api/improvements` (list, create, status, photos, verify, delete) | Official |

## Module status

| Module | Status |
|---|---|
| Road Safety Passport | Connected |
| Speed-geometry intelligence and curve warnings | Connected |
| YOLO pothole detector | Connected (low recall) |
| Road-user (night hazard) detector | Connected |
| Random Forest weather classifier | Connected |
| Day/night classifier | Wired, **model file missing** |
| OpenCV low-light assessment | Connected |
| Intervention optimiser | Connected |

## Added in this round

- Backend: photo check, speed and visibility analytics, improvement tracker, curve and report warnings in the speed response. Contract additions are in `docs/API_CONTRACT.md` and `frontend/API.md`.
- Frontend: RoadGuard AI identity, split mobile-first driver pages, voice settings, three analytics and tracker pages, loading skeletons, a clearer offline message.

Test results are in `reports/FINAL_E2E_TEST_REPORT.md`; gaps are in `reports/FINAL_KNOWN_LIMITATIONS.md`.
