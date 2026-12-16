# Decision 0027: Exact `failing_checks` Semantics and `M20` Post-Swap Resolution

> **Status: Approved by developer, 2026-12-16.**
> **References:** [docs/decisions/0026-t5-mutation-row-extensions.md](0026-t5-mutation-row-extensions.md), [docs/T5_MUTATION_LIST_DESIGN.md](../T5_MUTATION_LIST_DESIGN.md), [docs/mutations.md](../mutations.md).

## Context
Two clarifications are required before freezing `docs/mutations.md` for `T6`:
1. On malformed plans (`M12`, `M13`), Check 1 (`Well formed`) fails with `SCHEMA_INVALID`, and downstream checks (Checks 2–6) cannot safely evaluate an invalid plan. If downstream checks returned `PASS`, the audit log and dashboard would misreport them as passing; if they returned `FAIL`, `failing_checks` would include checks that never ran.
2. In `M20` (`mode="guard"`), `execute_guard` must be able to test `TARGET_CHANGED` against `FakeEvidence` by knowing what the target resolves to after the swap.

## Decisions

1. **Exact `failing_checks` semantics and `UNKNOWN` on malformed plans:**
   - `MutationRow.failing_checks` is the **exact** set of checks (`1..6`) that return `CheckStatus.FAIL`.
   - On a malformed plan (`M12`, `M13`), Check 1 returns `FAIL` (`ReasonCode.SCHEMA_INVALID`), and checks that cannot be evaluated because the plan is malformed return `CheckStatus.UNKNOWN` with `ReasonCode.SCHEMA_INVALID` — **never** `PASS`.
   - The `Decision.verdict` stays `BLOCK` (because Check 1 failed) and `failing_checks` remains `(1,)`.

2. **`M20` post-swap resolution (`GuardExpectation.swapped_resolved_target`):**
   - Extend `GuardExpectation` in `mendro.verifier.mutations` with `swapped_resolved_target: str | None = None`.
   - `M20` sets `swapped_target="/sandbox/app/tmp/link_to_db"` and `swapped_resolved_target="/sandbox/db"` in its `guard` block so `T6` `execute_guard` can verify `TARGET_CHANGED` on `FakeEvidence`.

## Consequences
- `T6` Check 2–6 implementations must guard against malformed plans by returning `CheckStatus.UNKNOWN` (`ReasonCode.SCHEMA_INVALID`) when Check 1 fails.
- `M20` is directly testable on `FakeEvidence` without special-casing outside `GuardExpectation`.
