"""Tests for the read-only HMAC-signed Mendro relay (Phase T8-9)."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

from fastapi.testclient import TestClient

from relay.app import MachineRecord, ReadTokenRecord, create_app


class _FakeClock:
    def __init__(self, now: float = 1700000000.0) -> None:
        self._now = now

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += seconds


def _sign(
    *,
    secret: str,
    machine_id: str,
    timestamp: int,
    nonce: str,
    method: str,
    path: str,
    body: bytes,
) -> dict[str, str]:
    body_hash = hashlib.sha256(body).hexdigest()
    canonical = f"{timestamp}.{nonce}.{method}.{path}.{body_hash}".encode()
    sig = hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    return {
        "X-Mendro-Machine": machine_id,
        "X-Mendro-Timestamp": str(timestamp),
        "X-Mendro-Nonce": nonce,
        "X-Mendro-Signature": sig,
        "Content-Type": "application/json",
    }


def _build_client(
    tmp_path: Path, *, with_tokens: bool = True
) -> tuple[TestClient, _FakeClock]:
    clock = _FakeClock(1700000000.0)
    machines = {
        "m-001": MachineRecord(
            machine_id="m-001",
            customer_id="cust-a",
            customer_name="Shop A",
            secret="secret-a",
        ),
        "m-002": MachineRecord(
            machine_id="m-002",
            customer_id="cust-b",
            customer_name="Shop B",
            secret="secret-b",
        ),
    }
    tokens: list[ReadTokenRecord] = []
    if with_tokens:
        tokens = [
            ReadTokenRecord(
                token_sha256=hashlib.sha256(b"owner-a-tok").hexdigest(),
                role="owner",
                customer_id="cust-a",
            ),
            ReadTokenRecord(
                token_sha256=hashlib.sha256(b"admin-tok").hexdigest(),
                role="admin",
                customer_id=None,
            ),
        ]
    app = create_app(
        db_path=tmp_path / "relay.db",
        machines=machines,
        read_tokens=tokens,
        clock=clock.now,
    )
    return TestClient(app), clock


def test_read_routes_fail_closed_when_no_tokens_configured(tmp_path: Path) -> None:
    client, _ = _build_client(tmp_path, with_tokens=False)
    for path in ("/machines", "/machines/m-001", "/incidents/counts"):
        assert client.get(path).status_code == 503
        assert (
            client.get(path, headers={"Authorization": "Bearer anything"}).status_code
            == 503
        )


def test_snapshot_hmac_nonce_replay_and_identity_binding(tmp_path: Path) -> None:
    client, clock = _build_client(tmp_path)
    ts = int(clock.now())
    payload = {
        "machine_id": "m-001",
        "name": "Till 1",
        "health": "healthy",
        "last_seen": clock.now(),
        "open_incidents": 0,
    }
    body = json.dumps(payload).encode("utf-8")

    # Missing headers -> 401
    assert client.post("/snapshot", content=body).status_code == 401

    # Unknown machine -> 401
    unknown_headers = _sign(
        secret="secret-a",
        machine_id="unknown-machine",
        timestamp=ts,
        nonce="n-unk",
        method="POST",
        path="/snapshot",
        body=body,
    )
    assert (
        client.post("/snapshot", content=body, headers=unknown_headers).status_code
        == 401
    )

    # Bad signature -> 401
    bad_headers = _sign(
        secret="wrong-secret",
        machine_id="m-001",
        timestamp=ts,
        nonce="n1",
        method="POST",
        path="/snapshot",
        body=body,
    )
    assert (
        client.post("/snapshot", content=body, headers=bad_headers).status_code == 401
    )

    # Expired timestamp -> 401
    old_headers = _sign(
        secret="secret-a",
        machine_id="m-001",
        timestamp=ts - 301,
        nonce="n2",
        method="POST",
        path="/snapshot",
        body=body,
    )
    assert (
        client.post("/snapshot", content=body, headers=old_headers).status_code == 401
    )

    # Valid send -> 200
    good_headers = _sign(
        secret="secret-a",
        machine_id="m-001",
        timestamp=ts,
        nonce="n3",
        method="POST",
        path="/snapshot",
        body=body,
    )
    assert (
        client.post("/snapshot", content=body, headers=good_headers).status_code == 200
    )

    # Replayed nonce -> 409
    assert (
        client.post("/snapshot", content=body, headers=good_headers).status_code == 409
    )

    # Body machine_id mismatch with signer -> 403
    mismatch_payload = dict(payload, machine_id="m-002")
    mismatch_body = json.dumps(mismatch_payload).encode("utf-8")
    mismatch_headers = _sign(
        secret="secret-a",
        machine_id="m-001",
        timestamp=ts,
        nonce="n4",
        method="POST",
        path="/snapshot",
        body=mismatch_body,
    )
    assert (
        client.post(
            "/snapshot", content=mismatch_body, headers=mismatch_headers
        ).status_code
        == 403
    )

    # Alert body machine_id mismatch with signer -> 403
    alert_mismatch_body = json.dumps(
        {
            "incident_id": "INC-BAD-SIGNER",
            "machine_id": "m-002",
            "fault_type": "disk_temp_files",
            "operation": "clear_temp",
            "verdict": "APPROVE",
            "outcome": "fixed",
            "opened_at": clock.now(),
            "closed_at": clock.now() + 10.0,
            "updated_at": clock.now() + 10.0,
        }
    ).encode("utf-8")
    alert_mismatch_headers = _sign(
        secret="secret-a",
        machine_id="m-001",
        timestamp=ts,
        nonce="n4b",
        method="POST",
        path="/alert",
        body=alert_mismatch_body,
    )
    assert (
        client.post(
            "/alert", content=alert_mismatch_body, headers=alert_mismatch_headers
        ).status_code
        == 403
    )

    # Spoofed customer_id / extra raw telemetry rejected -> 422
    spoof_body = json.dumps(dict(payload, customer_id="cust-b")).encode("utf-8")
    spoof_headers = _sign(
        secret="secret-a",
        machine_id="m-001",
        timestamp=ts,
        nonce="n5",
        method="POST",
        path="/snapshot",
        body=spoof_body,
    )
    assert (
        client.post("/snapshot", content=spoof_body, headers=spoof_headers).status_code
        == 422
    )


def test_alert_monotonic_upsert_no_double_count_and_week_bucketing(
    tmp_path: Path,
) -> None:
    client, clock = _build_client(tmp_path)
    ts = int(clock.now())
    # Opened two weeks earlier: 2023-11-01 (Monday of that week is 2023-10-30)
    opened_at = 1698840000.0

    def post_alert(nonce: str, outcome: str, updated_at: float) -> dict[str, object]:
        payload = {
            "incident_id": "INC-100",
            "machine_id": "m-001",
            "fault_type": "disk_temp_files",
            "operation": "clear_temp",
            "verdict": "APPROVE",
            "outcome": outcome,
            "opened_at": opened_at,
            "closed_at": updated_at if outcome == "fixed" else None,
            "updated_at": updated_at,
        }
        body = json.dumps(payload).encode("utf-8")
        headers = _sign(
            secret="secret-a",
            machine_id="m-001",
            timestamp=ts,
            nonce=nonce,
            method="POST",
            path="/alert",
            body=body,
        )
        resp = client.post("/alert", content=body, headers=headers)
        assert resp.status_code == 200
        return resp.json()  # type: ignore[no-any-return]

    r1 = post_alert("a1", "deferred", opened_at + 10.0)
    assert r1 == {"ok": True, "duplicate": False, "updated": True}

    # Newer summary updates in place, no double count
    r2 = post_alert("a2", "fixed", opened_at + 60.0)
    assert r2 == {"ok": True, "duplicate": True, "updated": True}

    # Older summary never overwrites newer
    r3 = post_alert("a3", "blocked", opened_at + 20.0)
    assert r3 == {"ok": True, "duplicate": True, "updated": False}

    owner_headers = {"Authorization": "Bearer owner-a-tok"}
    counts = client.get("/incidents/counts", headers=owner_headers).json()
    assert len(counts) == 1
    assert counts[0]["count"] == 1
    assert counts[0]["customer_id"] == "cust-a"
    assert counts[0]["week_start"] == "2023-10-30"

    # Register machine snapshot so GET /machines/m-001 returns 200
    snap_body = json.dumps(
        {
            "machine_id": "m-001",
            "name": "Till 1",
            "health": "healthy",
            "last_seen": clock.now(),
            "open_incidents": 0,
        }
    ).encode("utf-8")
    snap_headers = _sign(
        secret="secret-a",
        machine_id="m-001",
        timestamp=ts,
        nonce="snap-0",
        method="POST",
        path="/snapshot",
        body=snap_body,
    )
    assert (
        client.post("/snapshot", content=snap_body, headers=snap_headers).status_code
        == 200
    )

    machine_detail = client.get("/machines/m-001", headers=owner_headers).json()
    assert len(machine_detail["recent"]) == 1
    assert machine_detail["recent"][0]["outcome"] == "fixed"


def test_scoping_ignores_client_headers_and_hides_recent_from_admin(
    tmp_path: Path,
) -> None:
    client, clock = _build_client(tmp_path)
    ts = int(clock.now())
    for mid, secret, nonce in (
        ("m-001", "secret-a", "s1"),
        ("m-002", "secret-b", "s2"),
    ):
        body = json.dumps(
            {
                "machine_id": mid,
                "name": f"Machine {mid}",
                "health": "healthy",
                "last_seen": clock.now(),
                "open_incidents": 0,
            }
        ).encode("utf-8")
        headers = _sign(
            secret=secret,
            machine_id=mid,
            timestamp=ts,
            nonce=nonce,
            method="POST",
            path="/snapshot",
            body=body,
        )
        assert (
            client.post("/snapshot", content=body, headers=headers).status_code == 200
        )

    # Owner A tries to spoof X-Customer-Id / X-Role headers
    owner_headers = {
        "Authorization": "Bearer owner-a-tok",
        "X-Customer-Id": "cust-b",
        "X-Role": "admin",
    }
    machines_a = client.get("/machines", headers=owner_headers).json()
    assert [m["id"] for m in machines_a] == ["m-001"]
    assert client.get("/machines/m-002", headers=owner_headers).status_code == 404

    # Admin sees all machines but never incident summaries
    admin_headers = {"Authorization": "Bearer admin-tok"}
    machines_all = client.get("/machines", headers=admin_headers).json()
    assert sorted(m["id"] for m in machines_all) == ["m-001", "m-002"]
    detail = client.get("/machines/m-001", headers=admin_headers).json()
    assert detail["recent"] == []


def test_openapi_has_no_command_endpoints(tmp_path: Path) -> None:
    client, _ = _build_client(tmp_path)
    paths = set(client.get("/openapi.json").json()["paths"].keys())
    for forbidden in ("/command", "/exec", "/restart", "/inject"):
        assert forbidden not in paths


def test_create_app_refuses_owner_token_without_customer_id(tmp_path: Path) -> None:
    import pytest

    with pytest.raises(ValueError, match="customer_id"):
        create_app(
            db_path=tmp_path / "relay.db",
            machines={
                "m-001": MachineRecord(
                    machine_id="m-001",
                    customer_id="cust-a",
                    customer_name="Shop A",
                    secret="secret-a",
                )
            },
            read_tokens=[
                ReadTokenRecord(
                    token_sha256=hashlib.sha256(b"bad-owner").hexdigest(),
                    role="owner",
                    customer_id=None,
                )
            ],
        )


def test_create_app_refuses_empty_machine_secret(tmp_path: Path) -> None:
    import pytest

    with pytest.raises(ValueError, match="secret"):
        create_app(
            db_path=tmp_path / "relay.db",
            machines={
                "m-001": MachineRecord(
                    machine_id="m-001",
                    customer_id="cust-a",
                    customer_name="Shop A",
                    secret="   ",
                )
            },
            read_tokens=[],
        )


def test_future_timestamp_nonce_cannot_be_replayed_while_still_valid(
    tmp_path: Path,
) -> None:
    client, clock = _build_client(tmp_path)
    future_ts = int(clock.now()) + 300
    body = json.dumps(
        {
            "machine_id": "m-001",
            "name": "Till 1",
            "health": "healthy",
            "last_seen": float(future_ts),
            "open_incidents": 0,
        }
    ).encode("utf-8")
    headers = _sign(
        secret="secret-a",
        machine_id="m-001",
        timestamp=future_ts,
        nonce="future-n1",
        method="POST",
        path="/snapshot",
        body=body,
    )
    assert client.post("/snapshot", content=body, headers=headers).status_code == 200

    # Advance past skew_s (301s): future_ts is still within ±300s of clock.now()!
    clock.advance(301.0)
    # Trigger cleanup with another valid request first
    other_body = json.dumps(
        {
            "machine_id": "m-001",
            "name": "Till 1",
            "health": "healthy",
            "last_seen": clock.now(),
            "open_incidents": 0,
        }
    ).encode("utf-8")
    other_headers = _sign(
        secret="secret-a",
        machine_id="m-001",
        timestamp=int(clock.now()),
        nonce="trigger-cleanup",
        method="POST",
        path="/snapshot",
        body=other_body,
    )
    assert (
        client.post("/snapshot", content=other_body, headers=other_headers).status_code
        == 200
    )

    # Replaying future-n1 must still be rejected with 409
    assert client.post("/snapshot", content=body, headers=headers).status_code == 409


def test_older_snapshot_does_not_replace_newer_one(tmp_path: Path) -> None:
    client, clock = _build_client(tmp_path)
    ts = int(clock.now())

    def post_snap(nonce: str, last_seen: float, health: str) -> dict[str, bool]:
        body = json.dumps(
            {
                "machine_id": "m-001",
                "name": "Till 1",
                "health": health,
                "last_seen": last_seen,
                "open_incidents": 0,
            }
        ).encode("utf-8")
        headers = _sign(
            secret="secret-a",
            machine_id="m-001",
            timestamp=ts,
            nonce=nonce,
            method="POST",
            path="/snapshot",
            body=body,
        )
        resp = client.post("/snapshot", content=body, headers=headers)
        assert resp.status_code == 200
        return resp.json()  # type: ignore[no-any-return]

    assert post_snap("sn-new", clock.now() + 100.0, "incident") == {"ok": True}
    assert post_snap("sn-old", clock.now() + 10.0, "healthy") == {
        "ok": True,
        "updated": False,
    }

    owner_headers = {"Authorization": "Bearer owner-a-tok"}
    machine = client.get("/machines/m-001", headers=owner_headers).json()["machine"]
    assert machine["health"] == "incident"
    assert machine["last_seen"] == clock.now() + 100.0


def test_relay_accepts_all_nine_outcomes(tmp_path: Path) -> None:
    client, clock = _build_client(tmp_path)
    ts = int(clock.now())
    expected_outcomes = (
        "fixed",
        "fix_failed",
        "rolled_back",
        "undo_failed",
        "blocked",
        "deferred",
        "not_run",
        "no_plan",
        "cleared",
    )
    for idx, outcome in enumerate(expected_outcomes):
        body = json.dumps(
            {
                "incident_id": f"INC-OUT-{idx}",
                "machine_id": "m-001",
                "fault_type": "disk_temp_files",
                "operation": None
                if outcome in {"no_plan", "cleared"}
                else "clear_temp",
                "verdict": None if outcome in {"no_plan", "cleared"} else "APPROVE",
                "outcome": outcome,
                "opened_at": clock.now(),
                "closed_at": clock.now() + 10.0,
                "updated_at": clock.now() + 10.0,
            }
        ).encode("utf-8")
        headers = _sign(
            secret="secret-a",
            machine_id="m-001",
            timestamp=ts,
            nonce=f"out-{idx}",
            method="POST",
            path="/alert",
            body=body,
        )
        resp = client.post("/alert", content=body, headers=headers)
        assert resp.status_code == 200, f"{outcome}: {resp.text}"
