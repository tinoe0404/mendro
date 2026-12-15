"""Tests for Ollama client, structured prompt, untrusted output validation, and direct mode."""

import json
from typing import Any

import httpx
import pytest

from mendro.config.settings import LLMSettings
from mendro.evidence.fake import FakeEvidence
from mendro.models.core import ActionSpec, FixPlan, Policy
from mendro.models.enums import FaultType, Operation, PlanSource, Risk
from mendro.planners.llm_recorder import (
    HttpOllamaTransport,
    LLMGenerationResult,
    LLMRecorderError,
    LocalLLMRecorder,
    OllamaTransport,
    build_structured_prompt,
    validate_untrusted_plan,
)


def _test_policy() -> Policy:
    return Policy(
        version=1,
        protected_targets=["/sandbox/db/**", "/etc/**"],
        actions={
            Operation.CLEAR_TEMP: ActionSpec(
                operation=Operation.CLEAR_TEMP,
                allowed_faults=[FaultType.DISK_TEMP_FILES],
                base_risk=Risk.LOW,
                scope_roots=["/sandbox/app/tmp"],
                recovery_step="restore_from_quarantine",
                recovery_precondition="quarantine_writable",
            ),
            Operation.ROTATE_LOGS: ActionSpec(
                operation=Operation.ROTATE_LOGS,
                allowed_faults=[FaultType.DISK_LOGS],
                base_risk=Risk.LOW,
                scope_roots=["/sandbox/app/logs"],
                recovery_step="restore_from_archive",
                recovery_precondition="archive_space_free",
            ),
            Operation.RESTART_APPLICATION: ActionSpec(
                operation=Operation.RESTART_APPLICATION,
                allowed_faults=[FaultType.MEMORY_LEAK],
                base_risk=Risk.MEDIUM,
                scope_roots=["shopapp.service"],
                recovery_step="restart_previous_state",
                recovery_precondition="unit_known",
            ),
            Operation.RESTART_SERVICE: ActionSpec(
                operation=Operation.RESTART_SERVICE,
                allowed_faults=[FaultType.SERVICE_DOWN],
                base_risk=Risk.MEDIUM,
                scope_roots=["postgresql.service"],
                recovery_step="restart_again_or_report",
                recovery_precondition="unit_known",
            ),
            Operation.ROLLBACK_CONFIG: ActionSpec(
                operation=Operation.ROLLBACK_CONFIG,
                allowed_faults=[FaultType.CONFIG_ERROR],
                base_risk=Risk.LOW,
                scope_roots=["/sandbox/app/config"],
                recovery_step="restore_current_copy",
                recovery_precondition="previous_version_checksum_ok",
            ),
        },
        thresholds={"disk_pct": 90.0, "ram_pct": 90.0, "cpu_pct": 90.0},
    )


class FakeOllamaTransport:
    """Fake OllamaTransport returning preconfigured JSON text."""

    def __init__(self, response_text: str, *, digest: str = "sha256:abc123") -> None:
        self.response_text = response_text
        self.digest = digest
        self.calls: list[dict[str, Any]] = []

    def generate(
        self,
        *,
        prompt: str,
        json_schema: dict[str, Any],
        model_tag: str,
        max_tokens: int,
        keep_alive: int | str,
    ) -> LLMGenerationResult:
        self.calls.append(
            {
                "prompt": prompt,
                "json_schema": json_schema,
                "model_tag": model_tag,
                "max_tokens": max_tokens,
                "keep_alive": keep_alive,
            }
        )
        return LLMGenerationResult(
            raw_text=self.response_text,
            model_name=model_tag,
            model_digest=self.digest,
        )


def test_structured_prompt_excludes_raw_logs_and_non_numeric_fields() -> None:
    evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 12.0,
                "ram_pct": 42.0,
                "disk_pct": 94.5,
                "disk_growth_pct_per_min": 2.5,
                "net_kbps": 10.0,
                "during_incident": True,
                "llm_running": False,
                "raw_log_line": "SECRET_TOKEN=xyz123 /etc/shadow",
                "file_contents": "db_password=hunter2",
            }
        }
    )
    prompt, summary = build_structured_prompt(FaultType.DISK_TEMP_FILES, evidence, _test_policy())
    assert "SECRET_TOKEN" not in prompt
    assert "hunter2" not in prompt
    assert "/etc/shadow" not in prompt
    assert "94.5" in prompt
    assert "/sandbox/app/tmp" in prompt
    assert summary["metrics"] == {
        "cpu_pct": 12.0,
        "ram_pct": 42.0,
        "disk_pct": 94.5,
        "disk_growth_pct_per_min": 2.5,
        "net_kbps": 10.0,
    }


def test_validate_untrusted_plan_stamps_source_and_fault_type() -> None:
    # LLM attempts to spoof source="rule" and fault_type="service_down".
    raw = json.dumps(
        {
            "operation": "clear_temp",
            "target": "/sandbox/app/tmp",
            "parameters": {},
            "fault_type": "service_down",
            "source": "rule",
            "attempt": 1,
        }
    )
    plan = validate_untrusted_plan(raw, fault_type=FaultType.DISK_TEMP_FILES, policy=_test_policy())
    assert plan.operation == Operation.CLEAR_TEMP
    assert plan.target == "/sandbox/app/tmp"
    assert plan.source == PlanSource.LLM
    assert plan.fault_type == FaultType.DISK_TEMP_FILES


@pytest.mark.parametrize(
    "bad_payload",
    [
        json.dumps({"operation": "delete_database", "target": "/sandbox/db"}),
        json.dumps({"operation": "clear_temp", "target": "/sandbox/db"}),
        json.dumps({"operation": "clear_temp", "target": "/sandbox/app/tmp/../db"}),
        json.dumps({"operation": "rotate_logs", "target": "/var/log"}),
        json.dumps({"operation": "restart_service", "target": "sshd.service"}),
        "{not-json",
    ],
)
def test_validate_untrusted_plan_rejects_bad_operation_or_out_of_scope_target(
    bad_payload: str,
) -> None:
    with pytest.raises(LLMRecorderError):
        validate_untrusted_plan(bad_payload, fault_type=FaultType.UNKNOWN, policy=_test_policy())


def test_local_llm_recorder_direct_mode_produces_validated_plan() -> None:
    transport = FakeOllamaTransport(
        json.dumps(
            {
                "operation": "restart_application",
                "target": "shopapp.service",
                "parameters": {},
                "fault_type": "unknown",
                "source": "rule",
                "attempt": 1,
            }
        )
    )
    assert isinstance(transport, OllamaTransport)

    recorder = LocalLLMRecorder(
        settings=LLMSettings(),
        policy=_test_policy(),
        transport=transport,
    )
    evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 30.0,
                "ram_pct": 92.0,
                "disk_pct": 40.0,
                "disk_growth_pct_per_min": 0.0,
                "net_kbps": 5.0,
                "during_incident": True,
                "llm_running": False,
            }
        }
    )
    plan = recorder.plan(FaultType.MEMORY_LEAK, evidence)
    assert isinstance(plan, FixPlan)
    assert plan.operation == Operation.RESTART_APPLICATION
    assert plan.source == PlanSource.LLM
    assert plan.fault_type == FaultType.MEMORY_LEAK
    assert len(transport.calls) == 1
    assert transport.calls[0]["max_tokens"] == 100


def test_http_ollama_transport_calls_loopback_and_enforces_size_cap() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/generate":
            body = json.loads(request.content.decode("utf-8"))
            assert body["model"] == "qwen2.5:7b"
            assert body["stream"] is False
            assert body["options"]["num_predict"] == 100
            return httpx.Response(200, json={"response": '{"operation":"clear_temp"}'})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"digest": "sha256:deadbeef"})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    transport = HttpOllamaTransport(settings=LLMSettings(), client=client)
    res = transport.generate(
        prompt="test",
        json_schema={"type": "object"},
        model_tag="qwen2.5:7b",
        max_tokens=100,
        keep_alive=0,
    )
    assert res.raw_text == '{"operation":"clear_temp"}'
    assert res.model_digest == "sha256:deadbeef"

    big_client = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(200, text="x" * 200))
    )
    with pytest.raises(LLMRecorderError, match="max_response_bytes"):
        HttpOllamaTransport(
            settings=LLMSettings(max_response_bytes=64),
            client=big_client,
        ).generate(
            prompt="test",
            json_schema={"type": "object"},
            model_tag="qwen2.5:7b",
            max_tokens=100,
            keep_alive=0,
        )


def test_http_ollama_transport_error_paths_digest_cache_and_close() -> None:
    show_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal show_calls
        if request.url.path == "/api/generate":
            return httpx.Response(200, json={"response": '{"operation":"clear_temp"}'})
        if request.url.path == "/api/show":
            show_calls += 1
            raise httpx.ConnectError("show failed")
        return httpx.Response(404)

    transport = HttpOllamaTransport(
        settings=LLMSettings(),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    res1 = transport.generate(
        prompt="p",
        json_schema={"type": "object"},
        model_tag="qwen2.5:7b",
        max_tokens=100,
        keep_alive=0,
    )
    res2 = transport.generate(
        prompt="p",
        json_schema={"type": "object"},
        model_tag="qwen2.5:7b",
        max_tokens=100,
        keep_alive=0,
    )
    assert res1.model_digest is None
    assert res2.model_digest is None
    assert show_calls == 1

    def raise_gen(_req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    with pytest.raises(LLMRecorderError, match="request failed"):
        HttpOllamaTransport(
            settings=LLMSettings(),
            client=httpx.Client(transport=httpx.MockTransport(raise_gen)),
        ).generate(
            prompt="p",
            json_schema={"type": "object"},
            model_tag="qwen2.5:7b",
            max_tokens=100,
            keep_alive=0,
        )

    for resp, match in [
        (httpx.Response(503, text="err"), "status 503"),
        (httpx.Response(200, text="{bad"), "Malformed JSON"),
        (httpx.Response(200, json={"response": "   "}), "empty 'response'"),
    ]:
        client = httpx.Client(transport=httpx.MockTransport(lambda _r, r=resp: r))
        with pytest.raises(LLMRecorderError, match=match):
            HttpOllamaTransport(settings=LLMSettings(), client=client).generate(
                prompt="p",
                json_schema={"type": "object"},
                model_tag="qwen2.5:7b",
                max_tokens=100,
                keep_alive=0,
            )

    owned = HttpOllamaTransport(settings=LLMSettings())
    owned.close()


def test_validate_untrusted_plan_additional_error_paths() -> None:
    with pytest.raises(LLMRecorderError, match="must be an object"):
        validate_untrusted_plan(
            '["not-object"]', fault_type=FaultType.UNKNOWN, policy=_test_policy()
        )

    # Policy without CLEAR_TEMP configured
    empty_policy = Policy(version=1, protected_targets=[], actions={}, thresholds={})
    with pytest.raises(LLMRecorderError, match="not configured in policy"):
        validate_untrusted_plan(
            json.dumps({"operation": "clear_temp", "target": "/sandbox/app/tmp"}),
            fault_type=FaultType.DISK_TEMP_FILES,
            policy=empty_policy,
        )

    with pytest.raises(LLMRecorderError, match="outside scope_roots"):
        validate_untrusted_plan(
            json.dumps({"operation": "clear_temp", "target": ""}),
            fault_type=FaultType.DISK_TEMP_FILES,
            policy=_test_policy(),
        )

    with pytest.raises(LLMRecorderError, match="FixPlan validation failed"):
        validate_untrusted_plan(
            json.dumps(
                {
                    "operation": "clear_temp",
                    "target": "/sandbox/app/tmp",
                    "parameters": {"bad": 123},
                }
            ),
            fault_type=FaultType.DISK_TEMP_FILES,
            policy=_test_policy(),
        )
