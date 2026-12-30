"""Tests for outbox dispatcher, connectivity, backoff, and masking (Phase T8-6)."""

from __future__ import annotations

from pathlib import Path

from mendro.config.settings import NotifySettings
from mendro.models.clock import FakeClock
from mendro.notify.masking import mask_recipient
from mendro.notify.outbox import (
    FakeConnectivity,
    OutboxDispatcher,
    SendResult,
    compute_backoff_s,
    should_enqueue_alert,
)
from mendro.storage.outbox_repository import OutboxItem, SqliteOutboxRepository


class FakeSender:
    def __init__(self, channel: str, results: list[SendResult | Exception]) -> None:
        self.channel = channel
        self._results = list(results)
        self.calls: list[OutboxItem] = []

    def send(self, item: OutboxItem) -> SendResult:
        self.calls.append(item)
        if not self._results:
            return SendResult(ok=True)
        outcome = self._results.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_mask_recipient_masks_email_and_phone() -> None:
    assert mask_recipient("email", "alice@example.com") == "a***@example.com"
    assert mask_recipient("whatsapp", "+263771234567") == "***4567"
    assert mask_recipient("email", "not-an-email") == "***"
    assert mask_recipient("whatsapp", "12") == "***"


def test_should_enqueue_alert_skips_approve_only() -> None:
    assert should_enqueue_alert("APPROVE") is False
    for key in (
        "BLOCK",
        "DEFER",
        "no_plan",
        "not_run",
        "fixed",
        "fix_failed",
        "rolled_back",
        "undo_failed",
    ):
        assert should_enqueue_alert(key) is True


def test_compute_backoff_exponential_and_capped() -> None:
    cfg = NotifySettings(base_backoff_s=30.0, max_backoff_s=3600.0)
    assert compute_backoff_s(1, cfg) == 30.0
    assert compute_backoff_s(2, cfg) == 60.0
    assert compute_backoff_s(3, cfg) == 120.0
    assert compute_backoff_s(8, cfg) == 3600.0
    assert compute_backoff_s(50, cfg) == 3600.0


def test_offline_queues_then_online_delivers(tmp_path: Path) -> None:
    clock = FakeClock(1000.0)
    repo = SqliteOutboxRepository(tmp_path / "mendro.db")
    conn = FakeConnectivity(online=False)
    sender = FakeSender("email", [SendResult(ok=True), SendResult(ok=True)])
    dispatcher = OutboxDispatcher(repo, conn, {"email": sender}, clock)
    try:
        repo.enqueue(
            idempotency_key="INC-1:email:blocked",
            incident_id="INC-1",
            channel="email",
            recipient="owner@example.com",
            subject="Alert 1",
            message="Blocked.",
            now=clock.now(),
        )
        repo.enqueue(
            idempotency_key="INC-2:email:fixed",
            incident_id="INC-2",
            channel="email",
            recipient="owner@example.com",
            subject="Alert 2",
            message="Fixed.",
            now=clock.now() + 1.0,
        )
        summary_offline = dispatcher.dispatch_due()
        assert summary_offline.sent == 0
        assert len(sender.calls) == 0
        assert all(row.status == "queued" and row.attempts == 0 for row in repo.list_all())

        conn.set_online(True)
        summary_online = dispatcher.dispatch_due()
        assert summary_online.sent == 2
        assert len(sender.calls) == 2
        assert [c.incident_id for c in sender.calls] == ["INC-1", "INC-2"]
        assert all(row.status == "sent" for row in repo.list_all())
    finally:
        repo.close()


def test_online_but_transient_and_unknown_errors_never_fail(tmp_path: Path) -> None:
    clock = FakeClock(1000.0)
    repo = SqliteOutboxRepository(tmp_path / "mendro.db")
    conn = FakeConnectivity(online=True)
    failures: list[SendResult | Exception] = [
        SendResult(ok=False, error_kind="transient", error_summary="timeout") for _ in range(12)
    ] + [RuntimeError("unexpected boom")]
    sender = FakeSender("email", failures)
    cfg = NotifySettings(base_backoff_s=30.0, max_backoff_s=300.0)
    dispatcher = OutboxDispatcher(repo, conn, {"email": sender}, clock, cfg)
    try:
        repo.enqueue(
            idempotency_key="INC-1:email:blocked",
            incident_id="INC-1",
            channel="email",
            recipient="owner@example.com",
            subject="Alert",
            message="Blocked.",
            now=clock.now(),
        )
        for _ in range(13):
            dispatcher.dispatch_due()
            row = repo.list_all()[0]
            assert row.status == "queued"
            assert row.error_kind == "transient"
            assert row.next_retry_at is not None
            clock.advance(max(0.0, row.next_retry_at - clock.now()))

        row = repo.list_all()[0]
        assert row.attempts == 13
        assert row.status == "queued"
        assert "owner@example.com" not in (row.last_error or "")
    finally:
        repo.close()


def test_credential_error_recovers_after_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "mendro.db"
    clock = FakeClock(1000.0)
    repo1 = SqliteOutboxRepository(db_path)
    conn = FakeConnectivity(online=True)
    bad_sender = FakeSender(
        "whatsapp",
        [SendResult(ok=False, error_kind="credential", error_summary="401 unauthorized")],
    )
    dispatcher1 = OutboxDispatcher(repo1, conn, {"whatsapp": bad_sender}, clock)
    repo1.enqueue(
        idempotency_key="INC-9:whatsapp:fixed",
        incident_id="INC-9",
        channel="whatsapp",
        recipient="+263771234567",
        subject=None,
        message="Fixed.",
        now=clock.now(),
    )
    summary1 = dispatcher1.dispatch_due()
    assert summary1.sent == 0
    assert summary1.has_credential_error is True
    repo1.close()

    # Restart with fixed credentials
    repo2 = SqliteOutboxRepository(db_path)
    good_sender = FakeSender("whatsapp", [SendResult(ok=True)])
    dispatcher2 = OutboxDispatcher(repo2, conn, {"whatsapp": good_sender}, clock)
    try:
        assert dispatcher2.clear_pauses() == 1
        summary2 = dispatcher2.dispatch_due()
        assert summary2.sent == 1
        assert summary2.has_credential_error is False
        assert repo2.list_all()[0].status == "sent"
    finally:
        repo2.close()


def test_config_error_recovers_after_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "mendro.db"
    clock = FakeClock(2000.0)
    repo1 = SqliteOutboxRepository(db_path)
    conn = FakeConnectivity(online=True)
    bad_sender = FakeSender(
        "whatsapp",
        [SendResult(ok=False, error_kind="config", error_summary="template missing")],
    )
    dispatcher1 = OutboxDispatcher(repo1, conn, {"whatsapp": bad_sender}, clock)
    repo1.enqueue(
        idempotency_key="INC-10:whatsapp:fixed",
        incident_id="INC-10",
        channel="whatsapp",
        recipient="+263771234567",
        subject=None,
        message="Fixed.",
        now=clock.now(),
    )
    summary1 = dispatcher1.dispatch_due()
    assert summary1.sent == 0
    assert summary1.has_config_error is True
    repo1.close()

    repo2 = SqliteOutboxRepository(db_path)
    good_sender = FakeSender("whatsapp", [SendResult(ok=True)])
    dispatcher2 = OutboxDispatcher(repo2, conn, {"whatsapp": good_sender}, clock)
    try:
        assert dispatcher2.clear_pauses() == 1
        summary2 = dispatcher2.dispatch_due()
        assert summary2.sent == 1
        assert summary2.has_config_error is False
        assert repo2.list_all()[0].status == "sent"
    finally:
        repo2.close()


def test_permanent_error_marks_failed_immediately(tmp_path: Path) -> None:
    clock = FakeClock(1000.0)
    repo = SqliteOutboxRepository(tmp_path / "mendro.db")
    conn = FakeConnectivity(online=True)
    sender = FakeSender(
        "email",
        [SendResult(ok=False, error_kind="permanent", error_summary="invalid recipient")],
    )
    dispatcher = OutboxDispatcher(repo, conn, {"email": sender}, clock)
    try:
        repo.enqueue(
            idempotency_key="INC-BAD:email:blocked",
            incident_id="INC-BAD",
            channel="email",
            recipient="bad@invalid",
            subject="Alert",
            message="Blocked.",
            now=clock.now(),
        )
        summary = dispatcher.dispatch_due()
        assert summary.failed == 1
        row = repo.list_all()[0]
        assert row.status == "failed"
        assert row.error_kind == "permanent"
        assert "bad@invalid" not in (row.last_error or "")
    finally:
        repo.close()
