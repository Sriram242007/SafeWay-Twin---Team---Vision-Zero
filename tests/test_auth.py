"""Access rules: drivers need no account, road authority pages need a signed-in official."""

from __future__ import annotations

import secrets
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings, build_settings_from_env
from backend.main import create_app
from backend.security import AUTHORITY_ROLE, create_token, decode_token, hash_password, verify_password
from backend.services import ServiceContainer, build_service_container

PASSWORD = secrets.token_urlsafe(16)


@pytest.fixture(scope="module")
def container(tmp_path_factory: pytest.TempPathFactory) -> ServiceContainer:
    tmp: Path = tmp_path_factory.mktemp("auth_runtime")
    built = build_service_container(
        Settings(
            require_login=True,
            sqlite_db_path=tmp / "auth.db",
            vision_onnx_path=tmp / "no.onnx",
            vision_pt_path=tmp / "no.pt",
        )
    )
    built.user_store.create("official", hash_password(PASSWORD), AUTHORITY_ROLE)
    return built


@pytest.fixture()
def client(container: ServiceContainer) -> TestClient:
    with TestClient(create_app(container.settings, container=container)) as test_client:
        yield test_client


def _sign_in(client: TestClient, username: str = "official", password: str = PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/roads"),
        ("get", "/api/roads/summary"),
        ("get", "/api/roads/1079055"),
        ("get", "/api/roads/1079055/risk"),
        ("get", "/api/hazards"),
        ("get", "/api/interventions"),
        ("post", "/api/interventions/optimize"),
        ("post", "/api/vision/analyze"),
        ("get", "/api/auth/me"),
    ],
)
def test_official_routes_reject_anonymous_callers(client: TestClient, method: str, path: str) -> None:
    res = client.request(method, path)
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "AUTH_REQUIRED"


def test_everything_opens_without_an_account_when_login_is_off(container: ServiceContainer) -> None:
    settings = container.settings.model_copy(update={"require_login": False})
    with TestClient(create_app(settings, container=replace(container, settings=settings))) as guest:
        assert guest.get("/api/roads/summary").status_code == 200
        assert guest.get("/api/hazards").status_code == 200
        # A token left over from an earlier session must not lock the visitor out.
        me = guest.get("/api/auth/me", headers={"Authorization": "Bearer stale"})
        assert me.json() == {"username": "guest", "role": "authority"}


@pytest.mark.parametrize("value,expected", [(None, False), ("false", False), ("true", True), ("1", True)])
def test_login_switch_is_read_from_the_environment(monkeypatch: pytest.MonkeyPatch, value, expected) -> None:
    monkeypatch.delenv("SAFEWAY_REQUIRE_LOGIN", raising=False)
    if value is not None:
        monkeypatch.setenv("SAFEWAY_REQUIRE_LOGIN", value)
    assert build_settings_from_env().require_login is expected


def test_driver_needs_no_account(client: TestClient) -> None:
    featured = client.get("/api/driver/roads")
    assert featured.status_code == 200
    er_id = featured.json()["items"][0]["er_id"]

    road = client.get(f"/api/driver/roads/{er_id}").json()
    assert road["geometry"]["coordinates"]
    # The public record carries no population or facility data.
    assert "pop_within_250m" not in road and "passport_risk_score" not in road

    speed = client.post("/api/speed/observe", json={"lat": 10.932958, "lon": 79.287379, "observed_speed_kmph": 40})
    assert speed.status_code == 200
    report = client.post("/api/hazards", json={"hazard_type": "pothole", "lat": 10.93, "lon": 79.28})
    assert report.status_code == 201


def test_official_signs_in_and_reads_the_network(client: TestClient) -> None:
    res = _sign_in(client)
    assert res.status_code == 200
    assert res.json()["user"] == {"username": "official", "role": "authority"}
    headers = {"Authorization": f"Bearer {res.json()['token']}"}
    assert client.get("/api/roads/summary", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).json()["username"] == "official"


def test_wrong_password_and_forged_token_are_rejected(client: TestClient, container: ServiceContainer) -> None:
    assert _sign_in(client, password="not-the-password").json()["error"]["code"] == "BAD_CREDENTIALS"
    assert _sign_in(client, username="nobody").json()["error"]["code"] == "BAD_CREDENTIALS"
    forged = create_token("some-other-secret", username="official", role=AUTHORITY_ROLE, ttl_seconds=60)
    res = client.get("/api/roads/summary", headers={"Authorization": f"Bearer {forged}"})
    assert res.json()["error"]["code"] == "INVALID_TOKEN"


def test_removed_account_loses_access(client: TestClient, container: ServiceContainer) -> None:
    container.user_store.create("leaver", hash_password(PASSWORD), AUTHORITY_ROLE)
    token = _sign_in(client, username="leaver").json()["token"]
    container.user_store.delete("leaver")
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


def test_repeated_failures_are_throttled(client: TestClient) -> None:
    for _ in range(5):
        _sign_in(client, username="guessed", password="wrong")
    res = _sign_in(client, username="guessed", password="wrong")
    assert res.status_code == 429


def test_password_hashing_and_token_expiry() -> None:
    stored = hash_password(PASSWORD)
    assert PASSWORD not in stored
    assert verify_password(PASSWORD, stored)
    assert not verify_password("wrong", stored)
    assert decode_token(create_token("k", username="a", role="authority", ttl_seconds=-1), "k") is None
    assert decode_token("garbage", "k") is None
