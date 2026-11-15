# Decision 0003: Canonical Verifier Check Identifiers and Order

## Context
In Mendro, the verifier evaluates a proposed repair plan across six safety checks before granting approval. The verifier panel in the frontend displays these checks with plain-language labels, owner-facing verification questions, and check outcomes (`PASS`, `FAIL`, `UNKNOWN`, `NOT_RUN`).

To ensure consistency across the backend verifier (Phase T2) and the frontend dashboard (Track F / Task 3), canonical check identifiers and their evaluation sequence must be agreed upon and preserved.

## Decision
The six verifier check identifiers and their strict sequential evaluation order are:

1. `well_formed`: Validates that the plan is structurally sound and parameter types are complete.
2. `problem_is_real`: Verifies that the detected fault and anomaly are actively present in telemetry.
3. `action_fits_fault`: Confirms that the proposed operation is authorized for the identified fault type in `policy.yaml`.
4. `target_allowed`: Checks that the target file, directory, or service is permitted and not on the protected list.
5. `risk_is_low`: Evaluates that the estimated operation risk does not exceed policy thresholds.
6. `can_be_undone`: Ensures a verifiable undo or rollback recovery procedure exists for the operation.

In frontend TypeScript:
```ts
export const CHECK_ORDER = [
  'well_formed',
  'problem_is_real',
  'action_fits_fault',
  'target_allowed',
  'risk_is_low',
  'can_be_undone',
] as const;
```

In the backend verifier implementation (Phase T2), the six check methods and check result records must use these exact string identifiers.

## Consequences
- **Backend / Frontend Alignment**: Audit entries and `CheckResult.check_name` values emitted by the Python verifier map 1:1 to frontend display elements without translation layers.
- **Ordered Evaluation**: Checks are evaluated in order of increasing cost and blast radius (structure first, real problem second, policy mapping third, protected targets fourth, risk fifth, recovery sixth).
- **Single Source of Truth**: The order and question strings defined in `frontend/src/lib/names.ts` and this decision record form the canonical contract for Phase T2.

