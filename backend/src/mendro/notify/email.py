"""Email alert adapter built on Python stdlib smtplib (Phase T8-7)."""

from __future__ import annotations

import hashlib
import re
import smtplib
from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any, Literal

from mendro.notify.outbox import SendResult
from mendro.storage.outbox_repository import OutboxItem

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass(frozen=True)
class EmailConfig:
    """Configuration for the SMTP email adapter."""

    host: str
    port: int
    from_addr: str
    username: str = ""
    password: str = ""
    tls_mode: Literal["none", "starttls", "ssl"] = "starttls"
    timeout_s: float = 10.0


def _build_message(cfg: EmailConfig, item: OutboxItem) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = cfg.from_addr
    msg["To"] = item.recipient
    msg["Subject"] = item.subject or "Mendro alert"
    digest = hashlib.sha256(item.idempotency_key.encode("utf-8")).hexdigest()[:16]
    msg["Message-ID"] = f"<{digest}@mendro.local>"
    msg.set_content(item.message)
    return msg


def _classify_email_error(exc: Exception) -> SendResult:
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return SendResult(
            ok=False,
            error_kind="credential",
            error_summary="Authentication failed; check email credentials",
        )
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        codes = [info[0] for info in exc.recipients.values() if isinstance(info, tuple) and info]
        if codes and all(500 <= code < 600 for code in codes):
            return SendResult(
                ok=False,
                error_kind="permanent",
                error_summary="Recipient address rejected by mail server",
            )
        return SendResult(
            ok=False,
            error_kind="transient",
            error_summary="Recipient temporarily rejected by mail server",
        )
    if isinstance(exc, smtplib.SMTPResponseException):
        if 400 <= exc.smtp_code < 500:
            return SendResult(
                ok=False,
                error_kind="transient",
                error_summary=f"Temporary SMTP error ({exc.smtp_code})",
            )
        return SendResult(
            ok=False,
            error_kind="transient",
            error_summary=f"Unexpected SMTP error ({exc.smtp_code})",
        )
    if isinstance(exc, (TimeoutError, OSError, smtplib.SMTPServerDisconnected)):
        return SendResult(
            ok=False,
            error_kind="transient",
            error_summary="Mail server unreachable or timed out",
        )
    return SendResult(
        ok=False,
        error_kind="transient",
        error_summary=f"Unexpected mail error ({type(exc).__name__})",
    )


class EmailSender:
    """Sends official template alert text via SMTP with safe error classification."""

    channel: str = "email"

    def __init__(
        self,
        config: EmailConfig,
        smtp_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._config = config
        self._smtp_factory = smtp_factory

    def _open_client(self) -> Any:
        if self._smtp_factory is not None:
            return self._smtp_factory(
                self._config.host, self._config.port, timeout=self._config.timeout_s
            )
        if self._config.tls_mode == "ssl":
            return smtplib.SMTP_SSL(
                self._config.host,
                self._config.port,
                timeout=self._config.timeout_s,
            )
        return smtplib.SMTP(
            self._config.host,
            self._config.port,
            timeout=self._config.timeout_s,
        )

    def send(self, item: OutboxItem) -> SendResult:
        """Send an email outbox item and classify any error without leaking secrets."""
        if not _EMAIL_RE.match(item.recipient.strip()):
            return SendResult(
                ok=False,
                error_kind="permanent",
                error_summary="Invalid recipient email address",
            )
        message = _build_message(self._config, item)
        try:
            with self._open_client() as client:
                if self._config.tls_mode == "starttls":
                    client.starttls()
                if self._config.username and self._config.password:
                    client.login(self._config.username, self._config.password)
                client.send_message(message)
        except Exception as exc:
            return _classify_email_error(exc)
        return SendResult(ok=True)
