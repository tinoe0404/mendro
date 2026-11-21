"""Fixed policy threshold limits operating as a safety hard floor."""

import math
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, model_validator

from mendro.detector.types import DetectionLevel
from mendro.models import Sample

_REQUIRED_KEYS: frozenset[str] = frozenset(
    {"cpu_pct", "ram_pct", "disk_pct", "disk_growth_pct_per_min"}
)


class FixedLimits(BaseModel):
    """Frozen policy threshold limits acting as a hard floor.

    All limits must be strictly positive, finite numbers.
    """

    model_config = ConfigDict(frozen=True)

    cpu_pct: float
    ram_pct: float
    disk_pct: float
    disk_growth_pct_per_min: float

    @model_validator(mode="after")
    def validate_rules(self) -> "FixedLimits":
        for metric in ("cpu_pct", "ram_pct", "disk_pct", "disk_growth_pct_per_min"):
            val = getattr(self, metric)
            if not math.isfinite(val) or val <= 0.0:
                raise ValueError(f"{metric} must be a finite positive number")
        return self

    @classmethod
    def from_thresholds(cls, thresholds: Mapping[str, float]) -> "FixedLimits":
        """Build FixedLimits from a mapping of policy thresholds.

        Args:
            thresholds: Mapping containing policy threshold values.

        Returns:
            FixedLimits: Validated frozen limits instance.

        Raises:
            ValueError: If required keys are missing or unknown keys are present.
        """
        given_keys = set(thresholds.keys())
        missing = sorted(_REQUIRED_KEYS - given_keys)
        if missing:
            raise ValueError(f"Missing threshold keys: {', '.join(missing)}")
        unknown = sorted(given_keys - _REQUIRED_KEYS)
        if unknown:
            raise ValueError(f"Unknown threshold keys: {', '.join(unknown)}")

        return cls(
            cpu_pct=thresholds["cpu_pct"],
            ram_pct=thresholds["ram_pct"],
            disk_pct=thresholds["disk_pct"],
            disk_growth_pct_per_min=thresholds["disk_growth_pct_per_min"],
        )

    def level(self, sample: Sample) -> DetectionLevel:
        """Evaluate whether any metric in the sample breaches fixed limits.

        Returns:
            DetectionLevel: UPPER if any metric is at or above its limit,
                otherwise NORMAL.
        """
        if (
            sample.cpu_pct >= self.cpu_pct
            or sample.ram_pct >= self.ram_pct
            or sample.disk_pct >= self.disk_pct
            or sample.disk_growth_pct_per_min >= self.disk_growth_pct_per_min
        ):
            return DetectionLevel.UPPER
        return DetectionLevel.NORMAL
