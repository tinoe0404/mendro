"""Read-only HMAC-signed FastAPI cloud relay for Mendro (Phase T8-9)."""

from __future__ import annotations

import hashlib
import hmac
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from pydantic import ValidationError

from relay.models import AlertPayload, SnapshotPayload
from relay.storage import RelayStorage


@dataclass(frozen=True)
class MachineRecord:
    """Server-side machine registry entry holding the real HMAC shared secret."""

    machine_id: str
    customer_id: str
    customer_name: str
    secret: str


@dataclass(frozen=True)
class ReadTokenRecord:
    """Server-side read token entry scoping GET endpoints."""

    token_sha256: str
    role: Literal["owner", "admin"]
    customer_id: str | None


def compute_signature(
    *,
    secret: str,
    timestamp: str,
    nonce: str,
    method: str,
    path: str,
    body: bytes,
) -> str:
    """Compute hex HMAC-SHA256 signature for an agent-to-relay request."""
    body_hash = hashlib.sha256(body).hexdigest()
    canonical = f"{timestamp}.{nonce}.{method}.{path}.{body_hash}".encode()
    return hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def create_app(
    *,
    db_path: str | Path,
    machines: Mapping[str, MachineRecord],
    read_tokens: Sequence[ReadTokenRecord],
    clock: Callable[[], float] = time.time,
    skew_s: float = 300.0,
) -> FastAPI:
    """Create the standalone read-only Mendro relay FastAPI application."""
    storage = RelayStorage(db_path)
    machine_map = dict(machines)
    for mid, record in machine_map.items():
        if not record.secret.strip():
            raise ValueError(f"Machine {mid!r} must have a non-empty HMAC secret")
    token_list = tuple(read_tokens)
    for entry in token_list:
        if entry.role == "owner" and not (
            entry.customer_id and entry.customer_id.strip()
        ):
            raise ValueError("Owner read tokens must specify a non-empty customer_id")
    app = FastAPI(title="Mendro Relay", version="0.1.0")

    def _verify_hmac(request: Request, body: bytes) -> MachineRecord:
        machine_id = request.headers.get("X-Mendro-Machine", "").strip()
        ts_raw = request.headers.get("X-Mendro-Timestamp", "").strip()
        nonce = request.headers.get("X-Mendro-Nonce", "").strip()
        signature = request.headers.get("X-Mendro-Signature", "").strip()
        if not machine_id or not ts_raw or not nonce or not signature:
            raise HTTPException(status_code=401, detail="Missing signing headers")

        record = machine_map.get(machine_id)
        if record is None:
            raise HTTPException(status_code=401, detail="Unknown machine")

        try:
            ts_int = int(ts_raw)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail="Invalid timestamp") from exc

        now = clock()
        if abs(now - float(ts_int)) > skew_s:
            raise HTTPException(
                status_code=401, detail="Timestamp outside allowed window"
            )

        expected = compute_signature(
            secret=record.secret,
            timestamp=ts_raw,
            nonce=nonce,
            method=request.method.upper(),
            path=request.url.path,
            body=body,
        )
        if not hmac.compare_digest(expected, signature):
            raise HTTPException(status_code=401, detail="Invalid signature")

        if not storage.record_nonce(machine_id, nonce, now=now, skew_s=skew_s):
            raise HTTPException(status_code=409, detail="Replayed nonce")

        return record

    def _require_read_token(request: Request) -> ReadTokenRecord:
        # Fail closed when no read tokens are configured.
        if not token_list:
            raise HTTPException(status_code=503, detail="Read access is not configured")
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Missing bearer token")
        raw_token = auth[len("Bearer ") :].strip()
        if not raw_token:
            raise HTTPException(status_code=401, detail="Missing bearer token")
        digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        for entry in token_list:
            if hmac.compare_digest(entry.token_sha256, digest):
                return entry
        raise HTTPException(status_code=401, detail="Invalid bearer token")

    @app.get("/health")
    def health() -> dict[str, bool]:
        return {"ok": True}

    @app.post("/snapshot")
    async def post_snapshot(request: Request) -> dict[str, bool]:
        body = await request.body()
        record = _verify_hmac(request, body)
        try:
            payload = SnapshotPayload.model_validate_json(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        if payload.machine_id != record.machine_id:
            raise HTTPException(
                status_code=403, detail="machine_id does not match signer"
            )
        updated = storage.upsert_snapshot(
            payload,
            customer_id=record.customer_id,
            customer_name=record.customer_name,
        )
        if not updated:
            return {"ok": True, "updated": False}
        return {"ok": True}

    @app.post("/alert")
    async def post_alert(request: Request) -> dict[str, bool]:
        body = await request.body()
        record = _verify_hmac(request, body)
        try:
            payload = AlertPayload.model_validate_json(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        if payload.machine_id != record.machine_id:
            raise HTTPException(
                status_code=403, detail="machine_id does not match signer"
            )
        return storage.upsert_alert(payload, customer_id=record.customer_id)

    @app.get("/machines")
    def get_machines(request: Request) -> list[dict[str, Any]]:
        token = _require_read_token(request)
        scoped_customer = None if token.role == "admin" else token.customer_id
        return [
            m.model_dump() for m in storage.list_machines(customer_id=scoped_customer)
        ]

    @app.get("/machines/{machine_id}")
    def get_machine(machine_id: str, request: Request) -> dict[str, Any]:
        token = _require_read_token(request)
        scoped_customer = None if token.role == "admin" else token.customer_id
        include_recent = token.role == "owner"
        result = storage.get_machine(
            machine_id,
            customer_id=scoped_customer,
            include_recent=include_recent,
        )
        if result is None:
            raise HTTPException(status_code=404, detail="Machine not found")
        return result

    @app.get("/incidents/counts")
    def get_incident_counts(request: Request) -> list[dict[str, Any]]:
        token = _require_read_token(request)
        scoped_customer = None if token.role == "admin" else token.customer_id
        return [
            c.model_dump() for c in storage.list_counts(customer_id=scoped_customer)
        ]

    return app
