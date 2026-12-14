"""Tests for mendro.livecheck CLI, heartbeat log parser, CSV output, and 0012 verdicts."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from mendro.collector.fakes import make_sample
from mendro.config.loader import DEFAULT_POLICY_PATH
from mendro.detector.criteria import (
    CARVE_OUT_FAULTS,
    EPISODE_MAX_ATTEMPTS,
    EPISODE_MIN_DETECTED,
    EPISODE_TARGET_VALID,
    LEARNING_MIN_HOURS,
    LEARNING_MIN_SAMPLES,
    SOAK_MAX_READY_18H,
    SOAK_WINDOW_HOURS,
)
from mendro.livecheck import main, parse_heartbeat_log
from mendro.storage.sample_repository import SqliteSampleRepository

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_POLICY = DEFAULT_POLICY_PATH
_HEARTBEAT_DOC = _REPO_ROOT / "docs" / "heartbeat_format.md"


def _write_label(
    labels_dir: Path,
    run_id: str,
    fault_type: str,
    onset_ts: float,
    end_ts: float | None,
    *,
    abort_ts: float | None = None,
) -> None:
    params: dict[str, int | float] = {"rate": 10}
    if abort_ts is not None:
        params["abort_ts"] = abort_ts
    payload: dict[str, Any] = {
        "schema_version": 1,
        "run_id": run_id,
        "fault_type": fault_type,
        "mode": "accelerated",
        "onset_ts": onset_ts,
        "end_ts": end_ts,
        "params": params,
    }
    (labels_dir / f"{run_id}.json").write_text(json.dumps(payload), encoding="utf-8")


def _add_baseline(
    repo: SqliteSampleRepository,
    onset_ts: float,
    *,
    step_s: float = 5.0,
    cold_start_at_onset: bool = False,
    dirty_at: float | None = None,
) -> None:
    ts = onset_ts - 620.0
    while ts < onset_ts:
        is_last = ts + step_s >= onset_ts
        score: float | None = None if (cold_start_at_onset and is_last) else 0.2
        is_dirty = dirty_at is not None and any(
            abs(ts - (dirty_at + k * step_s)) < 1e-6 for k in range(3)
        )
        level = 2 if is_dirty else 0
        if level == 2:
            score = 0.95
        sample = make_sample(timestamp=ts, cpu_pct=25.0, ram_pct=10.0, disk_pct=50.0)
        repo.add(sample)
        repo.write_detection(ts, score, level)
        ts += step_s


def _add_fault_window(
    repo: SqliteSampleRepository,
    onset_ts: float,
    end_ts: float,
    *,
    detect: bool,
    by_limit: bool = False,
    clear_after: bool = True,
    step_s: float = 5.0,
) -> None:
    ts = onset_ts
    while ts < end_ts:
        cpu = 95.0 if (detect and by_limit) else 25.0
        level = 2 if detect else 0
        score = 0.95 if detect else 0.2
        sample = make_sample(timestamp=ts, cpu_pct=cpu, ram_pct=10.0, disk_pct=50.0)
        repo.add(sample)
        repo.write_detection(ts, score, level)
        ts += step_s
    if clear_after:
        for offset in (0.0, 5.0, 10.0, 15.0):
            c_ts = end_ts + offset
            sample = make_sample(timestamp=c_ts, cpu_pct=25.0, ram_pct=10.0, disk_pct=50.0)
            repo.add(sample)
            repo.write_detection(c_ts, 0.2, 0)


class TestCriteriaConstants:
    def test_confirmed_0012_constants(self) -> None:
        assert SOAK_MAX_READY_18H == 2
        assert SOAK_WINDOW_HOURS == 18.0
        assert LEARNING_MIN_HOURS == 6.0
        assert LEARNING_MIN_SAMPLES == 1000
        assert EPISODE_MIN_DETECTED == 4
        assert EPISODE_TARGET_VALID == 5
        assert EPISODE_MAX_ATTEMPTS == 8
        assert CARVE_OUT_FAULTS == ("config_error",)


class TestHeartbeatLogParser:
    def test_parses_example_line_from_contract_doc(self) -> None:
        doc = _HEARTBEAT_DOC.read_text(encoding="utf-8")
        example = next(
            line.strip() for line in doc.splitlines() if line.strip().startswith("ts=1733090400.0")
        )
        summary = parse_heartbeat_log([f"2026-12-03 INFO mendro.run.heartbeat: {example}"])
        assert summary.lines_parsed == 1
        assert summary.max_collect_failures == 0
        assert summary.retrain_ok == 1
        assert summary.retrain_starved_after_first == 0
        assert summary.stability_ok is True

    def test_detects_retrain_starvation_after_first_retrain(self) -> None:
        lines = [
            "ts=100.0 samples=10 mode=cold_start incident=none collect_failures=0 "
            "retrain_ok=0 retrain_insufficient=0 retrain_starved=1 last_trained=none",
            "ts=200.0 samples=20 mode=model incident=none collect_failures=0 "
            "retrain_ok=1 retrain_insufficient=0 retrain_starved=1 last_trained=200.0",
            "ts=260.0 samples=30 mode=model incident=none collect_failures=0 "
            "retrain_ok=1 retrain_insufficient=0 retrain_starved=2 last_trained=200.0",
        ]
        summary = parse_heartbeat_log(lines)
        assert summary.lines_parsed == 3
        assert summary.retrain_starved_after_first == 1
        assert summary.stability_ok is False


class TestLivecheckCLI:
    def test_all_episode_outcomes_csv_and_0012_carve_out(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db_path = tmp_path / "mendro.db"
        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        out_csv = tmp_path / "results.csv"

        repo = SqliteSampleRepository(db_path)
        soak_start = 1000.0
        # 18h soak with 0 false READY
        for t in (1000.0, 1005.0, 65800.0):
            repo.add(make_sample(timestamp=t, cpu_pct=25.0, ram_pct=10.0, disk_pct=50.0))
            repo.write_detection(t, 0.2, 0)

        # Episode 1: disk_temp_files detected by MODEL, cleared
        _add_baseline(repo, 70000.0)
        _add_fault_window(repo, 70000.0, 70060.0, detect=True, by_limit=False, clear_after=True)
        _write_label(labels_dir, "ep_model", "disk_temp_files", 70000.0, 70060.0)

        # Episode 2: disk_logs detected by LIMIT, cleared
        _add_baseline(repo, 72000.0)
        _add_fault_window(repo, 72000.0, 72060.0, detect=True, by_limit=True, clear_after=True)
        _write_label(labels_dir, "ep_limit", "disk_logs", 72000.0, 72060.0)

        # Episode 3: memory_leak missed (valid, no READY)
        _add_baseline(repo, 74000.0)
        _add_fault_window(repo, 74000.0, 74060.0, detect=False)
        _write_label(labels_dir, "ep_miss", "memory_leak", 74000.0, 74060.0)

        # Episode 4: service_down dirty baseline (rejected)
        _add_baseline(repo, 76000.0, dirty_at=75800.0)
        _add_fault_window(repo, 76000.0, 76060.0, detect=True)
        _write_label(labels_dir, "ep_dirty", "service_down", 76000.0, 76060.0)

        # Episode 5: service_down cold_start at onset (rejected)
        _add_baseline(repo, 78000.0, cold_start_at_onset=True)
        _add_fault_window(repo, 78005.0, 78060.0, detect=True)
        _write_label(labels_dir, "ep_cold", "service_down", 78000.0, 78060.0)

        # Episode 6: disk_temp_files aborted AFTER READY -> valid + detected
        _add_baseline(repo, 80000.0)
        _add_fault_window(repo, 80000.0, 80060.0, detect=True)
        _write_label(
            labels_dir, "ep_abort_after", "disk_temp_files", 80000.0, 80060.0, abort_ts=80050.0
        )

        # Episode 7: config_error aborted BEFORE READY -> valid + missed (0012 carve-out -> FINDING)
        _add_baseline(repo, 82000.0)
        _add_fault_window(repo, 82000.0, 82060.0, detect=True)
        _write_label(
            labels_dir, "ep_abort_before", "config_error", 82000.0, 82060.0, abort_ts=82002.0
        )

        # Episode 8: label with end_ts=null
        _add_baseline(repo, 84000.0)
        _add_fault_window(repo, 84000.0, 84030.0, detect=True, clear_after=True)
        _write_label(labels_dir, "ep_open_end", "disk_temp_files", 84000.0, None)

        # Episode 9: disk_logs detected by LIMIT, NOT cleared (end of stream)
        _add_baseline(repo, 86000.0)
        _add_fault_window(repo, 86000.0, 86060.0, detect=True, by_limit=True, clear_after=False)
        _write_label(labels_dir, "ep_limit_noclear", "disk_logs", 86000.0, 86060.0)

        repo.close()

        rc = main(
            [
                "--db",
                str(db_path),
                "--labels",
                str(labels_dir),
                "--soak-start",
                str(soak_start),
                "--out-csv",
                str(out_csv),
                "--policy",
                str(_DEFAULT_POLICY),
            ]
        )
        assert rc == 0
        out = capsys.readouterr().out

        assert str(_DEFAULT_POLICY) in out
        assert "not available from DB" in out
        assert "MANUAL" in out
        assert "grep" in out
        assert "MODEL" in out
        assert "LIMIT" in out
        assert "python -m testbed.episodes --only service_down:2" in out
        assert "FINDING" in out
        assert "FAIL" in out

        assert out_csv.exists()
        with out_csv.open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        by_id = {r["run_id"]: r for r in rows}
        assert by_id["ep_model"]["ready_source"] == "model"
        assert by_id["ep_model"]["cleared"] == "True"
        assert by_id["ep_limit"]["ready_source"] == "limit"
        assert by_id["ep_limit"]["cleared"] == "True"
        assert by_id["ep_limit_noclear"]["ready_source"] == "limit"
        assert by_id["ep_limit_noclear"]["cleared"] == "False"
        assert by_id["ep_miss"]["detected"] == "False"
        assert by_id["ep_dirty"]["valid"] == "False"
        assert by_id["ep_cold"]["valid"] == "False"
        assert by_id["ep_abort_after"]["aborted"] == "True"
        assert by_id["ep_abort_after"]["detected"] == "True"
        assert by_id["ep_abort_before"]["aborted"] == "True"
        assert by_id["ep_abort_before"]["detected"] == "False"
        assert by_id["ep_open_end"]["end_ts"] == ""

    def test_with_heartbeat_log_evaluates_stability(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db_path = tmp_path / "mendro.db"
        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        hb_log = tmp_path / "heartbeat.log"
        hb_log.write_text(
            "ts=1733090400.0 samples=1250 mode=model incident=none collect_failures=0 "
            "retrain_ok=1 retrain_insufficient=0 retrain_starved=0 last_trained=1733090340.0\n",
            encoding="utf-8",
        )
        repo = SqliteSampleRepository(db_path)
        repo.close()

        rc = main(
            [
                "--db",
                str(db_path),
                "--labels",
                str(labels_dir),
                "--soak-start",
                "1000.0",
                "--out-csv",
                str(tmp_path / "out.csv"),
                "--policy",
                str(_DEFAULT_POLICY),
                "--heartbeat-log",
                str(hb_log),
            ]
        )
        assert rc == 0
        out = capsys.readouterr().out
        assert "Stability" in out
        assert "PASS" in out

    def test_empty_db_and_missing_labels_folder(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db_path = tmp_path / "empty.db"
        repo = SqliteSampleRepository(db_path)
        repo.close()

        rc_missing_labels = main(
            [
                "--db",
                str(db_path),
                "--labels",
                str(tmp_path / "does_not_exist"),
                "--soak-start",
                "1000.0",
                "--out-csv",
                str(tmp_path / "out.csv"),
                "--policy",
                str(_DEFAULT_POLICY),
            ]
        )
        assert rc_missing_labels != 0

        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        rc_empty = main(
            [
                "--db",
                str(db_path),
                "--labels",
                str(labels_dir),
                "--soak-start",
                "1000.0",
                "--out-csv",
                str(tmp_path / "out.csv"),
                "--policy",
                str(_DEFAULT_POLICY),
            ]
        )
        assert rc_empty == 0
        out = capsys.readouterr().out
        assert "0.00" in out
        assert 'grep " ts="' in out
