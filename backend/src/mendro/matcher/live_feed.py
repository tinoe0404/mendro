"""Read-only live tracker feed for V3 planning (H2).

Samples watched policy scope roots through an EvidenceSource and feeds the
FolderGrowthTracker / ProcessMemoryTracker. No writes, no shell strings.

After LLM runs, llm_running-gated skips mean growth/rise may remain "unknown"
until enough post-LLM samples accrue.
"""

from __future__ import annotations

import logging
from typing import Protocol

from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.matcher.process_history import ProcessMemoryTracker
from mendro.models.clock import Clock
from mendro.models.core import Policy
from mendro.models.enums import Operation
from mendro.models.interfaces import EvidenceSource

logger = logging.getLogger(__name__)

_LOG_EVERY_N_FAILURES = 10


class _LLMRunningFlag(Protocol):
    def llm_running(self) -> bool: ...


class LiveTrackerFeed:
    """Samples watched policy scope roots and feeds matcher trackers."""

    def __init__(
        self,
        *,
        evidence: EvidenceSource,
        folder_tracker: FolderGrowthTracker,
        process_tracker: ProcessMemoryTracker,
        clock: Clock,
        policy: Policy,
        llm_flags: _LLMRunningFlag,
    ) -> None:
        self._evidence = evidence
        self._folder_tracker = folder_tracker
        self._process_tracker = process_tracker
        self._clock = clock
        self._llm_flags = llm_flags
        self._folder_paths = scope_roots_for_operations(
            policy, (Operation.CLEAR_TEMP, Operation.ROTATE_LOGS)
        )
        self._process_names = scope_roots_for_operations(policy, (Operation.RESTART_APPLICATION,))
        self.sample_failures: int = 0
        self._failure_counts: dict[str, int] = {}

    def sample_once(self) -> None:
        """Sample watched targets once. Never raises; never fabricates rates."""
        if self._llm_flags.llm_running():
            return
        for path in self._folder_paths:
            try:
                folder_result = self._folder_tracker.sample_from_evidence(path, self._evidence)
            except Exception:
                self._record_failure("folder", path, exc_info=True)
                continue
            if folder_result is None:
                self._record_failure("folder", path, exc_info=False)
        for name in self._process_names:
            try:
                process_result = self._process_tracker.sample_from_evidence(name, self._evidence)
            except Exception:
                self._record_failure("process", name, exc_info=True)
                continue
            if process_result is None:
                self._record_failure("process", name, exc_info=False)

    def _record_failure(self, kind: str, target: str, *, exc_info: bool) -> None:
        self.sample_failures += 1
        key = f"{kind}:{target}"
        count = self._failure_counts.get(key, 0) + 1
        self._failure_counts[key] = count
        if count == 1 or count % _LOG_EVERY_N_FAILURES == 0:
            if exc_info:
                logger.warning("tracker feed %s sample failed for %s", kind, target, exc_info=True)
            else:
                logger.warning("tracker feed %s sample unavailable for %s", kind, target)


def scope_roots_for_operations(
    policy: Policy, operations: tuple[Operation, ...]
) -> tuple[str, ...]:
    """Return deduped scope roots for the given policy operations."""
    targets: list[str] = []
    for op in operations:
        spec = policy.actions.get(op)
        if spec is None:
            continue
        targets.extend(spec.scope_roots)
    # dedupe preserve order
    seen: set[str] = set()
    out: list[str] = []
    for target in targets:
        if target not in seen:
            seen.add(target)
            out.append(target)
    return tuple(out)
