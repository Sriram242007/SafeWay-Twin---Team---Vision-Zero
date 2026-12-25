"""Unit and integration tests for the Nighttime Hazard Detection System."""

from __future__ import annotations

import json
import secrets
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.security import AUTHORITY_ROLE, hash_password
from backend.services import build_service_container
from src.vision.nighttime_hazard_detector import (
    COCO_ROAD_HAZARD_GROUPS,
    DEFAULT_POTHOLE_ONNX_PATH,
    DEFAULT_POTHOLE_PT_PATH,
    DEFAULT_PRETRAINED_YOLO_PATH,
    NighttimeHazardDetectorService,
)


def _sample_night_png() -> bytes:
    img = np.full((180, 320, 3), 24, dtype=np.uint8)
    cv2.rectangle(img, (80, 90), (140, 150), (180, 180, 180), -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def test_nighttime_dataset_audit_and_no_fabricated_bboxes() -> None:
    ds_dir = Path("data/processed/nighttime_hazard_detection")
    assert (ds_dir / "nighttime_manifest.csv").exists()
    assert (ds_dir / "annotation_audit_summary.json").exists()
    assert (ds_dir / "data_status.yaml").exists()

    summary = json.loads((ds_dir / "annotation_audit_summary.json").read_text(encoding="utf-8"))
    assert summary["json_detection_audit"]["gt_detection_json_files_found"] == 0
    assert summary["json_detection_audit"]["verified_instance_bboxes_available"] is False
    assert summary["nighttime_image_availability"]["total_night_images"] == 1006
    assert summary["nighttime_image_availability"]["by_split"] == {"train": 400, "val": 106, "test": 500}
    assert summary["nighttime_image_availability"]["md5_overlap"] == {
        "train_val": 0,
        "train_test": 0,
        "val_test": 0,
    }
    assert summary["semantic_mask_audit"]["present_by_split"] == {"train": 400, "val": 106}
    assert summary["policy_compliance"]["annotations_fabricated"] is False
    assert summary["policy_compliance"]["supervised_acdc_training_performed"] is False

    manifest = pd.read_csv(ds_dir / "nighttime_manifest.csv", keep_default_na=False)
    assert len(manifest) == 1006
    assert (~manifest["has_instance_bbox_gt"]).all()


def test_detector_missing_weights_raises_without_fabricating(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Never fabricating detections"):
        NighttimeHazardDetectorService(model_path=tmp_path / "does_not_exist.pt")


def test_detector_cpu_inference_contract_and_pothole_preserved() -> None:
    if not DEFAULT_PRETRAINED_YOLO_PATH.exists():
        pytest.skip("Pretrained yolov8n.pt not present.")

    onnx_before = DEFAULT_POTHOLE_ONNX_PATH.stat() if DEFAULT_POTHOLE_ONNX_PATH.exists() else None
    pt_before = DEFAULT_POTHOLE_PT_PATH.stat() if DEFAULT_POTHOLE_PT_PATH.exists() else None

    detector = NighttimeHazardDetectorService(
        model_path=DEFAULT_PRETRAINED_YOLO_PATH,
        conf_threshold=0.25,
        imgsz=320,
        enable_pothole_secondary=False,
    )
    res = detector.detect_image(_sample_night_png(), verified_lighting="night", lighting_source="unit_test")

    assert res.image_width == 320
    assert res.image_height == 180
    assert res.image_condition.lighting == "night"
    assert res.image_condition.is_brightness_certified_visibility is False
    assert res.image_condition.is_low_light_proxy is True
    assert 0.0 <= res.image_condition.low_visibility_score <= 1.0
    assert res.processing_time_ms.total_ms >= 0.0
    assert res.model_provenance.trained_on_acdc is False
    assert res.model_provenance.device == "cpu"

    allowed_labels = {v[0] for v in COCO_ROAD_HAZARD_GROUPS.values()}
    for d in res.detections:
        assert d.label in allowed_labels
        assert 0.0 <= d.confidence <= 1.0
        assert all(0.0 <= v <= 1.0 for v in d.bbox_norm)

    # Confirm existing pothole checkpoints were never touched
    if onnx_before is not None:
        assert DEFAULT_POTHOLE_ONNX_PATH.stat().st_mtime_ns == onnx_before.st_mtime_ns
    if pt_before is not None:
        assert DEFAULT_POTHOLE_PT_PATH.stat().st_mtime_ns == pt_before.st_mtime_ns


def test_driver_and_authority_endpoints(tmp_path: Path) -> None:
    settings = Settings(
        require_login=True,
        sqlite_db_path=tmp_path / "rt.db",
        nighttime_model_path=DEFAULT_PRETRAINED_YOLO_PATH,
        nighttime_imgsz=320,
        vision_onnx_path=tmp_path / "none.onnx",
        vision_pt_path=tmp_path / "none.pt",
    )
    container = build_service_container(settings)
    app = create_app(settings, container=container)
    png_bytes = _sample_night_png()

    with TestClient(app) as client:
        # Health reports nighttime detector readiness
        h = client.get("/api/health").json()
        assert h["nighttime_detector_loaded"] is True

        # OpenAPI documents both endpoints
        paths = client.get("/openapi.json").json()["paths"]
        assert "/api/driver/night-hazards/analyze" in paths
        assert "/api/vision/night-hazards" in paths

        # Authority endpoint requires sign-in
        unauth = client.post(
            "/api/vision/night-hazards",
            files={"file": ("night.png", png_bytes, "image/png")},
        )
        assert unauth.status_code in (401, 403)

        # Driver endpoint is public (no sign-in)
        drv = client.post(
            "/api/driver/night-hazards/analyze",
            files={"file": ("night.png", png_bytes, "image/png")},
            data={"er_id": "1081846"},
        )
        assert drv.status_code == 200
        body = drv.json()
        assert body["model_provenance"]["trained_on_acdc"] is False
        assert body["processing_time_ms"]["total_ms"] >= 0.0
        assert "driver_alert_summary" in body

        # Empty upload rejected cleanly
        empty = client.post(
            "/api/driver/night-hazards/analyze",
            files={"file": ("empty.png", b"", "image/png")},
        )
        assert empty.status_code == 400
        assert empty.json()["error"]["code"] == "EMPTY_UPLOAD"

        # Unknown ER_ID rejected cleanly
        bad_er = client.post(
            "/api/driver/night-hazards/analyze",
            files={"file": ("night.png", png_bytes, "image/png")},
            data={"er_id": "999999999"},
        )
        assert bad_er.status_code == 404
        assert bad_er.json()["error"]["code"] == "SEGMENT_NOT_FOUND"

        # Sign in as official and call Authority endpoint
        pw = secrets.token_urlsafe(16)
        container.user_store.create("night_official", hash_password(pw), AUTHORITY_ROLE)
        tok = client.post("/api/auth/login", json={"username": "night_official", "password": pw}).json()["token"]
        auth_res = client.post(
            "/api/vision/night-hazards",
            headers={"Authorization": f"Bearer {tok}"},
            files={"file": ("night.png", png_bytes, "image/png")},
            data={"er_id": "1081846"},
        )
        assert auth_res.status_code == 200
        assert auth_res.json()["model_provenance"]["trained_on_acdc"] is False


def test_missing_nighttime_model_returns_503(tmp_path: Path) -> None:
    settings = Settings(
        sqlite_db_path=tmp_path / "rt2.db",
        nighttime_model_path=tmp_path / "missing_yolo.pt",
        vision_onnx_path=tmp_path / "none.onnx",
        vision_pt_path=tmp_path / "none.pt",
    )
    container = build_service_container(settings)
    app = create_app(settings, container=container)
    with TestClient(app) as client:
        res = client.post(
            "/api/driver/night-hazards/analyze",
            files={"file": ("night.png", _sample_night_png(), "image/png")},
        )
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "NIGHTTIME_MODEL_UNAVAILABLE"


def test_baseline_evaluation_report_generated_honestly() -> None:
    metrics_path = Path("reports/nighttime_hazard/nighttime_hazard_evaluation_metrics.json")
    report_path = Path("reports/nighttime_hazard/nighttime_hazard_evaluation_report.md")
    assert metrics_path.exists()
    assert report_path.exists()

    m = json.loads(metrics_path.read_text(encoding="utf-8"))
    assert m["dataset"]["num_images_evaluated"] == 106
    assert m["model"]["trained_on_acdc"] is False
    assert m["model"]["pothole_model_overwritten"] is False
    # Official instance metrics must stay null when gt_detection JSONs are absent
    assert m["official_instance_detection_metrics"]["mAP50"] is None
    assert m["official_instance_detection_metrics"]["mAP50_95"] is None
