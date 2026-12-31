"""Tests for the smtplib email adapter against a local stdlib SMTP stub (Phase T8-7)."""

from __future__ import annotations

import smtplib
import socketserver
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from mendro.notify.email import EmailConfig, EmailSender
from mendro.storage.outbox_repository import OutboxItem


def _item(recipient: str = "owner@example.com", message: str = "Alert text.") -> OutboxItem:
    return OutboxItem(
        id=1,
        idempotency_key="INC-0001:email:blocked",
        incident_id="INC-0001",
        channel="email",
        recipient=recipient,
        subject="Mendro alert",
        message=message,
        status="queued",
        error_kind=None,
        attempts=0,
        next_retry_at=None,
        last_error=None,
        created_at=1000.0,
        updated_at=1000.0,
        sent_at=None,
    )


class _StubSMTPHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        received: list[str] = []
        self.wfile.write(b"220 mendro-stub ESMTP ready\r\n")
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
                    self.server.messages.append("".join(received))  # type: ignore[attr-defined]
                    received.clear()
                    self.wfile.write(b"250 2.0.0 OK accepted\r\n")
                else:
                    received.append(line)
                self.wfile.flush()
                continue
            upper = line.strip().upper()
            if upper.startswith("EHLO") or upper.startswith("HELO"):
                self.wfile.write(b"250 mendro-stub\r\n")
            elif upper.startswith("MAIL FROM:") or upper.startswith("RCPT TO:"):
                self.wfile.write(b"250 OK\r\n")
            elif upper == "DATA":
                in_data = True
                self.wfile.write(b"354 End data with <CR><LF>.<CR><LF>\r\n")
            elif upper == "QUIT":
                self.wfile.write(b"221 Bye\r\n")
                self.wfile.flush()
                break
            else:
                self.wfile.write(b"250 OK\r\n")
            self.wfile.flush()


@contextmanager
def _local_smtp_server() -> Iterator[tuple[int, list[str]]]:
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _StubSMTPHandler)
    server.messages = []  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1], server.messages  # type: ignore[attr-defined]
    finally:
        server.shutdown()
        server.server_close()


def test_email_sender_delivers_to_local_smtp_stub() -> None:
    with _local_smtp_server() as (port, messages):
        cfg = EmailConfig(
            host="127.0.0.1",
            port=port,
            from_addr="mendro@example.com",
            tls_mode="none",
        )
        sender = EmailSender(cfg)
        result = sender.send(_item(message="Mendro blocked the fix."))
        assert result.ok is True
        assert result.error_kind is None
        assert len(messages) == 1
        assert "Mendro blocked the fix." in messages[0]
        assert "Message-ID:" in messages[0]
        assert "@mendro.local>" in messages[0]


def test_email_sender_rejects_invalid_recipient_as_permanent() -> None:
    sender = EmailSender(
        EmailConfig(host="127.0.0.1", port=2525, from_addr="mendro@example.com", tls_mode="none")
    )
    result = sender.send(_item(recipient="not-an-email"))
    assert result.ok is False
    assert result.error_kind == "permanent"


@pytest.mark.parametrize(
    ("exc", "expected_kind"),
    [
        (smtplib.SMTPAuthenticationError(535, b"Bad credentials"), "credential"),
        (smtplib.SMTPResponseException(450, b"Try again later"), "transient"),
        (smtplib.SMTPServerDisconnected("dropped"), "transient"),
        (TimeoutError("timed out"), "transient"),
        (smtplib.SMTPRecipientsRefused({"bad@example.com": (550, b"No such user")}), "permanent"),
        (smtplib.SMTPRecipientsRefused({"user@example.com": (550, b"User unknown")}), "permanent"),
        (
            smtplib.SMTPRecipientsRefused({"user@example.com": (550, b"Relay access denied")}),
            "transient",
        ),
        (
            smtplib.SMTPRecipientsRefused({"user@example.com": (554, b"Blocked by policy")}),
            "transient",
        ),
        (
            smtplib.SMTPRecipientsRefused(
                {"user@example.com": (550, b"Requested action not taken: mailbox unavailable")}
            ),
            "transient",
        ),
        (RuntimeError("mystery smtp failure"), "transient"),
    ],
)
def test_email_error_classification(exc: Exception, expected_kind: str) -> None:
    class _FailingSMTP:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> _FailingSMTP:
            raise exc

        def __exit__(self, *args: Any) -> None:
            return None

    sender = EmailSender(
        EmailConfig(
            host="127.0.0.1",
            port=2525,
            from_addr="mendro@example.com",
            password="super-secret-password",
            tls_mode="none",
        ),
        smtp_factory=_FailingSMTP,
    )
    result = sender.send(_item(recipient="bad@example.com"))
    assert result.ok is False
    assert result.error_kind == expected_kind
    assert "super-secret-password" not in (result.error_summary or "")


def test_email_starttls_and_ssl_verify_certificates() -> None:
    import ssl

    seen_starttls: list[object] = []
    seen_ssl_kwargs: list[dict[str, Any]] = []

    class _FakeStartTLSClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> _FakeStartTLSClient:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def starttls(self, *, context: object = None) -> None:
            seen_starttls.append(context)

        def send_message(self, msg: Any) -> None:
            return None

    sender_starttls = EmailSender(
        EmailConfig(
            host="smtp.example.com", port=587, from_addr="a@example.com", tls_mode="starttls"
        ),
        smtp_factory=_FakeStartTLSClient,
    )
    assert sender_starttls.send(_item()).ok is True
    assert len(seen_starttls) == 1
    ctx = seen_starttls[0]
    assert isinstance(ctx, ssl.SSLContext)
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True

    class _FakeSSLClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            seen_ssl_kwargs.append(kwargs)

        def __enter__(self) -> _FakeSSLClient:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def send_message(self, msg: Any) -> None:
            return None

    sender_ssl = EmailSender(
        EmailConfig(host="smtp.example.com", port=465, from_addr="a@example.com", tls_mode="ssl"),
        smtp_factory=_FakeSSLClient,
    )
    assert sender_ssl.send(_item()).ok is True
    assert len(seen_ssl_kwargs) == 1
    ssl_ctx = seen_ssl_kwargs[0].get("context")
    assert isinstance(ssl_ctx, ssl.SSLContext)
    assert ssl_ctx.verify_mode == ssl.CERT_REQUIRED
    assert ssl_ctx.check_hostname is True
