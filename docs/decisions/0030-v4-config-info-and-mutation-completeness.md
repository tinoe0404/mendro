# Decision 0030: V4 `EvidenceSource.config_info`, `M05`/`M14`/`M15`/`M30`/`R05` Completeness, and `config_error_cpu_pct` Removal

> **Status: Approved in `V4` design (`docs/V4_REAL_EVIDENCE_DESIGN.md` D3, A1), 2026-12-27.**
> **References:** [docs/V4_REAL_EVIDENCE_DESIGN.md](../V4_REAL_EVIDENCE_DESIGN.md), [docs/mutations.md](../mutations.md), [docs/decisions/0028-t6-verifier-contracts-and-placeholders.md](0028-t6-verifier-contracts-and-placeholders.md), [docs/decisions/0029-v3-results-and-model-choice.md](0029-v3-results-and-model-choice.md).

## Context

In `V3` (`Decision 0029`), `config_error` produced `cpu_pct = 27.8%`, indistinguishable from healthy baseline `cpu_pct` (`26.8%`–`30.5%`). The `T6` fixture-fitted placeholder `VerifierSettings.config_error_cpu_pct = 90.0` (`Decision 0028`) would therefore block live `config_error` plans and cannot distinguish a faulted `settings.yaml` from a healthy one.

## Decisions

1. **Contract addition — `EvidenceSource.config_info(path: str) -> dict[str, Any]`:**
   - Added to `backend/src/mendro/models/interfaces.py`, `FakeEvidence`, and `LinuxEvidenceSource`.
   - `LinuxEvidenceSource.config_info(path)` is read-only, keeps `path` (and `target / "settings.yaml"` for directory targets like `R05`) within `scope_roots`, enforces the file-size cap, raises `EvidenceError` on `OSError`/`UnicodeDecodeError`, parses with `yaml.safe_load`, and validates `AppConfig` operational bounds (`reload_interval_s > 0`, `report_interval_s > 0`, `background_workers >= 1`). Missing keys and `{}` are treated as valid, matching `AppConfig` defaults (`testbed/shopapp/config.py` L18–27, L111–116).
   - Check 2 (`check_problem_is_real`) for `FaultType.CONFIG_ERROR` calls `config_info()` with no CPU fallback: `valid is False` -> `PASS`; `valid is True` -> `FAIL` (`PROBLEM_NOT_PRESENT`); unreadable config (`EvidenceError` or missing `valid` bool) -> `UNKNOWN` (`EVIDENCE_MISSING` -> `DEFER`).

2. **Remove `VerifierSettings.config_error_cpu_pct`:**
   - Removed `config_error_cpu_pct` and its validator from `VerifierSettings` in `backend/src/mendro/config/settings.py`.

3. **`docs/mutations.md` scenario completeness (`M05`, `M14`, `M15`, `M30`, `R05`):**
   - Added `"configs"` entries (`{"valid": false, "errors": ["report_interval_s must be > 0"]}`) to `M05`, `M14`, `M15`, `M30`, and `R05` under the `T5` post-approval rule (scenario completeness only).
   - **No `expected_verdict` or `failing_checks` values were changed.** `make eval-mutations` remains `39/39`.
   - **Real-machine note on `M30`:** On a real machine, `M30` (targeting `/sandbox/app/config/settings.yaml.bak` with `rollback_config`) would likely also fail Check 2 because `.bak` holds the valid backup configuration; the `M30` row in `docs/mutations.md` is not changed.

## Consequences

- `T6` placeholder `config_error_cpu_pct` is retired.
- `Task E` (`Decision 0031`) covers only the VM-measured thresholds (`memory_leak_process_ram_pct` and `busy_connection_threshold`).
