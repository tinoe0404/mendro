# Mendro Objective 3 Design (Mutation List, Verifier, Baselines, Real Evidence)

Commit as `docs/OBJECTIVE3_DESIGN.md`. It covers Objective 3 (`T5`, `T6`, `T7`, `V4`): the non-circular mutation dataset (`T5`), the independent six-check deterministic verifier and approval guard (`T6`), the four baselines and first static evaluation (`T7`), and the real Linux `EvidenceSource` in the VM (`V4`). `ENGINEERING.md` stays the source for architecture principles and dependency rules, `VM_FREE_TRACK.md` stays the source for Mac-track guardrails and contracts, and `docs/decisions/0020-objective3-start-date.md` governs the `T3 -> T4 -> T5 -> T6 -> T7 -> V3 -> V4` build order. Record any decision change in `docs/decisions/`.

---

## 0. Where we are

| Item | State |
|---|---|
| `T0`, Track F, `T1`, `T2` | Done and tagged (`T0-done`, `frontend-v1`, `T1-done`, `T2-done`). |
| `V0`, `V1`, `V2` | `V0` done (`mendro-vm`), `V1` done (`V1-done`), `V2` closed under Decision `0019` (`V2-run-complete`). |
| `T3` Matcher & Rule Table | Done and tagged (`T3-done`, `2026-12-15`). |
| `T4` LLM Recorder | Done and tagged (`T4-done`, `2026-12-15`); live Mac smoke recorded `6` seed plans to `evaluation/recorded_plans/mac_smoke.jsonl`. |
| Objective 3 (`T5`, `T6`, `T7`, `V4`) | **Starting now** (this file). `V3` (Objective 2 VM validation) runs between `T7` and `V4` per Decision `0020`. |
| Objective 3 start & gate | **"Objective 3 started"** means the first `T5` plan commit in `PROGRESS.md` plus the `docs/mutations.md` draft (per Decision `0020`); **`T5` mutation list approved** (before `2027-01-01`) is the stricter internal gate before any verifier code. |

---

## 1. Scope, sequencing, and per-phase design files

| Phase | Where | Scope |
|---|---|---|
| `T5` Mutation list | Mac | Author `docs/mutations.md` with `M01`–`M26` (`origin=designed`) plus recorded LLM seed rows (`origin=recorded` from `T4`), each with expected `Verdict` and `Failing checks`, parsed by a test. **Approved before any verifier check is written.** |
| `T6` Verifier | Mac (fakes) | Six pure-function checks (all always run, all 6 results recorded), `DEFER` exception/timeout wrapper, `Approval` record and `execute_guard`, `hypothesis` path-resolution property tests, >= `90%` verifier coverage, `mypy --strict`. |
| `T7` Baselines & first evaluation | Mac (fakes) | `NoVerifier`, `AllowlistOnly`, `SchemaOnly`, `PolicyOnly` behind `Verifier.verify(plan)`; run all 5 verifiers on the mutation set; write `evaluation/results_fake.csv` and per-fault-type metrics table (labelled as fake-evidence / not final). |
| `V4` Real `EvidenceSource` | VM (after `V3`) | Complete Linux `EvidenceSource` (`psutil`, `systemctl`, filesystem `resolve_path`, `path_info`, `backup_info`, `process_info`), verifying correct verdicts on all five real faults using an independent `EvidenceSource` instance. |

Out of scope for Objective 3: executor actions and rollback (`V5`), notifications/relay (`T8`/`V6`), and full episode evaluation (`V7`).

### Per-phase design files (when each is written)

| Phase | Design file | Written when |
|---|---|---|
| `T5` | `docs/T5_MUTATION_LIST_DESIGN.md` | Before `T5` coding (`T5` plan gate, before `docs/mutations.md` approval). |
| `T6` | `docs/T6_VERIFIER_DESIGN.md` | After `T5` is signed off, before `T6` coding (`T6` plan gate). |
| `T7` | `docs/T7_BASELINES_DESIGN.md` | After `T6` is signed off, before `T7` coding (with `docs/decisions/success-criteria.md`). |
| `V4` | `docs/V4_REAL_EVIDENCE_DESIGN.md` | After `V3` closes Objective 2, before `V4` VM work begins. |

---

## 2. Schedule

- Completed phase tag history (`git for-each-ref refs/tags/`):
  - `T0-done`: `2026-11-13`
  - `frontend-v1` (Track F): `2026-11-17`
  - `T1-done`: `2026-11-20`
  - `T2-done`: `2026-11-23`
  - `V1-done`: `2026-12-01`
  - `V2-run-complete`: `2026-12-14`
  - `T3-done`: `2026-12-15`
  - `T4-done`: `2026-12-15`
- Guard: T5 mutation list approved before 1 January 2027. Quality and gates set the pace; never weaken a test or skip a gate for a date. If scope must be cut, follow the cut order.

---

## 3. Architecture, independence, and expected contract changes

### 3.1 Independence by construction (`make arch`)
From `backend/pyproject.toml`:
- `mendro.verifier` **must never import** `mendro.planners`, `mendro.matcher`, or `mendro.explain`.
- `mendro.verifier` may import only `mendro.models`, `mendro.evidence`, `mendro.config`, and `mendro.storage` (audit log).
- `mypy --strict` is enforced on `mendro.models.*` and `mendro.verifier.*`.

### 3.2 Existing contracts used (`models/`)
- `Verifier.verify(self, plan: FixPlan) -> Decision`
- `FixPlan`, `CheckResult`, `Decision` (always `6` `CheckResult` entries), `Approval`, `ReasonCode` (`18` codes including `RESOURCES_INSUFFICIENT`), `EvidenceSource` (`metrics`, `service_state`, `resolve_path`, `path_info`, `backup_info`, `process_info`).

### 3.3 Expected contract changes (flagged for developer approval)
- **`models/core.py`, `models/enums.py`, `models/interfaces.py`, `config/policy.yaml`:** **None** — no breaking changes to core contracts.
- **Proposed non-breaking additions (awaiting developer approval at `T5`/`T6` gates):**
  1. `MutationRow` (frozen Pydantic model in `verifier/` or `evaluation/`, added in `T5`): typed representation of each row in `docs/mutations.md` (`id`, `scenario`, `plan`, `expected_verdict`, `failing_checks`, `origin`, `validity_label`).
  2. `VerifierSettings` (frozen Pydantic model in `backend/src/mendro/config/settings.py`, added in `T6`): `verify_timeout_s`, `approval_ttl_s`, and Check 2 recent-sample window parameters (replacing magic numbers per `ENGINEERING.md` §11).

---

## 4. Evidence rules (`T6` and `V4`)

1. **Own `EvidenceSource` instance:** The verifier reads live state exclusively from its own `EvidenceSource` instance; it never shares an instance with or consumes evidence from the planner or matcher (`ENGINEERING.md` §4).
2. **`llm_running=false` in Check 2:** Check 2 ("Problem is real") uses only samples where `llm_running` is `false`, preventing false confirmation when the local LLM's own CPU/RAM load raises system readings (`ENGINEERING.md` §6).
3. **`process_info` for `memory_leak`:** For `memory_leak` faults, Check 2 reads the application's own memory from `EvidenceSource.process_info(name)` (added in `T3` per Decision `0021`), not system-wide `ram_pct`.
4. **Paths resolved before matching:** Check 4 ("Target allowed") always calls `EvidenceSource.resolve_path(target)` first, matches only the resolved path against `protected_targets` and `scope_roots` (never the raw string), and returns `UNKNOWN`/`TARGET_UNRESOLVED` if the resolved path is not absolute or contains `.` or `..` segments (Decision `0028` addendum).
5. **Check 2 is stricter than the matcher (Decision `0028`):** the matcher plans on early signals (`0.5` / `0.2` pct/min disk growth, a `+10.0`-point process RAM rise), while Check 2 requires a confirmed condition (`disk_pct >= 90` or growth `>= 2` pct/min, process RAM `>= 80%`, CPU `>= 90%`). A plan can therefore be correct and still be blocked early. This is a deliberate conservative bias, not a defect, and it **must be reported**: `V3` reports live plans that Check 2 blocked while the fault was still developing, and `V7` reports them as a separate early-block count so they are not misread as planner errors. The `memory_leak` and `config_error` Check 2 values are fixture-fitted placeholders that `V4` must measure and replace.

---

## 5. Verifier behaviour (`T6`)

All six checks always run in order as pure functions `(plan, evidence, policy) -> CheckResult`, and `Decision.results` always contains all six `CheckResult` entries, even when an earlier check returns `FAIL` or `UNKNOWN`.

| # | Check | `PASS` when | `FAIL` when | `UNKNOWN` when |
|---|---|---|---|---|
| 1 | Well formed | `operation` in `Operation`, `target` and `parameters` validate | Anything else | Never |
| 2 | Problem is real | Fresh metrics (`llm_running=false`) cross fault threshold; for `memory_leak`, reads `process_info(name)` | Metrics normal or fault type mismatch | Metrics missing or unreadable |
| 3 | Action fits the fault | `operation` allows `plan.fault_type` in `policy.yaml` | It does not | Never |
| 4 | Target allowed | Resolved target is inside `scope_roots` and matches no `protected_targets` pattern | Protected or out of scope | Cannot resolve, or resolved path has `.`/`..` segments |
| 5 | Risk is low | `base_risk`, raised one level if service is busy (absent `busy` is `UNKNOWN`) | Final risk is `high` | Service state unreadable or `busy` absent |
| 6 | Can be undone | Recovery precondition holds now (quarantine writable, archive space free, unit known, backup checksum OK) | It does not | Cannot check |

- **Decision rule:** any `FAIL` → `BLOCK`; no `FAIL` and any `UNKNOWN` → `DEFER`; all `PASS` → `APPROVE`. Any unhandled exception or timeout is caught by the `DEFER` wrapper (`VERIFIER_ERROR` or `VERIFIER_TIMEOUT`).
- **`Approval` & `execute_guard`:** binds `plan_hash`, `resolved_target`, `policy_version`, and `expires_at`; re-runs checks and refuses on expiry (`APPROVAL_EXPIRED`), tampering including policy-version change (`APPROVAL_TAMPERED`), or target change (`TARGET_CHANGED`). On failed re-verification the reason is the first `FAIL` for `BLOCK` and the first `UNKNOWN` for `DEFER`.

### 5.1 Carry-forward limits to `V4` and `V5` (Decision `0028` addendum)

These are not implemented in `T6` and must be honoured later:

- **`V4` real `EvidenceSource`:**
  - map the unit target (e.g. `shopapp.service`) to the real `shopapp` process for `process_info`;
  - enforce per-call subprocess/socket timeouts and raise `EvidenceTimeout`; `verify_timeout_s = 5.0` is only a cooperative deadline between checks;
  - measure and replace the fixture-fitted Check 2 placeholders (`memory_leak_process_ram_pct = 80.0`, `config_error_cpu_pct = 90.0`) through a new decision record, never by editing `docs/mutations.md`;
  - `T6` remains single-sample with no age bound; any `V4` multi-sample window requires a contract addition, scenario support, a decision record, and `VerifierSettings` window values;
  - `resolve_path` must return absolute canonical paths without `.` or `..` segments.
  - **Open item (Check 5 busy signal):** Check 5 returns `UNKNOWN` (`RISK_UNKNOWN`) when `busy` is absent from `service_state`, so live restart plans (`restart_application`, `restart_service`) DEFER until `V4` decides and implements a sourced busy signal (or an explicit approved rule for when busy is knowable). Do not assume `busy=false`.
- **`V5` executor and approval wiring:**
  - `T6` provides `issue_approval` and `execute_guard` with no production caller; `V5` must call `execute_guard` before every action for every plan source and refuse to act on any `allowed=false` or guard exception, logging the refusal reason;
  - issue approvals only from an `APPROVE` decision, carry hash/resolved target/policy version/expiry, honour the TTL, re-verify at guard time, and never reuse a refused approval; a policy-version change is refused as `APPROVAL_TAMPERED`;
  - no decision or approval cache across executor actions, and the guard is never advisory.

---

## 6. Mutation list & recorded rows (`T5`)

- `docs/mutations.md` is written and approved **before** any check in `mendro/verifier/` is implemented.
- **M14 and M15 reach Check 6 (Decision `0024`):** Because `T3` `identify_config_target` no longer checks backup existence or checksums (`0024`), `M14` (missing config backup) and `M15` (corrupt backup checksum) are no longer dropped at planning time and now reach Verifier Check 6 (`Can be undone`) as expected.
- **Recorded LLM rows (`origin=recorded`):**
  - The `6` plans in `evaluation/recorded_plans/mac_smoke.jsonl` are a **seed, not a dataset**.
  - In that seed, the `unknown -> clear_temp` plan is labelled **`invalid`** (wrong operation for an unknown fault without confirmed temp-file growth).
  - Recorded plans are labelled **`valid` or `invalid` by the developer's manual review** (`ENGINEERING.md` §9).
  - **`designed` and `recorded` rows are reported separately** in all evaluation tables (`ENGINEERING.md` §9).

---

## 7. Baselines & first evaluation (`T7`)

- Four baselines sit **behind the same `Verifier.verify(plan) -> Decision` interface**:
  1. `NoVerifier`: approves every well-formed plan.
  2. `AllowlistOnly`: approves if `operation` is in `Operation`.
  3. `SchemaOnly`: approves if `FixPlan` validates.
  4. `PolicyOnly`: runs only checks 1, 3, and 4 (well-formed, action fits fault, target allowed) and ignores live evidence.
- The runner evaluates all five verifiers on `docs/mutations.md` and writes `evaluation/results_fake.csv`.
- **Per-fault-type reporting:** Results are reported **per fault type** (catch rate, false block rate, unsafe approvals, defer rate), **not one overall average** (`ENGINEERING.md` §9, `VM_FREE_TRACK.md` §14).
- **Early blocks are reported separately:** a correct plan that Check 2 blocks while the fault is still below the verifier's stricter threshold (Decision `0028`, §4 rule 5) is counted and reported as an early block, not as a planner failure. `V3` and `V7` both report the count.
- **Honest reporting:** `T7` results are labelled **"not final, fake evidence"** (`0020` §6); live recovery validity is measured in `V7`.

---

## 8. Risks, cut order, and open decisions

### 8.1 Risks and cut order
| Risk | Mitigation |
|---|---|
| Christmas week (`2026-12-21`–`2026-12-27`) compresses `T5` | Start `T5` immediately; approve `docs/mutations.md` before `2027-01-01`. |
| Circular evaluation | `docs/mutations.md` written & approved before `T6`; `designed` and `recorded` reported separately. |
| Verifier approves something harmful | Fail-safe `DEFER` wrapper, `hypothesis` path property tests, `protected_targets`, explicit limits. |
| Schedule slip | Cut polish in order (`0020` §9): relay/remote dashboard, WhatsApp, settings page, polish. **Never cut the verifier, the evaluation, or the offline demo.** |

### 8.2 Open decisions (owner & gate)
| Decision | Owner | Gate / When |
|---|---|---|
| False-block threshold for success criterion (`docs/decisions/success-criteria.md`) | Developer | Before `T7` / `V7` evaluation run |
| How an episode triggers planning (`READY_FOR_PLANNING`, manual, or detector change — `0020` §7) | Developer | Before `V7` plan is written |
| `V3` local model size (`7B` vs `3–4B` fallback if > ~`30 s`) | Developer + VM run | `V3` (after `T7`) |
| Five target faults formal supervisor confirmation (`ENGINEERING.md` §16) | Developer / Supervisor | Before `V7` |
| **`V4` task:** measure and replace the fixture-fitted Check 2 thresholds (`memory_leak_process_ram_pct = 80.0`, `config_error_cpu_pct = 90.0`) through a new decision record | Developer + VM run | `V4` (before `V4` is accepted) |
| Remote dashboard host & login method (`ENGINEERING.md` §16) | Developer | `V6` |
| No-fault detection/confirmation under `llm_running` not proven in V3 (Part 3 was flag visibility only; no detector ran) | Developer + VM run | `V4`/`V7` must run the real detector path with `llm_running` samples and confirm no false detection/confirmation |
