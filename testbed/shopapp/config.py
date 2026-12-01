"""Application configuration with last-good reload semantics."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

import yaml
from pydantic import BaseModel


class Clock(Protocol):
    """Minimal clock protocol for rate-limiting."""

    def time(self) -> float: ...


class AppConfig(BaseModel, frozen=True):
    """Shop application configuration loaded from settings.yaml."""

    reload_interval_s: float = 5.0
    log_level: str = "INFO"
    background_workers: int = 1
    report_interval_s: float = 60.0
    report_payload_kb: int = 1
    cache_fill_kb_per_s: int = 0
    export_rows: int = 100


class ConfigStore:
    """Manages hot-reloading of AppConfig from a YAML file.

    Keeps the last successfully loaded config if the file becomes
    missing, unreadable, or malformed. Rate-limits filesystem checks
    using the injected clock.
    """

    def __init__(self, path: Path, clock: Clock) -> None:
        self._path = path
        self._clock = clock
        self._config = AppConfig()
        self._last_error: str | None = None
        self._version = 0
        self._last_check_time: float = 0.0
        self._last_mtime: float = 0.0
        self._last_size: int = 0
        self._config_mtime: float | None = None

    @property
    def config(self) -> AppConfig:
        return self._config

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @property
    def version(self) -> int:
        return self._version

    @property
    def config_mtime(self) -> float | None:
        return self._config_mtime

    def load(self) -> None:
        """Load configuration from disk unconditionally."""
        self._do_load()
        self._last_check_time = self._clock.time()

    def reload_if_changed(self) -> None:
        """Reload config if enough time has passed and the file changed."""
        now = self._clock.time()
        interval = self._config.reload_interval_s
        if now - self._last_check_time < interval:
            return
        self._last_check_time = now
        self._do_load_if_file_changed()

    def _do_load_if_file_changed(self) -> None:
        """Check mtime/size and reload only if the file changed."""
        try:
            stat = self._path.stat()
        except OSError:
            self._last_error = f"Config file not found: {self._path}"
            return

        if stat.st_mtime == self._last_mtime and stat.st_size == self._last_size:
            return

        self._do_load()

    def _do_load(self) -> None:
        """Read and parse the config file, keeping last good on error."""
        try:
            content = self._path.read_text(encoding="utf-8")
        except OSError as exc:
            self._last_error = f"Cannot read config file: {exc}"
            return

        try:
            raw = yaml.safe_load(content)
        except yaml.YAMLError as exc:
            self._last_error = f"YAML parse error: {exc}"
            return

        if not isinstance(raw, dict):
            self._last_error = (
                f"Config must be a YAML mapping, got {type(raw).__name__}"
            )
            return

        try:
            new_config = AppConfig(
                **{k: v for k, v in raw.items() if k in AppConfig.model_fields}
            )
        except (TypeError, ValueError) as exc:
            self._last_error = f"Config validation error: {exc}"
            return

        self._config = new_config
        self._last_error = None
        self._version += 1

        try:
            stat = self._path.stat()
            self._last_mtime = stat.st_mtime
            self._last_size = stat.st_size
            self._config_mtime = stat.st_mtime
        except OSError:
            pass
