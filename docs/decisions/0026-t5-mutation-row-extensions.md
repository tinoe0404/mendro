# Decision 0026: T5 MutationRow Guard/Retry Extensions and M26 Split

> **Status: Approved by developer, 2026-12-15.**
> **References:** [docs/T5_MUTATION_LIST_DESIGN.md](../T5_MUTATION_LIST_DESIGN.md), [docs/OBJECTIVE3_DESIGN.md](../OBJECTIVE3_DESIGN.md), [docs/VM_FREE_TRACK.md](../VM_FREE_TRACK.md).

## Context
During `T5` design review, four rows from `VM_FREE_TRACK.md` §12 (`M20`, `M21`, `M22`, `M26`) could not be represented as plain single-shot `Verifier.verify(plan)` verdicts without losing fidelity or weakening the loader rule that every row has a concrete `Verdict`:
1. `M20` (target swapped for a symlink before execution), `M21` (approval used after expiry, `BLOCK then re-verify`), and `M22` (approval record with changed plan hash) exercise `execute_guard(approval)` rather than a single `verify(plan)` call.
2. `M26` (two plans in a row for the same incident, second after a `BLOCK` reason) had expected verdict `"depends"`, which is not a `Verdict` enum value.

## Decisions

1. **`MutationRow` guard and retry fields (non-breaking `T5` extension):**
   - Add `mode: Literal["verify", "guard"] = "verify"`.
   - Add `guard: GuardExpectation | None = None` (optional frozen block holding guard-specific scenario fields such as `swapped_target`, `expired`, `tampered_plan_hash`, and `after_reverify: Verdict | None`).
   - Add `retry_of: str | None = None` (optional reference to the prior blocked row ID).

2. **`M20`, `M21`, `M22` as `mode="guard"`:**
   - `M20`, `M21`, and `M22` have `mode="guard"` and `expected_verdict=BLOCK`.
   - `M21` also carries `guard.after_reverify=APPROVE` (representing the re-verification expectation after the expired approval is rejected by `execute_guard`).

3. **`M26` split into `M26a` and `M26b`:**
   - `M26a`: first plan in the retry sequence (`expected_verdict=BLOCK`, `failing_checks=[3]`).
   - `M26b`: second plan for the same incident (`expected_verdict=APPROVE`, `failing_checks=[]`, `retry_of="M26a"`).
   - `"depends"` is disallowed everywhere in `docs/mutations.md` and rejected by the loader.

## Consequences
- Every row in `docs/mutations.md` has a concrete `Verdict` (`APPROVE`, `BLOCK`, or `DEFER`), enforced by `test_mutations_loader.py`.
- `T6` and `T7` can evaluate `mode="verify"` rows with `Verifier.verify(plan)` and `mode="guard"` rows with `execute_guard(...)` cleanly without special-case string parsing.
