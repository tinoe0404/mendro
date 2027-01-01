"""Outbox dispatcher, connectivity probe, retry backoff, and alert gating (Phase T8-6)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from mendro.config.settings import NotifySettings
from mendro.explain.record import IncidentRecord
from mendro.explain.templates import build_template_explanation
from mendro.models.clock import Clock
from mendro.notify.masking import mask_recipient
from mendro.storage.outbox_repository import (
    ErrorKind,
    OutboxChannel,
    OutboxItem,
    SqliteOutboxRepository,
)

_NON_ALERT_OUTCOMES: frozenset[str] = frozenset({"APPROVE"})


def should_enqueue_alert(outcome_key: str) -> bool:
    """Return True if the outcome should enqueue an owner alert."""
    return outcome_key not in _NON_ALERT_OUTCOMES


def enqueue_incident_alerts(
    record: IncidentRecord,
    recipients: Mapping[OutboxChannel, str],
    repository: SqliteOutboxRepository,
    *,
    now: float,
) -> list[OutboxItem]:
    """Build the fixed template explanation and enqueue one alert per channel.

    Returns the outbox items created or already present for each configured
    channel. Returns an empty list for non-alert outcomes (``APPROVE``).
    Never calls or uses AI-generated wording.
    """
    if not should_enqueue_alert(record.outcome_key):
        return []

    explanation = build_template_explanation(record)
    subject = "Urgent: Mendro alert" if explanation.urgent else "Mendro alert"

    items: list[OutboxItem] = []
    for channel, recipient in recipients.items():
        idempotency_key = f"{record.incident_id}:{channel}:{record.outcome_key}"
        item, _created = repository.enqueue(
            idempotency_key=idempotency_key,
            incident_id=record.incident_id,
            channel=channel,
            recipient=recipient,
            subject=subject if channel == "email" else None,
            message=explanation.text,
            now=now,
        )
        items.append(item)
    return items


@runtime_checkable
class ConnectivityProbe(Protocol):
    """Protocol reporting whether outbound alert delivery may be attempted."""

    def is_online(self) -> bool:
        """Return True when connectivity is available."""
        ...


class FakeConnectivity:
    """Injectable connectivity toggle for deterministic offline/online tests."""

    def __init__(self, online: bool = True) -> None:
        self._online = online

    def is_online(self) -> bool:
        return self._online

    def set_online(self, online: bool) -> None:
        self._online = online


@dataclass(frozen=True)
class SendResult:
    """Result returned by a NotificationSender adapter."""

    ok: bool
    error_kind: ErrorKind | None = None
    error_summary: str | None = None


@runtime_checkable
class NotificationSender(Protocol):
    """Adapter protocol for sending a single outbox item."""

    channel: str

    def send(self, item: OutboxItem) -> SendResult:
        """Attempt to send or hand off an outbox item to the provider."""
        ...


@dataclass(frozen=True)
class DispatchSummary:
    """Summary of one dispatch_due() tick."""

    sent: int
    retried: int
    failed: int
    has_credential_error: bool
    has_config_error: bool


def compute_backoff_s(attempts: int, settings: NotifySettings) -> float:
    """Compute capped exponential backoff in seconds for transient failures."""
    exponent = min(max(attempts - 1, 0), 10)
    delay: float = settings.base_backoff_s * float(2**exponent)
    return min(delay, settings.max_backoff_s)


def _sanitize_error(channel: str, recipient: str, summary: str | None) -> str:
    masked = mask_recipient(channel, recipient)
    base = (summary or "delivery error").strip()
    if recipient and recipient in base:
        base = base.replace(recipient, masked)
    return base[:240]


class OutboxDispatcher:
    """Dispatches due SQLite outbox rows when connectivity is available."""

    def __init__(
        self,
        repository: SqliteOutboxRepository,
        connectivity: ConnectivityProbe,
        senders: Mapping[str, NotificationSender],
        clock: Clock,
        settings: NotifySettings | None = None,
    ) -> None:
        self._repo = repository
        self._connectivity = connectivity
        self._senders = senders
        self._clock = clock
        self._settings = settings if settings is not None else NotifySettings()

    def clear_pauses(self) -> int:
        """Clear credential/config retry pauses (called on agent startup)."""
        return self._repo.clear_pauses()

    def dispatch_due(self) -> DispatchSummary:
        """Attempt delivery of due queued rows if online; never drop transient errors."""
        if not self._connectivity.is_online():
            return DispatchSummary(
                sent=0,
                retried=0,
                failed=0,
                has_credential_error=self._repo.has_error_kind("credential"),
                has_config_error=self._repo.has_error_kind("config"),
            )

        now = self._clock.now()
        sent = 0
        retried = 0
        failed = 0

        for item in self._repo.list_due(now=now):
            sender = self._senders.get(item.channel)
            if sender is None:
                continue

            next_attempts = item.attempts + 1
            try:
                result = sender.send(item)
            except Exception as exc:
                result = SendResult(
                    ok=False,
                    error_kind="transient",
                    error_summary=f"Unexpected error: {type(exc).__name__}",
                )

            if result.ok:
                self._repo.mark_sent(item.id, attempts=next_attempts, now=now)
                sent += 1
                continue

            safe_error = _sanitize_error(item.channel, item.recipient, result.error_summary)
            if result.error_kind == "permanent":
                self._repo.mark_failed(
                    item.id,
                    attempts=next_attempts,
                    last_error=safe_error,
                    now=now,
                )
                failed += 1
            elif result.error_kind in {"credential", "config"}:
                self._repo.mark_retry(
                    item.id,
                    error_kind=result.error_kind,
                    attempts=next_attempts,
                    next_retry_at=now + self._settings.credential_backoff_s,
                    last_error=safe_error,
                    now=now,
                )
                retried += 1
            else:
                delay_s = compute_backoff_s(next_attempts, self._settings)
                self._repo.mark_retry(
                    item.id,
                    error_kind="transient",
                    attempts=next_attempts,
                    next_retry_at=now + delay_s,
                    last_error=safe_error,
                    now=now,
                )
                retried += 1

        return DispatchSummary(
            sent=sent,
            retried=retried,
            failed=failed,
            has_credential_error=self._repo.has_error_kind("credential"),
            has_config_error=self._repo.has_error_kind("config"),
        )
