"""Deterministic target identification helpers over EvidenceSource."""

from __future__ import annotations

from pathlib import Path

from mendro.evidence.base import EvidenceError
from mendro.matcher.folder_history import FolderGrowthTracker, GrowthRate
from mendro.matcher.process_history import ProcessMemoryTracker
from mendro.models.interfaces import EvidenceSource


def identify_disk_target(
    evidence: EvidenceSource,
    candidate_paths: list[str],
    tracker: FolderGrowthTracker,
    *,
    min_disk_growth_pct_per_min: float,
    min_folder_growth_bytes_per_min: float = 1.0,
) -> tuple[str | None, GrowthRate]:
    """Pick the fastest-growing folder above threshold; fall back to size when unknown."""
    sizes: dict[str, int] = {}
    rates: dict[str, float] = {}

    for path in candidate_paths:
        size = tracker.sample_from_evidence(path, evidence)
        if size is not None:
            sizes[path] = size
        rate = tracker.growth_bytes_per_min(path)
        if isinstance(rate, float):
            rates[path] = rate

    try:
        disk_growth = evidence.metrics().disk_growth_pct_per_min
    except EvidenceError:
        return None, "unknown"

    if disk_growth < min_disk_growth_pct_per_min:
        return None, "unknown"

    qualifying_rates = {p: r for p, r in rates.items() if r >= min_folder_growth_bytes_per_min}
    if qualifying_rates:
        best_path = max(qualifying_rates, key=lambda p: qualifying_rates[p])
        return best_path, qualifying_rates[best_path]

    if not sizes:
        return None, "unknown"

    largest_path = max(sizes, key=lambda p: sizes[p])
    return largest_path, "unknown"


def identify_memory_target(
    evidence: EvidenceSource,
    candidate_services: list[str],
    mem_tracker: ProcessMemoryTracker,
    *,
    min_ram_rise_pct: float,
) -> str | None:
    """Return the service meeting min_ram_rise_pct from ProcessMemoryTracker history."""
    best_name: str | None = None
    best_rise = 0.0

    for name in candidate_services:
        mem_tracker.sample_from_evidence(name, evidence)
        rise = mem_tracker.ram_rise_pct(name)
        if not isinstance(rise, float) or rise < min_ram_rise_pct:
            continue
        if best_name is None or rise > best_rise:
            best_name = name
            best_rise = rise

    return best_name


def identify_stopped_service(
    evidence: EvidenceSource,
    candidate_services: list[str],
) -> str | None:
    """Return the first candidate service whose active_state is not 'active'."""
    for name in candidate_services:
        try:
            state = evidence.service_state(name)
        except EvidenceError:
            continue
        active_state = state.get("active_state")
        if isinstance(active_state, str) and active_state != "active":
            return name
    return None


def _is_within_scope(path: str, scope_roots: list[str]) -> bool:
    resolved_target = Path(path).resolve(strict=False)
    for root in scope_roots:
        resolved_root = Path(root).resolve(strict=False)
        if resolved_target.is_relative_to(resolved_root):
            return True
    return False


def identify_config_target(
    evidence: EvidenceSource,
    candidate_paths: list[str],
    *,
    scope_roots: list[str],
) -> str | None:
    """Validate candidate_paths sit inside scope_roots and return the first target.

    Does not check backup existence or checksum; verifier check 6 owns that (Decision 0024).
    """
    del evidence  # Backup checks are owned by verifier check 6 (Decision 0024).
    for path in candidate_paths:
        if not _is_within_scope(path, scope_roots):
            raise ValueError(f"Config path {path!r} is outside policy scope roots {scope_roots!r}")
    return candidate_paths[0] if candidate_paths else None
