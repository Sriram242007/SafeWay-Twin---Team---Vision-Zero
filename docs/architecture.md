# RoadGuard AI — System Architecture

## 1. Architectural Overview

**RoadGuard AI** (`SafeWay Twin`) uses a modular, domain-driven monorepo layout separating:
1. **Offline Data & Feature Pipelines (`src/preprocessing/`)** — Already implemented and verified.
2. **Core Domain Engines (`src/geospatial/`, `src/speed/`, `src/vision/`, `src/risk_engine/`, `src/interventions/`)** — Framework-agnostic Python packages (currently empty scaffolds awaiting next-phase implementation).
3. **API Serving Layer (`backend/`)** — FastAPI + Pydantic service exposing endpoints defined in [api_contract.md](api_contract.md).
4. **User & Authority Interface (`frontend/`)** — React.js + Vite + Leaflet interactive map, driver voice alert client, and authority decision-support dashboard.

---

## 2. Module Responsibilities & Data Flow

```text
[data/processed/]
   ├── road_safety_passport/ ──► src/geospatial/ (segment lookup, map-matching, geometry)
   ├── morth/                ──► src/risk_engine/ (dynamic day-night & prior-calibrated risk)
   ├── bharatpothole_yolo/   ──► src/vision/      (YOLO nano / OpenVINO defect + OpenCV visibility)
   └── indiascene365_weather/──┘
                                      │
          src/speed/ ◄────────────────┼──► src/interventions/
     (advisory vs GPS speed)          │   (budget optimizer + closed-loop verification)
                                      ▼
                                  backend/ (FastAPI REST API + PostgreSQL/PostGIS + Open-Meteo)
                                      │
                                      ▼
                                  frontend/ (React + Vite + Leaflet + Web Speech API)
```

### Module Specifications

| Directory | Responsibility | Primary Stack |
| :--- | :--- | :--- |
| `src/preprocessing/` | Raw data auditing, cleaning, feature engineering, leak-free splits | GeoPandas, Shapely, PyArrow, OpenCV, Scikit-learn |
| `src/geospatial/` | Segment indexing, GPS-to-road map matching, OSMnx/PostGIS spatial queries | OSMnx, GeoPandas, Shapely, Pyproj |
| `src/speed/` | Curve advisory speed calculation, speed–geometry gap scoring, harsh-braking hotspot detection | NumPy, SciPy |
| `src/vision/` | Low-light/fog/rain visibility scoring (`low_visibility_index`) and pothole/pedestrian/animal detection | OpenCV, YOLO nano, OpenVINO |
| `src/risk_engine/` | Dynamic Day–Night Risk Assessment, Road Safety Passport state, MoRTH prior calibration | Scikit-learn, Pandas, NumPy |
| `src/interventions/` | Cost-effective intervention ranking under budget constraints and before/after verification | SciPy / Scikit-learn / LP optimization |
| `backend/` | FastAPI endpoints, request validation, Open-Meteo weather integration, PostGIS persistence | FastAPI, Uvicorn, Pydantic |
| `frontend/` | Driver alert view (multilingual Web Speech API + offline hazard cache) & Authority dashboard | React, Vite, Leaflet |

---

## 3. Core Architectural Principles

- **Contract-First Integration:** `backend/` routes must adhere strictly to [api_contract.md](api_contract.md).
- **Spatial CRS Discipline:** Store and exchange geometries in `EPSG:4326` (WGS84); execute all distance, buffer, and curvature calculations in `EPSG:32644` (UTM Zone 44N for Tamil Nadu).
- **Strict Layer Isolation:** `src/*` domain modules do not import `backend/` or `frontend/`.
- **Leak-Free Evaluation:** Every ML model trained on `data/processed/` must train on `train`, tune on `val`, and report final metrics exclusively on `test`.
