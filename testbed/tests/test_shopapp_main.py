"""Tests for the shopapp composition root and __main__ CLI."""

from __future__ import annotations

import signal
import sys
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from testbed.sandbox import SandboxGuard
from testbed.settings import TestbedSettings
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.tests.conftest import FakeClock, FakeSleeper


class TestShopappImportSafety:
    def test_import_has_no_side_effects(self) -> None:
        """Importing testbed.shopapp.__main__ does not import uvicorn or modify signal handlers."""
        # Unload uvicorn and module if present in sys.modules
        sys.modules.pop("testbed.shopapp.__main__", None)
        uvicorn_was_present = "uvicorn" in sys.modules
        if not uvicorn_was_present:
            sys.modules.pop("uvicorn", None)

        orig_sigint = signal.getsignal(signal.SIGINT)
        orig_sigterm = signal.getsignal(signal.SIGTERM)

        import testbed.shopapp.__main__ as app_main  # noqa: F401

        # Signal handlers must remain untouched at import
        assert signal.getsignal(signal.SIGINT) == orig_sigint
        assert signal.getsignal(signal.SIGTERM) == orig_sigterm

        # uvicorn must not be imported merely by importing testbed.shopapp.__main__
        if not uvicorn_was_present:
            assert "uvicorn" not in sys.modules


class TestBuildRuntime:
    def test_build_runtime_returns_app_and_unstarted_pool(self, tmp_path: Path) -> None:
        """build_runtime returns a functional FastAPI app and an unstarted WorkerPool."""
        from testbed.shopapp.__main__ import build_runtime

        sandbox_root = tmp_path / "sandbox"
        sandbox_root.mkdir(parents=True, exist_ok=True)
        config_dir = sandbox_root / "app" / "config"
        config_dir.mkdir(parents=True, exist_ok=True)
        (config_dir / "settings.yaml").write_text(
            "background_workers: 2\nreport_interval_s: 1.0\n"
        )

        settings = TestbedSettings(sandbox_root=sandbox_root)
        db = InMemoryShopDatabase()
        clock = FakeClock(start=1000.0)
        sleeper = FakeSleeper()

        app, pool = build_runtime(
            settings=settings,
            db=db,
            clock=clock,
            sleeper=sleeper,
            allowed_hosts={"127.0.0.1", "::1", "testclient"},
        )

        # WorkerPool is created with config settings but NOT started
        assert pool.requested_count == 2
        assert pool.is_running() is False
        assert pool.running_threads_count == 0

        # FastAPI app answers /health through TestClient
        with TestClient(app) as client:
            resp = client.get("/health")
            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "ok"
            assert data["db_ok"] is True

    def test_build_runtime_default_allowed_hosts_only_loopback(
        self, tmp_path: Path
    ) -> None:
        """Default allowed_hosts in build_runtime has only the two loopback addresses."""
        import inspect

        from testbed.shopapp.__main__ import build_runtime

        sig = inspect.signature(build_runtime)
        assert "allowed_hosts" in sig.parameters
        default_hosts = sig.parameters["allowed_hosts"].default
        assert set(default_hosts) == {"127.0.0.1", "::1"}

        sandbox_root = tmp_path / "sandbox"
        sandbox_root.mkdir(parents=True, exist_ok=True)
        settings = TestbedSettings(sandbox_root=sandbox_root)
        app, _pool = build_runtime(
            settings=settings,
            db=InMemoryShopDatabase(),
            clock=FakeClock(start=1000.0),
            sleeper=FakeSleeper(),
        )
        with TestClient(app) as client:
            # TestClient uses host "testclient", which must be forbidden by default
            assert client.get("/admin/faults").status_code == 403


class TestShopappMainCLI:
    def test_unknown_flag_exits_nonzero_and_builds_nothing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Unknown CLI flags exit non-zero before guard, DB, or uvicorn."""
        from testbed.shopapp.__main__ import main

        def bomb(*args: Any, **kwargs: Any) -> None:
            raise RuntimeError("Should not be reached!")

        monkeypatch.setattr(SandboxGuard, "require_mounted", bomb)
        monkeypatch.setattr("testbed.shopapp.pg_db.PostgresShopDatabase.__init__", bomb)
        monkeypatch.setattr("uvicorn.Server.run", bomb, raising=False)

        result = main(["--nonexistent-flag"])
        assert result != 0

    def test_help_returns_zero_before_mount_guard_and_builds_nothing(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--help prints help and returns 0 before mount guard, DB, or uvicorn."""
        from testbed.shopapp.__main__ import main

        def bomb(*args: Any, **kwargs: Any) -> None:
            raise RuntimeError("Should not be reached!")

        monkeypatch.setattr(SandboxGuard, "require_mounted", bomb)
        monkeypatch.setattr("testbed.shopapp.pg_db.PostgresShopDatabase.__init__", bomb)
        monkeypatch.setattr("uvicorn.Server.run", bomb, raising=False)

        result = main(["--help"])
        assert result == 0
        captured = capsys.readouterr()
        assert "--host" in captured.out
        assert "--port" in captured.out

    def test_invalid_host_arguments_exit_nonzero(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """--host must be strictly 127.0.0.1; 0.0.0.0, localhost, empty exit non-zero."""
        from testbed.shopapp.__main__ import main

        for invalid_host in ["0.0.0.0", "localhost", "192.168.1.1", "::1", ""]:
            result = main(["--host", invalid_host, "--port", "8000"])
            assert result != 0
            captured = capsys.readouterr()
            assert "127.0.0.1" in captured.err

    def test_port_out_of_range_exits_nonzero(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Port < 1024 or > 65535 or non-integer exits non-zero."""
        from testbed.shopapp.__main__ import main

        for bad_port in ["80", "1023", "65536", "70000", "invalid"]:
            result = main(["--host", "127.0.0.1", "--port", bad_port])
            assert result != 0
            captured = capsys.readouterr()
            assert "port" in captured.err.lower()

    def test_mount_guard_refuses_before_db_or_uvicorn(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When TESTBED_SANDBOX_ROOT is a tmp_path (not a mount point), main() exits non-zero

        with the 'runs only in the VM' refusal, and constructs neither the DB nor uvicorn.
        """
        from testbed.shopapp.__main__ import main

        sandbox_dir = tmp_path / "sandbox"
        sandbox_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(sandbox_dir))

        db_constructed = False
        uvicorn_constructed = False

        def bomb_db(*args: Any, **kwargs: Any) -> None:
            nonlocal db_constructed
            db_constructed = True
            raise RuntimeError("Database constructor must not be reached!")

        def bomb_uvicorn(*args: Any, **kwargs: Any) -> None:
            nonlocal uvicorn_constructed
            uvicorn_constructed = True
            raise RuntimeError("Uvicorn must not be reached!")

        monkeypatch.setattr(
            "testbed.shopapp.pg_db.PostgresShopDatabase.__init__", bomb_db
        )
        monkeypatch.setattr("uvicorn.Server.run", bomb_uvicorn, raising=False)

        result = main(["--host", "127.0.0.1", "--port", "8000"])
        assert result != 0
        captured = capsys.readouterr()
        assert (
            "not a mount point" in captured.err
            or "runs only in the vm" in captured.err.lower()
        )
        assert not db_constructed
        assert not uvicorn_constructed

    def test_guard_monkeypatched_passes_stops_at_db(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Proves the guard is what stops execution: if the guard is bypassed,

        the DB constructor is reached.
        """
        from testbed.shopapp.__main__ import main

        sandbox_dir = tmp_path / "sandbox"
        sandbox_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(sandbox_dir))

        # Monkeypatch require_mounted to succeed
        monkeypatch.setattr(SandboxGuard, "require_mounted", lambda self: None)

        db_reached = False

        def intercept_db(self: Any, conninfo: str, *args: Any, **kwargs: Any) -> None:
            nonlocal db_reached
            db_reached = True
            raise RuntimeError("Intercepted DB construction successfully")

        monkeypatch.setattr(
            "testbed.shopapp.pg_db.PostgresShopDatabase.__init__", intercept_db
        )

        with pytest.raises(RuntimeError, match="Intercepted DB construction"):
            main(["--host", "127.0.0.1", "--port", "8000"])

        assert db_reached is True

    def test_dsn_no_password_and_never_printed(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """DSN defaults to peer auth and contains no password; never printed in stdout/err."""
        from testbed.shopapp.__main__ import main

        sandbox_dir = tmp_path / "sandbox"
        sandbox_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(sandbox_dir))
        monkeypatch.setattr(SandboxGuard, "require_mounted", lambda self: None)

        captured_conninfo = ""

        def intercept_db(self: Any, conninfo: str, *args: Any, **kwargs: Any) -> None:
            nonlocal captured_conninfo
            captured_conninfo = conninfo
            raise RuntimeError("Stop after capturing DSN")

        monkeypatch.setattr(
            "testbed.shopapp.pg_db.PostgresShopDatabase.__init__", intercept_db
        )

        # 1. Default DSN
        with pytest.raises(RuntimeError):
            main(["--host", "127.0.0.1", "--port", "8000"])

        assert captured_conninfo == "dbname=shopapp user=mendro"
        assert "password" not in captured_conninfo.lower()

        # 2. Environment override
        secret_dsn = "dbname=shopapp user=mendro host=/var/run/postgresql"
        monkeypatch.setenv("TESTBED_DATABASE_DSN", secret_dsn)
        with pytest.raises(RuntimeError):
            main(["--host", "127.0.0.1", "--port", "8000"])

        assert captured_conninfo == secret_dsn

        captured = capsys.readouterr()
        assert secret_dsn not in captured.out
        assert secret_dsn not in captured.err
