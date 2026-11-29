"""Tests for LoadRunner: setup, run, stop, rejection/restock, errors, determinism."""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest
from starlette.exceptions import StarletteDeprecationWarning

from testbed.load.client import TestClientAdapter
from testbed.load.planner import LoadPlanner
from testbed.load.runner import LoadRunner
from testbed.sandbox import SandboxGuard
from testbed.shopapp.app import create_app
from testbed.shopapp.config import ConfigStore
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.shopapp.models import ProductIn
from testbed.tests.conftest import FakeClock, FakeSleeper, build_load_profile

with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore",
        message=r"^Using `httpx` with `starlette\.testclient` is deprecated",
        category=StarletteDeprecationWarning,
    )
    from starlette.testclient import TestClient


def _make_runner(
    tmp_path: Path,
    seed: int = 42,
    base_rps: float = 5.0,
    max_steps_cap: int = 1000,
    db: InMemoryShopDatabase | None = None,
    clock: FakeClock | None = None,
    sleeper: FakeSleeper | None = None,
    **profile_overrides: object,
) -> tuple[LoadRunner, InMemoryShopDatabase, FakeClock, FakeSleeper]:
    """Build a runner wired to in-memory shop app inside tmp_path."""
    _db = db if db is not None else InMemoryShopDatabase()
    _clock = clock if clock is not None else FakeClock(start=1000.0)
    _sleeper = sleeper if sleeper is not None else FakeSleeper()

    sandbox_root = tmp_path / "sandbox"
    sandbox_root.mkdir(parents=True, exist_ok=True)
    export_tmp = sandbox_root / "app" / "tmp"
    export_tmp.mkdir(parents=True, exist_ok=True)

    store = ConfigStore(tmp_path / "settings.yaml", clock=_clock)
    app = create_app(
        db=_db,
        config_store=store,
        clock=_clock,
        sandbox_guard=SandboxGuard(sandbox_root),
        tmp_dir=export_tmp,
    )
    tc = TestClient(app)
    adapter = TestClientAdapter(tc)

    profile = build_load_profile(
        seed=seed,
        base_rps=base_rps,
        max_requests_per_step=max_steps_cap,
        cycle_amplitude=0.0,
        burst_probability_per_min=0.0,
        **profile_overrides,
    )
    planner = LoadPlanner(profile)
    runner = LoadRunner(
        planner=planner,
        client=adapter,
        clock=_clock,
        sleeper=_sleeper,
    )
    return runner, _db, _clock, _sleeper


class TestRunnerSetup:
    """setup() creates products and remembers their IDs from responses."""

    def test_setup_creates_products(self, tmp_path: Path) -> None:
        runner, db, _, _ = _make_runner(tmp_path)
        ids = runner.setup()
        assert ids == [1, 2, 3]
        products = db.list_products()
        assert len(products) == 3


class TestRunnerRun:
    """run() sends deterministic counts."""

    def test_run_with_max_steps(self, tmp_path: Path) -> None:
        runner, _, _, sleeper = _make_runner(tmp_path, base_rps=3.0)
        runner.setup()
        summary = runner.run(max_steps=10)
        assert summary.steps == 10
        assert sum(summary.sent_by_kind.values()) > 0
        assert len(sleeper.sleeps) == 10

    def test_run_with_max_duration(self, tmp_path: Path) -> None:
        clock = FakeClock(start=0.0)
        sleeper = FakeSleeper()

        class AdvancingSleeper:
            def __init__(self, c: FakeClock, inner: FakeSleeper) -> None:
                self._clock = c
                self._inner = inner

            def sleep(self, seconds: float) -> None:
                self._inner.sleep(seconds)
                self._clock.advance(seconds)

        advancing = AdvancingSleeper(clock, sleeper)

        runner, _, _, _ = _make_runner(tmp_path, clock=clock)
        runner._sleeper = advancing
        runner.setup()
        summary = runner.run(max_duration_s=5.0)
        assert summary.steps == 5

    def test_run_no_bound_raises(self, tmp_path: Path) -> None:
        runner, _, _, _ = _make_runner(tmp_path)
        runner.setup()
        with pytest.raises(ValueError, match="At least one"):
            runner.run()


class TestRunnerStop:
    """stop() ends the run early."""

    def test_stop_ends_run(self, tmp_path: Path) -> None:
        runner, _, _, _ = _make_runner(tmp_path, base_rps=3.0)
        runner.setup()
        runner.stop()
        summary = runner.run(max_steps=1000)
        assert summary.steps == 0


class TestRunnerRejectionAndRestock:
    """Insufficient stock leads to counted rejection and later restock."""

    def test_insufficient_stock_counted_and_restocked(self, tmp_path: Path) -> None:
        db = InMemoryShopDatabase()
        runner, _, _, _ = _make_runner(
            tmp_path,
            db=db,
            base_rps=3.0,
            seed=42,
            weight_read=0,
            weight_write=0,
            weight_sale=100,
            weight_export=0,
            weight_report=0,
        )
        runner.setup()

        # Drain stock on all products
        for pid in range(1, 4):
            p = db.get_product(pid)
            db.update_product(
                pid, ProductIn(name=p.name, price_cents=p.price_cents, stock=0)
            )

        # Step 1: sales fail with 409; Step 2+: runner restocks and sales succeed
        summary = runner.run(max_steps=5)
        assert summary.expected_rejections > 0
        # At least one product should now have stock > 0 from the restock PUT
        assert any(p.stock > 0 for p in db.list_products())


class TestRunnerErrors:
    """DB unavailable leads to counted errors and no raise."""

    def test_db_unavailable_counted_as_errors(self, tmp_path: Path) -> None:
        db = InMemoryShopDatabase()
        runner, _, _, _ = _make_runner(
            tmp_path,
            db=db,
            base_rps=5.0,
            weight_read=100,
            weight_write=0,
            weight_sale=0,
            weight_export=0,
            weight_report=0,
        )
        runner.setup()
        db.set_available(False)

        summary = runner.run(max_steps=5)
        assert summary.errors > 0
        assert summary.steps == 5


class TestRunnerDeterminism:
    """Two same-seed runs give identical RunSummary AND identical request logs."""

    def test_same_seed_identical_summary_and_logs(self, tmp_path: Path) -> None:
        runner1, _, _, _ = _make_runner(tmp_path / "run1", seed=77, base_rps=5.0)
        runner1.setup()
        summary1 = runner1.run(max_steps=50)

        runner2, _, _, _ = _make_runner(tmp_path / "run2", seed=77, base_rps=5.0)
        runner2.setup()
        summary2 = runner2.run(max_steps=50)

        assert summary1.steps == summary2.steps
        assert summary1.sent_by_kind == summary2.sent_by_kind
        assert summary1.errors == summary2.errors
        assert summary1.expected_rejections == summary2.expected_rejections
        assert summary1.clamped_steps == summary2.clamped_steps

        assert len(summary1.request_log) == len(summary2.request_log)
        for log1, log2 in zip(summary1.request_log, summary2.request_log):
            assert log1 == log2
