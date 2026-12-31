"""SQLite repository for the durable notification outbox (Phase T8-5)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from mendro.storage.schema import (
    COL_OUTBOX_ATTEMPTS,
    COL_OUTBOX_CHANNEL,
    COL_OUTBOX_CREATED_AT,
    COL_OUTBOX_ERROR_KIND,
    COL_OUTBOX_ID,
    COL_OUTBOX_IDEMPOTENCY_KEY,
    COL_OUTBOX_INCIDENT_ID,
    COL_OUTBOX_LAST_ERROR,
    COL_OUTBOX_MESSAGE,
    COL_OUTBOX_NEXT_RETRY_AT,
    COL_OUTBOX_RECIPIENT,
    COL_OUTBOX_SENT_AT,
    COL_OUTBOX_STATUS,
    COL_OUTBOX_SUBJECT,
    COL_OUTBOX_UPDATED_AT,
    TABLE_NOTIFICATION_OUTBOX,
    StorageError,
    migrate,
)

OutboxChannel = Literal["email", "whatsapp"]
OutboxStatus = Literal["queued", "sent", "failed"]
ErrorKind = Literal["transient", "credential", "config", "permanent"]

_SELECT_COLS = (
    f"{COL_OUTBOX_ID}, {COL_OUTBOX_IDEMPOTENCY_KEY}, {COL_OUTBOX_INCIDENT_ID}, "
    f"{COL_OUTBOX_CHANNEL}, {COL_OUTBOX_RECIPIENT}, {COL_OUTBOX_SUBJECT}, "
    f"{COL_OUTBOX_MESSAGE}, {COL_OUTBOX_STATUS}, {COL_OUTBOX_ERROR_KIND}, "
    f"{COL_OUTBOX_ATTEMPTS}, {COL_OUTBOX_NEXT_RETRY_AT}, {COL_OUTBOX_LAST_ERROR}, "
    f"{COL_OUTBOX_CREATED_AT}, {COL_OUTBOX_UPDATED_AT}, {COL_OUTBOX_SENT_AT}"
)


@dataclass(frozen=True)
class OutboxItem:
    """Frozen row returned from notification_outbox."""

    id: int
    idempotency_key: str
    incident_id: str | None
    channel: OutboxChannel
    recipient: str
    subject: str | None
    message: str
    status: OutboxStatus
    error_kind: ErrorKind | None
    attempts: int
    next_retry_at: float | None
    last_error: str | None
    created_at: float
    updated_at: float
    sent_at: float | None


def _row_to_item(row: sqlite3.Row) -> OutboxItem:
    return OutboxItem(
        id=int(row[COL_OUTBOX_ID]),
        idempotency_key=str(row[COL_OUTBOX_IDEMPOTENCY_KEY]),
        incident_id=str(row[COL_OUTBOX_INCIDENT_ID])
        if row[COL_OUTBOX_INCIDENT_ID] is not None
        else None,
        channel=row[COL_OUTBOX_CHANNEL],
        recipient=str(row[COL_OUTBOX_RECIPIENT]),
        subject=str(row[COL_OUTBOX_SUBJECT]) if row[COL_OUTBOX_SUBJECT] is not None else None,
        message=str(row[COL_OUTBOX_MESSAGE]),
        status=row[COL_OUTBOX_STATUS],
        error_kind=row[COL_OUTBOX_ERROR_KIND],
        attempts=int(row[COL_OUTBOX_ATTEMPTS]),
        next_retry_at=float(row[COL_OUTBOX_NEXT_RETRY_AT])
        if row[COL_OUTBOX_NEXT_RETRY_AT] is not None
        else None,
        last_error=str(row[COL_OUTBOX_LAST_ERROR])
        if row[COL_OUTBOX_LAST_ERROR] is not None
        else None,
        created_at=float(row[COL_OUTBOX_CREATED_AT]),
        updated_at=float(row[COL_OUTBOX_UPDATED_AT]),
        sent_at=float(row[COL_OUTBOX_SENT_AT]) if row[COL_OUTBOX_SENT_AT] is not None else None,
    )


class SqliteOutboxRepository:
    """SQLite-backed durable outbox with idempotent enqueue and restart safety."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(self._db_path)
            self._conn.row_factory = sqlite3.Row
            migrate(self._conn)
        except sqlite3.Error as exc:
            raise StorageError(f"Failed to initialize outbox database: {exc}") from exc

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._conn.close()

    def _get_by_key(self, idempotency_key: str) -> OutboxItem | None:
        cur = self._conn.execute(
            f"SELECT {_SELECT_COLS} FROM {TABLE_NOTIFICATION_OUTBOX} "
            f"WHERE {COL_OUTBOX_IDEMPOTENCY_KEY} = ?",
            (idempotency_key,),
        )
        row = cur.fetchone()
        return _row_to_item(row) if row is not None else None

    def enqueue(
        self,
        *,
        idempotency_key: str,
        incident_id: str | None,
        channel: OutboxChannel,
        recipient: str,
        subject: str | None,
        message: str,
        now: float,
    ) -> tuple[OutboxItem, bool]:
        """Insert a queued notification if key is new; return (item, created)."""
        try:
            with self._conn:
                cur = self._conn.execute(
                    f"INSERT OR IGNORE INTO {TABLE_NOTIFICATION_OUTBOX} ("
                    f"{COL_OUTBOX_IDEMPOTENCY_KEY}, {COL_OUTBOX_INCIDENT_ID}, "
                    f"{COL_OUTBOX_CHANNEL}, {COL_OUTBOX_RECIPIENT}, {COL_OUTBOX_SUBJECT}, "
                    f"{COL_OUTBOX_MESSAGE}, {COL_OUTBOX_STATUS}, {COL_OUTBOX_ATTEMPTS}, "
                    f"{COL_OUTBOX_CREATED_AT}, {COL_OUTBOX_UPDATED_AT}"
                    f") VALUES (?, ?, ?, ?, ?, ?, 'queued', 0, ?, ?)",
                    (idempotency_key, incident_id, channel, recipient, subject, message, now, now),
                )
                created = cur.rowcount == 1
        except sqlite3.Error as exc:
            raise StorageError(f"Failed to enqueue notification: {exc}") from exc

        item = self._get_by_key(idempotency_key)
        if item is None:
            raise StorageError(f"Failed to load outbox item for key {idempotency_key!r}")
        return item, created

    def list_due(self, *, now: float) -> list[OutboxItem]:
        """Return queued items whose next_retry_at is NULL or <= now, oldest first."""
        cur = self._conn.execute(
            f"SELECT {_SELECT_COLS} FROM {TABLE_NOTIFICATION_OUTBOX} "
            f"WHERE {COL_OUTBOX_STATUS} = 'queued' "
            f"AND ({COL_OUTBOX_NEXT_RETRY_AT} IS NULL OR {COL_OUTBOX_NEXT_RETRY_AT} <= ?) "
            f"ORDER BY {COL_OUTBOX_CREATED_AT} ASC, {COL_OUTBOX_ID} ASC",
            (now,),
        )
        return [_row_to_item(row) for row in cur.fetchall()]

    def list_all(self) -> list[OutboxItem]:
        """Return all outbox rows ordered by creation time."""
        cur = self._conn.execute(
            f"SELECT {_SELECT_COLS} FROM {TABLE_NOTIFICATION_OUTBOX} "
            f"ORDER BY {COL_OUTBOX_CREATED_AT} ASC, {COL_OUTBOX_ID} ASC"
        )
        return [_row_to_item(row) for row in cur.fetchall()]

    def mark_sent(self, item_id: int, *, attempts: int, now: float) -> None:
        """Mark an item as accepted/handed off to the provider."""
        with self._conn:
            self._conn.execute(
                f"UPDATE {TABLE_NOTIFICATION_OUTBOX} "
                f"SET {COL_OUTBOX_STATUS} = 'sent', {COL_OUTBOX_ERROR_KIND} = NULL, "
                f"{COL_OUTBOX_ATTEMPTS} = ?, {COL_OUTBOX_NEXT_RETRY_AT} = NULL, "
                f"{COL_OUTBOX_LAST_ERROR} = NULL, {COL_OUTBOX_SENT_AT} = ?, "
                f"{COL_OUTBOX_UPDATED_AT} = ? "
                f"WHERE {COL_OUTBOX_ID} = ?",
                (attempts, now, now, item_id),
            )

    def mark_retry(
        self,
        item_id: int,
        *,
        error_kind: Literal["transient", "credential", "config"],
        attempts: int,
        next_retry_at: float,
        last_error: str,
        now: float,
    ) -> None:
        """Keep an item queued with updated backoff and sanitized error summary."""
        with self._conn:
            self._conn.execute(
                f"UPDATE {TABLE_NOTIFICATION_OUTBOX} "
                f"SET {COL_OUTBOX_STATUS} = 'queued', {COL_OUTBOX_ERROR_KIND} = ?, "
                f"{COL_OUTBOX_ATTEMPTS} = ?, {COL_OUTBOX_NEXT_RETRY_AT} = ?, "
                f"{COL_OUTBOX_LAST_ERROR} = ?, {COL_OUTBOX_UPDATED_AT} = ? "
                f"WHERE {COL_OUTBOX_ID} = ?",
                (error_kind, attempts, next_retry_at, last_error, now, item_id),
            )

    def mark_failed(
        self,
        item_id: int,
        *,
        attempts: int,
        last_error: str,
        now: float,
    ) -> None:
        """Mark an item permanently failed (strictly invalid recipient only)."""
        with self._conn:
            self._conn.execute(
                f"UPDATE {TABLE_NOTIFICATION_OUTBOX} "
                f"SET {COL_OUTBOX_STATUS} = 'failed', {COL_OUTBOX_ERROR_KIND} = 'permanent', "
                f"{COL_OUTBOX_ATTEMPTS} = ?, {COL_OUTBOX_NEXT_RETRY_AT} = NULL, "
                f"{COL_OUTBOX_LAST_ERROR} = ?, {COL_OUTBOX_UPDATED_AT} = ? "
                f"WHERE {COL_OUTBOX_ID} = ?",
                (attempts, last_error, now, item_id),
            )

    def clear_pauses(self) -> int:
        """Clear next_retry_at for queued credential/config rows on restart."""
        with self._conn:
            cur = self._conn.execute(
                f"UPDATE {TABLE_NOTIFICATION_OUTBOX} "
                f"SET {COL_OUTBOX_NEXT_RETRY_AT} = NULL "
                f"WHERE {COL_OUTBOX_STATUS} = 'queued' "
                f"AND {COL_OUTBOX_ERROR_KIND} IN ('credential', 'config') "
                f"AND {COL_OUTBOX_NEXT_RETRY_AT} IS NOT NULL"
            )
            return cur.rowcount

    def has_error_kind(self, error_kind: Literal["credential", "config"]) -> bool:
        """Return True if any queued item currently has the given error_kind."""
        cur = self._conn.execute(
            f"SELECT 1 FROM {TABLE_NOTIFICATION_OUTBOX} "
            f"WHERE {COL_OUTBOX_STATUS} = 'queued' AND {COL_OUTBOX_ERROR_KIND} = ? LIMIT 1",
            (error_kind,),
        )
        return cur.fetchone() is not None
