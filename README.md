<<<<<<< HEAD
# RoadGuard AI (`SafeWay Twin`)

**RoadGuard AI** is a software-based intelligent rural road and highway safety platform built in the `SafeWay Twin` repository. It connects digital road-design auditing, Speed–Geometry Intelligence, Dynamic Day–Night & Weather Visibility Assessment, camera-based hazard detection, and budget-aware infrastructure intervention planning.

---

## Core Innovations

1. **Road Safety Passport** — Updatable segment-level digital safety profile integrating geometry, surface condition, VRU/school exposure, and evidence confidence.
2. **Speed–Geometry Intelligence** — Evaluates observed vehicle speeds against curve-derived engineering advisory speeds ($V = \sqrt{127 R_{\min}(e+f)}$) rather than relying solely on posted limits.
3. **Dynamic Day–Night & Weather Risk Assessment** — Combines OpenCV luminance/contrast/dark-channel haze metrics with lightweight YOLO nano pothole & road-user detection.
4. **Budget-Aware Intervention Optimizer** — Prioritizes practical low-cost engineering treatments (chevron signs, solar studs, school-zone rumble strips, lighting, surface upgrades).
5. **Closed-Loop Safety Verification** — Tracks corrective actions and re-scores road segments with before-and-after field evidence.

---

## Repository Structure

```text
SafeWay Twin/
├── AGENTS.md                         # Mandatory project & AI agent rules
├── README.md                         # Project overview & quickstart
├── .gitignore                        # Excludes .venv, caches, secrets, large datasets
├── backend/                          # FastAPI service layer (scaffold)
├── frontend/                         # React + Vite + Leaflet UI (scaffold)
├── data/
│   ├── dataset_manifest.template.yaml # Versioned data contract & checksum template
│   └── processed/                    # Preprocessed & leak-free split outputs (gitignored)
├── docs/
│   ├── architecture.md               # System architecture & module boundaries
│   ├── api_contract.md               # REST API contract (OpenAPI-aligned spec)
│   ├── data_pipeline.md              # Data audit, preprocessing & split methodology
│   └── developer_setup.md            # Python 3.14 environment setup guide
├── src/
│   ├── preprocessing/                # Completed & verified data preprocessing pipeline
│   ├── geospatial/                   # Road network, curvature & PostGIS module (scaffold)
│   ├── risk_engine/                  # Dynamic passport & risk fusion engine (scaffold)
│   ├── vision/                       # OpenCV visibility & YOLO nano inference (scaffold)
│   ├── speed/                        # Speed-geometry compatibility engine (scaffold)
│   └── interventions/                # Budget optimizer & verification tracker (scaffold)
└── tests/
    └── test_preprocessed_splits.py   # Pytest suite verifying split integrity & zero leakage
```

---

## Preprocessed Dataset Baseline

| Dataset | Output Path | Records / Images | Split Strategy (70 / 15 / 15) |
| :--- | :--- | :--- | :--- |
| **TN Road Safety Passport** | `data/processed/road_safety_passport/` | `71,049` road segments (`38` districts) | District-grouped stratified split (`50,786` / `9,709` / `10,554`), **0** district overlap |
| **BharatPotHole YOLO** | `data/processed/bharatpothole_yolo/` | `6,988` unique images (`11,539` bboxes) | Video-session grouped stratified split (`4,735` / `1,068` / `1,185`), **0** session overlap |
| **IndiaScene365 Weather** | `data/processed/indiascene365_weather/` | `736` unique images (`17` OpenCV features) | MD5-deduplicated stratified split (`515` / `110` / `111`), **0** MD5 overlap |
| **MoRTH 2024 Priors** | `data/processed/morth/` | `6` cleaned tables + `morth_risk_priors.json` | Calibration priors (`70.28%` overspeeding fatality share; `69.1%` VRU share) |

---

## Quickstart: Python Environment & Verification

See [docs/developer_setup.md](docs/developer_setup.md) for full instructions. To verify the preprocessed datasets with the existing `.venv`:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_preprocessed_splits.py -v
```

---

## Documentation Index

- [Architecture Overview](docs/architecture.md)
- [Data Pipeline & Split Methodology](docs/data_pipeline.md)
- [REST API Contract](docs/api_contract.md)
- [Developer Environment Setup](docs/developer_setup.md)
- [Dataset Manifest Template](data/dataset_manifest.template.yaml)
=======
# SafeWay-Twin---Team---Vision-Zero
>>>>>>> 95f9ef1bf230adf3731bad5e3961bee974ceecd4
