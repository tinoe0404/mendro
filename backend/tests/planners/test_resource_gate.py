"""Tests for ResourceGate checking RAM and disk before local LLM load."""

from dataclasses import dataclass

import pytest

from mendro.config.settings import LLMSettings
from mendro.models.enums import ReasonCode
from mendro.planners.resource_gate import ResourceCheckResult, ResourceGate, ResourceProbe


@dataclass
class FakeResourceProbe:
    """Fake ResourceProbe returning configured RAM/disk or raising an error."""

    ram_mb: float = 8192.0
    disk_mb: float = 16384.0
    error: Exception | None = None

    def free_ram_mb(self) -> float:
        if self.error is not None:
            raise self.error
        return self.ram_mb

    def free_disk_mb(self) -> float:
        if self.error is not None:
            raise self.error
        return self.disk_mb


def test_resource_gate_allows_when_at_or_above_thresholds() -> None:
    cfg = LLMSettings(min_free_ram_mb=6144, min_free_disk_mb=8192)
    probe = FakeResourceProbe(ram_mb=6144.0, disk_mb=8192.0)
    assert isinstance(probe, ResourceProbe)

    gate = ResourceGate(settings=cfg, probe=probe)
    result = gate.check()
    assert isinstance(result, ResourceCheckResult)
    assert result.allowed is True
    assert result.reason_code == ReasonCode.OK
    assert result.free_ram_mb == 6144.0
    assert result.free_disk_mb == 8192.0


@pytest.mark.parametrize(
    ("ram_mb", "disk_mb"),
    [
        (6143.9, 16384.0),
        (8192.0, 8191.9),
        (0.0, 0.0),
    ],
)
def test_resource_gate_blocks_when_below_threshold(ram_mb: float, disk_mb: float) -> None:
    cfg = LLMSettings(min_free_ram_mb=6144, min_free_disk_mb=8192)
    gate = ResourceGate(settings=cfg, probe=FakeResourceProbe(ram_mb=ram_mb, disk_mb=disk_mb))

    result = gate.check()
    assert result.allowed is False
    assert result.reason_code == ReasonCode.RESOURCES_INSUFFICIENT


@pytest.mark.parametrize(
    "probe",
    [
        FakeResourceProbe(error=OSError("statvfs failed")),
        FakeResourceProbe(ram_mb=-1.0, disk_mb=16384.0),
        FakeResourceProbe(ram_mb=8192.0, disk_mb=float("nan")),
    ],
)
def test_resource_gate_fails_closed_on_probe_error_or_invalid_reading(
    probe: FakeResourceProbe,
) -> None:
    cfg = LLMSettings(min_free_ram_mb=6144, min_free_disk_mb=8192)
    gate = ResourceGate(settings=cfg, probe=probe)

    result = gate.check()
    assert result.allowed is False
    assert result.reason_code == ReasonCode.RESOURCES_INSUFFICIENT
