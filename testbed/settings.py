"""Testbed configuration and settings."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TestbedSettings:
    """Settings for the Mendro testbed environment."""

    __test__ = False

    sandbox_root: Path = Path("/sandbox")
    labels_dir: Path = Path("/var/lib/mendro-testbed/labels")

    @property
    def app_dir(self) -> Path:
        """Application root directory under sandbox."""
        return self.sandbox_root / "app"

    @property
    def tmp_dir(self) -> Path:
        """Temporary export files directory."""
        return self.sandbox_root / "app" / "tmp"

    @property
    def logs_dir(self) -> Path:
        """Application logs directory."""
        return self.sandbox_root / "app" / "logs"

    @property
    def config_dir(self) -> Path:
        """Application configuration directory."""
        return self.sandbox_root / "app" / "config"

    @property
    def config_file(self) -> Path:
        """Shop application configuration YAML file."""
        return self.sandbox_root / "app" / "config" / "settings.yaml"

    @property
    def ballast_dir(self) -> Path:
        """Sandbox ballast file directory."""
        return self.sandbox_root / "ballast"


def load_settings() -> TestbedSettings:
    """Load testbed settings with optional environment variable overrides."""
    kwargs: dict[str, Path] = {}

    sandbox_root_env = os.environ.get("TESTBED_SANDBOX_ROOT")
    if sandbox_root_env:
        kwargs["sandbox_root"] = Path(sandbox_root_env)

    labels_dir_env = os.environ.get("TESTBED_LABELS_DIR")
    if labels_dir_env:
        kwargs["labels_dir"] = Path(labels_dir_env)

    return TestbedSettings(**kwargs)
