"""End-to-end in-process tests: load generator exercises defects."""

from __future__ import annotations

import warnings
from pathlib import Path

import yaml
from starlette.exceptions import StarletteDeprecationWarning

from testbed.load.client import TestClientAdapter
from testbed.load.planner import LoadPlanner
from testbed.load.runner import LoadRunner
from testbed.sandbox import SandboxGuard
from testbed.shopapp.app import create_app
from testbed.shopapp.config import ConfigStore
from testbed.shopapp.faults import FaultFlags
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.shopapp.reports import ReportCache
from testbed.tests.conftest import FakeClock, FakeSleeper, build_load_profile

with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore",
        message=r"^Using `httpx` with `starlette\.testclient` is deprecated",
        category=StarletteDeprecationWarning,
    )
    from starlette.testclient import TestClient


def _make_e2e(
    tmp_path: Path,
    export_leak: bool = False,
    unbounded_cache: bool = False,
    report_payload_kb: int = 1,
    seed: int = 42,
) -> tuple[LoadRunner, FaultFlags, ReportCache, Path]:
    """Build a full in-process stack for end-to-end testing."""
    db = InMemoryShopDatabase()
    clock = FakeClock(start=1000.0)
    sleeper = FakeSleeper()

    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    cfg_data = {"report_payload_kb": report_payload_kb}
    (config_dir / "settings.yaml").write_text(yaml.dump(cfg_data), encoding="utf-8")
    store = ConfigStore(config_dir / "settings.yaml", clock=clock)
    store.load()

    flags = FaultFlags()
    cache = ReportCache(max_entries=10)

    sandbox_root = tmp_path / "sandbox"
    sandbox_root.mkdir(parents=True, exist_ok=True)
    tmp_dir = sandbox_root / "app" / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    app = create_app(
        db=db,
        config_store=store,
        clock=clock,
        fault_flags=flags,
        sandbox_guard=SandboxGuard(sandbox_root),
        tmp_dir=tmp_dir,
        report_cache=cache,
    )
    tc = TestClient(app)

    # Toggle defects via the admin endpoint
    if export_leak:
        resp = tc.post("/admin/faults/export_leak", json={"enabled": True})
        assert resp.status_code == 200
    if unbounded_cache:
        resp = tc.post("/admin/faults/unbounded_cache", json={"enabled": True})
        assert resp.status_code == 200

    adapter = TestClientAdapter(tc)

    profile = build_load_profile(
        seed=seed,
        base_rps=5.0,
        max_requests_per_step=100,
        cycle_amplitude=0.0,
        burst_probability_per_min=0.0,
        weight_read=30,
        weight_write=10,
        weight_sale=10,
        weight_export=25,
        weight_report=25,
        report_unique_fraction=0.8,
    )
    planner = LoadPlanner(profile)
    runner = LoadRunner(
        planner=planner,
        client=adapter,
        clock=clock,
        sleeper=sleeper,
    )
    runner.setup()
    return runner, flags, cache, tmp_dir


class TestEndToEndExportLeak:
    """With export leak OFF, tmp_path has 0 export files; with leak ON, files grow."""

    def test_export_leak_off_zero_files(self, tmp_path: Path) -> None:
        runner, _, cache, tmp_dir = _make_e2e(tmp_path, export_leak=False)
        runner.run(max_steps=50)

        csv_files = list(tmp_dir.glob("*.csv"))
        assert len(csv_files) == 0, f"Expected 0 CSV files, found {len(csv_files)}"
        assert len(cache) <= cache.max_entries

    def test_export_leak_on_files_grow(self, tmp_path: Path) -> None:
        runner, _, _, tmp_dir = _make_e2e(tmp_path, export_leak=True)
        summary = runner.run(max_steps=100)

        csv_files = list(tmp_dir.glob("*.csv"))
        exports_sent = summary.sent_by_kind.get("export", 0)
        assert exports_sent > 0
        assert len(csv_files) == exports_sent


class TestEndToEndMemoryLeak:
    """With unbounded cache ON, cache entries grow beyond the bound."""

    def test_unbounded_cache_grows(self, tmp_path: Path) -> None:
        runner, _, cache, _ = _make_e2e(
            tmp_path,
            unbounded_cache=True,
            report_payload_kb=1,
        )
        summary = runner.run(max_steps=200)

        reports_sent = summary.sent_by_kind.get("report", 0)
        assert reports_sent > 0
        assert len(cache) > cache.max_entries

    def test_bounded_cache_within_limit(self, tmp_path: Path) -> None:
        runner, _, cache, _ = _make_e2e(
            tmp_path,
            unbounded_cache=False,
            report_payload_kb=1,
        )
        runner.run(max_steps=200)

        assert len(cache) <= cache.max_entries
