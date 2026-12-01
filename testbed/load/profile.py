"""Load profile: frozen configuration for the load generator."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LoadProfile:
    """Frozen load generator configuration.

    All rate and weight values are validated at construction time.
    Defaults are proposals only; CPU band calibration happens in the VM later.
    """

    seed: int = 42
    base_rps: float = 5.0
    cycle_period_s: float = 300.0
    cycle_amplitude: float = 0.3
    burst_probability_per_min: float = 0.5
    burst_multiplier: float = 3.0
    burst_duration_s: float = 5.0
    max_requests_per_step: int = 50

    # Mix weights (must sum > 0)
    weight_read: float = 50.0
    weight_write: float = 20.0
    weight_sale: float = 15.0
    weight_export: float = 10.0
    weight_report: float = 5.0

    # Export and report tuning
    export_per_min: float = 2.0
    report_unique_fraction: float = 0.5

    def __post_init__(self) -> None:
        """Validate all fields at construction time."""
        if self.base_rps < 0:
            raise ValueError(f"base_rps must be >= 0, got {self.base_rps}")
        if self.cycle_period_s <= 0:
            raise ValueError(f"cycle_period_s must be > 0, got {self.cycle_period_s}")
        if not (0.0 <= self.cycle_amplitude <= 1.0):
            raise ValueError(
                f"cycle_amplitude must be in [0, 1], got {self.cycle_amplitude}"
            )
        if self.burst_probability_per_min < 0:
            raise ValueError(
                f"burst_probability_per_min must be >= 0, got {self.burst_probability_per_min}"
            )
        if self.burst_multiplier < 0:
            raise ValueError(
                f"burst_multiplier must be >= 0, got {self.burst_multiplier}"
            )
        if self.burst_duration_s < 0:
            raise ValueError(
                f"burst_duration_s must be >= 0, got {self.burst_duration_s}"
            )
        if self.max_requests_per_step < 1:
            raise ValueError(
                f"max_requests_per_step must be >= 1, got {self.max_requests_per_step}"
            )

        weights_sum = (
            self.weight_read
            + self.weight_write
            + self.weight_sale
            + self.weight_export
            + self.weight_report
        )
        if weights_sum <= 0:
            raise ValueError(f"mix weights must sum > 0, got {weights_sum}")
        for name, val in [
            ("weight_read", self.weight_read),
            ("weight_write", self.weight_write),
            ("weight_sale", self.weight_sale),
            ("weight_export", self.weight_export),
            ("weight_report", self.weight_report),
        ]:
            if val < 0:
                raise ValueError(f"{name} must be >= 0, got {val}")

        if self.export_per_min < 0:
            raise ValueError(f"export_per_min must be >= 0, got {self.export_per_min}")
        if not (0.0 <= self.report_unique_fraction <= 1.0):
            raise ValueError(
                f"report_unique_fraction must be in [0, 1], got {self.report_unique_fraction}"
            )
