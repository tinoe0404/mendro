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


class _LLMRunningFlag(Protocol):
    def llm_running(self) -> bool: ...


logger = logging.getLogger(__name__)

# Disk actions whose scope roots are watched as folder growth targets.
_FOLDER_OPERATIONS: frozenset[Operation] = frozenset({Operation.CLEAR_TEMP, Operation.ROTATE_LOGS})
# Restart action whose scope root is watched as process memory target.
_PROCESS_OPERATIONS: frozenset[Operation] = frozenset({Operation.RESTART_APPLICATION})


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
        self._folder_paths = _folder_targets(policy)
        self._process_names = _process_targets(policy)
        self.sample_failures: int = 0

    def sample_once(self) -> None:
        """Sample watched targets once. Never raises; never fabricates rates."""
        if self._llm_flags.llm_running():
            return
        for path in self._folder_paths:
            try:
                folder_result = self._folder_tracker.sample_from_evidence(path, self._evidence)
            except Exception:
                self.sample_failures += 1
                logger.warning("tracker feed folder sample failed for %s", path, exc_info=True)
                continue
            if folder_result is None:
                self.sample_failures += 1
                logger.warning("tracker feed folder sample unavailable for %s", path)
        for name in self._process_names:
            try:
                process_result = self._process_tracker.sample_from_evidence(name, self._evidence)
            except Exception:
                self.sample_failures += 1
                logger.warning("tracker feed process sample failed for %s", name, exc_info=True)
                continue
            if process_result is None:
                self.sample_failures += 1
                logger.warning("tracker feed process sample unavailable for %s", name)


def _folder_targets(policy: Policy) -> tuple[str, ...]:
    targets: list[str] = []
    for op in (Operation.CLEAR_TEMP, Operation.ROTATE_LOGS):
        spec = policy.actions.get(op)
        if spec is None:
            continue
        targets.extend(spec.scope_roots)
    # dedupe preserve order
    seen: set[str] = set()
    out: list[str] = []
    for t in targets:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return tuple(out)


def _process_targets(policy: Policy) -> tuple[str, ...]:
    targets: list[str] = []
    for op in (Operation.RESTART_APPLICATION,):
        spec = policy.actions.get(op)
        if spec is None:
            continue
        targets.extend(spec.scope_roots)
    seen: set[str] = set()
    out: list[str] = []
    for t in targets:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return tuple(out)
