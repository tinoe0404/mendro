"""Tests for SQLite migration v3 and notification outbox repository (Phase T8-5)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from mendro.storage.outbox_repository import OutboxItem, SqliteOutboxRepository
from mendro.storage.schema import LATEST_VERSION, migrate


def test_migration_v2_to_v3_preserves_metric_samples(tmp_path: Path) -> None:
    db_path = tmp_path / "mendro.db"
    conn = sqlite3.connect(db_path)
    # Create v2 schema manually to simulate an upgrade
    conn.execute(
        """
        CREATE TABLE metric_sample (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          ts REAL NOT NULL,
          cpu_pct REAL NOT NULL,
          ram_pct REAL NOT NULL,
          disk_pct REAL NOT NULL,
          disk_growth_pct_per_min REAL NOT NULL,
          net_kbps REAL NOT NULL,
          during_incident INTEGER NOT NULL CHECK (during_incident IN (0,1)),
          llm_running INTEGER NOT NULL CHECK (llm_running IN (0,1)),
          anomaly_score REAL,
          detection_level INTEGER CHECK (detection_level IN (0, 1, 2))
        )
        """
    )
    conn.execute(
        "INSERT INTO metric_sample (ts, cpu_pct, ram_pct, disk_pct, disk_growth_pct_per_min, "
        "net_kbps, during_incident, llm_running, detection_level) "
        "VALUES (1700000000.0, 20.0, 40.0, 50.0, 0.0, 5.0, 0, 0, 0)"
    )
    conn.execute("PRAGMA user_version = 2")
    conn.commit()

    version = migrate(conn)
    assert version == 3
    assert LATEST_VERSION == 3
    count = conn.execute("SELECT COUNT(*) FROM metric_sample").fetchone()[0]
    assert count == 1
    outbox_exists = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='notification_outbox'"
    ).fetchone()
    assert outbox_exists is not None
    conn.close()


def test_enqueue_is_idempotent_by_key(tmp_path: Path) -> None:
    repo = SqliteOutboxRepository(tmp_path / "mendro.db")
    try:
        first, created1 = repo.enqueue(
            idempotency_key="INC-0001:email:blocked",
            incident_id="INC-0001",
            channel="email",
            recipient="owner@example.com",
            subject="Mendro alert",
            message="Blocked for safety.",
            now=100.0,
        )
        second, created2 = repo.enqueue(
            idempotency_key="INC-0001:email:blocked",
            incident_id="INC-0001",
            channel="email",
            recipient="owner@example.com",
            subject="Mendro alert",
            message="Different text ignored.",
            now=110.0,
        )
        assert created1 is True
        assert created2 is False
        assert first.id == second.id
        assert second.message == "Blocked for safety."
        assert len(repo.list_all()) == 1
    finally:
        repo.close()


def test_restart_safety_preserves_queued_rows_and_clears_pauses(tmp_path: Path) -> None:
    db_path = tmp_path / "mendro.db"
    repo1 = SqliteOutboxRepository(db_path)
    item, _ = repo1.enqueue(
        idempotency_key="INC-0002:whatsapp:fixed",
        incident_id="INC-0002",
        channel="whatsapp",
        recipient="+263771234567",
        subject=None,
        message="Fixed.",
        now=100.0,
    )
    repo1.mark_retry(
        item.id,
        error_kind="credential",
        attempts=2,
        next_retry_at=3700.0,
        last_error="Authentication failed; check channel credentials",
        now=105.0,
    )
    repo1.close()

    repo2 = SqliteOutboxRepository(db_path)
    try:
        due_before = repo2.list_due(now=200.0)
        assert due_before == []
        cleared = repo2.clear_pauses()
        assert cleared == 1
        due_after = repo2.list_due(now=200.0)
        assert len(due_after) == 1
        reloaded: OutboxItem = due_after[0]
        assert reloaded.status == "queued"
        assert reloaded.error_kind == "credential"
        assert reloaded.attempts == 2
        assert reloaded.next_retry_at is None
    finally:
        repo2.close()


def test_mark_sent_and_mark_failed_are_terminal(tmp_path: Path) -> None:
    repo = SqliteOutboxRepository(tmp_path / "mendro.db")
    try:
        item1, _ = repo.enqueue(
            idempotency_key="k1",
            incident_id="INC-1",
            channel="email",
            recipient="a@example.com",
            subject="s",
            message="m",
            now=10.0,
        )
        item2, _ = repo.enqueue(
            idempotency_key="k2",
            incident_id="INC-2",
            channel="email",
            recipient="bad",
            subject="s",
            message="m",
            now=11.0,
        )
        repo.mark_sent(item1.id, attempts=1, now=15.0)
        repo.mark_failed(item2.id, attempts=1, last_error="Invalid recipient", now=16.0)
        assert repo.list_due(now=99999.0) == []
        items = {it.idempotency_key: it for it in repo.list_all()}
        assert items["k1"].status == "sent"
        assert items["k1"].sent_at == 15.0
        assert items["k1"].error_kind is None
        assert items["k2"].status == "failed"
        assert items["k2"].error_kind == "permanent"
        assert items["k2"].next_retry_at is None
    finally:
        repo.close()


def test_credential_and_config_error_detection(tmp_path: Path) -> None:
    repo = SqliteOutboxRepository(tmp_path / "mendro.db")
    try:
        item, _ = repo.enqueue(
            idempotency_key="k-cfg",
            incident_id="INC-3",
            channel="whatsapp",
            recipient="+263771234567",
            subject=None,
            message="m",
            now=10.0,
        )
        assert repo.has_error_kind("config") is False
        repo.mark_retry(
            item.id,
            error_kind="config",
            attempts=1,
            next_retry_at=3610.0,
            last_error="Template or phone number ID error",
            now=10.0,
        )
        assert repo.has_error_kind("config") is True
        assert repo.has_error_kind("credential") is False
    finally:
        repo.close()
