<div align="center">

# 🛣️ RoadGuard AI
### Intelligent Road Safety Intelligence for Rural Roads & Highways

**RoadGuard AI** is the safety-intelligence platform developed in the **SafeWay Twin** repository. It brings road-network data, geometric risk, vehicle-speed observations, visibility conditions, visual hazard evidence, and practical infrastructure interventions into one modular decision-support system.

[![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/Frontend-React-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Status](https://img.shields.io/badge/Project-Research%20Prototype-5865F2)](#project-status)

[**Explore the repository**](https://github.com/Sriram242007/SafeWay-Twin---Team---Vision-Zero) · [Architecture](docs/architecture.md) · [Data pipeline](docs/data_pipeline.md) · [API contract](docs/api_contract.md)

</div>

---

## 📌 Overview

Road safety decisions are often made using disconnected information: road inventories, design geometry, posted speed limits, accident statistics, surface-condition reports, and observations from the field. RoadGuard AI is designed to bring these signals together at the **road-segment level**.

The platform's central concept is the **Road Safety Passport**: an updatable digital profile for each road segment. It combines the segment's geometry and surrounding exposure with surface information, risk indicators, supporting evidence, and potential engineering treatments. Additional intelligence modules evaluate speed compatibility, visibility, and camera-detected hazards.

> **Project focus:** rural roads and highways, with the current processed road-network baseline covering Tamil Nadu, India.

## ✨ Core Capabilities

| Capability | What it does | Key signals / outputs |
|---|---|---|
| **Road Safety Passport** | Builds an updatable safety profile for each road segment. | Road geometry, surface condition, nearby habitation and facilities, school/VRU exposure, risk tier, evidence confidence, and recommended interventions. |
| **Speed–Geometry Intelligence** | Compares observed vehicle speed with a curve-derived engineering advisory speed instead of relying only on posted limits. | Minimum curve radius, design/advisory speed, observed speed, speed gap, and incompatibility indicators. |
| **Day–Night & Weather Visibility Assessment** | Extracts image-based indicators associated with poor visibility and changing road conditions. | OpenCV luminance, contrast, edge, colour, and dark-channel features; weather-condition classification inputs. |
| **Camera-Based Hazard Detection** | Uses lightweight vision models to identify road hazards and road users in image/video inputs. | Pothole and road-user detections, with visual evidence for downstream risk assessment. |
| **Budget-Aware Intervention Planning** | Helps prioritize practical engineering treatments under limited budgets. | Candidate treatments such as chevron signs, solar road studs, school-zone rumble strips, lighting, and surface upgrades. |
| **Closed-Loop Safety Verification** | Supports follow-up assessment after a corrective action is completed. | Before/after field evidence and updated segment-level safety information. |

### Speed–Geometry Principle

For a horizontal curve, the engineering advisory-speed relationship used as a basis for the module is:

\[
V = \sqrt{127\,R_{\min}(e+f)}
\]

Where:

- `V` is the advisory speed in km/h.
- `R_min` is the minimum curve radius in metres.
- `e` is the superelevation rate.
- `f` is the side-friction factor.

The result is an **engineering advisory indicator**, not a substitute for a road-authority-approved design or field assessment. The coefficients and applicable standards must be validated for the road context before operational use.

## 🧭 System Workflow

The diagram below illustrates the intended end-to-end architecture. Individual modules may be at different implementation stages; see [Project Status](#project-status).

```mermaid
flowchart TD
    A[Road network, facilities and surface datasets] --> B[Data audit and preprocessing]
    C[Road images and video] --> B
    D[Weather and accident-statistics sources] --> B
    B --> E[Leak-free processed datasets]
    E --> F[Road Safety Passport]
    E --> G[Speed–Geometry Intelligence]
    E --> H[Visibility and Hazard Assessment]
    F --> I[Risk Assessment and Evidence Fusion]
    G --> I
    H --> I
    I --> J[Budget-Aware Intervention Planning]
    J --> K[Field Action and Follow-up Evidence]
    K --> I
    I --> L[API and Decision-Support Interface]
```

## 🗂️ Repository Structure

The repository is organized as a modular monorepo. The main directories and documented responsibilities are shown below.

```text
SafeWay-Twin---Team---Vision-Zero/
├── AGENTS.md                         # Project rules and AI-agent instructions
├── README.md                         # Project overview and quickstart
├── .env.example                      # Example local environment configuration
├── .gitignore                        # Excludes secrets, caches and large local data
├── requirements.txt                  # Pinned Python dependencies
├── yolov8n.pt                        # YOLO nano model weights
│
├── backend/                          # FastAPI service layer
├── frontend/                         # React + Vite + Leaflet interface
│
├── data/
│   └── dataset_manifest.template.yaml # Dataset paths, expected counts and split policy
│   # data/raw/ and data/processed/ are local and git-ignored
│
├── docs/
│   ├── architecture.md               # System architecture and module boundaries
│   ├── api_contract.md               # REST API contract
│   ├── data_pipeline.md              # Data audit, features and split methodology
│   └── developer_setup.md            # Python environment setup
│
├── models/                           # Model-related assets
├── reports/                          # Reports and evaluation artefacts
├── runs/pothole/                     # Pothole experiment outputs
│
├── src/
│   ├── preprocessing/                # Dataset auditing and preprocessing pipeline
│   ├── geospatial/                   # Road geometry and geospatial operations
│   ├── risk_engine/                  # Segment risk and evidence fusion
│   ├── vision/                       # Visibility and visual hazard analysis
│   ├── speed/                        # Speed–geometry compatibility
│   └── interventions/                # Intervention planning and verification
│
└── tests/
    └── test_preprocessed_splits.py   # Processed-dataset split-integrity tests
```

> **Data availability:** raw and processed datasets are excluded from Git because of their size and data-management requirements. Cloning the repository does not automatically download `data/processed/`. Prepare or obtain the local data outputs described in the dataset manifest before running data-dependent tests.

## 📊 Preprocessed Dataset Baseline

The following figures describe the processed baseline documented for the project. Split counts use an approximate **70% / 15% / 15%** train/validation/test allocation, with grouping or deduplication applied to reduce data leakage.

| Dataset | Processed output | Baseline size | Split / integrity check |
|---|---|---:|---|
| **Tamil Nadu Road Safety Passport** | `data/processed/road_safety_passport/` | **71,049** road segments across **38** districts | District-grouped: `50,786 / 9,709 / 10,554`; **0 district overlap** between splits. |
| **BharatPotHole** | `data/processed/bharatpothole_yolo/` | **6,988** unique images; **11,539** bounding boxes across **162** video sessions | Video-session grouped: `4,735 / 1,068 / 1,185`; **0 session overlap** and **0 MD5 overlap**. |
| **IndiaScene365 Weather** | `data/processed/indiascene365_weather/` | **736** unique images; **25** engineered visibility features | MD5-deduplicated stratified split: `515 / 110 / 111`; **0 MD5 overlap**. |
| **MoRTH 2024 Priors** | `data/processed/morth/` | **6** cleaned tables and `morth_risk_priors.json` | Includes calibration figures documented as **70.28% overspeeding fatality share** and **69.1% VRU share**. |

**Important:** These are dataset-preparation and split-integrity figures, not claims that the complete end-to-end platform has been field-validated. The MoRTH percentages are dataset-derived calibration priors and should not be interpreted on their own as causal estimates.

### Data Quality & Leakage Controls

- **Road segments:** duplicate road identifiers are handled during preprocessing; the final passport baseline contains 71,049 unique segment records.
- **Geographic separation:** passport splits are grouped by district to prevent districts from appearing across multiple splits.
- **Video separation:** pothole images are split by video session, with duplicate-image checks applied using MD5 hashes.
- **Image deduplication:** IndiaScene365 images are MD5-deduplicated before stratified splitting.
- **Reproducibility:** expected paths, counts, coordinate reference systems, and split policies are recorded in `data/dataset_manifest.template.yaml`.

For the full audit trail and feature definitions, see [Data Pipeline & Split Methodology](docs/data_pipeline.md).

## 🧰 Technology Stack

| Layer | Technologies |
|---|---|
| **Data processing & geospatial** | Python, Pandas, NumPy, GeoPandas, Shapely, PyArrow, PyProj |
| **Computer vision & ML** | OpenCV, Scikit-learn, YOLO nano, Pillow |
| **Backend** | FastAPI, Pydantic, Uvicorn |
| **Frontend** | React, Vite, Leaflet |
| **Testing** | Pytest |
| **Spatial conventions** | `EPSG:4326` for geographic coordinates; `EPSG:32644` for metric calculations in the Tamil Nadu workflow |

The pinned Python dependencies are maintained in [`requirements.txt`](requirements.txt). The architecture document describes the intended module boundaries and integrations.

## 🚀 Getting Started

### 1. Prerequisites

- **Python 3.14.x** (the documented development baseline is Python 3.14.3)
- **Git**
- Windows PowerShell, Linux, or macOS terminal

### 2. Clone the repository

```bash
git clone https://github.com/Sriram242007/SafeWay-Twin---Team---Vision-Zero.git
cd SafeWay-Twin---Team---Vision-Zero
```

### 3. Create a virtual environment

**Windows (PowerShell)**

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

**Linux / macOS**

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

### 4. Install dependencies

```bash
python -m pip install -r requirements.txt
```

The project pins dependency versions in `requirements.txt`. Use the environment described in [`docs/developer_setup.md`](docs/developer_setup.md) rather than installing additional packages arbitrarily.

### 5. Configure local files and datasets

- Use [`.env.example`](.env.example) as the reference for local environment configuration. Keep secrets in `.env`; **never commit credentials**.
- Review [`data/dataset_manifest.template.yaml`](data/dataset_manifest.template.yaml) for expected raw inputs, processed outputs, counts, and split policies.
- Make the required raw and processed datasets available locally. The `data/raw/` and `data/processed/` directories are git-ignored and are not included in a normal clone.

### 6. Run the preprocessing split-integrity tests

From the repository root, with the virtual environment activated:

```bash
python -m pytest tests/test_preprocessed_splits.py -v
```

On Windows, you can also run the documented environment directly:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_preprocessed_splits.py -v
```

The test suite checks the processed dataset split assumptions. The local processed outputs must be present and consistent with the manifest for data-dependent checks to run successfully.

## 🧩 Project Status

RoadGuard AI is being developed as a modular research prototype. The repository documentation distinguishes the completed data-preparation baseline from the downstream application modules.

| Area | Documented status |
|---|---|
| **Dataset auditing and preprocessing** | Completed baseline, with split-integrity verification documented. |
| **Road Safety Passport data** | Processed segment-level dataset and feature schema documented. |
| **Geospatial, speed, vision, risk and intervention engines** | Module responsibilities and interfaces are defined; implementation maturity can vary by module. |
| **FastAPI backend and React interface** | Service and interface architecture documented; do not assume every proposed workflow is production-deployed. |
| **Field validation and closed-loop verification** | Intended capability; requires real-world evidence and validation before operational claims. |

For the authoritative module-by-module view, consult [`docs/architecture.md`](docs/architecture.md) and [`docs/api_contract.md`](docs/api_contract.md).

## 📚 Documentation

| Document | Description |
|---|---|
| [Architecture Overview](docs/architecture.md) | System architecture, data flow, module responsibilities, and design principles. |
| [Data Pipeline & Split Methodology](docs/data_pipeline.md) | Source-data audits, cleaning decisions, feature engineering, and leakage controls. |
| [REST API Contract](docs/api_contract.md) | API routes, request/response structures, coordinate conventions, and error format. |
| [Developer Environment Setup](docs/developer_setup.md) | Supported Python environment and dependency setup. |
| [Dataset Manifest Template](data/dataset_manifest.template.yaml) | Dataset inputs, expected outputs, split policies, and verification metadata. |
| [Agent Instructions](AGENTS.md) | Repository-specific rules for contributors and AI coding agents. |

## 🔐 Data, Reproducibility & Safety Notes

- Do not commit `.env` files, credentials, private datasets, or large generated artifacts.
- Do not modify the verified preprocessing outputs or pipeline without checking the project data-pipeline and architecture rules first.
- Treat missing or unknown road attributes as **unknown**, not automatically safe.
- Keep road-segment identifiers stable when joining, filtering, or serving passport records.
- Treat model predictions and risk scores as decision-support evidence. They require appropriate validation and human review before being used for real infrastructure decisions.
- Re-run data-quality and split-integrity checks whenever the underlying dataset or preprocessing pipeline changes.

## 🤝 Contributions

Contributions should preserve the repository's modular architecture and documented data contracts. Before changing a module:

1. Read [`AGENTS.md`](AGENTS.md) and the relevant document under `docs/`.
2. Check the existing schema and actual files before assuming that a column, model, or dataset exists.
3. Keep raw data, processed datasets, secrets, and generated binaries out of Git unless the project explicitly approves a tracked artifact.
4. Add or update tests for changes that affect data integrity, API contracts, or module behaviour.

## 📄 License

No license information is declared in this README. Add a repository-level `LICENSE` file before describing the project as open source or specifying reuse permissions.

---

<div align="center">

**RoadGuard AI · SafeWay Twin**  
*Building safer roads through data, geometry, vision, and evidence-led interventions.*

[Back to repository](https://github.com/Sriram242007/SafeWay-Twin---Team---Vision-Zero)

</div>
