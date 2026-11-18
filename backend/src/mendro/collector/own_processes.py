"""Own-process discovery and measurement for self-exclusion.

Finds Mendro's own processes and reports their total CPU and memory use so the
reader can subtract that load from system-wide figures.

This module is **read-only**: it never signals, kills, spawns or modifies any
process.  It and ``reader.py`` are the only collector modules allowed to import
psutil.

**Known limit:** summed RSS includes pages shared between parent and child
processes, so it can slightly overstate own memory.  The reader clamps the
final subtraction result at 0.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Any

import psutil as _psutil_default
from pydantic import BaseModel, ConfigDict, field_validator


class OwnUsage(BaseModel):
    """Aggregated resource usage of Mendro's own processes for one tick.

    Attributes:
        cpu_core_pct: Sum of own processes' ``cpu_percent``, in core-percent.
            100.0 means one full core; can exceed 100 on multi-core machines.
        rss_bytes: Sum of own processes' resident set size in bytes.
        process_count: Number of processes that were measured successfully.
        failed_count: Number of processes found but not measurable this tick.
    """

    model_config = ConfigDict(frozen=True)

    cpu_core_pct: float
    rss_bytes: int
    process_count: int
    failed_count: int

    @field_validator("cpu_core_pct")
    @classmethod
    def _cpu_finite_non_negative(cls, v: float) -> float:
        import math

        if not math.isfinite(v) or v < 0.0:
            msg = "cpu_core_pct must be finite and >= 0"
            raise ValueError(msg)
        return v

    @field_validator("rss_bytes", "process_count", "failed_count")
    @classmethod
    def _int_non_negative(cls, v: int) -> int:
        if v < 0:
            msg = "value must be >= 0"
            raise ValueError(msg)
        return v


_ProcessKey = tuple[int, float]
"""(pid, create_time) uniquely identifies a process across PID reuse."""


class OwnProcessSet:
    """Discovers and measures Mendro's own processes.

    "Own" means:
      1. The root process (the agent) and all its recursive children.
      2. Any process whose name matches one of *own_process_names*
         (case-insensitive exact match).

    Ollama is **not** in the default set.  Its load is handled by the
    ``llm_running`` flag.

    Each process is keyed by ``(pid, create_time)`` so a reused PID is never
    mistaken for the old process.  ``psutil.Process`` objects are cached so
    that ``cpu_percent(interval=None)`` has a baseline from the previous tick.

    A newly discovered process gets its ``cpu_percent(None)`` primed.  That
    first call returns a meaningless 0.0, so it contributes 0.0 CPU on the
    tick it appears, but its RSS is counted immediately.

    Args:
        own_process_names: Extra process names to include.  Stripped; blank
            names raise ``ValueError``.
        psutil_module: The psutil module (or a fake for tests).
        root_pid: PID of the agent process.  Defaults to ``os.getpid()``.
    """

    def __init__(
        self,
        own_process_names: Sequence[str] = (),
        psutil_module: Any = _psutil_default,
        # Any: psutil has no typing.Protocol we can narrow to
        # without over-constraining fakes
        root_pid: int | None = None,
    ) -> None:
        # Validate and normalise names
        cleaned: list[str] = []
        for name in own_process_names:
            stripped = name.strip()
            if not stripped:
                msg = "own_process_names must not contain blank or empty names"
                raise ValueError(msg)
            cleaned.append(stripped.lower())

        self._own_names: tuple[str, ...] = tuple(cleaned)
        self._psutil: Any = psutil_module
        self._root_pid: int = root_pid if root_pid is not None else os.getpid()
        self._cache: dict[_ProcessKey, Any] = {}

    @property
    def cache_size(self) -> int:
        """Number of cached process objects (for test assertions)."""
        return len(self._cache)

    def prime(self) -> None:
        """Discover own processes and establish CPU baselines.

        After calling ``prime()``, the first ``measure()`` returns real CPU
        values for processes that existed at prime time.
        """
        self._refresh_and_measure()

    def measure(self) -> OwnUsage:
        """Refresh the process set and return aggregated resource usage.

        Returns:
            OwnUsage with totals across all measurable own processes.
        """
        return self._refresh_and_measure()

    def _refresh_and_measure(self) -> OwnUsage:
        """Core logic: discover candidates, measure each, return totals."""
        candidates = self._discover_candidates()

        total_cpu = 0.0
        total_rss = 0
        measured = 0
        failed = 0
        seen_keys: set[_ProcessKey] = set()

        for proc in candidates:
            # Get the process key
            try:
                key: _ProcessKey = (proc.pid, proc.create_time())
            except self._psutil.NoSuchProcess:
                # Process vanished before we could key it
                continue
            except self._psutil.Error:
                failed += 1
                continue

            if key in seen_keys:
                continue
            seen_keys.add(key)

            # Use cached process object or cache the new one
            if key not in self._cache:
                self._cache[key] = proc
                # Prime: first cpu_percent call establishes baseline
                try:
                    proc.cpu_percent(interval=None)
                except self._psutil.NoSuchProcess:
                    self._cache.pop(key, None)
                    continue
                except self._psutil.Error:
                    failed += 1
                    continue

                # Still count RSS on priming tick
                try:
                    total_rss += proc.memory_info().rss
                    measured += 1
                except self._psutil.NoSuchProcess:
                    self._cache.pop(key, None)
                    continue
                except self._psutil.Error:
                    failed += 1
                    continue
                continue

            cached_proc = self._cache[key]

            # Measure CPU
            try:
                cpu = cached_proc.cpu_percent(interval=None)
            except self._psutil.NoSuchProcess:
                self._cache.pop(key, None)
                continue
            except self._psutil.Error:
                failed += 1
                continue

            # Measure RSS
            try:
                rss = cached_proc.memory_info().rss
            except self._psutil.NoSuchProcess:
                self._cache.pop(key, None)
                continue
            except self._psutil.Error:
                failed += 1
                continue

            total_cpu += cpu
            total_rss += rss
            measured += 1

        # Prune cache: remove entries for processes no longer in candidates
        self._cache = {k: v for k, v in self._cache.items() if k in seen_keys}

        return OwnUsage(
            cpu_core_pct=total_cpu,
            rss_bytes=total_rss,
            process_count=measured,
            failed_count=failed,
        )

    def _discover_candidates(self) -> list[Any]:
        """Build the list of candidate process objects for this tick."""
        candidates: list[Any] = []

        # 1. Root process and its recursive children
        try:
            root_proc = self._psutil.Process(self._root_pid)
            candidates.append(root_proc)
            try:
                children = root_proc.children(recursive=True)
                candidates.extend(children)
            except self._psutil.Error:
                pass  # Root exists but children() failed; still measure root
        except self._psutil.Error:
            pass  # Root itself not accessible

        # 2. Name-matched processes (only if names are configured)
        if self._own_names:
            try:
                for proc in self._psutil.process_iter(attrs=["name"]):
                    try:
                        name = proc.name()
                        if name.lower() in self._own_names:
                            candidates.append(proc)
                    except self._psutil.Error:
                        continue
            except self._psutil.Error:
                pass

        return candidates
