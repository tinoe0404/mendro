"""Deterministic target identification helpers over EvidenceSource."""

from __future__ import annotations

from mendro.evidence.base import EvidenceError
from mendro.matcher.folder_history import FolderGrowthTracker, GrowthRate
from mendro.models.interfaces import EvidenceSource


def identify_disk_target(
    evidence: EvidenceSource,
    candidate_paths: list[str],
    tracker: FolderGrowthTracker,
) -> tuple[str | None, GrowthRate]:
    """Pick the fastest-growing folder; fall back to size + disk_growth when history is unknown."""
    sizes: dict[str, int] = {}
    rates: dict[str, float] = {}

    for path in candidate_paths:
        size = tracker.sample_from_evidence(path, evidence)
        if size is not None:
            sizes[path] = size
        rate = tracker.growth_bytes_per_min(path)
        if isinstance(rate, float):
            rates[path] = rate

    positive_rates = {p: r for p, r in rates.items() if r > 0}
    if positive_rates:
        best_path = max(positive_rates, key=lambda p: positive_rates[p])
        return best_path, positive_rates[best_path]

    if not sizes:
        return None, "unknown"

    try:
        disk_growth = evidence.metrics().disk_growth_pct_per_min
    except EvidenceError:
        disk_growth = 0.0

    if disk_growth > 0:
        largest_path = max(sizes, key=lambda p: sizes[p])
        return largest_path, "unknown"

    return None, "unknown"


def identify_memory_target(
    evidence: EvidenceSource,
    candidate_services: list[str],
) -> str | None:
    """Return the service with the steepest positive RAM slope, or highest RAM if slope absent."""
    best_name: str | None = None
    best_slope = 0.0
    fallback_name: str | None = None
    fallback_ram = 0.0

    for name in candidate_services:
        try:
            info = evidence.process_info(name)
        except EvidenceError:
            continue
        slope = info.get("ram_slope_mb_per_min")
        if isinstance(slope, (int, float)) and not isinstance(slope, bool) and slope > best_slope:
            best_slope = float(slope)
            best_name = name
        ram = info.get("ram_mb")
        if isinstance(ram, (int, float)) and not isinstance(ram, bool) and ram > fallback_ram:
            fallback_ram = float(ram)
            fallback_name = name

    return best_name if best_name is not None else fallback_name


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


def identify_config_target(
    evidence: EvidenceSource,
    candidate_paths: list[str],
) -> str | None:
    """Return the first config path that has an existing backup with a matching checksum."""
    for path in candidate_paths:
        try:
            b_info = evidence.backup_info(path)
        except EvidenceError:
            continue
        if b_info.get("exists") is True and b_info.get("checksum_matches") is True:
            return path
    return None
