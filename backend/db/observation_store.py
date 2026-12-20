"""SQLite store for what the platform has actually observed: speed readings, photo checks and road works.

Nothing here is seeded or estimated. Speed readings keep no coordinates and no device details, and a
photo check keeps the readings taken from a photo, never the photo itself.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

_SCHEMA = """
CREATE TABLE IF NOT EXISTS speed_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    er_id INTEGER NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('gps', 'simulated')),
    observed_speed_kmph REAL NOT NULL,
    advisory_speed_kmph REAL NOT NULL,
    adjusted_advisory_kmph REAL NOT NULL,
    weather_condition TEXT NOT NULL,
    compatibility_status TEXT NOT NULL,
    observed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_speed_obs_road ON speed_observations (er_id, source);

CREATE TABLE IF NOT EXISTS photo_checks (
    check_id TEXT PRIMARY KEY,
    image_sha256 TEXT NOT NULL,
    er_key INTEGER NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('driver', 'authority')),
    day_night TEXT,
    day_night_confidence REAL,
    weather_class TEXT,
    weather_confidence REAL,
    low_visibility_index REAL,
    visibility_tier TEXT,
    screening_status TEXT,
    pothole_count INTEGER,
    road_user_count INTEGER,
    checked_at TEXT NOT NULL,
    UNIQUE (image_sha256, er_key)
);

CREATE TABLE IF NOT EXISTS improvements (
    improvement_id TEXT PRIMARY KEY,
    er_id INTEGER NOT NULL,
    category TEXT NOT NULL,
    note TEXT,
    planned_cost_inr REAL,
    status TEXT NOT NULL CHECK (status IN ('planned', 'in_progress', 'completed', 'verified')),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    verified_by TEXT,
    verified_at TEXT,
    outcome TEXT CHECK (outcome IN ('worked', 'partly_worked', 'not_worked')),
    verification_note TEXT
);
CREATE INDEX IF NOT EXISTS idx_improvements_road ON improvements (er_id);

CREATE TABLE IF NOT EXISTS improvement_evidence (
    evidence_id TEXT PRIMARY KEY,
    improvement_id TEXT NOT NULL REFERENCES improvements (improvement_id) ON DELETE CASCADE,
    stage TEXT NOT NULL CHECK (stage IN ('before', 'after')),
    readings TEXT NOT NULL,
    added_by TEXT NOT NULL,
    added_at TEXT NOT NULL
);
"""

_PHOTO_FIELDS = (
    "day_night",
    "day_night_confidence",
    "weather_class",
    "weather_confidence",
    "low_visibility_index",
    "visibility_tier",
    "screening_status",
    "pothole_count",
    "road_user_count",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class ObservationStore:
    """Readings from drivers and officials, and the road works that follow from them."""

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self._db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # ------------------------------------------------------------------ speed

    def add_speed(
        self,
        *,
        er_id: int,
        source: str,
        observed_speed_kmph: float,
        advisory_speed_kmph: float,
        adjusted_advisory_kmph: float,
        weather_condition: str,
        compatibility_status: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO speed_observations (
                    er_id, source, observed_speed_kmph, advisory_speed_kmph, adjusted_advisory_kmph,
                    weather_condition, compatibility_status, observed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(er_id),
                    source,
                    float(observed_speed_kmph),
                    float(advisory_speed_kmph),
                    float(adjusted_advisory_kmph),
                    weather_condition,
                    compatibility_status,
                    utc_now_iso(),
                ),
            )

    def speed_counts(self) -> dict[str, int]:
        """Readings held per source, always with both keys present."""
        with self._connect() as conn:
            rows = conn.execute("SELECT source, COUNT(*) AS n FROM speed_observations GROUP BY source").fetchall()
        return {"gps": 0, "simulated": 0, **{r["source"]: int(r["n"]) for r in rows}}

    def speed_rows(self, *, source: str, er_id: Optional[int] = None, limit: int = 50000) -> list[dict[str, Any]]:
        """Newest readings first."""
        clause, params = "WHERE source = ?", [source]
        if er_id is not None:
            clause += " AND er_id = ?"
            params.append(int(er_id))
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM speed_observations {clause} ORDER BY id DESC LIMIT ?",  # noqa: S608 - fixed clauses
                (*params, int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ photos

    def record_photo(self, *, image_sha256: str, er_id: Optional[int], source: str, readings: dict[str, Any]) -> None:
        """Save one photo's readings. The same photo on the same road is one check, however often it is run."""
        values = [readings.get(f) for f in _PHOTO_FIELDS]
        updates = ", ".join(f"{f} = COALESCE(excluded.{f}, {f})" for f in _PHOTO_FIELDS)
        with self._connect() as conn:
            conn.execute(
                f"""
                INSERT INTO photo_checks (check_id, image_sha256, er_key, source, {", ".join(_PHOTO_FIELDS)}, checked_at)
                VALUES (?, ?, ?, ?, {", ".join("?" for _ in _PHOTO_FIELDS)}, ?)
                ON CONFLICT (image_sha256, er_key) DO UPDATE SET {updates}, checked_at = excluded.checked_at
                """,
                (f"photo-{uuid.uuid4().hex[:12]}", image_sha256, int(er_id or 0), source, *values, utc_now_iso()),
            )

    def photo_rows(self, *, er_id: Optional[int] = None, limit: int = 20000) -> list[dict[str, Any]]:
        clause, params = ("WHERE er_key = ?", (int(er_id),)) if er_id is not None else ("", ())
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM photo_checks {clause} ORDER BY checked_at DESC LIMIT ?",  # noqa: S608 - fixed clauses
                (*params, int(limit)),
            ).fetchall()
        return [{**dict(r), "er_id": r["er_key"] or None} for r in rows]

    # ------------------------------------------------------------------ improvements

    def create_improvement(
        self,
        *,
        er_id: int,
        category: str,
        note: Optional[str],
        planned_cost_inr: Optional[float],
        created_by: str,
    ) -> str:
        improvement_id = f"fix-{uuid.uuid4().hex[:12]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO improvements (
                    improvement_id, er_id, category, note, planned_cost_inr, status, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, 'planned', ?, ?)
                """,
                (improvement_id, int(er_id), category, note, planned_cost_inr, created_by, utc_now_iso()),
            )
        return improvement_id

    def get_improvement(self, improvement_id: str) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM improvements WHERE improvement_id = ?", (improvement_id,)).fetchone()
        return dict(row) if row else None

    def list_improvements(self, *, er_id: Optional[int] = None, limit: int = 200) -> list[dict[str, Any]]:
        clause, params = ("WHERE er_id = ?", (int(er_id),)) if er_id is not None else ("", ())
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM improvements {clause} ORDER BY created_at DESC LIMIT ?",  # noqa: S608 - fixed clauses
                (*params, int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]

    def set_improvement_status(self, improvement_id: str, status: str) -> None:
        completed_at = utc_now_iso() if status == "completed" else None
        with self._connect() as conn:
            conn.execute(
                "UPDATE improvements SET status = ?, completed_at = ? WHERE improvement_id = ?",
                (status, completed_at, improvement_id),
            )

    def verify_improvement(self, improvement_id: str, *, outcome: str, note: str, verified_by: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE improvements
                SET status = 'verified', outcome = ?, verification_note = ?, verified_by = ?, verified_at = ?
                WHERE improvement_id = ?
                """,
                (outcome, note, verified_by, utc_now_iso(), improvement_id),
            )

    def delete_improvement(self, improvement_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM improvements WHERE improvement_id = ?", (improvement_id,))

    def add_evidence(self, improvement_id: str, *, stage: str, readings: dict[str, Any], added_by: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO improvement_evidence VALUES (?, ?, ?, ?, ?, ?)",
                (f"ev-{uuid.uuid4().hex[:12]}", improvement_id, stage, json.dumps(readings), added_by, utc_now_iso()),
            )

    def evidence_for(self, improvement_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM improvement_evidence WHERE improvement_id = ? ORDER BY added_at, evidence_id",
                (improvement_id,),
            ).fetchall()
        return [{**dict(r), "readings": json.loads(r["readings"])} for r in rows]
