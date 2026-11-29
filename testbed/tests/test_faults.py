"""Tests for FaultFlags store and admin toggle endpoints."""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from testbed.shopapp.app import create_app
from testbed.shopapp.config import ConfigStore
from testbed.shopapp.faults import FaultFlags
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.tests.conftest import FakeClock


class TestFaultFlagsUnit:
    def test_flags_default_to_false(self) -> None:
        flags = FaultFlags()
        assert flags.all_flags() == {
            "export_leak": False,
            "unbounded_cache": False,
            "verbose_logging": False,
            "db_retry_loop": False,
        }
        assert flags.get("export_leak") is False
        assert flags.get("unbounded_cache") is False
        assert flags.get("verbose_logging") is False
        assert flags.get("db_retry_loop") is False

    def test_set_known_flag(self) -> None:
        flags = FaultFlags()
        flags.set("export_leak", True)
        assert flags.get("export_leak") is True
        assert flags.all_flags()["export_leak"] is True
        flags.set("export_leak", False)
        assert flags.get("export_leak") is False

    def test_unknown_flag_raises_key_error(self) -> None:
        flags = FaultFlags()
        with pytest.raises(KeyError, match="Unknown fault flag"):
            flags.get("nonexistent")
        with pytest.raises(KeyError, match="Unknown fault flag"):
            flags.set("nonexistent", True)

    def test_reset_clears_all(self) -> None:
        flags = FaultFlags()
        flags.set("export_leak", True)
        flags.set("verbose_logging", True)
        flags.reset()
        assert flags.get("export_leak") is False
        assert flags.get("verbose_logging") is False


class TestAdminEndpoints:
    @pytest.fixture
    def flags(self) -> FaultFlags:
        return FaultFlags()

    @pytest.fixture
    def client(self, flags: FaultFlags, tmp_path: pytest.TempPathFactory) -> TestClient:
        clock = FakeClock()
        store = ConfigStore(tmp_path / "settings.yaml", clock=clock)  # type: ignore[operator]
        db = InMemoryShopDatabase()
        app = create_app(db=db, config_store=store, clock=clock, fault_flags=flags)
        return TestClient(app)

    def test_get_admin_faults(self, client: TestClient) -> None:
        resp = client.get("/admin/faults")
        assert resp.status_code == 200
        assert resp.json() == {
            "export_leak": False,
            "unbounded_cache": False,
            "verbose_logging": False,
            "db_retry_loop": False,
        }

    def test_post_admin_fault_toggle(
        self, client: TestClient, flags: FaultFlags
    ) -> None:
        resp = client.post("/admin/faults/export_leak", json={"enabled": True})
        assert resp.status_code == 200
        assert resp.json() == {"name": "export_leak", "enabled": True}
        assert flags.get("export_leak") is True

        # Toggle back off
        resp = client.post("/admin/faults/export_leak", json={"enabled": False})
        assert resp.status_code == 200
        assert resp.json() == {"name": "export_leak", "enabled": False}
        assert flags.get("export_leak") is False

    def test_post_unknown_flag_returns_404(self, client: TestClient) -> None:
        resp = client.post("/admin/faults/unknown_flag", json={"enabled": True})
        assert resp.status_code == 404

    def test_admin_forbidden_from_unauthorized_host(
        self, flags: FaultFlags, tmp_path: pytest.TempPathFactory
    ) -> None:
        clock = FakeClock()
        store = ConfigStore(tmp_path / "settings.yaml", clock=clock)  # type: ignore[operator]
        db = InMemoryShopDatabase()
        # allowed_hosts defaults to loopback / testclient; we test connecting from a foreign IP
        app = create_app(
            db=db,
            config_store=store,
            clock=clock,
            fault_flags=flags,
            allowed_hosts={"127.0.0.1", "localhost"},
        )
        # TestClient with foreign client host
        foreign_client = TestClient(app, client=("192.168.1.100", 54321))
        resp = foreign_client.get("/admin/faults")
        assert resp.status_code == 403
        resp = foreign_client.post("/admin/faults/export_leak", json={"enabled": True})
        assert resp.status_code == 403
