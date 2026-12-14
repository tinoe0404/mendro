# Decision 0021: `EvidenceSource.process_info` in T3 and V3/V4 Evidence Boundary

> **Status: Approved by developer, 2026-12-14.**

## Context
- `ENGINEERING.md` (§5, §6) and `VM_FREE_TRACK.md` (§5, §13) originally scheduled `EvidenceSource.process_info(name: str) -> dict[str, Any]` for `T6` (verifier check 2 for `memory_leak`).
- In Objective 2 (`docs/OBJECTIVE2_DESIGN.md`), the `T3` matcher needs per-process memory/slope to identify `memory_leak` targets, and `V3` (which moves after `T7` per Decision `0020`) needs live folder, process, and service readings on real VM faults before `V4` ("Verifier on real evidence").

## Decision
1. **Add `EvidenceSource.process_info(name: str) -> dict[str, Any]` in `T3`** (moved forward from `T6`), and implement it in `FakeEvidence` in `T3`.
2. **V3/V4 real `EvidenceSource` boundary**: `V3` builds the minimal read-only real `EvidenceSource` needed for live planning (folder metadata, process info, service state); `V4` completes the verifier reads (`resolve_path`, `backup_info`, and any remaining verifier checks).
3. **Separate instances**: the verifier uses its own `EvidenceSource` instance, never sharing an instance with the planner/matcher.

## Why
- Keeping `T3` behind `EvidenceSource` avoids direct `psutil` calls in `matcher/` and lets `T3` unit tests run against `FakeEvidence` using the same contract as `V3` and `T6`.
- Building the minimal read-only `EvidenceSource` in `V3` unblocks live `V3` validation on real VM faults without pulling verifier-only checks (`backup_info`, symlink/protected-target resolution) forward out of `V4`.
- Giving the verifier its own `EvidenceSource` instance preserves independence by construction (no shared caches or planner-supplied state).

## Alternatives Considered
- **Keep `process_info` in `T6` and use system-wide `ram_pct` or direct `psutil` in `T3`**: rejected because system-wide `ram_pct` cannot identify the leaking process and direct `psutil` bypasses the `EvidenceSource` port.
- **Defer all real `EvidenceSource` work to `V4`**: rejected because `V3` would have no real evidence source on the VM.
- **Share one `EvidenceSource` instance between planner and verifier**: rejected because it compromises verifier independence.

## Consequences
- `backend/src/mendro/models/interfaces.py` (`EvidenceSource.process_info`) and `backend/src/mendro/evidence/fake.py` (`FakeEvidence.process_info`) are updated in `T3`.
- `T6` verifier check 2 uses the already-present `EvidenceSource.process_info` contract.
- `ENGINEERING.md`, `VM_FREE_TRACK.md`, and `OBJECTIVE2_DESIGN.md` are updated to reflect `T3` timing and the `V3`/`V4` boundary.
