"""Tests for the offline post-hoc frozen-model V2 diagnostic."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mendro.config.settings import DetectorSettings  # noqa: E402
from mendro.models.core import Sample  # noqa: E402
from mendro.storage.sample_repository import SqliteSampleRepository  # noqa: E402


def _make_sample(
    ts: float,
    *,
    cpu: float = 25.0,
    ram: float = 4.5,
    disk: float = 53.0,
    growth: float = 0.0,
    net: float = 0.1,
    during_incident: bool = False,
    llm_running: bool = False,
) -> Sample:
    return Sample(
        timestamp=ts,
        cpu_pct=cpu,
        ram_pct=ram,
        disk_pct=disk,
        disk_growth_pct_per_min=growth,
        net_kbps=net,
        during_incident=during_incident,
        llm_running=llm_running,
    )


def _write_label(
    labels_dir: Path,
    run_id: str,
    fault_type: str,
    onset_ts: float,
    end_ts: float,
) -> None:
    payload = {
        "schema_version": 1,
        "run_id": run_id,
        "fault_type": fault_type,
        "mode": "accelerated",
        "onset_ts": onset_ts,
        "end_ts": end_ts,
        "params": {},
    }
    (labels_dir / f"{run_id}.json").write_text(json.dumps(payload), encoding="utf-8")


def test_posthoc_diagnostic_trains_frozen_model_and_detects_fault(tmp_path: Path) -> None:
    """Frozen model trained on learning window detects an episode missed by live scores."""
    from evaluation.v2_posthoc_diagnostic import format_report, run_posthoc_diagnostic

    db_path = tmp_path / "mendro.db"
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir()
    policy_path = REPO_ROOT / "backend" / "src" / "mendro" / "config" / "policy.yaml"

    repo = SqliteSampleRepository(db_path)
    soak_start = 12_000.0
    # 1600 learning samples (ts 4000..11995, step 5s) with mild variation
    for i in range(1600):
        ts = 4000.0 + i * 5.0
        s = _make_sample(
            ts,
            cpu=25.0 + 3.0 * math.sin(i * 0.13),
            ram=4.2 + 0.5 * math.cos(i * 0.07),
            disk=53.0 + 0.1 * math.sin(i * 0.03),
            growth=0.0,
            net=0.1,
        )
        repo.add(s)
        repo.write_detection(ts, 0.0, 0)

    # Flagged sample in learning window must be excluded (drops 1800s margin = 360 samples)
    repo.add(_make_sample(11997.0, cpu=99.0, during_incident=True))
    repo.write_detection(11997.0, 0.5, 2)

    # Pre-episode soak (12000..13000)
    for i in range(200):
        ts = soak_start + i * 5.0
        s = _make_sample(ts, cpu=25.0, ram=4.2, disk=53.1)
        repo.add(s)
        repo.write_detection(ts, 0.0, 0)

    # Episode (11000..11300): live DB recorded level 0 (missed due to hypothetical retrain),
    # but disk_growth=1.2 is anomalous relative to frozen learning baseline (still < 2.0 limit).
    onset = 13_000.0
    end = 13_300.0
    for i in range(60):
        ts = onset + i * 5.0
        s = _make_sample(ts, cpu=60.0, ram=25.0, disk=75.0 + i * 0.1, growth=1.5)
        repo.add(s)
        repo.write_detection(ts, 0.0, 0)

    _write_label(labels_dir, "disk_logs-11000", "disk_logs", onset, end)

    report = run_posthoc_diagnostic(
        db_path=db_path,
        labels_dir=labels_dir,
        policy_path=policy_path,
        soak_start_ts=soak_start,
        settings=DetectorSettings(),
    )

    assert report.learning_clean_samples == 1240
    assert report.frozen_summary["disk_logs"].valid == 1
    assert report.frozen_summary["disk_logs"].detected == 1
    assert report.live_summary["disk_logs"].valid == 1
    assert report.live_summary["disk_logs"].detected == 0
    text = format_report(report)
    assert "POST-HOC DIAGNOSTIC, not the live result" in text


def test_posthoc_diagnostic_raises_on_insufficient_learning_samples(tmp_path: Path) -> None:
    """Refuses to fit when fewer than min_train_samples clean learning samples exist."""
    from evaluation.v2_posthoc_diagnostic import run_posthoc_diagnostic

    db_path = tmp_path / "mendro.db"
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir()
    policy_path = REPO_ROOT / "backend" / "src" / "mendro" / "config" / "policy.yaml"

    repo = SqliteSampleRepository(db_path)
    for i in range(10):
        ts = 1000.0 + i * 5.0
        repo.add(_make_sample(ts))
        repo.write_detection(ts, 0.0, 0)

    with pytest.raises(ValueError, match="clean learning samples"):
        run_posthoc_diagnostic(
            db_path=db_path,
            labels_dir=labels_dir,
            policy_path=policy_path,
            soak_start_ts=2000.0,
            settings=DetectorSettings(),
        )
