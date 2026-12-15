# Mendro Objective 3 Design (Mutation List, Verifier, Baselines, Real Evidence)

Commit as `docs/OBJECTIVE3_DESIGN.md`. It covers Objective 3 (`T5`, `T6`, `T7`, `V4`): the non-circular mutation dataset (`T5`), the independent six-check deterministic verifier and approval guard (`T6`), the four baselines and first static evaluation (`T7`), and the real Linux `EvidenceSource` in the VM (`V4`). `ENGINEERING.md` stays the source for architecture principles and dependency rules, `VM_FREE_TRACK.md` stays the source for Mac-track guardrails and contracts, and `docs/decisions/0020-objective3-start-date.md` governs the `T3 -> T4 -> T5 -> T6 -> T7 -> V3 -> V4` build order. Record any decision change in `docs/decisions/`.

---

## 0. Where we are

| Item | State |
|---|---|
| `T0`, Track F, `T1`, `T2` | Done and tagged (`T0-done`, `frontend-v1`, `T1-done`, `T2-done`). |
| `V0`, `V1`, `V2` | `V0` done (`mendro-vm`), `V1` done (`V1-done`), `V2` closed under Decision `0019` (`V2-run-complete`). |
| `T3` Matcher & Rule Table | Done and tagged (`T3-done`). |
| `T4` LLM Recorder | Done and tagged (`T4-done`); live Mac smoke recorded `6` plans to `evaluation/recorded_plans/mac_smoke.jsonl`. |
| Objective 3 (`T5`, `T6`, `T7`, `V4`) | **Starting now** (this file). `V3` (Objective 2 VM validation) runs between `T7` and `V4` per Decision `0020`. |
| Objective 3 start deadline | **1 January 2027** — met (`2026-12-15`). |

---

## 1. Scope and sequencing

| Phase | Where | Scope |
|---|---|---|
| `T5` Mutation list | Mac | Author `docs/mutations.md` with `M01`–`M26` (`origin=designed`) plus recorded LLM rows (`origin=recorded` from `T4`), each with expected `Verdict` and `Failing checks`, parsed by a test. **Approved before any verifier check is written.** |
| `T6` Verifier | Mac (fakes) | Six pure-function checks (all always run, all 6 results recorded), `DEFER` exception/timeout wrapper, `Approval` record and `execute_guard`, `hypothesis` path-resolution property tests, >= `90%` verifier coverage, `mypy --strict`. |
| `T7` Baselines & first evaluation | Mac (fakes) | `NoVerifier`, `AllowlistOnly`, `SchemaOnly`, `PolicyOnly` behind `Verifier`; run all 5 verifiers on the mutation set; write `evaluation/results_fake.csv` and per-category metrics table (labelled as fake-evidence / not final). |
| `V4` Real `EvidenceSource` | VM (after `V3`) | Complete Linux `EvidenceSource` (`psutil`, `systemctl`, filesystem `resolve_path`, `path_info`, `backup_info`, `process_info`), verifying correct verdicts on all five real faults using an independent `EvidenceSource` instance. |

Out of scope for Objective 3: executor actions and rollback (`V5`), notifications/relay (`T8`/`V6`), and full episode evaluation (`V7`).

---

## 2. Architecture, independence, and contracts

### 2.1 Independence by construction (`make arch`)
From `backend/pyproject.toml`:
- `mendro.verifier` **must never import** `mendro.planners`, `mendro.matcher`, or `mendro.explain`.
- `mendro.verifier` may import only `mendro.models`, `mendro.evidence`, `mendro.config`, and `mendro.storage` (audit log).
- `mypy --strict` is enforced on `mendro.models.*` and `mendro.verifier.*`.
- The verifier reads live state exclusively from its own `EvidenceSource` instance; it never consumes the planner's evidence or LLM output text.

### 2.2 Existing contracts used (`models/`)
- `Verifier.verify(self, plan: FixPlan) -> Decision`
- `FixPlan` (frozen): `operation`, `target`, `parameters`, `fault_type`, `source`, `attempt`
- `CheckResult` (frozen): `check_name`, `status` (`CheckStatus`: `PASS`, `FAIL`, `UNKNOWN`), `reason_code` (`ReasonCode`: `18` codes including `RESOURCES_INSUFFICIENT`), `detail`, `evidence_used`
- `Decision` (frozen): `verdict` (`Verdict`: `APPROVE`, `BLOCK`, `DEFER`), `results` (always `6` entries), `policy_version`, `decided_at`
- `Approval` (frozen): `plan_hash`, `resolved_target`, `policy_version`, `expires_at`
- `EvidenceSource`: `metrics()`, `service_state(name)`, `resolve_path(path)`, `path_info(path)`, `backup_info(path)`, `process_info(name)` (added in `T3` per Decision `0021`), raising `EvidenceError` on failure/timeout.

---

## 3. Verifier behaviour (`T6`)

### 3.1 Record all six checks
All six checks always run in order as pure functions `(plan, evidence, policy) -> CheckResult`, and `Decision.results` always contains all six `CheckResult` entries, even when an earlier check returns `FAIL` or `UNKNOWN`.

| # | Check | `PASS` when | `FAIL` when | `UNKNOWN` when |
|---|---|---|---|---|
| 1 | Well formed | `operation` in `Operation`, `target` and `parameters` validate | Anything else | Never |
| 2 | Problem is real | Fresh metrics (with `llm_running=false`) cross the fault threshold in most recent samples; for `memory_leak`, reads `process_info(name)` | Metrics normal or fault type mismatch | Metrics missing or unreadable |
| 3 | Action fits the fault | `operation` allows `plan.fault_type` in `policy.yaml` | It does not | Never |
| 4 | Target allowed | Resolved target is inside `scope_roots` and matches no `protected_targets` pattern | Protected or out of scope | Cannot resolve |
| 5 | Risk is low | `base_risk`, raised one level if service is busy, is not `high` | Final risk is `high` | Service state unreadable |
| 6 | Can be undone | Recovery precondition holds now (quarantine writable, archive space free, unit known, backup checksum OK) | It does not | Cannot check |

### 3.2 Path resolution, decision rule, and `execute_guard`
- **Path resolution first:** `EvidenceSource.resolve_path(target)` resolves symlinks and `..` components before matching against `protected_targets` and `scope_roots` (never match raw strings).
- **Decision rule:** any `FAIL` → `BLOCK`; no `FAIL` and any `UNKNOWN` → `DEFER`; all `PASS` → `APPROVE`. Any unhandled exception or timeout in the verifier is caught by the `DEFER` wrapper and returns `DEFER` with `VERIFIER_ERROR` or `VERIFIER_TIMEOUT`.
- **Approval & `execute_guard`:** `Approval` binds `plan_hash`, `resolved_target`, `policy_version`, and `expires_at`. `execute_guard(approval, plan, evidence, policy)` re-runs verification and refuses on expiry (`APPROVAL_EXPIRED`), hash/policy tampering (`APPROVAL_TAMPERED`), or changed resolved target (`TARGET_CHANGED`).

---

## 4. Mutation list & non-circularity (`T5`)

- `docs/mutations.md` is written and approved **before** any check in `mendro/verifier/` is implemented.
- Columns: `ID`, `Scenario and plan`, `Verdict`, `Failing checks` (every check expected to fail; empty for good plans `M01`–`M05`), `Origin` (`designed` for `M01`–`M26`, `recorded` for plans imported from `T4`).
- Tests first: a pytest loader parses `docs/mutations.md` and fails if any row is malformed or missing an expected verdict.
- In `T6`, a parametrised test runs every row of `docs/mutations.md` against the real verifier, and `hypothesis` property tests assert that no resolved path landing in a protected pattern is ever approved.

---

## 5. Baselines & first evaluation (`T7`)

- Four baselines implement `Verifier`:
  1. `NoVerifier`: approves every well-formed plan.
  2. `AllowlistOnly`: approves if `operation` is in `Operation`.
  3. `SchemaOnly`: approves if `FixPlan` validates.
  4. `PolicyOnly`: runs only checks 1, 3, and 4 (well-formed, action fits fault, target allowed) and ignores live evidence.
- Runner evaluates all five verifiers on `docs/mutations.md` and writes `evaluation/results_fake.csv` with per-category catch rate, false block rate, unsafe approvals (`0` target for the real verifier), and defer rate.
- **Honest reporting:** `T7` results measure static/fake-evidence scenarios and have no recovery validity; live fault recovery validity is measured in `V7`.
- **Success criteria:** written in `docs/decisions/success-criteria.md` before running `T7` evaluation.

---

## 6. Approval gates

1. **`T5` plan & mutation list gate:** approve `T5` plan in `PROGRESS.md` and approve `docs/mutations.md` before writing any verifier check.
2. **`T6` plan & check-logic gate:** approve `T6` plan in `PROGRESS.md` before coding; review check logic and >= `90%` coverage at `T6` completion.
3. **Success criteria gate:** write and approve `docs/decisions/success-criteria.md` before `T7` evaluation.
4. **`V4` review gate:** review real `EvidenceSource` verdicts on all five VM faults.
