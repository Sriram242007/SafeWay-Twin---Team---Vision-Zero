"""FastAPI integration and error-handling tests for the Blackspot Zero backend."""

from __future__ import annotations

import secrets
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.security import AUTHORITY_ROLE, hash_password
from backend.services import build_service_container
from src.vision.pothole_detector import BoundingBoxDetection, PotholeDetectionResult


@pytest.fixture(scope="module")
def api_client(tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    """Shared TestClient initialized once per module (verifying reusable repository pattern)."""
    tmp_dir = tmp_path_factory.mktemp("backend_runtime")
    settings = Settings(
        sqlite_db_path=tmp_dir / "test_runtime.db",
        vision_onnx_path=tmp_dir / "missing.onnx",
        vision_pt_path=tmp_dir / "missing.pt",
    )
    container = build_service_container(settings)
    app = create_app(settings, container=container)
    with TestClient(app) as client:
        # Most routes are for signed-in officials; sign the shared client in as one.
        password = secrets.token_urlsafe(16)
        container.user_store.create("test_official", hash_password(password), AUTHORITY_ROLE)
        login = client.post("/api/auth/login", json={"username": "test_official", "password": password})
        client.headers["Authorization"] = f"Bearer {login.json()['token']}"
        yield client


def _encode_sample_png() -> bytes:
    img = np.full((120, 160, 3), 140, dtype=np.uint8)
    cv2.rectangle(img, (20, 30), (140, 100), (80, 90, 100), -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def test_health_and_openapi_endpoints(api_client: TestClient) -> None:
    res = api_client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["passports_loaded"] == 71049
    assert body["storage_backend"] == "parquet_sqlite"
    assert body["visibility_engine_ready"] is True

    schema = api_client.get("/openapi.json").json()
    for path in (
        "/api/health",
        "/api/roads/summary",
        "/api/roads",
        "/api/roads/{segment_id}",
        "/api/roads/{segment_id}/risk",
        "/api/speed/observe",
        "/api/hazards",
        "/api/vision/analyze",
        "/api/interventions",
        "/api/interventions/optimize",
    ):
        assert path in schema["paths"]


def test_roads_summary_and_filtering(api_client: TestClient) -> None:
    sum_res = api_client.get("/api/roads/summary")
    assert sum_res.status_code == 200
    s = sum_res.json()
    assert s["total_segments"] == 71049
    assert s["unique_districts"] == 38
    assert s["risk_tier_distribution"]["critical"] == 1137

    list_res = api_client.get(
        "/api/roads",
        params={"district_id": 550, "risk_tier": "critical", "limit": 5, "include_geometry": True},
    )
    assert list_res.status_code == 200
    payload = list_res.json()
    assert payload["total"] > 0
    assert len(payload["items"]) <= 5
    first = payload["items"][0]
    assert first["district_id"] == 550
    assert first["risk_tier"] == "critical"
    assert first["geometry"]["type"] == "LineString"

    bbox_res = api_client.get(
        "/api/roads",
        params={"bbox": "78.4,10.9,78.7,11.1", "limit": 10, "include_geometry": False},
    )
    assert bbox_res.status_code == 200
    assert bbox_res.json()["total"] > 0
    assert bbox_res.json()["items"][0]["geometry"] is None


def test_road_detail_risk_and_error_handling(api_client: TestClient) -> None:
    detail = api_client.get("/api/roads/1081846")
    assert detail.status_code == 200
    d = detail.json()
    assert d["er_id"] == 1081846
    assert d["ER_ID"] == 1081846
    assert d["DRRP_ROAD_"] == "RR(ODR)13"
    assert d["passport_risk_score"] == pytest.approx(66.06)
    assert d["geometry"]["type"] == "LineString"

    risk = api_client.get("/api/roads/1081846/risk")
    assert risk.status_code == 200
    r = risk.json()
    assert r["er_id"] == 1081846
    assert r["risk_tier"] == "critical"
    assert len(r["contributing_factors"]) > 0
    assert r["confidence"]["level"] in {"high", "medium", "low"}
    assert len(r["evidence"]) >= 4

    # Not found -> 404 SEGMENT_NOT_FOUND
    missing = api_client.get("/api/roads/999999999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "SEGMENT_NOT_FOUND"

    # Invalid negative/zero ER_ID -> 400 INVALID_ROAD_ID
    bad_id = api_client.get("/api/roads/-5")
    assert bad_id.status_code == 400
    assert bad_id.json()["error"]["code"] == "INVALID_ROAD_ID"

    # Invalid bbox -> 400 INVALID_REQUEST
    bad_bbox = api_client.get("/api/roads", params={"bbox": "80,12,76,10"})
    assert bad_bbox.status_code == 400
    assert bad_bbox.json()["error"]["code"] == "INVALID_REQUEST"


def test_speed_observe_and_hazard_reporting(api_client: TestClient) -> None:
    speed_res = api_client.post(
        "/api/speed/observe",
        json={
            "lat": 10.984157,
            "lon": 78.571248,
            "observed_speed_kmph": 58.0,
            "er_id": 1081846,
            "weather_condition": "night_foggy",
        },
    )
    assert speed_res.status_code == 200
    ev = speed_res.json()
    assert ev["matched_er_id"] == 1081846
    assert ev["compatibility_status"] == "UNSAFE_CRITICAL"
    assert ev["speed_comparison"]["observed_speed_kmph"] == pytest.approx(58.0)

    # Also verify live GPS matching without explicit er_id
    live_res = api_client.post(
        "/api/speed/observe",
        json={"lat": 10.984157, "lon": 78.571248, "observed_speed_kmph": 15.0},
    )
    assert live_res.status_code == 200
    assert live_res.json()["matched_er_id"] > 0

    haz_res = api_client.post(
        "/api/hazards",
        json={
            "hazard_type": "pothole",
            "lat": 10.984157,
            "lon": 78.571248,
            "er_id": 1081846,
            "description": "Deep edge pothole near school turn",
            "source": "driver_app",
        },
    )
    assert haz_res.status_code == 201
    assert haz_res.json()["er_id"] == 1081846
    assert haz_res.json()["status"] == "recorded"

    # Hazard referencing unknown ER_ID returns 404
    bad_haz = api_client.post(
        "/api/hazards",
        json={"hazard_type": "pothole", "lat": 10.98, "lon": 78.57, "er_id": 999999999},
    )
    assert bad_haz.status_code == 404
    assert bad_haz.json()["error"]["code"] == "SEGMENT_NOT_FOUND"


def test_vision_analyze_unavailable_without_fake_detections_and_with_detector(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    png_bytes = _encode_sample_png()
    res = api_client.post(
        "/api/vision/analyze",
        files={"file": ("sample.png", png_bytes, "image/png")},
        data={"er_id": "1081846"},
    )
    # Must NOT return fake detections when detector weights are unavailable
    assert res.status_code == 503
    err = res.json()["error"]
    assert err["code"] == "VISION_MODEL_UNAVAILABLE"
    assert "visibility_analysis" in err["details"]
    assert 0.0 <= err["details"]["visibility_analysis"]["low_visibility_index"] <= 1.0

    # Empty upload -> 400 EMPTY_UPLOAD
    empty_res = api_client.post(
        "/api/vision/analyze",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert empty_res.status_code == 400
    assert empty_res.json()["error"]["code"] == "EMPTY_UPLOAD"

    # Verify full 200 OK path when a PotholeDetectorService instance is loaded
    class _StubLoadedDetector:
        def detect_image(self, image_bytes: bytes) -> PotholeDetectionResult:
            return PotholeDetectionResult(
                image_source="<bytes>",
                image_width=160,
                image_height=120,
                pothole_count=1,
                hazards=[
                    BoundingBoxDetection(
                        label="pothole",
                        class_id=0,
                        confidence=0.88,
                        bbox_norm=[0.5, 0.5, 0.2, 0.15],
                        bbox_xyxy_px=[64.0, 51.0, 96.0, 69.0],
                    )
                ],
                inference_latency_ms=4.2,
                model_format="onnx",
                model_path="stub.onnx",
                conf_threshold=0.25,
                iou_threshold=0.45,
            )

    vision_svc = api_client.app.state.container.vision_service
    monkeypatch.setattr(vision_svc, "_detector", _StubLoadedDetector())
    ok_res = api_client.post(
        "/api/vision/analyze",
        files={"file": ("sample.png", png_bytes, "image/png")},
        data={"er_id": "1081846"},
    )
    assert ok_res.status_code == 200
    ok_body = ok_res.json()
    assert ok_body["pothole_count"] == 1
    assert ok_body["hazards"][0]["label"] == "pothole"
    assert ok_body["weather_class"] in {"day_clear", "foggy", "rainy", "night"}


def test_interventions_list_and_optimize(api_client: TestClient) -> None:
    list_res = api_client.get("/api/interventions", params={"district_id": 550, "limit": 10})
    assert list_res.status_code == 200
    items = list_res.json()["items"]
    assert len(items) > 0
    assert all(i["recommended_intervention"] != "routine_monitoring" for i in items)

    opt_res = api_client.post(
        "/api/interventions/optimize",
        json={
            "budget_inr": 350000,
            "district_id": 550,
            "max_segments": 10,
            "prioritize_school_zones": True,
        },
    )
    assert opt_res.status_code == 200
    plan = opt_res.json()
    assert plan["allocated_inr"] <= 350000
    assert plan["has_illustrative_costs"] is True
    assert plan["expected_risk_reduction_total"] is None
    assert len(plan["selected_interventions"]) >= 1
    first = plan["selected_interventions"][0]
    assert "safety_priority" in first
    assert "estimated_cost" in first
    assert "engineering_feasibility" in first
    assert "data_confidence" in first


def test_missing_dataset_file_handled_cleanly(tmp_path: Path) -> None:
    bad_settings = Settings(
        passport_parquet_path=tmp_path / "does_not_exist.parquet",
        sqlite_db_path=tmp_path / "db.sqlite",
    )
    with pytest.raises(FileNotFoundError):
        build_service_container(bad_settings)
