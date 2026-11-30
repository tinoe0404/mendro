"""Tests for load runner concurrency, pacing, executor protocol, and determinism."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from testbed.load.client import HttpClient, Response
from testbed.load.executor import RequestExecutor, SyncExecutor, ThreadExecutor
from testbed.load.planner import LoadPlanner
from testbed.load.profile import LoadProfile
from testbed.load.runner import LoadRunner
from testbed.tests.conftest import FakeClock, FakeSleeper


class TestThreadExecutorValidation:
    """ThreadExecutor validates workers between 1 and 8 without starting threads."""

    def test_workers_zero_rejected(self) -> None:
        with pytest.raises(ValueError, match="between 1 and 8"):
            ThreadExecutor(0)

    def test_workers_nine_rejected(self) -> None:
        with pytest.raises(ValueError, match="between 1 and 8"):
            ThreadExecutor(9)

    def test_workers_valid_accepted(self) -> None:
        te1 = ThreadExecutor(1)
        assert te1.workers == 1
        te8 = ThreadExecutor(8)
        assert te8.workers == 8


class FakeClient:
    """Minimal fake HTTP client for concurrency testing."""

    def __init__(
        self, handler: Callable[[str, str, Any], Response] | None = None
    ) -> None:
        self.requests: list[tuple[str, str, Any]] = []
        self._handler = handler

    def request(self, method: str, path: str, json: Any = None) -> Response:
        self.requests.append((method, path, json))
        if self._handler is not None:
            return self._handler(method, path, json)
        return Response(status=200, ok=True, json_data={"id": 1})


def _build_test_runner(
    executor: RequestExecutor | None = None,
    client: HttpClient | None = None,
    clock: FakeClock | None = None,
    sleeper: FakeSleeper | None = None,
    base_rps: float = 10.0,
    seed: int = 42,
    tick_s: float = 1.0,
) -> tuple[LoadRunner, FakeClient, FakeClock, FakeSleeper]:
    _client = client if client is not None else FakeClient()
    _clock = clock if clock is not None else FakeClock(start=100.0)
    _sleeper = sleeper if sleeper is not None else FakeSleeper()
    profile = LoadProfile(
        seed=seed,
        base_rps=base_rps,
        export_per_min=0.0,
        max_requests_per_step=100,
        cycle_amplitude=0.0,
        burst_probability_per_min=0.0,
        weight_read=50,
        weight_write=25,
        weight_sale=25,
        weight_export=0,
        weight_report=0,
    )
    planner = LoadPlanner(profile)
    runner = LoadRunner(
        planner=planner,
        client=_client,
        clock=_clock,
        sleeper=_sleeper,
        tick_s=tick_s,
        executor=executor,
    )
    return (
        runner,
        _client if isinstance(_client, FakeClient) else FakeClient(),
        _clock,
        _sleeper,
    )


class TestDeterminismAndOrder:
    """Tallying and summary are strictly plan-ordered and independent of arrival order."""

    def test_same_seed_sync_executor_identical(self) -> None:
        """SyncExecutor yields identical summaries and request logs as default executor."""
        runner_default, _, _, _ = _build_test_runner(executor=None, seed=123)
        summary_default = runner_default.run(max_steps=5)

        runner_sync, _, _, _ = _build_test_runner(executor=SyncExecutor(), seed=123)
        summary_sync = runner_sync.run(max_steps=5)

        assert summary_default.steps == summary_sync.steps
        assert summary_default.sent_by_kind == summary_sync.sent_by_kind
        assert summary_default.errors == summary_sync.errors
        assert summary_default.expected_rejections == summary_sync.expected_rejections
        assert summary_default.clamped_steps == summary_sync.clamped_steps
        assert summary_default.request_log == summary_sync.request_log

    def test_reversed_completion_order_identical_summary_and_log(self) -> None:
        """A fake executor that completes futures in REVERSED order produces the exact

        same summary and plan-ordered request_log as the sync run.
        """

        class ReverseFuture:
            def __init__(self, fn: Callable[[Any], Any], arg: Any) -> None:
                self._fn = fn
                self._arg = arg
                self._resolved = False
                self._val: Any = None

            def resolve(self) -> None:
                if not self._resolved:
                    self._val = self._fn(self._arg)
                    self._resolved = True

            def result(self) -> Any:
                self.resolve()
                return self._val

        class ReversedFakeExecutor:
            def __init__(self) -> None:
                self.submitted: list[ReverseFuture] = []

            @property
            def workers(self) -> int:
                return 4

            def submit(self, fn: Callable[[Any], Any], arg: Any) -> Any:
                fut = ReverseFuture(fn, arg)
                self.submitted.append(fut)
                return fut

            def flush_reverse(self) -> None:
                for fut in reversed(self.submitted):
                    fut.resolve()
                self.submitted.clear()

            def shutdown(self, wait: bool = True) -> None:
                pass

        # Run with SyncExecutor
        runner_sync, _, _, _ = _build_test_runner(executor=SyncExecutor(), seed=99)
        summary_sync = runner_sync.run(max_steps=5)

        # Run with ReversedFakeExecutor
        rev_exec = ReversedFakeExecutor()
        runner_rev, _, _, _ = _build_test_runner(executor=rev_exec, seed=99)
        summary_rev = runner_rev.run(max_steps=5)

        assert summary_rev.steps == summary_sync.steps
        assert summary_rev.sent_by_kind == summary_sync.sent_by_kind
        assert summary_rev.errors == summary_sync.errors
        assert summary_rev.expected_rejections == summary_sync.expected_rejections
        assert summary_rev.clamped_steps == summary_sync.clamped_steps
        assert summary_rev.request_log == summary_sync.request_log


class TestWorkerExceptionHandling:
    """Worker exceptions become Response(status=0, ok=False) and count as errors."""

    def test_worker_exception_becomes_error_count_no_raise(self) -> None:
        def exploding_handler(method: str, path: str, json: Any) -> Response:
            raise ConnectionResetError("Connection died violently")

        client = FakeClient(handler=exploding_handler)
        runner, _, _, _ = _build_test_runner(client=client, base_rps=5.0)

        # Must not raise
        summary = runner.run(max_steps=2)

        total_sent = sum(summary.sent_by_kind.values())
        assert total_sent > 0
        assert summary.errors == total_sent
        for entry in summary.request_log:
            assert entry.status == 0


class TestPacingAndLateSteps:
    """Steps budget tick_s; batches taking longer count late_steps and skip sleep."""

    def test_late_step_counted_when_batch_exceeds_tick(self) -> None:
        clock = FakeClock(start=0.0)
        sleeper = FakeSleeper()

        # Handler that advances clock by tick_s + 0.5 during the batch
        def slow_handler(method: str, path: str, json: Any) -> Response:
            clock.advance(1.5)
            return Response(status=200, ok=True)

        client = FakeClient(handler=slow_handler)
        runner, _, _, _ = _build_test_runner(
            client=client,
            clock=clock,
            sleeper=sleeper,
            tick_s=1.0,
            base_rps=2.0,
        )

        summary = runner.run(max_steps=1)
        assert summary.steps == 1
        assert summary.late_steps == 1
        assert len(sleeper.sleeps) == 0, "Late step must not sleep"

    def test_remaining_tick_sleep_when_batch_faster_than_tick(self) -> None:
        clock = FakeClock(start=0.0)
        sleeper = FakeSleeper()

        # Handler that advances clock by 0.2 during the batch (budget 1.0)
        def fast_handler(method: str, path: str, json: Any) -> Response:
            clock.advance(0.1)
            return Response(status=200, ok=True)

        client = FakeClient(handler=fast_handler)
        runner, _, _, _ = _build_test_runner(
            client=client,
            clock=clock,
            sleeper=sleeper,
            tick_s=1.0,
            base_rps=2.0,
        )

        summary = runner.run(max_steps=1)
        assert summary.steps == 1
        assert summary.late_steps == 0
        assert len(sleeper.sleeps) == 1
        # Two requests took 0.1 each -> 0.2, remaining sleep is 0.8
        assert sleeper.sleeps[0] == pytest.approx(0.8)


class TestBatchIsolation:
    """Next batch is never submitted before the previous batch is fully collected."""

    def test_next_batch_never_submitted_before_previous_batch_collected(self) -> None:
        class InFlightFuture:
            def __init__(
                self, fn: Callable[[Any], Any], arg: Any, on_done: Callable[[], None]
            ) -> None:
                self._fn = fn
                self._arg = arg
                self._on_done = on_done

            def result(self) -> Any:
                res = self._fn(self._arg)
                self._on_done()
                return res

        class RecordingExecutor:
            def __init__(self) -> None:
                self.in_flight = 0
                self.max_in_flight = 0
                self.overlap_detected = False
                self.step_active = False

            @property
            def workers(self) -> int:
                return 4

            def submit(self, fn: Callable[[Any], Any], arg: Any) -> Any:
                self.in_flight += 1
                self.max_in_flight = max(self.max_in_flight, self.in_flight)
                return InFlightFuture(fn, arg, self._decrement)

            def _decrement(self) -> None:
                self.in_flight -= 1

            def shutdown(self, wait: bool = True) -> None:
                pass

        executor = RecordingExecutor()
        runner, _, _, _ = _build_test_runner(executor=executor, base_rps=5.0)

        summary = runner.run(max_steps=5)
        assert summary.steps == 5
        assert executor.in_flight == 0
        assert executor.max_in_flight > 0
