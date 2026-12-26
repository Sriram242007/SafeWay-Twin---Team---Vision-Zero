# Blackspot Zero — Developer Python Environment Setup

This guide describes how every developer should set up a consistent, isolated Python environment without polluting global site-packages or modifying processed data.

---

## 1. Prerequisites

- **Python:** `3.14.x` (verified baseline: `Python 3.14.3`)
- **Git:** For version control
- **OS:** Windows (PowerShell) or Linux/macOS (bash/zsh equivalents noted below)

---

## 2. Create & Activate the Virtual Environment

From the repository root (`SafeWay Twin/`):

### Windows (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

> **Note:** On the primary development machine where `.venv` was initialized with `--system-site-packages`, do not recreate `.venv` unless setting up on a fresh machine.

### Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

---

## 3. Verified Core Dependencies

The verified environment runs the following core libraries (do not install unapproved or duplicate packages):

| Category | Packages (Verified Versions) |
| :--- | :--- |
| **Geospatial** | `geopandas==1.2.1`, `shapely==2.2.0`, `pyogrio==0.13.0`, `pyproj==3.8.0` |
| **Tabular & Parquet** | `pandas==3.0.3`, `numpy==2.5.0`, `pyarrow==26.0.1`, `scipy==1.18.0` |
| **ML & Vision** | `scikit-learn==1.9.0`, `opencv-python-headless==5.1.0.95`, `pillow==12.2.0` |
| **Backend & Config** | `fastapi==0.139.2`, `uvicorn==0.51.0`, `pydantic==2.13.4`, `PyYAML==6.0.5`, `python-dotenv==1.2.4`, `requests==2.34.2` |
| **Testing** | `pytest==9.2.0` |

Install on a fresh `.venv` with:
```bash
pip install geopandas==1.2.1 shapely==2.2.0 pyogrio==0.13.0 pyproj==3.8.0 \
  pandas==3.0.3 numpy==2.5.0 pyarrow==26.0.1 scipy==1.18.0 \
  scikit-learn==1.9.0 opencv-python-headless==5.1.0.95 pillow==12.2.0 \
  fastapi==0.139.2 uvicorn==0.51.0 pydantic==2.13.4 PyYAML==6.0.5 \
  python-dotenv==1.2.4 requests==2.34.2 pytest==9.2.0
```

---

## 4. Environment Secrets & Local Data Verification

1. **Secrets:** Place local configuration in a root `.env` file (never commit `.env` — it is excluded by `.gitignore`).
2. **Dataset Verification:** Ensure `data/processed/` matches `data/dataset_manifest.template.yaml`.
3. **Run Verification Tests:**
```powershell
.venv\Scripts\python.exe -m pytest tests/test_preprocessed_splits.py -v
```
All 4 split-integrity and leakage tests must pass before starting any feature work.
