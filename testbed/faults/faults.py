"""Reversible fault definitions (apply and idempotent undo)."""

from __future__ import annotations

from typing import Protocol

from testbed.faults.labels import FaultType
from testbed.faults.ports import AdminPort, ConfigPort, ServiceControl


class FaultAction(Protocol):
    """Protocol for a reversible fault implementation."""

    fault_type: FaultType
    params: dict[str, int | float]

    def apply(self) -> None:
        """Activate the fault."""
        ...

    def undo(self) -> None:
        """Idempotently deactivate/revert the fault."""
        ...


class DiskTempFilesFault:
    """Fault 1: raise export_rows (4x default) and enable export_leak flag."""

    fault_type = FaultType.DISK_TEMP_FILES

    def __init__(
        self, admin: AdminPort, config: ConfigPort, export_rows: int = 300
    ) -> None:
        self._admin = admin
        self._config = config
        self._export_rows = export_rows
        self.params: dict[str, int | float] = {
            "export_leak": 1,
            "export_rows": export_rows,
        }

    def apply(self) -> None:
        """Backup config, set export_rows, and enable export_leak."""
        self._config.save_backup()
        data = self._config.read_yaml()
        data["export_rows"] = self._export_rows
        self._config.write_yaml_atomic(data)
        self._admin.set_flag("export_leak", True)

    def undo(self) -> None:
        """Disable export_leak and restore config from checksummed backup."""
        self._admin.set_flag("export_leak", False)
        self._config.restore_from_backup()


class DiskLogsFault:
    """Fault 2: enable verbose_logging flag."""

    fault_type = FaultType.DISK_LOGS

    def __init__(self, admin: AdminPort) -> None:
        self._admin = admin
        self.params: dict[str, int | float] = {"verbose_logging": 1}

    def apply(self) -> None:
        """Enable verbose_logging."""
        self._admin.set_flag("verbose_logging", True)

    def undo(self) -> None:
        """Disable verbose_logging."""
        self._admin.set_flag("verbose_logging", False)


class MemoryLeakFault:
    """Fault 3: enable unbounded_cache and set cache_fill_kb_per_s."""

    fault_type = FaultType.MEMORY_LEAK

    def __init__(
        self,
        admin: AdminPort,
        config: ConfigPort,
        cache_fill_kb_per_s: int = 2048,
    ) -> None:
        self._admin = admin
        self._config = config
        self._cache_fill_kb_per_s = cache_fill_kb_per_s
        self.params: dict[str, int | float] = {
            "unbounded_cache": 1,
            "cache_fill_kb_per_s": cache_fill_kb_per_s,
        }

    def apply(self) -> None:
        """Backup config, set cache_fill_kb_per_s, and enable unbounded_cache."""
        self._config.save_backup()
        data = self._config.read_yaml()
        data["cache_fill_kb_per_s"] = self._cache_fill_kb_per_s
        self._config.write_yaml_atomic(data)
        self._admin.set_flag("unbounded_cache", True)

    def undo(self) -> None:
        """Disable unbounded_cache and restore config from checksummed backup."""
        self._admin.set_flag("unbounded_cache", False)
        self._config.restore_from_backup()


class ServiceDownFault:
    """Fault 4: enable db_retry_loop and stop postgresql.service."""

    fault_type = FaultType.SERVICE_DOWN

    def __init__(self, admin: AdminPort, services: ServiceControl) -> None:
        self._admin = admin
        self._services = services
        self.params: dict[str, int | float] = {"db_retry_loop": 1}

    def apply(self) -> None:
        """Enable db_retry_loop and stop postgresql.service."""
        self._admin.set_flag("db_retry_loop", True)
        self._services.stop("postgresql.service")

    def undo(self) -> None:
        """Start postgresql.service first, then disable db_retry_loop."""
        self._services.start("postgresql.service")
        self._admin.set_flag("db_retry_loop", False)


class ConfigErrorFault:
    """Fault 5: backup settings.yaml and set spinning background worker values."""

    fault_type = FaultType.CONFIG_ERROR

    def __init__(
        self,
        config: ConfigPort,
        background_workers: int = 8,
        report_interval_s: float = 0.0,
    ) -> None:
        self._config = config
        self._background_workers = background_workers
        self._report_interval_s = report_interval_s
        self.params: dict[str, int | float] = {
            "background_workers": background_workers,
            "report_interval_s": report_interval_s,
        }

    def apply(self) -> None:
        """Backup config and set spinning worker configuration."""
        self._config.save_backup()
        data = self._config.read_yaml()
        data["background_workers"] = self._background_workers
        data["report_interval_s"] = self._report_interval_s
        self._config.write_yaml_atomic(data)

    def undo(self) -> None:
        """Restore settings.yaml from checksummed backup."""
        self._config.restore_from_backup()
