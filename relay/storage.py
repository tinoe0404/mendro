"""SQLite persistence for the Mendro relay (Phase T8-9)."""

from __future__ import annotations

import datetime as dt
import sqlite3
from pathlib import Path
from typing import Any

from relay.models import (
    AlertPayload,
    IncidentCountResponse,
    MachineStatusResponse,
    RemoteIncidentSummaryResponse,
    SnapshotPayload,
)


def _week_start_utc(opened_at: float) -> str:
    """Return ISO Monday (YYYY-MM-DD) in UTC for an incident's opened_at timestamp."""
    day = dt.datetime.fromtimestamp(opened_at, tz=dt.UTC).date()
    monday = day - dt.timedelta(days=day.weekday())
    return monday.isoformat()


class RelayStorage:
    """Stores relay nonces, machine snapshots, and deduplicated incident summaries."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS relay_nonces (
                  machine_id TEXT NOT NULL,
                  nonce      TEXT NOT NULL,
                  seen_at    REAL NOT NULL,
                  PRIMARY KEY (machine_id, nonce)
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS relay_machines (
                  id             TEXT PRIMARY KEY,
                  name           TEXT NOT NULL,
                  health         TEXT NOT NULL,
                  last_seen      REAL NOT NULL,
                  open_incidents INTEGER NOT NULL,
                  customer_id    TEXT NOT NULL,
                  customer_name  TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS relay_incidents (
                  machine_id  TEXT NOT NULL,
                  incident_id TEXT NOT NULL,
                  customer_id TEXT NOT NULL,
                  fault_type  TEXT NOT NULL,
                  operation   TEXT,
                  verdict     TEXT,
                  outcome     TEXT NOT NULL,
                  opened_at   REAL NOT NULL,
                  closed_at   REAL,
                  updated_at  REAL NOT NULL,
                  week_start  TEXT NOT NULL,
                  PRIMARY KEY (machine_id, incident_id)
                )
                """
            )

    def close(self) -> None:
        self._conn.close()

    def record_nonce(
        self,
        machine_id: str,
        nonce: str,
        *,
        now: float,
        skew_s: float,
    ) -> bool:
        """Record a nonce; retain for 2 * skew_s so future-dated requests cannot replay."""
        cutoff = now - (2.0 * skew_s)
        with self._conn:
            self._conn.execute("DELETE FROM relay_nonces WHERE seen_at < ?", (cutoff,))
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO relay_nonces (machine_id, nonce, seen_at) VALUES (?, ?, ?)",
                (machine_id, nonce, now),
            )
            return cur.rowcount == 1

    def upsert_snapshot(
        self,
        payload: SnapshotPayload,
        *,
        customer_id: str,
        customer_name: str,
    ) -> bool:
        """Insert or update a machine status snapshot; ignore older snapshots."""
        with self._conn:
            row = self._conn.execute(
                "SELECT last_seen FROM relay_machines WHERE id = ?",
                (payload.machine_id,),
            ).fetchone()
            if row is not None and payload.last_seen < float(row["last_seen"]):
                return False
            self._conn.execute(
                """
                INSERT INTO relay_machines
                  (id, name, health, last_seen, open_incidents, customer_id, customer_name)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                  name = excluded.name,
                  health = excluded.health,
                  last_seen = excluded.last_seen,
                  open_incidents = excluded.open_incidents,
                  customer_id = excluded.customer_id,
                  customer_name = excluded.customer_name
                """,
                (
                    payload.machine_id,
                    payload.name,
                    payload.health,
                    payload.last_seen,
                    payload.open_incidents,
                    customer_id,
                    customer_name,
                ),
            )
            return True

    def upsert_alert(
        self,
        payload: AlertPayload,
        *,
        customer_id: str,
    ) -> dict[str, bool]:
        """Insert or monotonically update an incident summary without double counting."""
        week_start = _week_start_utc(payload.opened_at)
        with self._conn:
            row = self._conn.execute(
                "SELECT updated_at FROM relay_incidents WHERE machine_id = ? AND incident_id = ?",
                (payload.machine_id, payload.incident_id),
            ).fetchone()
            if row is None:
                self._conn.execute(
                    """
                    INSERT INTO relay_incidents
                      (machine_id, incident_id, customer_id, fault_type, operation, verdict,
                       outcome, opened_at, closed_at, updated_at, week_start)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        payload.machine_id,
                        payload.incident_id,
                        customer_id,
                        payload.fault_type,
                        payload.operation,
                        payload.verdict,
                        payload.outcome,
                        payload.opened_at,
                        payload.closed_at,
                        payload.updated_at,
                        week_start,
                    ),
                )
                return {"ok": True, "duplicate": False, "updated": True}

            existing_updated_at = float(row["updated_at"])
            if payload.updated_at < existing_updated_at:
                return {"ok": True, "duplicate": True, "updated": False}

            self._conn.execute(
                """
                UPDATE relay_incidents SET
                  customer_id = ?,
                  fault_type = ?,
                  operation = ?,
                  verdict = ?,
                  outcome = ?,
                  opened_at = ?,
                  closed_at = ?,
                  updated_at = ?,
                  week_start = ?
                WHERE machine_id = ? AND incident_id = ?
                """,
                (
                    customer_id,
                    payload.fault_type,
                    payload.operation,
                    payload.verdict,
                    payload.outcome,
                    payload.opened_at,
                    payload.closed_at,
                    payload.updated_at,
                    week_start,
                    payload.machine_id,
                    payload.incident_id,
                ),
            )
            return {"ok": True, "duplicate": True, "updated": True}

    def list_machines(self, *, customer_id: str | None) -> list[MachineStatusResponse]:
        if customer_id is None:
            rows = self._conn.execute(
                "SELECT * FROM relay_machines ORDER BY id ASC"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM relay_machines WHERE customer_id = ? ORDER BY id ASC",
                (customer_id,),
            ).fetchall()
        return [
            MachineStatusResponse(
                id=r["id"],
                name=r["name"],
                health=r["health"],
                last_seen=float(r["last_seen"]),
                open_incidents=int(r["open_incidents"]),
                customer_id=r["customer_id"],
                customer_name=r["customer_name"],
            )
            for r in rows
        ]

    def get_machine(
        self,
        machine_id: str,
        *,
        customer_id: str | None,
        include_recent: bool,
    ) -> dict[str, Any] | None:
        if customer_id is None:
            row = self._conn.execute(
                "SELECT * FROM relay_machines WHERE id = ?",
                (machine_id,),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT * FROM relay_machines WHERE id = ? AND customer_id = ?",
                (machine_id, customer_id),
            ).fetchone()
        if row is None:
            return None
        machine = MachineStatusResponse(
            id=row["id"],
            name=row["name"],
            health=row["health"],
            last_seen=float(row["last_seen"]),
            open_incidents=int(row["open_incidents"]),
            customer_id=row["customer_id"],
            customer_name=row["customer_name"],
        )
        recent: list[RemoteIncidentSummaryResponse] = []
        if include_recent:
            inc_rows = self._conn.execute(
                """
                SELECT * FROM relay_incidents
                WHERE machine_id = ?
                ORDER BY opened_at DESC, incident_id DESC
                LIMIT 50
                """,
                (machine_id,),
            ).fetchall()
            recent = [
                RemoteIncidentSummaryResponse(
                    id=r["incident_id"],
                    machine_id=r["machine_id"],
                    fault_type=r["fault_type"],
                    operation=r["operation"],
                    verdict=r["verdict"],
                    outcome=r["outcome"],
                    opened_at=float(r["opened_at"]),
                    closed_at=float(r["closed_at"])
                    if r["closed_at"] is not None
                    else None,
                )
                for r in inc_rows
            ]
        return {
            "machine": machine.model_dump(),
            "recent": [item.model_dump() for item in recent],
        }

    def list_counts(self, *, customer_id: str | None) -> list[IncidentCountResponse]:
        if customer_id is None:
            rows = self._conn.execute(
                """
                SELECT week_start, fault_type, customer_id, machine_id, COUNT(*) AS cnt
                FROM relay_incidents
                GROUP BY week_start, fault_type, customer_id, machine_id
                ORDER BY week_start ASC, customer_id ASC, machine_id ASC, fault_type ASC
                """
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT week_start, fault_type, customer_id, machine_id, COUNT(*) AS cnt
                FROM relay_incidents
                WHERE customer_id = ?
                GROUP BY week_start, fault_type, customer_id, machine_id
                ORDER BY week_start ASC, customer_id ASC, machine_id ASC, fault_type ASC
                """,
                (customer_id,),
            ).fetchall()
        return [
            IncidentCountResponse(
                week_start=r["week_start"],
                fault_type=r["fault_type"],
                count=int(r["cnt"]),
                customer_id=r["customer_id"],
                machine_id=r["machine_id"],
            )
            for r in rows
        ]
