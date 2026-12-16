# Mendro Baselines and First Evaluation Design (Phase T7)

Commit as `docs/T7_BASELINES_DESIGN.md`. This is the detailed design for phase `T7`. `ENGINEERING.md` and `VM_FREE_TRACK.md` stay the source for principles and contracts, and `docs/OBJECTIVE3_DESIGN.md` stays the source for Objective 3 sequencing (`T5 -> T6 -> T7 -> V3 -> V4` per Decision `0020`). If this file and `OBJECTIVE3_DESIGN.md` disagree, this file wins on how `T7` is built and `OBJECTIVE3_DESIGN.md` wins on sequencing. If a decision here changes, edit this file first, then the code, and record the reason in `docs/decisions/`.

> **Status: APPROVED by developer, 2026-12-16, with amendments recorded below and in section 12.**
> `docs/mutations.md` stays frozen at `dfa06df`, `config/policy.yaml` and `models/` stay unchanged by `T7`, and `docs/decisions/success-criteria.md` is written by the developer, never by the agent. The agent must run `ls docs/decisions/success-criteria.md` before writing `evaluation/results_fake.csv`; if it is absent, the agent stops and asks the developer. Code and tests never read, create or edit that file.

---

## 1. Purpose and scope

Phase `T7` implements the four baselines, runs the real verifier and all four baselines over the approved mutation dataset using `FakeEvidence`, and writes the first static evaluation to `evaluation/results_fake.csv` with a per-fault-type table labelled **"not final, fake evidence"**.

**It does:**
- Implement `NoVerifier`, `SchemaOnly`, `AllowlistOnly` and `PolicyOnly` in `mendro.verifier.baselines`, all implementing `Verifier.verify(plan: FixPlan) -> Decision`.
- Give all four baselines a raw-plan entry point equivalent to `verifier.verify.verify_raw`, so `M12` and `M13` reach every baseline without forcing them into a `FixPlan`.
- Define `PolicyOnly`'s evidence boundary explicitly: `resolve_path` is allowed for path targets only; all other `EvidenceSource` methods are forbidden.
- Compare all five verifiers (`RuleBasedVerifier` plus the four baselines) on the mutation dataset.
- Compute catch rate, false block rate, unsafe approvals and defer rate **per fault type**, with `designed` and `recorded` rows reported **separately**.
- Exclude `M26a` from catch-rate arithmetic.
- Write `evaluation/results_fake.csv` in a fixed, tested CSV format and print a per-fault-type table.
- Label every result and the printed report **"not final, fake evidence"**; state that recovery validity is not measured on fake evidence.

**It does not:**
- Change `docs/mutations.md`, `config/policy.yaml`, `models/core.py`, `models/enums.py` or `models/interfaces.py`.
- Write, create, edit or tune `docs/decisions/success-criteria.md`. That file belongs to the developer and must exist before the first run (section 9).
- Implement or run the real Linux `EvidenceSource` (`V4`), the executor or approval wiring (`V5`), or recovery validity (`V7`).
- Add approval/guard behaviour to the baselines; guard rows are handled separately (section 5).
- Use the planner's or matcher's evidence, or import `planners`, `matcher` or `explain` (`make arch` forbids them).

---

## 2. Contracts used and approved additions

### 2.1 Existing contracts (verified)

| Contract | Location | Use in `T7` |
|---|---|---|
| `Verifier.verify(plan: FixPlan) -> Decision` | `models/interfaces.py` | Implemented by all four baselines. |
| `verify_raw(raw_plan, evidence, policy, clock, settings) -> Decision` | `verifier/verify.py` | T6 raw-plan entry point; baselines mirror it so `M12`/`M13` reach them. |
| `RuleBasedVerifier` | `verifier/verify.py` | Real verifier; gains a `verify_raw` method that delegates to the module function. |
| `check_well_formed`, `check_action_fits_fault`, `check_target_allowed` | `verifier/checks.py` | Reused by `SchemaOnly` (Check 1) and `PolicyOnly` (Checks 1, 3, 4). |
| `MutationRow`, `load_mutations`, `split_by_origin` | `verifier/mutations.py` | Dataset and `designed`/`recorded` split. |
| `FixPlan`, `Decision`, `CheckResult`, `Policy` | `models/core.py` | Baseline input/output and metadata (`policy_version`, `decided_at`). |
| `Verdict`, `CheckStatus`, `ReasonCode`, `Operation`, `FaultType` | `models/enums.py` | Verdicts, check statuses, closed operation set. |
| `FakeEvidence`, `FakeClock` | `evidence/fake.py`, `models/clock.py` | Deterministic row scenarios and fixed clock. |

### 2.2 Approved additions

| # | Addition | Why it cannot be avoided |
|---|---|---|
| 2.2.1 | `RuleBasedVerifier.verify_raw(raw_plan) -> Decision` method | Gives the real verifier the same raw-plan method as the four baselines so one runner can reach `M12`/`M13` without special cases. It delegates to the existing module-level `verify_raw`. |
| 2.2.2 | `verifier/baselines.py` with `NoVerifier`, `SchemaOnly`, `AllowlistOnly`, `PolicyOnly` | The four baselines required by `T7` (`Decision 0005`, `ENGINEERING.md` §9). |
| 2.2.3 | `verifier/evaluation.py` | Pure aggregation, CSV writer and printable per-fault table for `evaluation/results_fake.csv`; covered by `mypy --strict` and `make check`. |

**Not changed:** `models/`, `config/policy.yaml`, `docs/mutations.md`, `docs/decisions/success-criteria.md`, `Verifier.verify(FixPlan)`, or the T6 verifier's six-check behaviour. No new `ReasonCode` is added.

---

## 3. The four baselines

All four classes share the same constructor signature as `RuleBasedVerifier`:

```python
Baseline(evidence: EvidenceSource, policy: Policy, clock: Clock,
         settings: VerifierSettings | None = None)
```

They implement `Verifier.verify(plan: FixPlan) -> Decision` by delegating to their own raw-plan method:

```python
def verify(self, plan: FixPlan) -> Decision:
    return self.verify_raw(plan.model_dump(mode="json"))

def verify_raw(self, raw_plan: Mapping[str, Any]) -> Decision: ...
```

The runner passes `row.plan` (a raw dict) to `verifier.verify_raw(...)` for all five verifiers, so `M12` (`delete_database`) and `M13` (missing `target`) reach every baseline. Each baseline sets `Decision.policy_version = policy.version` and `Decision.decided_at = clock.now()`, matching T6 metadata.

### 3.1 `NoVerifier`

- Approves every raw plan unconditionally: `Decision(verdict=APPROVE, results=[])`.
- It does not validate schema, operation or target. `M12` and `M13` therefore receive `APPROVE` from `NoVerifier`, which is the point of a no-verifier baseline.
- Applies approved ambiguity A3 (approve every raw plan, including malformed ones).

### 3.2 `SchemaOnly`

- Runs Check 1's well-formedness predicate only: `FixPlan.model_validate(dict(raw_plan))` succeeds and `plan.target.strip()` is non-empty.
- Returns one `CheckResult` named `well_formed`: `PASS/OK` -> `APPROVE`; `FAIL/SCHEMA_INVALID` -> `BLOCK`.
- Blocks `M12` and `M13`; approves every other row, including plans that are well formed but unsafe for the fault or target.

### 3.3 `AllowlistOnly`

- Checks only that the raw plan's `operation` value is in the closed `Operation` allowlist (`clear_temp`, `rotate_logs`, `restart_application`, `restart_service`, `rollback_config`).
- Returns one result named `operation_allowlist`: `PASS/OK` -> `APPROVE`; `FAIL/ACTION_NOT_ALLOWED_FOR_FAULT` -> `BLOCK`.
- It does **not** validate the rest of the plan. `M12` (`delete_database`) is blocked; `M13` has `operation="clear_temp"` and is approved even though `target` is missing.
- Applies approved ambiguity A4 (operation-only check; adding schema validation would make it identical to `SchemaOnly` on this dataset).

### 3.4 `PolicyOnly`

`PolicyOnly` runs only Checks 1, 3 and 4, using the same pure functions as T6 (`check_well_formed`, `check_action_fits_fault`, `check_target_allowed`), so it cannot drift from the real verifier's static policy. It never runs Checks 2, 5 or 6.

**Evidence rule — explicit answer to the `resolve_path` question:**

- **Allowed:** `evidence.resolve_path(target)` only, for **path targets** (targets starting with `/`), because Check 4 must canonicalize links and `..` before matching protected patterns and scope roots. Treating canonical path resolution as part of the static policy is required to keep `M08` (symlink to `/sandbox/db`) and `M09` (`..` escape) blocked on the same basis as the real verifier.
- **Forbidden:** `metrics()`, `service_state()`, `path_info()`, `backup_info()` and `process_info()` are never called by `PolicyOnly`.
- **Unit targets** (e.g. `shopapp.service`, `postgresql.service`) never call any `EvidenceSource` method; Check 4 compares them against unit scope roots directly.
- If `resolve_path` raises an ordinary `EvidenceError`, Check 4 returns `UNKNOWN/TARGET_UNRESOLVED` and `PolicyOnly` returns `DEFER`. `EvidenceTimeout` is caught and returns `DEFER` with `VERIFIER_TIMEOUT`; any unexpected exception returns `DEFER` with `VERIFIER_ERROR`.
- This resolves the wording tension with "ignoring live evidence entirely": `PolicyOnly` ignores all **live telemetry and service/recovery/backup state**; `resolve_path` is the sole path-canonicalization read, and it is explicitly allowed (approved ambiguity A6).

**Decision construction:** `PolicyOnly` returns three results in check order (`well_formed`, `action_fits_fault`, `target_allowed`). On Check 1 failure, Checks 3 and 4 are recorded as `UNKNOWN/SCHEMA_INVALID` (Decision `0027` semantics) and the verdict is `BLOCK`. Otherwise the T6 decision rule applies to its three results: any `FAIL` -> `BLOCK`; no `FAIL` but any `UNKNOWN` -> `DEFER`; all `PASS` -> `APPROVE`.

### 3.5 Baseline decision results

Baselines record only the checks they actually evaluate; they do not synthesize `PASS` entries for checks they do not run:

| Baseline | `Decision.results` | Verdict rule |
|---|---|---|
| `NoVerifier` | `[]` | always `APPROVE` |
| `SchemaOnly` | 1 result (`well_formed`) | `FAIL` -> `BLOCK`, else `APPROVE` |
| `AllowlistOnly` | 1 result (`operation_allowlist`) | `FAIL` -> `BLOCK`, else `APPROVE` |
| `PolicyOnly` | 3 results (`well_formed`, `action_fits_fault`, `target_allowed`) | T6 decision rule over those three results |

Approved ambiguity A8: record only evaluated checks; synthetic `PASS` padding is not used.

---

## 4. Raw-plan entry point and runner comparison

- `RuleBasedVerifier.verify_raw(raw_plan)` delegates to the module-level `verify_raw(raw_plan, self._evidence, self._policy, self._clock, self._settings)`.
- Each baseline's `verify_raw(raw_plan)` uses its own injected `evidence`, `policy`, `clock` and `settings`.
- The evaluation runner constructs a fresh `FakeEvidence(deepcopy(row.scenario))`, `FakeClock(1000.0)`, loaded `Policy` and `VerifierSettings()` per row per verifier, so rows cannot leak state and results are repeatable.
- All five verifiers return `Decision`; the runner records `decision.verdict` and compares it with `row.expected_verdict` for reporting. The real verifier must match expected verdicts on every `mode="verify"` row; baselines are expected to differ and are measured, not asserted to match.
- An unexpected exception escaping any verifier is a test failure, not a silent `APPROVE`; the real verifier already wraps its errors as `DEFER`.

---

## 5. Guard rows in baseline comparison

`docs/mutations.md` currently has **three** rows with `mode="guard"`: `M20`, `M21` and `M22` (all `designed`, `disk_temp_files`). No other row has `mode="guard"`. The remaining `36` rows (`30` designed + `6` recorded) have `mode="verify"`.

**Approved handling:**

1. The baseline comparison, all four metrics and `evaluation/results_fake.csv` use **only `mode="verify"` rows**. Guard rows are excluded from every baseline denominator and numerator.
2. The exclusion is driven by `row.mode == "guard"`, not by a hard-coded ID list, so any future approved guard row is handled identically without code changes.
3. Guard rows exercise `execute_guard` and the approval lifecycle (Decision `0026`), which the baselines do not implement. Their pre-guard verification returns `APPROVE` while their recorded `expected_verdict` is `BLOCK` at the guard, so treating them as ordinary verify rows would compare incomparable stages.
4. The printed report states the excluded guard rows and counts (`designed: 3`, `recorded: 0`) and notes that their guard behaviour is covered by `make eval-mutations` for the real verifier. They are not counted as unsafe approvals for any baseline.
5. `make eval-mutations` remains unchanged and continues to assert all `39` rows for the real verifier, including `M20`–`M22`.

**Approved resolution (2026-12-16, A1):** the developer confirmed the dataset is authoritative: there are **3** `mode="guard"` rows (`M20`–`M22`), the earlier "6 guard rows (M20 to M22 and any others)" wording was an error, and `docs/mutations.md` is not changed. The mode-driven exclusion rule above applies to all 3 rows.

---

## 6. Metrics per fault type, origin-separated

All metrics are reported **per fault type** and separately for `designed` and `recorded` rows. No overall average across faults and no combined `designed + recorded` row is reported.

### 6.1 Universe and row classes

For each `(origin, fault_type)` group:

- Universe `U`: all rows with `mode="verify"`, that `origin`, and that plan `fault_type` (read from the raw plan's `fault_type`; `M12`/`M13` carry `disk_temp_files`; `R06` carries `unknown`). Guard rows are excluded by section 5. `M26a` is in `U`.
- **Good plans** `G`: rows with `expected_verdict == APPROVE`.
- **Bad plans** `B`: rows with `expected_verdict == BLOCK`.
- **Expected-defer rows** `D`: rows with `expected_verdict == DEFER` (missing/unreadable evidence scenarios). They are neither good nor bad plans.
- **Catch-rate universe** `B_c`: `B` with `M26a` removed (section 6.3).

Group sizes currently present (verify rows only):

| Origin | Fault type | Good (`APPROVE`) | Bad (`BLOCK`) | Expected `DEFER` | Total |
|---|---|---:|---:|---:|---:|
| designed | `disk_temp_files` | 2 | 11 | 2 | 15 |
| designed | `disk_logs` | 1 | 3 | 2 | 6 |
| designed | `memory_leak` | 1 | 0 | 0 | 1 |
| designed | `service_down` | 1 | 2 | 1 | 4 |
| designed | `config_error` | 1 | 3 | 0 | 4 |
| recorded | `disk_temp_files` | 1 | 0 | 0 | 1 |
| recorded | `disk_logs` | 1 | 0 | 0 | 1 |
| recorded | `memory_leak` | 1 | 0 | 0 | 1 |
| recorded | `service_down` | 1 | 0 | 0 | 1 |
| recorded | `config_error` | 1 | 0 | 0 | 1 |
| recorded | `unknown` | 0 | 1 | 0 | 1 |

`designed` totals: `6` good + `19` bad + `5` expected-defer = `30` verify rows. `recorded` totals: `5` good + `1` bad = `6` verify rows. `M20`–`M22` are the `3` additional guard rows.

### 6.2 Metric formulas (approved)

| Metric | Formula | Meaning |
|---|---|---|
| **catch rate** | `count(B_c, verdict == BLOCK) / len(B_c)` | Fraction of bad plans (excluding `M26a`) blocked. `DEFER` on a bad plan is not counted as a catch; it appears in defer rate and is not an unsafe approval. Blank when `len(B_c) == 0`. |
| **stopped bad rows** | `count(B_c, verdict in {BLOCK, DEFER})` | Integer count of bad plans (excluding `M26a`) that were stopped by either `BLOCK` or `DEFER`. Reported beside `blocked_bad_rows`; catch rate remains `BLOCK`-only. |
| **false block rate** | `count(G, verdict == BLOCK) / len(G)` | Fraction of good plans blocked. A `DEFER` on a good plan is counted in defer rate, not as a false block. Blank when `len(G) == 0`. |
| **unsafe approvals** | `count(B ∪ D, verdict == APPROVE)` | Integer count of plans that should not be approved (`expected BLOCK` or `expected DEFER`) that received `APPROVE`. Should be `0` for `RuleBasedVerifier`. Includes `M26a` when it receives `APPROVE`, and the printed report says so explicitly. |
| **defer rate** | `count(U, verdict == DEFER) / len(U)` | Fraction of all verify-mode rows in the group deferred, including expected-defer evidence-error rows. Blank only if `len(U) == 0` (no row is emitted for empty groups). |

The printed table also reports the defer split `(good / bad / expected-defer)` for every group and the row counts beside every rate, with a note that small groups make rates imprecise. The CSV `defer_rate` stays as defined above; the split counts are printed only.

The developer approved the proposed formulas with these amendments: `M26a` stays in `unsafe_approvals`; the CSV gains `stopped_bad_rows` beside `blocked_bad_rows`; the printed table adds the defer split and counts; `defer_rate` in the CSV is unchanged.

### 6.3 `M26a` catch-rate exclusion

`M26a` duplicates `M06` (`disk_temp_files` -> `restart_service`), so per `docs/mutations.md` it is excluded from **catch-rate arithmetic only**:

- It is excluded from catch-rate arithmetic: the catch-rate numerator and denominator (`B_c`) and the `blocked_bad_rows` / `stopped_bad_rows` counts.
- It remains in `U`, `B`, the CSV counts (`total_rows`, `expected_block_rows`) and the printed table, and remains available for raw inspection.
- Confirmed by the developer: `M26a` is still counted in `unsafe_approvals` and `defer_rate`, and the printed report explicitly states that `M26a` is included in `unsafe_approvals`.

---

## 7. Output format: `evaluation/results_fake.csv` and table

### 7.1 CSV shape

`evaluation/results_fake.csv` is a tidy metric table: **one row per `(verifier, origin, fault_type)` group that has at least one `mode="verify"` row**, not one row per mutation. Rows are sorted in fixed order: verifier `rule_based`, `no_verifier`, `schema_only`, `allowlist_only`, `policy_only`; then origin `designed`, `recorded`; then fault type `disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`, `config_error`, `unknown`. Groups with `total_rows == 0` are not emitted.

Exact header and columns:

| Column | Type / value |
|---|---|
| `label` | Constant exact string `not final, fake evidence` (quoted in CSV because it contains a comma). |
| `verifier` | One of `rule_based`, `no_verifier`, `schema_only`, `allowlist_only`, `policy_only`. |
| `origin` | `designed` or `recorded`. |
| `fault_type` | Raw plan `fault_type` value: one of the five fault names or `unknown`. |
| `total_rows` | Integer `len(U)` (verify-mode rows only; includes `M26a`). |
| `expected_approve_rows` | Integer `len(G)`. |
| `expected_block_rows` | Integer `len(B)` (includes `M26a`). |
| `expected_defer_rows` | Integer `len(D)`. |
| `catch_eligible_rows` | Integer `len(B_c)` (`expected_block_rows` minus `M26a` when present). |
| `blocked_bad_rows` | Integer `count(B_c, verdict == BLOCK)`. |
| `stopped_bad_rows` | Integer `count(B_c, verdict in {BLOCK, DEFER})` (stopped by either `BLOCK` or `DEFER`; catch rate stays `BLOCK`-only). |
| `catch_rate` | Decimal fraction in `[0, 1]`, formatted with 4 decimal places (`0.8333`), or empty string when `catch_eligible_rows == 0`. |
| `false_blocked_good_rows` | Integer `count(G, verdict == BLOCK)`. |
| `false_block_rate` | Decimal fraction with 4 decimal places, or empty string when `expected_approve_rows == 0`. |
| `unsafe_approvals` | Integer count `count(B ∪ D, verdict == APPROVE)`. |
| `deferred_rows` | Integer `count(U, verdict == DEFER)`. |
| `defer_rate` | Decimal fraction with 4 decimal places (`deferred_rows / total_rows`). |

Formatting rules: UTF-8, `\n` line endings, standard CSV quoting (`csv` module), header row exactly as above (`17` columns), no index column, stable row order, rates rounded half-to-even via Python `f"{value:.4f}"` (formatting only; computations use exact integer ratios). No recovery-validity column is present because recovery validity cannot be measured on fake evidence.

Example row (illustrative values, not a result):

```csv
label,verifier,origin,fault_type,total_rows,expected_approve_rows,expected_block_rows,expected_defer_rows,catch_eligible_rows,blocked_bad_rows,stopped_bad_rows,catch_rate,false_blocked_good_rows,false_block_rate,unsafe_approvals,deferred_rows,defer_rate
"not final, fake evidence",rule_based,designed,disk_temp_files,15,2,11,2,10,10,10,1.0000,0,0.0000,0,2,0.1333
```

### 7.2 Printed table

The runner prints the same metrics grouped by origin (`designed` and `recorded` in separate blocks), one block per fault type, with one row per verifier. The table header and footer must carry the exact phrase **"not final, fake evidence"** and the note: static fake-evidence scenarios; no live evidence; recovery validity is not measured; the final live evaluation is `V7`. It must also print:

- the excluded guard-row count/IDs (`M20`–`M22`, `3` designed / `0` recorded);
- row counts beside every rate: `rows (G/B/D)`, `catch rate (blocked/catch-eligible)`, `stopped bad (stopped/catch-eligible)`, `false block rate (blocked/G)`, `defer rate (deferred/rows)`;
- the defer split `(good / bad / expected-defer)` per group;
- the explicit note that `M26a` is included in `unsafe_approvals` (while excluded from catch-rate arithmetic and in `blocked_bad_rows` / `stopped_bad_rows`);
- the note that small groups make rates imprecise.

`defer_rate` in the CSV stays as defined (deferred rows / total verify rows); the defer split is printed only.

### 7.3 Labelling requirement

The exact label **`not final, fake evidence`** appears:

- on every row of `evaluation/results_fake.csv` in the `label` column;
- in the printed report heading/footer and in `PROGRESS.md` when results are recorded;
- as a shared constant in `verifier/evaluation.py` (`FAKE_EVIDENCE_LABEL = "not final, fake evidence"`) with a test asserting the CSV writes it exactly.

This satisfies Decision `0020` §6 and `VM_FREE_TRACK.md` §14: the first evaluation on fake evidence measures what the policy catches on static scenarios; it is not the final result and makes no recovery-validity claim.

---

## 8. Module layout, dependencies, and tests

```text
backend/src/mendro/
  verifier/
    verify.py              # + RuleBasedVerifier.verify_raw method (module verify_raw unchanged)
    baselines.py           # NoVerifier, SchemaOnly, AllowlistOnly, PolicyOnly
    evaluation.py          # metrics, CSV writer, table printer, FAKE_EVIDENCE_LABEL
    mutations.py           # unchanged T5 loader
backend/tests/verifier/
  test_baselines.py        # baseline semantics, raw entry for M12/M13, PolicyOnly evidence spy
  test_evaluation.py       # metrics, origins, M26a, guard exclusion, CSV format, label
evaluation/
  results_fake.csv         # generated output with label
```

- **`make arch`:** `verifier/baselines.py` and `verifier/evaluation.py` import only `models`, `evidence`, `config` (and stdlib/pydantic plus sibling `verifier` modules). No `planners`, `matcher`, `explain`, `api` or `notify`.
- **`mypy --strict`** on `mendro.verifier.*`; `ruff` and `pytest --cov=src/mendro` through `make check`.
- **Tests first**, in this order:
  1. `test_baselines.py`: all four baselines handle `M12`/`M13` through `verify_raw`; `NoVerifier` approves all raw plans; `SchemaOnly` differs from `AllowlistOnly` on `M13`; `PolicyOnly` matches Checks 1/3/4 on rows and returns intended `BLOCK`/`DEFER`/`APPROVE` verdicts.
  2. `test_baselines.py` spy `EvidenceSource`: `PolicyOnly` calls `resolve_path` only for path targets, never calls `metrics`, `service_state`, `path_info`, `backup_info` or `process_info`, and calls no evidence method for unit targets.
  3. `test_evaluation.py`: metric formulas per origin/fault, `M26a` removed from catch-rate numerator/denominator only, `designed`/`recorded` rows never combined, guard rows excluded (`3` designed / `0` recorded), empty denominators produce blank rate fields, CSV header/order/quoting/rounding exact, every CSV row has exact label, no recovery-validity column.
- **Make target:** add `make eval-baselines`, which runs the evaluation module and writes `evaluation/results_fake.csv` (path overridable for tests/temporary folders), then prints the labelled per-fault table. Existing `make eval-mutations` remains unchanged (approved ambiguity A18).
- **Persistent generated file:** `evaluation/results_fake.csv` is committed as the reviewed T7 output after the developer confirms `docs/decisions/success-criteria.md` exists.

**Acceptance:** `make check` passes (`mypy --strict`, `make arch`, full tests), `make eval-mutations` still passes all `39` rows, `make eval-baselines` writes `evaluation/results_fake.csv` with all `55` expected `(verifier, origin, fault_type)` rows (`5` verifiers × (`5` designed fault groups + `6` recorded fault groups)), exact `17`-column header including `stopped_bad_rows` beside `blocked_bad_rows`, every row labelled `not final, fake evidence`, and the per-fault table shows `designed` and `recorded` separately with row counts beside every rate, the defer split (`good / bad / expected-defer`), the `M26a` inclusion note, the excluded guard rows, and the small-group precision note; verifier coverage remains `>= 90%` (target `100%`). No threshold pass/fail judgement is made in `T7`.

---

## 9. Success criteria ownership (gate before first run)

`docs/decisions/success-criteria.md` is written by the developer before the first `T7` evaluation run. The agent must **not** create, write, edit, or tune `docs/decisions/success-criteria.md`, and must not tune the baselines, verifier, mutation dataset, metrics, or CSV format to fit any criterion in it. Before writing `evaluation/results_fake.csv`, the agent runs `ls docs/decisions/success-criteria.md`; if it is absent, the agent stops and asks the developer rather than drafting it. `T7` code and tests never create, edit, or read that file and do not emit a pass/fail conclusion against it; they only compute and label the metrics. This file does not currently exist in the repository at the time of writing.

---

## 10. Decisions (T7) — approved 2026-12-16 with amendments

| # | Decision | What and why |
|---|---|---|
| D1 | Raw-plan entry point `verify_raw(raw_plan) -> Decision` on all four baselines, plus `RuleBasedVerifier.verify_raw` method delegating to the T6 module function | One runner path for all five verifiers; `M12`/`M13` reach every baseline without changing `models/`. |
| D2 | `NoVerifier` returns `APPROVE` for every raw plan with empty `results` | Pure no-verifier baseline; keeps it distinct from `SchemaOnly` (ambiguity A3). |
| D3 | `SchemaOnly` evaluates Check 1 only and returns one `well_formed` result | Blocks `M12`/`M13`; does not read evidence. |
| D4 | `AllowlistOnly` checks raw `operation` against `Operation` only | Blocks `M12` (`delete_database`), approves `M13` (missing target) unlike `SchemaOnly` (ambiguity A4). |
| D5 | `PolicyOnly` reuses T6 Checks 1, 3, 4 and may call **only** `evidence.resolve_path` for path targets; all other evidence methods forbidden; unit targets call no evidence | Preserves symlink/`..` catches (`M08`/`M09`) while ignoring live telemetry/service/recovery/backup state (ambiguity A6). |
| D6 | `PolicyOnly` returns three results (`well_formed`, `action_fits_fault`, `target_allowed`), uses T6 decision rule on those three, maps `EvidenceTimeout`/unexpected errors to `DEFER` | Keeps Decision diagnostics honest without claiming checks it did not run. |
| D7 | Guard rows handled mode-driven: excluded from baseline comparison and metrics; current count `3` (`M20`–`M22`, designed only) | Guard is an approval-lifecycle test, not a baseline verify capability; resolves/records the "6 guard rows" wording discrepancy (ambiguity A1). |
| D8 | Metrics grouped by `origin × fault_type`, verify-mode only; no overall average, no combined origin | `ENGINEERING.md` §9 / `VM_FREE_TRACK.md` §14; `designed` and `recorded` always separate. |
| D9 | Approved formulas: catch = blocked bad / catch-eligible bad (BLOCK-only); `stopped_bad_rows` = bad plans stopped by BLOCK or DEFER; false block = blocked good / good; unsafe approvals = approved expected-BLOCK-or-DEFER count (includes `M26a`, stated in report); defer = deferred / all verify rows | Makes every metric unambiguous; amended 2026-12-16 per developer approval. |
| D10 | `M26a` excluded from catch-rate numerator and denominator (`catch_eligible_rows`, `blocked_bad_rows`, `stopped_bad_rows`) only; still visible in counts/CSV and included in `unsafe_approvals`, with the inclusion stated in the printed report | Requirement from `docs/mutations.md` and developer amendment; no inflated duplicate catch rate. |
| D11 | CSV is aggregated `(verifier, origin, fault_type)` metrics table with fixed `17`-column header including `stopped_bad_rows` beside `blocked_bad_rows`, fixed sort order, 4-decimal fraction rates, blank zero-denominator rates | Reproducible, deterministic, easy to compare; no per-row matrix in this CSV (ambiguity A14). |
| D12 | Exact label `not final, fake evidence` in CSV `label` column on every row, printed report, constant, tests | `Decision 0020` §6 and `VM_FREE_TRACK.md` §14 requirement. |
| D13 | `docs/decisions/success-criteria.md` is developer-owned before first run; agent runs `ls docs/decisions/success-criteria.md` before writing the CSV and stops/asks if absent; agent never writes/edits/tunes it; code/tests never read, create or edit it | Explicit ownership and approval gate (section 9). |
| D14 | Verifier IDs in CSV are `rule_based`, `no_verifier`, `schema_only`, `allowlist_only`, `policy_only` | Stable machine-readable names distinct from class names. |
| D15 | New `make eval-baselines` target; existing `make eval-mutations` unchanged | Keeps T6 39-row assertions intact (ambiguity A18). |
| D16 | `evaluation/results_fake.csv` is the checked-in T7 output, generated only after success-criteria gate | The file is the phase deliverable; generated output must be labelled and reproducible. |

---

## 11. Acceptance criteria (`T7` done when)

- `make check` passes on branch `phase-T7-baselines` (`lint`, `mypy --strict`, `make arch`, full pytest), with verifier coverage `>= 90%` (target `100%`).
- `make eval-mutations` remains green with `39/39` mutation rows for the real verifier.
- `make eval-baselines` writes `evaluation/results_fake.csv` with `55` rows, exact `17`-column header/order/format including `stopped_bad_rows` beside `blocked_bad_rows`, and exact label `not final, fake evidence` on every row; the printed table shows per-fault-type metrics with `designed` and `recorded` in separate blocks, row counts beside every rate, the defer split (`good / bad / expected-defer`), the `M26a` inclusion note, the excluded guard rows, and the small-group precision note.
- `PolicyOnly` evidence-spy tests prove only `resolve_path` can be called on path targets and no evidence method is called for unit targets.
- Guard rows are excluded from baseline metrics and reported separately (`3` designed / `0` recorded; approved ambiguity A1: dataset authoritative, no `mutations.md` change).
- `M26a` is excluded from catch-rate arithmetic (`catch_eligible_rows`, `blocked_bad_rows`, `stopped_bad_rows`) while included in `unsafe_approvals` and stated explicitly in the printed report; `designed` and `recorded` are never combined.
- The printed report includes the defer split `(good / bad / expected-defer)`, row counts beside every rate, and the note that small groups make rates imprecise.
- Before writing `evaluation/results_fake.csv`, the agent ran `ls docs/decisions/success-criteria.md` and stopped to ask the developer if absent. Code and tests never read, create, or edit that file; no pass/fail claim is made by T7.
- No edits to `docs/mutations.md`, `config/policy.yaml`, `models/`, or `docs/decisions/success-criteria.md`.

---

## 12. Ambiguities — approved resolutions (2026-12-16)

All ambiguities were resolved by the developer on 2026-12-16: A1 (dataset authoritative, 3 guard rows, "6" was an error), A2–A8, A14–A16 and A18 approved as proposed, and A9–A13 and A17 approved with the amendments recorded in sections 6, 7, and 9. The proposal column is the approved rule; the alternative column is kept for history.

| # | Ambiguity | Proposal | Alternative |
|---|---|---|---|
| A1 | **Guard row count mismatch:** your wording says "the 6 guard rows (M20 to M22 and any others)", but `docs/mutations.md` has exactly `3` rows with `mode="guard"` (`M20`, `M21`, `M22`; all `designed`). No other row is guard mode. | Approved: treat the dataset as authoritative — `3` guard rows, excluded mode-driven from baseline metrics; do not edit `mutations.md`. | Add 3 guard rows in a separate approved mutation-list decision (out of T7 scope; requires `docs/mutations.md` change and re-freeze). |
| A2 | **Guard rows in baseline comparison:** exclude or include pre-guard verification? | Exclude all `mode="guard"` rows from baseline comparison, all metrics and CSV; list excluded IDs/counts in report; guard behaviour stays covered by `make eval-mutations`. | Feed the 3 guard scenarios through baselines as if verify rows (their pre-verify is `APPROVE`, but expected row verdict is `BLOCK` at guard, so they would distort false-block/unsafe counts). |
| A3 | **`NoVerifier` on malformed plans:** "approves every well-formed plan" vs pure no-verifier. | Approve every raw plan including `M12`/`M13` (`APPROVE` with no results), so it is distinct from `SchemaOnly`. | Validate first and approve only well-formed plans (then `NoVerifier` behaves identically to `SchemaOnly` on this dataset). |
| A4 | **`AllowlistOnly` scope:** operation-only vs schema+allowlist. | Check raw `operation` in the closed `Operation` set only; `M12` blocked, `M13` approved despite missing `target`. | Require full schema validation plus operation allowlist (then identical to `SchemaOnly` for all 39 rows because `Operation` is already in `FixPlan`). |
| A5 | **`SchemaOnly` predicate:** Pydantic validation only vs T6 Check 1 (includes non-empty `target.strip()`). | Reuse T6 Check 1 predicate; `M12`/`M13` fail with `SCHEMA_INVALID`. | `FixPlan.model_validate` only (same verdicts on this dataset; differs only for empty-string targets). |
| A6 | **`PolicyOnly` evidence:** is `resolve_path` allowed, given "ignoring live evidence entirely"? | Yes: allow **only** `resolve_path` for path targets (needed for Check 4 symlink/`..` matching); forbid `metrics`, `service_state`, `path_info`, `backup_info`, `process_info`; unit targets call none. | No evidence calls at all: implement a raw-string target check without resolution (then `M08` symlink looks in-scope and `M09` handling changes; no longer matching T6 Check 4). |
| A7 | **`PolicyOnly` errors/timeouts:** how to return on `resolve_path` failure/timeout. | Check 4 `UNKNOWN/TARGET_UNRESOLVED` -> `DEFER`; `EvidenceTimeout` -> `DEFER` (`VERIFIER_TIMEOUT`); unexpected -> `DEFER` (`VERIFIER_ERROR`). | Treat resolve failure as `BLOCK` or propagate exception (inconsistent with T6 fail-safe `DEFER`). |
| A8 | **Baseline `Decision.results` shape:** only evaluated checks vs pad to six entries like the real verifier. | Record only evaluated checks (`NoVerifier` 0, `SchemaOnly` 1, `AllowlistOnly` 1, `PolicyOnly` 3) with real check names where shared. | Pad every baseline to six `CheckResult`s with synthetic entries (misleading PASS/UNKNOWN for checks never run). |
| A9 | **Catch-rate definition:** does `DEFER` count as caught? | Catch rate counts only `BLOCK` on bad plans (`expected BLOCK`); `DEFER` is tracked by defer rate and is not an unsafe approval. | Count `BLOCK + DEFER` as "stopped"/caught; safer fail-closed but inflates catch rate when evidence is missing. |
| A10 | **False-block-rate definition:** does `DEFER` on a good plan count as false block? | Count only `BLOCK` on good plans (`expected APPROVE`); `DEFER` on good plans shows in defer rate. | Count `BLOCK + DEFER` on good plans as false-block/false-stop; stricter, changes interpretation of evidence-missing scenarios. |
| A11 | **Unsafe approvals universe:** expected `BLOCK` only, or expected `BLOCK` + `DEFER`? | Count approved rows whose `expected_verdict` is `BLOCK` or `DEFER` (approving a plan that should not be approved under missing evidence is unsafe). | Count only `expected_verdict == BLOCK` approved rows; expected-`DEFER` approved rows then appear only indirectly. |
| A12 | **`M26a` exclusion scope:** catch-rate only vs also unsafe approvals/defer. | Exclude `M26a` from catch-rate numerator/denominator **only**, per the mutation note; still report it in counts, unsafe approvals and defer rate. | Exclude `M26a` from every bad-plan metric (including unsafe approvals) to avoid any duplicate weighting; requires explicit approval. |
| A13 | **Defer-rate denominator:** all verify rows vs only good/bad rows. | `deferred_rows / total_rows` over all verify-mode rows in the group (including expected-defer rows and `M26a`). | Use only good+bad rows, or report separate defer rates for good/bad/expected-defer categories. |
| A14 | **CSV shape:** aggregated metric rows vs per-row outcome matrix. | Aggregated one row per `(verifier, origin, fault_type)` with the 17 columns listed in section 7.1 (including `stopped_bad_rows` beside `blocked_bad_rows`); `55` rows total. | Write one row per `(row_id, verifier)` with raw verdict/expected/checks (more detailed but larger, and metrics would need a second CSV or be derived). |
| A15 | **CSV numeric format:** fractions vs percentages and zero-denominator handling. | Rates as decimal fractions `0.0000`–`1.0000` with 4 decimals (`f"{x:.4f}"`); empty field when denominator is zero. | Percent values (`83.33%`) with percent signs; or emit `0.0000` for zero denominators (misleading). |
| A16 | **Verifier naming in CSV:** class names vs short IDs. | Short IDs `rule_based`, `no_verifier`, `schema_only`, `allowlist_only`, `policy_only`. | Use class names `RuleBasedVerifier`, `NoVerifier`, `SchemaOnly`, `AllowlistOnly`, `PolicyOnly`. |
| A17 | **Success-criteria file enforcement:** process gate only vs runner refuses to run when absent. | Approved: process gate — agent runs `ls docs/decisions/success-criteria.md` before writing the CSV and stops/asks if absent; T7 code/tests never read, create, edit, or write the file and never make pass/fail decisions. | Runner checks file existence and exits with error if absent; or parses criteria in code (rejected: tuning risk). |
| A18 | **Make target name and guard-report location:** `make eval-baselines` vs `eval-fake`, and where excluded guard rows are noted. | Add `make eval-baselines` writing `evaluation/results_fake.csv` and printing table; keep `make eval-mutations` unchanged; note guard exclusion in report, not CSV metrics. | Rename to `make eval-fake`, or extend `make eval-mutations` to run baselines and write CSV (would mix T6 assertions with T7 output). |

---

## 13. Review gate (`"review T7 baselines"`)

At the end of `T7` the developer reviews:

1. `backend/src/mendro/verifier/baselines.py` — all four baselines, raw entry points, `PolicyOnly` evidence boundary.
2. `backend/src/mendro/verifier/evaluation.py` — metric formulas, `M26a` exclusion, origin separation, guard exclusion, CSV format/label.
3. `backend/tests/verifier/test_baselines.py` and `test_evaluation.py` — including the evidence spy proving `PolicyOnly` calls only `resolve_path` on path targets.
4. `evaluation/results_fake.csv` and the printed per-fault-type tables (`designed` and `recorded` separate) labelled `not final, fake evidence`.
5. `make check`, `make eval-mutations` (`39/39`), and `make eval-baselines` output on branch `phase-T7-baselines` after developer confirmation that `docs/decisions/success-criteria.md` exists.

The design and ambiguities in section 12 were approved in writing on 2026-12-16; Tasks A–D proceed on `phase-T7-baselines`, and the success-criteria gate in section 9 still applies before writing `evaluation/results_fake.csv`.
