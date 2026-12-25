# 🛣️ SafeWay Twin
### Intelligent Road Safety Intelligence for Rural Roads & Highways

SafeWay Twin is an AI-powered road safety intelligence platform developed under the SafeWay Twin – Team Vision Zero repository. It integrates road-network data, geometric risk analysis, vehicle-speed observations, visibility conditions, visual hazard detection, and infrastructure intervention planning into a modular decision-support system.

**Technology:** Python · FastAPI · React · Computer Vision · Machine Learning · Geospatial Analytics

---

## 📌 1. Theme and Problem Statement

Road accidents remain a significant challenge, particularly across rural roads and highways where infrastructure limitations, poor visibility, unsafe road geometry, and delayed hazard identification contribute to road safety risks.

Traditional road safety assessment approaches often rely on disconnected information sources, including:

- Road inventories and geometric design information.
- Posted speed limits and vehicle-speed observations.
- Accident statistics and historical safety records.
- Road surface conditions and infrastructure reports.
- Visibility conditions during different weather and lighting situations.
- Field observations and infrastructure maintenance records.

These disconnected sources make it difficult to identify high-risk road segments, understand the contributing factors, and prioritize corrective infrastructure interventions.

### The Problem

There is a need for an integrated, data-driven road safety intelligence system that can evaluate road conditions, identify potential hazards, assess speed and geometric incompatibilities, and recommend practical infrastructure improvements.

### Our Approach

SafeWay Twin addresses this challenge through a unified road-segment-level intelligence platform that combines geospatial analysis, computer vision, machine learning, and engineering-based risk assessment.

**Project Focus:** Rural roads and highways, with the current processed road-network baseline covering Tamil Nadu, India.

---

## 🎯 2. Solution Overview

SafeWay Twin is designed as a modular road safety intelligence platform that transforms disconnected road information into actionable safety insights.

Its central concept is the **Road Safety Passport** — an updatable digital profile for every road segment.

Each passport combines road geometry, surrounding exposure, surface information, risk indicators, supporting evidence, and potential engineering interventions.

### Core Capabilities

| Module | Description | Key Outputs |
|---|---|---|
| Road Safety Passport | Creates an updatable safety profile for individual road segments. | Risk tiers, road geometry, surface condition, exposure indicators and recommended interventions. |
| Speed–Geometry Intelligence | Evaluates vehicle-speed compatibility with road curvature. | Minimum curve radius, advisory speed, observed speed and speed-gap indicators. |
| Day–Night & Weather Visibility Assessment | Analyzes visual conditions associated with reduced road visibility. | Luminance, contrast, edge, colour and dark-channel features. |
| Camera-Based Hazard Detection | Identifies road hazards and road users from visual inputs. | Pothole and road-user detections with visual evidence. |
| Budget-Aware Intervention Planning | Helps prioritize engineering improvements under limited budgets. | Candidate treatments and intervention priorities. |
| Closed-Loop Safety Verification | Supports follow-up assessment after corrective interventions. | Before-and-after field evidence and updated road safety information. |

### Target Users

- Road safety authorities and government departments.
- Highway and rural road maintenance agencies.
- Infrastructure planners and civil engineering teams.
- Road safety researchers and analysts.
- Organizations involved in road infrastructure development.

### Expected Impact

- Earlier identification of potentially hazardous road segments.
- Better understanding of road geometry and speed incompatibilities.
- Improved visibility and hazard assessment.
- Evidence-based infrastructure intervention planning.
- More systematic monitoring of road safety improvements.

---

## ⚙️ 3. How It Works – System Architecture

SafeWay Twin follows a modular architecture that connects road-network data, preprocessing pipelines, intelligence modules, backend services, and the frontend interface.

### System Workflow

1. **Data Collection:** Road-network information, geospatial attributes, visual datasets, weather-related images, and supporting safety information are gathered.
2. **Data Preprocessing:** Raw inputs are audited, cleaned, transformed, and prepared for downstream analysis.
3. **Geospatial Analysis:** Road segments are evaluated using geometric attributes, surrounding facilities, and exposure indicators.
4. **Intelligence Processing:** Speed–geometry compatibility, visibility analysis, and camera-based hazard detection generate supporting safety indicators.
5. **Risk Assessment:** Available evidence is combined to build road-segment-level safety information.
6. **Intervention Planning:** Candidate engineering treatments are considered for prioritization under budget constraints.
7. **Visualization and API Delivery:** The backend exposes application functionality, while the frontend provides an interface for accessing and interpreting road safety information.
8. **Safety Verification:** Follow-up evidence can be used to update the road segment's safety profile after corrective interventions.

### Architecture Components

| Component | Technology | Responsibility |
|---|---|---|
| Data Processing | Python, Pandas, NumPy | Dataset auditing and preprocessing |
| Geospatial Engine | GeoPandas, Shapely, PyProj | Road geometry and spatial operations |
| Computer Vision | OpenCV, YOLO nano | Visual hazard and visibility analysis |
| Risk Engine | Python, Scikit-learn | Risk indicators and evidence fusion |
| Speed Intelligence | Python | Speed–geometry compatibility |
| Backend | FastAPI, Pydantic | REST API and application services |
| Frontend | React, Vite, Leaflet | User interface and geospatial visualization |
| Testing | Pytest | Data integrity and software testing |

### Speed–Geometry Intelligence

For a horizontal curve, the engineering advisory-speed relationship used as the basis of the module is:

**V = √(127 × Rmin × (e + f))**

Where:

- **V:** Advisory speed in km/h.
- **Rmin:** Minimum curve radius in metres.
- **e:** Superelevation rate.
- **f:** Side-friction factor.

The resulting speed is an engineering advisory indicator, not a substitute for an approved road design or field assessment. Coefficients and applicable standards must be validated for the relevant road context.

### Repository Structure

```text
SafeWay-Twin---Team---Vision-Zero/
│
├── AGENTS.md
├── README.md
├── .env.example
├── .gitignore
├── requirements.txt
├── yolov8n.pt
│
├── backend/
├── frontend/
│
├── data/
│   └── dataset_manifest.template.yaml
│
├── docs/
│   ├── architecture.md
│   ├── api_contract.md
│   ├── data_pipeline.md
│   └── developer_setup.md
│
├── models/
├── reports/
├── runs/
│   └── pothole/
│
├── src/
│   ├── preprocessing/
│   ├── geospatial/
│   ├── risk_engine/
│   ├── vision/
│   ├── speed/
│   └── interventions/
│
└── tests/
    └── test_preprocessed_splits.py
```

Raw and processed datasets are excluded from Git because of their size and data-management requirements.

---

## 🚀 4. Setup and Run

### Quick Start (Windows)

1. Install [Python 3.12 or newer](https://www.python.org/downloads) and [Node.js 22.12 or newer](https://nodejs.org).
2. Clone or download this repository.
3. Double-click **`start_safeway_twin.bat`**.

The first run installs everything it needs and can take 5 to 10 minutes. After that it starts in under a minute and opens **http://localhost:5173**. No sign-in is needed: the Dashboard opens first, and **Driver** in the menu opens the driver side.

The road data and trained models the website uses are included in the repository. An internet connection is needed for the map background.

To switch official sign-in back on, copy `.env.example` to `.env`, set `SAFEWAY_REQUIRE_LOGIN=true` and restart both servers. Do this before hosting the app publicly.

The steps below do the same by hand.

### Prerequisites

- Python 3.12 or newer (developed on Python 3.14).
- Node.js 22.12 or newer, with npm.
- Git.
- Windows PowerShell, Linux, or macOS terminal.
- The raw datasets, only for retraining models or running the dataset tests.

### Step 1: Clone the Repository

```bash
git clone https://github.com/Sriram242007/SafeWay-Twin---Team---Vision-Zero.git

cd SafeWay-Twin---Team---Vision-Zero
```

### Step 2: Create a Python Virtual Environment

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

### Step 3: Install Backend Dependencies

From the repository root:

```bash
python -m pip install -r requirements.txt
```

### Step 4: Configure Environment Variables and Datasets

Use `.env.example` as the reference for local environment configuration.

- Create the local `.env` file if required.
- Keep credentials and API keys out of Git.
- Review `data/dataset_manifest.template.yaml`.
- Prepare the required raw and processed datasets locally.
- Verify expected paths, dataset counts, and split policies.

The Road Safety Passport data the website needs is included in the repository. The raw and processed image datasets are not.

### Step 5: Start the Backend

From the repository root:

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Step 6: Start the Frontend

Open another terminal and navigate to the frontend directory:

```bash
cd frontend
```

Install frontend dependencies:

```bash
npm install
```

Start the Vite development server:

```bash
npm run dev
```

Open http://localhost:5173. The website passes its API calls on to the backend on port 8000.

### Step 7: Run Data Integrity Tests

From the repository root:

```bash
python -m pytest tests/test_preprocessed_splits.py -v
```

Windows alternative:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_preprocessed_splits.py -v
```

The test suite checks processed-dataset split assumptions. Data-dependent checks require the corresponding local processed outputs to be available and consistent with the dataset manifest.

---

## 📂 5. Data and Components

SafeWay Twin uses multiple datasets and technology components to support its road safety intelligence modules.

### Dataset Overview

| Dataset | Purpose | Processed Baseline |
|---|---|---|
| Tamil Nadu Road Safety Passport | Road-segment-level safety profiles and geospatial analysis. | 71,049 road segments across 38 districts. |
| BharatPotHole | Pothole detection and visual hazard analysis. | 6,988 unique images and 11,539 bounding boxes across 162 video sessions. |
| IndiaScene365 Weather | Weather and visibility-related visual analysis. | 736 unique images and 25 engineered visibility features. |
| MoRTH 2024 Priors | Supporting road safety statistics and calibration priors. | 6 cleaned tables and `morth_risk_priors.json`. |

### Dataset Split and Integrity Information

| Dataset | Train | Validation | Test | Integrity Check |
|---|---:|---:|---:|---|
| Tamil Nadu Road Safety Passport | 50,786 | 9,709 | 10,554 | Zero district overlap |
| BharatPotHole | 4,735 | 1,068 | 1,185 | Zero session and MD5 overlap |
| IndiaScene365 Weather | 515 | 110 | 111 | Zero MD5 overlap |

The dataset allocation follows an approximate 70% / 15% / 15% train, validation, and test distribution.

### Data Quality Controls

- Duplicate road identifiers are handled during preprocessing.
- The final road passport baseline contains 71,049 unique segment records.
- District-grouped splitting prevents geographic district overlap.
- Pothole images are grouped by video session.
- MD5 checks are applied to identify duplicate images.
- Expected dataset paths, counts, coordinate reference systems, and split policies are documented in the dataset manifest.

### Technology Stack

| Layer | Technologies |
|---|---|
| Programming | Python |
| Data Processing | Pandas, NumPy, PyArrow |
| Geospatial | GeoPandas, Shapely, PyProj |
| Computer Vision | OpenCV, Pillow |
| Machine Learning | Scikit-learn, YOLO nano |
| Backend | FastAPI, Pydantic, Uvicorn |
| Frontend | React, Vite, Leaflet |
| Testing | Pytest |
| Geographic Coordinates | EPSG:4326 |
| Metric Calculations | EPSG:32644 |

---

## 📊 6. Results, Testing and Limitations

### Dataset Preparation Results

The current documented preprocessing baseline includes:

| Evaluation | Documented Result |
|---|---|
| Road segment records | 71,049 |
| Road network coverage | 38 Tamil Nadu districts |
| Unique pothole images | 6,988 |
| Pothole bounding boxes | 11,539 |
| Weather images | 736 |
| Engineered visibility features | 25 |
| Road passport district overlap | 0 |
| Pothole session overlap | 0 |
| Image MD5 overlap | 0 |

### Testing and Validation

The project includes dataset preparation and split-integrity checks to support reproducibility and reduce data leakage.

Documented validation procedures include:

1. Duplicate road identifier handling.
2. District-based separation of road passport records.
3. Video-session-based separation of pothole images.
4. MD5-based duplicate-image verification.
5. Dataset manifest consistency checks.
6. Preprocessed dataset split-integrity testing.

### Model Evaluation

Model-level evaluation metrics should be reported only after running the corresponding evaluation pipelines.

| Module | Metrics to Report | Current Reporting Status |
|---|---|---|
| Pothole Detection (YOLOv12n) | Precision, Recall, mAP50, mAP50-95 | 0.859, 0.759, 0.860, 0.573 on the training set's own validation photos. On 662 Indian dashcam photos (BharatPotHole): precision 0.241, recall 0.043. |
| Visibility Assessment | Accuracy, Precision, Recall, F1-score | Add measured results |
| Road Risk Assessment | Validation results and risk-category performance | Add measured results |
| Speed–Geometry Intelligence | Speed-gap and incompatibility evaluation | Add measured results |
| Backend | API test results and response time | Add measured results |

### Known Limitations

- Dataset preparation results do not establish complete end-to-end field validation.
- Road risk indicators require appropriate calibration and validation.
- Weather and visibility predictions depend on the quality and coverage of visual inputs.
- Camera-based hazard detection may be affected by lighting, image quality, and environmental conditions.
- Engineering interventions require field verification and road-authority approval.
- The MoRTH percentages are dataset-derived calibration priors and should not independently be interpreted as causal estimates.

**Important:** SafeWay Twin is a modular research prototype. Model predictions and risk scores are decision-support evidence and require human review before being used for real infrastructure decisions.

---

## 🎥 7. Demo and Pitch Links

Explore the project through its demonstration and presentation materials.

| Resource | Link |
|---|---|
| GitHub Repository | [SafeWay Twin – Source Code](https://github.com/Sriram242007/SafeWay-Twin---Team---Vision-Zero) |
| Project Demonstration | [Add Demo Video Link](https://drive.google.com/file/d/1L25Qd54YoP-_XXNFDR4d0QnjRsO6P2lD/view?usp=sharing) |
| Architecture Documentation | [Architecture Overview](docs/architecture.md) |
| API Documentation | [REST API Contract](docs/api_contract.md) |
| Data Pipeline | [Data Pipeline Documentation](docs/data_pipeline.md) |



---

## 👥 8. Team

**Team Name:** Team Vision Zero

We are a team working towards improving road safety through data-driven intelligence, geospatial analytics, computer vision, and engineering-based interventions.

### Team Members and Roles : 

 Team Member - Role 
 Sriram S - Data pipeline and ML models

 Sriram Sivakumar - Backend and ML models

 Madhavan G  - Frontend, integration and access control


## 📚 Additional Documentation

For further technical details, refer to the following repository documents:

| Document | Description |
|---|---|
| Architecture Overview | System architecture, data flow, module responsibilities, and design principles. |
| Data Pipeline & Split Methodology | Source-data audits, preprocessing, feature engineering, and leakage controls. |
| REST API Contract | API routes, request/response structures, coordinate conventions, and error formats. |
| Developer Environment Setup | Python environment and dependency configuration. |
| Dataset Manifest Template | Dataset inputs, expected outputs, split policies, and verification metadata. |
| Agent Instructions | Repository-specific development and AI-agent guidelines. |

---

## 🔐 Data, Reproducibility and Safety

- Do not commit `.env` files, credentials, private datasets, or large generated artifacts.
- Do not modify verified preprocessing outputs or pipelines without reviewing the project documentation.
- Treat missing or unknown road attributes as unknown, not automatically safe.
- Maintain stable road-segment identifiers during joins, filtering, and API operations.
- Treat model predictions and risk scores as decision-support evidence.
- Require appropriate validation and human review before operational infrastructure decisions.
- Re-run data-quality and split-integrity checks whenever datasets or preprocessing pipelines change.

## 🤝 Contributions

Contributions are welcome and should preserve the repository's modular architecture and documented data contracts.

Before making changes:

1. Read `AGENTS.md` and the relevant documentation under `docs/`.
2. Verify existing schemas and actual files before assuming a dataset, model, or column exists.
3. Keep raw data, processed datasets, credentials, and generated binaries out of Git unless explicitly approved.
4. Add or update tests for modifications affecting data integrity, API contracts, or module behaviour.

## 📄 License

No license information is currently declared in this repository.

A repository-level `LICENSE` file should be added before describing the project as open source or specifying reuse permissions.

---

<div align="center">

### 🛣️ SafeWay Twin
**Building Safer Roads Through Data, Geometry, Vision, and Evidence-Led Interventions.**

**SafeWay Twin · Team Vision Zero**

</div>
