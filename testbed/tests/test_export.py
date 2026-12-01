"""Tests for GET /export endpoint and export_leak defect."""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from testbed.sandbox import SandboxGuard, SandboxViolation
from testbed.shopapp.app import create_app
from testbed.shopapp.config import ConfigStore
from testbed.shopapp.faults import FaultFlags
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.shopapp.models import ProductIn, SaleItemIn
from testbed.tests.conftest import FakeClock


@pytest.fixture
def sandbox_root(tmp_path: Path) -> Path:
    root = tmp_path / "sandbox"
    root.mkdir()
    return root


@pytest.fixture
def tmp_dir(sandbox_root: Path) -> Path:
    d = sandbox_root / "app" / "tmp"
    d.mkdir(parents=True)
    return d


@pytest.fixture
def guard(sandbox_root: Path) -> SandboxGuard:
    return SandboxGuard(root=sandbox_root)


@pytest.fixture
def flags() -> FaultFlags:
    return FaultFlags()


@pytest.fixture
def db() -> InMemoryShopDatabase:
    database = InMemoryShopDatabase()
    p = database.add_product(ProductIn(name="Widget", price_cents=1000, stock=50))
    database.create_sale([SaleItemIn(product_id=p.id, quantity=2)])
    return database


@pytest.fixture
def client(
    db: InMemoryShopDatabase,
    flags: FaultFlags,
    guard: SandboxGuard,
    tmp_dir: Path,
    sandbox_root: Path,
) -> TestClient:
    clock = FakeClock()
    store = ConfigStore(sandbox_root / "settings.yaml", clock=clock)
    app = create_app(
        db=db,
        config_store=store,
        clock=clock,
        fault_flags=flags,
        sandbox_guard=guard,
        tmp_dir=tmp_dir,
    )
    return TestClient(app)


class TestExportEndpoint:
    def test_healthy_leaves_zero_files(self, client: TestClient, tmp_dir: Path) -> None:
        for _ in range(5):
            resp = client.get("/export")
            assert resp.status_code == 200
            assert "text/csv" in resp.headers["content-type"]
            assert "id,total_cents" in resp.text
        # Healthy mode deletes file after response data is produced
        assert list(tmp_dir.glob("*.csv")) == []

    def test_fault_leaves_files_accumulating(
        self, client: TestClient, flags: FaultFlags, tmp_dir: Path
    ) -> None:
        flags.set("export_leak", True)
        for i in range(1, 4):
            resp = client.get("/export")
            assert resp.status_code == 200
            files = list(tmp_dir.glob("*.csv"))
            assert len(files) == i

    def test_turning_flag_off_stops_accumulation(
        self, client: TestClient, flags: FaultFlags, tmp_dir: Path
    ) -> None:
        flags.set("export_leak", True)
        client.get("/export")
        client.get("/export")
        assert len(list(tmp_dir.glob("*.csv"))) == 2

        # Turn flag off
        flags.set("export_leak", False)
        client.get("/export")
        # Existing 2 files remain, but new request cleaned up after itself
        assert len(list(tmp_dir.glob("*.csv"))) == 2

    def test_refuses_path_outside_sandbox_root(
        self,
        db: InMemoryShopDatabase,
        flags: FaultFlags,
        sandbox_root: Path,
        tmp_path: Path,
    ) -> None:
        outside_dir = tmp_path / "outside_sandbox"
        outside_dir.mkdir()
        guard = SandboxGuard(root=sandbox_root)
        clock = FakeClock()
        store = ConfigStore(sandbox_root / "settings.yaml", clock=clock)
        app = create_app(
            db=db,
            config_store=store,
            clock=clock,
            fault_flags=flags,
            sandbox_guard=guard,
            tmp_dir=outside_dir,
        )
        client = TestClient(app)
        with pytest.raises(SandboxViolation):
            client.get("/export")
