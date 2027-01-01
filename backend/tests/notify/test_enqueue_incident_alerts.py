"""Tests for enqueue_incident_alerts (Phase T8 follow-up)."""

from __future__ import annotations

import email
import socketserver
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from mendro.explain.record import IncidentRecord
from mendro.explain.templates import build_template_explanation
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
from mendro.notify.outbox import FakeConnectivity, OutboxDispatcher, enqueue_incident_alerts
from mendro.storage.outbox_repository import OutboxChannel, SqliteOutboxRepository


def _blocked_record(incident_id: str = "INC-1001") -> IncidentRecord:
    return IncidentRecord(
        incident_id=incident_id,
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


def _approve_record() -> IncidentRecord:
    return IncidentRecord(
        incident_id="INC-1002",
        machine_id="m-001",
        fault_type=FaultType.DISK_TEMP_FILES,
        opened_at=1700000000.0,
        plan=FixPlan(
            operation=Operation.CLEAR_TEMP,
            target="/sandbox/app/tmp",
            parameters={},
            fault_type=FaultType.DISK_TEMP_FILES,
            source=PlanSource.RULE,
            attempt=1,
        ),
        decision=Decision(
            verdict=Verdict.APPROVE,
            results=[
                CheckResult(
                    check_name="well_formed",
                    status=CheckStatus.PASS,
                    reason_code=ReasonCode.OK,
                    detail="ok",
                )
            ],
            policy_version=1,
            decided_at=1700000010.0,
        ),
        outcome_key="APPROVE",
    )


def _urgent_record() -> IncidentRecord:
    return IncidentRecord(
        incident_id="INC-1003",
        machine_id="m-001",
        fault_type=FaultType.CONFIG_ERROR,
        opened_at=1700000000.0,
        plan=FixPlan(
            operation=Operation.ROLLBACK_CONFIG,
            target="/sandbox/app/config",
            parameters={},
            fault_type=FaultType.CONFIG_ERROR,
            source=PlanSource.RULE,
            attempt=1,
        ),
        outcome_key="undo_failed",
    )


class _StubSMTPHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        buf: list[str] = []
        self.wfile.write(b"220 mendro-followup ESMTP ready\r\n")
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


def test_enqueue_incident_alerts_skips_approve(tmp_path: Path) -> None:
    repo = SqliteOutboxRepository(tmp_path / "mendro.db")
    try:
        recipients: dict[OutboxChannel, str] = {
            "email": "owner@example.com",
            "whatsapp": "+27821234567",
        }
        items = enqueue_incident_alerts(_approve_record(), recipients, repo, now=1700000020.0)
        assert items == []
        assert repo.list_all() == []
    finally:
        repo.close()


def test_enqueue_incident_alerts_one_per_channel_with_template_and_keys(tmp_path: Path) -> None:
    record = _blocked_record()
    expected = build_template_explanation(record)
    repo = SqliteOutboxRepository(tmp_path / "mendro.db")
    try:
        recipients: dict[OutboxChannel, str] = {
            "email": "owner@example.com",
            "whatsapp": "+27821234567",
        }
        items = enqueue_incident_alerts(record, recipients, repo, now=1700000020.0)
        assert len(items) == 2

        by_channel = {item.channel: item for item in items}
        assert set(by_channel.keys()) == {"email", "whatsapp"}

        email_item = by_channel["email"]
        assert email_item.idempotency_key == "INC-1001:email:BLOCK"
        assert email_item.incident_id == "INC-1001"
        assert email_item.recipient == "owner@example.com"
        assert email_item.subject is not None
        assert not email_item.subject.startswith("Urgent")
        assert email_item.message == expected.text
        assert expected.ai_summary is None

        wa_item = by_channel["whatsapp"]
        assert wa_item.idempotency_key == "INC-1001:whatsapp:BLOCK"
        assert wa_item.incident_id == "INC-1001"
        assert wa_item.recipient == "+27821234567"
        assert wa_item.subject is None
        assert wa_item.message == expected.text
    finally:
        repo.close()


def test_enqueue_incident_alerts_urgent_subject_for_urgent_outcome(tmp_path: Path) -> None:
    record = _urgent_record()
    expected = build_template_explanation(record)
    assert expected.urgent is True
    repo = SqliteOutboxRepository(tmp_path / "mendro.db")
    try:
        recipients: dict[OutboxChannel, str] = {"email": "owner@example.com"}
        items = enqueue_incident_alerts(record, recipients, repo, now=1700000020.0)
        assert len(items) == 1
        assert items[0].idempotency_key == "INC-1003:email:undo_failed"
        assert items[0].subject is not None
        assert items[0].subject.startswith("Urgent")
        assert items[0].message == expected.text
    finally:
        repo.close()


def test_enqueue_incident_alerts_is_idempotent(tmp_path: Path) -> None:
    record = _blocked_record()
    repo = SqliteOutboxRepository(tmp_path / "mendro.db")
    try:
        recipients: dict[OutboxChannel, str] = {
            "email": "owner@example.com",
            "whatsapp": "+27821234567",
        }
        first = enqueue_incident_alerts(record, recipients, repo, now=1700000020.0)
        second = enqueue_incident_alerts(record, recipients, repo, now=1700000030.0)
        assert [i.id for i in first] == [i.id for i in second]
        assert len(repo.list_all()) == 2
    finally:
        repo.close()


def test_enqueue_incident_alerts_offline_then_online_smtp_stub(tmp_path: Path) -> None:
    record = _blocked_record()
    expected = build_template_explanation(record)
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

            enqueued = enqueue_incident_alerts(
                record,
                {"email": "owner@example.com"},
                repo,
                now=clock.now(),
            )
            assert len(enqueued) == 1

            # Offline: nothing sent, row stays queued
            s_offline = dispatcher.dispatch_due()
            assert s_offline.sent == 0
            assert messages == []
            assert repo.list_all()[0].status == "queued"

            # Online: official template delivered via SMTP stub
            connectivity.set_online(True)
            s_online = dispatcher.dispatch_due()
            assert s_online.sent == 1
            assert len(messages) == 1

            parsed = email.message_from_string(messages[0])
            assert parsed["Subject"] is not None
            assert not parsed["Subject"].startswith("Urgent")
            decoded = parsed.get_payload(decode=True)
            assert isinstance(decoded, bytes)
            assert decoded.decode("utf-8").strip() == expected.text
            assert repo.list_all()[0].status == "sent"
    finally:
        repo.close()
