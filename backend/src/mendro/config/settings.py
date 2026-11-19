"""Application settings and collector configuration."""

import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

SECONDS_PER_DAY: float = 86400.0


class CollectorSettings(BaseModel):
    """Configuration settings for the metric collector.

    Defaults defined here are the single source of truth for collector timing,
    paths, and thresholds across the application.
    """

    model_config = ConfigDict(frozen=True)

    interval_s: float = Field(default=5.0)
    growth_window_s: float = Field(default=60.0)
    disk_path: str = Field(default="/")
    db_path: str = Field(default=".local/mendro.db")
    retention_days: int = Field(default=14)
    prune_interval_s: float = Field(default=3600.0)
    own_process_names: tuple[str, ...] = Field(default=())
    otel_enabled: bool = Field(default=True)

    @model_validator(mode="after")
    def validate_rules(self) -> "CollectorSettings":
        """Validate inter-field invariants and non-empty bounds."""
        if self.interval_s <= 0:
            raise ValueError("interval_s must be greater than 0")
        if self.growth_window_s < 3 * self.interval_s:
            raise ValueError(
                f"growth_window_s must be at least 3 * interval_s ({3 * self.interval_s})"
            )
        if self.retention_days < 1:
            raise ValueError("retention_days must be at least 1")
        if self.prune_interval_s <= 0:
            raise ValueError("prune_interval_s must be greater than 0")
        return self

    @property
    def retention_s(self) -> float:
        """Return the retention period in seconds."""
        return float(self.retention_days * SECONDS_PER_DAY)

    def config_warnings(self) -> list[str]:
        """Check for operational misconfigurations and return warnings.

        Returns:
            list[str]: Warning messages, if any. Empty list if configuration is clean.
        """
        warnings: list[str] = []
        try:
            resolved_disk = Path(self.disk_path).resolve()
            resolved_db = Path(self.db_path).resolve()
            if resolved_db.is_relative_to(resolved_disk):
                warnings.append(
                    f"db_path is located under disk_path ({resolved_db} under {resolved_disk}); "
                    "database writes will appear in monitored disk usage"
                )
        except (ValueError, OSError):
            pass
        return warnings


class Settings:
    def __init__(self) -> None:
        self.env: str = os.getenv("MENDRO_ENV", "development")
        self.sandbox_root: str | None = os.getenv("MENDRO_SANDBOX_ROOT", None)
        self.collector: CollectorSettings = CollectorSettings()

    def is_sandbox_configured(self) -> bool:
        return bool(self.sandbox_root and self.sandbox_root.strip())

    def assert_sandbox_configured(self) -> None:
        if not self.is_sandbox_configured():
            msg = (
                "Sandbox root is not configured. "
                "Destructive actions refuse to run on un-sandboxed systems."
            )
            raise RuntimeError(msg)


settings = Settings()
