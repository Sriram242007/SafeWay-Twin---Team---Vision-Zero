"""Environment-based configuration for the SafeWay Twin FastAPI backend."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _resolve_project_path(raw: str | None, default: Path) -> Path:
    """Resolve an env path relative to PROJECT_ROOT when not already absolute."""
    if not raw:
        return default
    candidate = Path(raw)
    return candidate if candidate.is_absolute() else (PROJECT_ROOT / candidate)


class Settings(BaseModel):
    """Runtime settings loaded from environment variables (with safe project defaults)."""

    service_name: str = Field(default="safeway-twin")
    app_title: str = Field(default="SafeWay Twin (RoadGuard AI) API")
    version: str = Field(default="0.1.0")
    environment: str = Field(default="development")
    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8000, ge=1, le=65535)

    # Data & storage configuration
    db_backend: Literal["parquet_sqlite", "postgres_postgis"] = Field(default="parquet_sqlite")
    passport_parquet_path: Path = Field(
        default=PROJECT_ROOT
        / "data"
        / "processed"
        / "road_safety_passport"
        / "tn_road_safety_passport_full.parquet"
    )
    passport_summary_json_path: Path = Field(
        default=PROJECT_ROOT
        / "data"
        / "processed"
        / "road_safety_passport"
        / "passport_split_summary.json"
    )
    database_url: str | None = Field(default=None)
    sqlite_db_path: Path = Field(default=PROJECT_ROOT / "data" / "runtime" / "safeway_runtime.db")

    # Vision & risk model paths
    vision_onnx_path: Path = Field(default=PROJECT_ROOT / "models" / "pothole" / "pothole_detector.onnx")
    vision_pt_path: Path = Field(default=PROJECT_ROOT / "models" / "pothole" / "pothole_detector.pt")
    nighttime_model_path: Path = Field(default=PROJECT_ROOT / "yolov8n.pt")
    nighttime_imgsz: int = Field(default=640, ge=160, le=1280)
    nighttime_conf_threshold: float = Field(default=0.25, gt=0.0, lt=1.0)
    weather_model_path: Path = Field(default=PROJECT_ROOT / "models" / "visibility" / "weather_classifier.joblib")
    day_night_model_path: Path = Field(default=PROJECT_ROOT / "models" / "visibility" / "day_night_classifier.joblib")
    morth_priors_path: Path = Field(
        default=PROJECT_ROOT / "data" / "processed" / "morth" / "morth_risk_priors.json"
    )
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, gt=0)

    # Off while the prototype is being judged: every page opens without an account.
    # Turn it on before putting the app on a public server.
    require_login: bool = Field(default=False)

    # Road authority sign-in. Without a secret a random one is made at start-up,
    # which signs everyone out whenever the server restarts.
    auth_secret: str | None = Field(default=None)
    auth_token_minutes: int = Field(default=480, ge=1, le=10080)

    # CORS origins for local Vite frontend
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )


def build_settings_from_env() -> Settings:
    """Construct ``Settings`` from ``SAFEWAY_*`` environment variables."""
    backend_mode = os.getenv("SAFEWAY_DB_BACKEND", "parquet_sqlite").strip().lower()
    if backend_mode not in {"parquet_sqlite", "postgres_postgis"}:
        raise ValueError(
            f"Unsupported SAFEWAY_DB_BACKEND='{backend_mode}'. Expected 'parquet_sqlite' or 'postgres_postgis'."
        )

    cors_raw = os.getenv("SAFEWAY_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return Settings(
        service_name=os.getenv("SAFEWAY_SERVICE_NAME", "safeway-twin"),
        version=os.getenv("SAFEWAY_VERSION", "0.1.0"),
        environment=os.getenv("SAFEWAY_ENV", "development"),
        host=os.getenv("SAFEWAY_HOST", "127.0.0.1"),
        port=int(os.getenv("SAFEWAY_PORT", "8000")),
        db_backend=backend_mode,  # type: ignore[arg-type]
        passport_parquet_path=_resolve_project_path(
            os.getenv("SAFEWAY_PASSPORT_PARQUET"),
            PROJECT_ROOT / "data" / "processed" / "road_safety_passport" / "tn_road_safety_passport_full.parquet",
        ),
        passport_summary_json_path=_resolve_project_path(
            os.getenv("SAFEWAY_PASSPORT_SUMMARY_JSON"),
            PROJECT_ROOT / "data" / "processed" / "road_safety_passport" / "passport_split_summary.json",
        ),
        database_url=os.getenv("SAFEWAY_DATABASE_URL") or None,
        sqlite_db_path=_resolve_project_path(
            os.getenv("SAFEWAY_SQLITE_PATH"),
            PROJECT_ROOT / "data" / "runtime" / "safeway_runtime.db",
        ),
        vision_onnx_path=_resolve_project_path(
            os.getenv("SAFEWAY_VISION_ONNX_PATH"),
            PROJECT_ROOT / "models" / "pothole" / "pothole_detector.onnx",
        ),
        vision_pt_path=_resolve_project_path(
            os.getenv("SAFEWAY_VISION_PT_PATH"),
            PROJECT_ROOT / "models" / "pothole" / "pothole_detector.pt",
        ),
        nighttime_model_path=_resolve_project_path(
            os.getenv("SAFEWAY_NIGHTTIME_MODEL_PATH"),
            PROJECT_ROOT / "yolov8n.pt",
        ),
        nighttime_imgsz=int(os.getenv("SAFEWAY_NIGHTTIME_IMGSZ", "640")),
        nighttime_conf_threshold=float(os.getenv("SAFEWAY_NIGHTTIME_CONF", "0.25")),
        weather_model_path=_resolve_project_path(
            os.getenv("SAFEWAY_WEATHER_MODEL_PATH"),
            PROJECT_ROOT / "models" / "visibility" / "weather_classifier.joblib",
        ),
        day_night_model_path=_resolve_project_path(
            os.getenv("SAFEWAY_DAY_NIGHT_MODEL_PATH"),
            PROJECT_ROOT / "models" / "visibility" / "day_night_classifier.joblib",
        ),
        morth_priors_path=_resolve_project_path(
            os.getenv("SAFEWAY_MORTH_PRIORS_PATH"),
            PROJECT_ROOT / "data" / "processed" / "morth" / "morth_risk_priors.json",
        ),
        max_upload_bytes=int(os.getenv("SAFEWAY_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024))),
        require_login=os.getenv("SAFEWAY_REQUIRE_LOGIN", "false").strip().lower() in {"1", "true", "yes"},
        auth_secret=os.getenv("SAFEWAY_AUTH_SECRET") or None,
        auth_token_minutes=int(os.getenv("SAFEWAY_AUTH_TOKEN_MINUTES", "480")),
        cors_origins=_split_csv(cors_raw),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached runtime settings instance."""
    return build_settings_from_env()
