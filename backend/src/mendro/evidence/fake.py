from typing import Any

from mendro.evidence.base import EvidenceError, EvidenceTimeout
from mendro.models.core import Sample
from mendro.models.interfaces import EvidenceSource


class FakeEvidence(EvidenceSource):
    def __init__(self, scenario: dict[str, Any]) -> None:
        self._scenario = scenario

    def _check_timeout_or_error(self, method_name: str) -> None:
        if self._scenario.get("timeout"):
            raise EvidenceTimeout("Evidence collection timed out")
        errors = self._scenario.get("errors", {})
        if method_name in errors:
            raise EvidenceError(errors[method_name])

    def metrics(self) -> Sample:
        self._check_timeout_or_error("metrics")
        raw_metrics = self._scenario.get("metrics")
        if not raw_metrics:
            raise EvidenceError("Metrics reading missing from evidence")
        return Sample(**raw_metrics)

    def service_state(self, name: str) -> dict[str, Any]:
        self._check_timeout_or_error("service_state")
        services = self._scenario.get("services", {})
        if name not in services:
            raise EvidenceError(f"Service state not found for {name}")
        return dict(services[name])

    def resolve_path(self, path: str) -> str:
        self._check_timeout_or_error("resolve_path")
        paths = self._scenario.get("paths", {})
        if path not in paths:
            raise EvidenceError(f"Cannot resolve path: {path}")
        info = paths[path]
        return str(info.get("resolved", path))

    def path_info(self, path: str) -> dict[str, Any]:
        self._check_timeout_or_error("path_info")
        paths = self._scenario.get("paths", {})
        if path not in paths:
            raise EvidenceError(f"Path info not found for {path}")
        return dict(paths[path])

    def backup_info(self, path: str) -> dict[str, Any]:
        self._check_timeout_or_error("backup_info")
        backups = self._scenario.get("backups", {})
        if path not in backups:
            raise EvidenceError(f"Backup info not found for {path}")
        return dict(backups[path])

    def process_info(self, name: str) -> dict[str, Any]:
        self._check_timeout_or_error("process_info")
        processes = self._scenario.get("processes", {})
        if name not in processes:
            raise EvidenceError(f"Process info not found for {name}")
        return dict(processes[name])

    def config_info(self, path: str) -> dict[str, Any]:
        self._check_timeout_or_error("config_info")
        configs = self._scenario.get("configs", {})
        if path not in configs:
            raise EvidenceError(f"Config info not found for {path}")
        return dict(configs[path])
