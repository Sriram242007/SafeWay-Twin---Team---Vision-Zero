#  BLACKSPOT ZERO

### Preventing Fatal and Injury-Causing Road Crashes for All Road Users on High-Speed, Hazard-Prone Rural Roads and Highways

**An AI-powered Rural Road Safety Intelligence, Dynamic Speed Management and Infrastructure Intervention Platform**

---

## 1. Theme and Problem Statement

### Theme: Safer Speeds on Rural Roads and Highways

Rural roads and highways in India face significant safety challenges due to inappropriate driving speeds, hazardous road geometry, inadequate infrastructure, insufficient warning signage, poor road maintenance and reduced nighttime visibility. Road sections containing sharp curves, steep gradients, narrow carriageways, insufficient shoulders, unsafe junctions, inadequate stopping sight distance and unprotected roadside obstacles become particularly dangerous when vehicles travel at high speeds. These risks are further increased by faded road markings, missing reflective signs, inadequate street lighting, fog, headlight glare and the unexpected presence of pedestrians and animals.

Existing navigation, traffic monitoring and accident-reporting systems provide individual safety features, but there is a need for an integrated, affordable and data-driven platform that connects road design assessment, speed management, nighttime visibility analysis and preventive infrastructure planning.

**The challenge is to develop a software-based intelligent road safety platform that digitally assesses rural road segments using geospatial road information, road geometry, speed patterns, historical accident records, environmental conditions and camera-based hazard detection. The platform should identify potentially unsafe road designs, evaluate whether vehicle speeds are appropriate for the road conditions, detect nighttime visibility deficiencies, generate advance driver warnings and recommend targeted, low-cost engineering and enforcement interventions.**

The system should also provide an interactive risk-mapping and decision-support dashboard for road authorities to identify accident-prone segments, prioritize road design improvements, recommend appropriate speed-management measures, improve signage and lighting, and strategically allocate enforcement resources.

**Our ultimate objective is to transform rural road safety from reactive accident management into proactive road-risk identification, intelligent speed control and data-driven infrastructure improvement, making high-speed rural roads and highways safer for every road user.**

---

## 2. Solution Overview

### What is BLACKSPOT ZERO?

BLACKSPOT ZERO is a standalone, software-based road safety intelligence platform that integrates geospatial analysis, machine learning, computer vision and engineering-based risk assessment to identify potentially dangerous rural road segments and support preventive safety interventions.

Its central innovation is the **Road Safety Passport**, an updatable digital safety profile for individual road segments. Each passport combines road geometry, infrastructure conditions, speed-related indicators, surrounding road-user exposure, visibility information and supporting hazard evidence.

Unlike conventional navigation or hazard-reporting applications that primarily communicate individual road events, BLACKSPOT ZERO connects road-risk identification with driver warnings, infrastructure intervention planning and follow-up verification.

### Key Features and Innovations

| Module | Description | Key Output |
|---|---|---|
| Road Safety Passport | Creates a digital safety profile for individual road segments. | Segment-level risk scores, geometry and infrastructure deficiencies. |
| Speed–Geometry Intelligence | Evaluates vehicle speed compatibility with road curvature and verified speed limits. | Advisory speed indicators, speed-gap analysis and advance warnings. |
| Pothole and Road Damage Detection | Uses a trained YOLO-based computer vision model to identify road-surface damage. | Pothole detections, bounding boxes and confidence scores. |
| Weather and Visibility Intelligence | Combines image-feature analysis, weather classification and low-light screening. | Weather classification and nighttime visibility indicators. |
| Nighttime Screening | Uses OpenCV-based image analysis to assess low-light conditions. | Brightness, contrast, sharpness and low-visibility indicators. |
| GPS-Based Driver Warnings | Identifies approaching hazardous road segments using GPS or route simulation. | Location-specific visual and voice warnings. |
| Budget-Aware Intervention Optimizer | Prioritizes potential road-safety improvements under limited budgets. | Recommended engineering and enforcement interventions. |
| Authority Decision-Support Dashboard | Provides road-risk mapping, analytics and inspection insights. | Prioritized road improvement and monitoring plans. |
| Safety Verification | Records follow-up evidence after reported infrastructure improvements. | Before-and-after safety assessment records. |

### Target Users

- Drivers and other road users.
- Road safety authorities and government departments.
- Highway and rural road maintenance agencies.
- Infrastructure planners and civil engineering teams.
- Road safety researchers and analysts.

### Expected Social Impact

- Early identification of potentially dangerous rural road segments.
- Better understanding of speed and road-geometry incompatibilities.
- Improved identification of nighttime visibility deficiencies.
- Faster identification of potholes and road-surface defects.
- Better protection of pedestrians, cyclists and other vulnerable road users.
- More effective allocation of limited road-safety improvement budgets.
- Data-driven support for preventive road infrastructure planning.

---

## 3. How It Works – System Architecture

BLACKSPOT ZERO follows a modular architecture connecting road-network information, preprocessing pipelines, machine learning, computer vision, backend services and user-facing applications.

### System Workflow

1. **Data Collection:** Obtain road-network data, road infrastructure attributes, accident statistics, road imagery, weather information and supporting safety records.

2. **Data Preprocessing:** Audit, clean, deduplicate and transform datasets. Generate geospatial attributes, image features and model-ready annotations.

3. **Road Safety Passport:** Divide road networks into identifiable segments and assess road geometry, carriageway conditions, surrounding infrastructure and road-user exposure.

4. **Speed–Geometry Intelligence:** Evaluate road curvature, calculated advisory-speed indicators and available vehicle-speed observations to identify potential speed-related risks.

5. **AI-Based Road Damage Detection:** Process uploaded road images using the trained YOLO model to identify potholes and visual road-surface defects.

6. **Weather and Visibility Assessment:** Process images using the Random Forest weather classifier and OpenCV-based image-quality analysis. Identify nighttime and low-light indicators.

7. **Risk Intelligence Engine:** Combine available road-design information, speed indicators, visibility assessments and detected hazards to generate explainable road-safety findings.

8. **Intervention Optimization:** Recommend potential engineering, maintenance, signage and speed-management measures, prioritizing candidate interventions based on risk and available budget.

9. **Application Delivery:** Present driver warnings and hazard information through Driver Access, while road authorities access detailed analytics and intervention recommendations through the Authority Dashboard.

10. **Safety Verification:** Record follow-up inspection evidence to track whether identified road deficiencies have been addressed.

### Architecture Overview

```mermaid
flowchart TD
    A["Geospatial Road Data"] --> D["Data Processing and Feature Engineering"]
    B["Accident and Safety Statistics"] --> D
    C["Road Images and Weather Data"] --> D

    D --> E["Road Safety Passport"]
    D --> F["Computer Vision Models"]
    D --> G["Weather and Nighttime Assessment"]

    E --> H["RoadGuard Risk Intelligence Engine"]
    F --> H
    G --> H

    I["GPS and Speed Observations"] --> H

    H --> J["Budget-Aware Intervention Optimizer"]
    H --> K["Driver Warning System"]

    J --> L["Authority Dashboard"]
    K --> M["Driver Application"]
    L --> N["Infrastructure Improvement and Verification"]
```

### Technology Stack

| Layer | Technologies | Responsibility |
|---|---|---|
| Programming | Python, JavaScript | Core application development |
| Data Processing | Pandas, NumPy, PyArrow | Dataset preparation and analytics |
| Geospatial Processing | GeoPandas, Shapely, PyProj | Road geometry and spatial analysis |
| Computer Vision | OpenCV, Pillow | Image and visibility assessment |
| Object Detection | YOLO | Pothole and road-hazard detection |
| Machine Learning | Scikit-learn | Weather classification and risk intelligence |
| Backend | FastAPI, Pydantic, Uvicorn | REST APIs and application services |
| Frontend | React.js, Vite | Driver and authority interfaces |
| Mapping | Leaflet, OpenStreetMap | Interactive road-risk visualization |
| Testing | Pytest | Software and data-integrity testing |
| Database | PostgreSQL, PostGIS (where configured) | Geospatial data storage |

### Speed–Geometry Intelligence

For horizontal road curves, the module uses the engineering relationship:

\[
V = \sqrt{127R(e+f)}
\]

Where:

- \(V\) = Indicative advisory speed in km/h.
- \(R\) = Horizontal curve radius in metres.
- \(e\) = Superelevation rate.
- \(f\) = Side-friction factor.

The calculated advisory speed is an engineering screening indicator and must be validated against applicable road-design standards and field conditions. It is not a substitute for an officially approved speed limit.

---

## 4. Setup and Run

### Prerequisites

- Python 3.12 or newer.
- Node.js 22.12 or newer.
- npm.
- Git.
- Windows, Linux or macOS.
- Internet connectivity for map backgrounds and external data services.
- Locally available datasets and trained model files for data-dependent features.

A dedicated GPU is not mandatory for running the application and lightweight model inference. CPU-based execution is supported by the project components, subject to model configuration and performance.

### Option A: Quick Start on Windows

1. Clone or download the repository.
2. Open the project folder.
3. Double-click:

   `start_safeway_twin.bat`

4. Allow the launcher to configure dependencies and start the application.
5. Open the frontend at:

   `http://localhost:5173`

The current launcher filename is retained from the original repository and can be renamed when the launcher is updated to the BLACKSPOT ZERO branding.

### Option B: Manual Setup

**Step 1 – Clone the repository**

```bash
git clone https://github.com/Sriram242007/SafeWay-Twin---Team---Vision-Zero.git

cd SafeWay-Twin---Team---Vision-Zero
```

**Step 2 – Create Python virtual environment**

Windows PowerShell:

```powershell
py -3.14 -m venv .venv

.\.venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
python3 -m venv .venv

source .venv/bin/activate
```

**Step 3 – Install Python dependencies**

From the project root:

```bash
python -m pip install --upgrade pip

python -m pip install -r requirements.txt
```

**Step 4 – Configure environment variables**

Use `.env.example` as the reference.

Create a local `.env` file when required.

Keep all private credentials and API keys outside GitHub.

**Step 5 – Start the backend**

From the repository root:

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

**Step 6 – Start the frontend**

Open another terminal:

```bash
cd frontend

npm install

npm run dev
```

Open:

`http://localhost:5173`

The frontend communicates with the FastAPI backend through its configured API connection.

**Step 7 – Run tests**

From the repository root:

```bash
python -m pytest -v
```

The data-dependent tests require the relevant processed datasets to be available locally.

### Dataset Availability

The repository does not necessarily contain the complete raw image datasets or all trained model binaries. Refer to the dataset manifest and model documentation for the required files and their expected locations.

---

## 5. Data and Components

BLACKSPOT ZERO combines multiple road infrastructure, accident-statistics and computer-vision datasets.

### Dataset Overview

| Dataset | Purpose | Processed Information |
|---|---|---|
| PMGSY Tamil Nadu Road Data | Rural road infrastructure and Road Safety Passport generation. | Road attributes and geospatial records. |
| HeiGIT Road Network | Road network enrichment and surface classification. | Tamil Nadu-filtered road attributes. |
| HOTOSM | Habitation and road-user exposure analysis. | Mapped facilities and surrounding exposure indicators. |
| BharatPotHole | Pothole and road-surface damage detection. | 6,988 unique images and 11,539 bounding boxes. |
| IndiaScene365 | Weather and visibility feature analysis. | 736 unique images and engineered OpenCV features. |
| ACDC RGB | Adverse-condition and nighttime image analysis. | RGB image data processed for lighting and visibility assessment. |
| MoRTH Road Accidents in India 2024 | Accident statistics and supporting safety-risk context. | Cleaned statistical tables and risk-prior information. |

### Dataset Split Summary

| Dataset | Training | Validation | Testing |
|---|---:|---:|---:|
| Tamil Nadu Road Safety Passport | 50,786 | 9,709 | 10,554 |
| BharatPotHole | 4,735 | 1,068 | 1,185 |
| IndiaScene365 | 515 | 110 | 111 |

The reported splits use grouped or duplicate-aware strategies to reduce data leakage:

- District-grouped splitting for road records.
- Video-session grouping for pothole images.
- Duplicate-image removal and split-integrity checks for visibility images.

### Software and Hardware Components

| Component | Technology | Additional Hardware Cost |
|---|---|---|
| Road mapping | OpenStreetMap and Leaflet | No dedicated hardware |
| Geospatial processing | GeoPandas and Shapely | No dedicated hardware |
| Pothole detection | YOLO and OpenCV | No dedicated camera or GPU required for basic inference |
| Weather classification | Scikit-learn | No dedicated hardware |
| Nighttime screening | OpenCV | Smartphone or dashcam image input |
| Backend | FastAPI | Runs on a standard computer |
| Frontend | React.js | Runs in a web browser |
| Database | PostgreSQL/PostGIS | Software-based |

**Cost considerations:**

- The prototype is designed to operate without dedicated roadside sensors, CCTV installations or an NVIDIA GPU.
- Existing laptop and smartphone camera/GPS capabilities can support the prototype.
- Cloud GPU training, hosting, external APIs and storage may incur additional charges.
- Dataset access and reuse are subject to the respective dataset licenses and terms.

### Dataset and Third-Party Attributions

- PMGSY: Government of India rural road information.
- HeiGIT: [https://heigit.org/](https://heigit.org/)
- HOTOSM: [https://www.hotosm.org/](https://www.hotosm.org/)
- BharatPotHole: [Dataset source](https://www.kaggle.com/datasets/surbhisaswatimohanty/bharatpothole)
- IndiaScene365: Refer to the original dataset provider and its usage terms.
- ACDC: [https://acdc.vision.ee.ethz.ch/](https://acdc.vision.ee.ethz.ch/)
- MoRTH: [https://morth.gov.in/](https://morth.gov.in/)
- OpenStreetMap: [https://www.openstreetmap.org/](https://www.openstreetmap.org/)

Dataset licenses, attribution requirements and redistribution restrictions must be respected.

---

## 6. Results, Testing and Limitations

### Dataset Preparation Results

The documented preprocessing pipeline established the following baseline:

| Evaluation | Result |
|---|---:|
| Processed Tamil Nadu road segments | 71,049 |
| District groups | 38 |
| Unique BharatPotHole images | 6,988 |
| Pothole bounding boxes | 11,539 |
| IndiaScene365 images | 736 |
| Road Passport district overlap | 0 |
| BharatPotHole video-session overlap | 0 |
| Exact duplicate image overlap in processed splits | 0 |

### Machine Learning Results

The pothole detection model has been trained and integrated into the RoadGuard AI inference pipeline.

The following results are recorded in the current model evaluation documentation and must be kept separate by evaluation dataset.

| Pothole model evaluation | Precision | Recall | mAP50 | mAP50–95 |
|---|---:|---:|---:|---:|
| YOLO in-domain validation | 85.9% | 75.9% | 86.0% | 57.3% |
| Separate Indian dashcam evaluation (662 images) | 24.1% | 4.3% | Not reported | Not reported |

The difference indicates that model performance varies across image sources and that further generalization and calibration are required before operational deployment.

### Weather and Visibility Assessment

The project includes:

- A trained Random Forest weather-classification model.
- OpenCV-based image-quality and visibility feature extraction.
- Day/night and low-light screening functionality.
- ACDC RGB image processing for adverse-condition analysis.

Nighttime screening outputs should be distinguished from independently validated nighttime object detection. Model metrics should be reported only from actual training and held-out evaluation reports.

### Software Testing

The project includes automated preprocessing, data-integrity and application tests.

Latest recorded test results and complete end-to-end test results should be documented separately.

| Test category | Reported status |
|---|---|
| Data preprocessing and split integrity | Verified |
| YOLO training and inference | Implemented and evaluated |
| Weather classification | Implemented and evaluated |
| Nighttime screening | Implemented |
| Backend API testing | Report measured results |
| Frontend functionality | Report measured results |
| Full end-to-end driver workflow | Report after execution |
| Full authority workflow | Report after execution |

### Known Limitations

1. Risk scores represent screening and prioritization indicators, not certified accident probabilities.
2. Road attributes such as carriageway width, shoulder condition and sight distance may require field verification.
3. Model performance can vary with camera angle, image quality, road environment, lighting and weather.
4. Nighttime screening using OpenCV is not equivalent to certified visibility measurement or infrared night vision.
5. Speed–geometry calculations are advisory indicators and require appropriate engineering validation.
6. Available aggregate accident statistics do not independently establish GPS-level accident predictions for individual road segments.
7. Recommended infrastructure interventions require field assessment and approval by qualified road authorities.
8. Further validation using local Indian nighttime road footage and independent road-condition observations is required.

**BLACKSPOT ZERO is a research and decision-support prototype. Its outputs are intended to support early risk identification and human decision-making, not replace professional road-safety engineering assessments.**

---

## 7. Demo and Pitch Links

Explore the project through the source code, demonstration and presentation materials.

| Resource | Link |
|---|---|
| GitHub Repository | [BLACKSPOT ZERO – Source Code](https://github.com/Sriram242007/SafeWay-Twin---Team---Vision-Zero) |
| Live Demonstration | https://drive.google.com/file/d/1fGNOTcuWcLHTDTRo_Nf8iFgfXAWS99tQ/view?usp=sharing |
| Hackathon Presentation | https://drive.google.com/file/d/1Hxb0uWZooqggllZeirFwIvi1TzU73SgQ/view?usp=sharing |
| System Architecture | [Architecture Documentation](docs/architecture.md) |
| API Documentation | [API Contract](docs/api_contract.md) |
| Data Pipeline | [Data Pipeline Documentation](docs/data_pipeline.md) |
| Developer Setup | [Developer Setup Guide](docs/developer_setup.md) |

*Demo video and presentation links will be updated after final submission preparation.*

---

## 8. Team

### Team Name: Team Vision Zero

We are a three-member development team working towards safer rural roads and highways through geospatial intelligence, machine learning, computer vision and evidence-based infrastructure improvement.

### Team Members and Contributions

| Team Member | Responsibility |
|---|---|
| Sriram S | Data collection, preprocessing, geospatial analysis and machine learning. |
| Sriram Sivakumar | Backend development, ML integration and risk intelligence. |
| Madhavan G | Frontend development, user experience, application integration and access control. |

Together, we developed BLACKSPOT ZERO with the goal of converting road-safety data into actionable insights for drivers and road authorities.

---

## Project Vision

**BLACKSPOT ZERO — Identify the Risk. Warn Before the Danger. Prioritize Safer Roads.**

Our vision is to help build a road network where dangerous conditions are identified earlier, drivers are better informed and road authorities can make evidence-based safety improvements for every road user.

---

*Developed by Team Vision Zero | Road Safety Hackathon*
