from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mendro.evidence.fake import FakeEvidence
from mendro.models.clock import FakeClock
from mendro.models.core import ActionSpec, FixPlan, Policy
from mendro.models.enums import FaultType, Operation, Risk
from mendro.planners.live import LivePlanResult, _validate_record_path, main
from mendro.planners.llm_flags import LLMFlagProvider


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


def _fake_evidence() -> FakeEvidence:
    return FakeEvidence(
        {
            "metrics": {
                "timestamp": 0.0,
                "cpu_pct": 1.0,
                "ram_pct": 1.0,
                "disk_pct": 95.0,
                "disk_growth_pct_per_min": 5.0,
                "net_kbps": 0.0,
                "during_incident": True,
                "llm_running": False,
            },
            "paths": {
                "/sandbox/app/tmp": {
                    "path": "/sandbox/app/tmp",
                    "size_bytes": 1,
                    "exists": True,
                    "is_dir": True,
                }
            },
            "processes": {},
        }
    )


def _result(
    *,
    plan: FixPlan | None,
    errors: list[str] | None = None,
    plan_source: str | None = None,
    model_name: str | None = None,
    model_digest: str | None = None,
) -> LivePlanResult:
    return LivePlanResult(
        fault_type=FaultType.DISK_TEMP_FILES,
        plan=plan,
        evidence_source="linux_fresh_read",
        evidence_summary={
            "metrics": {"disk_pct": 95.0},
            "paths": {},
            "processes": {},
            "notes": "fresh",
        },
        tracker_states={"folder_growth_bytes_per_min": {}, "process_ram_rise_pct": {}},
        llm_running=False,
        timings_ms={"plan_ms": 1.0},
        errors=errors or [],
        plan_source=plan_source,
        model_name=model_name,
        model_digest=model_digest,
    )


def test_validate_record_path_allows_v3_and_recorded_plans(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)
    (tmp_path / "evaluation/recorded_plans").mkdir(parents=True)

    p1 = _validate_record_path(Path("evaluation/v3/plan.jsonl"))
    p2 = _validate_record_path(Path("evaluation/recorded_plans/plan.jsonl"))
    assert p1 == (tmp_path / "evaluation/v3/plan.jsonl").resolve()
    assert p2 == (tmp_path / "evaluation/recorded_plans/plan.jsonl").resolve()


def test_validate_record_path_rejects_outside_allowed_dirs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)
    try:
        _validate_record_path(Path("/tmp/evil.jsonl"))
    except ValueError as exc:
        assert "evaluation/v3" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_validate_record_path_rejects_non_jsonl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)
    try:
        _validate_record_path(Path("evaluation/v3/plan.json"))
    except ValueError as exc:
        assert ".jsonl" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_validate_record_path_rejects_prefix_escape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)
    try:
        _validate_record_path(Path("evaluation/v3_evil/plan.jsonl"))
    except ValueError as exc:
        assert "evaluation/v3" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_main_returns_2_for_invalid_record_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    rc = main(["--fault", "disk_temp_files", "--record", "/tmp/evil.jsonl"])
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert "error" in out


def test_main_returns_0_and_json_for_plan(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = FixPlan(
        fault_type=FaultType.DISK_TEMP_FILES,
        operation=Operation.CLEAR_TEMP,
        target="/sandbox/app/tmp",
        source="rule",
        confidence=1.0,
    )
    result = _result(plan=plan)

    def fake_run_live_plan(**kwargs: Any) -> LivePlanResult:
        return result

    def fake_build_live_evidence(policy: object, **kw: object) -> FakeEvidence:
        return _fake_evidence()

    def fake_load_policy(path: object = None) -> Policy:
        return _policy()

    rc = main(
        ["--fault", "disk_temp_files"],
        _run_live_plan=fake_run_live_plan,
        _build_live_evidence=fake_build_live_evidence,
        _load_policy=fake_load_policy,
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["fault_type"] == "disk_temp_files"
    assert payload["plan"]["operation"] == "clear_temp"
    assert payload["evidence_source"] == "linux_fresh_read"
    assert payload["llm_running"] is False
    assert "tracker_states" in payload
    assert "timings_ms" in payload
    assert "errors" in payload


def test_main_returns_3_when_no_plan(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    result = _result(plan=None)

    def fake_run_live_plan(**kwargs: Any) -> LivePlanResult:
        return result

    def fake_build_live_evidence(policy: object, **kw: object) -> FakeEvidence:
        return _fake_evidence()

    def fake_load_policy(path: object = None) -> Policy:
        return _policy()

    rc = main(
        ["--fault", "disk_temp_files"],
        _run_live_plan=fake_run_live_plan,
        _build_live_evidence=fake_build_live_evidence,
        _load_policy=fake_load_policy,
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 3
    payload = json.loads(capsys.readouterr().out)
    assert payload["plan"] is None


def test_validate_record_path_enforces_source_specific_roots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)
    (tmp_path / "evaluation/recorded_plans").mkdir(parents=True)

    # rule plans -> evaluation/v3 only
    _validate_record_path(Path("evaluation/v3/plan.jsonl"), plan_source="rule")
    with pytest.raises(ValueError):
        _validate_record_path(Path("evaluation/recorded_plans/plan.jsonl"), plan_source="rule")

    # llm plans -> evaluation/recorded_plans only
    _validate_record_path(Path("evaluation/recorded_plans/plan.jsonl"), plan_source="llm")
    with pytest.raises(ValueError):
        _validate_record_path(Path("evaluation/v3/plan.jsonl"), plan_source="llm")


def test_main_writes_record_only_under_allowed_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)
    plan = FixPlan(
        fault_type=FaultType.DISK_TEMP_FILES,
        operation=Operation.CLEAR_TEMP,
        target="/sandbox/app/tmp",
        source="rule",
        confidence=1.0,
    )
    result = _result(plan=plan, plan_source="rule")

    def fake_run_live_plan(**kwargs: Any) -> LivePlanResult:
        return result

    def fake_build_live_evidence(policy: object, **kw: object) -> FakeEvidence:
        return _fake_evidence()

    def fake_load_policy(path: object = None) -> Policy:
        return _policy()

    rc = main(
        ["--fault", "disk_temp_files", "--record", "evaluation/v3/plan.jsonl"],
        _run_live_plan=fake_run_live_plan,
        _build_live_evidence=fake_build_live_evidence,
        _load_policy=fake_load_policy,
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 0
    lines = (tmp_path / "evaluation/v3/plan.jsonl").read_text().strip().splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["plan"]["operation"] == "clear_temp"
    assert payload["origin"] == "recorded"
    assert payload["model_name"] == "rule"


def test_main_writes_llm_record_to_recorded_plans(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/recorded_plans").mkdir(parents=True)
    plan = FixPlan(
        fault_type=FaultType.DISK_TEMP_FILES,
        operation=Operation.CLEAR_TEMP,
        target="/sandbox/app/tmp",
        source="llm",
        confidence=0.9,
    )
    result = _result(
        plan=plan, plan_source="llm", model_name="qwen3:1.7b", model_digest="sha256:abc"
    )

    rc = main(
        ["--fault", "disk_temp_files", "--record", "evaluation/recorded_plans/plan.jsonl"],
        _run_live_plan=lambda **kwargs: result,
        _build_live_evidence=lambda policy, **kw: _fake_evidence(),
        _load_policy=lambda path=None: _policy(),
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 0
    payload = json.loads((tmp_path / "evaluation/recorded_plans/plan.jsonl").read_text().strip())
    assert payload["model_name"] == "qwen3:1.7b"
    assert payload["model_digest"] == "sha256:abc"
    assert payload["plan"]["source"] == "llm"


def test_main_rejects_rule_record_under_recorded_plans(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/recorded_plans").mkdir(parents=True)
    plan = FixPlan(
        fault_type=FaultType.DISK_TEMP_FILES,
        operation=Operation.CLEAR_TEMP,
        target="/sandbox/app/tmp",
        source="rule",
        confidence=1.0,
    )
    result = _result(plan=plan, plan_source="rule")

    rc = main(
        ["--fault", "disk_temp_files", "--record", "evaluation/recorded_plans/plan.jsonl"],
        _run_live_plan=lambda **kwargs: result,
        _build_live_evidence=lambda policy, **kw: _fake_evidence(),
        _load_policy=lambda path=None: _policy(),
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert "error" in out


def test_main_rejects_llm_record_under_v3_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation/v3").mkdir(parents=True)
    plan = FixPlan(
        fault_type=FaultType.DISK_TEMP_FILES,
        operation=Operation.CLEAR_TEMP,
        target="/sandbox/app/tmp",
        source="llm",
        confidence=0.9,
    )
    result = _result(plan=plan, plan_source="llm", model_name="qwen3:1.7b", model_digest="sha256:x")

    rc = main(
        ["--fault", "disk_temp_files", "--record", "evaluation/v3/plan.jsonl"],
        _run_live_plan=lambda **kwargs: result,
        _build_live_evidence=lambda policy, **kw: _fake_evidence(),
        _load_policy=lambda path=None: _policy(),
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert "error" in out


def test_main_returns_1_on_error_result(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    result = _result(plan=None, errors=["planner: boom"])

    def fake_run_live_plan(**kwargs: Any) -> LivePlanResult:
        return result

    def fake_build_live_evidence(policy: object, **kw: object) -> FakeEvidence:
        return _fake_evidence()

    def fake_load_policy(path: object = None) -> Policy:
        return _policy()

    rc = main(
        ["--fault", "disk_temp_files"],
        _run_live_plan=fake_run_live_plan,
        _build_live_evidence=fake_build_live_evidence,
        _load_policy=fake_load_policy,
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == ["planner: boom"]


def test_main_passes_disk_path_to_metrics_sampler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import mendro.planners.live as live_mod

    captured: dict[str, Any] = {}

    def fake_build_metrics_sampler(*, clock: Any, disk_path: str = "/") -> Any:
        captured["disk_path"] = disk_path
        return object()

    monkeypatch.setattr(live_mod, "build_live_metrics_sampler", fake_build_metrics_sampler)
    plan = FixPlan(
        fault_type=FaultType.DISK_TEMP_FILES,
        operation=Operation.CLEAR_TEMP,
        target="/sandbox/app/tmp",
        source="rule",
        confidence=1.0,
    )
    result = _result(plan=plan, plan_source="rule")
    rc = main(
        ["--fault", "disk_temp_files", "--disk-path", "/sandbox"],
        _run_live_plan=lambda **kwargs: result,
        _build_live_evidence=lambda policy, **kw: _fake_evidence(),
        _load_policy=lambda path=None: _policy(),
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 0
    assert captured["disk_path"] == "/sandbox"


def test_main_rejects_warmup_samples_below_2_exit_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = main(
        ["--fault", "disk_temp_files", "--warmup-samples", "1"],
        _run_live_plan=lambda **kwargs: _result(plan=None),
        _build_live_evidence=lambda policy, **kw: _fake_evidence(),
        _load_policy=lambda path=None: _policy(),
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 2
    err = json.loads(capsys.readouterr().out)["error"]
    assert "warmup" in err.lower()


def test_main_rejects_nonpositive_warmup_interval_exit_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = main(
        [
            "--fault",
            "disk_temp_files",
            "--warmup-samples",
            "2",
            "--warmup-interval-s",
            "0",
        ],
        _run_live_plan=lambda **kwargs: _result(plan=None),
        _build_live_evidence=lambda policy, **kw: _fake_evidence(),
        _load_policy=lambda path=None: _policy(),
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 2
    err = json.loads(capsys.readouterr().out)["error"]
    assert "warmup" in err.lower()


def test_main_passes_model_tag_to_run_live_plan() -> None:
    from mendro.config.settings import LLMSettings

    captured: dict[str, Any] = {}

    def fake_run_live_plan(**kwargs: Any) -> LivePlanResult:
        captured["settings"] = kwargs.get("settings")
        return _result(plan=None)

    rc = main(
        ["--fault", "unknown", "--model-tag", "qwen2.5:3b"],
        _run_live_plan=fake_run_live_plan,
        _build_live_evidence=lambda policy, **kw: _fake_evidence(),
        _load_policy=lambda path=None: _policy(),
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 3
    assert isinstance(captured["settings"], LLMSettings)
    assert captured["settings"].model_tag == "qwen2.5:3b"


@pytest.mark.parametrize("bad_tag", ["", "   "])
def test_main_rejects_empty_model_tag_exit_2(
    bad_tag: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = main(
        ["--fault", "unknown", "--model-tag", bad_tag],
        _run_live_plan=lambda **kwargs: _result(plan=None),
        _build_live_evidence=lambda policy, **kw: _fake_evidence(),
        _load_policy=lambda path=None: _policy(),
        _clock=FakeClock(0.0),
        _llm_flags=LLMFlagProvider(),
    )
    assert rc == 2
    err = json.loads(capsys.readouterr().out)["error"]
    assert "model_tag" in err.lower()
