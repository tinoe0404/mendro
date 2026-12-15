# Decision 0024: Per-Process Memory Tracker and Config Target Responsibility

> **Status: Confirmed by developer, 2026-12-14.**
> **Supersedes:** the `memory_leak` threshold (`15.0`) in Decision `0023` (`docs/decisions/0023-matcher-thresholds.md` stays unedited for history).

## Context
1. **`memory_leak`**: Decision `0023` set `memory_leak_ram_rise_pct = 15.0` and `identify_memory_target` read `ram_rise_pct` directly from `EvidenceSource.process_info(name)`. However, a real `EvidenceSource` (`psutil`) returns instantaneous process readings (`ram_mb`, `ram_pct`, `cpu_pct`), not historical deltas. Furthermore, the confirmed `V1-7` minimum signature in `docs/decisions/0017-v1-signature-results.md` (and `PROGRESS.md`) is **`10.0` percentage points** (measured `+10.75` points against the `10.0`-point minimum).
2. **`config_error`**: `identify_config_target` previously checked `backup_info(path)` for `exists is True and checksum_matches is True`. That duplicated verifier check 6 and caused `RuleTablePlanner` to return `None` on a missing or corrupted backup, preventing the verifier from ever seeing or `BLOCK`ing the plan.

## Decision
1. **Per-process memory tracker (`ProcessMemoryTracker`)**:
   - Track per-process `ram_pct` history in an in-memory ring buffer inside `matcher/` (same pattern as `FolderGrowthTracker`: injectable `Clock`, fewer than `2` samples or `elapsed_s <= 0` returns `"unknown"`, never a guessed rate).
   - `FakeEvidence.process_info(name)` supplies instantaneous fields only (`pid`, `ram_mb`, `ram_pct`, `cpu_pct` — no `ram_rise_pct` and no `ram_slope_mb_per_min` as inputs).
   - The matcher computes the RAM rise (`latest_ram_pct - oldest_ram_pct`) from `ProcessMemoryTracker` history and compares it against **`memory_leak_ram_rise_pct = 10.0`** (from `V1-7` / `0017`).
   - **`V3` requirement**: `V3` live planning must feed `ProcessMemoryTracker` from live `process_info` samples.
2. **`config_error` target identification**:
   - `identify_config_target` returns the candidate config path from `policy.actions[Operation.ROLLBACK_CONFIG].scope_roots` (or validated `config_paths`) **without** checking `exists` or `checksum_matches`. Verifier check 6 owns backup existence and checksum verification.
   - Explicit `config_paths` passed to `match_fault` / `RuleTablePlanner` must be validated to sit inside `rollback_config` `scope_roots` (out-of-scope paths raise `ValueError`).

## Why
- Keeps `EvidenceSource.process_info` stateless and realistic (`psutil` instantaneous counters) while computing memory rise deterministically in `matcher/`.
- Uses the real measured `V1-7` minimum (`10.0` points) rather than the earlier `15.0` proposal.
- Preserves separation of concerns between `matcher`/`planners` and `verifier` check 6, and ensures out-of-scope `config_paths` can never be emitted.

## Consequences
- `MatcherSettings.memory_leak_ram_rise_pct` changes from `15.0` to `10.0`.
- `backend/src/mendro/matcher/process_history.py` implements `ProcessMemoryTracker`.
- `docs/OBJECTIVE2_DESIGN.md` and `docs/T3_MATCHER_DESIGN.md` are updated to record `V3` live `process_info` feeding, `10.0` threshold, and `config_error` target rules.
