"""Protocols for fault injection scripts."""

from __future__ import annotations

from typing import Any, Protocol

from testbed.faults.labels import Clock
from testbed.scripts.ports import MetricsReader, ServiceControl, Sleeper

__all__ = [
    "AdminPort",
    "Clock",
    "ConfigPort",
    "MetricsReader",
    "ServiceControl",
    "Sleeper",
]


class AdminPort(Protocol):
    """Port for toggling shopapp admin fault flags."""

    def set_flag(self, name: str, enabled: bool) -> None:
        """Set a named fault flag on the shopapp admin endpoint."""
        ...


class ConfigPort(Protocol):
    """Port for reading, writing, and checksummed backing up of settings.yaml."""

    def read_yaml(self) -> dict[str, Any]:
        """Read and parse settings.yaml."""
        ...

    def write_yaml_atomic(self, data: dict[str, Any]) -> None:
        """Write settings.yaml atomically."""
        ...

    def save_backup(self) -> None:
        """Save settings.yaml to settings.yaml.bak with its SHA-256 checksum."""
        ...

    def restore_from_backup(self) -> None:
        """Verify SHA-256 and restore settings.yaml from settings.yaml.bak."""
        ...
