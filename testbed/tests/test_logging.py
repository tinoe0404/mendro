"""Tests for request logging and verbose_logging defect."""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from testbed.sandbox import SandboxGuard
from testbed.shopapp.app import create_app
from testbed.shopapp.config import ConfigStore
from testbed.shopapp.faults import FaultFlags
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.tests.conftest import FakeClock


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


class TestRequestLogging:
    def test_healthy_logging_writes_one_line_per_request(
        self,
        sandbox_root: Path,
        logs_dir: Path,
        guard: SandboxGuard,
        flags: FaultFlags,
    ) -> None:
        clock = FakeClock()
        store = ConfigStore(sandbox_root / "settings.yaml", clock=clock)
        db = InMemoryShopDatabase()
        app = create_app(
            db=db,
            config_store=store,
            clock=clock,
            fault_flags=flags,
            sandbox_guard=guard,
            logs_dir=logs_dir,
        )
        with TestClient(app) as client:
            resp = client.get("/health")
            assert resp.status_code == 200

        log_file = logs_dir / "access.log"
        assert log_file.exists()
        lines = [line for line in log_file.read_text().splitlines() if line.strip()]
        assert len(lines) == 1
        assert "GET" in lines[0]
        assert "/health" in lines[0]

    def test_fault_logging_writes_configured_lines(
        self,
        sandbox_root: Path,
        logs_dir: Path,
        guard: SandboxGuard,
        flags: FaultFlags,
    ) -> None:
        flags.set("verbose_logging", True)
        clock = FakeClock()
        store = ConfigStore(sandbox_root / "settings.yaml", clock=clock)
        db = InMemoryShopDatabase()
        app = create_app(
            db=db,
            config_store=store,
            clock=clock,
            fault_flags=flags,
            sandbox_guard=guard,
            logs_dir=logs_dir,
            verbose_log_lines=50,
        )
        with TestClient(app) as client:
            resp = client.get("/health")
            assert resp.status_code == 200

        log_file = logs_dir / "access.log"
        assert log_file.exists()
        lines = [line for line in log_file.read_text().splitlines() if line.strip()]
        assert len(lines) == 50

    def test_no_handler_leaks_after_teardown(
        self,
        sandbox_root: Path,
        logs_dir: Path,
        guard: SandboxGuard,
        flags: FaultFlags,
    ) -> None:
        clock = FakeClock()
        store = ConfigStore(sandbox_root / "settings.yaml", clock=clock)
        db = InMemoryShopDatabase()
        app = create_app(
            db=db,
            config_store=store,
            clock=clock,
            fault_flags=flags,
            sandbox_guard=guard,
            logs_dir=logs_dir,
        )
        logger = app.state.logger
        handler = app.state.log_handler
        assert handler in logger.handlers

        with TestClient(app) as client:
            client.get("/health")

        # After client context manager teardown, handler is closed and detached
        assert handler not in logger.handlers
