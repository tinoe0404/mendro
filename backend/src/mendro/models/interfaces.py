from abc import ABC, abstractmethod
from typing import Any

from mendro.models.core import Decision, FixPlan, Sample
from mendro.models.enums import FaultType


class EvidenceSource(ABC):
    @abstractmethod
    def metrics(self) -> Sample:
        """Fetch fresh system metrics."""

    @abstractmethod
    def service_state(self, name: str) -> dict[str, Any]:
        """Fetch service state details."""

    @abstractmethod
    def resolve_path(self, path: str) -> str:
        """Resolve symbolic links and canonicalize path."""

    @abstractmethod
    def path_info(self, path: str) -> dict[str, Any]:
        """Fetch metadata for a path."""

    @abstractmethod
    def backup_info(self, path: str) -> dict[str, Any]:
        """Fetch backup metadata and checksum status for a config path."""

    @abstractmethod
    def process_info(self, name: str) -> dict[str, Any]:
        """Fetch memory and CPU metadata for a named application process."""

    @abstractmethod
    def config_info(self, path: str) -> dict[str, Any]:
        """Fetch read-only configuration validity metadata for a config path."""


class Planner(ABC):
    @abstractmethod
    def plan(self, fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None:
        """Propose a fix plan based on the fault type and evidence."""


class Verifier(ABC):
    @abstractmethod
    def verify(self, plan: FixPlan) -> Decision:
        """Verify the proposed fix plan independently."""
