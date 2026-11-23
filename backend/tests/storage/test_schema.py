"""Tests for SQLite schema migrations and constraints."""

from __future__ import annotations

import sqlite3

import pytest

from mendro.storage.schema import (
    COL_ANOMALY_SCORE,
    COL_CPU_PCT,
    COL_DETECTION_LEVEL,
    COL_DISK_GROWTH_PCT_PER_MIN,
    COL_DISK_PCT,
    COL_DURING_INCIDENT,
    COL_ID,
    COL_LLM_RUNNING,
    COL_NET_KBPS,
    COL_RAM_PCT,
    COL_TS,
    IDX_METRIC_SAMPLE_TS,
    LATEST_VERSION,
    TABLE_METRIC_SAMPLE,
    StorageError,
    _migration_v1,
    migrate,
)


class TestSchemaMigrations:
    def test_fresh_database_migrates_to_latest_version(self) -> None:
        conn = sqlite3.connect(":memory:")
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 0

        final_ver = migrate(conn)
        assert final_ver == LATEST_VERSION
        assert conn.execute("PRAGMA user_version").fetchone()[0] == LATEST_VERSION

        # Table and index exist
        tables = [
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        ]
        assert TABLE_METRIC_SAMPLE in tables

        indices = [
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
        ]
        assert IDX_METRIC_SAMPLE_TS in indices

    def test_migrate_is_idempotent(self) -> None:
        conn = sqlite3.connect(":memory:")
        v1 = migrate(conn)
        v2 = migrate(conn)
        assert v1 == LATEST_VERSION
        assert v2 == LATEST_VERSION
        assert conn.execute("PRAGMA user_version").fetchone()[0] == LATEST_VERSION

    def test_newer_database_version_raises_storage_error(self) -> None:
        conn = sqlite3.connect(":memory:")
        conn.execute("PRAGMA user_version = 99")

        with pytest.raises(StorageError, match="database is newer than this software"):
            migrate(conn)

        # Version remains untouched
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 99

    def test_check_constraints_reject_invalid_flags(self) -> None:
        conn = sqlite3.connect(":memory:")
        migrate(conn)

        # Flag value of 2 for during_incident should violate CHECK constraint
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                f"""
                INSERT INTO {TABLE_METRIC_SAMPLE} (
                    {COL_TS}, {COL_CPU_PCT}, {COL_RAM_PCT}, {COL_DISK_PCT},
                    {COL_DISK_GROWTH_PCT_PER_MIN}, {COL_NET_KBPS},
                    {COL_DURING_INCIDENT}, {COL_LLM_RUNNING}
                ) VALUES (100.0, 10.0, 20.0, 30.0, 0.0, 100.0, 2, 0)
                """
            )

        # Flag value of 2 for llm_running should violate CHECK constraint
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                f"""
                INSERT INTO {TABLE_METRIC_SAMPLE} (
                    {COL_TS}, {COL_CPU_PCT}, {COL_RAM_PCT}, {COL_DISK_PCT},
                    {COL_DISK_GROWTH_PCT_PER_MIN}, {COL_NET_KBPS},
                    {COL_DURING_INCIDENT}, {COL_LLM_RUNNING}
                ) VALUES (100.0, 10.0, 20.0, 30.0, 0.0, 100.0, 0, 2)
                """
            )

    def test_anomaly_score_is_nullable(self) -> None:
        conn = sqlite3.connect(":memory:")
        migrate(conn)

        # anomaly_score can be NULL
        conn.execute(
            f"""
            INSERT INTO {TABLE_METRIC_SAMPLE} (
                {COL_TS}, {COL_CPU_PCT}, {COL_RAM_PCT}, {COL_DISK_PCT},
                {COL_DISK_GROWTH_PCT_PER_MIN}, {COL_NET_KBPS},
                {COL_DURING_INCIDENT}, {COL_LLM_RUNNING}, {COL_ANOMALY_SCORE}
            ) VALUES (100.0, 10.0, 20.0, 30.0, 0.0, 100.0, 0, 0, NULL)
            """
        )
        row = conn.execute(f"SELECT {COL_ANOMALY_SCORE} FROM {TABLE_METRIC_SAMPLE}").fetchone()
        assert row[0] is None

    def test_schema_column_constants(self) -> None:
        conn = sqlite3.connect(":memory:")
        migrate(conn)

        cursor = conn.execute(f"PRAGMA table_info({TABLE_METRIC_SAMPLE})")
        columns = {row[1] for row in cursor.fetchall()}

        expected_columns = {
            COL_ID,
            COL_TS,
            COL_CPU_PCT,
            COL_RAM_PCT,
            COL_DISK_PCT,
            COL_DISK_GROWTH_PCT_PER_MIN,
            COL_NET_KBPS,
            COL_DURING_INCIDENT,
            COL_LLM_RUNNING,
            COL_ANOMALY_SCORE,
            COL_DETECTION_LEVEL,
        }
        assert columns == expected_columns

    def test_v1_database_migrates_to_latest_and_preserves_rows(self) -> None:
        conn = sqlite3.connect(":memory:")
        _migration_v1(conn)
        conn.execute("PRAGMA user_version = 1")

        # Insert a sample row under schema v1
        conn.execute(
            f"""
            INSERT INTO {TABLE_METRIC_SAMPLE} (
                {COL_TS}, {COL_CPU_PCT}, {COL_RAM_PCT}, {COL_DISK_PCT},
                {COL_DISK_GROWTH_PCT_PER_MIN}, {COL_NET_KBPS},
                {COL_DURING_INCIDENT}, {COL_LLM_RUNNING}, {COL_ANOMALY_SCORE}
            ) VALUES (1000.0, 15.0, 45.0, 60.0, 0.1, 250.0, 0, 0, 0.05)
            """
        )
        conn.commit()

        # Run migrate
        final_ver = migrate(conn)
        assert final_ver == LATEST_VERSION
        assert conn.execute("PRAGMA user_version").fetchone()[0] == LATEST_VERSION

        # Existing row preserved and new column is NULL
        row = conn.execute(
            f"SELECT {COL_TS}, {COL_CPU_PCT}, {COL_ANOMALY_SCORE}, {COL_DETECTION_LEVEL} "
            f"FROM {TABLE_METRIC_SAMPLE}"
        ).fetchone()
        assert row[0] == 1000.0
        assert row[1] == 15.0
        assert row[2] == 0.05
        assert row[3] is None

    def test_check_constraints_reject_invalid_detection_level(self) -> None:
        conn = sqlite3.connect(":memory:")
        migrate(conn)

        # detection_level of 3 violates CHECK (IN (0, 1, 2))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                f"""
                INSERT INTO {TABLE_METRIC_SAMPLE} (
                    {COL_TS}, {COL_CPU_PCT}, {COL_RAM_PCT}, {COL_DISK_PCT},
                    {COL_DISK_GROWTH_PCT_PER_MIN}, {COL_NET_KBPS},
                    {COL_DURING_INCIDENT}, {COL_LLM_RUNNING}, {COL_DETECTION_LEVEL}
                ) VALUES (100.0, 10.0, 20.0, 30.0, 0.0, 100.0, 0, 0, 3)
                """
            )

        # detection_level of -1 violates CHECK
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                f"""
                INSERT INTO {TABLE_METRIC_SAMPLE} (
                    {COL_TS}, {COL_CPU_PCT}, {COL_RAM_PCT}, {COL_DISK_PCT},
                    {COL_DISK_GROWTH_PCT_PER_MIN}, {COL_NET_KBPS},
                    {COL_DURING_INCIDENT}, {COL_LLM_RUNNING}, {COL_DETECTION_LEVEL}
                ) VALUES (100.0, 10.0, 20.0, 30.0, 0.0, 100.0, 0, 0, -1)
                """
            )

        # detection_levels 0, 1, 2 are valid
        for idx, lvl in enumerate((0, 1, 2)):
            conn.execute(
                f"""
                INSERT INTO {TABLE_METRIC_SAMPLE} (
                    {COL_TS}, {COL_CPU_PCT}, {COL_RAM_PCT}, {COL_DISK_PCT},
                    {COL_DISK_GROWTH_PCT_PER_MIN}, {COL_NET_KBPS},
                    {COL_DURING_INCIDENT}, {COL_LLM_RUNNING}, {COL_DETECTION_LEVEL}
                ) VALUES ({100.0 + idx}, 10.0, 20.0, 30.0, 0.0, 100.0, 0, 0, {lvl})
                """
            )
        count = conn.execute(f"SELECT COUNT(*) FROM {TABLE_METRIC_SAMPLE}").fetchone()[0]
        assert count == 3

    def test_migrate_handles_query_user_version_failure(self) -> None:
        conn = sqlite3.connect(":memory:")
        conn.close()
        with pytest.raises(StorageError, match="Failed to query database user_version"):
            migrate(conn)

    def test_migrate_handles_migration_step_failure(self, monkeypatch: pytest.MonkeyPatch) -> None:
        conn = sqlite3.connect(":memory:")

        from mendro.storage import schema

        def failing_migration(c: sqlite3.Connection) -> None:
            raise sqlite3.OperationalError("table creation failure")

        monkeypatch.setattr(schema, "MIGRATIONS", (failing_migration,))
        with pytest.raises(StorageError, match="Failed to apply database migration"):
            migrate(conn)
