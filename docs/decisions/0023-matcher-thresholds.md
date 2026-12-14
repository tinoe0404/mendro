# Decision 0023: Matcher Thresholds (T3)

> **Status: Confirmed by developer, 2026-12-14.**

## Context
In `T3`, `matcher/targets.py` initially used bare `> 0` checks for disk growth and RAM slope. Those checks would fire on trivial noise and did not reflect the V1 testbed minimum fault signatures. Meanwhile, `config/policy.yaml` defines `disk_growth_pct_per_min: 2`, which is the detector's fixed safety limit — accelerated disk faults in V1/V2 intentionally run below `2` points/min (see `VM_TRACK_DESIGN.md` V-D4), so the matcher must not use the `2`%/min policy limit.

## Decision
Add `MatcherSettings` (frozen Pydantic model in `backend/src/mendro/config/settings.py`) with named thresholds and a one-line reason each:
- `disk_temp_growth_pct_per_min: float = 0.5` — Minimum filesystem disk growth (pct/min) to match `disk_temp_files` (V1 testbed minimum signature).
- `disk_logs_growth_pct_per_min: float = 0.2` — Minimum filesystem disk growth (pct/min) to match `disk_logs` (V1 testbed minimum signature).
- `memory_leak_ram_rise_pct: float = 15.0` — Minimum RAM rise (percentage points) to match `memory_leak` (V1 testbed minimum signature).
- `folder_growth_min_bytes_per_min: float = 1.0` — Minimum positive per-folder growth (bytes/min) when `FolderGrowthTracker` has history, replacing bare `> 0`. Chosen as the smallest 1-byte/min positive floor so zero/negative deltas or sub-byte rounding noise never trigger a match.

## Why
- Grounded in the V1 testbed minimum signatures (`VM_TRACK_DESIGN.md` §6.3), not invented.
- Keeps accelerated disk faults (`< 2` pct/min) matchable without reading `policy.yaml`'s `2`%/min fixed limit.
- Eliminates bare `> 0` magic checks in `matcher/targets.py`.

## Alternatives Considered
- **Read `policy.yaml` `disk_growth_pct_per_min: 2`**: rejected because V1/V2 accelerated disk faults run below `2`%/min.
- **Keep bare `> 0`**: rejected because any 1-byte or 0.01% fluctuation would match.

## Consequences
- `MatcherSettings` is added to `config/settings.py` and `Settings.matcher`.
- `identify_disk_target`, `identify_memory_target`, `match_fault`, and `RuleTablePlanner` accept `MatcherSettings` (defaulting to `MatcherSettings()`).
- Boundary tests verify behaviour at, just below, and just above `0.5`, `0.2`, and `15.0`.
