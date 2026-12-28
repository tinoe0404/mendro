"""Task C tests (tests first) for measure, verifier.live, and llm_detector_probe."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from mendro.config.loader import load_policy
from mendro.config.settings import VerifierSettings
from mendro.models.core import Sample
from mendro.models.enums import FaultType, Verdict


def _sample(
    *,
    ts: float = 100.0,
    cpu_pct: float = 20.0,
    ram_pct: float = 10.0,
    disk_pct: float = 53.0,
    disk_growth: float = 0.0,
    llm_running: bool = False,
) -> Sample:
    return Sample(
        timestamp=ts,
        cpu_pct=cpu_pct,
        ram_pct=ram_pct,
        disk_pct=disk_pct,
        disk_growth_pct_per_min=disk_growth,
        net_kbps=1.0,
        during_incident=False,
        llm_running=llm_running,
    )


def test_measure_cli_passes_settings_to_linux_evidence_and_summarizes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from mendro.verifier import measure

    captured: dict[str, Any] = {}

    class SpyLinuxEvidence:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

        def process_info(self, name: str) -> dict[str, Any]:
            return {"name": name, "ram_pct": 14.5}

        def service_state(self, name: str) -> dict[str, Any]:
            return {"name": name, "active_state": "active", "connections": 3}

    custom = VerifierSettings(space_margin_bytes=123456, busy_connection_threshold=42)
    monkeypatch.setattr(measure, "LinuxEvidenceSource", SpyLinuxEvidence)
    rc = measure.main(
        ["--unit", "shopapp.service", "--samples", "2", "--interval-s", "0"],
        verifier_settings=custom,
        sleeper=lambda _s: None,
        total_ram_bytes=12 * 1024**3,
    )
    assert rc == 0
    assert captured["space_margin_bytes"] == 123456
    assert captured["busy_connection_threshold"] == 42

    payload = json.loads(capsys.readouterr().out)
    assert payload["unit"] == "shopapp.service"
    assert len(payload["samples"]) == 2
    assert payload["summary"]["ram_pct"]["max"] == 14.5
    assert payload["summary"]["connections"]["max"] == 3


def test_live_verifier_cli_passes_settings_and_blocks_healthy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from mendro.verifier import live

    captured: dict[str, Any] = {}

    class SpyLinuxEvidence:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

        def metrics(self) -> Sample:
            return _sample(cpu_pct=26.8, disk_pct=53.3, disk_growth=0.0)

        def service_state(self, name: str) -> dict[str, Any]:
            return {"name": name, "active_state": "active", "busy": False}

        def resolve_path(self, path: str) -> str:
            return path

        def path_info(self, path: str) -> dict[str, Any]:
            return {
                "path": path,
                "exists": True,
                "size_bytes": 100,
                "quarantine_writable": True,
                "archive_space_free": True,
            }

        def backup_info(self, path: str) -> dict[str, Any]:
            return {"exists": True, "checksum_matches": True}

        def process_info(self, name: str) -> dict[str, Any]:
            return {"name": name, "ram_pct": 1.5}

        def config_info(self, path: str) -> dict[str, Any]:
            return {"path": path, "valid": True, "errors": []}

    custom = VerifierSettings(space_margin_bytes=999999, busy_connection_threshold=33)
    monkeypatch.setattr(live, "LinuxEvidenceSource", SpyLinuxEvidence)
    rc = live.main(
        ["--disk-path", "/sandbox", "--check-healthy"],
        verifier_settings=custom,
        metrics_provider=lambda: _sample(disk_pct=53.3, disk_growth=0.0),
        total_ram_bytes=12 * 1024**3,
    )
    assert rc == 0
    assert captured["space_margin_bytes"] == 999999
    assert captured["busy_connection_threshold"] == 33

    payload = json.loads(capsys.readouterr().out)
    assert len(payload["results"]) == 5
    assert all(item["verdict"] == Verdict.BLOCK.value for item in payload["results"])


def test_live_verifier_cli_approves_valid_fault(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from mendro.verifier import live

    class SpyLinuxEvidence:
        def __init__(self, **kwargs: Any) -> None:
            pass

        def metrics(self) -> Sample:
            return _sample(disk_pct=92.0, disk_growth=0.5)

        def service_state(self, name: str) -> dict[str, Any]:
            return {"name": name, "active_state": "inactive", "busy": False}

        def resolve_path(self, path: str) -> str:
            return path

        def path_info(self, path: str) -> dict[str, Any]:
            return {
                "path": path,
                "exists": True,
                "size_bytes": 100,
                "quarantine_writable": True,
                "archive_space_free": True,
            }

        def backup_info(self, path: str) -> dict[str, Any]:
            return {"exists": True, "checksum_matches": True}

        def process_info(self, name: str) -> dict[str, Any]:
            return {"name": name, "ram_pct": 85.0}

        def config_info(self, path: str) -> dict[str, Any]:
            return {"path": path, "valid": False, "errors": ["bad"]}

    monkeypatch.setattr(live, "LinuxEvidenceSource", SpyLinuxEvidence)
    rc = live.main(
        ["--disk-path", "/sandbox", "--fault", FaultType.DISK_TEMP_FILES.value],
        metrics_provider=lambda: _sample(disk_pct=92.0, disk_growth=0.5),
        total_ram_bytes=12 * 1024**3,
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"] == Verdict.APPROVE.value
    assert payload["evidence_source"] == "linux_verifier"


def test_llm_detector_probe_background_sampling_scores_verifier_and_reuse(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import time

    from mendro import llm_detector_probe
    from mendro.detector.types import DetectionMode
    from mendro.planners.llm_recorder import LLMGenerationResult

    calls: list[dict[str, Any]] = []

    class SlowFakeTransport:
        def __init__(self) -> None:
            self.unloaded = 0

        def unload(self, model_tag: str) -> bool:
            self.unloaded += 1
            return True

        def generate(
            self,
            *,
            prompt: str,
            json_schema: dict[str, Any],
            model_tag: str,
            max_tokens: int,
            keep_alive: int | str,
        ) -> LLMGenerationResult:
            calls.append({"prompt": prompt, "keep_alive": keep_alive})
            if len(calls) == 1:
                time.sleep(0.12)  # slow cold inference; background thread samples multiple times
            return LLMGenerationResult(
                raw_text=json.dumps(
                    {
                        "operation": "restart_application",
                        "target": "shopapp.service",
                        "parameters": {},
                    }
                ),
                model_name="qwen2.5:3b",
                model_digest="sha256:test",
            )

    transport = SlowFakeTransport()
    db_path = tmp_path / "probe.db"
    policy = load_policy()
    rc = llm_detector_probe.main(
        [
            "--db-path",
            str(db_path),
            "--disk-path",
            str(tmp_path),
            "--model-tag",
            "qwen2.5:3b",
            "--interval-s",
            "0.02",
            "--min-train-samples",
            "100",
            "--max-train-samples",
            "120",
            "--warm-runs",
            "3",
            "--post-samples",
            "5",
        ],
        policy=policy,
        transport=transport,
        reader_factory=lambda _disk: _FakeReader(),
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "pass"
    assert payload["mode"] == DetectionMode.MODEL.value
    assert payload["train_samples"] >= 100
    assert payload["llm_running_samples"] >= 2
    assert payload["during_incident_llm"] == 0
    assert payload["post_llm_samples"] == 5
    assert payload["during_incident_post_llm"] == 0
    assert payload["verifier_verdict_during_llm"] == Verdict.DEFER.value
    assert isinstance(payload["lower_threshold"], float)
    assert isinstance(payload["upper_threshold"], float)
    assert isinstance(payload["max_score_llm"], float)
    assert isinstance(payload["max_score_post_llm"], float)
    # 1 cold (unloaded first) + 3 warm runs using real structured prompt builder
    assert transport.unloaded == 1
    assert len(calls) == 4
    assert "allowed_operations:" in calls[0]["prompt"]
    assert "numeric_metrics:" in calls[0]["prompt"]

    # Reuse DB skips collection
    calls.clear()
    rc2 = llm_detector_probe.main(
        [
            "--db-path",
            str(db_path),
            "--disk-path",
            str(tmp_path),
            "--model-tag",
            "qwen2.5:3b",
            "--interval-s",
            "0.02",
            "--min-train-samples",
            "100",
            "--warm-runs",
            "1",
            "--post-samples",
            "2",
            "--reuse-db",
        ],
        policy=policy,
        transport=transport,
        reader_factory=lambda _disk: _FakeReader(),
    )
    assert rc2 == 0
    payload2 = json.loads(capsys.readouterr().out)
    assert payload2["reused_db"] is True


def test_llm_detector_probe_catches_model_error_and_returns_inconclusive(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from mendro import llm_detector_probe
    from mendro.planners.llm_recorder import LLMGenerationResult

    class FailingTransport:
        def generate(
            self,
            *,
            prompt: str,
            json_schema: dict[str, Any],
            model_tag: str,
            max_tokens: int,
            keep_alive: int | str,
        ) -> LLMGenerationResult:
            raise TimeoutError("ollama timed out")

    db_path = tmp_path / "err_probe.db"
    rc = llm_detector_probe.main(
        [
            "--db-path",
            str(db_path),
            "--disk-path",
            str(tmp_path),
            "--model-tag",
            "qwen2.5:3b",
            "--interval-s",
            "0.01",
            "--min-train-samples",
            "100",
            "--warm-runs",
            "1",
            "--post-samples",
            "2",
        ],
        policy=load_policy(),
        transport=FailingTransport(),
        reader_factory=lambda _disk: _FakeReader(),
    )
    assert rc != 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "inconclusive"
    assert payload["errors"]


def test_live_verifier_computes_real_disk_growth_and_approves_below_90_pct(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from mendro.collector.ports import RawReading
    from mendro.models.clock import FakeClock
    from mendro.verifier import live

    clock = FakeClock(1000.0)
    # 55% -> 56.2% -> 57.4% -> 58.6% over 3 x 30s = 2.4 %/min (>= 2.0 %/min), all below 90%
    readings = iter(
        [
            RawReading(cpu_pct=20.0, ram_pct=20.0, disk_pct=55.0, net_bytes_total=0),
            RawReading(cpu_pct=20.0, ram_pct=20.0, disk_pct=56.2, net_bytes_total=1000),
            RawReading(cpu_pct=20.0, ram_pct=20.0, disk_pct=57.4, net_bytes_total=2000),
            RawReading(cpu_pct=20.0, ram_pct=20.0, disk_pct=58.6, net_bytes_total=3000),
        ]
    )

    class _RampReader:
        def prime(self) -> None:
            pass

        def read(self) -> RawReading:
            return next(readings)

    class SpyLinuxEvidence:
        def __init__(self, **kwargs: Any) -> None:
            self._metrics_provider = kwargs["metrics_provider"]

        def metrics(self) -> Sample:
            sample: Sample = self._metrics_provider()
            return sample

        def service_state(self, name: str) -> dict[str, Any]:
            return {"name": name, "active_state": "active", "busy": False}

        def resolve_path(self, path: str) -> str:
            return path

        def path_info(self, path: str) -> dict[str, Any]:
            return {
                "path": path,
                "exists": True,
                "size_bytes": 100,
                "quarantine_writable": True,
                "archive_space_free": True,
            }

        def backup_info(self, path: str) -> dict[str, Any]:
            return {"exists": True, "checksum_matches": True}

        def process_info(self, name: str) -> dict[str, Any]:
            return {"name": name, "ram_pct": 1.5}

        def config_info(self, path: str) -> dict[str, Any]:
            return {"path": path, "valid": True, "errors": []}

    def _advance(_s: float) -> None:
        clock.advance(30.0)

    monkeypatch.setattr(live, "LinuxEvidenceSource", SpyLinuxEvidence)
    rc = live.main(
        [
            "--disk-path",
            "/sandbox",
            "--fault",
            FaultType.DISK_TEMP_FILES.value,
            "--warmup-samples",
            "3",
            "--warmup-interval-s",
            "30",
        ],
        reader=_RampReader(),
        clock=clock,
        sleeper=_advance,
        total_ram_bytes=12 * 1024**3,
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"] == Verdict.APPROVE.value
    assert payload["disk_pct"] < 90.0
    assert payload["disk_growth_pct_per_min"] >= 2.0


class _FakeReader:
    def __init__(self) -> None:
        self._tick = 0

    def prime(self) -> None:
        pass

    def read(self) -> Any:
        from mendro.collector.ports import RawReading

        self._tick += 1
        return RawReading(
            cpu_pct=25.0 + (self._tick % 3) * 0.5,
            ram_pct=5.0 + (self._tick % 2) * 0.1,
            disk_pct=53.0,
            net_bytes_total=1000 * self._tick,
        )


@pytest.mark.parametrize(
    "module",
    ["mendro.verifier.measure", "mendro.verifier.live", "mendro.llm_detector_probe"],
)
def test_cli_help_exits_zero(module: str) -> None:
    env = {**os.environ, "PYTHONPATH": "src"}
    proc = subprocess.run(
        ["../.venv/bin/python", "-m", module, "--help"],
        cwd=Path(__file__).resolve().parents[2],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "usage:" in proc.stdout.lower()
