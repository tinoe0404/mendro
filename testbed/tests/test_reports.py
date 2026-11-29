"""Tests for GET /report/{key} endpoint and unbounded_cache defect."""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from testbed.shopapp.app import create_app
from testbed.shopapp.config import ConfigStore
from testbed.shopapp.faults import FaultFlags
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.shopapp.reports import ReportCache
from testbed.tests.conftest import FakeClock


class TestReportCacheUnit:
    def test_healthy_lru_eviction(self) -> None:
        cache = ReportCache(max_entries=3)
        for i in range(5):
            cache.put(f"key_{i}", f"payload_{i}", unbounded=False)
        assert len(cache) == 3
        # Oldest keys (0 and 1) were evicted
        assert cache.get("key_0") is None
        assert cache.get("key_1") is None
        assert cache.get("key_2") == "payload_2"
        assert cache.get("key_4") == "payload_4"

    def test_fault_unbounded_never_evicts(self) -> None:
        cache = ReportCache(max_entries=3)
        for i in range(10):
            cache.put(f"key_{i}", f"payload_{i}", unbounded=True)
        assert len(cache) == 10

    def test_cache_hit_returns_payload_and_updates_recency(self) -> None:
        cache = ReportCache(max_entries=2)
        cache.put("a", "alpha", unbounded=False)
        cache.put("b", "beta", unbounded=False)
        # Touch "a" so "b" becomes the oldest
        assert cache.get("a") == "alpha"
        cache.put("c", "gamma", unbounded=False)
        assert len(cache) == 2
        assert cache.get("a") == "alpha"
        assert cache.get("b") is None
        assert cache.get("c") == "gamma"


class TestReportEndpoint:
    @pytest.fixture
    def cache(self) -> ReportCache:
        return ReportCache(max_entries=3)

    @pytest.fixture
    def flags(self) -> FaultFlags:
        return FaultFlags()

    @pytest.fixture
    def client(
        self, flags: FaultFlags, cache: ReportCache, tmp_path: Path
    ) -> TestClient:
        clock = FakeClock()
        store = ConfigStore(tmp_path / "settings.yaml", clock=clock)
        db = InMemoryShopDatabase()
        app = create_app(
            db=db,
            config_store=store,
            clock=clock,
            fault_flags=flags,
            report_cache=cache,
        )
        return TestClient(app)

    def test_healthy_cache_never_exceeds_bound(
        self, client: TestClient, cache: ReportCache
    ) -> None:
        for i in range(10):
            resp = client.get(f"/report/item_{i}")
            assert resp.status_code == 200
            assert resp.json()["cached"] is False
        assert len(cache) == 3
        assert resp.json()["cache_size"] == 3

    def test_fault_cache_grows_unbounded(
        self, client: TestClient, flags: FaultFlags, cache: ReportCache
    ) -> None:
        flags.set("unbounded_cache", True)
        for i in range(10):
            resp = client.get(f"/report/leak_{i}")
            assert resp.status_code == 200
        assert len(cache) == 10
        assert resp.json()["cache_size"] == 10

    def test_same_key_hits_cache(self, client: TestClient) -> None:
        resp1 = client.get("/report/alpha")
        assert resp1.status_code == 200
        assert resp1.json()["cached"] is False

        resp2 = client.get("/report/alpha")
        assert resp2.status_code == 200
        assert resp2.json()["cached"] is True
        assert resp2.json()["cache_size"] == 1
