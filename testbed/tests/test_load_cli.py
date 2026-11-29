"""CLI tests: --help, missing --duration-s, non-loopback URL, mount guard."""

from __future__ import annotations

from pathlib import Path

import pytest

from testbed.load.__main__ import main
from testbed.sandbox import SandboxGuard


class TestCLIHelp:
    """--help works and exits 0."""

    def test_help_exits_zero(self) -> None:
        with pytest.raises(SystemExit) as exc_info:
            main(["--help"])
        assert exc_info.value.code == 0


class TestCLIMissingDuration:
    """Missing --duration-s exits non-zero."""

    def test_missing_duration_exits_nonzero(self) -> None:
        with pytest.raises(SystemExit) as exc_info:
            main([])
        assert exc_info.value.code != 0


class TestCLINonLoopback:
    """Non-loopback --base-url exits non-zero."""

    def test_non_loopback_url_exits_nonzero(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """With mount guard passing, URL validation rejects non-loopback host."""
        monkeypatch.setattr(
            "testbed.load.__main__.guard_from_settings",
            lambda: SandboxGuard(root=tmp_path, is_mount=lambda _: True),
        )

        result = main(
            ["--base-url", "http://evil.example.com:8000", "--duration-s", "10"]
        )
        assert result == 1


class TestCLIMountGuard:
    """Mount guard refuses on Mac and VM when TESTBED_SANDBOX_ROOT is tmp_path."""

    def test_mount_guard_refuses(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Set TESTBED_SANDBOX_ROOT to a tmp_path directory (never a mount point).
        Assert main() exits non-zero with 'runs only in the VM' and HttpxClient
        was never constructed.
        """
        sandbox_dir = tmp_path / "sandbox"
        sandbox_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(sandbox_dir))

        client_constructed = False

        def bomb_init(self: object, *args: object, **kwargs: object) -> None:
            nonlocal client_constructed
            client_constructed = True
            raise RuntimeError("HttpxClient should not be constructed!")

        monkeypatch.setattr("testbed.load.client.HttpxClient.__init__", bomb_init)

        result = main(["--base-url", "http://127.0.0.1:8000", "--duration-s", "10"])
        captured = capsys.readouterr()
        assert result == 1
        assert "runs only in the VM" in captured.err
        assert not client_constructed, "HttpxClient was constructed despite mount guard"

    def test_guard_is_what_stops_it(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """With the guard monkeypatched to pass, HttpxClient construction IS reached."""
        monkeypatch.setattr(
            "testbed.load.__main__.guard_from_settings",
            lambda: SandboxGuard(root=tmp_path, is_mount=lambda _: True),
        )

        def bomb_init(self: object, *args: object, **kwargs: object) -> None:
            raise RuntimeError("HttpxClient construction reached!")

        monkeypatch.setattr("testbed.load.client.HttpxClient.__init__", bomb_init)

        with pytest.raises(RuntimeError, match="HttpxClient construction reached"):
            main(["--base-url", "http://127.0.0.1:8000", "--duration-s", "10"])
