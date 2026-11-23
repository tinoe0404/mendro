"""Tests for SqliteSampleRepository."""

from __future__ import annotations

import concurrent.futures
import math
import sqlite3
from collections.abc import Generator
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import settings as h_settings
from hypothesis import strategies as st

from mendro.collector.fakes import make_sample
from mendro.collector.ports import SamplePruner, SampleStore
from mendro.detector.ports import ScoreSink, TrainingSource
from mendro.detector.types import DetectionLevel
from mendro.models.core import Sample
from mendro.storage.sample_repository import SqliteSampleRepository, StorageError
from mendro.storage.schema import LATEST_VERSION

# ---------------------------------------------------------------------------
# Protocol & Basic Round-Trip Tests
# ---------------------------------------------------------------------------


class TestProtocolAndRoundTrip:
    def test_implements_sample_store_protocol(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        assert isinstance(repo, SampleStore)
        assert isinstance(repo, SamplePruner)
        assert isinstance(repo, TrainingSource)
        assert isinstance(repo, ScoreSink)
        repo.close()

    def test_single_sample_round_trip(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        sample = make_sample(
            timestamp=1234567.8901234,
            cpu_pct=42.123456789,
            ram_pct=88.987654321,
            disk_pct=73.555555555,
            disk_growth_pct_per_min=-1.2345678,
            net_kbps=9876.54321,
            during_incident=True,
            llm_running=False,
        )
        repo.add(sample)

        samples = repo.latest(1)
        assert len(samples) == 1
        fetched = samples[0]

        assert fetched.timestamp == sample.timestamp
        assert fetched.cpu_pct == sample.cpu_pct
        assert fetched.ram_pct == sample.ram_pct
        assert fetched.disk_pct == sample.disk_pct
        assert fetched.disk_growth_pct_per_min == sample.disk_growth_pct_per_min
        assert fetched.net_kbps == sample.net_kbps
        assert fetched.during_incident is True
        assert fetched.llm_running is False
        assert fetched == sample
        repo.close()

    @h_settings(derandomize=True, deadline=None)
    @given(
        ts=st.floats(min_value=0.0, max_value=2e9, allow_nan=False, allow_infinity=False),
        cpu=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        ram=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        disk=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        growth=st.floats(
            min_value=-1000.0, max_value=1000.0, allow_nan=False, allow_infinity=False
        ),
        net=st.floats(min_value=0.0, max_value=1e8, allow_nan=False, allow_infinity=False),
        incident=st.booleans(),
        llm=st.booleans(),
    )
    def test_property_exact_round_trip(
        self,
        ts: float,
        cpu: float,
        ram: float,
        disk: float,
        growth: float,
        net: float,
        incident: bool,
        llm: bool,
    ) -> None:
        repo = SqliteSampleRepository(":memory:")
        sample = Sample(
            timestamp=ts,
            cpu_pct=cpu,
            ram_pct=ram,
            disk_pct=disk,
            disk_growth_pct_per_min=growth,
            net_kbps=net,
            during_incident=incident,
            llm_running=llm,
        )
        repo.add(sample)
        retrieved = repo.latest(1)[0]
        assert retrieved == sample
        repo.close()


# ---------------------------------------------------------------------------
# Queries, Ordering, and Range Tests
# ---------------------------------------------------------------------------


class TestQueriesAndOrdering:
    def test_latest_returns_n_chronological(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        for t in [10.0, 20.0, 30.0, 40.0, 50.0]:
            repo.add(make_sample(timestamp=t))

        latest_3 = repo.latest(3)
        assert len(latest_3) == 3
        assert [s.timestamp for s in latest_3] == [30.0, 40.0, 50.0]
        repo.close()

    def test_latest_with_fewer_rows_returns_all(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        repo.add(make_sample(timestamp=10.0))
        repo.add(make_sample(timestamp=20.0))

        result = repo.latest(10)
        assert len(result) == 2
        assert [s.timestamp for s in result] == [10.0, 20.0]
        repo.close()

    def test_range_is_half_open_chronological(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        for t in [10.0, 20.0, 30.0, 40.0, 50.0]:
            repo.add(make_sample(timestamp=t))

        # [20.0, 40.0) should include 20.0 and 30.0, exclude 40.0
        in_range = repo.range(20.0, 40.0)
        assert [s.timestamp for s in in_range] == [20.0, 30.0]
        repo.close()

    def test_equal_timestamps_preserve_insertion_order(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        s1 = make_sample(timestamp=100.0, cpu_pct=1.0)
        s2 = make_sample(timestamp=100.0, cpu_pct=2.0)
        s3 = make_sample(timestamp=100.0, cpu_pct=3.0)

        repo.add(s1)
        repo.add(s2)
        repo.add(s3)

        result = repo.latest(3)
        assert [s.cpu_pct for s in result] == [1.0, 2.0, 3.0]
        repo.close()

    def test_count(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        assert repo.count() == 0
        repo.add(make_sample(timestamp=10.0))
        assert repo.count() == 1
        repo.add(make_sample(timestamp=20.0))
        assert repo.count() == 2
        repo.close()


# ---------------------------------------------------------------------------
# Training Window Tests
# ---------------------------------------------------------------------------


class TestTrainingWindow:
    def test_training_window_filters_flags(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        # ts 10: normal
        repo.add(make_sample(timestamp=10.0, during_incident=False, llm_running=False))
        # ts 20: incident only
        repo.add(make_sample(timestamp=20.0, during_incident=True, llm_running=False))
        # ts 30: llm only
        repo.add(make_sample(timestamp=30.0, during_incident=False, llm_running=True))
        # ts 40: both
        repo.add(make_sample(timestamp=40.0, during_incident=True, llm_running=True))
        # ts 50: normal
        repo.add(make_sample(timestamp=50.0, during_incident=False, llm_running=False))

        # Default exclude_flagged=True
        cleaned = repo.training_window(since=10.0, exclude_flagged=True)
        assert [s.timestamp for s in cleaned] == [10.0, 50.0]

        # exclude_flagged=False returns all >= since
        all_samples = repo.training_window(since=10.0, exclude_flagged=False)
        assert [s.timestamp for s in all_samples] == [10.0, 20.0, 30.0, 40.0, 50.0]

        # since is inclusive
        since_20 = repo.training_window(since=20.0, exclude_flagged=False)
        assert [s.timestamp for s in since_20] == [20.0, 30.0, 40.0, 50.0]
        repo.close()


# ---------------------------------------------------------------------------
# Prune Tests
# ---------------------------------------------------------------------------


class TestPrune:
    def test_prune_older_than(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        for t in [10.0, 20.0, 30.0, 40.0]:
            repo.add(make_sample(timestamp=t))

        # prune older than 25.0 -> deletes 10.0 and 20.0
        deleted = repo.prune(older_than=25.0)
        assert deleted == 2
        assert repo.count() == 2
        assert [s.timestamp for s in repo.latest(10)] == [30.0, 40.0]

    def test_prune_boundary_retained(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        repo.add(make_sample(timestamp=100.0))

        # older_than = 100.0 does NOT delete row with ts == 100.0
        deleted = repo.prune(older_than=100.0)
        assert deleted == 0
        assert repo.count() == 1
        repo.close()


# ---------------------------------------------------------------------------
# Add Many & Atomicity Tests
# ---------------------------------------------------------------------------


class TestAddMany:
    def test_add_many_success(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        samples = [make_sample(timestamp=float(i)) for i in range(10)]
        count = repo.add_many(samples)
        assert count == 10
        assert repo.count() == 10
        repo.close()

    def test_add_many_empty_returns_zero(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        assert repo.add_many([]) == 0
        assert repo.count() == 0
        repo.close()

    def test_add_many_atomicity_on_generator_failure(self) -> None:
        repo = SqliteSampleRepository(":memory:")

        def failing_generator() -> Generator[Sample, None, None]:
            yield make_sample(timestamp=1.0)
            yield make_sample(timestamp=2.0)
            raise RuntimeError("stream failure mid-way")

        with pytest.raises(RuntimeError, match="stream failure mid-way"):
            repo.add_many(failing_generator())

        # Zero rows must be inserted (atomicity)
        assert repo.count() == 0
        repo.close()


# ---------------------------------------------------------------------------
# Persistence, WAL & Directory Creation Tests
# ---------------------------------------------------------------------------


class TestPersistenceAndWAL:
    def test_file_database_persistence_and_wal(self, tmp_path: Path) -> None:
        db_path = tmp_path / "deep" / "nested" / "dir" / "test.db"
        assert not db_path.parent.exists()

        # Opens and creates missing directories
        repo = SqliteSampleRepository(db_path)
        assert db_path.parent.exists()
        assert db_path.exists()

        # Check WAL mode
        mode = repo._conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode.lower() == "wal"

        # Add sample and close
        repo.add(make_sample(timestamp=100.0))
        repo.close()

        # Reopen same file
        repo2 = SqliteSampleRepository(db_path)
        assert repo2.count() == 1
        assert repo2.latest(1)[0].timestamp == 100.0

        # Migration version is LATEST_VERSION
        ver = repo2._conn.execute("PRAGMA user_version").fetchone()[0]
        assert ver == LATEST_VERSION
        repo2.close()


# ---------------------------------------------------------------------------
# Concurrency Tests
# ---------------------------------------------------------------------------


class TestConcurrency:
    def test_concurrent_writes_in_memory(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        self._run_threaded_writes(repo)
        assert repo.count() == 1000
        repo.close()

    def test_concurrent_writes_file_db(self, tmp_path: Path) -> None:
        repo = SqliteSampleRepository(tmp_path / "concurrent.db")
        self._run_threaded_writes(repo)
        assert repo.count() == 1000
        repo.close()

    def _run_threaded_writes(self, repo: SqliteSampleRepository) -> None:
        def worker(start_id: int) -> None:
            for i in range(250):
                repo.add(make_sample(timestamp=float(start_id + i)))

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(worker, w * 1000) for w in range(4)]
            concurrent.futures.wait(futures)
            for f in futures:
                f.result()


# ---------------------------------------------------------------------------
# Lifecycle & Context Manager Tests
# ---------------------------------------------------------------------------


class TestLifecycle:
    def test_close_is_idempotent(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        repo.close()
        repo.close()  # No error

    def test_methods_raise_storage_error_after_close(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        repo.close()

        with pytest.raises(StorageError, match="closed"):
            repo.add(make_sample())

        with pytest.raises(StorageError, match="closed"):
            repo.add_many([make_sample()])

        with pytest.raises(StorageError, match="closed"):
            repo.latest(1)

        with pytest.raises(StorageError, match="closed"):
            repo.range(1.0, 2.0)

        with pytest.raises(StorageError, match="closed"):
            repo.training_window(1.0)

        with pytest.raises(StorageError, match="closed"):
            repo.count()

        with pytest.raises(StorageError, match="closed"):
            repo.prune(10.0)

    def test_context_manager_closes(self) -> None:
        with SqliteSampleRepository(":memory:") as repo:
            repo.add(make_sample())
            assert repo.count() == 1

        with pytest.raises(StorageError, match="closed"):
            repo.count()

    def test_context_manager_closes_after_exception(self) -> None:
        repo_ref = None
        with (
            pytest.raises(ValueError, match="deliberate error"),
            SqliteSampleRepository(":memory:") as repo,
        ):
            repo_ref = repo
            raise ValueError("deliberate error")

        assert repo_ref is not None
        with pytest.raises(StorageError, match="closed"):
            repo_ref.count()


# ---------------------------------------------------------------------------
# Boundary Validation & Error Handling Tests
# ---------------------------------------------------------------------------


class TestBoundaryValidationAndErrors:
    def test_invalid_n_raises_value_error(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        with pytest.raises(ValueError, match="n must be at least 1"):
            repo.latest(0)
        with pytest.raises(ValueError, match="n must be at least 1"):
            repo.latest(-5)
        repo.close()

    def test_invalid_range_raises_value_error(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        with pytest.raises(ValueError, match="must be <= end"):
            repo.range(10.0, 5.0)

        with pytest.raises(ValueError, match="finite"):
            repo.range(math.nan, 10.0)

        with pytest.raises(ValueError, match="finite"):
            repo.range(5.0, math.inf)
        repo.close()

    def test_invalid_timestamp_in_add_raises_value_error(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        with pytest.raises(ValueError, match="finite"):
            repo.add(make_sample(timestamp=math.nan))

        with pytest.raises(ValueError, match="finite"):
            repo.training_window(since=math.nan)

        with pytest.raises(ValueError, match="finite"):
            repo.prune(older_than=math.inf)
        repo.close()

    def test_unopenable_path_raises_storage_error_with_cause(self, tmp_path: Path) -> None:
        # Create a file, then try to use it as a directory parent
        file_path = tmp_path / "existing_file"
        file_path.write_text("hello")

        impossible_path = file_path / "sub" / "db.sqlite"

        with pytest.raises(StorageError) as exc_info:
            SqliteSampleRepository(impossible_path)

        assert exc_info.value.__cause__ is not None

    def test_directory_as_database_file_raises_storage_error(self, tmp_path: Path) -> None:
        with pytest.raises(StorageError) as exc_info:
            SqliteSampleRepository(tmp_path)
        assert exc_info.value.__cause__ is not None

    def test_add_many_non_finite_timestamp_raises_value_error(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        with pytest.raises(ValueError, match="finite"):
            repo.add_many([make_sample(timestamp=1.0), make_sample(timestamp=math.nan)])
        repo.close()

    def test_sqlite_internal_errors_wrap_in_storage_error(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        # Close the connection behind the repository's back to induce sqlite3.Error
        repo._conn.close()

        with pytest.raises(StorageError, match="Failed to add sample"):
            repo.add(make_sample())

        with pytest.raises(StorageError, match="Failed to add multiple samples"):
            repo.add_many([make_sample()])

        with pytest.raises(StorageError, match="Failed to query latest samples"):
            repo.latest(1)

        with pytest.raises(StorageError, match="Failed to query samples in range"):
            repo.range(1.0, 2.0)

        with pytest.raises(StorageError, match="Failed to query training window samples"):
            repo.training_window(1.0)

        with pytest.raises(StorageError, match="Failed to count samples"):
            repo.count()

        with pytest.raises(StorageError, match="Failed to prune samples"):
            repo.prune(10.0)

    def test_close_handles_sqlite_error(self) -> None:
        repo = SqliteSampleRepository(":memory:")

        class FailingConn:
            def close(self) -> None:
                raise sqlite3.OperationalError("close failed")

        repo._conn = FailingConn()  # type: ignore[assignment]
        with pytest.raises(StorageError, match="Error closing database connection"):
            repo.close()


# ---------------------------------------------------------------------------
# Write Detection Tests
# ---------------------------------------------------------------------------


class TestWriteDetection:
    def test_write_detection_updates_matching_row(self, tmp_path: Path) -> None:
        db_file = tmp_path / "test_write.db"
        repo = SqliteSampleRepository(db_file)
        sample = make_sample(timestamp=100.0)
        repo.add(sample)

        repo.write_detection(timestamp=100.0, score=0.42, level=1)
        repo.close()

        conn = sqlite3.connect(db_file)
        row = conn.execute(
            "SELECT anomaly_score, detection_level FROM metric_sample WHERE ts = 100.0"
        ).fetchone()
        conn.close()
        assert row is not None
        assert row[0] == pytest.approx(0.42)
        assert row[1] == 1

    def test_write_detection_none_score_stored_as_null(self, tmp_path: Path) -> None:
        db_file = tmp_path / "test_null_score.db"
        repo = SqliteSampleRepository(db_file)
        sample = make_sample(timestamp=100.0)
        repo.add(sample)

        repo.write_detection(timestamp=100.0, score=None, level=0)
        repo.close()

        conn = sqlite3.connect(db_file)
        row = conn.execute(
            "SELECT anomaly_score, detection_level FROM metric_sample WHERE ts = 100.0"
        ).fetchone()
        conn.close()
        assert row is not None
        assert row[0] is None
        assert row[1] == 0

    def test_write_detection_updates_all_rows_sharing_timestamp(self, tmp_path: Path) -> None:
        db_file = tmp_path / "test_shared_ts.db"
        repo = SqliteSampleRepository(db_file)
        repo.add(make_sample(timestamp=100.0, cpu_pct=10.0))
        repo.add(make_sample(timestamp=100.0, cpu_pct=20.0))

        repo.write_detection(timestamp=100.0, score=0.88, level=2)
        repo.close()

        conn = sqlite3.connect(db_file)
        rows = conn.execute(
            "SELECT anomaly_score, detection_level FROM metric_sample WHERE ts = 100.0"
        ).fetchall()
        conn.close()
        assert len(rows) == 2
        for r in rows:
            assert r[0] == pytest.approx(0.88)
            assert r[1] == 2

    def test_write_detection_leaves_other_rows_untouched(self, tmp_path: Path) -> None:
        db_file = tmp_path / "test_untouched.db"
        repo = SqliteSampleRepository(db_file)
        repo.add(make_sample(timestamp=100.0))
        repo.add(make_sample(timestamp=200.0))

        repo.write_detection(timestamp=100.0, score=0.55, level=1)
        repo.close()

        conn = sqlite3.connect(db_file)
        row_200 = conn.execute(
            "SELECT anomaly_score, detection_level FROM metric_sample WHERE ts = 200.0"
        ).fetchone()
        conn.close()
        assert row_200 is not None
        assert row_200[0] is None
        assert row_200[1] is None

    def test_write_detection_missing_timestamp_raises_storage_error(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        repo.add(make_sample(timestamp=100.0))

        with pytest.raises(StorageError, match="no sample at that timestamp"):
            repo.write_detection(timestamp=999.0, score=0.5, level=1)
        repo.close()

    def test_write_detection_invalid_inputs_raise_value_error(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        repo.add(make_sample(timestamp=100.0))

        # NaN / inf timestamp
        with pytest.raises(ValueError, match="timestamp must be finite"):
            repo.write_detection(timestamp=float("nan"), score=0.5, level=1)
        with pytest.raises(ValueError, match="timestamp must be finite"):
            repo.write_detection(timestamp=float("inf"), score=0.5, level=1)

        # Non-finite score
        with pytest.raises(ValueError, match="score must be finite or None"):
            repo.write_detection(timestamp=100.0, score=float("nan"), level=1)
        with pytest.raises(ValueError, match="score must be finite or None"):
            repo.write_detection(timestamp=100.0, score=float("inf"), level=1)

        # Invalid level
        with pytest.raises(ValueError, match="level must be in 0..2"):
            repo.write_detection(timestamp=100.0, score=0.5, level=3)
        with pytest.raises(ValueError, match="level must be in 0..2"):
            repo.write_detection(timestamp=100.0, score=0.5, level=-1)
        with pytest.raises(ValueError, match="level must be in 0..2"):
            repo.write_detection(timestamp=100.0, score=0.5, level=True)
        with pytest.raises(ValueError, match="level must be in 0..2"):
            repo.write_detection(timestamp=100.0, score=0.5, level="bad")  # type: ignore[arg-type]

        repo.close()

    def test_write_detection_accepts_detection_level_enum(self, tmp_path: Path) -> None:
        db_file = tmp_path / "test_enum.db"
        repo = SqliteSampleRepository(db_file)
        repo.add(make_sample(timestamp=100.0))
        repo.add(make_sample(timestamp=200.0))
        repo.add(make_sample(timestamp=300.0))

        repo.write_detection(100.0, None, DetectionLevel.NORMAL)
        repo.write_detection(200.0, 0.12, DetectionLevel.LOWER)
        repo.write_detection(300.0, 0.99, DetectionLevel.UPPER)
        repo.close()

        conn = sqlite3.connect(db_file)
        levels = [
            row[0]
            for row in conn.execute(
                "SELECT detection_level FROM metric_sample ORDER BY ts ASC"
            ).fetchall()
        ]
        conn.close()
        assert levels == [0, 1, 2]

    def test_write_detection_works_after_reopening_file(self, tmp_path: Path) -> None:
        db_file = tmp_path / "test_reopen.db"
        repo1 = SqliteSampleRepository(db_file)
        repo1.add(make_sample(timestamp=100.0))
        repo1.close()

        repo2 = SqliteSampleRepository(db_file)
        repo2.write_detection(timestamp=100.0, score=0.77, level=2)
        repo2.close()

        conn = sqlite3.connect(db_file)
        row = conn.execute(
            "SELECT anomaly_score, detection_level FROM metric_sample WHERE ts = 100.0"
        ).fetchone()
        conn.close()
        assert row == (pytest.approx(0.77), 2)

    def test_write_detection_concurrent_threads(self, tmp_path: Path) -> None:
        db_file = tmp_path / "test_threads.db"
        repo = SqliteSampleRepository(db_file)
        timestamps = [float(i * 10) for i in range(1, 21)]
        for ts in timestamps:
            repo.add(make_sample(timestamp=ts))

        def worker(ts: float) -> None:
            repo.write_detection(timestamp=ts, score=ts / 100.0, level=1)

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(worker, timestamps))

        repo.close()

        conn = sqlite3.connect(db_file)
        rows = conn.execute(
            "SELECT ts, anomaly_score, detection_level FROM metric_sample ORDER BY ts ASC"
        ).fetchall()
        conn.close()
        assert len(rows) == len(timestamps)
        for ts, score, level in rows:
            assert score == pytest.approx(ts / 100.0)
            assert level == 1

    def test_write_detection_after_close_raises_storage_error(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        repo.close()
        with pytest.raises(StorageError, match="repository is closed"):
            repo.write_detection(timestamp=100.0, score=0.5, level=1)


# ---------------------------------------------------------------------------
# Injection Safety Code Review Assertion
# ---------------------------------------------------------------------------


class TestInjectionSafety:
    def test_sql_statements_use_bound_parameters(self) -> None:
        """Verify that all SQL queries in the repository use parameter binding."""
        from mendro.storage import sample_repository

        for name in dir(sample_repository):
            if name.startswith("_") and name.endswith("_SQL"):
                sql = getattr(sample_repository, name)
                if isinstance(sql, str) and any(kw in sql for kw in ("VALUES", "WHERE", "LIMIT")):
                    assert "?" in sql, f"SQL query '{name}' must use parameter placeholders"
