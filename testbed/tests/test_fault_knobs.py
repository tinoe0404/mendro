"""Tests for V1-6c fault knobs (cache_fill_kb_per_s, export_rows, TICK_WORK_ITERATIONS)."""

from __future__ import annotations

import warnings
from pathlib import Path

from starlette.exceptions import StarletteDeprecationWarning

with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore",
        message=r"^Using `httpx` with `starlette\.testclient` is deprecated; install `httpx2` instead\.$",
        category=StarletteDeprecationWarning,
    )
    from starlette.testclient import TestClient

from testbed.sandbox import SandboxGuard
from testbed.shopapp.app import EXPORT_ROW_PAD_BYTES, create_app
from testbed.shopapp.config import AppConfig, ConfigStore
from testbed.shopapp.faults import FaultFlags
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.shopapp.models import ProductIn, SaleItemIn
from testbed.shopapp.reports import MAX_FILL_KB, CacheFiller, ReportCache
from testbed.shopapp.workers import TICK_WORK_ITERATIONS, Worker
from testbed.tests.conftest import FakeClock


def test_app_config_defaults_and_lenient_knobs() -> None:
    """AppConfig defaults cache_fill_kb_per_s=0 and export_rows=100, leniently."""
    cfg = AppConfig()
    assert cfg.cache_fill_kb_per_s == 0
    assert cfg.export_rows == 100

    lenient = AppConfig(cache_fill_kb_per_s=-5, export_rows=0)
    assert lenient.cache_fill_kb_per_s == -5
    assert lenient.export_rows == 0


def test_cache_filler_healthy_mode_never_fills() -> None:
    """When unbounded=False, CacheFiller adds nothing and cache stays bounded."""
    cache = ReportCache(max_entries=3)
    clock = FakeClock(start=100.0)
    filler = CacheFiller(cache=cache, clock=clock)

    assert filler.step(unbounded=False, kb_per_s=4) == 0
    clock.advance(5.0)
    assert filler.step(unbounded=False, kb_per_s=4) == 0
    assert len(cache) == 0


def test_cache_filler_adds_entries_and_respects_ceiling() -> None:
    """CacheFiller adds kb_per_s entries per elapsed second and clamps at max_fill_kb."""
    assert MAX_FILL_KB == 1_500_000
    cache = ReportCache(max_entries=3)
    clock = FakeClock(start=100.0)
    filler = CacheFiller(cache=cache, clock=clock, max_fill_kb=5)

    # First call sets baseline timestamp
    assert filler.step(unbounded=True, kb_per_s=2) == 0
    clock.advance(2.0)
    added = filler.step(unbounded=True, kb_per_s=2)
    assert added == 4
    assert len(cache) == 4
    assert filler.clamped is False

    # Next 2s wants 4 KB, but ceiling is 5 KB -> clamps to 1 KB
    clock.advance(2.0)
    added2 = filler.step(unbounded=True, kb_per_s=2)
    assert added2 == 1
    assert len(cache) == 5
    assert filler.clamped is True


def test_cache_filler_stores_distinct_1kb_payloads() -> None:
    """Each filled entry gets its own distinct 1 KB payload object."""
    cache = ReportCache(max_entries=10)
    clock = FakeClock(start=100.0)
    filler = CacheFiller(cache=cache, clock=clock)

    assert filler.step(unbounded=True, kb_per_s=4) == 0
    clock.advance(1.0)
    added = filler.step(unbounded=True, kb_per_s=4)
    assert added == 4

    payloads = [cache.get(f"__fill_{i}") for i in range(1, 5)]
    assert all(p is not None for p in payloads)
    ids = {id(p) for p in payloads}
    assert len(ids) == 4
    total_bytes = sum(len(p) for p in payloads if p is not None)
    assert total_bytes == 4 * 1024


def test_hot_reload_drives_cache_filler_and_export_rows(tmp_path: Path) -> None:
    """Hot-reload path updates export_rows and triggers CacheFiller when enabled."""
    root = tmp_path / "sandbox"
    tmp_dir = root / "app" / "tmp"
    tmp_dir.mkdir(parents=True)
    cfg_path = root / "settings.yaml"
    cfg_path.write_text(
        "reload_interval_s: 1.0\nexport_rows: 12\ncache_fill_kb_per_s: 2\n",
        encoding="utf-8",
    )

    clock = FakeClock(start=10.0)
    store = ConfigStore(cfg_path, clock=clock)
    store.load()
    flags = FaultFlags()
    db = InMemoryShopDatabase()
    p = db.add_product(ProductIn(name="Item", price_cents=500, stock=100))
    db.create_sale([SaleItemIn(product_id=p.id, quantity=1)])

    app = create_app(
        db=db,
        config_store=store,
        clock=clock,
        fault_flags=flags,
        sandbox_guard=SandboxGuard(root),
        tmp_dir=tmp_dir,
    )
    client = TestClient(app)

    # Healthy export writes 12 data rows (+1 header = 13 lines), each padded to EXPORT_ROW_PAD_BYTES
    assert EXPORT_ROW_PAD_BYTES == 1024
    resp = client.get("/export")
    assert resp.status_code == 200
    lines = resp.text.strip().splitlines()
    assert len(lines) == 13
    assert all(len(row.encode("utf-8")) == EXPORT_ROW_PAD_BYTES for row in lines[1:])
    assert len(resp.content) >= 12 * EXPORT_ROW_PAD_BYTES
    assert list(tmp_dir.glob("*.csv")) == []

    # Enable unbounded_cache, advance clock by 2s across two requests
    flags.set("unbounded_cache", True)
    client.get("/health")
    clock.advance(2.0)
    r = client.get("/report/probe")
    assert r.status_code == 200
    # 4 filled entries + 1 probe entry = 5
    assert r.json()["cache_size"] == 5


def test_worker_tick_uses_tick_work_iterations() -> None:
    """Worker.tick uses TICK_WORK_ITERATIONS (10x previous 1000)."""
    assert TICK_WORK_ITERATIONS == 10_000
    worker = Worker(worker_id=1)
    expected = 0
    for i in range(TICK_WORK_ITERATIONS):
        expected = (expected + i * 31) ^ (i & 0xFF)
    assert worker.tick() == expected
