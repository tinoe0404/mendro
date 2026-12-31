"""WhatsApp Cloud API template-message adapter using httpx (Phase T8-8).

Alerts are always sent as Meta pre-approved Utility template messages so they do
not depend on a 24-hour customer service window. HTTP 200 ("accepted") means the
provider accepted and queued the request — not that it reached the phone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

from mendro.notify.outbox import SendResult
from mendro.storage.outbox_repository import OutboxItem

_E164_DIGITS_RE = re.compile(r"^\+?[1-9]\d{6,14}$")
# Per Meta Cloud API docs, 131026 ("Message undeliverable") and 131009
# ("Parameter value is not valid") are broad catch-all codes covering multiple
# non-number issues, so neither is treated as permanent. Keep alerts queued as
# "config" unless a code unambiguously indicates an invalid recipient number.
_INVALID_RECIPIENT_CODES: frozenset[int] = frozenset()


@dataclass(frozen=True)
class WhatsAppConfig:
    """Configuration for the WhatsApp Cloud API template adapter."""

    api_base_url: str
    phone_number_id: str
    access_token: str
    template_name: str = "mendro_alert"
    template_language: str = "en_US"
    timeout_s: float = 10.0
    max_response_bytes: int = 65_536


def _normalize_recipient(recipient: str) -> str | None:
    cleaned = recipient.strip().replace(" ", "").replace("-", "")
    if not _E164_DIGITS_RE.match(cleaned):
        return None
    return cleaned.lstrip("+")


def _extract_error_code(response: httpx.Response) -> int | None:
    try:
        payload = response.json()
    except ValueError:
        return None
    if isinstance(payload, dict):
        err = payload.get("error")
        if isinstance(err, dict):
            code = err.get("code")
            if isinstance(code, int) and not isinstance(code, bool):
                return code
    return None


def _classify_response(response: httpx.Response) -> SendResult:
    status = response.status_code
    if status in {401, 403}:
        return SendResult(
            ok=False,
            error_kind="credential",
            error_summary=f"Authentication failed ({status}); check WhatsApp token",
        )
    if status == 429 or status >= 500:
        return SendResult(
            ok=False,
            error_kind="transient",
            error_summary=f"Temporary WhatsApp error ({status})",
        )
    if status in {400, 404}:
        code = _extract_error_code(response)
        if code in _INVALID_RECIPIENT_CODES:
            return SendResult(
                ok=False,
                error_kind="permanent",
                error_summary=f"Invalid WhatsApp recipient (code {code})",
            )
        detail = f" (status {status}, code {code})" if code is not None else f" ({status})"
        return SendResult(
            ok=False,
            error_kind="config",
            error_summary=f"WhatsApp configuration or template error{detail}",
        )
    return SendResult(
        ok=False,
        error_kind="transient",
        error_summary=f"Unexpected WhatsApp response ({status})",
    )


class WhatsAppSender:
    """Sends official template alert text as a WhatsApp Utility template message."""

    channel: str = "whatsapp"

    def __init__(
        self,
        config: WhatsAppConfig,
        client: httpx.Client | None = None,
    ) -> None:
        self._config = config
        self._owns_client = client is None
        self._client = (
            client if client is not None else httpx.Client(timeout=httpx.Timeout(config.timeout_s))
        )

    def close(self) -> None:
        """Close the underlying httpx.Client if owned."""
        if self._owns_client:
            self._client.close()

    def send(self, item: OutboxItem) -> SendResult:
        """Send a WhatsApp template message; HTTP 200 means provider accepted."""
        normalized_to = _normalize_recipient(item.recipient)
        if normalized_to is None:
            return SendResult(
                ok=False,
                error_kind="permanent",
                error_summary="Invalid WhatsApp recipient phone number",
            )

        url = f"{self._config.api_base_url.rstrip('/')}/{self._config.phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": normalized_to,
            "type": "template",
            "template": {
                "name": self._config.template_name,
                "language": {"code": self._config.template_language},
                "components": [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": item.message}],
                    }
                ],
            },
        }
        try:
            response = self._client.post(
                url,
                headers={"Authorization": f"Bearer {self._config.access_token}"},
                json=payload,
            )
        except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPError):
            return SendResult(
                ok=False,
                error_kind="transient",
                error_summary="WhatsApp service unreachable or timed out",
            )
        except Exception as exc:
            return SendResult(
                ok=False,
                error_kind="transient",
                error_summary=f"Unexpected WhatsApp error ({type(exc).__name__})",
            )

        if len(response.content) > self._config.max_response_bytes:
            return SendResult(
                ok=False,
                error_kind="transient",
                error_summary="WhatsApp response exceeded maximum size",
            )

        if response.status_code == 200:
            return SendResult(ok=True)
        return _classify_response(response)
