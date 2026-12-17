"""SQLite store for road authority accounts (password hashes only)."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional


class UserStore:
    def __init__(self, db_path: Path | str) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self._db_path))
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def get(self, username: str) -> Optional[dict[str, str]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return dict(row) if row else None

    def create(self, username: str, password_hash: str, role: str) -> None:
        """Insert a new account. Raises ``ValueError`` if the username is taken."""
        created = datetime.now(timezone.utc).isoformat()
        try:
            with self._connect() as conn:
                conn.execute("INSERT INTO users VALUES (?, ?, ?, ?)", (username, password_hash, role, created))
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"User '{username}' already exists.") from exc

    def delete(self, username: str) -> bool:
        with self._connect() as conn:
            return conn.execute("DELETE FROM users WHERE username = ?", (username,)).rowcount > 0

    def list_usernames(self) -> list[str]:
        with self._connect() as conn:
            return [r["username"] for r in conn.execute("SELECT username FROM users ORDER BY username")]
