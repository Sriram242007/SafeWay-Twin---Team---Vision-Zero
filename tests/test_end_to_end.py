"""End-to-end API tests on the real passport data and installed models, with a throwaway database.

A: driver, B: authority, C: the same road on both sides, D: failure handling.
The day/night model is tested for real when its file is present and skipped, not faked, when it is not.
"""

from __future__ import annotations

import secrets
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.config import PROJECT_ROOT, Settings
from backend.main import create_app
from backend.security import AUTHORITY_ROLE, hash_password
from backend.services import ServiceContainer, build_service_container
from backend.services.analytics_service import MIN_READINGS

NIGHT_PHOTOS = sorted((PROJECT_ROOT / "reports" / "nighttime_hazard" / "examples").glob("*.jpg"))
DAY_NIGHT_MODEL = Settings().day_night_model_path
MISSING_ROAD = 999999999


@pytest.fixture(scope="module")
def container(tmp_path_factory: pytest.TempPathFactory) -> ServiceContainer:
    tmp: Path = tmp_path_factory.mktemp("e2e_runtime")
    return build_service_container(Settings(require_login=True, sqlite_db_path=tmp / "e2e.db"))


@pytest.fixture(scope="module")
def driver(container: ServiceContainer) -> TestClient:
    """A caller who never signs in."""
    with TestClient(create_app(container.settings, container=container)) as client:
        yield client


@pytest.fixture(scope="module")
def official(container: ServiceContainer) -> TestClient:
    password = secrets.token_urlsafe(16)
    container.user_store.create("e2e_official", hash_password(password), AUTHORITY_ROLE)
    with TestClient(create_app(container.settings, container=container)) as client:
        login = client.post("/api/auth/login", json={"username": "e2e_official", "password": password})
        client.headers["Authorization"] = f"Bearer {login.json()['token']}"
        yield client


@pytest.fixture(scope="module")
def er_id(driver: TestClient) -> int:
    """A real critical road with a sharp curve, found through the public API."""
    for item in driver.get("/api/driver/roads", params={"limit": 10}).json()["items"]:
        if _approach(driver, item["er_id"]) is not None:
            return item["er_id"]
    pytest.fail("No featured road has a sharp curve to approach.")


def _observe(client: TestClient, er_id: int, chainage: float, speed: float = 60.0, **extra):
    lon, lat = client.get(f"/api/driver/roads/{er_id}").json()["geometry"]["coordinates"][0]
    body = {"lat": lat, "lon": lon, "er_id": er_id, "chainage_m": chainage, "observed_speed_kmph": speed, **extra}
    res = client.post("/api/speed/observe", json=body)
    assert res.status_code == 200, res.text
    return res.json()


def _approach(client: TestClient, er_id: int) -> dict | None:
    """Drive in 50 m steps until a curve warning is given before the curve."""
    for chainage in range(0, 2000, 50):
        result = _observe(client, er_id, chainage)
        for w in result["warnings"]:
            if w["warning_type"] == "HIGH_RISK_CURVE_APPROACH" and w["distance_to_hazard_m"] > 15:
                return w
    return None


def _photo(kind: str = "day", seed: int = 0) -> bytes:
    """A synthetic picture for plumbing tests; never used to claim a model is accurate."""
    rng = np.random.default_rng(seed)
    level = {"day": 150, "dark": 14, "fog": 205}[kind]
    noise = {"day": 50, "dark": 8, "fog": 4}[kind]
    img = np.clip(rng.normal(level, noise, (360, 640, 3)), 0, 255).astype(np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def _upload(client: TestClient, path: str, data: bytes, mime: str = "image/jpeg", **form):
    return client.post(path, files={"file": ("road.jpg", data, mime)}, data=form)


# ---------------------------------------------------------------- A. driver


def test_a_driver_gets_a_warning_before_a_sharp_curve(driver: TestClient, er_id: int) -> None:
    warning = _approach(driver, er_id)
    assert warning["voice_alert_code"] == "SHARP_CURVE_SLOW_DOWN"
    assert 15 < warning["distance_to_hazard_m"] <= 350
    assert warning["reference_speed_kmph"] < warning["observed_speed_kmph"]
    assert warning["is_reference_officially_certified"] is False


def test_a_slow_driver_is_not_told_to_brake(driver: TestClient, er_id: int) -> None:
    result = _observe(driver, er_id, 0, speed=10)
    assert result["compatibility_status"] == "SAFE"
    assert not [w for w in result["warnings"] if w["warning_type"] == "HIGH_RISK_CURVE_APPROACH"]


def test_a_gps_position_matches_the_same_road(driver: TestClient, er_id: int) -> None:
    coords = driver.get(f"/api/driver/roads/{er_id}").json()["geometry"]["coordinates"]
    lon, lat = coords[len(coords) // 2]
    res = driver.post("/api/speed/observe", json={"lat": lat, "lon": lon, "observed_speed_kmph": 30}).json()
    assert res["snap_distance_m"] < 5


def test_a_reported_hazard_warns_the_next_driver(driver: TestClient, er_id: int) -> None:
    """Uses the matched chainage, so it also proves the report was placed on the road."""
    coords = driver.get(f"/api/driver/roads/{er_id}").json()["geometry"]["coordinates"]
    lon, lat = coords[len(coords) // 2]
    here = driver.post(
        "/api/speed/observe", json={"lat": lat, "lon": lon, "er_id": er_id, "observed_speed_kmph": 30}
    ).json()["chainage_m"]
    for _ in range(2):
        sent = driver.post("/api/hazards", json={"lat": lat, "lon": lon, "er_id": er_id, "hazard_type": "pothole"})
        assert sent.status_code in (200, 201)

    ahead = _observe(driver, er_id, max(0.0, here - 100))["reported_hazards"]
    assert [(h["hazard_type"], h["report_count"], h["is_verified"]) for h in ahead] == [("pothole", 2, False)]
    assert ahead[0]["distance_m"] == pytest.approx(min(100.0, here), abs=2)
    assert _observe(driver, er_id, here + 20)["reported_hazards"] == []


def test_a_school_zone_warns_without_claiming_a_position(driver: TestClient, official: TestClient) -> None:
    page = official.get("/api/roads", params={"risk_tier": "critical", "limit": 100}).json()["items"]
    road = next(r for r in page if r["school_zone_flag"])
    middle = official.get(f"/api/roads/{road['er_id']}").json()["length_m"] / 2
    result = _observe(driver, road["er_id"], max(0.0, middle - 100), speed=30)
    school = [w for w in result["warnings"] if w["warning_type"] == "SCHOOL_ZONE_APPROACH"]
    assert school and "not recorded" in school[0]["reasons"][0]
    assert result["next_hazard"] is None or result["next_hazard"]["hazard_type"] != "SCHOOL_ZONE"


def test_a_photo_check_reports_each_model_separately(
    driver: TestClient, container: ServiceContainer, er_id: int
) -> None:
    res = _upload(driver, "/api/driver/photo-check", _photo("dark"), er_id=er_id)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["low_light"]["screening_status"] == "likely_nighttime_or_low_light"
    installed = {
        "potholes": container.vision_service.pothole_model_loaded,
        "weather": container.vision_service.weather_classifier is not None,
        "day_night": container.risk_service.day_night_classifier is not None,
    }
    for name, ready in installed.items():
        assert body[name]["status"] == ("checked" if ready else "unavailable"), name


@pytest.mark.skipif(not NIGHT_PHOTOS, reason="No example night photos in the repository")
def test_a_real_night_photo_finds_road_users_and_low_light(driver: TestClient) -> None:
    counts = []
    for path in NIGHT_PHOTOS[:3]:
        body = _upload(driver, "/api/driver/photo-check", path.read_bytes()).json()
        assert body["low_light"]["screening_status"] != "likely_daytime", path.name
        counts.append(body["road_users"]["count"])
        for box in body["road_users"]["detections"]:
            assert all(0 <= v <= 1 for v in box["bbox_norm"])
    assert any(counts)


@pytest.mark.skipif(not DAY_NIGHT_MODEL.exists(), reason=f"{DAY_NIGHT_MODEL.name} is not installed")
def test_a_real_day_night_model_reads_a_night_photo(driver: TestClient) -> None:
    found = [_upload(driver, "/api/driver/photo-check", p.read_bytes()).json()["day_night"] for p in NIGHT_PHOTOS]
    assert all(f["status"] == "checked" for f in found)
    assert sum(f["label"] == "night" for f in found) > len(found) / 2


def test_a_day_night_model_is_connected_to_the_photo_check(
    driver: TestClient, container: ServiceContainer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Wiring only: a stand-in shows a loaded classifier's answer reaches the driver unchanged."""
    stand_in = SimpleNamespace(classify_image=lambda _: SimpleNamespace(lighting_class="night", confidence=0.83))
    monkeypatch.setattr(container.risk_service, "_day_night_classifier", stand_in)
    body = _upload(driver, "/api/driver/photo-check", _photo("dark", seed=9)).json()["day_night"]
    assert (body["label"], body["confidence"], body["is_verified"]) == ("night", 0.83, False)


# ---------------------------------------------------------------- B. authority


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/analytics/speed"),
        ("get", "/api/analytics/visibility"),
        ("get", "/api/improvements"),
        ("post", "/api/improvements"),
        ("post", "/api/vision/photo-check"),
    ],
)
def test_b_new_pages_are_for_officials_only(driver: TestClient, method: str, path: str) -> None:
    res = driver.request(method, path)
    assert (res.status_code, res.json()["error"]["code"]) == (401, "AUTH_REQUIRED")


def test_b_dashboard_map_passport_and_plan(official: TestClient, er_id: int) -> None:
    assert official.get("/api/roads/summary").json()["total_segments"] > 0
    lon, lat = official.get(f"/api/roads/{er_id}").json()["geometry"]["coordinates"][0]
    box = f"{lon - 0.02},{lat - 0.02},{lon + 0.02},{lat + 0.02}"
    on_map = official.get("/api/roads", params={"bbox": box, "include_geometry": True, "limit": 200}).json()
    assert er_id in [r["er_id"] for r in on_map["items"]]

    plan = official.post("/api/interventions/optimize", json={"er_ids": [er_id], "budget_inr": 500000}).json()
    assert plan["allocated_inr"] <= 500000
    assert plan["allocated_inr"] + plan["remaining_budget_inr"] == pytest.approx(500000)
    assert all(i["er_id"] == er_id for i in plan["selected_interventions"])


def test_b_speed_hotspots_never_mix_simulated_and_gps(
    driver: TestClient, official: TestClient, er_id: int
) -> None:
    before = official.get("/api/analytics/speed").json()["readings_by_source"]
    for i in range(MIN_READINGS):
        _observe(driver, er_id, i * 10, speed=70, source="simulated")
    _observe(driver, er_id, 0, speed=70, source="gps")
    _observe(driver, er_id, 0, speed=2, source="gps")  # parked: not kept
    _observe(driver, er_id, 0, speed=70)  # no source: not kept

    simulated = official.get("/api/analytics/speed", params={"source": "simulated"}).json()
    after = simulated["readings_by_source"]
    assert after["simulated"] - before["simulated"] == MIN_READINGS
    assert after["gps"] - before["gps"] == 1
    top = next(h for h in simulated["hotspots"] if h["er_id"] == er_id)
    assert top["enough_readings"] and top["over_advisory_share"] == 1.0 and top["p85_speed_kmph"] == 70

    live = official.get("/api/analytics/speed", params={"source": "gps"}).json()
    assert [(h["er_id"], h["readings"], h["enough_readings"]) for h in live["hotspots"]] == [(er_id, 1, False)]


def test_b_design_gap_comes_from_the_passports(official: TestClient) -> None:
    gap = official.get("/api/analytics/speed").json()["design_gap"]
    summary = official.get("/api/roads/summary").json()
    assert gap["segments_with_gap"] == sum(b["segments"] for b in gap["bands"])
    assert gap["segments_with_gap"] == summary["speed_incompatible_segments"]
    worst = gap["largest"][0]
    road = official.get(f"/api/roads/{worst['er_id']}").json()
    assert road["speed_geometry_gap_kmph"] == pytest.approx(worst["gap_kmph"])


def test_b_visibility_counts_each_photo_once(driver: TestClient, official: TestClient, er_id: int) -> None:
    before = official.get("/api/analytics/visibility").json()["total_photos"]
    photo = _photo("fog", seed=3)
    for _ in range(2):
        assert _upload(driver, "/api/driver/photo-check", photo, er_id=er_id).status_code == 200
    # The same photo scored by an official through the road assessment is still the same check.
    assert _upload(official, f"/api/roads/{er_id}/assessment/image", photo).status_code == 200
    body = official.get("/api/analytics/visibility").json()
    assert body["total_photos"] == before + 1
    assert er_id in [r["er_id"] for r in body["roads"]]
    for group in ("by_day_night", "by_weather", "by_visibility", "by_screening"):
        assert sum(c["count"] for c in body[group]) == body["total_photos"], group


def test_b_improvement_needs_evidence_before_it_is_verified(official: TestClient, er_id: int) -> None:
    plan = {"er_id": er_id, "category": "signage_improvements", "planned_cost_inr": 45000}
    made = official.post("/api/improvements", json=plan)
    assert made.status_code == 201, made.text
    url = f"/api/improvements/{made.json()['improvement_id']}"
    assert made.json()["created_by"] == "e2e_official"
    assert official.post("/api/improvements", json=plan).json()["error"]["code"] == "ALREADY_TRACKED"

    def code(res) -> str:
        assert res.status_code == 409, res.text
        return res.json()["error"]["code"]

    verdict = {"outcome": "worked", "note": "Chevrons are in place and readable at night."}
    assert code(official.patch(f"{url}/status", json={"status": "completed"})) == "INVALID_STATUS_CHANGE"
    assert code(official.post(f"{url}/verify", json=verdict)) == "NOT_COMPLETED"
    assert code(_upload(official, f"{url}/photos", _photo(), stage="after")) == "NOT_COMPLETED"
    assert _upload(official, f"{url}/photos", _photo(), stage="before").status_code == 200
    assert official.patch(f"{url}/status", json={"status": "in_progress"}).status_code == 200
    assert official.patch(f"{url}/status", json={"status": "completed"}).status_code == 200
    assert code(official.post(f"{url}/verify", json=verdict)) == "AFTER_EVIDENCE_REQUIRED"
    assert _upload(official, f"{url}/photos", _photo(seed=1), stage="after").status_code == 200

    done = official.post(f"{url}/verify", json=verdict).json()
    assert (done["status"], done["outcome"], done["verified_by"]) == ("verified", "worked", "e2e_official")
    assert [e["stage"] for e in done["evidence"]] == ["before", "after"]
    # One GPS reading is far too few, so no rate is shown for it.
    assert done["comparison"]["speed_before"]["over_advisory_share"] is None
    assert code(official.patch(f"{url}/status", json={"status": "in_progress"})) == "INVALID_STATUS_CHANGE"
    assert code(official.delete(url)) == "WORK_STARTED"


# ---------------------------------------------------------------- C. consistency


def test_c_driver_and_official_see_the_same_road(driver: TestClient, official: TestClient, er_id: int) -> None:
    public = driver.get(f"/api/driver/roads/{er_id}").json()
    passport = official.get(f"/api/roads/{er_id}").json()
    for key in ("er_id", "road_name", "risk_tier", "road_category", "design_speed_kmph", "geometry"):
        assert public[key] == passport[key], key

    speed = _observe(driver, er_id, 0)
    assert speed["matched_er_id"] == er_id
    assert speed["speed_comparison"]["compared_advisory_speed_kmph"] == passport["advisory_speed_kmph"]

    risk = official.get(f"/api/roads/{er_id}/risk").json()
    assessment = official.get(f"/api/roads/{er_id}/assessment").json()
    assert risk["passport_risk_score"] == passport["passport_risk_score"]
    assert assessment["road_segment"]["ER_ID"] == er_id
    assert assessment["road_risk_score"]["historical_passport_risk_score"] == passport["passport_risk_score"]


def test_c_photo_evidence_agrees_across_both_sides(driver: TestClient, official: TestClient, er_id: int) -> None:
    photo = NIGHT_PHOTOS[0].read_bytes() if NIGHT_PHOTOS else _photo("dark", seed=5)
    mine = _upload(driver, "/api/driver/photo-check", photo, er_id=er_id).json()
    theirs = _upload(official, f"/api/roads/{er_id}/assessment/image", photo, include_nighttime=True).json()
    assert theirs["current_hazard_assessment"]["pothole_count"] == mine["potholes"]["count"]
    assert theirs["weather_assessment"]["weather_class"] == (mine["weather"]["weather_class"] or "unknown")
    screening = theirs["visibility_assessment"]["low_light_screening"]["screening_status"]
    assert screening == mine["low_light"]["screening_status"]
    # A photo never rewrites the stored road score.
    assert theirs["historical_road_risk_modified"] is False


# ---------------------------------------------------------------- D. failures


def test_d_missing_weights_are_reported_not_faked(tmp_path: Path) -> None:
    gone = tmp_path / "missing"
    bare = build_service_container(
        Settings(
            sqlite_db_path=tmp_path / "bare.db",
            vision_onnx_path=gone / "a.onnx",
            vision_pt_path=gone / "a.pt",
            nighttime_model_path=gone / "b.pt",
            weather_model_path=gone / "c.joblib",
            day_night_model_path=gone / "d.joblib",
        )
    )
    with TestClient(create_app(bare.settings, container=bare)) as client:
        health = client.get("/api/health").json()
        for flag in ("pothole_model_loaded", "weather_model_loaded", "day_night_model_loaded"):
            assert health[flag] is False, flag
        body = _upload(client, "/api/driver/photo-check", _photo("dark")).json()
    for name in ("potholes", "road_users", "weather", "day_night"):
        assert body[name]["status"] == "unavailable" and body[name]["reason"], name
    assert body["potholes"]["count"] is None and body["weather"]["weather_class"] is None
    # OpenCV needs no weights, so the low-light screening still works.
    assert body["low_light"]["screening_status"] == "likely_nighttime_or_low_light"


@pytest.mark.parametrize(
    "data,mime,status,code",
    [
        (b"", "image/jpeg", 400, "EMPTY_UPLOAD"),
        (b"this is not a picture", "image/jpeg", 400, "INVALID_IMAGE"),
        (_photo()[:200], "image/jpeg", 400, "INVALID_IMAGE"),
        (_photo(), "text/plain", 400, "UNSUPPORTED_MEDIA_TYPE"),
        (b"\xff" * (10 * 1024 * 1024 + 1), "image/jpeg", 413, "FILE_TOO_LARGE"),
    ],
    ids=["empty", "not-an-image", "truncated", "wrong-type", "too-large"],
)
def test_d_bad_uploads(driver: TestClient, data: bytes, mime: str, status: int, code: str) -> None:
    res = _upload(driver, "/api/driver/photo-check", data, mime)
    assert (res.status_code, res.json()["error"]["code"]) == (status, code)


def test_d_photo_with_nothing_in_it(driver: TestClient) -> None:
    ok, buf = cv2.imencode(".png", np.full((240, 320, 3), 128, np.uint8))
    assert ok
    body = _upload(driver, "/api/driver/photo-check", buf.tobytes(), "image/png").json()
    assert body["road_users"]["detections"] == [] and body["potholes"]["detections"] == []


def test_d_bad_positions_and_road_ids(driver: TestClient, official: TestClient) -> None:
    def observe(**body):
        return driver.post("/api/speed/observe", json={"observed_speed_kmph": 40, **body})

    assert observe(lat=95, lon=78).status_code == 422
    assert observe(lat="here", lon=78).status_code == 422
    assert observe(lat=0.0, lon=0.0).status_code == 404  # open sea
    assert observe(lat=11, lon=78, er_id=MISSING_ROAD).status_code == 404
    assert observe(lat=11, lon=78, source="teleport").status_code == 422
    assert driver.get(f"/api/driver/roads/{MISSING_ROAD}").status_code == 404
    assert official.get("/api/roads/not-a-road").status_code == 404
    assert _upload(driver, "/api/driver/photo-check", _photo(), er_id=MISSING_ROAD).status_code == 404
    unknown = {"er_id": MISSING_ROAD, "category": "signage_improvements"}
    assert official.post("/api/improvements", json=unknown).status_code == 404
    assert official.get("/api/improvements", params={"er_id": 0}).status_code == 422


def test_d_wrong_password_and_forged_token(driver: TestClient) -> None:
    wrong = driver.post("/api/auth/login", json={"username": "e2e_official", "password": "definitely-wrong"})
    assert wrong.status_code == 401
    forged = driver.get("/api/analytics/speed", headers={"Authorization": "Bearer not.a.token"})
    assert forged.status_code == 401


def test_d_storage_failure_still_warns_the_driver(
    driver: TestClient, container: ServiceContainer, er_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(**_):
        raise OSError("disk full")

    monkeypatch.setattr(container.speed_service._observations, "add_speed", broken)
    assert _observe(driver, er_id, 0, source="gps")["matched_er_id"] == er_id
