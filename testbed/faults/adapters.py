"""Real OS/HTTP adapters for fault injection scripts."""

from __future__ import annotations

import hashlib
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import yaml

from testbed.faults.labels import LabelStore
from testbed.faults.ports import (
    AdminPort,
    Clock,
    ConfigPort,
    MetricsReader,
    ServiceControl,
    Sleeper,
)
from testbed.loopback import validate_loopback_url
from testbed.sandbox import SandboxGuard
from testbed.scripts.adapters import (
    PsutilMetricsReader,
    SystemdServiceControl,
    SystemSleeper,
)
from testbed.settings import TestbedSettings

DEFAULT_ADMIN_BASE_URL = "http://127.0.0.1:8000"
BACKUP_SUFFIX = ".bak"
CHECKSUM_SUFFIX = ".bak.sha256"


class RealClock:
    """Wall-clock adapter returning POSIX seconds."""

    def time(self) -> float:
        """Return current POSIX timestamp in seconds."""
        return time.time()


class HttpxAdminPort:
    """AdminPort backed by httpx bound strictly to loopback http://127.0.0.1:8000."""

    def __init__(
        self,
        base_url: str = DEFAULT_ADMIN_BASE_URL,
        timeout: float = 5.0,
        transport: Any = None,
    ) -> None:
        validated = validate_loopback_url(base_url)
        kwargs: dict[str, Any] = {
            "base_url": validated,
            "timeout": timeout,
            "trust_env": False,
            "follow_redirects": False,
        }
        if transport is not None:
            kwargs["transport"] = transport
        self._client = httpx.Client(**kwargs)

    def set_flag(self, name: str, enabled: bool) -> None:
        """Toggle a shopapp admin fault flag via POST /admin/faults/{name}."""
        resp = self._client.post(f"/admin/faults/{name}", json={"enabled": enabled})
        if not (200 <= resp.status_code < 300):
            raise RuntimeError(
                f"Admin endpoint /admin/faults/{name} failed with status {resp.status_code}"
            )


class SandboxConfigPort:
    """ConfigPort operating inside SandboxGuard with atomic writes and SHA-256 backups."""

    def __init__(self, settings: TestbedSettings, guard: SandboxGuard) -> None:
        self._settings = settings
        self._guard = guard

    def _paths(self) -> tuple[Path, Path, Path]:
        config_dir = self._guard.resolve(self._settings.config_dir)
        cfg = self._guard.resolve(config_dir / self._settings.config_file.name)
        bak = self._guard.resolve(
            config_dir / f"{self._settings.config_file.name}{BACKUP_SUFFIX}"
        )
        sha = self._guard.resolve(
            config_dir / f"{self._settings.config_file.name}{CHECKSUM_SUFFIX}"
        )
        return cfg, bak, sha

    def _atomic_write_bytes(self, target: Path, raw: bytes) -> None:
        resolved_dir = self._guard.resolve(target.parent)
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=resolved_dir,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=True,
        ) as tmp:
            tmp.write(raw)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(tmp.name, target)

    def read_yaml(self) -> dict[str, Any]:
        """Read and parse settings.yaml inside the sandbox."""
        cfg, _, _ = self._paths()
        loaded = yaml.safe_load(cfg.read_text(encoding="utf-8"))
        if loaded is None:
            return {}
        if not isinstance(loaded, dict):
            raise TypeError(f"Expected mapping in {cfg}, got {type(loaded).__name__}")
        return dict(loaded)

    def write_yaml_atomic(self, data: dict[str, Any]) -> None:
        """Serialize and atomically replace settings.yaml."""
        cfg, _, _ = self._paths()
        text = yaml.safe_dump(data, sort_keys=False)
        self._atomic_write_bytes(cfg, text.encode("utf-8"))

    def save_backup(self) -> None:
        """Save settings.yaml to settings.yaml.bak and record its SHA-256 checksum."""
        cfg, bak, sha = self._paths()
        raw = cfg.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        self._atomic_write_bytes(bak, raw)
        self._atomic_write_bytes(sha, f"{digest}\n".encode())

    def restore_from_backup(self) -> None:
        """Verify SHA-256 of settings.yaml.bak and atomically restore settings.yaml."""
        cfg, bak, sha = self._paths()
        if not bak.is_file() or not sha.is_file():
            raise FileNotFoundError(f"Backup or checksum file missing: {bak}, {sha}")
        raw = bak.read_bytes()
        expected = sha.read_text(encoding="utf-8").strip()
        actual = hashlib.sha256(raw).hexdigest()
        if actual != expected:
            raise ValueError(
                f"Backup checksum mismatch for {bak}: expected {expected}, got {actual}"
            )
        self._atomic_write_bytes(cfg, raw)


@dataclass(frozen=True)
class FaultAdapters:
    """Bundle of ports required by the fault runner."""

    admin: AdminPort
    services: ServiceControl
    config: ConfigPort
    metrics: MetricsReader
    clock: Clock
    sleeper: Sleeper
    store: LabelStore


def build_real_adapters(
    settings: TestbedSettings, guard: SandboxGuard
) -> FaultAdapters:
    """Construct real adapters (call only after SandboxGuard.require_mounted)."""
    clock = RealClock()
    return FaultAdapters(
        admin=HttpxAdminPort(),
        services=SystemdServiceControl(),
        config=SandboxConfigPort(settings=settings, guard=guard),
        metrics=PsutilMetricsReader(),
        clock=clock,
        sleeper=SystemSleeper(),
        store=LabelStore(labels_dir=settings.labels_dir, clock=clock),
    )
