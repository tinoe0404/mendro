"""Tests for database retry loop defect (service_down)."""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from testbed.sandbox import SandboxGuard
from testbed.shopapp.app import create_app
from testbed.shopapp.config import ConfigStore
from testbed.shopapp.db import DatabaseUnavailableError
from testbed.shopapp.faults import FaultFlags
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.shopapp.models import Product
from testbed.tests.conftest import FakeClock, FakeSleeper


class FlakyShopDatabase(InMemoryShopDatabase):
    """Test double that fails N times before succeeding or remaining down."""

    def __init__(self, failures_before_success: int = 0) -> None:
        super().__init__()
        self.failures_before_success = failures_before_success
        self.call_count = 0

    def list_products(self) -> list[Product]:
        self.call_count += 1
        if self.call_count <= self.failures_before_success:
            raise DatabaseUnavailableError("Simulated database failure")
        return super().list_products()


@pytest.fixture
def sandbox_root(tmp_path: Path) -> Path:
    root = tmp_path / "sandbox"
    root.mkdir()
    return root


@pytest.fixture
def logs_dir(sandbox_root: Path) -> Path:
    d = sandbox_root / "app" / "logs"
    d.mkdir(parents=True)
    return d


@pytest.fixture
def guard(sandbox_root: Path) -> SandboxGuard:
    return SandboxGuard(root=sandbox_root)


@pytest.fixture
def flags() -> FaultFlags:
    return FaultFlags()


@pytest.fixture
def sleeper() -> FakeSleeper:
    return FakeSleeper()


class TestDatabaseRetryLoop:
    def test_healthy_single_attempt_returns_503(
        self,
        sandbox_root: Path,
        logs_dir: Path,
        guard: SandboxGuard,
        flags: FaultFlags,
        sleeper: FakeSleeper,
    ) -> None:
        db = FlakyShopDatabase(failures_before_success=999)
        clock = FakeClock()
        store = ConfigStore(sandbox_root / "settings.yaml", clock=clock)
        app = create_app(
            db=db,
            config_store=store,
            clock=clock,
            fault_flags=flags,
            sandbox_guard=guard,
            logs_dir=logs_dir,
            sleeper=sleeper,
            max_retry_attempts=5,
            retry_delay_s=0.05,
        )
        with TestClient(app) as client:
            resp = client.get("/products")
            assert resp.status_code == 503

        # In healthy mode (flag off), exactly 1 attempt made, 0 sleeps
        assert db.call_count == 1
        assert sleeper.sleeps == []

    def test_fault_bounded_attempts_with_sleeps_and_logs(
        self,
        sandbox_root: Path,
        logs_dir: Path,
        guard: SandboxGuard,
        flags: FaultFlags,
        sleeper: FakeSleeper,
    ) -> None:
        flags.set("db_retry_loop", True)
        db = FlakyShopDatabase(failures_before_success=999)
        clock = FakeClock()
        store = ConfigStore(sandbox_root / "settings.yaml", clock=clock)
        app = create_app(
            db=db,
            config_store=store,
            clock=clock,
            fault_flags=flags,
            sandbox_guard=guard,
            logs_dir=logs_dir,
            sleeper=sleeper,
            max_retry_attempts=5,
            retry_delay_s=0.05,
        )
        with TestClient(app) as client:
            resp = client.get("/products")
            assert resp.status_code == 503

        # Exactly 5 attempts made
        assert db.call_count == 5
        # 4 sleeps between the 5 attempts
        assert sleeper.sleeps == [0.05, 0.05, 0.05, 0.05]

        # Log file records each failed retry attempt
        log_file = logs_dir / "access.log"
        assert log_file.exists()
        log_text = log_file.read_text()
        assert "Database unavailable, retry attempt 1/5" in log_text
        assert "Database unavailable, retry attempt 5/5" in log_text

    def test_fault_recovers_if_database_returns_mid_loop(
        self,
        sandbox_root: Path,
        logs_dir: Path,
        guard: SandboxGuard,
        flags: FaultFlags,
        sleeper: FakeSleeper,
    ) -> None:
        flags.set("db_retry_loop", True)
        # Fails twice, succeeds on 3rd attempt
        db = FlakyShopDatabase(failures_before_success=2)
        clock = FakeClock()
        store = ConfigStore(sandbox_root / "settings.yaml", clock=clock)
        app = create_app(
            db=db,
            config_store=store,
            clock=clock,
            fault_flags=flags,
            sandbox_guard=guard,
            logs_dir=logs_dir,
            sleeper=sleeper,
            max_retry_attempts=5,
            retry_delay_s=0.05,
        )
        with TestClient(app) as client:
            resp = client.get("/products")
            assert resp.status_code == 200
            assert resp.json() == []

        assert db.call_count == 3
        assert sleeper.sleeps == [0.05, 0.05]
