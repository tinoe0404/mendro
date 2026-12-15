"""Resource gate checking free RAM and disk before loading the local LLM."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from mendro.config.settings import LLMSettings
from mendro.models.enums import ReasonCode


@runtime_checkable
class ResourceProbe(Protocol):
    """Protocol for probing available system RAM and disk space in MiB."""

    def free_ram_mb(self) -> float:
        """Return currently available RAM in MiB."""
        ...

    def free_disk_mb(self) -> float:
        """Return currently available disk space in MiB."""
        ...


@dataclass(frozen=True)
class ResourceCheckResult:
    """Frozen result of a ResourceGate check."""

    allowed: bool
    reason_code: ReasonCode
    free_ram_mb: float | None
    free_disk_mb: float | None
    detail: str


class ResourceGate:
    """Checks free RAM and disk against LLMSettings thresholds before model load."""

    def __init__(self, settings: LLMSettings, probe: ResourceProbe) -> None:
        self._settings = settings
        self._probe = probe

    def check(self) -> ResourceCheckResult:
        """Return an allowed/blocked ResourceCheckResult, failing closed on errors."""
        try:
            ram_mb = float(self._probe.free_ram_mb())
            disk_mb = float(self._probe.free_disk_mb())
        except Exception as exc:
            return ResourceCheckResult(
                allowed=False,
                reason_code=ReasonCode.RESOURCES_INSUFFICIENT,
                free_ram_mb=None,
                free_disk_mb=None,
                detail=f"Resource probe failed: {exc}",
            )

        if (
            not math.isfinite(ram_mb)
            or not math.isfinite(disk_mb)
            or ram_mb < 0.0
            or disk_mb < 0.0
        ):
            return ResourceCheckResult(
                allowed=False,
                reason_code=ReasonCode.RESOURCES_INSUFFICIENT,
                free_ram_mb=None,
                free_disk_mb=None,
                detail="Resource probe returned non-finite or negative reading",
            )

        if (
            ram_mb < self._settings.min_free_ram_mb
            or disk_mb < self._settings.min_free_disk_mb
        ):
            return ResourceCheckResult(
                allowed=False,
                reason_code=ReasonCode.RESOURCES_INSUFFICIENT,
                free_ram_mb=ram_mb,
                free_disk_mb=disk_mb,
                detail=(
                    f"Free RAM {ram_mb:.1f} MiB / disk {disk_mb:.1f} MiB below "
                    f"thresholds ({self._settings.min_free_ram_mb} MiB / "
                    f"{self._settings.min_free_disk_mb} MiB)"
                ),
            )

        return ResourceCheckResult(
            allowed=True,
            reason_code=ReasonCode.OK,
            free_ram_mb=ram_mb,
            free_disk_mb=disk_mb,
            detail="Free RAM and disk meet local LLM thresholds",
        )
