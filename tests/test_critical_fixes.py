"""Regression tests for critical repository, config, CRS, and contract fixes."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pytest
import shapely
from fastapi.testclient import TestClient

from backend.config import PROJECT_ROOT, build_settings_from_env
from backend.db.road_store import ParquetRoadDataStore
from backend.main import create_app
from backend.schemas.hazards import HazardReportResponse
from src.geospatial.passport_repository import RoadNotFoundError


def test_readme_has_no_merge_conflict_markers() -> None:
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    assert not re.search(r"^(<<<<<<<|=======|>>>>>>>)", readme, flags=re.MULTILINE)


def test_non_protected_configs_have_no_personal_windows_paths() -> None:
    for rel in (
        "runs/pothole/yolov8n_baseline_e2_sz320/args.yaml",
        "runs/pothole/yolov8n_dev_e1_sz320/args.yaml",
        "models/pothole/model_metadata.json",
    ):
        text = (PROJECT_ROOT / rel).read_text(encoding="utf-8")
        assert "Sriram.S" not in text, f"Personal Windows path found in {rel}"


def test_env_model_paths_resolve_relative_to_project_root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SAFEWAY_VISION_ONNX_PATH", "models/pothole/pothole_detector.onnx")
    monkeypatch.setenv("SAFEWAY_VISION_PT_PATH", "models/pothole/pothole_detector.pt")
    monkeypatch.setenv("SAFEWAY_WEATHER_MODEL_PATH", "models/visibility/weather_classifier.joblib")
    monkeypatch.setenv("SAFEWAY_MORTH_PRIORS_PATH", "data/processed/morth/morth_risk_priors.json")

    settings = build_settings_from_env()
    assert settings.vision_onnx_path == PROJECT_ROOT / "models" / "pothole" / "pothole_detector.onnx"
    assert settings.vision_pt_path == PROJECT_ROOT / "models" / "pothole" / "pothole_detector.pt"
    assert settings.weather_model_path == PROJECT_ROOT / "models" / "visibility" / "weather_classifier.joblib"
    assert settings.morth_priors_path == PROJECT_ROOT / "data" / "processed" / "morth" / "morth_risk_priors.json"


def test_parquet_store_metric_crs_snapping_150m() -> None:
    parquet_path = PROJECT_ROOT / "data" / "processed" / "road_safety_passport" / "tn_road_safety_passport_full.parquet"
    summary_path = PROJECT_ROOT / "data" / "processed" / "road_safety_passport" / "passport_split_summary.json"
    store = ParquetRoadDataStore(parquet_path, summary_path)

    # Pick an actual road point from the dataset
    sample = store.query_roads(limit=1, include_geometry=True).records[0]
    geom_raw = sample.get("geometry") or sample.get("geom_wkb")
    geom = shapely.from_wkb(geom_raw) if isinstance(geom_raw, (bytes, bytearray)) else shapely.from_wkt(str(geom_raw))
    mid_pt = geom.interpolate(0.5, normalized=True)
    lon, lat = mid_pt.x, mid_pt.y

    # Midpoint should match within 150m
    matched = store.find_nearest_segment(lat=lat, lon=lon, max_distance_m=150.0)
    assert "ER_ID" in matched

    # Point ~5 km away in ocean / outside 150m should raise RoadNotFoundError
    with pytest.raises(RoadNotFoundError):
        store.find_nearest_segment(lat=8.0, lon=80.5, max_distance_m=150.0)


def test_driver_hazard_report_contract_and_docs() -> None:
    drive_dir = PROJECT_ROOT / "frontend" / "src" / "drive"
    driver_jsx = "".join((drive_dir / name).read_text(encoding="utf-8") for name in ("DriveProvider.jsx", "DriveReport.jsx"))
    assert "report_id" in driver_jsx
    assert "setMatchedRoad(null)" in driver_jsx
    assert "report_id" in HazardReportResponse.model_fields

    contract = (PROJECT_ROOT / "docs" / "API_CONTRACT.md").read_text(encoding="utf-8")
    assert "/api/speed/observe" in contract
    assert "/api/hazards" in contract
    assert "/api/vision/analyze" in contract
