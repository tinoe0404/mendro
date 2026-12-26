from __future__ import annotations

from mendro.models.core import ActionSpec, Policy
from mendro.models.enums import FaultType, Operation, Risk
from mendro.planners.latency import run_latency_probe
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


class _FakeTransport:
    def __init__(self) -> None:
        self.calls = 0
        self.unloads: list[str] = []
        self.keep_alives: list[object] = []

    def generate(self, *, prompt, json_schema, model_tag, max_tokens, keep_alive):  # type: ignore[no-untyped-def]
        self.calls += 1
        self.keep_alives.append(keep_alive)
        return type(
            "R",
            (),
            {
                "raw_text": '{"operation":"clear_temp","target":"/sandbox/app/tmp"}',
                "model_name": model_tag,
                "model_digest": "sha256:digest",
            },
        )()

    def unload(self, model_tag: str) -> bool:
        self.unloads.append(model_tag)
        return True


class _FakeProbe:
    def free_ram_mb(self) -> float:
        return 9999.0

    def free_disk_mb(self) -> float:
        return 9999.0


class _TimeoutTransport:
    def generate(self, **kwargs):  # type: ignore[no-untyped-def]
        raise TimeoutError("timed out")


class _MessageTimeoutTransport:
    def generate(self, **kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("timed out connecting to model")


class _HttpxTimeoutTransport:
    def generate(self, **kwargs):  # type: ignore[no-untyped-def]
        import httpx

        raise httpx.ReadTimeout("read timed out")


def test_run_latency_probe_reports_cold_then_warm_runs() -> None:
    flags = LLMFlagProvider()
    transport = _FakeTransport()

    result = run_latency_probe(
        model_tag="qwen2.5:7b",
        runs=2,
        policy=_policy(),
        llm_flags=flags,
        transport=transport,
        resource_probe=_FakeProbe(),
    )

    assert result.model_tag == "qwen2.5:7b"
    assert len(result.runs) == 3  # 1 cold + 2 warm
    assert result.runs[0].kind == "cold"
    assert result.runs[1].kind == "warm"
    assert result.runs[2].kind == "warm"
    assert all(r.fault_type == "disk_temp_files" for r in result.runs)
    assert all(r.accepted for r in result.runs)
    assert all(r.model_digest == "sha256:digest" for r in result.runs)
    assert all(r.llm_running_during_run is True for r in result.runs)
    assert flags.llm_running() is False
    assert result.summary["median_warm_total_ms"] is not None
    assert "rule_7b" not in result.summary
    rule = result.summary["model_latency_rule"]
    assert rule["model_tag"] == "qwen2.5:7b"
    assert result.summary["fault_type_measured"] == "disk_temp_files"
    assert result.summary["cold_run_definition"] == "first_run_only"
    assert result.summary["local_llm_recorder_exercised"] is False
    assert result.summary["prompt_mode"] == "minimal_no_rag"
    assert "no RAG" in result.summary["prompt_note"]
    # unload once before cold run and once at probe end
    assert transport.unloads == ["qwen2.5:7b", "qwen2.5:7b"]
    # all runs use positive keep_alive (named setting)
    assert transport.keep_alives == ["10m", "10m", "10m"]
    assert result.summary["unload"]["attempted"] is True
    assert result.summary["unload"]["ok"] is True


def test_run_latency_probe_records_timeout_distinctly() -> None:
    flags = LLMFlagProvider()
    result = run_latency_probe(
        model_tag="qwen2.5:7b",
        runs=1,
        policy=_policy(),
        llm_flags=flags,
        transport=_TimeoutTransport(),
        resource_probe=_FakeProbe(),
    )

    assert result.runs[0].accepted is False
    assert result.runs[0].timed_out is True
    assert result.runs[0].rejected_reason is not None
    rule = result.summary["model_latency_rule"]
    assert rule["passes_rule"] is False
    assert rule["inconclusive"] is True
    assert "inconclusive" in rule["note"].lower()


def test_run_latency_probe_timeout_detection_by_exception_type_only() -> None:
    flags = LLMFlagProvider()
    result = run_latency_probe(
        model_tag="qwen2.5:7b",
        runs=1,
        policy=_policy(),
        llm_flags=flags,
        transport=_MessageTimeoutTransport(),
        resource_probe=_FakeProbe(),
    )
    assert result.runs[0].timed_out is False
    assert result.runs[0].rejected_reason is not None
    assert "timeout" not in (result.runs[0].rejected_reason or "").split(":", 1)[0]

    result2 = run_latency_probe(
        model_tag="qwen2.5:7b",
        runs=1,
        policy=_policy(),
        llm_flags=flags,
        transport=_HttpxTimeoutTransport(),
        resource_probe=_FakeProbe(),
    )
    assert result2.runs[0].timed_out is True
