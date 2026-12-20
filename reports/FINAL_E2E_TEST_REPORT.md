# SafeWay Twin (RoadGuard AI): final end-to-end test report

Date: 20 December 2026. Base commit `cd60f9e` plus uncommitted work. Only tests that actually ran are listed.

## Setup

- Browser tests: desktop app's built-in browser, Vite dev server on 5173, FastAPI on 8000 with a throwaway SQLite database and a local test account.
- Road used throughout: **ER 1017234, Gudalur Sulthan Bathery Road** (real passport data).
- Photos: the repo's pothole demo image (daytime), one ACDC night frame from `reports/nighttime_hazard/examples/`, and a **synthetic** fog image made by hazing the demo image (the repo has no foggy sample).

## Test A: driver

| # | Step | Result |
|---|---|---|
| 1 | Open Driver Access | Pass |
| 2 | Simulate a vehicle route | Pass |
| 3 | Retrieve an actual road segment | Pass |
| 4 | Approach a sharp curve | Pass |
| 5 | Advance voice warning | Pass for the speech request, for example "Sharp curve in 250 metres. Slow to 20." Audible sound was not checked by ear. |
| 6 | Upload a pothole image | Upload passed |
| 7 | YOLO inference | Ran. The pothole model reported **none found** on the demo image. The road-user model found cars, people, a motorcycle and a truck. |
| 8 | Upload a foggy image | Upload passed (synthetic image) |
| 9 | Weather classification | Ran, but **wrong**: the synthetic fog image was classed "Clear" at 62.5%. OpenCV rated its visibility "Poor" (index 0.63). |
| 10 | Upload a nighttime image | Pass. OpenCV screened it as dark. |
| 11 | Day/night and OpenCV assessment | **Fail / not run for day/night**: `day_night_classifier.joblib` is not in the repository, so the app shows "Not checked". OpenCV assessment passed. |

A driver hazard report (pothole, simulated position) and the voice settings page also worked.

## Test B: authority

| # | Step | Result |
|---|---|---|
| 1 | Login | Pass |
| 2 | Dashboard | Pass (71,049 passports) |
| 3 | GIS map | Pass |
| 4 | Select a road on the map | Pass (ER 1014294 selected by clicking) |
| 5 | Road Safety Passport | Pass (ER 1017234) |
| 6 | Geometry and speed risk | Pass |
| 7 | Image analysis findings | Pass, except day/night (model file missing) |
| 8 | Generate interventions | Pass |
| 9 | Apply a budget | Pass: ₹25 lakh, ₹24.6 lakh allocated over 29 segments, district 542 |
| 10 | Review prioritised improvements | Pass |

Also passed: speed analytics (simulated readings shown separately from GPS), visibility analytics, and the improvement tracker (plan, start, complete, after photo, verdict).

## Test C: consistency (ER 1017234)

- The same ID and name appeared in the driver view, passport, photo inspection, speed analytics, planner and tracker.
- The driver report showed on the passport and was counted in the tracker.
- The passport's 20 km/h curve advisory matched the driver's "Slow to 20" warning on a sharp curve.
- **Difference seen:** the passport's risk score is 91.6, while the assessment panel's "Road design" score for the same road is 93. They come from different calculations in the backend; this was not investigated further.

## Test D: failure handling

| Case | How tested | Result |
|---|---|---|
| Missing model weights | pytest, and live for day/night | Reported as unavailable |
| Corrupted image | pytest and browser | `INVALID_IMAGE` shown |
| Invalid GPS | pytest | Rejected |
| Invalid road ID | pytest and browser | `SEGMENT_NOT_FOUND` shown |
| Backend unavailable | browser | First showed "Not available yet, status 502"; fixed, now "The server is offline" (retested) |
| Authentication failure | pytest and browser | "Wrong username or password"; official pages redirect to sign-in |
| Empty image results | pytest and browser | "None found", with a note that this does not prove the road is clear |

## Automated tests

| Suite | Result |
|---|---|
| `tests/test_end_to_end.py` | 30 passed, 1 skipped (needs the real day/night model) |
| All other `tests/` | 93 passed, 14 failed |
| **Total pytest** | **123 passed, 14 failed, 1 skipped** |
| Frontend `vitest` | 49 passed |
| `oxlint` | 0 errors, 3 warnings (set-state-in-effect) |
| `vite build` | Succeeded |
| Layout at 375 px | 13 pages, no horizontal overflow (overflow only; not a visual review of each page) |

### The 14 failures

All need data or model files that are not on this machine or not in the repository:

- `test_acdc_nighttime_preprocessing.py`: 2
- `test_pothole_vision.py`: 2
- `test_risk_intelligence_engine.py`: 1 (day/night model)
- `test_nighttime_hazard_detector.py`: 1
- `test_preprocessed_splits.py`: 4 (hard-coded paths from another computer)
- `test_visibility_intelligence.py`: 4

`tests/test_critical_fixes.py` was edited: one test read `frontend/src/pages/Driver.jsx`, which was split into `frontend/src/drive/`. It now reads the new files and checks the same two things.
