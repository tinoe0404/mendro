# Mendro Roadmap

Single lookup document for every remaining step from `V3` through `V8`, open items, parked Objective 1 findings, and developer decisions owed.

For completed phases (`T0`–`T7`, Track F, `V0`, `V1`, `V2`), detailed task logs, and commit history, see [PROGRESS.md](../PROGRESS.md).

**Current branch / baseline:** `phase-V3-live-planning` (Objective 2 Mac phases `T3`–`T4` and Objective 3 Mac phases `T5`–`T7` merged on `main` and tagged through `T7-done`; `V3` runs in the VM before `V4` per [Decision 0020](decisions/0020-objective3-start-date.md)).

---

## Remaining Steps in Order

| Step | Status | Who | Done When | Evidence Required |
|---|---|---|---|---|
| **V3 Part 0** — Prerequisites (UTM snapshot, VM checks, `make check`) | Not started (VM) | Developer (VM/UTM) | UTM snapshot `before-v3` taken; VM disk, `cgroup2fs`, and `sqlite3` verified; `mendro-agent` stopped; `shopload` active; `phase-V3-live-planning` checked out; `make check` passes in VM. | `VM output, pasted by developer` for [V3_VM_RUNBOOK.md](V3_VM_RUNBOOK.md) Part 6 items 1–3 + VM `make check` output. |
| **V3 Part 1** — Install Ollama & pull models (loopback only) | Not started (VM) | Developer (VM/UTM) | Ollama active and bound to `127.0.0.1:11434` (or `::1:11434`) only; `qwen2.5:7b`, `qwen2.5:3b`, and `nomic-embed-text` pulled; UTM snapshot `ollama-ready` taken. | `VM output, pasted by developer` for Part 6 items 4–5 + `ss -ltnp \| grep 11434` output. |
| **V3 Part 2** — Baseline run, no fault | Not started (VM) | Developer (VM) | 10-minute `python -m mendro.run` cold-start baseline on `/sandbox` finishes without crash; `metric_sample` has `> 0` rows; detection-level counts recorded. | `VM output, pasted by developer` for Part 6 items 6–7 + `evaluation/v3/part2_baseline.log` summary. |
| **V3 Part 3** — LLM-load-only run, no fault (`llm_running` visibility) | Not started (VM) | Developer (VM) | Same-process H4 no-fault probe (`mendro.planners.latency --no-fault`) completes on clean baseline; `llm_running=1` count `> 0` in `.local/h4_nofault.db`. *(Flag visibility only; detector-on check is deferred to V4/V7.)* | `VM output, pasted by developer` for Part 6 items 8–11 + `evaluation/v3/latency_7b_nofault.jsonl`. |
| **V3 Part 4** — Five faults + `unknown` live planning (record only) | Not started (VM) | Developer (VM) | `mendro.planners.live` produces `plan_source = "rule"` with non-fabricated `tracker_states` on all 5 real faults (`disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`, `config_error`); `unknown` path exercised; each fault stopped and `make reset` run. A missed rule plan is recorded as a finding and the developer decides on closure; no threshold is changed to make it pass. | `VM output, pasted by developer` for Part 6 items 12–17 (`evaluation/v3/live_*.json`). |
| **V3 Part 5** — Latency measurement & model-size decision | Not started (VM) | Developer (VM) + Developer/Agent (rule) | `qwen2.5:7b` measured (`1` cold + `3` warm runs); `qwen2.5:3b` measured if 7B fails the pre-committed warm/cold `< 30 s` rule; outcome (`7B passes`, `7B fails 3B passes`, or `neither passes escalate`) recorded. | `VM output, pasted by developer` for Part 6 items 18–19, 21 (`evaluation/v3/latency_7b.jsonl`, optional `latency_3b.jsonl`). |
| **V3 Part 6** — H5 evidence bundle & Part 7 cleanup | Not started (VM) | Developer (VM/UTM) | All 21 items in [V3_VM_RUNBOOK.md](V3_VM_RUNBOOK.md) Part 6 captured and pasted; `make fault-stop` and `make reset` clean; UTM snapshot `v3-done` taken. | `VM output, pasted by developer` for Part 6 item 20 + full items 1–21 bundle. |
| **V3 Closure** — Objective 2 completion | Not started | Agent (docs/decision/merge/tag) + Developer (sign-off) | Model-size decision & `LLMSettings` resource-gate findings recorded in `docs/decisions/`; "After V3" section below filled; [PROGRESS.md](../PROGRESS.md) updated; `phase-V3-live-planning` merged to `main` and tagged `V3-done`; Objective 2 marked done. | Signed-off decision record, merged `main` commit, `V3-done` tag, updated `ROADMAP.md` & `PROGRESS.md`. |
| **V4** — Verifier on real evidence (Objective 3 VM validation) | Not started (blocked on V3 closure) | Agent (design, Mac code/tests) + Developer (approval, VM runs) | `docs/V4_REAL_EVIDENCE_DESIGN.md` approved; real `LinuxEvidenceSource` passes verifier checks on all 5 live faults; Check 2 placeholders (`memory_leak_process_ram_pct`, `config_error_cpu_pct`) measured & replaced via decision record; Check 5 `busy` signal resolved; detector-on `llm_running` false-detection check run; `make check` green; tagged `V4-done`. | Approved design doc, new decision record (Check 2 thresholds & Check 5 `busy`), `make check` output, `VM output, pasted by developer` for 5 faults + `llm_running` detector run. |
| **T8** — Explain, notify, relay (Objective 4 Mac phase) | Not started (blocked on V4) | Agent (Mac code/tests) + Developer (wording review) | Plain-language reason-code wording (`explain/`), SQLite outbox with backoff & `FakeConnectivity`, email (`smtplib` vs local test server) & WhatsApp (`httpx` vs fake HTTP) adapters (`notify/`), and HMAC-signed read-only FastAPI `relay/` pass tests; `make check` passes; wording approved; merged & tagged `T8-done`. | `make check` output, unit/integration test outputs against fakes, developer wording sign-off. |
| **V5** — Executor & automatic rollback (Objective 4 VM phase) | Not started (blocked on T8) | Agent (Mac code/tests) + Developer (approval, VM runs) | All 5 actions (`clear_temp`, `rotate_logs`, `restart_application`, `restart_service`, `rollback_config`) with `do`/`check`/`undo`, `ServiceManager` (`systemctl` + narrow sudoers), mandatory `execute_guard` wiring ([Decision 0028](decisions/0028-t6-verifier-contracts-and-placeholders.md) addendum), outcome check & automatic rollback pass; `make e2e-all` fixes all 5 faults and forced failed fix rolls back; tagged `V5-done`. | `make check` output, `VM output, pasted by developer` for `make e2e-all` and forced rollback run, developer rollback review. |
| **V6** — Owner-facing integration & offline demo (Objective 4 completion) | Not started (blocked on V5) | Agent (API/source wiring) + Developer (host/login decision, `.env` secrets, VM demo) | Agent FastAPI serves built Next.js dashboard (`LocalAgentSource` replacing `MockSource`, login gate on by default); test email/WhatsApp & deployed relay connected; `make demo-offline` (network off, incident handled, alert queued, network on, alert delivered) passes; tagged `V6-done`. | `make check`, `make frontend-check`, `VM output, pasted by developer` for `make demo-offline` and relay delivery. |
| **V7** — Full evaluation (Closing) | Not started (blocked on V6) | Agent (eval harness/analysis) + Developer (approve plan/decisions, run episodes) | `>= 10` episodes/fault/config (rule-table, LLM, hybrid; with/without verifier & 4 baselines) run in VM; `make eval` writes `evaluation/results.csv` per fault type (catch rate, false block rate, recovery validity, unsafe approvals, defer rate, early-block counts); meets [success-criteria.md](decisions/success-criteria.md): `0` unsafe approvals across all episodes; at most `1` false block per fault group on expected-APPROVE rows, and at most `10%` across all good rows; recovery validity at least `15` percentage points higher than the best single baseline on the harder faults (`memory_leak`, `config_error`, `service_down`); at least `10` episodes per fault per configuration; defer rate on good plans reported in T7 and V7 (soft limit of `20%` in V7); tagged `V7-done`. | Approved V7 plan, `evaluation/results.csv`, per-fault tables, `VM output, pasted by developer` from episode runs. |
| **V8** — Hardening and write-up (Closing) | Not started (blocked on V7) | Agent (demo script, report support) + Developer (3 clean VM runs, video, final review) | Three consecutive clean `make demo` runs from `make reset` in VM; backup video recorded; dissertation chapters complete; final developer review signed off; tagged `V8-done`. | `VM output, pasted by developer` for 3 clean runs, backup video confirmation, final sign-off. |

---

## Decisions Owed by the Developer (with Deadlines)

| Decision | Deadline / Gate | Reference |
|---|---|---|
| **V3 model-size choice & `LLMSettings` resource-gate thresholds** (`qwen2.5:7b` vs `qwen2.5:3b`, replacing Mac placeholders) | **V3 closure** (after V3 Part 5 output) | [V3_LIVE_PLANNING_DESIGN.md](V3_LIVE_PLANNING_DESIGN.md) §8.2, [T4_LLM_RECORDER_DESIGN.md](T4_LLM_RECORDER_DESIGN.md) §4.1 |
| **Check 5 `busy` signal source / rule** for live restart plans (`restart_application`, `restart_service`) | **Before V4 acceptance** | [V3_LIVE_PLANNING_DESIGN.md](V3_LIVE_PLANNING_DESIGN.md) §13, [OBJECTIVE3_DESIGN.md](OBJECTIVE3_DESIGN.md) §5.1 |
| **Check 2 measured thresholds** (`memory_leak_process_ram_pct`, `config_error_cpu_pct` replacing `80.0` / `90.0` via new decision record) | **Before V4 acceptance** | [Decision 0028](decisions/0028-t6-verifier-contracts-and-placeholders.md) |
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
3. **Check 2 stricter than Matcher:** Early-but-correct plans blocked by Check 2 while a fault is developing must be reported separately in **V3** and **V7** ([Decision 0028](decisions/0028-t6-verifier-contracts-and-placeholders.md), [OBJECTIVE3_DESIGN.md](OBJECTIVE3_DESIGN.md) §4).
4. **H3 live planning RAG off:** `mendro.planners.live` currently runs with `rag_enabled=false`; wiring RAG for live use is deferred to a later **H3/V4** step if needed ([V3_LIVE_PLANNING_DESIGN.md](V3_LIVE_PLANNING_DESIGN.md) §14).
5. **V4/V5 carry-forward invariants:** `LinuxEvidenceSource` unit-to-process mapping and per-call `EvidenceTimeout`; mandatory `execute_guard` before every `V5` action ([Decision 0028](decisions/0028-t6-verifier-contracts-and-placeholders.md) addendum).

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
- **Not achieved:**
- **Findings:**
- **Next step:**
