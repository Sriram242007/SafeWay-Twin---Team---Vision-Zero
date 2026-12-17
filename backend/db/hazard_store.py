"""Persistent hazard report storage (SQLite prototype, Postgres-compatible schema)."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class HazardReportStore:
    """Lightweight SQLite store for community/driver hazard reports."""

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS hazard_reports (
                    report_id TEXT PRIMARY KEY,
                    er_id INTEGER,
                    hazard_type TEXT NOT NULL,
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    description TEXT,
                    source TEXT NOT NULL,
                    reported_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_hazard_er_id ON hazard_reports (er_id)")
            conn.commit()

    def create_report(
        self,
        *,
        hazard_type: str,
        lat: float,
        lon: float,
        er_id: int | None = None,
        description: str | None = None,
        source: str = "driver_app",
        reported_at: str | None = None,
    ) -> dict[str, Any]:
        report_id = f"haz-{uuid.uuid4().hex[:12]}"
        created_at = _utc_now_iso()
        resolved_reported_at = reported_at or created_at
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO hazard_reports (
                    report_id, er_id, hazard_type, lat, lon, description, source, reported_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    er_id,
                    hazard_type,
                    float(lat),
                    float(lon),
                    description,
                    source,
                    resolved_reported_at,
                    created_at,
                ),
            )
            conn.commit()
        return {
            "report_id": report_id,
            "er_id": er_id,
            "hazard_type": hazard_type,
            "lat": float(lat),
            "lon": float(lon),
            "description": description,
            "source": source,
            "reported_at": resolved_reported_at,
            "created_at": created_at,
            "status": "recorded",
        }

    def list_reports(self, *, er_id: int | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if er_id is not None:
                rows = conn.execute(
                    "SELECT * FROM hazard_reports WHERE er_id = ? ORDER BY created_at DESC LIMIT ?",
                    (int(er_id), int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM hazard_reports ORDER BY created_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        return [dict(r) for r in rows]

    def count_for_segment(self, er_id: int) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM hazard_reports WHERE er_id = ?",
                (int(er_id),),
            ).fetchone()
        return int(row["cnt"]) if row is not None else 0
