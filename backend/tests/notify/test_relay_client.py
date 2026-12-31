"""Tests for the HMAC-signing agent RelayClient (Phase T8-10)."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

import httpx

from mendro.models.clock import FakeClock
from mendro.notify.relay_client import RelayClient, RelayClientConfig


def test_relay_client_signs_snapshot_and_alert_headers() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"ok": True})

    cfg = RelayClientConfig(
        relay_url="https://relay.example.local",
        machine_id="m-001",
        shared_secret="super-secret-key",
    )
    clock = FakeClock(1700000000.0)
    nonces = iter(["nonce-1", "nonce-2"])
    client = RelayClient(
        cfg,
        clock=clock,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        nonce_factory=lambda: next(nonces),
    )

    assert client.send_snapshot(
        name="Till 1",
        health="healthy",
        last_seen=1700000000.0,
        open_incidents=0,
    )
    assert client.send_alert(
        incident_id="INC-1",
        fault_type="disk_temp_files",
        operation="clear_temp",
        verdict="APPROVE",
        outcome="fixed",
        opened_at=1699999900.0,
        closed_at=1699999960.0,
        updated_at=1699999960.0,
    )

    assert len(captured) == 2
    for req, expected_path, expected_nonce in (
        (captured[0], "/snapshot", "nonce-1"),
        (captured[1], "/alert", "nonce-2"),
    ):
        assert req.url.path == expected_path
        assert req.headers["X-Mendro-Machine"] == "m-001"
        assert req.headers["X-Mendro-Timestamp"] == "1700000000"
        assert req.headers["X-Mendro-Nonce"] == expected_nonce
        body_hash = hashlib.sha256(req.content).hexdigest()
        canonical = f"1700000000.{expected_nonce}.POST.{expected_path}.{body_hash}".encode()
        expected_sig = hmac.new(b"super-secret-key", canonical, hashlib.sha256).hexdigest()
        assert req.headers["X-Mendro-Signature"] == expected_sig
        parsed = json.loads(req.content.decode("utf-8"))
        assert parsed["machine_id"] == "m-001"
        assert "customer_id" not in parsed


def test_relay_client_returns_false_on_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    cfg = RelayClientConfig(
        relay_url="https://relay.example.local",
        machine_id="m-001",
        shared_secret="super-secret-key",
    )
    client = RelayClient(
        cfg,
        clock=FakeClock(1700000000.0),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert (
        client.send_snapshot(
            name="Till 1",
            health="healthy",
            last_seen=1700000000.0,
            open_incidents=0,
        )
        is False
    )


def test_relay_client_round_trips_against_real_relay_app(tmp_path: Any) -> None:
    import sys
    from pathlib import Path

    from fastapi.testclient import TestClient

    repo_root = Path(__file__).resolve().parents[3]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from relay.app import MachineRecord, ReadTokenRecord, create_app

    clock = FakeClock(1700000000.0)
    app = create_app(
        db_path=tmp_path / "relay.db",
        machines={
            "m-001": MachineRecord(
                machine_id="m-001",
                customer_id="cust-a",
                customer_name="Shop A",
                secret="shared-secret-1",
            )
        },
        read_tokens=[
            ReadTokenRecord(
                token_sha256=hashlib.sha256(b"tok-a").hexdigest(),
                role="owner",
                customer_id="cust-a",
            )
        ],
        clock=clock.now,
    )
    test_client = TestClient(app)
    relay_client = RelayClient(
        RelayClientConfig(
            relay_url="http://testserver",
            machine_id="m-001",
            shared_secret="shared-secret-1",
        ),
        clock=clock,
        http_client=test_client,
    )

    assert relay_client.send_snapshot(
        name="Till 1",
        health="healthy",
        last_seen=clock.now(),
        open_incidents=0,
    )
    assert relay_client.send_alert(
        incident_id="INC-RT-1",
        fault_type="disk_temp_files",
        operation="clear_temp",
        verdict="APPROVE",
        outcome="fixed",
        opened_at=clock.now() - 100.0,
        closed_at=clock.now(),
        updated_at=clock.now(),
    )

    detail = test_client.get(
        "/machines/m-001",
        headers={"Authorization": "Bearer tok-a"},
    ).json()
    assert detail["machine"]["customer_id"] == "cust-a"
    assert len(detail["recent"]) == 1
    assert detail["recent"][0]["id"] == "INC-RT-1"
