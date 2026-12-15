"""Tests for the T4 live-recording smoke runner (using fake transports)."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from mendro.config.loader import load_policy
from mendro.config.settings import LLMSettings
from mendro.evidence.fake import FakeEvidence
from mendro.models.clock import FakeClock
from mendro.models.enums import FaultType
from mendro.planners.llm_recorder import LLMGenerationResult
from mendro.planners.replay import ReplayPlanner
from mendro.planners.smoke_record import run_smoke_recording


class _FakeEmbed:
    def embed(self, texts: Sequence[str], *, model_tag: str) -> list[list[float]]:
        return [[1.0, 0.5, 0.25] for _ in texts]


class _FakeOllama:
    def generate(
        self,
        *,
        prompt: str,
        json_schema: dict[str, Any],
        model_tag: str,
        max_tokens: int,
        keep_alive: int | str,
    ) -> LLMGenerationResult:
        if "fault_type: disk_temp_files" in prompt or "fault_type: unknown" in prompt:
            payload = {"operation": "clear_temp", "target": "/sandbox/app/tmp"}
        elif "fault_type: disk_logs" in prompt:
            payload = {"operation": "rotate_logs", "target": "/sandbox/app/logs"}
        elif "fault_type: memory_leak" in prompt:
            payload = {"operation": "restart_application", "target": "shopapp.service"}
        elif "fault_type: service_down" in prompt:
            payload = {"operation": "restart_service", "target": "postgresql.service"}
        else:
            payload = {"operation": "rollback_config", "target": "/sandbox/app/config"}
        return LLMGenerationResult(
            raw_text=json.dumps(payload),
            model_name=model_tag,
            model_digest="sha256:fake",
        )


def test_run_smoke_recording_writes_all_six_fault_types_and_replays(tmp_path: Path) -> None:
    out_file = tmp_path / "mac_smoke.jsonl"
    rag_db = tmp_path / "rag.db"
    recorded = run_smoke_recording(
        output_path=out_file,
        rag_db_path=rag_db,
        policy=load_policy(),
        settings=LLMSettings(),
        ollama_transport=_FakeOllama(),
        embed_transport=_FakeEmbed(),
        clock=FakeClock(1700001000.0),
    )
    assert len(recorded) == len(FaultType)
    assert out_file.is_file()

    # Every line must be valid for ReplayPlanner.from_jsonl
    replay = ReplayPlanner.from_jsonl(out_file)
    for ft in FaultType:
        assert replay.plan(ft, FakeEvidence({})) is not None
