"""Tests for StepGuard: exception boundary, failure counting, and threshold logging."""

from __future__ import annotations

import logging
import threading

import pytest

from mendro.support.guard import (
    CONSECUTIVE_FAILURE_WARNING,
    MISFIRE_GRACE_FRACTION,
    StepGuard,
)


class TestStepGuard:
    """Tests for StepGuard exception boundary, counters, and logging."""

    def test_constants(self) -> None:
        assert CONSECUTIVE_FAILURE_WARNING == 3
        assert MISFIRE_GRACE_FRACTION == 0.5

    def test_run_success_returns_result(self) -> None:
        guard = StepGuard("test_step")
        ok, result = guard.run(lambda: 42)
        assert ok is True
        assert result == 42
        assert guard.failures == 0
        assert guard.consecutive_failures == 0

    def test_run_failure_catches_exception_and_counts(self) -> None:
        guard = StepGuard("test_step")

        def _fail() -> int:
            raise ValueError("bad value")

        ok, result = guard.run(_fail)
        assert ok is False
        assert result is None
        assert guard.failures == 1
        assert guard.consecutive_failures == 1

    def test_consecutive_reset_on_success(self) -> None:
        guard = StepGuard("test_step")

        def _fail() -> int:
            raise RuntimeError("flaky")

        guard.run(_fail)
        guard.run(_fail)
        assert guard.failures == 2
        assert guard.consecutive_failures == 2

        ok, result = guard.run(lambda: "recovered")
        assert ok is True
        assert result == "recovered"
        assert guard.failures == 2
        assert guard.consecutive_failures == 0

        # Next failure starts consecutive count from 1 again
        guard.run(_fail)
        assert guard.failures == 3
        assert guard.consecutive_failures == 1

    def test_warning_logged_at_threshold_with_exc_type_and_msg(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        logger = logging.getLogger("test.guard")
        guard = StepGuard("flaky_step", logger=logger, consecutive_warning=3)

        def _fail() -> None:
            raise ValueError("disk disconnected")

        with caplog.at_level(logging.WARNING, logger="test.guard"):
            guard.run(_fail)  # 1
            guard.run(_fail)  # 2
            assert len(caplog.records) == 0

            guard.run(_fail)  # 3 -> WARNING
            assert len(caplog.records) == 1
            record = caplog.records[0]
            assert record.levelno == logging.WARNING
            assert "flaky_step" in record.message.lower()
            assert "3" in record.message
            assert "ValueError" in record.message
            assert "disk disconnected" in record.message
            assert record.exc_info is None  # No stack trace

    def test_warning_not_repeated_on_subsequent_failures(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        logger = logging.getLogger("test.guard")
        guard = StepGuard("repeater", logger=logger, consecutive_warning=3)

        def _fail() -> None:
            raise RuntimeError("still down")

        with caplog.at_level(logging.WARNING, logger="test.guard"):
            guard.run(_fail)
            guard.run(_fail)
            guard.run(_fail)  # 3 -> logs WARNING
            assert len(caplog.records) == 1

            caplog.clear()
            guard.run(_fail)  # 4 -> no log
            guard.run(_fail)  # 5 -> no log
            assert len(caplog.records) == 0

    def test_recovery_logged_info_once(self, caplog: pytest.LogCaptureFixture) -> None:
        logger = logging.getLogger("test.guard")
        guard = StepGuard("healing_step", logger=logger, consecutive_warning=3)

        def _fail() -> None:
            raise RuntimeError("down")

        with caplog.at_level(logging.INFO, logger="test.guard"):
            for _ in range(4):
                guard.run(_fail)

            caplog.clear()
            # First success after reaching threshold logs INFO
            guard.run(lambda: "ok")
            info_records = [r for r in caplog.records if r.levelno == logging.INFO]
            assert len(info_records) == 1
            assert "recover" in info_records[0].message.lower()
            assert "healing_step" in info_records[0].message
            assert "4" in info_records[0].message

            # Subsequent successes do not log recovery
            caplog.clear()
            guard.run(lambda: "ok")
            assert len(caplog.records) == 0

    def test_recovery_not_logged_if_threshold_not_reached(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        logger = logging.getLogger("test.guard")
        guard = StepGuard("quick_step", logger=logger, consecutive_warning=3)

        with caplog.at_level(logging.INFO, logger="test.guard"):
            guard.run(lambda: 1 / 0)  # 1
            guard.run(lambda: 1 / 0)  # 2 (threshold 3 not reached)
            caplog.clear()
            guard.run(lambda: "ok")
            assert len(caplog.records) == 0

    def test_base_exception_propagates(self) -> None:
        guard = StepGuard("unbreakable")

        def _interrupt() -> None:
            raise KeyboardInterrupt()

        with pytest.raises(KeyboardInterrupt):
            guard.run(_interrupt)

        # Counter was not incremented by uncaught BaseException
        assert guard.failures == 0
        assert guard.consecutive_failures == 0

    def test_thread_safety_under_concurrent_failures(self) -> None:
        guard = StepGuard("concurrent_step")
        num_threads = 8
        calls_per_thread = 50

        def _worker() -> None:
            for _ in range(calls_per_thread):
                guard.run(lambda: 1 / 0)

        threads = [threading.Thread(target=_worker) for _ in range(num_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert guard.failures == num_threads * calls_per_thread
        assert guard.consecutive_failures == num_threads * calls_per_thread


class TestThresholdAlert:
    """Tests for ThresholdAlert once-per-run warning and recovery logging."""

    def test_warning_at_threshold_and_recovery_info(self, caplog: pytest.LogCaptureFixture) -> None:
        from mendro.support.guard import ThresholdAlert

        logger = logging.getLogger("test.alert")
        alert = ThresholdAlert(
            "TestAlert",
            logger=logger,
            threshold=1,
            warning_format="%s is alert: %s (consecutive: %d)",
            recovery_format="%s recovered after %d consecutive occurrences",
        )

        with caplog.at_level(logging.INFO, logger="test.alert"):
            # Occurrence 1: triggers WARNING at threshold 1
            alert.trigger("bad state")
            assert len(caplog.records) == 1
            rec1 = caplog.records[0]
            assert rec1.levelno == logging.WARNING
            assert "TestAlert is alert: bad state (consecutive: 1)" in rec1.message

            # Occurrence 2: does NOT repeat warning
            alert.trigger("still bad")
            assert len(caplog.records) == 1

            # Recovery: logs INFO with total consecutive count
            alert.recover()
            assert len(caplog.records) == 2
            rec2 = caplog.records[1]
            assert rec2.levelno == logging.INFO
            assert "TestAlert recovered after 2 consecutive occurrences" in rec2.message

            # Subsequent recovery when not alerted does NOT log
            alert.recover()
            assert len(caplog.records) == 2
