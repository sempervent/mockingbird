"""SQLite persistence with schema versioning for household state."""

from __future__ import annotations

import json
import sqlite3
import threading
import weakref
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from mockingbird.capabilities.models import ActionReceipt
from mockingbird.errors import MockingbirdError

SCHEMA_VERSION = 1

MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version INTEGER PRIMARY KEY,
        applied_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS shopping_lists (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS shopping_items (
        id TEXT PRIMARY KEY,
        list_id TEXT NOT NULL,
        name TEXT NOT NULL,
        quantity REAL,
        unit TEXT,
        category TEXT,
        store TEXT,
        completed INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS chores (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        kind TEXT NOT NULL,
        due_at TEXT,
        recurrence TEXT,
        assignee TEXT,
        completed INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS chore_history (
        id TEXT PRIMARY KEY,
        chore_id TEXT NOT NULL,
        completed_at TEXT NOT NULL,
        assignee TEXT
    );
    CREATE TABLE IF NOT EXISTS reminders (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        due_at TEXT NOT NULL,
        timezone TEXT NOT NULL,
        recurrence TEXT,
        priority TEXT NOT NULL,
        snoozed_until TEXT,
        acknowledged INTEGER NOT NULL DEFAULT 0,
        notify INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS notifications (
        event_id TEXT PRIMARY KEY,
        source TEXT NOT NULL,
        type TEXT NOT NULL,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        priority TEXT NOT NULL,
        category TEXT,
        created_at TEXT NOT NULL,
        expires_at TEXT,
        acknowledged INTEGER NOT NULL DEFAULT 0,
        dedupe_key TEXT
    );
    CREATE TABLE IF NOT EXISTS action_receipts (
        action_id TEXT PRIMARY KEY,
        capability TEXT NOT NULL,
        integration TEXT NOT NULL,
        parameters TEXT NOT NULL,
        outcome TEXT NOT NULL,
        confirmation_status TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS display_preferences (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS cache_metadata (
        cache_key TEXT PRIMARY KEY,
        payload TEXT NOT NULL,
        freshness TEXT NOT NULL,
        fetched_at TEXT NOT NULL,
        expires_at TEXT,
        provider TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS calendar_events (
        id TEXT PRIMARY KEY,
        calendar_id TEXT NOT NULL,
        title TEXT NOT NULL,
        start_at TEXT NOT NULL,
        end_at TEXT NOT NULL,
        all_day INTEGER NOT NULL DEFAULT 0,
        timezone TEXT NOT NULL,
        recurrence TEXT,
        location TEXT,
        description TEXT,
        privacy TEXT NOT NULL DEFAULT 'household'
    );
    CREATE TABLE IF NOT EXISTS calendars (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        privacy TEXT NOT NULL DEFAULT 'household'
    );
    CREATE TABLE IF NOT EXISTS integration_config_refs (
        integration_id TEXT PRIMARY KEY,
        secret_file TEXT,
        enabled INTEGER NOT NULL DEFAULT 0
    );
    """
}


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


class HouseholdStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._closed = False
        self._finalizer = weakref.finalize(self, self._close_connection, self._conn)
        self.migrate()

    @staticmethod
    def _close_connection(conn: sqlite3.Connection) -> None:
        try:
            conn.close()
        except sqlite3.Error:
            return

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._finalizer()

    def migrate(self) -> int:
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            row = self._conn.execute(
                "SELECT MAX(version) AS version FROM schema_migrations"
            ).fetchone()
            current = int(row["version"] or 0)
            for version in range(current + 1, SCHEMA_VERSION + 1):
                self._conn.executescript(MIGRATIONS[version])
                self._conn.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                    (version, utc_now()),
                )
            self._conn.commit()
            return SCHEMA_VERSION

    def schema_version(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT MAX(version) AS version FROM schema_migrations"
            ).fetchone()
            return int(row["version"] or 0)

    def record_receipt(self, receipt: ActionReceipt) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO action_receipts(
                    action_id, capability, integration, parameters,
                    outcome, confirmation_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt.action_id,
                    receipt.capability,
                    receipt.integration,
                    json.dumps(receipt.parameters),
                    receipt.outcome,
                    receipt.confirmation_status,
                    receipt.created_at,
                ),
            )
            self._conn.commit()

    def list_receipts(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM action_receipts ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "action_id": row["action_id"],
                "capability": row["capability"],
                "integration": row["integration"],
                "parameters": json.loads(row["parameters"]),
                "outcome": row["outcome"],
                "confirmation_status": row["confirmation_status"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def put_cache(
        self,
        key: str,
        payload: dict[str, Any],
        *,
        freshness: str,
        provider: str,
        ttl_seconds: float,
    ) -> None:
        now = datetime.now(UTC)
        expires = now + timedelta(seconds=ttl_seconds)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO cache_metadata(cache_key,
                    payload,
                    freshness,
                    fetched_at,
                    expires_at,
                    provider)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload=excluded.payload,
                    freshness=excluded.freshness,
                    fetched_at=excluded.fetched_at,
                    expires_at=excluded.expires_at,
                    provider=excluded.provider
                """,
                (
                    key,
                    json.dumps(payload),
                    freshness,
                    now.isoformat(),
                    expires.isoformat(),
                    provider,
                ),
            )
            self._conn.commit()

    def get_cache(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM cache_metadata WHERE cache_key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return None
        expires_at = row["expires_at"]
        stale = False
        if expires_at:
            stale = datetime.fromisoformat(expires_at) <= datetime.now(UTC)
        return {
            "payload": json.loads(row["payload"]),
            "freshness": "stale" if stale else row["freshness"],
            "fetched_at": row["fetched_at"],
            "expires_at": expires_at,
            "provider": row["provider"],
            "stale": stale,
        }

    def set_preference(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO display_preferences(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
                """,
                (key, value),
            )
            self._conn.commit()

    def get_preference(self, key: str, default: str | None = None) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM display_preferences WHERE key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return default
        return str(row["value"])

    def preferences(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM display_preferences").fetchall()
        return {str(row["key"]): str(row["value"]) for row in rows}

    def database_size_bytes(self) -> int:
        if not self.path.exists():
            return 0
        return self.path.stat().st_size

    def apply_retention(self, *, receipt_days: int = 90, notification_days: int = 30) -> None:
        receipt_cutoff = (datetime.now(UTC) - timedelta(days=receipt_days)).isoformat()
        notification_cutoff = (datetime.now(UTC) - timedelta(days=notification_days)).isoformat()
        with self._lock:
            self._conn.execute(
                "DELETE FROM action_receipts WHERE created_at < ?", (receipt_cutoff,)
            )
            self._conn.execute(
                "DELETE FROM notifications WHERE created_at < ? AND acknowledged = 1",
                (notification_cutoff,),
            )
            self._conn.commit()

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        with self._lock:
            cursor = self._conn.execute(sql, params)
            self._conn.commit()
            return cursor

    def query(self, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._conn.execute(sql, params).fetchall())

    def query_one(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(sql, params).fetchone()


def new_id() -> str:
    return uuid4().hex[:12]


def require_text(value: str, field: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise MockingbirdError(f"{field} is required")
    return cleaned
