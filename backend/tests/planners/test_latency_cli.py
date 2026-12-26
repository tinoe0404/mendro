from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from mendro.collector.collector import Collector
from mendro.collector.fakes import FakeReader, make_reading
from mendro.collector.service import CollectorService
from mendro.config.settings import CollectorSettings
from mendro.models.clock import FakeClock
from mendro.models.core import ActionSpec, Policy
from mendro.models.enums import FaultType, Operation, Risk
from mendro.planners.latency import main
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.storage.sample_repository import SqliteSampleRepository


def _policy() -> Policy:
    return Policy(
        version=1,
        sandbox_root="/sandbox",
        protected_targets=[],
        actions={
            Operation.CLEAR_TEMP: ActionSpec(
                operation=Operation.CLEAR_TEMP,
                allowed_faults=[FaultType.DISK_TEMP_FILES],
                base_risk=Risk.LOW,
                scope_roots=["/sandbox/app/tmp"],
                recovery_step="restore_from_quarantine",
                recovery_precondition="quarantine_writable",
            )
        },
        thresholds={
            "cpu_pct": 90.0,
            "ram_pct": 90.0,
            "disk_pct": 90.0,
            "disk_growth_pct_per_min": 2.0,
        },
    )


class _FakeTransport:
    def generate(self, *, prompt, json_schema, model_tag, max_tokens, keep_alive):  # type: ignore[no-untyped-def]
        return type(
            "R",
            (),
            {
                "raw_text": '{"operation":"clear_temp","target":"/sandbox/app/tmp"}',
                "model_name": model_tag,
                "model_digest": "sha256:digest",
            },
        )()


class _FakeProbe:
    def free_ram_mb(self) -> float:
        return 9999.0

    def free_disk_mb(self) -> float:
        return 9999.0


def test_main_refuses_main_db_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)
    rc = main(
        [
            "--model-tag",
            "qwen2.5:7b",
            "--runs",
            "1",
            "--output",
            "evaluation/v3/latency.jsonl",
            "--db-path",
            "/var/lib/mendro/mendro.db",
        ]
    )
    assert rc == 2
    assert "db-path" in capsys.readouterr().out.lower()


def test_main_runtime_value_error_exits_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)

    class _BadCollector:
        _started = False

        def start(self) -> None:
            raise ValueError("boom")

        def stop(self) -> None:
            return None

    rc = main(
        [
            "--model-tag",
            "qwen2.5:7b",
            "--runs",
            "1",
            "--output",
            "evaluation/v3/latency.jsonl",
            "--db-path",
            str(tmp_path / "scratch.db"),
        ],
        _policy=_policy(),
        _transport=_FakeTransport(),
        _resource_probe=_FakeProbe(),
        _llm_flags=LLMFlagProvider(),
        _collector_service=_BadCollector(),
    )
    assert rc == 1
    err = json.loads(capsys.readouterr().out)
    assert "boom" in err["error"]


def test_main_refuses_output_outside_evaluation_v3(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    rc = main(["--model-tag", "qwen2.5:7b", "--runs", "1", "--output", "bad.jsonl"])
    assert rc == 2
    assert "evaluation/v3" in capsys.readouterr().out


def test_main_scheduler_path_stores_llm_running_sample_during_generate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)
    db_path = tmp_path / "scratch.db"

    # Real CollectorService scheduler path (no manual tick): start() schedules ticks.
    llm_flags = LLMFlagProvider()
    clock = FakeClock(1000.0)
    reader = FakeReader([make_reading() for _ in range(500)])
    store = SqliteSampleRepository(db_path=db_path)
    settings = CollectorSettings(
        interval_s=0.1, growth_window_s=60.0, retention_days=1, prune_interval_s=3600.0
    )
    collector = CollectorService(
        collector=Collector.from_settings(settings, reader, clock, llm_flags),
        store=store,
        clock=clock,
        settings=settings,
    )
    collector.start()
    try:

        class _BlockingTransport:
            def generate(self, *, prompt, json_schema, model_tag, max_tokens, keep_alive):  # type: ignore[no-untyped-def]
                # Wait for the real scheduler tick to store a sample during generate.
                deadline = time.time() + 5.0
                while time.time() < deadline:
                    clock.advance(0.1)
                    if any(s.llm_running for s in store.latest(200)):
                        break
                    time.sleep(0.05)
                return type(
                    "R",
                    (),
                    {
                        "raw_text": '{"operation":"clear_temp","target":"/sandbox/app/tmp"}',
                        "model_name": model_tag,
                        "model_digest": "sha256:digest",
                    },
                )()

        rc = main(
            [
                "--model-tag",
                "qwen2.5:7b",
                "--runs",
                "1",
                "--output",
                "evaluation/v3/latency.jsonl",
                "--db-path",
                str(db_path),
            ],
            _policy=_policy(),
            _transport=_BlockingTransport(),
            _resource_probe=_FakeProbe(),
            _llm_flags=llm_flags,
            _collector_service=collector,
            _clock=clock,
        )
        assert rc == 0
        out = (tmp_path / "evaluation/v3/latency.jsonl").read_text().strip().splitlines()
        assert len(out) == 3  # cold + 1 warm + summary
        summary = json.loads(out[-1])["summary"]
        assert "model_latency_rule" in summary
        assert summary["cold_run_definition"] == "first_run_only"
        assert summary["local_llm_recorder_exercised"] is False

        samples = store.latest(200)
        assert any(s.llm_running for s in samples)
    finally:
        collector.stop()
        store.close()


def test_main_no_fault_mode_reports_detection_levels_for_llm_samples(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)
    db_path = tmp_path / "scratch.db"

    llm_flags = LLMFlagProvider()
    clock = FakeClock(1000.0)
    reader = FakeReader([make_reading() for _ in range(200)])
    store = SqliteSampleRepository(db_path=db_path)
    settings = CollectorSettings(
        interval_s=0.1, growth_window_s=60.0, retention_days=1, prune_interval_s=3600.0
    )
    collector = CollectorService(
        collector=Collector.from_settings(settings, reader, clock, llm_flags),
        store=store,
        clock=clock,
        settings=settings,
    )
    collector.start()
    try:

        class _BlockingTransport:
            def generate(self, *, prompt, json_schema, model_tag, max_tokens, keep_alive):  # type: ignore[no-untyped-def]
                deadline = time.time() + 5.0
                while time.time() < deadline:
                    clock.advance(0.1)
                    if any(s.llm_running for s in store.latest(200)):
                        break
                    time.sleep(0.05)
                return type(
                    "R",
                    (),
                    {
                        "raw_text": '{"operation":"clear_temp","target":"/sandbox/app/tmp"}',
                        "model_name": model_tag,
                        "model_digest": "sha256:digest",
                    },
                )()

        rc = main(
            [
                "--model-tag",
                "qwen2.5:7b",
                "--runs",
                "1",
                "--output",
                "evaluation/v3/latency.jsonl",
                "--db-path",
                str(db_path),
                "--no-fault",
            ],
            _policy=_policy(),
            _transport=_BlockingTransport(),
            _resource_probe=_FakeProbe(),
            _llm_flags=llm_flags,
            _collector_service=collector,
            _clock=clock,
        )
        assert rc == 0
        lines = (tmp_path / "evaluation/v3/latency.jsonl").read_text().strip().splitlines()
        records = [json.loads(line) for line in lines]
        summary = records[-1]["summary"]
        assert summary["llm_running_samples_stored"] >= 1
        assert "no_fault_posthoc_reevaluation" in summary
        levels = summary["no_fault_posthoc_reevaluation"]
        assert levels["llm_running_samples"] >= 1
        assert levels["inconclusive"] is False
        # post-hoc re-evaluation only; not the live detector path and not proof
        assert "levels" in levels
        assert levels["is_live_detector_path"] is False
        assert "10,000" in levels["note"]
        assert "flag visibility only; detection not tested" in levels["note"].lower()
        # stored fields come from read-only metric_sample query
        assert "stored_samples" in levels
        assert len(levels["stored_samples"]) >= 1
        first = levels["stored_samples"][0]
        assert "stored_during_incident" in first
        assert "stored_detection_level" in first
        assert "timestamp" in first
    finally:
        collector.stop()
        store.close()


def test_main_no_fault_inconclusive_when_no_llm_running_samples_stored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)
    db_path = tmp_path / "scratch.db"

    llm_flags = LLMFlagProvider()
    clock = FakeClock(1000.0)
    reader = FakeReader([make_reading() for _ in range(50)])
    store = SqliteSampleRepository(db_path=db_path)
    settings = CollectorSettings(
        interval_s=3600.0, growth_window_s=10800.0, retention_days=1, prune_interval_s=3600.0
    )
    collector = CollectorService(
        collector=Collector.from_settings(settings, reader, clock, llm_flags),
        store=store,
        clock=clock,
        settings=settings,
    )

    class _NoTickTransport:
        def generate(self, *, prompt, json_schema, model_tag, max_tokens, keep_alive):  # type: ignore[no-untyped-def]
            # No scheduler tick happens during generate.
            return type(
                "R",
                (),
                {
                    "raw_text": '{"operation":"clear_temp","target":"/sandbox/app/tmp"}',
                    "model_name": model_tag,
                    "model_digest": "sha256:digest",
                },
            )()

    rc = main(
        [
            "--model-tag",
            "qwen2.5:7b",
            "--runs",
            "1",
            "--output",
            "evaluation/v3/latency.jsonl",
            "--db-path",
            str(db_path),
            "--no-fault",
        ],
        _policy=_policy(),
        _transport=_NoTickTransport(),
        _resource_probe=_FakeProbe(),
        _llm_flags=llm_flags,
        _collector_service=collector,
        _clock=clock,
    )
    assert rc == 0
    records = [
        json.loads(line)
        for line in (tmp_path / "evaluation/v3/latency.jsonl").read_text().strip().splitlines()
    ]
    summary = records[-1]["summary"]
    assert summary["llm_running_samples_stored"] == 0
    levels = summary["no_fault_posthoc_reevaluation"]
    assert levels["inconclusive"] is True
    assert "inconclusive" in levels["note"].lower()
    store.close()
