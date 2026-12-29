"""Database schema definitions and migrations keyed by PRAGMA user_version."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable


class StorageError(Exception):
    """Exception raised for storage and persistence errors."""


# Table and column name constants (single source of truth)
TABLE_METRIC_SAMPLE: str = "metric_sample"
COL_ID: str = "id"
COL_TS: str = "ts"
COL_CPU_PCT: str = "cpu_pct"
COL_RAM_PCT: str = "ram_pct"
COL_DISK_PCT: str = "disk_pct"
COL_DISK_GROWTH_PCT_PER_MIN: str = "disk_growth_pct_per_min"
COL_NET_KBPS: str = "net_kbps"
COL_DURING_INCIDENT: str = "during_incident"
COL_LLM_RUNNING: str = "llm_running"
COL_ANOMALY_SCORE: str = "anomaly_score"
COL_DETECTION_LEVEL: str = "detection_level"
IDX_METRIC_SAMPLE_TS: str = "idx_metric_sample_ts"

TABLE_NOTIFICATION_OUTBOX: str = "notification_outbox"
COL_OUTBOX_ID: str = "id"
COL_OUTBOX_IDEMPOTENCY_KEY: str = "idempotency_key"
COL_OUTBOX_INCIDENT_ID: str = "incident_id"
COL_OUTBOX_CHANNEL: str = "channel"
COL_OUTBOX_RECIPIENT: str = "recipient"
COL_OUTBOX_SUBJECT: str = "subject"
COL_OUTBOX_MESSAGE: str = "message"
COL_OUTBOX_STATUS: str = "status"
COL_OUTBOX_ERROR_KIND: str = "error_kind"
COL_OUTBOX_ATTEMPTS: str = "attempts"
COL_OUTBOX_NEXT_RETRY_AT: str = "next_retry_at"
COL_OUTBOX_LAST_ERROR: str = "last_error"
COL_OUTBOX_CREATED_AT: str = "created_at"
COL_OUTBOX_UPDATED_AT: str = "updated_at"
COL_OUTBOX_SENT_AT: str = "sent_at"
IDX_OUTBOX_STATUS_RETRY: str = "idx_outbox_status_retry"


def _migration_v1(conn: sqlite3.Connection) -> None:
    """Migration 1: creates the metric_sample table and its timestamp index."""
    create_table_sql = f"""
    CREATE TABLE {TABLE_METRIC_SAMPLE} (
      {COL_ID}                       INTEGER PRIMARY KEY AUTOINCREMENT,
      {COL_TS}                       REAL    NOT NULL,
      {COL_CPU_PCT}                  REAL    NOT NULL,
      {COL_RAM_PCT}                  REAL    NOT NULL,
      {COL_DISK_PCT}                 REAL    NOT NULL,
      {COL_DISK_GROWTH_PCT_PER_MIN}  REAL    NOT NULL,
      {COL_NET_KBPS}                 REAL    NOT NULL,
      {COL_DURING_INCIDENT}          INTEGER NOT NULL CHECK ({COL_DURING_INCIDENT} IN (0,1)),
      {COL_LLM_RUNNING}              INTEGER NOT NULL CHECK ({COL_LLM_RUNNING} IN (0,1)),
      {COL_ANOMALY_SCORE}            REAL
    );
    """
    create_index_sql = f"""
    CREATE INDEX {IDX_METRIC_SAMPLE_TS} ON {TABLE_METRIC_SAMPLE}({COL_TS});
    """
    conn.execute(create_table_sql)
    conn.execute(create_index_sql)


def _migration_v2(conn: sqlite3.Connection) -> None:
    """Migration 2: adds nullable detection_level column with CHECK constraint."""
    alter_table_sql = f"""
    ALTER TABLE {TABLE_METRIC_SAMPLE}
    ADD COLUMN {COL_DETECTION_LEVEL} INTEGER
    CHECK ({COL_DETECTION_LEVEL} IN (0, 1, 2));
    """
    conn.execute(alter_table_sql)


def _migration_v3(conn: sqlite3.Connection) -> None:
    """Migration 3: creates the notification_outbox table and retry index."""
    create_table_sql = f"""
    CREATE TABLE {TABLE_NOTIFICATION_OUTBOX} (
      {COL_OUTBOX_ID}               INTEGER PRIMARY KEY AUTOINCREMENT,
      {COL_OUTBOX_IDEMPOTENCY_KEY}  TEXT    NOT NULL UNIQUE,
      {COL_OUTBOX_INCIDENT_ID}      TEXT,
      {COL_OUTBOX_CHANNEL}          TEXT    NOT NULL
        CHECK ({COL_OUTBOX_CHANNEL} IN ('email', 'whatsapp')),
      {COL_OUTBOX_RECIPIENT}        TEXT    NOT NULL,
      {COL_OUTBOX_SUBJECT}          TEXT,
      {COL_OUTBOX_MESSAGE}          TEXT    NOT NULL,
      {COL_OUTBOX_STATUS}           TEXT    NOT NULL
        CHECK ({COL_OUTBOX_STATUS} IN ('queued', 'sent', 'failed')),
      {COL_OUTBOX_ERROR_KIND}       TEXT
        CHECK ({COL_OUTBOX_ERROR_KIND} IN ('transient', 'credential', 'config', 'permanent')),
      {COL_OUTBOX_ATTEMPTS}         INTEGER NOT NULL DEFAULT 0 CHECK ({COL_OUTBOX_ATTEMPTS} >= 0),
      {COL_OUTBOX_NEXT_RETRY_AT}    REAL,
      {COL_OUTBOX_LAST_ERROR}       TEXT,
      {COL_OUTBOX_CREATED_AT}       REAL    NOT NULL,
      {COL_OUTBOX_UPDATED_AT}       REAL    NOT NULL,
      {COL_OUTBOX_SENT_AT}          REAL
    );
    """
    create_index_sql = f"""
    CREATE INDEX {IDX_OUTBOX_STATUS_RETRY}
      ON {TABLE_NOTIFICATION_OUTBOX}({COL_OUTBOX_STATUS}, {COL_OUTBOX_NEXT_RETRY_AT});
    """
    conn.execute(create_table_sql)
    conn.execute(create_index_sql)


# Ordered tuple of migrations (1-indexed: index 0 is migration 1)
MIGRATIONS: tuple[Callable[[sqlite3.Connection], None], ...] = (
    _migration_v1,
    _migration_v2,
    _migration_v3,
)

# Latest supported schema version derived from migrations tuple
LATEST_VERSION: int = len(MIGRATIONS)


def migrate(conn: sqlite3.Connection) -> int:
    """Apply pending schema migrations in order and update PRAGMA user_version.

    Args:
        conn: Open SQLite database connection.

    Returns:
        int: The final schema version of the database.

    Raises:
        StorageError: If database user_version is higher than known migrations,
            or if a migration step fails.
    """
    try:
        cur = conn.execute("PRAGMA user_version")
        current_version: int = cur.fetchone()[0]
    except sqlite3.Error as exc:
        raise StorageError(f"Failed to query database user_version: {exc}") from exc

    if current_version > LATEST_VERSION:
        msg = (
            f"database is newer than this software: database version {current_version} "
            f"> software version {LATEST_VERSION}"
        )
        raise StorageError(msg)

    if current_version == LATEST_VERSION:
        return current_version

    for ver in range(current_version + 1, LATEST_VERSION + 1):
        migration_fn = MIGRATIONS[ver - 1]
        try:
            with conn:
                migration_fn(conn)
                conn.execute(f"PRAGMA user_version = {ver}")
        except sqlite3.Error as exc:
            msg = f"Failed to apply database migration to version {ver}: {exc}"
            raise StorageError(msg) from exc

    return LATEST_VERSION
