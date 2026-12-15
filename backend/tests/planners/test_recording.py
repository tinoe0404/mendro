"""Tests for T4 JSONL plan recording, sidecar spilling, and ReplayPlanner round-trip."""

import json
from pathlib import Path

import pytest

from mendro.evidence.fake import FakeEvidence
from mendro.models.clock import FakeClock
from mendro.models.core import FixPlan
from mendro.models.enums import FaultType, Operation, PlanSource
from mendro.planners.recording import (
    PlanRecorderWriter,
    RecordedPlanEntry,
    RecordingError,
    read_sidecar_prompts,
)
from mendro.planners.replay import (
    MAX_REPLAY_FILE_BYTES,
    MAX_REPLAY_LINE_BYTES,
    PlanOrigin,
    ReplayPlanner,
)


def _sample_plan() -> FixPlan:
    return FixPlan(
        operation=Operation.CLEAR_TEMP,
        target="/sandbox/app/tmp",
        parameters={},
        fault_type=FaultType.DISK_TEMP_FILES,
        source=PlanSource.LLM,
        attempt=1,
    )


def test_writer_records_inline_jsonl_and_roundtrips_with_replay_planner(tmp_path: Path) -> None:
    out_file = tmp_path / "recorded.jsonl"
    writer = PlanRecorderWriter(clock=FakeClock(1700000123.0))
    entry = RecordedPlanEntry(
        plan=_sample_plan(),
        model_name="qwen2.5:7b",
        model_digest="sha256:deadbeef",
        backend="local",
        prompt="fault_type: disk_temp_files",
        evidence={"metrics": {"disk_pct": 93.0}},
        timestamp=writer.now(),
    )
    written = writer.write_record(entry, out_file)
    assert written.prompt == "fault_type: disk_temp_files"
    assert written.prompt_ref is None
    assert written.platform == "macos"

    planner = ReplayPlanner.from_jsonl(out_file)
    loaded = planner.plan_entry(FaultType.DISK_TEMP_FILES, FakeEvidence({}))
    assert loaded is not None
    assert loaded.origin == PlanOrigin.RECORDED
    assert loaded.plan.operation == Operation.CLEAR_TEMP


def test_writer_spills_oversized_prompt_to_sidecar_and_validates_readback(tmp_path: Path) -> None:
    out_file = tmp_path / "recorded.jsonl"
    writer = PlanRecorderWriter(clock=FakeClock(1700000200.0))
    # Prompt fits in sidecar (< MAX_REPLAY_LINE_BYTES) but with evidence pushes main line over.
    big_prompt = "p" * (MAX_REPLAY_LINE_BYTES - 1200)
    big_evidence = {"notes": "e" * 1500}
    entry = RecordedPlanEntry(
        plan=_sample_plan(),
        model_name="qwen2.5:7b",
        model_digest="sha256:deadbeef",
        backend="local",
        prompt=big_prompt,
        evidence=big_evidence,
        timestamp=writer.now(),
    )
    written = writer.write_record(entry, out_file)
    assert written.prompt is None
    assert written.prompt_ref is not None

    sidecar_path = out_file.with_suffix(".prompts.jsonl")
    assert sidecar_path.is_file()
    prompts = read_sidecar_prompts(sidecar_path)
    assert prompts[written.prompt_ref] == big_prompt

    # Main file remains readable by ReplayPlanner.
    planner = ReplayPlanner.from_jsonl(out_file)
    assert planner.plan(FaultType.DISK_TEMP_FILES, FakeEvidence({})) is not None


def test_writer_fails_loudly_if_line_still_exceeds_max_after_spill(tmp_path: Path) -> None:
    out_file = tmp_path / "recorded.jsonl"
    writer = PlanRecorderWriter(clock=FakeClock(1700000300.0))
    entry = RecordedPlanEntry(
        plan=_sample_plan(),
        model_name="qwen2.5:7b",
        model_digest="sha256:deadbeef",
        backend="local",
        prompt="short prompt",
        evidence={"huge": "x" * MAX_REPLAY_LINE_BYTES},
        timestamp=writer.now(),
    )
    with pytest.raises(RecordingError, match="MAX_REPLAY_LINE_BYTES"):
        writer.write_record(entry, out_file)
    assert not out_file.exists()


@pytest.mark.parametrize(
    ("content", "match"),
    [
        ("not-json\n", "Malformed JSON"),
        (json.dumps(["list"]) + "\n", "Expected JSON object"),
        (json.dumps({"prompt_ref": "r1"}) + "\n", "Invalid sidecar entry"),
        ("x" * (MAX_REPLAY_LINE_BYTES + 1) + "\n", "exceeds max line size"),
    ],
)
def test_read_sidecar_prompts_enforces_size_caps_and_pydantic_validation(
    tmp_path: Path,
    content: str,
    match: str,
) -> None:
    sidecar = tmp_path / "bad.prompts.jsonl"
    sidecar.write_text(content, encoding="utf-8")
    with pytest.raises(RecordingError, match=match):
        read_sidecar_prompts(sidecar)


def test_read_sidecar_prompts_enforces_max_file_size(tmp_path: Path) -> None:
    sidecar = tmp_path / "huge.prompts.jsonl"
    sidecar.write_bytes(b"a" * (MAX_REPLAY_FILE_BYTES + 1))
    with pytest.raises(RecordingError, match="exceeds max file size"):
        read_sidecar_prompts(sidecar)


def test_local_llm_recorder_writes_jsonl_when_writer_configured(tmp_path: Path) -> None:
    from mendro.config.settings import LLMSettings
    from mendro.models.core import ActionSpec, Policy
    from mendro.models.enums import Risk
    from mendro.planners.llm_recorder import LLMGenerationResult, LocalLLMRecorder

    class _Transport:
        def generate(
            self,
            *,
            prompt: str,
            json_schema: dict[str, object],
            model_tag: str,
            max_tokens: int,
            keep_alive: int | str,
        ) -> LLMGenerationResult:
            return LLMGenerationResult(
                raw_text=json.dumps({"operation": "clear_temp", "target": "/sandbox/app/tmp"}),
                model_name="qwen2.5:7b",
                model_digest="sha256:cafe1234",
            )

    policy = Policy(
        version=1,
        protected_targets=["/sandbox/db/**"],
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
        thresholds={"disk_pct": 90.0},
    )
    out_file = tmp_path / "plans.jsonl"
    writer = PlanRecorderWriter(clock=FakeClock(1700000400.0))
    recorder = LocalLLMRecorder(
        settings=LLMSettings(),
        policy=policy,
        transport=_Transport(),
        writer=writer,
        output_path=out_file,
    )
    evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 10.0,
                "ram_pct": 20.0,
                "disk_pct": 95.0,
                "disk_growth_pct_per_min": 2.0,
                "net_kbps": 1.0,
                "during_incident": True,
                "llm_running": False,
            }
        }
    )
    plan = recorder.plan(FaultType.DISK_TEMP_FILES, evidence)
    assert plan is not None
    raw = json.loads(out_file.read_text(encoding="utf-8").strip())
    assert raw["origin"] == "recorded"
    assert raw["model_name"] == "qwen2.5:7b"
    assert raw["model_digest"] == "sha256:cafe1234"
    assert raw["backend"] == "local"
    assert raw["platform"] == "macos"
    assert raw["timestamp"] == 1700000400.0


def test_writer_and_sidecar_additional_error_paths(tmp_path: Path) -> None:
    writer = PlanRecorderWriter(clock=FakeClock(1700000600.0))

    # Prompt is None so no spill possible; oversized evidence triggers _append_bounded_line error.
    no_prompt_huge = RecordedPlanEntry(
        plan=_sample_plan(),
        model_name="qwen2.5:7b",
        backend="local",
        prompt=None,
        evidence={"huge": "x" * MAX_REPLAY_LINE_BYTES},
        timestamp=writer.now(),
    )
    with pytest.raises(RecordingError, match="MAX_REPLAY_LINE_BYTES"):
        writer.write_record(no_prompt_huge, tmp_path / "no_prompt.jsonl")

    # Existing file near MAX_REPLAY_FILE_BYTES causes write_record to fail cleanly.
    near_full = tmp_path / "near_full.jsonl"
    near_full.write_bytes(b"a" * (MAX_REPLAY_FILE_BYTES - 10))
    small_entry = RecordedPlanEntry(
        plan=_sample_plan(),
        model_name="qwen2.5:7b",
        backend="local",
        prompt="ok",
        evidence={},
        timestamp=writer.now(),
    )
    with pytest.raises(RecordingError, match="MAX_REPLAY_FILE_BYTES"):
        writer.write_record(small_entry, near_full)

    with pytest.raises(RecordingError, match="not found"):
        read_sidecar_prompts(tmp_path / "missing.prompts.jsonl")

    blank_sidecar = tmp_path / "blank.prompts.jsonl"
    blank_sidecar.write_text(
        "\n" + json.dumps({"prompt_ref": "r1", "prompt": "hello"}) + "\n\n",
        encoding="utf-8",
    )
    assert read_sidecar_prompts(blank_sidecar) == {"r1": "hello"}
