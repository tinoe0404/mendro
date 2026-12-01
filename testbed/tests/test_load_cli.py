"""CLI tests: --help, missing --duration-s, non-loopback URL, mount guard,
summary output, error-rate exit code, --tick-s flag, calibration runbook.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from testbed.load.__main__ import main
from testbed.load.runner import RunSummary, compute_error_rate, format_summary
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


# ── Summary functions ──────────────────────────────────────────────


class TestComputeErrorRate:
    """compute_error_rate returns errors / total_sent, 0.0 when nothing sent."""

    def test_normal(self) -> None:
        s = RunSummary(
            steps=10,
            sent_by_kind={"read": 50, "write": 30, "sale": 20},
            errors=5,
            expected_rejections=3,
            clamped_steps=1,
        )
        rate = compute_error_rate(s)
        assert rate == pytest.approx(5 / 100)

    def test_zero_sent(self) -> None:
        s = RunSummary(
            steps=0,
            sent_by_kind={},
            errors=0,
            expected_rejections=0,
            clamped_steps=0,
        )
        assert compute_error_rate(s) == 0.0

    def test_all_errors(self) -> None:
        s = RunSummary(
            steps=5,
            sent_by_kind={"read": 10},
            errors=10,
            expected_rejections=0,
            clamped_steps=0,
        )
        assert compute_error_rate(s) == pytest.approx(1.0)


class TestFormatSummary:
    """format_summary produces stable key: value lines."""

    def _make_summary(self) -> RunSummary:
        return RunSummary(
            steps=10,
            sent_by_kind={"write": 30, "read": 50, "sale": 20},
            errors=5,
            expected_rejections=3,
            clamped_steps=1,
            late_steps=2,
            workers=4,
            elapsed_s=10.0,
        )

    def test_contains_all_keys(self) -> None:
        text = format_summary(self._make_summary())
        assert "steps: 10" in text
        assert "total_sent: 100" in text
        assert "errors: 5" in text
        assert "expected_rejections: 3" in text
        assert "clamped_steps: 1" in text
        assert "late_steps: 2" in text
        assert "workers: 4" in text
        assert "achieved_rps: 10.00" in text

    def test_keys_order_stable(self) -> None:
        """New keys append after error_rate in stable order."""
        text = format_summary(self._make_summary())
        lines = [
            line.split(":")[0].strip()
            for line in text.splitlines()
            if not line.startswith("  ")
        ]
        expected_prefix = [
            "steps",
            "total_sent",
            "sent_by_kind",
            "success_count",
            "errors",
            "expected_rejections",
            "clamped_steps",
            "error_rate",
            "late_steps",
            "workers",
            "achieved_rps",
        ]
        assert lines == expected_prefix

    def test_success_count(self) -> None:
        """success = total_sent - errors - expected_rejections."""
        text = format_summary(self._make_summary())
        # 100 - 5 - 3 = 92
        assert "success_count: 92" in text

    def test_error_rate_format(self) -> None:
        text = format_summary(self._make_summary())
        assert "error_rate: 5.00%" in text

    def test_sent_by_kind_sorted(self) -> None:
        """sent_by_kind keys appear in sorted order."""
        text = format_summary(self._make_summary())
        lines = text.splitlines()
        kind_lines = [l for l in lines if l.startswith("  ")]
        # Sorted: read, sale, write
        assert len(kind_lines) == 3
        assert "read" in kind_lines[0]
        assert "sale" in kind_lines[1]
        assert "write" in kind_lines[2]

    def test_zero_sent_error_rate(self) -> None:
        s = RunSummary(
            steps=0,
            sent_by_kind={},
            errors=0,
            expected_rejections=0,
            clamped_steps=0,
            late_steps=0,
            workers=1,
            elapsed_s=0.0,
        )
        text = format_summary(s)
        assert "error_rate: 0.00%" in text
        assert "total_sent: 0" in text
        assert "achieved_rps: 0.00" in text


# ── Exit code from error rate ──────────────────────────────────────


def _pass_guard(tmp_path: Path) -> SandboxGuard:
    """Return a monkeypatch-ready guard that passes."""
    return SandboxGuard(root=tmp_path, is_mount=lambda _: True)


class TestMainExitCode:
    """main() returns non-zero when error rate > 50%."""

    def _run_main_with_summary(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        summary: RunSummary,
        capsys: pytest.CaptureFixture[str],
        extra_argv: list[str] | None = None,
    ) -> tuple[int, str]:
        """Wire up main() with a fake runner that returns the given summary."""
        monkeypatch.setattr(
            "testbed.load.__main__.guard_from_settings",
            lambda: SandboxGuard(root=tmp_path, is_mount=lambda _: True),
        )

        # Fake HttpxClient: no-op init and close
        monkeypatch.setattr(
            "testbed.load.__main__.HttpxClient",
            type(
                "FakeClient",
                (),
                {
                    "__init__": lambda self, *a, **kw: None,
                    "request": lambda self, *a, **kw: None,
                    "close": lambda self: None,
                },
            ),
        )

        # Fake LoadRunner: no-op setup, returns canned summary
        class FakeRunner:
            def __init__(self, **kwargs: object) -> None:
                pass

            def setup(self) -> list[int]:
                return []

            def run(self, **kwargs: object) -> RunSummary:
                return summary

            def stop(self) -> None:
                pass

        monkeypatch.setattr("testbed.load.__main__.LoadRunner", FakeRunner)

        argv = ["--duration-s", "10"]
        if extra_argv:
            argv.extend(extra_argv)
        rc = main(argv)
        out = capsys.readouterr().out
        return rc, out

    def test_low_error_rate_exits_zero(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        summary = RunSummary(
            steps=10,
            sent_by_kind={"read": 100},
            errors=2,
            expected_rejections=0,
            clamped_steps=0,
        )
        rc, out = self._run_main_with_summary(monkeypatch, tmp_path, summary, capsys)
        assert rc == 0
        assert "steps: 10" in out

    def test_high_error_rate_exits_nonzero(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        summary = RunSummary(
            steps=5,
            sent_by_kind={"read": 10},
            errors=8,
            expected_rejections=0,
            clamped_steps=0,
        )
        rc, out = self._run_main_with_summary(monkeypatch, tmp_path, summary, capsys)
        assert rc == 1
        assert "steps: 5" in out

    def test_exactly_50_pct_exits_zero(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        summary = RunSummary(
            steps=5,
            sent_by_kind={"read": 10},
            errors=5,
            expected_rejections=0,
            clamped_steps=0,
        )
        rc, _out = self._run_main_with_summary(monkeypatch, tmp_path, summary, capsys)
        assert rc == 0

    def test_zero_sent_exits_zero(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        summary = RunSummary(
            steps=0,
            sent_by_kind={},
            errors=0,
            expected_rejections=0,
            clamped_steps=0,
        )
        rc, _out = self._run_main_with_summary(monkeypatch, tmp_path, summary, capsys)
        assert rc == 0


# ── --tick-s flag ──────────────────────────────────────────────────


class TestTickSFlag:
    """--tick-s is accepted and wired to LoadRunner."""

    def test_tick_s_passed_to_runner(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        monkeypatch.setattr(
            "testbed.load.__main__.guard_from_settings",
            lambda: SandboxGuard(root=tmp_path, is_mount=lambda _: True),
        )

        monkeypatch.setattr(
            "testbed.load.__main__.HttpxClient",
            type(
                "FakeClient",
                (),
                {
                    "__init__": lambda self, *a, **kw: None,
                    "request": lambda self, *a, **kw: None,
                    "close": lambda self: None,
                },
            ),
        )

        captured_tick: list[float] = []

        class CapturingRunner:
            def __init__(self, **kwargs: object) -> None:
                tick_val = kwargs.get("tick_s", -1)
                captured_tick.append(float(tick_val))  # type: ignore[arg-type]

            def setup(self) -> list[int]:
                return []

            def run(self, **kwargs: object) -> RunSummary:
                return RunSummary(
                    steps=0,
                    sent_by_kind={},
                    errors=0,
                    expected_rejections=0,
                    clamped_steps=0,
                )

            def stop(self) -> None:
                pass

        monkeypatch.setattr("testbed.load.__main__.LoadRunner", CapturingRunner)

        main(["--duration-s", "10", "--tick-s", "0.5"])
        assert captured_tick == [0.5]


# ── --workers flag and defaults ────────────────────────────────────


class TestWorkersFlag:
    """--workers flag validation and CLI defaults."""

    def test_workers_zero_exits_nonzero_before_guard(self) -> None:
        """--workers 0 exits non-zero without touching mount guard or client."""

        # Note: no monkeypatching of guard_from_settings, meaning if it ran the guard,
        # it would execute guard logic. But even if guard were to bomb:
        def bomb_guard() -> None:
            raise RuntimeError("Guard should not be called!")

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("testbed.load.__main__.guard_from_settings", bomb_guard)
            rc = main(["--duration-s", "10", "--workers", "0"])
            assert rc != 0

    def test_workers_nine_exits_nonzero_before_guard(self) -> None:
        """--workers 9 exits non-zero without touching mount guard or client."""

        def bomb_guard() -> None:
            raise RuntimeError("Guard should not be called!")

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("testbed.load.__main__.guard_from_settings", bomb_guard)
            rc = main(["--duration-s", "10", "--workers", "9"])
            assert rc != 0

    def test_defaults_workers_four_and_tick_quarter(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        """Default arguments: workers=4, tick_s=0.25."""
        monkeypatch.setattr(
            "testbed.load.__main__.guard_from_settings",
            lambda: SandboxGuard(root=tmp_path, is_mount=lambda _: True),
        )

        monkeypatch.setattr(
            "testbed.load.__main__.HttpxClient",
            type(
                "FakeClient",
                (),
                {
                    "__init__": lambda self, *a, **kw: None,
                    "request": lambda self, *a, **kw: None,
                    "close": lambda self: None,
                },
            ),
        )

        captured_kwargs: dict[str, Any] = {}

        class CapturingRunner:
            def __init__(self, **kwargs: object) -> None:
                captured_kwargs.update(kwargs)

            def setup(self) -> list[int]:
                return []

            def run(self, **kwargs: object) -> RunSummary:
                return RunSummary(
                    steps=0,
                    sent_by_kind={},
                    errors=0,
                    expected_rejections=0,
                    clamped_steps=0,
                )

            def stop(self) -> None:
                pass

        monkeypatch.setattr("testbed.load.__main__.LoadRunner", CapturingRunner)

        main(["--duration-s", "10"])
        assert captured_kwargs.get("tick_s") == 0.25
        executor = captured_kwargs.get("executor")
        assert executor is not None
        assert executor.workers == 4


# ── Calibration runbook ────────────────────────────────────────────

_RUNBOOK = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "runbooks"
    / "v1-4d-load-calibration.md"
)


class TestCalibrationRunbook:
    """docs/runbooks/v1-4d-load-calibration.md structure and content."""

    def test_exists(self) -> None:
        assert _RUNBOOK.is_file(), f"Missing runbook: {_RUNBOOK}"

    def test_no_systemctl_enable(self) -> None:
        text = _RUNBOOK.read_text()
        assert "systemctl enable" not in text

    def test_no_trailing_hash_on_commands(self) -> None:
        text = _RUNBOOK.read_text()
        in_code = False
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("```"):
                in_code = not in_code
                continue
            if in_code and stripped and stripped.endswith("#"):
                pytest.fail(f"Trailing # on command line: {stripped!r}")

    def test_contains_rates(self) -> None:
        text = _RUNBOOK.read_text()
        for rate in ("50", "100", "200"):
            assert rate in text, f"Missing rate {rate}"

    def test_contains_vmstat(self) -> None:
        text = _RUNBOOK.read_text()
        assert "vmstat 5 24" in text

    def test_results_labelled_vm(self) -> None:
        text = _RUNBOOK.read_text()
        assert "VM output" in text or "pasted by developer" in text


# ── Recalibration runbook ──────────────────────────────────────────

_RECAL_RUNBOOK = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "runbooks"
    / "v1-4e-load-recalibration.md"
)


class TestRecalibrationRunbook:
    """docs/runbooks/v1-4e-load-recalibration.md structure and content."""

    def test_exists(self) -> None:
        assert _RECAL_RUNBOOK.is_file(), f"Missing runbook: {_RECAL_RUNBOOK}"

    def test_no_systemctl_enable(self) -> None:
        text = _RECAL_RUNBOOK.read_text()
        assert "systemctl enable" not in text

    def test_no_trailing_hash_on_commands(self) -> None:
        text = _RECAL_RUNBOOK.read_text()
        in_code = False
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("```"):
                in_code = not in_code
                continue
            if in_code and stripped and stripped.endswith("#"):
                pytest.fail(f"Trailing # on command line: {stripped!r}")

    def test_contains_rates(self) -> None:
        text = _RECAL_RUNBOOK.read_text()
        for rate in ("50", "100", "150"):
            assert rate in text, f"Missing rate {rate}"

    def test_contains_workers_and_vmstat(self) -> None:
        text = _RECAL_RUNBOOK.read_text()
        assert "--workers 4" in text
        assert "vmstat 5 24" in text

    def test_results_labelled_vm(self) -> None:
        text = _RECAL_RUNBOOK.read_text()
        assert "VM output" in text or "pasted by developer" in text
