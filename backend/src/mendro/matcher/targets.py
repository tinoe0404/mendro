"""Deterministic target identification helpers over EvidenceSource."""

from __future__ import annotations

from mendro.evidence.base import EvidenceError
from mendro.matcher.folder_history import FolderGrowthTracker, GrowthRate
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
    *,
    min_ram_rise_pct: float,
) -> str | None:
    """Return the service meeting min_ram_rise_pct with the steepest RAM slope."""
    best_name: str | None = None
    best_slope: float | None = None
    best_rise = 0.0

    for name in candidate_services:
        try:
            info = evidence.process_info(name)
        except EvidenceError:
            continue
        raw_rise = info.get("ram_rise_pct", info.get("ram_pct"))
        if isinstance(raw_rise, bool) or not isinstance(raw_rise, (int, float)):
            continue
        rise = float(raw_rise)
        if rise < min_ram_rise_pct:
            continue

        raw_slope = info.get("ram_slope_mb_per_min")
        slope = (
            float(raw_slope)
            if isinstance(raw_slope, (int, float)) and not isinstance(raw_slope, bool)
            else 0.0
        )
        if (
            best_name is None
            or (best_slope is not None and slope > best_slope)
            or (slope == best_slope and rise > best_rise)
        ):
            best_name = name
            best_slope = slope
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
