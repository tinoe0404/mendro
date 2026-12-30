"""End-to-end test: IncidentRecord -> template -> outbox offline -> online -> SMTP stub (T8-11)."""

from __future__ import annotations

import email
import json
import socketserver
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from mendro.config.settings import ExplainSettings, LLMSettings
from mendro.explain.llm_wording import build_explanation
from mendro.explain.record import IncidentRecord
from mendro.models.clock import FakeClock
from mendro.models.core import CheckResult, Decision, FixPlan
from mendro.models.enums import (
    CheckStatus,
    FaultType,
    Operation,
    PlanSource,
    ReasonCode,
    Verdict,
)
from mendro.notify.email import EmailConfig, EmailSender
from mendro.notify.outbox import FakeConnectivity, OutboxDispatcher, should_enqueue_alert
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.planners.llm_recorder import LLMGenerationResult
from mendro.planners.resource_gate import ResourceGate
from mendro.storage.outbox_repository import SqliteOutboxRepository


class _FakeProbe:
    def free_ram_mb(self) -> float:
        return 16000.0

    def free_disk_mb(self) -> float:
        return 20000.0


class _FakeTransport:
    def generate(
        self,
        *,
        prompt: str,
        json_schema: dict[str, Any],
        model_tag: str,
        max_tokens: int,
        keep_alive: int | str,
    ) -> LLMGenerationResult:
        return LLMGenerationResult(
            raw_text=json.dumps(
                {
                    "summary": (
                        "AI PARAPHRASE: Mendro blocked this fix because "
                        "it would touch a protected file."
                    )
                }
            ),
            model_name=model_tag,
        )


class _StubSMTPHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        buf: list[str] = []
        self.wfile.write(b"220 mendro-e2e ESMTP ready\r\n")
        self.wfile.flush()
        in_data = False
        while True:
            raw = self.rfile.readline()
            if not raw:
                break
            line = raw.decode("utf-8", errors="replace")
            if in_data:
                if line.strip() == ".":
                    in_data = False
                    self.server.messages.append("".join(buf))  # type: ignore[attr-defined]
                    buf.clear()
                    self.wfile.write(b"250 OK\r\n")
                else:
                    buf.append(line)
                self.wfile.flush()
                continue
            upper = line.strip().upper()
            if upper == "DATA":
                in_data = True
                self.wfile.write(b"354 End data with .\r\n")
            elif upper == "QUIT":
                self.wfile.write(b"221 Bye\r\n")
                self.wfile.flush()
                break
            else:
                self.wfile.write(b"250 OK\r\n")
            self.wfile.flush()


@contextmanager
def _local_smtp() -> Iterator[tuple[int, list[str]]]:
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _StubSMTPHandler)
    server.messages = []  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1], server.messages  # type: ignore[attr-defined]
    finally:
        server.shutdown()
        server.server_close()


def test_incident_to_explanation_to_offline_outbox_to_smtp_stub(tmp_path: Path) -> None:
    record = IncidentRecord(
        incident_id="INC-E2E-1",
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

    explanation = build_explanation(
        record,
        explain_settings=ExplainSettings(llm_wording_enabled=True),
        llm_settings=LLMSettings(),
        transport=_FakeTransport(),
        resource_gate=ResourceGate(LLMSettings(), _FakeProbe()),
        flag_provider=LLMFlagProvider(),
    )
    assert explanation.ai_label == "AI-written"
    assert explanation.ai_summary is not None
    assert should_enqueue_alert(record.outcome_key) is True

    clock = FakeClock(1700000020.0)
    connectivity = FakeConnectivity(online=False)
    repo = SqliteOutboxRepository(tmp_path / "mendro.db")
    try:
        with _local_smtp() as (port, messages):
            sender = EmailSender(
                EmailConfig(
                    host="127.0.0.1",
                    port=port,
                    from_addr="mendro@example.com",
                    tls_mode="none",
                )
            )
            dispatcher = OutboxDispatcher(repo, connectivity, {"email": sender}, clock)

            repo.enqueue(
                idempotency_key=f"{record.incident_id}:email:{record.outcome_key}",
                incident_id=record.incident_id,
                channel="email",
                recipient="owner@example.com",
                subject="Mendro alert",
                message=explanation.text,
                now=clock.now(),
            )

            # Offline: nothing sent, row stays queued
            s_offline = dispatcher.dispatch_due()
            assert s_offline.sent == 0
            assert messages == []
            assert repo.list_all()[0].status == "queued"

            # Back online: official template delivered, AI text NEVER sent
            connectivity.set_online(True)
            s_online = dispatcher.dispatch_due()
            assert s_online.sent == 1
            assert len(messages) == 1
            decoded = email.message_from_string(messages[0]).get_payload(decode=True)
            assert isinstance(decoded, bytes)
            body_text = decoded.decode("utf-8")
            assert (
                "Mendro did not run this fix because it would touch a protected file." in body_text
            )
            assert "AI PARAPHRASE" not in body_text
            assert repo.list_all()[0].status == "sent"
    finally:
        repo.close()
