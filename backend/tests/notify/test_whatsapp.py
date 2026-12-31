"""Tests for the httpx WhatsApp template-message adapter (Phase T8-8)."""

from __future__ import annotations

import json

import httpx
import pytest

from mendro.notify.whatsapp import WhatsAppConfig, WhatsAppSender
from mendro.storage.outbox_repository import OutboxItem


def _item(recipient: str = "+263771234567", message: str = "Mendro blocked the fix.") -> OutboxItem:
    return OutboxItem(
        id=1,
        idempotency_key="INC-0001:whatsapp:blocked",
        incident_id="INC-0001",
        channel="whatsapp",
        recipient=recipient,
        subject=None,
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


def _cfg() -> WhatsAppConfig:
    return WhatsAppConfig(
        api_base_url="https://graph.facebook.com/v25.0",
        phone_number_id="1234567890",
        access_token="secret-wa-token",
        template_name="mendro_alert",
        template_language="en_US",
        max_response_bytes=1024,
    )


def test_whatsapp_sends_template_payload_and_accepts_200() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json={"messages": [{"id": "wamid.123", "message_status": "accepted"}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    sender = WhatsAppSender(_cfg(), client=client)
    res = sender.send(_item())
    assert res.ok is True
    assert len(captured) == 1
    req = captured[0]
    assert str(req.url) == "https://graph.facebook.com/v25.0/1234567890/messages"
    assert req.headers["authorization"] == "Bearer secret-wa-token"
    body = json.loads(req.content.decode("utf-8"))
    assert body["messaging_product"] == "whatsapp"
    assert body["to"] == "263771234567"
    assert body["type"] == "template"
    assert body["template"]["name"] == "mendro_alert"
    assert body["template"]["language"]["code"] == "en_US"
    assert body["template"]["components"][0]["parameters"][0]["text"] == "Mendro blocked the fix."


def test_whatsapp_invalid_e164_is_permanent_without_http_call() -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    sender = WhatsAppSender(_cfg(), client=client)
    res = sender.send(_item(recipient="abc"))
    assert called is False
    assert res.ok is False
    assert res.error_kind == "permanent"


@pytest.mark.parametrize(
    ("status_code", "payload", "expected_kind"),
    [
        (429, {"error": {"message": "rate limit"}}, "transient"),
        (503, {"error": {"message": "unavailable"}}, "transient"),
        (418, {"error": {"message": "weird status"}}, "transient"),
        (401, {"error": {"message": "expired secret-wa-token"}}, "credential"),
        (403, {"error": {"message": "forbidden"}}, "credential"),
        (400, {"error": {"code": 132001, "message": "Template name does not exist"}}, "config"),
        (404, {"error": {"code": 100, "message": "Phone number ID not found"}}, "config"),
        (
            400,
            {"error": {"code": 131026, "message": "Message undeliverable"}},
            "config",
        ),
        (
            400,
            {"error": {"code": 131009, "message": "Parameter value is not valid"}},
            "config",
        ),
        (400, {"error": {"code": 131030, "message": "Recipient not in allowed list"}}, "config"),
    ],
)
def test_whatsapp_error_classification(
    status_code: int,
    payload: dict[str, object],
    expected_kind: str,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=payload)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    sender = WhatsAppSender(_cfg(), client=client)
    res = sender.send(_item())
    assert res.ok is False
    assert res.error_kind == expected_kind
    assert "secret-wa-token" not in (res.error_summary or "")


def test_whatsapp_timeout_and_oversized_response_are_transient() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout")

    sender_timeout = WhatsAppSender(
        _cfg(), client=httpx.Client(transport=httpx.MockTransport(timeout_handler))
    )
    res1 = sender_timeout.send(_item())
    assert res1.ok is False
    assert res1.error_kind == "transient"

    def big_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 2048)

    sender_big = WhatsAppSender(
        _cfg(), client=httpx.Client(transport=httpx.MockTransport(big_handler))
    )
    res2 = sender_big.send(_item())
    assert res2.ok is False
    assert res2.error_kind == "transient"
