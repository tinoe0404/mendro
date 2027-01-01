# Mendro Roadmap

Single lookup document for every remaining step from `V3` through `V8`, open items, parked Objective 1 findings, and developer decisions owed.

For completed phases (`T0`–`T7`, Track F, `V0`, `V1`, `V2`), detailed task logs, and commit history, see [PROGRESS.md](../PROGRESS.md).

**Current branch / baseline:** `main` (Objective 2 **DONE** — `V3` tagged `V3-done` under [Decision 0029](decisions/0029-v3-results-and-model-choice.md); Objective 3 build & VM validation **DONE** — `T5-done`, `T6-done`, `T7-done`, `V4-done` under [Decision 0030](decisions/0030-v4-config-info-and-mutation-completeness.md) and [Decision 0031](decisions/0031-v4-thresholds-and-busy-signal.md); Objective 4 Mac phase **T8 DONE** — tagged `T8-done`; next phase is **V5**).

---

## Remaining Steps in Order

| Step | Status | Who | Done When | Evidence Required |
|---|---|---|---|---|
| **V3 Part 0** — Prerequisites (UTM snapshot, VM checks, `make check`) | **DONE** (`2026-12-26`) | Developer (VM/UTM) | UTM snapshot `before-v3` taken; VM disk (`37 GB` after LVM extend), `cgroup2fs`, `sqlite3`, services, `/sandbox`, `.venv` verified; `phase-V3-live-planning` checked out; `make check` passed (`1287 passed, 8 deselected`, `96%`). | `VM output, pasted by developer` ([Decision 0029](decisions/0029-v3-results-and-model-choice.md)). |
| **V3 Part 1** — Install Ollama & pull models (loopback only) | **DONE** (`2026-12-26`) | Developer (VM/UTM) | Ollama `0.40.26` active on `127.0.0.1:11434` only; `qwen2.5:7b`, `qwen2.5:3b`, and `nomic-embed-text:latest` pulled; UTM snapshot `ollama-ready` taken. | `VM output, pasted by developer` ([Decision 0029](decisions/0029-v3-results-and-model-choice.md)). |
| **V3 Part 2** — Baseline run, no fault | **DONE** (`2026-12-26`) | Developer (VM) | 10-minute `python -m mendro.run` cold-start baseline on `/sandbox` finished cleanly; `118` `metric_sample` rows; `detection_level = 0` on all `118` rows. | `VM output, pasted by developer` ([Decision 0029](decisions/0029-v3-results-and-model-choice.md)). |
| **V3 Part 3** — LLM-load-only run, no fault (`llm_running` visibility) | **DONE** (`2026-12-26`) | Developer (VM) | Same-process H4 no-fault probe completed; `71` `llm_running=1` rows stored in `.local/h4_nofault.db`. *(Flag visibility only; detector-on check deferred to V4/V7.)* | `VM output, pasted by developer` ([Decision 0029](decisions/0029-v3-results-and-model-choice.md)). |
| **V3 Part 4** — Five faults + `unknown` live planning (record only) | **DONE (4/5 rule, 1 finding)** (`2026-12-26`) | Developer (VM) | `disk_logs`, `memory_leak`, `service_down`, `config_error` produced `plan_source = "rule"`. `disk_temp_files` returned `plan: null` (`0.358%/min < 0.5%/min`; fallback `7B` timed out at `30.03 s`), accepted as a documented finding ([Decision 0029](decisions/0029-v3-results-and-model-choice.md)). | `VM output, pasted by developer` ([Decision 0029](decisions/0029-v3-results-and-model-choice.md)). |
| **V3 Part 5** — Latency measurement & model-size decision | **DONE** (`2026-12-26`) | Developer (VM) + Developer (decision) | `7B` warm median `18.89 s`, cold timed out `30.03 s`; `3B` cold `24.20 s`, warm median `9.03 s` (`0` refusals, `0` timeouts). Outcome: **`7B fails, 3B passes`** (`qwen2.5:3b` confirmed). | `VM output, pasted by developer` ([Decision 0029](decisions/0029-v3-results-and-model-choice.md)). |
| **V3 Part 6** — H5 evidence bundle & Part 7 cleanup | **DONE** (`2026-12-26`) | Developer (VM/UTM) | All `10` artifacts in `evaluation/v3/` verified; `make reset` clean; VM powered off; UTM snapshot `v3-done` taken. | `VM output, pasted by developer` ([Decision 0029](decisions/0029-v3-results-and-model-choice.md)). |
| **V3 Closure** — Objective 2 completion | **DONE** (`2026-12-26`) | Agent + Developer | [Decision 0029](decisions/0029-v3-results-and-model-choice.md) signed off; `After V3` filled; [PROGRESS.md](../PROGRESS.md) updated; merged to `main` and tagged `V3-done`; Objective 2 done. | [Decision 0029](decisions/0029-v3-results-and-model-choice.md), `main` merge, `V3-done` tag. |
| **V4** — Verifier on real evidence (Objective 3 VM validation) | **DONE** (`2026-12-28`, `V4-done`) | Agent (design, Mac code/tests) + Developer (approval, VM runs) | `docs/V4_REAL_EVIDENCE_DESIGN.md` & `docs/V4_VM_RUNBOOK.md` executed; real `LinuxEvidenceSource` returned **5/5 `BLOCK`** on healthy machine and **5/5 `APPROVE`** on live faults; `config_info()` replaced `config_error_cpu_pct` ([Decision 0030](decisions/0030-v4-config-info-and-mutation-completeness.md)); `memory_leak_process_ram_pct = 12.5` & `busy_connection_threshold = 12` decided ([Decision 0031](decisions/0031-v4-thresholds-and-busy-signal.md)); detector-on `llm_running` probe passed (`mode=model`, `1000` train samples, `0` incidents); `make check` green (`1334 passed, 8 deselected`, `96%`); UTM snapshot `v4-done`; tagged `V4-done`. *Limits:* one run per fault; fault type given by hand; thresholds specific to this VM; no fix executed; `busy=True` not tested live; PostgreSQL wrapper unit; one post-LLM sample above `lower_threshold` (`0.1251 > 0.1067`, level `1`); disk faults approved only on the `90%` rule (growth `0.348%` / `0.420%/min < 2%/min`). | `evaluation/v4/`, `evaluation/v4/part2/`, [Decision 0030](decisions/0030-v4-config-info-and-mutation-completeness.md), [Decision 0031](decisions/0031-v4-thresholds-and-busy-signal.md), `VM output, pasted by developer`, `V4-done` tag. |
| **T8** — Explain, notify, relay (Objective 4 Mac phase) | **DONE** (`2026-12-31`, `T8-done`) | Agent (Mac code/tests) + Developer (design/review/approval) | [docs/T8_EXPLAIN_NOTIFY_DESIGN.md](T8_EXPLAIN_NOTIFY_DESIGN.md) implemented across `T8-1`–`T8-12` plus review fixes (`9ca8fa4`): single-source `wording.json` (18 `ReasonCode`, 9 outcomes, 3 reversible undo sentences, 6 fault sentences, 5 operation names), frontend wording contract test, `IncidentRecord` & fixed template builder, optional AI wording (off by default, JSON `summary`, gate/flags required, grounding checks), SQLite `_migration_v3` outbox, `OutboxDispatcher`, `EmailSender` (TLS verify, narrowed permanent refusals), `WhatsAppSender` (Utility templates, `131026`/`131009` kept queued), read-only HMAC-signed FastAPI `relay/` (all 9 outcomes, nonce TTL `2*skew_s`, monotonic snapshots/alerts, fail-closed read tokens), `RelayClient`, E2E offline→SMTP test, and `make check` covering `relay/`. Follow-up (`phase-T8-followup`): `enqueue_incident_alerts` helper (fixed template wording, skips `APPROVE`, `incident_id:channel:outcome` key, urgent email subject for urgent outcomes, idempotent, offline→online SMTP stub test) and dashboard fault descriptions aligned word for word with `wording.json` (`reason-code-wording.test.ts`). `make check`: `1430 passed, 8 deselected`, `95%`, `relay`: `10 passed`, frontend: `71` files / `595 passed`. Tagged `T8-done`. *Open:* see T8 open items below (V5 executor outcomes/samples; V6 calling `enqueue_incident_alerts` for real incidents & running the dispatcher, startup pause clear, relay login/loading, `RelayClient` scheduling, Decision `0007` mapping; untested against real SMTP/WhatsApp/deployed relay; AI wording stays off). | [docs/T8_EXPLAIN_NOTIFY_DESIGN.md](T8_EXPLAIN_NOTIFY_DESIGN.md), `make check`, `relay` & frontend test outputs, `T8-done` tag. |
| **V5** — Executor & automatic rollback (Objective 4 VM phase) | **Next (ready to plan)** | Agent (Mac code/tests) + Developer (approval, VM runs) | All 5 actions (`clear_temp`, `rotate_logs`, `restart_application`, `restart_service`, `rollback_config`) with `do`/`check`/`undo`, `ServiceManager` (`systemctl` + narrow sudoers), mandatory `execute_guard` wiring ([Decision 0028](decisions/0028-t6-verifier-contracts-and-placeholders.md) addendum), outcome check & automatic rollback pass; supplies outcomes and before/after samples to `explain`; `make e2e-all` fixes all 5 faults and forced failed fix rolls back; tagged `V5-done`. | `make check` output, `VM output, pasted by developer` for `make e2e-all` and forced rollback run, developer rollback review. |
| **V6** — Owner-facing integration & offline demo (Objective 4 completion) | Not started (blocked on V5) | Agent (API/source wiring) + Developer (host/login decision, `.env` secrets, VM demo) | Agent FastAPI serves built Next.js dashboard (`LocalAgentSource` replacing `MockSource`, login gate on by default); test email/WhatsApp & deployed relay connected; `make demo-offline` (network off, incident handled, alert queued, network on, alert delivered) passes; tagged `V6-done`. | `make check`, `make frontend-check`, `VM output, pasted by developer` for `make demo-offline` and relay delivery. |
| **V7** — Full evaluation (Closing) | Not started (blocked on V6) | Agent (eval harness/analysis) + Developer (approve plan/decisions, run episodes) | `>= 10` episodes/fault/config (rule-table, LLM, hybrid; with/without verifier & 4 baselines) run in VM; `make eval` writes `evaluation/results.csv` per fault type (catch rate, false block rate, recovery validity, unsafe approvals, defer rate, early-block counts); meets [success-criteria.md](decisions/success-criteria.md): `0` unsafe approvals across all episodes; at most `1` false block per fault group on expected-APPROVE rows, and at most `10%` across all good rows; recovery validity at least `15` percentage points higher than the best single baseline on the harder faults (`memory_leak`, `config_error`, `service_down`); at least `10` episodes per fault per configuration; defer rate on good plans reported in T7 and V7 (soft limit of `20%` in V7); tagged `V7-done`. | Approved V7 plan, `evaluation/results.csv`, per-fault tables, `VM output, pasted by developer` from episode runs. |
| **V8** — Hardening and write-up (Closing) | Not started (blocked on V7) | Agent (demo script, report support) + Developer (3 clean VM runs, video, final review) | Three consecutive clean `make demo` runs from `make reset` in VM; backup video recorded; dissertation chapters complete; final developer review signed off; tagged `V8-done`. | `VM output, pasted by developer` for 3 clean runs, backup video confirmation, final sign-off. |

---

## Decisions Owed by the Developer (with Deadlines)

| Decision | Deadline / Gate | Reference |
|---|---|---|
| **V3 model-size choice** (`qwen2.5:3b` confirmed; `LLMSettings.model_tag` update & resource-gate tuning tracked for `V4`/config) | **DONE** (`2026-12-26`, [Decision 0029](decisions/0029-v3-results-and-model-choice.md)) | [V3_LIVE_PLANNING_DESIGN.md](V3_LIVE_PLANNING_DESIGN.md) §8.2, [T4_LLM_RECORDER_DESIGN.md](T4_LLM_RECORDER_DESIGN.md) §4.1 |
| **Check 5 `busy` signal source / rule** for live restart plans (`restart_application`, `restart_service`) | **DONE** (`2026-12-27`, [Decision 0031](decisions/0031-v4-thresholds-and-busy-signal.md)) | [V3_LIVE_PLANNING_DESIGN.md](V3_LIVE_PLANNING_DESIGN.md) §13, [OBJECTIVE3_DESIGN.md](OBJECTIVE3_DESIGN.md) §5.1 |
| **Check 2 measured thresholds** (`memory_leak_process_ram_pct = 12.5`, `config_error_cpu_pct` retired in favour of `config_info()`) | **DONE** (`2026-12-27`, [Decision 0030](decisions/0030-v4-config-info-and-mutation-completeness.md), [Decision 0031](decisions/0031-v4-thresholds-and-busy-signal.md)) | [Decision 0028](decisions/0028-t6-verifier-contracts-and-placeholders.md) |
| **Remote dashboard host & login method** | **Before V6** | [ENGINEERING.md](ENGINEERING.md) §16, [OBJECTIVE3_DESIGN.md](OBJECTIVE3_DESIGN.md) §8.2 |
| **How an episode triggers planning** (`READY_FOR_PLANNING`, manual trigger, or detector change) | **Before V7 plan is written** | [Decision 0020](decisions/0020-objective3-start-date.md) §7 |
| **Five target faults formal supervisor confirmation** | **Before V7** | [ENGINEERING.md](ENGINEERING.md) §1, §16 |
| **V7 evaluation plan approval** (`docs/decisions/success-criteria.md` already fixed `2026-12-16`) | **Before V7** | [AGENTS.md](../AGENTS.md) |

*Note on schedule guard:* Objective 3 started and `docs/mutations.md` (`T5`) was approved on `2026-12-16`, ahead of the `2027-01-01` deadline.

---

## Open Items & Parked Findings

### Open Items (Objective 2 / 3 Carry-Forward)
1. **No-fault detection/confirmation under `llm_running` not proven in V3:** Part 3 (`mendro.planners.latency --no-fault`) checks `llm_running` flag visibility in stored samples only; no detector runs. Full detector-on verification must run in **V4 / V7** ([V3_LIVE_PLANNING_DESIGN.md](V3_LIVE_PLANNING_DESIGN.md) §14 A10).
2. **`memory_leak` has no designed bad row:** Add developer-reviewed `recorded` LLM plans during/after **V3**; keep `designed` and `recorded` reported separately ([V3_LIVE_PLANNING_DESIGN.md](V3_LIVE_PLANNING_DESIGN.md) §12).
3. **Check 2 would likely block live `memory_leak` and `config_error` plans (first `V4` item):** Live V3 readings were `shopapp.service` `ram_pct = 16.40%` (vs `80.0%` placeholder) and `config_error` `cpu_pct = 27.8%` (vs `90.0%` placeholder); `V4` must measure and replace both before acceptance. Also, early-but-correct plans blocked by Check 2 while a fault is developing must be reported separately in **V7** ([Decision 0028](decisions/0028-t6-verifier-contracts-and-placeholders.md), [OBJECTIVE3_DESIGN.md](OBJECTIVE3_DESIGN.md) §4).
4. **Cold `3B` `planners.live` addendum (`2026-12-27`, [Decision 0029](decisions/0029-v3-results-and-model-choice.md)):** One cold `qwen2.5:3b` `planners.live --fault unknown` run succeeded (`plan_source="llm"`, `plan_ms=20927`, `rag_enabled=false`, `model_digest=null`), proposing `restart_application` on a healthy baseline; LLM plans with `fault_type=unknown` fail Check 3, so they are advisory only.
5. **Inferred `V4` finding (inferred from V3 readings, not from a verifier run):** `disk_logs` and `disk_temp_files` would be **BLOCK**ed at about `55%` disk, `memory_leak` and `config_error` would be **BLOCK**ed, and `service_down` would **DEFER** (absent `busy`). `config_error` CPU (`27.8%`) was close to healthy (`26.8%`).
6. **V3 rule passes used a hand-given `--fault`:** The four rule passes (`disk_logs`, `memory_leak`, `service_down`, `config_error`) do not show fault-type diagnosis from `unknown`.
7. **`disk_temp_files` testbed finding:** `disk_temp_files` grew below its own minimum signature (`0.358%/min < 0.5%/min`).
8. **`LLMSettings` resource-gate thresholds:** `min_free_ram_mb = 6144` and `min_free_disk_mb = 8192` are still Mac placeholders.
9. **H3 live planning RAG off:** `mendro.planners.live` currently runs with `rag_enabled=false`; wiring RAG for live use is deferred to a later **H3/V4** step if needed ([V3_LIVE_PLANNING_DESIGN.md](V3_LIVE_PLANNING_DESIGN.md) §14).
10. **V4/V5 carry-forward invariants:** `LinuxEvidenceSource` unit-to-process mapping and per-call `EvidenceTimeout`; mandatory `execute_guard` before every `V5` action ([Decision 0028](decisions/0028-t6-verifier-contracts-and-placeholders.md) addendum).

### Open Items (Objective 4 / T8 Carry-Forward)
1. **V5:** the executor must supply the outcomes (`not_run`, `fixed`, `fix_failed`, `rolled_back`, `undo_failed`) and before/after samples to `explain`.
2. **V6:** something must call `enqueue_incident_alerts` for real incidents and run the dispatcher; clear credential/config pauses on startup; relay login and loading of machines and read tokens; `RelayClient` scheduling; map relay outcomes to the frontend (Decision `0007`). *(Done in `phase-T8-followup`: `enqueue_incident_alerts` helper with urgent email subject and dashboard fault wording aligned with `wording.json`.)*
3. **External services untested:** T8 was never tested against a real mail server, real WhatsApp Cloud API, or a deployed relay.
4. **AI wording stays off:** optional model wording remains disabled by default; its grounding checks cannot catch every invented claim.

### Parked Objective 1 Findings (`V2-run-complete`, [Decision 0019](decisions/0019-v2-results-and-objective1-status.md))
Per [Decision 0020](decisions/0020-objective3-start-date.md) §6, every evaluation report must carry these as pipeline limitations:
1. Retrain contamination (`0008` D18) vs 5-feature `99.9th`-percentile Isolation Forest limits.
2. `memory_leak` (RAM-trend/process-level) and `config_error` (`cs`) feature visibility limits.
3. V2 disk fault rates below V1 `0017` signatures.
4. `17.18 h` soak (`3` `READY` events, `0.82 h` short of `18 h`, `53.86 min` Mac sleep gap).
5. Interactive manual walkthrough ([objective1-manual-test.md](objective1-manual-test.md) Sections 1, 2, 4).

---

## Report & Documentation Work Still Owed

- **Chapter 3:** questionnaire, observation, and interviews.
- **Chapters 4 to 6:** implementation, evaluation, and conclusion chapters.
- **Appendices:** supporting material and tables.
- **Dashboard screenshots:** captured for report and presentation.
- **Reference numbering and fault list inconsistencies:** fix across project documents ([VM_FREE_TRACK.md](VM_FREE_TRACK.md) §20).

---

## After V3

- **Achieved:**
  - `make check` passed in VM (`1287 passed, 8 deselected`, `96%` coverage).
  - Ollama `0.40.26` installed loopback-only (`127.0.0.1:11434`) with `qwen2.5:7b`, `qwen2.5:3b`, and `nomic-embed-text:latest`.
  - 10-minute baseline recorded `118` samples with `0` collect failures and `detection_level = 0` on all rows.
  - Same-process `llm_running=1` visibility proven (`71` samples in Part 3, `85` in 7B Part 5, `49` in 3B Part 5).
  - `4/5` live faults planned by rule table (`disk_logs`, `memory_leak`, `service_down`, `config_error`).
  - Latency measured and model chosen by pre-committed rule: **`qwen2.5:3b`** (`24.20 s` cold, `9.03 s` warm median, `0` timeouts/refusals).
  - Cold `qwen2.5:3b` `planners.live --fault unknown` (one run, `2026-12-27` addendum): `plan_source=llm`, `plan_ms=20927`, RAG off, `model_digest=null`; proposed `restart_application` on a healthy baseline (LLM plans with `fault_type=unknown` fail Check 3, so they are advisory only).
  - Clean reset and UTM snapshot `v3-done` saved.
- **Not achieved:**
  - `disk_temp_files` returned `plan: null` (grew below its own minimum signature: `0.358%/min < 0.5%/min`).
  - The four rule passes (`disk_logs`, `memory_leak`, `service_down`, `config_error`) used a hand-given `--fault` and do not show fault-type diagnosis.
  - `qwen2.5:7b` failed the cold-start `< 30 s` rule (`30.03 s` timeout in Part 3 and Part 5).
  - Detector-on false-detection check under `llm_running` was not tested in V3 (Part 3 is flag visibility only).
- **Findings:**
  - `disk_temp_files` testbed finding: system-wide `disk_growth_pct_per_min` (`0.358%/min`) grew below its own minimum signature (`0.5%/min`), even when `/sandbox/app/tmp` grew at `7.37 MB/min`.
  - **Inferred `V4` finding (inferred from V3 readings, not from a verifier run):** `disk_logs` and `disk_temp_files` would be **BLOCK**ed at about `55%` disk, `memory_leak` (`16.40%` vs `80.0%` placeholder) and `config_error` (`27.8%` vs `90.0%` placeholder) would be **BLOCK**ed, and `service_down` would **DEFER** (absent `busy`). `config_error` CPU (`27.8%`) was close to healthy (`26.8%`).
  - `LLMSettings` resource-gate thresholds (`min_free_ram_mb = 6144`, `min_free_disk_mb = 8192`) are still Mac placeholders.
  - VM `/` required LVM extension (`18.5 GiB` -> `36.95 GiB`) and `sqlite3` installation in Part 0.
- **Next step:** Begin **V4** (`docs/V4_REAL_EVIDENCE_DESIGN.md`) — complete real `LinuxEvidenceSource` for the verifier, measure/replace Check 2 placeholders, resolve Check 5 `busy`, and run the detector-on `llm_running` check.
