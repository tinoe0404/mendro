"""HMAC-signing agent client for pushing snapshots and summaries to the relay (Phase T8-10).

Live background scheduling and deployment stay deferred to Phase V6.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from mendro.models.clock import Clock


@dataclass(frozen=True)
class RelayClientConfig:
    """Configuration for the agent-to-relay HTTP client."""

    relay_url: str
    machine_id: str
    shared_secret: str
    timeout_s: float = 10.0


def sign_relay_request(
    *,
    shared_secret: str,
    machine_id: str,
    timestamp: int,
    nonce: str,
    method: str,
    path: str,
    body: bytes,
) -> dict[str, str]:
    """Return HMAC-SHA256 signing headers for a relay write request."""
    body_hash = hashlib.sha256(body).hexdigest()
    canonical = f"{timestamp}.{nonce}.{method.upper()}.{path}.{body_hash}".encode("utf-8")
    signature = hmac.new(shared_secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    return {
        "X-Mendro-Machine": machine_id,
        "X-Mendro-Timestamp": str(timestamp),
        "X-Mendro-Nonce": nonce,
        "X-Mendro-Signature": signature,
        "Content-Type": "application/json",
    }


class RelayClient:
    """Signs and posts read-only snapshots and incident summaries to the relay."""

    def __init__(
        self,
        config: RelayClientConfig,
        clock: Clock,
        http_client: httpx.Client | None = None,
        nonce_factory: Callable[[], str] | None = None,
    ) -> None:
        self._config = config
        self._clock = clock
        self._owns_client = http_client is None
        self._client = (
            http_client
            if http_client is not None
            else httpx.Client(timeout=httpx.Timeout(config.timeout_s))
        )
        self._nonce_factory = (
            nonce_factory if nonce_factory is not None else lambda: secrets.token_hex(16)
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _post_signed(self, path: str, payload: dict[str, object]) -> bool:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        headers = sign_relay_request(
            shared_secret=self._config.shared_secret,
            machine_id=self._config.machine_id,
            timestamp=int(self._clock.now()),
            nonce=self._nonce_factory(),
            method="POST",
            path=path,
            body=body,
        )
        url = f"{self._config.relay_url.rstrip('/')}{path}"
        try:
            resp = self._client.post(url, content=body, headers=headers)
        except httpx.HTTPError:
            return False
        return resp.status_code == 200

    def send_snapshot(
        self,
        *,
        name: str,
        health: str,
        last_seen: float,
        open_incidents: int,
    ) -> bool:
        """Send a signed machine status snapshot (never includes raw telemetry)."""
        return self._post_signed(
            "/snapshot",
            {
                "machine_id": self._config.machine_id,
                "name": name,
                "health": health,
                "last_seen": last_seen,
                "open_incidents": open_incidents,
            },
        )

    def send_alert(
        self,
        *,
        incident_id: str,
        fault_type: str,
        operation: str | None,
        verdict: str | None,
        outcome: str,
        opened_at: float,
        closed_at: float | None,
        updated_at: float,
    ) -> bool:
        """Send a signed read-only incident summary (no raw logs, paths, or customer_id)."""
        return self._post_signed(
            "/alert",
            {
                "incident_id": incident_id,
                "machine_id": self._config.machine_id,
                "fault_type": fault_type,
                "operation": operation,
                "verdict": verdict,
                "outcome": outcome,
                "opened_at": opened_at,
                "closed_at": closed_at,
                "updated_at": updated_at,
            },
        )
