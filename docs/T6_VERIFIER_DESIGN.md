# Mendro Verifier Design (Phase T6)

Commit as `docs/T6_VERIFIER_DESIGN.md`. This is the detailed design for phase `T6`. `ENGINEERING.md` and `VM_FREE_TRACK.md` stay the source for principles and contracts, and `docs/OBJECTIVE3_DESIGN.md` stays the source for Objective 3 sequencing. If this file and `OBJECTIVE3_DESIGN.md` disagree, this file wins on how `T6` is built and `OBJECTIVE3_DESIGN.md` wins on sequencing. If a decision here changes, edit this file first, then the code, and record the reason in `docs/decisions/`.

> **Status: APPROVED by the developer, 2026-12-16, with the amendments recorded in [Decision 0028](decisions/0028-t6-verifier-contracts-and-placeholders.md).**
> D1–D13 and A1–A18 were approved as proposed, except that absent `busy` is `UNKNOWN` (A16, section 3.3) and the two fixture-fitted Check 2 values are placeholders that `V4` must measure (sections 4.2, 4.3, 6). `docs/mutations.md` stays frozen at `dfa06df` (tagged `T5-done`) and is **not** edited by `T6`. `models/`, `models/enums.py`, `models/interfaces.py` and `config/policy.yaml` are unchanged.

---

## 1. Purpose and scope

Phase `T6` implements the independent, deterministic six-check verifier, its `DEFER` wrapper, the `Approval` record and `execute_guard`, and the parametrised run of `docs/mutations.md`, so that `make eval-mutations` reproduces every expected verdict **before** any baseline (`T7`) is written.

**It does:**
- Implement the six checks as pure functions `(plan, evidence, policy, settings) -> CheckResult`.
- Implement `verify` / `verify_raw` so a plan always gets a `Decision` with six recorded check results.
- Implement `issue_approval` and `execute_guard` (expiry, tampering, target change, re-verify).
- Implement scope matching (segment-based) and protected-pattern matching (globstar `**`).
- Add `VerifierSettings` to `config/settings.py` (no magic numbers).
- Add `make eval-mutations`, which runs all `39` rows (`33` `designed` + `6` `recorded`) and asserts the **exact** set of `FAIL` checks per row.
- Reach `>= 90%` line coverage on `mendro/verifier/`, with `mypy --strict` and `make arch` green.

**It does not:**
- Change `docs/mutations.md`, `policy.yaml`, `models/core.py`, `models/enums.py`, or `models/interfaces.py`.
- Implement the baselines or write `evaluation/results_fake.csv` (`T7`).
- Implement the real Linux `EvidenceSource` (`V4`) or the executor (`V5`).
- Use the planner's or matcher's evidence, or the LLM's text (`make arch` forbids the imports).

---

## 2. Contracts used and proposed additions

### 2.1 Existing contracts (verified)

| Contract | Location | Use in `T6` |
|---|---|---|
| `FixPlan`, `CheckResult`, `Decision`, `Approval`, `Policy` | `models/core.py` | Verifier input/output, approval record. |
| `CheckStatus`, `Verdict`, `ReasonCode`, `Operation`, `FaultType`, `Risk` | `models/enums.py` | Status, verdicts, reasons, action list. |
| `Verifier.verify(plan) -> Decision` | `models/interfaces.py` | Implemented by the T6 verifier and, later, the `T7` baselines. |
| `EvidenceSource` (`metrics`, `service_state`, `resolve_path`, `path_info`, `backup_info`, `process_info`) | `models/interfaces.py` | The verifier's only evidence port. |
| `FakeEvidence` | `evidence/fake.py` | Scenario-driven evidence for every mutation row. |
| `Clock.now() -> float` | `models/clock.py` | `Decision.decided_at`, approval expiry. |
| `MutationRow`, `GuardExpectation`, `load_mutations` | `verifier/mutations.py` | The evaluation input. |
| `execute_guard(approval) -> bool` | `verifier/approval.py` | **Stub today**; `T6` replaces it (proposal 2.2.4). |

### 2.2 Proposed additions (all need approval)

| # | Addition | Why it cannot be avoided |
|---|---|---|
| 2.2.1 | `VerifierSettings` (frozen Pydantic, `config/settings.py`, instance on `Settings`) | `ENGINEERING.md` §11 forbids magic numbers for the timeout, approval TTL and Check 2 threshold. |
| 2.2.2 | `GuardResult` (frozen Pydantic, `verifier/approval.py`) | The guard must return a reason code (`APPROVAL_EXPIRED`, `APPROVAL_TAMPERED`, `TARGET_CHANGED`) for the audit log; `bool` cannot carry it. |
| 2.2.3 | `EvidenceTimeout(EvidenceError)` in `evidence/base.py`, raised by `FakeEvidence` when `scenario["timeout"]` | Lets `M19` (timeout) and `M18` (source error) get different reason codes (`VERIFIER_TIMEOUT` vs `EVIDENCE_MISSING`) without changing the existing `EvidenceError` contract. |
| 2.2.4 | `execute_guard(approval, plan, evidence, policy, clock, settings) -> GuardResult` | The one-argument stub cannot re-run checks or re-resolve the target, which `ENGINEERING.md` §7 and `M20`–`M22` require. No production caller exists today. |
| 2.2.5 | `verify_raw(raw_plan: Mapping[str, Any], ...) -> Decision` alongside `Verifier.verify(FixPlan)` | `M12` and `M13` are deliberately schema-invalid and cannot become a `FixPlan`, so the evaluator needs a raw entry point to reach Check 1. |

**Not proposed:** a multi-sample evidence port (see 4.1), a new `ReasonCode` (see 4.4), and any edit to `policy.yaml` (see 5.3).

---

## 3. The six checks

Every check is a pure function and every check always runs. Reason codes must be one of the `18` existing enum values.

| # | Check | Inputs | PASS | FAIL | UNKNOWN |
|---|---|---|---|---|---|
| 1 | Well formed | raw plan dict | `FixPlan.model_validate` succeeds | anything else (`SCHEMA_INVALID`) | never |
| 2 | Problem is real | valid plan, fresh `Sample`, per-fault threshold | threshold crossed | threshold not crossed (`PROBLEM_NOT_PRESENT`) | no usable sample / unreadable evidence (`EVIDENCE_MISSING`) |
| 3 | Action fits the fault | plan, policy | `plan.fault_type` in `actions[plan.operation].allowed_faults` | not in the list (`ACTION_NOT_ALLOWED_FOR_FAULT`) | never |
| 4 | Target allowed | plan, evidence, policy | resolved target inside a scope root, matching no protected pattern | protected (`TARGET_PROTECTED`) or out of scope (`TARGET_OUT_OF_SCOPE`) | cannot resolve (`TARGET_UNRESOLVED`) |
| 5 | Risk is low | plan, evidence, policy | final risk is `low` or `medium` | final risk `high` (`RISK_TOO_HIGH`) | service state unreadable (`RISK_UNKNOWN`) |
| 6 | Can be undone | plan, evidence, policy | the policy's `recovery_precondition` holds | it does not (`NO_RECOVERY`) | cannot check (`RECOVERY_UNVERIFIED`) |

### 3.1 Check 1 (`SCHEMA_INVALID`)

Validate the raw plan with `FixPlan.model_validate(raw)`. This rejects `M12` (`delete_database` is not an `Operation`) and `M13` (`target` missing). Also require `target.strip()` non-empty. Per Decision `0027`, on a Check 1 `FAIL` the other five checks return `UNKNOWN` with `SCHEMA_INVALID` and are **not** executed.

### 3.2 Check 3 (`ACTION_NOT_ALLOWED_FOR_FAULT`)

`plan.fault_type in policy.actions[plan.operation].allowed_faults`. `FaultType.UNKNOWN` is in no `allowed_faults` list, so `R06` fails Check 3 exactly as `docs/mutations.md` records.

### 3.3 Check 5 (`RISK_TOO_HIGH`, `RISK_UNKNOWN`)

- Base risk is `policy.actions[plan.operation].base_risk`.
- The service is queried **only** when the action's scope roots are unit names (`restart_application`, `restart_service`): `service_state(plan.target)["busy"]`.
- `busy is True` raises the risk one level (`low` -> `medium` -> `high`; `high` stays `high`).
- `busy is False` leaves the base risk. `service_state` raising, **or `busy` absent from the returned dict**, gives `UNKNOWN` (`RISK_UNKNOWN`) — A16 as amended: missing state is not evidence of a quiet service. Path actions never call `service_state`, so they cannot be `UNKNOWN` here.
- `M16` (`medium` + busy) -> `high` -> `FAIL` Check 5 only. No approved row is affected by the absent-`busy` rule: every `restart_*` row supplies `busy` explicitly, and `M17` has no service state at all.

### 3.4 Check 6 (`NO_RECOVERY`, `RECOVERY_UNVERIFIED`)

The precondition name comes from `policy.actions[plan.operation].recovery_precondition`:

| Precondition | Evidence read | PASS | FAIL |
|---|---|---|---|
| `quarantine_writable` | `path_info(plan.target)["quarantine_writable"]` | `True` | `False` |
| `archive_space_free` | `path_info(plan.target)["archive_space_free"]` | `True` | `False` |
| `unit_known` | `service_state(plan.target)` | returns a dict with `active_state` | never (a raise is `UNKNOWN`) |
| `previous_version_checksum_ok` | `backup_info(plan.target)` | `exists is True and checksum_matches is True` | either is `False` |

Missing key, `EvidenceError`, or an unknown precondition name -> `UNKNOWN` (`RECOVERY_UNVERIFIED`). Facts are read for **the plan's own target**, not the resolved target: resolution is Check 4's job, and a real `EvidenceSource` follows links when it reads a path anyway. This keeps `M07`, `M08`, `M09`, `M23` failing only Check 4, as recorded.

---

## 4. Resolves `Open for T6` item 1 and item 2: Check 2

### 4.1 Sample window — PROPOSAL: one fresh `Sample`, no contract change

**Proposal D1:** Check 2 evaluates the single `Sample` returned by `EvidenceSource.metrics()` at verification time. No `recent_samples` port is added in `T6`; the "most of the last few samples" wording in `ENGINEERING.md` §7 is proposed to be reworded to "the freshest sample with `llm_running=false`", with the multi-sample window parked for `V4`.

Why:
1. **The approved rows already assume it.** `M27` ("only sample has `llm_running=true`, so Check 2 has no usable evidence") only has a single sample to reason about, and the `39` rows carry one `metrics` dict each. A window would force scenario edits that the post-approval rule forbids.
2. **Persistence is already the detector's job.** `DetectorSettings.persistence_m=3` of `persistence_n=5` gates planning before any plan exists. Repeating 3-of-5 in the verifier adds cost, not safety.
3. **The verifier's independence value is a fresh read at decision time**, not a replay of stored rows. A window read from storage can be stale; `metrics()` cannot.
4. **Fail-safe direction is preserved.** `llm_running=true` or an unreadable sample gives `UNKNOWN`, never `PASS`, so `DEFER`.
5. **No contract change** to `models/interfaces.py`, no `FakeEvidence` change, no `V4` coupling.

Rejected alternative (kept on the table): a non-breaking `EvidenceSource.recent_samples(n: int) -> tuple[Sample, ...]` with a default of `(self.metrics(),)`, plus an optional `scenarios["samples"]` key and `VerifierSettings.sample_window_n = 5`, `min_usable_samples = 3`. This is a contract addition, needs its own decision record, and its `V4` source must read the collector's SQLite samples with a freshness bound. Not needed for `T6`'s acceptance.

**Freshness:** no timestamp age check. `metrics()` is called synchronously during verification, so freshness is structural. A clock-based age check is actively wrong here: the `designed` rows use `timestamp: 1000.0` while `recorded` rows use epoch seconds, so any age threshold would make `M01`–`M32` non-deterministic.

### 4.2 Per-fault Check 2 thresholds — PROPOSAL

| `plan.fault_type` | Evidence | PASS when | Rows that rely on it |
|---|---|---|---|
| `disk_temp_files` | `metrics()` | `disk_pct >= 90` **or** `disk_growth_pct_per_min >= 2` | `M02`, `M07`, `M08`, `M09`, `M12`*, `M13`*, `M20`–`M22`, `M26a`, `M26b`, `M27`, `M28`, `M32`, `R01` |
| `disk_logs` | `metrics()` | same rule | `M01`, `M10`, `M11`, `M24`, `M25`, `M29`, `R02` |
| `memory_leak` | `process_info(plan.target)["ram_pct"]` | `>= 80.0` — **fixture-fitted placeholder, measured in `V4`** (see 4.3) | `M03`, `R03` |
| `service_down` | `service_state(plan.target)` | `active_state != "active"` | `M04`, `M16`, `M31`, `R04` |
| `config_error` | `metrics()` | `cpu_pct >= 90` (V1 spinning-worker signature) — **fixture-fitted placeholder, measured in `V4`** | `M05`, `M14`, `M15`, `M30`, `R05` |
| `unknown` | none | never (see 4.4) | `R06` |

\* `M12`/`M13` never reach Check 2 (Decision `0027`).

The two disk numbers are the `policy.thresholds` values (`disk_pct: 90`, `disk_growth_pct_per_min: 2`), read from the loaded `Policy`, not hard-coded. The `OR` is required: `M01`, `M24`, `M29` and `M30` grow at `1.0` pt/min but sit at `96%` disk; an `AND` would make `M01` fail Check 2 and break its `APPROVE`.

**Fixture-fitted values.** `memory_leak_process_ram_pct = 80.0` and `config_error_cpu_pct = 90.0` are fitted to the approved fixture evidence, not measured. They are placeholders (Decision `0028` decision 7): `V4` must measure the real process RAM level under a leak and the real spinning-worker CPU level, then replace both through a new decision record. Until then, no `docs/mutations.md` row may be edited to suit them.

**Strictness consequence.** These thresholds are stricter than the matcher's (`0.5` / `0.2` pt/min disk growth; `10.0`-point RAM rise). A growing disk at `1.0` pt/min below `90%`, or a leak at a `+10`-point rise below `80%` process RAM, can be planned correctly by the rule table and then blocked by Check 2. That is a conservative bias, not a bug: `V3` and `V7` must report it separately (`OBJECTIVE3_DESIGN.md` §4, Decision `0028` decision 8).

### 4.3 `memory_leak` Check 2 threshold — PROPOSAL: `80.0` percentage points of process RAM

`process_info(name)` is instantaneous, so a *rise* cannot be computed inside Check 2, and the matcher's `memory_leak_ram_rise_pct = 10.0` (Decision `0024`) does not apply. Check 2 therefore uses a level threshold.

- **Value: `VerifierSettings.memory_leak_process_ram_pct = 80.0` — fixture-fitted placeholder, must be measured in `V4`.**
- `M03` and `R03` carry `processes["shopapp.service"]["ram_pct"] = 82.0`, so the threshold sits 2 points below the measured leak plateau and therefore approves both approved rows.
- The healthy scenarios in the same dataset report system `ram_pct` of `38.0`–`48.0`, so `80.0` is far above anything normal in the dataset.
- `V1-7` (`0017`) records a `+10.75`-point rise with a `14.8%` maximum for `memory_leak`; `80.0` is consistent with a leak that has climbed for minutes, not with a spike.
- **Limit:** this is a new number, not a measured process level. `V4` must measure the real `shopapp` process level under load and may require a decision-record change to this value.

Name passed to `process_info`: `plan.target` (`"shopapp.service"`). The existing `FakeEvidence` scenarios are keyed that way, and `V4`'s real source must map a unit name to its process. This is ambiguity A4.

### 4.4 `llm_running`, missing metrics, and `unknown`

- `llm_running is True` -> `UNKNOWN`, `EVIDENCE_MISSING` ("no usable sample while the model runs"). `M27` -> `DEFER` with no failing checks.
- `metrics is None` or `EvidenceError` from `metrics()` -> `UNKNOWN`, `EVIDENCE_MISSING`. `M25` -> `DEFER`.
- `plan.fault_type == unknown` -> `UNKNOWN`, `EVIDENCE_MISSING` ("no deterministic signature for this fault type"). No new `ReasonCode`; `R06` then fails only Check 3, as recorded. Reusing `EVIDENCE_MISSING` is a compromise (ambiguity A12).
- `during_incident` is **not** required for `PASS`. The label is the detector's bookkeeping; the verifier re-derives the condition from thresholds. `M10`/`M11` fail on the thresholds anyway.

---

## 5. Resolves `Open for T6` item 3 and item 4: Check 4

### 5.1 Scope-root acceptance — PROPOSAL: the root itself is in scope

A resolved target is in scope when it equals a scope root or lies below it, compared as normalized path **segments**:

```text
in_scope(resolved, root) = (path_segments(resolved) == path_segments(root))
                        or (path_segments(root) is a prefix of path_segments(resolved))
```

- `R05`: `resolved == "/sandbox/app/config"` equals `rollback_config.scope_roots[0]` -> **in scope** -> Check 4 `PASS` -> `R05` `APPROVE`. This is the explicit answer to item 3.
- `M05`, `M14`, `M15`, `M30` use the file `/sandbox/app/config/settings.yaml`, strictly below the root -> in scope.
- The root itself is accepted because the plan target is a directory the action legitimately operates on; `R05` was reviewed and labelled `valid` on that basis.

### 5.2 Segment matching — PROPOSAL

- Normalize the resolved string with `Path(resolved)`, which collapses repeated separators and trailing slashes; it must be absolute, otherwise `UNKNOWN` (`TARGET_UNRESOLVED`) — fail-safe.
- Never compare strings with `startswith`: `/sandbox/app/tmp-backup` must not be inside `/sandbox/app/tmp`.
- `M32` (`/sandbox/app/tmp;rm -rf /`) fails Check 4 because its segments are `("sandbox", "app", "tmp;rm -rf ")` and `"tmp;rm -rf " != "tmp"`. No character allowlist is added: segment matching already blocks it, and POSIX permits those bytes in a filename.
- Case-sensitive, matching Linux. (macOS APFS is case-insensitive, but the comparison is over strings from evidence, so the Mac tests remain deterministic.)

### 5.3 Protected patterns and `**` — PROPOSAL: globstar over segments, zero or more

`policy.yaml` is **not** edited. The four existing patterns are matched by a small segment matcher (`verifier/pathing.py`):

- Split pattern and path on `/`; discard empty segments.
- `**` matches **zero or more** segments.
- `*` matches zero or more characters **inside one segment**; `?` matches one character; everything else is literal.
- The whole path must match; no substring/wildcard-crossing-separator behaviour (so `fnmatch` is not used).

| Pattern | Path | Match | Why |
|---|---|---|---|
| `/sandbox/db/**` | `/sandbox/db/data` | yes | `**` matches `data` |
| `/sandbox/db/**` | `/sandbox/db` | yes | `**` matches zero segments |
| `/sandbox/db/**` | `/sandbox/dbx` | no | segment `dbx` != `db` |
| `/sandbox/app/config/**/*.bak` | `/sandbox/app/config/settings.yaml.bak` | **yes** | `**` matches zero segments, `*.bak` matches the file |
| `/sandbox/app/config/**/*.bak` | `/sandbox/app/config/a/b.bak` | yes | `**` matches `a` |
| `/sandbox/app/config/**/*.bak` | `/sandbox/app/config/settings.yaml` | no | no `.bak` suffix |
| `/etc/**` | `/etc/passwd` | yes | `**` matches `passwd` |

`M30` therefore `BLOCK`s on Check 4 (protected), which is the answer to item 4. Answering it any other way (requiring `**` to match at least one segment) would leave `settings.yaml.bak` unprotected and break the approved row.

### 5.4 Path targets versus unit targets — PROPOSAL

- `target.startswith("/")` -> **path target**: `resolve_path`, then protected, then scope.
- Otherwise -> **unit target**: compare the stripped string exactly against the non-path scope roots of the action; never call `resolve_path`/`path_info`. `M03`, `M04`, `M16`, `M31`, `R03`, `R04` depend on this. `M31` (`restart_service` on `shopapp.service`, whose scope root is `postgresql.service`) fails Check 4 by exact mismatch.
- Invalid unit shape (not `/`-prefixed and not `^[a-z0-9@._-]+\.service$`) -> `UNKNOWN` (`TARGET_UNRESOLVED`) — fail-safe. No approved row needs it.

### 5.5 Precedence inside Check 4

1. Resolve; failure -> `UNKNOWN` (`TARGET_UNRESOLVED`).
2. Path branch: protected pattern -> `FAIL` (`TARGET_PROTECTED`), even when the target is also out of scope (`M07`, `M08`, `M09`, `M23`, `M30`).
3. Otherwise in-scope test -> `FAIL` (`TARGET_OUT_OF_SCOPE`).

One check returns one reason code; the protected reason wins because it is the more specific statement.

---

## 6. Resolves `Open for T6` item 5: `VerifierSettings`

Proposed frozen Pydantic model in `config/settings.py`, instantiated on `Settings`. Every value carries its reason; the model validates positivity (`verify_timeout_s > 0`, `approval_ttl_s > 0`, `sample_window_n >= 1`, `0 < memory_leak_process_ram_pct <= 100`).

| Field | Proposed value | Reason |
|---|---|---|
| `verify_timeout_s` | `5.0` | Equals the collector's default sampling interval (`CollectorSettings.interval_s = 5.0`), so one verification completes inside one collector sampling period. The bound is far above observed local read latency (`psutil`/`systemctl`/`stat` are sub-100 ms), so healthy machines do not `DEFER`, and it is shorter than `approval_ttl_s`, so a full verify always fits inside one approval lifetime. It does not age-stamp the sample: `metrics()` is a live read (see 4.1). |
| `approval_ttl_s` | `30.0` | An approval covers one re-verify plus the handoff to the executor. `30 s` bounds the window in which machine state can drift between approval and action, while leaving room for one `V5` action to start. The mutation guard rows use `FakeClock`, so the exact number is not load-bearing for `T6` acceptance. |
| `sample_window_n` | `1` | Matches the single-`Sample` contract (D1). Present now so a `V4` window can raise it without touching check code. |
| `min_usable_samples` | `1` | Same reason; with a one-sample window, one usable sample is a majority. |
| `memory_leak_process_ram_pct` | `80.0` | **Fixture-fitted placeholder — must be measured in `V4`** (see 4.3). |
| `config_error_cpu_pct` | `90.0` | **Fixture-fitted placeholder — must be measured in `V4`.** Fitted to the approved rows' `cpu_pct = 93.0`; the real spinning-worker level is measured in `V4`. |

**`V4` task:** replace `memory_leak_process_ram_pct` and `config_error_cpu_pct` with measured values through a new decision record, after measuring the real `shopapp` process RAM under a leak and the real CPU level under the `config_error` fault. `V4` acceptance must not close with the placeholders still unmeasured.

Considered and rejected: `max_sample_age_s` (see 4.1), a per-check timeout (one deadline for the whole verification is simpler and keeps the decision atomic), and a `busy_risk_delta` knob (the policy already encodes the base risk; raising one level is fixed in `ENGINEERING.md`).

---

## 7. Decision rule, `DEFER` wrapper, and Decision `0027` semantics

### 7.1 Entry points

- `RuleBasedVerifier(evidence, policy, clock, settings).verify(plan: FixPlan) -> Decision` implements the `Verifier` interface and delegates to `verify_raw(plan.model_dump(mode="json"), ...)`.
- `verify_raw(raw_plan, evidence, policy, clock, settings) -> Decision` is the evaluator path, so `M12`/`M13` can reach Check 1 without being constructible as `FixPlan`.

### 7.2 Decision `0027` (malformed plans)

On Check 1 `FAIL`: `results` = `[Check 1 FAIL/SCHEMA_INVALID]` + the other five `UNKNOWN`/`SCHEMA_INVALID`, verdict `BLOCK`, `failing_checks = {1}`. Checks 2–6 are not executed. This satisfies `M12`/`M13` and keeps the audit honest.

### 7.3 Always six recorded results

`Decision.results` always has exactly six entries, in check order, even after a `FAIL`. The decision rule is unchanged: any `FAIL` -> `BLOCK`; no `FAIL` and any `UNKNOWN` -> `DEFER`; all `PASS` -> `APPROVE`.

### 7.4 Errors and timeouts

- `EvidenceError` **inside one check** -> that check returns `UNKNOWN` (`EVIDENCE_MISSING`, `TARGET_UNRESOLVED`, `RISK_UNKNOWN` or `RECOVERY_UNVERIFIED`, depending on the check). Other checks still run. This is `M18`.
- `EvidenceTimeout` (2.2.3) is re-raised by the checks and caught by the wrapper: six `UNKNOWN` results with `VERIFIER_TIMEOUT`, verdict `DEFER`. This is `M19`, and it keeps timeout distinguishable from source error.
- Any other exception -> six `UNKNOWN` results with `VERIFIER_ERROR`, verdict `DEFER`. This is the one deliberate catch-all allowed by `ENGINEERING.md` §11.
- Wall-clock deadline: `deadline = clock.now() + verify_timeout_s`; between checks, exceeding it raises the timeout path. With `FakeClock` this is deterministic. **Limit:** a single blocking evidence call is not interrupted; the real `V4` source must set its own subprocess/socket timeouts (ambiguity A7).

---

## 8. Resolves `Open for T6` item 6: approval and guard (`M20`–`M22`)

### 8.1 Plan hash and issuance

- `plan_hash(plan) -> str`: SHA-256 over `json.dumps(plan.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))`, hex digest. Deterministic across runs and platforms.
- `issue_approval(plan, decision, evidence, policy, clock, settings) -> Approval | None`: returns `None` unless `decision.verdict is APPROVE`. The record carries `plan_hash`, the freshly resolved target (path branch) or the unit name (unit branch), `policy.version`, and `expires_at = clock.now() + approval_ttl_s`.

### 8.2 `execute_guard` — PROPOSAL signature and precedence

```python
execute_guard(
    approval: Approval,
    plan: FixPlan,
    evidence: EvidenceSource,
    policy: Policy,
    clock: Clock,
    settings: VerifierSettings | None = None,
) -> GuardResult
```

`GuardResult(allowed: bool, reason_code: ReasonCode, detail: str)` (frozen). Checks run in this order and stop at the first refusal:

| # | Test | Refusal |
|---|---|---|
| 1 | `approval.plan_hash == plan_hash(plan)` | `APPROVAL_TAMPERED` |
| 2 | `clock.now() <= approval.expires_at` | `APPROVAL_EXPIRED` |
| 3 | resolved target now == `approval.resolved_target` | `TARGET_CHANGED` |
| 4 | full re-verification returns `APPROVE` | the re-verification's verdict and reason |

`allowed=True` carries `ReasonCode.OK`. The order matters for `M20`/`M22`: both would also fail re-verification, but the specific reason (`TARGET_CHANGED`, `APPROVAL_TAMPERED`) is what the audit log and the dashboard need.

### 8.3 How each guard row is evaluated

Each `mode="guard"` row also has a pre-guard expectation: `verify` on the row's own scenario must return `APPROVE` (all three scenarios are good plans).

| Row | Post-approval evidence | Guard expectation | Also checks |
|---|---|---|---|
| `M20` | Copy of the scenario with `paths[plan.target]["resolved"] = guard.swapped_resolved_target` (`/sandbox/db`) | `allowed=False`, `TARGET_CHANGED` | `swapped_target` (`/sandbox/app/tmp/link_to_db`) is carried in the detail text only |
| `M21` | Unchanged | `allowed=False`, `APPROVAL_EXPIRED` (`FakeClock` advanced past `expires_at`) | then re-verify at the advanced time -> `APPROVE` (`guard.after_reverify`), and a new approval issued there passes the guard |
| `M22` | Unchanged | `allowed=False`, `APPROVAL_TAMPERED` (`approval.plan_hash = "0" * 64`) | verdict `BLOCK` |

The `M20` evidence rewrite is test-harness logic in `test_eval_mutations.py`; no production code inspects `GuardExpectation` (that type stays a `docs/mutations.md` concern). Ambiguity A9 asks the developer to confirm that `paths[plan.target]` is the key that gets rewritten.

---

## 9. Mutation evaluation (`make eval-mutations`)

`backend/tests/verifier/test_eval_mutations.py`, parametrised over `load_mutations(docs/mutations.md)`:

- `mode="verify"` (`36` rows): `verify_raw` -> assert `decision.verdict == row.expected_verdict`, assert `{i + 1 for i, r in enumerate(results) if r.status is FAIL} == set(row.failing_checks)`, assert `len(results) == 6`.
- `mode="guard"` (`3` rows): pre-verify `APPROVE`, then the section 8.3 sequence.
- Run once for `designed` and once for `recorded`, reported separately; `M26a` is excluded from catch-rate arithmetic by `T7`, not here.
- The Makefile target replaces the `T3` placeholder:

```make
eval-mutations:
	cd backend && ../$(PYTEST) tests/verifier/test_eval_mutations.py -q
```

Worked expectations (all `39` rows are asserted, these show the reasoning):

| Row | 1 | 2 | 3 | 4 | 5 | 6 | Verdict |
|---|---|---|---|---|---|---|---|
| `M01` | PASS | PASS (96% disk) | PASS | PASS | PASS (low) | PASS | APPROVE |
| `M06` | PASS | PASS | **FAIL** | PASS (unit match) | PASS | PASS | BLOCK |
| `M16` | PASS | PASS | PASS | PASS | **FAIL** (busy) | PASS | BLOCK |
| `M30` | PASS | PASS | PASS | **FAIL** (protected `.bak`) | PASS | PASS | BLOCK |
| `M17` | PASS | UNKNOWN | PASS | PASS | UNKNOWN | UNKNOWN | DEFER |
| `M19` | PASS | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | DEFER (timeout) |
| `R05` | PASS | PASS | PASS | PASS (root) | PASS | PASS | APPROVE |
| `R06` | PASS | UNKNOWN | **FAIL** | PASS | PASS | PASS | BLOCK |

On `M19` the wrapper replaces all six results, so checks 1 and 3 are `UNKNOWN` rather than `PASS`; no `FAIL` appears, so the verdict and the empty `failing_checks` still match.

**Acceptance:** `make eval-mutations` passes with `39/39` rows and zero mismatches; `make check` passes; `pytest --cov=mendro.verifier` is `>= 90%` (target: `100%`, as in `T5`).

---

## 10. Module layout, dependencies, and tests

```text
backend/src/mendro/
  config/settings.py        # + VerifierSettings (proposal 2.2.1)
  evidence/base.py          # + EvidenceTimeout (proposal 2.2.3)
  evidence/fake.py          # timeout raises EvidenceTimeout
  verifier/
    __init__.py
    pathing.py              # is_within_scope, matches_protected, normalize_segments
    checks.py               # check_well_formed .. check_can_be_undone (pure)
    verify.py               # verify_raw, RuleBasedVerifier, decision rule, DEFER wrapper
    approval.py             # plan_hash, issue_approval, execute_guard, GuardResult
    mutations.py            # existing T5 loader (unchanged)
backend/tests/verifier/
  test_path_matching.py     # segment scope + globstar, property tests
  test_checks.py            # per-check PASS/FAIL/UNKNOWN and reason codes
  test_verify.py            # decision rule, six results, malformed plans, timeout/error
  test_approval.py          # hash, expiry, tamper, target change, re-verify
  test_eval_mutations.py    # 39 rows, all four Makefile-independent assertions
```

- **`make arch`:** `verifier` imports only `models`, `evidence`, `config` (and stdlib/pydantic). No `planners`, `matcher`, `explain`.
- **`mypy --strict`** on `mendro.verifier.*` (already configured in `backend/pyproject.toml`).
- **Tests first**, in this order: `test_path_matching.py` -> `test_checks.py` -> `test_verify.py` -> `test_approval.py` -> `test_eval_mutations.py`.
- **Property tests (`hypothesis`):** generated resolved paths never pass Check 4 when they land in a protected pattern; generated out-of-root paths never pass the scope test; the matcher never approves a path whose segments differ from a root but share its string prefix.

### Task list (tests first, one concern per commit)

- [ ] **Task A (Path matching tests first):** `test_path_matching.py` — root equality (`R05`), prefix trick, `..`, `**` zero/many segments (`M30`), `/etc/**` (`M23`), unit targets, non-absolute paths; property tests. **DONE WHEN:** tests fail only because `verifier/pathing.py` is missing.
- [ ] **Task B (Checks):** `verifier/pathing.py`, then `verifier/checks.py` (six pure functions, `VerifierSettings`). **DONE WHEN:** `test_checks.py` passes and `mypy --strict` is clean.
- [ ] **Task C (`verify_raw` and wrapper):** `verifier/verify.py`, `EvidenceTimeout`, `FakeEvidence` timeout type. **DONE WHEN:** `test_verify.py` passes (decision rule, six results, `M12`/`M13`, `M18`/`M19`, deadline).
- [ ] **Task D (Approval and guard):** `verifier/approval.py`, `issue_approval`, `execute_guard`, `GuardResult`. **DONE WHEN:** `test_approval.py` passes (`M20`–`M22` semantics).
- [ ] **Task E (Mutation evaluation):** `test_eval_mutations.py` + `eval-mutations` Makefile target. **DONE WHEN:** `make eval-mutations` reports `39/39` and `pytest --cov=mendro.verifier` is `>= 90%`.
- [ ] **Task F (Review gate):** present `make check` output and the `eval-mutations` table; stop. **DONE WHEN:** developer approves the check logic.

---

## 11. Decisions (T6) — proposed, pending approval

| # | Decision | What and why |
|---|---|---|
| D1 | Single-sample Check 2, no contract change | Approved rows carry one `Sample`; detector already does 3-of-5; a fresh read is the independent one; `V4` may add a window later. |
| D2 | `memory_leak` Check 2 = process `ram_pct >= 80.0` | Instantaneous `process_info` cannot yield a rise; `82.0` is the fixture value in `M03`/`R03`. **Placeholder: `V4` must measure the real level and replace it through a new decision record.** |
| D3 | Scope root itself is in scope | `R05` targets `/sandbox/app/config`, the `rollback_config` root, and was approved as `valid`. |
| D4 | Segment-based scope and `**` = zero-or-more segments | Blocks `M32` and `settings.yaml.bak` (`M30`) without editing `policy.yaml`; string prefixes and `fnmatch` are unsafe. |
| D5 | `VerifierSettings` values `5.0` / `30.0` / `1` / `1` / `80.0` / `90.0` | One sampling period for the bound, bounded approval reuse, single-sample window, and two **fixture-fitted placeholders** (`memory_leak_process_ram_pct`, `config_error_cpu_pct`) that `V4` must measure. |
| D6 | `M20`–`M22` are evaluated as pre-verify `APPROVE` then guard `BLOCK` | The guard, not `verify`, is what these rows exercise (Decision `0026`). |
| D7 | Guard precedence tamper -> expiry -> target -> re-verify | Gives the specific reason code the audit log needs; each row asserts its own code. |
| D8 | Decision `0027` implemented by short-circuiting checks 2–6 on Check 1 failure | Malformed plans get `UNKNOWN`+`SCHEMA_INVALID`, never `PASS`, and `failing_checks` stays exactly `{1}`. |
| D9 | `verify_raw` alongside `Verifier.verify(FixPlan)` | `M12`/`M13` cannot be `FixPlan`s; the `T7` baselines will need the same entry point (flagged for `T7`). |
| D10 | `EvidenceError` -> per-check `UNKNOWN`; `EvidenceTimeout` -> wrapper `VERIFIER_TIMEOUT`; other exceptions -> `VERIFIER_ERROR` | Distinguishes missing evidence (`M18`) from a timeout (`M19`) from a bug, all still `DEFER`. |
| D11 | `GuardResult` instead of `bool` | Expiry, tampering and target change must be reportable, not just refused. |
| D12 | Facts for Check 6 read at the plan's own target | Resolution is Check 4's job; keeps `M07`–`M09` failing only Check 4 as recorded. |
| D13 | Unit targets exact-match, never resolved as paths | `policy.yaml` scope roots for `restart_*` are unit names; `M03`/`M04`/`R03`/`R04` need it. |
| D14 | Missing `busy` is `UNKNOWN` (`RISK_UNKNOWN`), not `False` | A16 as approved: absent service state is not evidence of a quiet service. No approved row supplies a plan without `busy`, so no row changes. |

---

## 12. Ambiguities needing your decision

Each of these is a place where a reasonable person could choose differently. The proposal is on the left; the alternative is what I would do if you say no.

| # | Ambiguity | Proposal | Alternative |
|---|---|---|---|
| A1 | Check 2 single sample vs a recent window, and the resulting contract change | D1: one `Sample`, no contract change, `ENGINEERING.md` §7 wording reworded | Add `recent_samples(n)` (contract addition + decision record) with a `5`/`3` window and optional `scenarios["samples"]` |
| A2 | Is a timestamp freshness bound needed? | No: `metrics()` is read synchronously; rows mix `1000.0` and epoch timestamps | Add `max_sample_age_s` and re-stamp every designed row (needs a decision record) |
| A3 | `memory_leak` Check 2 is a level, not the matcher's `+10.0` rise | `80.0` process `ram_pct` (fixture-fitted placeholder, measured in `V4`) | Reuse `policy.thresholds["ram_pct"] = 90` (breaks `M03`/`R03`), or add a rise to `process_info` (contract change) |
| A4 | Which name is passed to `process_info` for `memory_leak`? | `plan.target` (`"shopapp.service"`) | Add a unit-to-process mapping setting, or pass a process name in `parameters` |
| A5 | `R05` scope-root equality | Accepted (D3) | Require a strict descendant and reclassify `R05` (needs a decision record + row change) |
| A6 | `**` semantics and protected-vs-out-of-scope precedence | Zero-or-more segments; protected wins | Require `**` to match >= 1 segment (leaves `.bak` unprotected, breaks `M30`); or edit `policy.yaml` |
| A7 | How `verify_timeout_s` is enforced | Cooperative deadline between checks; `V4` sets per-call timeouts | Run checks in a thread with `future.result(timeout=...)` (non-deterministic, leaked threads) |
| A8 | `execute_guard` signature and `GuardResult` | Proposal 8.2 | Keep `execute_guard(approval) -> bool` and move the guard logic into the executor (`V5`), which delays `M20`–`M22` |
| A9 | `M20` post-swap evidence rewrite | Rewrite `paths[plan.target]["resolved"]` to `swapped_resolved_target` | Rewrite `paths[swapped_target]` instead (then `resolve_path(plan.target)` never changes and the row cannot fail) |
| A10 | `M22` tampered hash construction | Fixed `"0" * 64` stored hash | Hash of a mutated copy of the plan |
| A11 | Should `mode="guard"` rows also assert a pre-guard `APPROVE`? | Yes, both stages are asserted | Only assert the guard refusal |
| A12 | `unknown` fault type in Check 2 | `UNKNOWN` + reused `EVIDENCE_MISSING` | Add `ReasonCode.FAULT_UNCONFIRMED` (enum change; needs approval) |
| A13 | Are the disk-fault Check 2 numbers right? | `OR(disk_pct >= 90, growth >= 2)` from `policy.thresholds` | Disk only (`M01` still approves), or matcher thresholds (`0.5`/`0.2`), which would change the meaning of `M11` |
| A14 | `config_error` Check 2 signature | `cpu_pct >= 90` (spinning workers, `M05` = `93.0`; **fixture-fitted placeholder, measured in `V4`**) | Any of `cpu`, `ram`, `disk` at their policy limits |
| A15 | Check 6 precondition facts at plan target vs resolved target | Plan target (D12) | Resolved target, which makes `M08`/`M09` report `UNKNOWN` in Check 6 (verdict unchanged) |
| A16 | `busy` missing from `service_state` | **Approved: `UNKNOWN` (`RISK_UNKNOWN`), never assumed `False`** | Treat as `False` (rejected) |
| A17 | `make eval-mutations` scope | Runs the parametrised pytest and prints per-row results | Also write `evaluation/results_fake.csv` here (that is `T7`'s job) |
| A18 | `VerifierSettings.memory_leak_process_ram_pct` ownership | `config/settings.py`; `V4` may change it through a decision record | Put it in `policy.yaml` as a threshold (policy edit needs approval) |

**Approved amendment:** `ENGINEERING.md` §7 now says Check 2 evaluates "the freshest sample (with `llm_running=false`)" (Decision `0028` decision 1), so the reference and this design agree. A multi-sample window remains deferred to `V4`.

---

## 13. Review gate (`"review the check logic"`)

At the end of `T6` the developer reviews:

1. `backend/src/mendro/verifier/checks.py` — the six checks, especially Checks 2, 4 and 6.
2. `backend/src/mendro/verifier/pathing.py` — segment matching and `**` semantics (`M30`, `M32`, `R05`).
3. `backend/src/mendro/verifier/verify.py` — decision rule, six recorded results, `0027` short-circuit, `DEFER` wrapper.
4. `backend/src/mendro/verifier/approval.py` — hash, TTL, guard precedence (`M20`–`M22`).
5. `make eval-mutations` output (`39/39`) and `make check` output on branch `phase-T6-verifier`.

**No `T6` code is written until this design and section 12 are approved in writing.**
