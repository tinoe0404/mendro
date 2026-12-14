"""SQLite sample repository for persisting and querying metric samples."""

from __future__ import annotations

import math
import sqlite3
import threading
from collections.abc import Iterable
from pathlib import Path
from types import TracebackType
from typing import Any

from pydantic import BaseModel, ConfigDict

from mendro.models.core import Sample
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
    TABLE_METRIC_SAMPLE,
    StorageError,
    migrate,
)

__all__ = ["ScoredSample", "SqliteSampleRepository", "StorageError"]


class ScoredSample(BaseModel):
    """Frozen metric sample paired with its stored detector score and level."""

    model_config = ConfigDict(frozen=True)

    sample: Sample
    anomaly_score: float | None = None
    detection_level: int | None = None


# Shared SQL statement constants
_SELECT_COLUMNS: str = (
    f"{COL_TS}, {COL_CPU_PCT}, {COL_RAM_PCT}, {COL_DISK_PCT}, "
    f"{COL_DISK_GROWTH_PCT_PER_MIN}, {COL_NET_KBPS}, "
    f"{COL_DURING_INCIDENT}, {COL_LLM_RUNNING}"
)

_INSERT_SQL: str = (
    f"INSERT INTO {TABLE_METRIC_SAMPLE} ("
    f"{COL_TS}, {COL_CPU_PCT}, {COL_RAM_PCT}, {COL_DISK_PCT}, "
    f"{COL_DISK_GROWTH_PCT_PER_MIN}, {COL_NET_KBPS}, "
    f"{COL_DURING_INCIDENT}, {COL_LLM_RUNNING}, {COL_ANOMALY_SCORE}"
    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
)

_UPDATE_DETECTION_SQL: str = (
    f"UPDATE {TABLE_METRIC_SAMPLE} SET "
    f"{COL_ANOMALY_SCORE} = ?, {COL_DETECTION_LEVEL} = ? "
    f"WHERE {COL_TS} = ?"
)

_COUNT_SQL: str = f"SELECT COUNT(*) FROM {TABLE_METRIC_SAMPLE}"

_PRUNE_SQL: str = f"DELETE FROM {TABLE_METRIC_SAMPLE} WHERE {COL_TS} < ?"

_LATEST_SQL: str = (
    f"SELECT {_SELECT_COLUMNS} FROM {TABLE_METRIC_SAMPLE} "
    f"ORDER BY {COL_TS} DESC, {COL_ID} DESC LIMIT ?"
)

_RANGE_SQL: str = (
    f"SELECT {_SELECT_COLUMNS} FROM {TABLE_METRIC_SAMPLE} "
    f"WHERE {COL_TS} >= ? AND {COL_TS} < ? "
    f"ORDER BY {COL_TS} ASC, {COL_ID} ASC"
)

_RANGE_SCORED_SQL: str = (
    f"SELECT {_SELECT_COLUMNS}, {COL_ANOMALY_SCORE}, {COL_DETECTION_LEVEL} "
    f"FROM {TABLE_METRIC_SAMPLE} "
    f"WHERE {COL_TS} >= ? AND {COL_TS} < ? "
    f"ORDER BY {COL_TS} ASC, {COL_ID} ASC"
)

_TRAINING_WINDOW_ALL_SQL: str = (
    f"SELECT {_SELECT_COLUMNS} FROM {TABLE_METRIC_SAMPLE} "
    f"WHERE {COL_TS} >= ? "
    f"ORDER BY {COL_TS} ASC, {COL_ID} ASC"
)

_TRAINING_WINDOW_CLEAN_SQL: str = (
    f"SELECT {_SELECT_COLUMNS} FROM {TABLE_METRIC_SAMPLE} "
    f"WHERE {COL_TS} >= ? AND {COL_DURING_INCIDENT} = 0 AND {COL_LLM_RUNNING} = 0 "
    f"ORDER BY {COL_TS} ASC, {COL_ID} ASC"
)


def _sample_to_row(sample: Sample) -> tuple[Any, ...]:
    """Convert a Sample instance to a database row tuple.

    Booleans are converted to 0/1 integers.
    anomaly_score is written as NULL and never read into Sample; T2 detector owns that column.
    """
    return (
        sample.timestamp,
        sample.cpu_pct,
        sample.ram_pct,
        sample.disk_pct,
        sample.disk_growth_pct_per_min,
        sample.net_kbps,
        1 if sample.during_incident else 0,
        1 if sample.llm_running else 0,
        None,  # anomaly_score written as NULL; T2 owns that
    )


def _row_to_sample(row: tuple[Any, ...]) -> Sample:
    """Convert a database row tuple to a frozen Sample instance."""
    ts, cpu, ram, disk, growth, net, incident, llm = row
    return Sample(
        timestamp=float(ts),
        cpu_pct=float(cpu),
        ram_pct=float(ram),
        disk_pct=float(disk),
        disk_growth_pct_per_min=float(growth),
        net_kbps=float(net),
        during_incident=bool(incident),
        llm_running=bool(llm),
    )


class SqliteSampleRepository:
    """Repository for persisting metric samples in an SQLite database.

    Thread-safe implementation protected by an internal re-entrant lock (RLock).
    Satisfies the SampleStore protocol structurally.
    """

    def __init__(self, db_path: str | Path, *, read_only: bool = False) -> None:
        """Initialize the repository, connecting to the database and optionally migrating.

        Args:
            db_path: Path to SQLite file or ':memory:' for transient in-memory database.
            read_only: If True, open an existing SQLite file in read-only URI mode
                without creating directories or running migrations.

        Raises:
            StorageError: If database directory cannot be created or connection fails.
        """
        self._lock: threading.RLock = threading.RLock()
        self._closed: bool = False
        path_str = str(db_path)

        try:
            if path_str == ":memory:":
                self._conn: sqlite3.Connection = sqlite3.connect(
                    ":memory:", check_same_thread=False
                )
                migrate(self._conn)
            elif read_only:
                resolved = Path(db_path).resolve()
                if not resolved.exists():
                    raise StorageError(f"Database file does not exist: '{db_path}'")
                self._conn = sqlite3.connect(
                    f"file:{resolved}?mode=ro", uri=True, check_same_thread=False
                )
            else:
                path = Path(db_path)
                try:
                    path.parent.mkdir(parents=True, exist_ok=True)
                except OSError as exc:
                    msg = f"Cannot create database directory '{path.parent}': {exc}"
                    raise StorageError(msg) from exc

                self._conn = sqlite3.connect(str(path), check_same_thread=False)
                self._conn.execute("PRAGMA journal_mode=WAL")
                self._conn.execute("PRAGMA synchronous=NORMAL")
                migrate(self._conn)
        except sqlite3.Error as exc:
            msg = f"Failed to initialize SQLite database at '{db_path}': {exc}"
            raise StorageError(msg) from exc

    def _assert_open(self) -> None:
        """Raise StorageError if repository has been closed."""
        if self._closed:
            raise StorageError("database repository is closed")

    def __enter__(self) -> SqliteSampleRepository:
        """Enter context manager."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Exit context manager, closing connection."""
        self.close()

    def close(self) -> None:
        """Close the database connection idempotently."""
        with self._lock:
            if not self._closed:
                self._closed = True
                try:
                    self._conn.close()
                except sqlite3.Error as exc:
                    raise StorageError(f"Error closing database connection: {exc}") from exc

    def add(self, sample: Sample) -> None:
        """Persist a single metric sample to the database.

        Args:
            sample: The frozen metric sample to persist.

        Raises:
            ValueError: If sample timestamp is not a finite float.
            StorageError: If repository is closed or persistence fails.
        """
        if not math.isfinite(sample.timestamp):
            raise ValueError("sample timestamp must be a finite number")

        with self._lock:
            self._assert_open()
            try:
                with self._conn:
                    self._conn.execute(_INSERT_SQL, _sample_to_row(sample))
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to add sample: {exc}") from exc

    def add_many(self, samples: Iterable[Sample]) -> int:
        """Persist multiple metric samples in a single atomic transaction.

        Args:
            samples: Iterable of frozen metric samples.

        Returns:
            int: Number of samples persisted.

        Raises:
            ValueError: If any sample timestamp is not a finite float.
            StorageError: If repository is closed or persistence fails.
        """
        # Materialize rows outside or before executing the transaction to ensure atomicity
        rows: list[tuple[Any, ...]] = []
        for s in samples:
            if not math.isfinite(s.timestamp):
                raise ValueError("sample timestamp must be a finite number")
            rows.append(_sample_to_row(s))

        if not rows:
            return 0

        with self._lock:
            self._assert_open()
            try:
                with self._conn:
                    self._conn.executemany(_INSERT_SQL, rows)
                return len(rows)
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to add multiple samples: {exc}") from exc

    def latest(self, n: int) -> list[Sample]:
        """Return the n newest samples in chronological order (oldest-first).

        Args:
            n: Maximum number of newest samples to return. Must be >= 1.

        Returns:
            list[Sample]: The samples ordered chronologically (ts ASC, id ASC).

        Raises:
            ValueError: If n < 1.
            StorageError: If repository is closed or query fails.
        """
        if n < 1:
            raise ValueError("n must be at least 1")

        with self._lock:
            self._assert_open()
            try:
                cursor = self._conn.execute(_LATEST_SQL, (n,))
                rows = cursor.fetchall()
                # Order by ts DESC in SQL to pick the newest n rows,
                # then reverse to return them in chronological order.
                rows.reverse()
                return [_row_to_sample(row) for row in rows]
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to query latest samples: {exc}") from exc

    def range(self, start: float, end: float) -> list[Sample]:
        """Return samples in the half-open interval [start, end) in chronological order.

        Args:
            start: Inclusive start timestamp. Must be finite.
            end: Exclusive end timestamp. Must be finite and >= start.

        Returns:
            list[Sample]: Samples ordered chronologically.

        Raises:
            ValueError: If timestamps are not finite or start > end.
            StorageError: If repository is closed or query fails.
        """
        if not math.isfinite(start) or not math.isfinite(end):
            raise ValueError("range start and end must be finite numbers")
        if start > end:
            raise ValueError(f"range start ({start}) must be <= end ({end})")

        with self._lock:
            self._assert_open()
            try:
                cursor = self._conn.execute(_RANGE_SQL, (start, end))
                return [_row_to_sample(row) for row in cursor.fetchall()]
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to query samples in range: {exc}") from exc

    def range_scored(self, start: float, end: float) -> list[ScoredSample]:
        """Return scored samples in [start, end) in chronological order."""
        if not math.isfinite(start) or not math.isfinite(end):
            raise ValueError("range start and end must be finite numbers")
        if start > end:
            raise ValueError(f"range start ({start}) must be <= end ({end})")

        with self._lock:
            self._assert_open()
            try:
                cursor = self._conn.execute(_RANGE_SCORED_SQL, (start, end))
                rows = cursor.fetchall()
                return [
                    ScoredSample(
                        sample=_row_to_sample(row[:8]),
                        anomaly_score=float(row[8]) if row[8] is not None else None,
                        detection_level=int(row[9]) if row[9] is not None else None,
                    )
                    for row in rows
                ]
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to query scored samples in range: {exc}") from exc

    def training_window(self, since: float, exclude_flagged: bool = True) -> list[Sample]:
        """Return samples since the given timestamp in chronological order.

        Args:
            since: Inclusive start timestamp. Must be finite.
            exclude_flagged: When True, omits samples where during_incident=1 or llm_running=1.

        Returns:
            list[Sample]: Samples ordered chronologically.

        Raises:
            ValueError: If since is not finite.
            StorageError: If repository is closed or query fails.
        """
        if not math.isfinite(since):
            raise ValueError("since timestamp must be a finite number")

        sql = _TRAINING_WINDOW_CLEAN_SQL if exclude_flagged else _TRAINING_WINDOW_ALL_SQL

        with self._lock:
            self._assert_open()
            try:
                cursor = self._conn.execute(sql, (since,))
                return [_row_to_sample(row) for row in cursor.fetchall()]
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to query training window samples: {exc}") from exc

    def count(self) -> int:
        """Return the total number of metric samples in the repository.

        Returns:
            int: Row count.

        Raises:
            StorageError: If repository is closed or query fails.
        """
        with self._lock:
            self._assert_open()
            try:
                cursor = self._conn.execute(_COUNT_SQL)
                return int(cursor.fetchone()[0])
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to count samples: {exc}") from exc

    def prune(self, older_than: float) -> int:
        """Delete samples with timestamp strictly less than older_than.

        Args:
            older_than: Timestamp cutoff. Samples with ts < older_than are deleted.

        Returns:
            int: Number of samples deleted.

        Raises:
            ValueError: If older_than is not finite.
            StorageError: If repository is closed or delete fails.
        """
        if not math.isfinite(older_than):
            raise ValueError("older_than timestamp must be a finite number")

        with self._lock:
            self._assert_open()
            try:
                with self._conn:
                    cursor = self._conn.execute(_PRUNE_SQL, (older_than,))
                    return cursor.rowcount
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to prune samples: {exc}") from exc

    def write_detection(self, timestamp: float, score: float | None, level: int) -> None:
        """Persist anomaly score and detection level for a sample by timestamp.

        Args:
            timestamp: POSIX timestamp matching the metric sample row.
            score: Continuous anomaly score, or None during cold start.
            level: Evaluated detection level (0=NORMAL, 1=LOWER, 2=UPPER).

        Raises:
            ValueError: If timestamp or score is non-finite, or level not in 0..2.
            StorageError: If repository is closed or no row matches timestamp.
        """
        if not math.isfinite(timestamp):
            raise ValueError("timestamp must be finite")
        if score is not None and not math.isfinite(score):
            raise ValueError("score must be finite or None")
        if isinstance(level, bool) or not isinstance(level, int) or level not in (0, 1, 2):
            raise ValueError(f"level must be in 0..2, got {level!r}")

        with self._lock:
            self._assert_open()
            try:
                with self._conn:
                    cur = self._conn.execute(_UPDATE_DETECTION_SQL, (score, level, timestamp))
                    if cur.rowcount == 0:
                        raise StorageError("no sample at that timestamp")
            except sqlite3.Error as exc:
                raise StorageError(
                    f"Failed to write detection for timestamp {timestamp}: {exc}"
                ) from exc
