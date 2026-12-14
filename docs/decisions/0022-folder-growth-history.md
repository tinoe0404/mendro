# Decision 0022: Folder-Growth History (Option A)

> **Status: Approved by developer, 2026-12-14.**

## Context
`EvidenceSource.path_info(path)` returns a single point-in-time reading (`dict[str, Any]`), whereas deterministic fault matching for `disk_temp_files` (`/sandbox/app/tmp`) vs `disk_logs` (`/sandbox/app/logs`) requires knowing which folder is actively growing. `docs/OBJECTIVE2_DESIGN.md` §3.4 presented three options (in-memory ring buffer in `matcher/`, SQLite table in `storage/`, or state inside `EvidenceSource.path_info`).

## Decision
1. **Option A approved**: store folder-growth history in an **in-memory ring buffer inside `matcher/`**, using an **injectable `Clock`** (`models.clock.Clock`).
2. **No-history rule**: when a folder has fewer than two samples in the ring buffer, its growth rate is **`"unknown"`** (never a guessed or fabricated rate), and the matcher falls back to **folder size (`size_bytes`) plus filesystem `disk_growth_pct_per_min`** (from `EvidenceSource.metrics()`).
3. **V3 requirement**: `V3` live planning must feed the folder-growth tracker from live `path_info` samples on each cycle.

## Why
- Preserves `storage/schema.py` (`user_version = 2`) and keeps `EvidenceSource.path_info` a simple, stateless point-in-time read.
- Works identically on `FakeEvidence` (Mac unit tests) and the real `EvidenceSource` (VM `V3`/`V4`).
- Returning `"unknown"` when history is absent obeys the project's honesty and fail-safe rules (never invent rates).

## Alternatives Considered
- **Option B (SQLite `folder_samples` table)**: rejected because it requires a schema migration and couples `matcher/` or `collector/` to `storage/`.
- **Option C (internal state in `EvidenceSource.path_info`)**: rejected because it embeds sampling/timing state inside `EvidenceSource` and adds latency if two spaced reads are taken per call.

## Consequences
- `backend/src/mendro/matcher/` implements `FolderGrowthTracker` (in-memory ring buffer per path, `Clock` injection).
- `V3` live planning runner/loop feeds `FolderGrowthTracker` from live `path_info` samples.
- `docs/OBJECTIVE2_DESIGN.md` §3.4, §6.1, and §8 are updated to reflect this approval.
