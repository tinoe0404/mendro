"""Tests for optional local AI wording and grounding checks (Phase T8-4)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from mendro.config.settings import ExplainSettings, LLMSettings
from mendro.explain.llm_wording import (
    AllowedFacts,
    build_explanation,
    verify_explanation_grounding,
)
from mendro.explain.record import IncidentRecord
from mendro.explain.templates import build_template_explanation
from mendro.models.core import CheckResult, Decision, FixPlan, Sample
from mendro.models.enums import (
    CheckStatus,
    FaultType,
    Operation,
    PlanSource,
    ReasonCode,
    Verdict,
)
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.planners.llm_recorder import LLMGenerationResult, LLMRecorderError
from mendro.planners.resource_gate import ResourceGate


class FakeResourceProbe:
    def __init__(self, ram_mb: float = 16000.0, disk_mb: float = 20000.0) -> None:
        self._ram_mb = ram_mb
        self._disk_mb = disk_mb

    def free_ram_mb(self) -> float:
        return self._ram_mb

    def free_disk_mb(self) -> float:
        return self._disk_mb


class FakeOllamaTransport:
    def __init__(
        self,
        response_text: str = "",
        error: Exception | None = None,
        flag_provider: LLMFlagProvider | None = None,
    ) -> None:
        self.response_text = response_text
        self.error = error
        self.calls: int = 0
        self.saw_llm_running: bool = False
        self._flag_provider = flag_provider

    def generate(
        self,
        *,
        prompt: str,
        json_schema: dict[str, Any],
        model_tag: str,
        max_tokens: int,
        keep_alive: int | str,
    ) -> LLMGenerationResult:
        self.calls += 1
        if self._flag_provider is not None:
            self.saw_llm_running = self._flag_provider.llm_running()
        if self.error is not None:
            raise self.error
        return LLMGenerationResult(raw_text=self.response_text, model_name=model_tag)


def _block_record() -> IncidentRecord:
    return IncidentRecord(
        incident_id="INC-0042",
        machine_id="m-001",
        fault_type=FaultType.DISK_LOGS,
        opened_at=1700000000.0,
        plan=FixPlan(
            operation=Operation.CLEAR_TEMP,
            target="/sandbox/db",
            parameters={},
            fault_type=FaultType.DISK_LOGS,
            source=PlanSource.RULE,
            attempt=1,
        ),
        decision=Decision(
            verdict=Verdict.BLOCK,
            results=[
                CheckResult(
                    check_name="target_allowed",
                    status=CheckStatus.FAIL,
                    reason_code=ReasonCode.TARGET_PROTECTED,
                    detail="protected",
                )
            ],
            policy_version=1,
            decided_at=1700000010.0,
        ),
        outcome_key="BLOCK",
    )


def _fixed_record() -> IncidentRecord:
    return IncidentRecord(
        incident_id="INC-0043",
        machine_id="m-001",
        fault_type=FaultType.DISK_TEMP_FILES,
        opened_at=1700000000.0,
        closed_at=1700000060.0,
        plan=FixPlan(
            operation=Operation.CLEAR_TEMP,
            target="/sandbox/app/tmp",
            parameters={},
            fault_type=FaultType.DISK_TEMP_FILES,
            source=PlanSource.RULE,
            attempt=1,
        ),
        decision=Decision(verdict=Verdict.APPROVE, results=[], policy_version=1, decided_at=1.0),
        outcome_key="fixed",
        before_sample=Sample(
            timestamp=1700000000.0,
            cpu_pct=20.0,
            ram_pct=40.0,
            disk_pct=96.0,
            disk_growth_pct_per_min=1.0,
            net_kbps=5.0,
            during_incident=True,
            llm_running=False,
        ),
        after_sample=Sample(
            timestamp=1700000060.0,
            cpu_pct=20.0,
            ram_pct=38.0,
            disk_pct=72.0,
            disk_growth_pct_per_min=0.0,
            net_kbps=5.0,
            during_incident=False,
            llm_running=False,
        ),
    )


def test_default_disabled_returns_official_template_only() -> None:
    record = _block_record()
    transport = FakeOllamaTransport(response_text="unused")
    res = build_explanation(record, transport=transport)
    expected = build_template_explanation(record)
    assert res.text == expected.text
    assert res.ai_summary is None
    assert res.ai_label is None
    assert res.ai_fallback_reason == "disabled"
    assert transport.calls == 0


def test_enabled_valid_paraphrase_populates_separate_ai_summary_and_keeps_template() -> None:
    record = _fixed_record()
    flags = LLMFlagProvider()
    summary = (
        "Temporary files filled the disk. "
        "Mendro cleaned them and usage dropped from 96% to 72%."
    )
    transport = FakeOllamaTransport(
        response_text=json.dumps({"summary": summary}),
        flag_provider=flags,
    )
    res = build_explanation(
        record,
        explain_settings=ExplainSettings(llm_wording_enabled=True),
        llm_settings=LLMSettings(),
        transport=transport,
        resource_gate=ResourceGate(LLMSettings(), FakeResourceProbe()),
        flag_provider=flags,
    )
    assert res.text == build_template_explanation(record).text
    assert res.ai_summary == summary
    assert res.ai_label == "AI-written"
    assert res.ai_fallback_reason is None
    assert transport.saw_llm_running is True
    assert flags.llm_running() is False


def test_enabled_requires_resource_gate_and_flag_provider() -> None:
    record = _fixed_record()
    transport = FakeOllamaTransport(
        response_text=json.dumps({"summary": "Temporary files were cleaned safely."})
    )
    res_no_gate = build_explanation(
        record,
        explain_settings=ExplainSettings(llm_wording_enabled=True),
        llm_settings=LLMSettings(),
        transport=transport,
        flag_provider=LLMFlagProvider(),
    )
    res_no_flags = build_explanation(
        record,
        explain_settings=ExplainSettings(llm_wording_enabled=True),
        llm_settings=LLMSettings(),
        transport=transport,
        resource_gate=ResourceGate(LLMSettings(), FakeResourceProbe()),
    )
    assert transport.calls == 0
    assert res_no_gate.ai_summary is None
    assert res_no_gate.ai_fallback_reason == "disabled"
    assert res_no_flags.ai_summary is None
    assert res_no_flags.ai_fallback_reason == "disabled"


def test_build_explanation_rejects_non_json_or_wrong_schema() -> None:
    record = _fixed_record()
    flags = LLMFlagProvider()
    for bad_raw in (
        "Not JSON at all, just plain text.",
        json.dumps({"summary": "Disk cleaned from 96% to 72%.", "extra": "nope"}),
        json.dumps({"text": "Wrong field name."}),
    ):
        transport = FakeOllamaTransport(response_text=bad_raw, flag_provider=flags)
        res = build_explanation(
            record,
            explain_settings=ExplainSettings(llm_wording_enabled=True),
            llm_settings=LLMSettings(),
            transport=transport,
            resource_gate=ResourceGate(LLMSettings(), FakeResourceProbe()),
            flag_provider=flags,
        )
        assert res.ai_summary is None
        assert res.ai_label is None
        assert res.ai_fallback_reason == "grounding_failed"


def test_build_explanation_grounding_failure_falls_back_to_template() -> None:
    record = _block_record()
    flags = LLMFlagProvider()
    transport = FakeOllamaTransport(
        response_text=json.dumps(
            {"summary": "Mendro blocked the fix because of a mystery issue."}
        ),
        flag_provider=flags,
    )
    res = build_explanation(
        record,
        explain_settings=ExplainSettings(llm_wording_enabled=True),
        llm_settings=LLMSettings(),
        transport=transport,
        resource_gate=ResourceGate(LLMSettings(), FakeResourceProbe()),
        flag_provider=flags,
    )
    assert res.text == build_template_explanation(record).text
    assert res.ai_summary is None
    assert res.ai_label is None
    assert res.ai_fallback_reason == "grounding_failed"


def test_resource_gate_failure_skips_llm_without_setting_flag() -> None:
    record = _fixed_record()
    flags = LLMFlagProvider()
    transport = FakeOllamaTransport(response_text="should not run", flag_provider=flags)
    res = build_explanation(
        record,
        explain_settings=ExplainSettings(llm_wording_enabled=True),
        llm_settings=LLMSettings(),
        transport=transport,
        resource_gate=ResourceGate(LLMSettings(), FakeResourceProbe(ram_mb=512.0)),
        flag_provider=flags,
    )
    assert transport.calls == 0
    assert res.ai_summary is None
    assert res.ai_label is None
    assert res.ai_fallback_reason == "resources_insufficient"
    assert flags.llm_running() is False


@pytest.mark.parametrize(
    ("error", "expected_reason"),
    [
        (TimeoutError("timed out"), "timeout"),
        (LLMRecorderError("connection refused"), "error"),
    ],
)
def test_transport_errors_fall_back_and_clear_flag(
    error: Exception,
    expected_reason: str,
) -> None:
    record = _fixed_record()
    flags = LLMFlagProvider()
    transport = FakeOllamaTransport(error=error, flag_provider=flags)
    res = build_explanation(
        record,
        explain_settings=ExplainSettings(llm_wording_enabled=True),
        llm_settings=LLMSettings(),
        transport=transport,
        resource_gate=ResourceGate(LLMSettings(), FakeResourceProbe()),
        flag_provider=flags,
    )
    assert res.ai_summary is None
    assert res.ai_label is None
    assert res.ai_fallback_reason == expected_reason
    assert flags.llm_running() is False


def test_grounding_rejects_invented_number() -> None:
    facts = AllowedFacts.from_record(_fixed_record())
    check = verify_explanation_grounding("Disk usage dropped from 96% to 50% after cleanup.", facts)
    assert check.passed is False
    assert "number" in check.reason


def test_grounding_rejects_polarity_flip_on_block() -> None:
    facts = AllowedFacts.from_record(_block_record())
    check = verify_explanation_grounding(
        "Everything was approved and fixed safely for this protected file.", facts
    )
    assert check.passed is False


def test_grounding_rejects_raw_enum_and_snake_case() -> None:
    facts = AllowedFacts.from_record(_block_record())
    assert (
        verify_explanation_grounding(
            "Mendro blocked this because of TARGET_PROTECTED.", facts
        ).passed
        is False
    )
    assert (
        verify_explanation_grounding(
            "Mendro blocked this because clear_temp hit a protected file.", facts
        ).passed
        is False
    )


def test_grounding_rejects_wrong_action_name() -> None:
    facts = AllowedFacts.from_record(_fixed_record())
    check = verify_explanation_grounding(
        "Mendro used Restore previous configuration and cleared the disk.", facts
    )
    assert check.passed is False


def test_grounding_rejects_rolled_back_for_restart_claim() -> None:
    record = IncidentRecord(
        incident_id="INC-0044",
        machine_id="m-001",
        fault_type=FaultType.MEMORY_LEAK,
        opened_at=1700000000.0,
        plan=FixPlan(
            operation=Operation.RESTART_APPLICATION,
            target="shopapp.service",
            parameters={},
            fault_type=FaultType.MEMORY_LEAK,
            source=PlanSource.RULE,
            attempt=1,
        ),
        decision=Decision(verdict=Verdict.APPROVE, results=[], policy_version=1, decided_at=1.0),
        outcome_key="fix_failed",
    )
    facts = AllowedFacts.from_record(record)
    check = verify_explanation_grounding(
        "The fix did not clear and Mendro put things back. Please check.", facts
    )
    assert check.passed is False


def test_grounding_requires_reason_keywords_for_block_and_rejects_false_fixed() -> None:
    block_facts = AllowedFacts.from_record(_block_record())
    # Omits "protected" from TARGET_PROTECTED
    missing_reason = verify_explanation_grounding(
        "Mendro blocked this fix because it failed safety checks.", block_facts
    )
    assert missing_reason.passed is False

    # Passes when reason phrase is kept
    ok_block = verify_explanation_grounding(
        "Mendro blocked this fix because it would touch a protected file.", block_facts
    )
    assert ok_block.passed is True

    no_plan_record = IncidentRecord(
        incident_id="INC-0045",
        machine_id="m-001",
        fault_type=FaultType.UNKNOWN,
        opened_at=1700000000.0,
        plan=None,
        decision=None,
        outcome_key="no_plan",
    )
    no_plan_facts = AllowedFacts.from_record(no_plan_record)
    assert (
        verify_explanation_grounding(
            "Mendro fixed the computer automatically for you.", no_plan_facts
        ).passed
        is False
    )
    assert (
        verify_explanation_grounding(
            "Mendro noticed unusual behaviour and could not prepare a plan, so nothing changed.",
            no_plan_facts,
        ).passed
        is True
    )
