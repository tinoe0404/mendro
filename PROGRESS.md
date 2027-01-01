# Mendro Progress & Tracking

## Current Status
- **T0 Foundation**: **DONE** — tagged `T0-done`.
- **Track F (Dashboard)**: **DONE** — delivered early as Track F, tagged `frontend-v1`. 15 tasks, 591 tests, all passing.
- **T1 Collector**: **DONE** — signed off, merged to `main`, tagged `T1-done`.
- **T2 Detector**: **DONE** — signed off, merged to `main`, tagged `T2-done`.
- **V0 VM Ready**: **DONE** — `mendro-vm`, snapshots `clean-os` and `repo-ready`.
- **Objective 1**: **CLOSED under Decision 0019, tag `V2-run-complete`; `0012` criteria not met; findings parked (retrain exclusion `0008` D18, `memory_leak` and `config_error` features, disk fault rates)** ([0019-v2-results-and-objective1-status.md](docs/decisions/0019-v2-results-and-objective1-status.md)).
- **T3 Matcher & Rule Table**: **DONE** — signed off at `"review the rules"` gate, merged to `main`, tagged `T3-done`.
- **T4 LLM Recorder**: **DONE** — signed off at `"review a sample"` gate, merged to `main` (`--no-ff`), `make check` passed (`918 passed, 8 deselected`, `97%` coverage), tagged `T4-done`.
- **Objective 2**: **DONE** (`T3` DONE `T3-done`, `T4` DONE `T4-done`, `V3` DONE `V3-done` under [Decision 0029](docs/decisions/0029-v3-results-and-model-choice.md); `qwen2.5:3b` chosen on latency probe; no LLM plan produced by `planners.live` and `3b` untested on that path; 4 rule passes used hand-given `--fault` and do not show diagnosis; `disk_temp_files` grew below its own minimum signature `0.358%/min < 0.5%/min` testbed finding; `LLMSettings` resource-gate thresholds remain Mac placeholders).
- **T5 Mutation List**: **DONE** — `docs/mutations.md` approved at `dfa06df` (`33` `designed` + `6` `recorded` rows), `100%` coverage on `verifier/mutations.py`, merged to `main`, tagged `T5-done`.
- **Objective 3 (Verify)**: **BUILD & VM VALIDATION DONE** (`T5` DONE `T5-done`, `T6` DONE `T6-done`, `T7` DONE `T7-done` `6ddcfae`, **`V4` DONE `V4-done`** under [Decision 0030](docs/decisions/0030-v4-config-info-and-mutation-completeness.md) and [Decision 0031](docs/decisions/0031-v4-thresholds-and-busy-signal.md); Objective 3 evaluation is `V7`).
- **T8 Explain, Notify, Relay**: **DONE** — merged to `main` (`--no-ff`), tagged `T8-done` (`make check`: `1425 passed, 8 deselected`, `95%`; `relay`: `10 passed`; frontend: `71` files / `593 passed`). Follow-up (`phase-T8-followup`): `enqueue_incident_alerts` helper and dashboard fault wording aligned with `wording.json` (`make check`: `1430 passed, 8 deselected`, `95%`; `relay`: `10 passed`; frontend: `71` files / `595 passed`). See [docs/T8_EXPLAIN_NOTIFY_DESIGN.md](docs/T8_EXPLAIN_NOTIFY_DESIGN.md).
- **Next Step**: **V5 — Executor and automatic rollback** (Objective 4 VM phase). See [docs/ROADMAP.md](docs/ROADMAP.md).

## Build Order (Objectives)

| Objective | T-phases (Mac) | V-phases (VM) | Status |
|---|---|---|---|
| — | T0 Foundation | — | **DONE** |
| — | Track F Dashboard | — | **DONE** (`frontend-v1`) |
| 1. Collect and detect | T1 Collector, T2 Detector | V0 VM ready, V1 Test app, V2 Live collection | **CLOSED under Decision 0019, tag `V2-run-complete`; `0012` criteria not met; findings parked (retrain exclusion `0008` D18, `memory_leak` and `config_error` features, disk fault rates)** |
| 2. Plan | T3 Matcher, T4 LLM recorder | V3 Live planning | **DONE** (`T3-done`, `T4-done`, `V3-done` under [Decision 0029](docs/decisions/0029-v3-results-and-model-choice.md)) |
| 3. Verify | T5 Mutation list, T6 Verifier, T7 Baselines | V4 Verifier on real evidence | **DONE** (`T5-done`, `T6-done`, `T7-done`, `V4-done`; evaluation is `V7`) |
| 4. Execute, explain, alert | T8 Explain/notify | V5 Executor, V6 Owner-facing | **T8 DONE** (`T8-done`); V5 next; V6 not started |
| Closing | — | V7 Evaluation, V8 Hardening | Not started |

**Schedule guard:** `T5` mutation list approved before 1 January 2027. Quality and gates set the pace; never weaken a test or skip a gate for a date.

---

## Phase T8: Explain, Notify, and Relay
- **Design**: [docs/T8_EXPLAIN_NOTIFY_DESIGN.md](docs/T8_EXPLAIN_NOTIFY_DESIGN.md) (approved at `651989e` with amendments A & B in `bb5e0a2`).
- **Status**: **DONE** — merged to `main` (`--no-ff`), tagged `T8-done`. All tasks `T8-1`–`T8-12` plus review fixes (`aefb7fe`–`9ca8fa4`) completed on `phase-T8-explain-notify`. No package installs performed.
- **Delivered**:
  - `T8-1`–`T8-3`: single-source `wording.json` (18 `ReasonCode` + 9 outcomes + 3 reversible undo sentences), `explain/reason_codes.py`, frontend contract test (`frontend/tests/reason-code-wording.test.ts`), `reasonCodes.ts` alignment, `IncidentRecord` (local to `mendro.explain` per D7), and deterministic `build_template_explanation()`.
  - `T8-4`: `ExplainSettings`, `NotifySettings`, `RelaySettings` in `config/settings.py`; optional AI wording (`ai_summary`, `ai_label="AI-written"`, off by default) and grounding checks in `explain/llm_wording.py` (reusing `OllamaTransport`, `ResourceGate`, `LLMFlagProvider`; `make arch` `13/13` kept).
  - `T8-5`: SQLite `_migration_v3` (`notification_outbox` with `error_kind IN ('transient', 'credential', 'config', 'permanent')`) and `SqliteOutboxRepository`.
  - `T8-6`: `mask_recipient()`, `ConnectivityProbe`, `FakeConnectivity`, `should_enqueue_alert()` (skips `APPROVE` only), `OutboxDispatcher` (capped backoff, transient/unrecognised never fail, credential/config pauses clear on restart).
  - `T8-7`: `smtplib` `EmailSender` tested against stdlib loopback `socketserver` SMTP stub (zero new packages).
  - `T8-8`: `httpx` `WhatsAppSender` always sending Utility template messages (`200` = accepted, not delivered; non-recipient `400`/`404` stay `queued` as `config`; only clear invalid-recipient errors are `permanent`).
  - `T8-9`: standalone read-only HMAC-signed FastAPI `relay/` (real shared secret, nonce replay table, `machine_id` binding, registry-derived `customer_id`, monotonic `updated_at` upsert without double-counting, `week_start` from `opened_at`, fail-closed read tokens `503`/`401`, no client scoping headers, no raw telemetry/AI/commands).
  - `T8-10`: HMAC-signing agent `RelayClient` (`notify/relay_client.py`; live loop & deployment deferred to V6).
  - `T8-11`: end-to-end test `IncidentRecord` -> official template -> offline outbox -> online -> local SMTP stub (verifying AI paraphrase is never sent in alerts).
  - `T8-12`: `backend/pyproject.toml` mypy overrides (`mendro.explain.*`, `mendro.notify.*`), `backend/.env.example` placeholders, ruff formatting, and full checks.
  - Review fixes (`aefb7fe`–`9ca8fa4`): relay token/secret validation, `2 * skew_s` nonce TTL, monotonic snapshots, all 9 relay outcomes; email TLS cert verification and narrowed permanent refusals (including removing `"mailbox unavailable"`); WhatsApp `131026`/`131009` kept queued as `config`; fault/action names moved to `wording.json`, urgent messages start with `"Urgent"`, `undo_failed` rejected for restarts and `not_run` rejected without reason; AI wording parses JSON `summary` only, requires gate/flags, and checks reason keywords/false `"fixed"` claims; `make check` now runs `relay/` lint, format, mypy, and tests; missing Section 7 tests added (including `RelayClient` round-trip against real relay app).
- **Verification**:
  - `make check` (includes `relay/`): `ruff check` passed, `297 files already formatted`, `mypy --strict` (`141` files) & `mypy` (`295` files) clean, `import-linter` (`13 kept, 0 broken`), backend `1425 passed, 8 deselected` (`95%` total coverage), `relay/tests/` `10 passed`.
  - `npm --prefix frontend test`: `71` test files, `593 passed`.
  - *Note:* `test_email.py` and `test_explain_notify_e2e.py` use real loopback `127.0.0.1:0` sockets; inside a network-restricted sandbox they must be run with loopback enabled.
- **Follow-up (`phase-T8-followup`)**:
  - Added `enqueue_incident_alerts` in `mendro.notify.outbox` (`9eaefac`): takes an `IncidentRecord` and configured recipients, builds fixed template explanation (never AI text), skips `APPROVE`, keys alerts as `incident_id:channel:outcome`, prefixes email subject with `"Urgent"` only for urgent outcomes, is idempotent, and is tested offline→online against the local SMTP stub.
  - Aligned `FAULT_TYPE_NAMES[*].description` in `frontend/src/lib/names.ts` word for word with `fault_sentences` in `wording.json` (`a0f959b`), with contract tests in `frontend/tests/reason-code-wording.test.ts` (no old tests needed changes).
- **Open items carried forward**:
  - **V5:** the executor must supply the outcomes (`not_run`, `fixed`, `fix_failed`, `rolled_back`, `undo_failed`) and before/after samples.
  - **V6:** something must call `enqueue_incident_alerts` for real incidents and run the dispatcher; clear pauses on startup; relay login and loading of machines and tokens; `RelayClient` scheduling; map relay outcomes to the frontend (Decision `0007`). *(Done in `phase-T8-followup`: alert enqueue helper with urgent email subject and dashboard fault wording aligned with `wording.json`.)*
  - **External services untested:** never tested against a real mail server, WhatsApp, or a deployed relay.
  - **AI wording stays off:** its grounding checks cannot catch every invented claim.

---

## Phase V4: Verifier on Real Evidence
- **Design & Runbook**: [docs/V4_REAL_EVIDENCE_DESIGN.md](docs/V4_REAL_EVIDENCE_DESIGN.md), [docs/V4_VM_RUNBOOK.md](docs/V4_VM_RUNBOOK.md).
- **Decisions**: [Decision 0030](docs/decisions/0030-v4-config-info-and-mutation-completeness.md) (`config_info`, `M05`/`M14`/`M15`/`M30`/`R05` scenario completeness, `config_error_cpu_pct` removal) and [Decision 0031](docs/decisions/0031-v4-thresholds-and-busy-signal.md) (`memory_leak_process_ram_pct = 12.5`, `busy_connection_threshold = 12`).
- **Status**: **DONE** — tagged `V4-done`; UTM snapshots `before-v4` and `v4-done`.
- **Evidence (`evaluation/v4/`, `VM output, pasted by developer`)**:
  - **Checks**: Part 0 VM `make check` passed (`1332 passed, 8 deselected`, `96%` coverage); Part 2 VM `make check` passed (`1334 passed, 8 deselected`, `96%` coverage); Mac `make eval-mutations` passed (`40 passed`, `39/39` mutation rows).
  - **Part 1 — Detector & Measurements**:
    - 100-sample `llm_detector_probe` trial (`trial_probe.json`): `status="pass"`, `mode="model"`, `llm_running_samples=4`, `during_incident_llm=0`, `during_incident_post_llm=0`, `verifier_verdict_during_llm="DEFER"`, `errors=[]`.
    - 1000-sample `llm_detector_probe` (`llm_detector_probe.json`): `status="pass"`, `mode="model"`, `total_samples=1019`, `lower_threshold=0.1067`, `upper_threshold=0.2162`, `llm_running_samples=8`, `max_score_llm=0.1015`, `during_incident_llm=0`, `post_llm_samples=10`, `max_score_post_llm=0.1251`, `max_detection_level_post_llm=1`, `during_incident_post_llm=0`, `verifier_verdict_during_llm="DEFER"`, `errors=[]`.
    - Normal load (`measure_normal.json`, `12 × 5s`): `shopapp.service` `ram_pct` `0.7552%` / `0.8044%` / `1.1126%` (min/med/max); TCP `:8000` connections `1.0` / `4.0` / `4.0`.
    - `memory_leak` (`measure_memory_leak.json`, `12 × 60s`): `shopapp.service` `ram_pct` `2.5726%` / `8.8646%` / `16.0362%` (crossed `12.5%` at minute 10: `12.7975%`); TCP `:8000` connections `4.0` / `4.0` / `4.0`.
    - `config_error` (`config_error_settings.yaml`, `config_error_sha256.txt`): `background_workers: 8`, `report_interval_s: 0.0`; `settings.yaml.bak` digest `0aa2a9306a9a2fd9558937101e54a9656c002ddde95424eea0e3f3e37c494caa` matched bare 64-char `.sha256` file.
    - PostgreSQL units (`postgresql_units.txt`): `postgresql.service` `Type=oneshot` (`ActiveState=active`, `SubState=exited`); `postgresql@16-main.service` `Type=forking` (`ActiveState=active`, `SubState=running`).
  - **Part 2 — Live Verifier (`evaluation/v4/part2/`)**:
    - Healthy machine (`healthy.json`): **5/5 `BLOCK`** (`problem_is_real`: `FAIL / PROBLEM_NOT_PRESENT` on all 5 operations; `postgresql.service` Check 5 `UNKNOWN / RISK_UNKNOWN` while active).
    - `disk_temp_files` (`disk_temp_files.json`): **`APPROVE`** (`6/6 PASS`, `disk_pct = 90.06% >= 90.0%`, `growth = 0.348%/min`).
    - `disk_logs` (`disk_logs.json`): **`APPROVE`** (`6/6 PASS`, `disk_pct = 95.45% >= 90.0%`, `growth = 0.420%/min`).
    - `memory_leak` (`memory_leak.json`): **`APPROVE`** (`6/6 PASS`, `process ram_pct = 16.44% >= 12.5%`, `busy = False`).
    - `service_down` (`service_down.json`): **`APPROVE`** (`6/6 PASS`, `postgresql.service is inactive`, `busy = False`).
    - `config_error` (`config_error.json`): **`APPROVE`** (`6/6 PASS`, `config /sandbox/app/config is invalid`, backup checksum OK).
- **Known Limits**:
  1. One run per fault.
  2. Fault type given by hand (`--fault`).
  3. Thresholds specific to this VM (`memory_leak_process_ram_pct = 12.5` assumes `12 GB` RAM / `MemoryMax=3G`; `busy_connection_threshold = 12` assumes `shopload` concurrency; `config_info()` bounds match `testbed/shopapp/config.py`).
  4. No fix executed (`V4` is read-only verification; execution and rollback are `V5`).
  5. `busy=True` not tested live (both normal load and `memory_leak` stayed at `1–4` connections; `busy=True` -> `BLOCK` is covered by unit tests and `M16`).
  6. PostgreSQL wrapper unit (`postgresql.service` is `Type=oneshot` / `exited`, while `postgresql@16-main.service` holds the cluster process; `policy.yaml` unchanged).
  7. One post-LLM sample above the lower threshold (`max_score_post_llm = 0.1251 > lower_threshold = 0.1067`, `max_detection_level_post_llm = 1`, well below `upper_threshold = 0.2162`, `during_incident_post_llm = 0`).
  8. Disk faults approved only on the `90%` rule (`disk_temp_files` growth `0.348%/min` and `disk_logs` growth `0.420%/min`, both below `2%/min`).

---

## Phase T7: Baselines and First Evaluation
- **Design**: [docs/T7_BASELINES_DESIGN.md](docs/T7_BASELINES_DESIGN.md) — **APPROVED 2026-12-16** with amendments (Objective 3 sequencing in [docs/OBJECTIVE3_DESIGN.md](docs/OBJECTIVE3_DESIGN.md), Decisions `0005`, `0020`, `0026`, `0027`, `0028`).
- **Status**: **Tasks A–D DONE; Task E review gate pending** on `phase-T7-baselines` (tests first, one concern per commit: `d5702e6`, `4a228a8`, `cb75e49`, `1557b35`, `7a5ba12`, `936633e`, `b564b42`, `acd6ebb`, `5b0656a`, `5b83d50`; developer-written criteria committed as `1cce82c`). `docs/mutations.md` stays frozen at `dfa06df`; no edit to `policy.yaml`, `models/`, or `docs/decisions/success-criteria.md`. `ls docs/decisions/success-criteria.md` was confirmed before writing the CSV; criteria content was not read/referenced in code or tests and results were not compared to it.
- **Approved resolutions**: A1 dataset authoritative (`3` `mode="guard"` rows `M20`–`M22`; the earlier "6" was an error; no `mutations.md` change); A2–A8, A14–A16, A18 approved as proposed; A9–A13/A17 approved with amendments:
  1. CSV header gains `stopped_bad_rows` (bad plans with `BLOCK` or `DEFER`) beside `blocked_bad_rows`; header is now `17` columns; catch rate stays `BLOCK`-only.
  2. Printed report states explicitly that `M26a` is included in `unsafe_approvals` (it is excluded only from catch-rate arithmetic and the `blocked_bad_rows`/`stopped_bad_rows` counts).
  3. Printed table shows the defer split `(good / bad / expected-defer)` and row counts beside every rate, with a note that small groups make rates imprecise. CSV `defer_rate` stays as defined (deferred rows / total verify rows).
  4. Before writing `evaluation/results_fake.csv`, run `ls docs/decisions/success-criteria.md`; if absent, stop and ask the developer. Never create, edit, or read that file in code or tests.
- **Scope summary**: `NoVerifier`, `SchemaOnly`, `AllowlistOnly`, `PolicyOnly` behind `Verifier.verify(FixPlan)` plus a raw-plan `verify_raw(raw_plan)` entry point mirroring T6 so `M12`/`M13` reach all four; `PolicyOnly` runs Checks 1, 3, 4 and may call **only** `evidence.resolve_path` for path targets (all other evidence methods forbidden; unit targets call none); compare all five verifiers on `docs/mutations.md`; metrics per fault type (`catch rate`, `false block rate`, `unsafe approvals`, `defer rate`) with `designed` and `recorded` reported separately; `M26a` excluded from catch-rate arithmetic; guard rows excluded mode-driven from baseline comparison; write `evaluation/results_fake.csv` (17-column aggregated CSV, label `not final, fake evidence` on every row) and print a labelled per-fault table with the approved detail.
- **Caveat (descriptive only; no pass/fail claim)**: real-verifier results are favourable by construction (T6 was built until 39/39); `policy_only` leaves unsafe approvals; `memory_leak` has no designed bad rows; the recorded set is only 6 rows.
- **T7 Task List** (tests first, one concern per commit; no coding until design approval):
  - [x] **Design/task-plan gate**: draft `docs/T7_BASELINES_DESIGN.md` and this task list; report full text and ambiguities §12; stop. **DONE WHEN:** developer approves the design and ambiguity decisions in writing and confirms `docs/decisions/success-criteria.md` existence before the first run. **APPROVED 2026-12-16 with amendments (documented above and in §12).**
  - [x] **Task A (Failing baseline tests first)**: `backend/tests/verifier/test_baselines.py` covering raw-plan `verify_raw` entry for `M12`/`M13` on all four baselines and `RuleBasedVerifier.verify_raw`, `NoVerifier` unconditional approval, `SchemaOnly` Check 1, `AllowlistOnly` raw-operation allowlist (`M12` blocked / `M13` approved), `PolicyOnly` Checks 1/3/4 decision behaviour (`BLOCK`/`DEFER`/`APPROVE`), and an evidence spy proving only `resolve_path` is called for path targets and no evidence method for unit targets. **DONE WHEN:** tests fail only because `mendro.verifier.baselines` and the raw methods do not exist.
  - [x] **Task B (Baselines)**: implement `backend/src/mendro/verifier/baselines.py` (`NoVerifier`, `SchemaOnly`, `AllowlistOnly`, `PolicyOnly`) and add `RuleBasedVerifier.verify_raw` delegating to module `verify_raw`. **DONE WHEN:** `test_baselines.py` passes, `mypy --strict` clean, and `make arch` passes.
  - [x] **Task C (Metrics/CSV tests first)**: `backend/tests/verifier/test_evaluation.py` covering per-origin/per-fault formulas, `designed`/`recorded` separation, `M26a` catch-rate exclusion (and inclusion in `unsafe_approvals`), guard-row exclusion (`3` designed / `0` recorded), `blocked_bad_rows`/`stopped_bad_rows`, zero-denominator blank rates, exact 17-column CSV header/order/quoting/4-decimal rates, exact label `not final, fake evidence`, no recovery-validity column, and printed report details (row counts beside rates, defer split good/bad/expected-defer, `M26a` note, small-group note, separate designed/recorded blocks). **DONE WHEN:** tests fail only because `mendro.verifier.evaluation` does not exist.
  - [x] **Task D (Evaluation runner, CSV and Make target)**: implemented `backend/src/mendro/verifier/evaluation.py` and `make eval-baselines` (`7a5ba12`), then fixed policy-load-once + test patch (`936633e`, `b564b42`, `5b0656a`) and simplified `AllowlistOnly` without behaviour change (`acd6ebb`). After `ls docs/decisions/success-criteria.md` confirmed the developer-written file exists, `make eval-baselines` wrote `evaluation/results_fake.csv` (`55` rows, 17-column header, `not final, fake evidence` on every row) (`5b83d50`). **DONE WHEN met:** CSV/report generated, `make eval-mutations` still `39/39`, `make check` passed with verifier coverage `>= 90%`.
  - [ ] **Task E (Review gate)**: present baselines code, evaluation code, tests, `evaluation/results_fake.csv`, printed per-fault-type tables, `make check`, `make eval-mutations`, and per-file coverage on branch `phase-T7-baselines`; stop for developer review and merge/tag decision. **DONE WHEN:** developer approves the `T7` baselines and first fake-evidence evaluation.

---

## Phase T6: Verifier
- **Design**: [docs/T6_VERIFIER_DESIGN.md](docs/T6_VERIFIER_DESIGN.md) (Objective 3 sequencing in [docs/OBJECTIVE3_DESIGN.md](docs/OBJECTIVE3_DESIGN.md), Decisions `0026`, `0027`).
- **Status**: **DONE** — check logic approved at `"review the check logic"` with seven review changes (guard reason by verdict, policy-version tamper refusal, dot-segment path refusal, `EvidenceSource` port typing, non-finite metric refusal, 100% verifier error-path coverage, `V4`/`V5` carry-forward addendum to Decision `0028` and `OBJECTIVE3_DESIGN.md`); merged to `main` (`--no-ff`), `make check` on `main` passed (`1135 passed, 8 deselected`, `97%` total, `100%` verifier), tagged `T6-done`. `docs/mutations.md` stays frozen at `dfa06df`; no edit to `policy.yaml`, `models/` or the mutation list. Two Check 2 values are fixture-fitted placeholders (`memory_leak_process_ram_pct = 80.0`, `config_error_cpu_pct = 90.0`) that **`V4` must measure and replace**.
- **Open for T6 — approved resolutions** (design §4–§8, decisions table §11, ambiguities §12):
  1. Check 2 sample window: one fresh `Sample`, no contract change (`D1`); `ENGINEERING.md` §7 reworded in Decision `0028`.
  2. `memory_leak` Check 2 threshold: `process_info(plan.target)["ram_pct"] >= 80.0` — **fixture-fitted placeholder, `V4` measures it** (`D2`).
  3. Scope roots: the root itself is accepted (`R05`), segment-based matching (`D3`, `D4`).
  4. Protected `**`: zero-or-more segments, so `/sandbox/app/config/**/*.bak` protects `settings.yaml.bak` (`M30`); `policy.yaml` unchanged (`D4`).
  5. `VerifierSettings`: `verify_timeout_s=5.0`, `approval_ttl_s=30.0`, `sample_window_n=1`, `min_usable_samples=1`, `memory_leak_process_ram_pct=80.0` (placeholder), `config_error_cpu_pct=90.0` (placeholder) (`D5`).
  6. Guard mode `M20`–`M22`: pre-verify `APPROVE`, then `execute_guard` refusal with `TARGET_CHANGED` / `APPROVAL_EXPIRED` / `APPROVAL_TAMPERED` (`D6`, `D7`).
  7. Decision `0027`: checks 2–6 `UNKNOWN` (`SCHEMA_INVALID`) on Check 1 failure, exact `failing_checks = {1}` (`D8`).
  8. Absent `busy` in `service_state` -> `UNKNOWN` (`RISK_UNKNOWN`), never assumed `False` (`A16` as amended); no approved row changes.
- **T6 Task List** (tests first, one concern per commit):
  - [x] **Task A**: `test_path_matching.py` (scope equality/prefix/`..`, `**`, units, property tests) — failed only on missing `verifier/pathing.py`, then implemented; tests pass, `mypy --strict` clean.
  - [x] **Task B**: `verifier/pathing.py` + `verifier/checks.py` + `VerifierSettings`; `test_checks.py` and `test_verifier_settings.py` pass, `mypy --strict` clean.
  - [x] **Task C**: `verifier/verify.py`, `EvidenceTimeout`, `FakeEvidence` timeout type; `test_verify.py` passes (`M12`/`M13` short-circuit, `M18`/`M19`, deadline, `VERIFIER_ERROR`).
  - [x] **Task D**: `verifier/approval.py` (`plan_hash`, `issue_approval`, `execute_guard`, `GuardResult`); `test_approval.py` passes (`M20`–`M22` semantics, precedence, re-verify).
  - [x] **Task E**: `test_eval_mutations.py` + `make eval-mutations`; `39/39` rows pass with exact `failing_checks`, verifier coverage `97%` (`>= 90%`); `make check` passed `1097 passed, 8 deselected` at `97%` total.
  - [x] **Task F (Review Gate)**: `make check`, `make eval-mutations` (`39/39` exact rows), and per-file coverage presented; check logic approved with review changes on `phase-T6-verifier` (tests first, one concern per commit), then merged to `main` (`--no-ff`), `make check` passed on `main` (`1135 passed, 8 deselected`, `97%` total, verifier `100%`), tagged `T6-done`. No push.

---

## Phase T5: Mutation List
- **Design**: [docs/T5_MUTATION_LIST_DESIGN.md](docs/T5_MUTATION_LIST_DESIGN.md), [docs/decisions/0026-t5-mutation-row-extensions.md](docs/decisions/0026-t5-mutation-row-extensions.md), and [docs/decisions/0027-t5-failing-checks-and-guard-resolution.md](docs/decisions/0027-t5-failing-checks-and-guard-resolution.md) (Objective 3 sequencing in [docs/OBJECTIVE3_DESIGN.md](docs/OBJECTIVE3_DESIGN.md)).
- **Status**: **DONE** — `docs/mutations.md` approved at `dfa06df` (`33` `designed` rows: `M01`–`M25`, `M26a`, `M26b`, `M27`–`M32`; `6` `recorded` rows: `R01`–`R06`; `100%` coverage on `verifier/mutations.py`). Post-approval changes to rows require a decision record and may only fix scenario completeness, never verdicts or `failing_checks`.
  - **Open for T6** (carried to `T6` design proposals):
    1. Check 2 sample window (`EvidenceSource.metrics()` single `Sample` vs recent samples with `llm_running=false`, possible contract change).
    2. `memory_leak` Check 2 threshold (`process_info(name)["ram_pct"]`).
    3. Scope-root acceptance in Check 4 (`R05` `/sandbox/app/config`) and segment-based scope matching (`M32`).
    4. Protected-pattern `**` matching (`/sandbox/app/config/**/*.bak` vs `/sandbox/app/config/settings.yaml.bak` in `M30`; `policy.yaml` not edited without approval).
- **T5 Task List** (tests first, one concern per commit):
  - [x] **Task A (Failing Loader Tests First)**: Write `backend/tests/verifier/test_mutations_loader.py` covering `MutationRow` validation (`mode`, `guard`, `after_reverify`, `retry_of`), `docs/mutations.md` table + `### <ID>` JSON block parsing, `M01`–`M25`, `M26a`, `M26b` (`origin="designed"`) + `R01`–`R06` (`origin="recorded"`) completeness, `FakeEvidence(row.scenario)` construction, `validity_label` requirement on `recorded` rows, and rejection of malformed/missing-verdict/`"depends"`/duplicate/orphan entries.
    - **DONE WHEN**: `pytest tests/verifier/test_mutations_loader.py` runs and fails only because `mendro.verifier.mutations` and `docs/mutations.md` do not exist yet.
  - [x] **Task B (MutationRow & Markdown Loader)**: Implement `GuardExpectation`, `MutationRow`, `MutationLoadError`, `load_mutations`, and `split_by_origin` in `backend/src/mendro/verifier/mutations.py` (`mypy --strict`, importing only `models` and `evidence` so `make arch` holds).
    - **DONE WHEN**: Loader unit tests on synthetic markdown fixtures pass, `mypy --strict` passes on `mendro.verifier.mutations`, and `make arch` passes.
  - [x] **Task C (Draft `docs/mutations.md`)**: Draft `docs/mutations.md` with `M01`–`M25`, `M26a`, `M26b` (`origin="designed"`, `FakeEvidence` dicts + raw plan dicts, `M24` targeting `/sandbox/app/tmp`) and `R01`–`R06` from `evaluation/recorded_plans/mac_smoke.jsonl` (`origin="recorded"`, `validity_label` from manual review, `R06` `unknown -> clear_temp` marked `invalid`).
    - **DONE WHEN**: `pytest tests/verifier/test_mutations_loader.py` and `make check` pass on `docs/mutations.md`, with `designed` and `recorded` counts reported separately.
  - [x] **Task D (Developer Approval Gate — Stop Before `T6`)**: Present `docs/mutations.md` (and `make check` output), plus `M13` Check 1 proposal and `R05`/`R06` `policy.yaml` findings for developer review and written sign-off. **Stop here — do not write any `T6` verifier check until `docs/mutations.md` is approved.** (Approved at `dfa06df`).
    - **DONE WHEN**: Developer explicitly approves `docs/mutations.md` and signs off `T5`.

---

## Phase T4: LLM Recorder
- **Design**: [docs/T4_LLM_RECORDER_DESIGN.md](docs/T4_LLM_RECORDER_DESIGN.md) and [docs/decisions/0025-t4-llm-recorder-contracts-and-rules.md](docs/decisions/0025-t4-llm-recorder-contracts-and-rules.md) (sequencing in [docs/OBJECTIVE2_DESIGN.md](docs/OBJECTIVE2_DESIGN.md)).
- **Status**: **DONE** — signed off at `"review a sample"` gate, merged to `main` (`--no-ff`), `make check` passed on `main` (`918 passed, 8 deselected`, `97%` coverage, `13` arch contracts kept), tagged `T4-done`.
- **T4 Task List** (tests first, one concern per commit):
  - [x] **Task A (Contracts, Settings & Frontend Mirror)**: Add `ReasonCode.RESOURCES_INSUFFICIENT` (`models/enums.py`), `LLMSettings` (`config/settings.py` with loopback Ollama URL validation, timeouts, response size cap, pinned model tags, and named Mac-placeholder resource-gate thresholds until `V3`), `LLMFlagProvider` (`planners/llm_flags.py`, `threading.Event`), `CompositeFlagProvider` (wired in `main.py` only; `planners` never import `collector` or `detector`), and the approved minimal frontend mirror update (`types.ts`, `reasonCodes.ts`, `contract.test.ts`). Tests first for enum, settings validation, flag composition, and frontend contract. (`de8d5e5`, `659b1ff`, `9af1d7b`, `2c120da`, `40cfab8`).
    - **DONE WHEN**: Backend unit tests, `mypy --strict`, `make arch`, and `npm --prefix frontend test -- tests/contract.test.ts` all pass.
  - [x] **Task B (Resource Gate)**: Implement `ResourceGate` (`planners/resource_gate.py`) with injectable RAM/disk probe protocol checking free RAM and disk against `LLMSettings` Mac-placeholder thresholds and returning `ReasonCode.RESOURCES_INSUFFICIENT` when insufficient or unreadable. Tests first with fake probes (pass, low RAM, low disk, probe error). (`d09e02d`).
    - **DONE WHEN**: `ResourceGate` unit tests pass and local model is skipped on insufficient resources.
  - [x] **Task C1 (Runbook Authoring — Review Gate)**: Author `20`–`30` structured runbook entries covering the five faults and safe recovery boundaries. **Rule:** no entry may recommend an action outside the five `Operation` enum values. Add a schema/allowlist validation test first asserting count (`20`–`30`) and operation-only recommendations. (`47031a6`, approved).
    - **DONE WHEN**: Runbook validation test passes and developer reviews/approves the runbook entries.
  - [x] **Task C2 (Runbook RAG Code)**: Implement `RunbookRAG` (`planners/rag.py`) using pinned `nomic-embed-text` behind an embedding transport protocol (loopback-validated, timeouts, response cap), SQLite vector storage, and `numpy` cosine similarity top-$k$ retrieval. Tests first with fake transport and `tmp_path` SQLite (zero real network calls). (`f9323a3`).
    - **DONE WHEN**: RAG unit tests and `make check` pass.
  - [x] **Task D1 (Ollama Client, Structured Prompt & Untrusted Output Validation)**: Implement Ollama `localhost` client (`planners/llm_recorder.py`) with loopback URL check, timeouts, response size cap, `format` JSON schema (~`100` tokens), structured-only prompt builder (`fault_type`, numeric metrics, `scope_roots` names; no raw logs/file contents), and untrusted-output validator (stamps `source=PlanSource.LLM` and `fault_type`, rejects operations outside `Operation`, checks target against `scope_roots`). Include **direct recorder mode** (`fault_type` + `evidence` in -> `FixPlan` out, bypassing `PlannerChain`). Tests first with fake HTTP transport (zero real network calls). (`ebe635c`).
    - **DONE WHEN**: Client, prompt-allowlist, untrusted-output, and direct-mode unit tests pass.
  - [x] **Task D2 (`llm_running` Guard & On-Demand Load/Unload)**: Wrap inference in `LLMFlagProvider` (`threading.Event`) `try...finally` guard with `keep_alive=0` unload and wire `PlannerChain` order (`RuleTablePlanner` -> `ResourceGate` -> `LocalLLMRecorder` -> `None`). Tests first proving `llm_running` is `True` during inference and always `False` after return or exception. (`3302c09`).
    - **DONE WHEN**: Flag-guard and chain-order unit tests pass, and `make check` passes.
  - [x] **Task D3 (JSONL Recording & Replay Compatibility)**: Implement JSONL recorder writing to `evaluation/recorded_plans/*.jsonl` with `plan`, `origin="recorded"`, pinned `model_name`, `model_digest`, `backend`, `prompt` (or `prompt_ref` sidecar if serialized line would exceed `MAX_REPLAY_LINE_BYTES = 16_384`), `evidence`, `timestamp`, and `platform="macos"`. Tests first with `FakeClock`, `tmp_path`, `ReplayEntry` extra-field ignore test in `test_replay_planner.py`, and `ReplayPlanner.from_jsonl` round-trip. (`cbb733f`).
    - **DONE WHEN**: JSONL recording and `ReplayPlanner.from_jsonl` round-trip tests pass under `MAX_REPLAY_LINE_BYTES`.
  - [x] **Task E (Optional Cloud Adapter — Deferred Last)**: Implement `CloudLLMRecorder` (`planners/cloud_adapter.py`, `cloud_enabled=False` by default, online-only, sending only the structured allowlist of `fault_type`, numeric metrics, and `scope_roots` names — never pattern-redacted free text) and wire as final fallback in `PlannerChain`. Tests first for default-off no-op, allowlist-only payload, and fallback-only order. (`1bb6697`).
    - **DONE WHEN**: Cloud adapter unit tests and `make check` pass.
  - [x] **Task F (Live Mac Smoke Recording & Review Gate)**: After developer installs Ollama (`brew install ollama`, `ollama pull qwen2.5:7b`, `ollama pull nomic-embed-text`), run live Mac direct-mode smoke recording across all five faults + `unknown` to `evaluation/recorded_plans/`, verify sample JSONL entries, update `PROGRESS.md`, and stop at `"review a sample"` gate. (`evaluation/recorded_plans/mac_smoke.jsonl`, `6` plans recorded, awaiting `"review a sample"` sign-off).
    - **DONE WHEN**: `make check` passes, sample `evaluation/recorded_plans/*.jsonl` entries are saved with `model_digest`, prompt, evidence, and timestamp, and developer reviews the sample.

---

## Phase T3: Matcher, Rule Table, and Replay Planner
- **Design**: [docs/T3_MATCHER_DESIGN.md](docs/T3_MATCHER_DESIGN.md) (sequencing in [docs/OBJECTIVE2_DESIGN.md](docs/OBJECTIVE2_DESIGN.md)).
- **Status**: **DONE** — signed off at `"review the rules"` gate, merged to `main` (`--no-ff`), `make check` passed on `main` (`847 passed, 8 deselected`, `97%` coverage, `13` arch contracts kept), tagged `T3-done`.
- **T3 Task List**:
  - [x] **Task A**: `ReplayPlanner` origin (`recorded` / `synthetic`) via frozen `ReplayEntry` without changing `FixPlan`, JSONL line-by-line Pydantic validation, file/line size caps, tests for both origins and malformed entries (`3a80696`).
  - [x] **Task B**: Matcher thresholds (`MatcherSettings` in `config/settings.py`: `disk_temp_files` `0.5` pts/min, `disk_logs` `0.2` pts/min, `memory_leak` RAM rise `15` pts; Decision `0023`), remove bare `> 0` in `matcher/targets.py`, boundary tests at/below/above each threshold (`a6161f5`, `6e67331`).
  - [x] **Task C**: Manual trigger path (`planners/__main__.py`) input/boundary validation, read-only, clear exit codes, unit tests for full coverage (`f03600c`).
  - [x] **Task D**: Docs sync (`PROGRESS.md`, `docs/T3_MATCHER_DESIGN.md` for `folder_history.py`, `__main__.py`, `test_replay_planner.py`, Tasks A & B, and Decisions table).
  - [x] **Task E**: Close-out audit against all ten engineering standards (`0` `FIX NOW`, `2` `LEAVE`), `make check` passed (`837 passed, 8 deselected`, `96%` coverage), stopped at `"review the rules"` gate (`865c033` + audit commit).

---

## Phase V1: Testbed (Objective 1 VM Validation)

### Prompt V1-1: Plan and Gate

#### 1. Phase V1 Plan (V1-1 through V1-8)

Following `docs/V1_TESTBED_DESIGN.md` §5 (with precedence rules: `V1_TESTBED_DESIGN.md` governs process/prompts, `VM_TRACK_DESIGN.md` governs fault definitions):

##### Phase V1-1: Plan and Gate (Current Phase)
- **Goal**: Establish the comprehensive V1 plan, audit dependencies and VM installs, correct Decision 0010 wording, document Linux-only risks and open items, and define developer VM verification commands.
- **Files created/updated**:
  - `docs/decisions/0010-v1-working-model.md` (corrected network soak wording and snapshot isolation reasoning)
  - `PROGRESS.md` (V1 implementation plan, Linux-only risks, dependency list, open items, VM steps)
- **Tests written first**: None (documentation and planning phase only; no code).
- **Make targets added**: None.
- **Mac steps (Mac agent)**: Write documentation, verify strict repo contracts with `make check`, commit to branch `phase-V1-testbed`.
- **VM steps (developer runs, pastes output back)**:
  - Pull branch `phase-V1-testbed` in VM.
  - Verify environment: `python3 --version`, `systemctl is-active postgresql`, `df -h /`.
  - Optionally rename VM hostname from `mendrovn` to `mendro-vm` and take snapshot.
- **Done-when check**:
  - `PROGRESS.md` contains the full V1 plan, dependency list, and open items.
  - `docs/decisions/0010-v1-working-model.md` has the two wording corrections only.
  - `make check` passes cleanly on the Mac.
  - Plan and install list approved by developer before starting V1-2.

##### Phase V1-2: Skeleton and App Core
- **Goal**: Implement the testbed foundation package, unified settings object, database layer behind an abstract protocol with in-memory test double, shop CRUD endpoints, health check, and hot config reload.
- **Files created**:
  - `testbed/requirements.txt` (pinned dependencies: `fastapi`, `uvicorn`, `psycopg[binary]`, `pydantic`, `pyyaml`, `httpx`, `pytest`, `psutil`)
  - `testbed/__init__.py`
  - `testbed/settings.py` (frozen settings model: sandbox root, app paths, DB connection string, ports, reload interval)
  - `testbed/shopapp/__init__.py`
  - `testbed/shopapp/db.py` (`ShopDatabase` protocol, `PostgresShopDatabase` adapter, `InMemoryShopDatabase` fake)
  - `testbed/shopapp/models.py` (Pydantic models: `Product`, `Sale`, `SaleItem`, `HealthStatus`)
  - `testbed/shopapp/app.py` (FastAPI app factory, product/sale CRUD routes, `GET /health`, settings reload loop)
  - `testbed/tests/__init__.py`
  - `testbed/tests/test_settings.py`
  - `testbed/tests/test_shopapp_db.py`
  - `testbed/tests/test_shopapp_api.py`
  - `testbed/tests/test_config_reload.py`
- **Tests written first**:
  - `testbed/tests/test_settings.py`: tests sandbox root validation, path resolution strictly under sandbox root, rejection of paths outside root.
  - `testbed/tests/test_shopapp_db.py`: tests CRUD contract against `InMemoryShopDatabase` fake.
  - `testbed/tests/test_shopapp_api.py`: tests FastAPI endpoints (`GET /health`, product CRUD, sale creation) using httpx `AsyncClient` / `TestClient` with fake DB.
  - `testbed/tests/test_config_reload.py`: tests periodic reloading of `settings.yaml` without process restart.
- **Make targets added**:
  - `make testbed-test`: runs `pytest testbed/tests` (safe to run on Mac and VM).
- **Mac steps (Mac agent)**:
  - Write all code, settings, protocol, fake adapter, and unit tests.
  - Run `make testbed-test` and `make check` on Mac.
- **VM steps (developer runs, pastes output back)**:
  - Take snapshot in UTM.
  - `git pull` on `phase-V1-testbed`.
  - Create testbed virtual environment: `python3 -m venv ~/testbed-venv`.
  - Install dependencies: `~/testbed-venv/bin/pip install -r testbed/requirements.txt` (after developer approves pinned list).
  - Run `make testbed-test` in the VM.
  - Paste test results back.
- **Done-when check**:
  - `make testbed-test` passes on Mac and in VM.
  - FastAPI app starts and `GET /health` returns status code 200 with fake DB in tests.

##### Phase V1-3: The Defects
- **Goal**: Implement the five required defect behaviors in the shop app code, inert by default and activated via configuration or local admin endpoints.
- **Files created**:
  - `testbed/shopapp/defects.py` (inert defect implementations):
    - `disk_temp_files`: `GET /export` writes CSV exports into `/sandbox/app/tmp` without unlinking.
    - `disk_logs`: verbose logging mode writing rapid debug logs into `/sandbox/app/logs`.
    - `memory_leak`: `GET /report/{key}` stores cumulative payload in an unbounded in-memory dictionary.
    - `service_down`: tight retry loop with short delay and per-attempt failure logging when DB is disconnected.
    - `config_error`: background worker pool spinning when config interval is set to 0.
  - `testbed/shopapp/admin.py` (local-only admin endpoints to toggle defect flags and report state).
  - `testbed/tests/test_defects.py` (unit tests verifying each defect's activation, rate, and default inertness).
- **Tests written first**:
  - `testbed/tests/test_defects.py`:
    - Test `GET /export` writes CSV to configured temp dir and leaves files intact.
    - Test unbounded cache endpoint increases cache size monotonically on unique keys.
    - Test verbose logging flag routes debug messages to log file.
    - Test DB retry loop handles transient connection loss and logs retries without unhandled crash.
    - Test background worker loop spins when interval is 0 and sleeps when interval > 0.
    - Test all defects remain dormant under standard default configuration.
- **Make targets added**: None (covered by `make testbed-test`).
- **Mac steps (Mac agent)**:
  - Implement defects and admin endpoints behind configuration flags and protocols.
  - Run `make testbed-test` using pytest temporary directories on Mac.
- **VM steps (developer runs, pastes output back)**:
  - Take snapshot in UTM.
  - `git pull` on `phase-V1-testbed`.
  - Run `make testbed-test` in VM.
  - Paste test results back.
- **Done-when check**:
  - All defect unit tests pass on both Mac and VM.
  - Defects confirmed dormant by default and activated only when toggled.

##### Phase V1-4: Load Generator and Services
- **Goal**: Implement the seeded load generator, systemd service units for the app, load generator, and agent, and the restricted sudoers rule.
- **Files created**:
  - `testbed/load/__init__.py`
  - `testbed/load/generator.py` (seeded, reproducible traffic generator: steady mix of reads/writes/exports, cyclic rate variations, burst simulation).
  - `testbed/systemd/shopapp.service` (systemd unit: user `mendro`, uvicorn entrypoint, `MemoryMax=1G`).
  - `testbed/systemd/shopload.service` (systemd unit: user `mendro`, starts load generator against `http://127.0.0.1:8000`).
  - `testbed/systemd/mendro-agent.service` (systemd unit text for the Mendro agent daemon; created now, enabled in V2).
  - `testbed/sudoers/mendro-testbed` (sudoers text allowing user `mendro` passwordless `systemctl start|stop|restart|is-active` for only `shopapp.service`, `postgresql.service`, `shopload.service`, `mendro-agent.service`).
  - `testbed/tests/test_load_generator.py` (tests deterministic seeded traffic and rate controls).
  - `testbed/tests/test_systemd_units.py` (validates syntax, directive values, and security constraints of unit files and sudoers text).
- **Tests written first**:
  - `testbed/tests/test_load_generator.py`: verify traffic generator seed reproducibility, request ratio distributions, and burst pacing against a mock HTTP server.
  - `testbed/tests/test_systemd_units.py`: parse service units and sudoers file; verify no wildcard permissions, user is `mendro`, and only the 4 specified services are included.
- **Make targets added**:
  - `make testbed-load-smoke`: runs a 5-second synthetic load generator smoke test against a mock endpoint (safe for Mac).
- **Mac steps (Mac agent)**:
  - Write load generator, systemd unit files, sudoers file, and validation tests.
  - Run `make testbed-test` and `make testbed-load-smoke` on Mac.
- **VM steps (developer runs, pastes output back)**:
  - Take snapshot in UTM.
  - `git pull` on `phase-V1-testbed`.
  - Review and install sudoers file: `sudo visudo -cf testbed/sudoers/mendro-testbed && sudo cp testbed/sudoers/mendro-testbed /etc/sudoers.d/mendro-testbed`.
  - Install systemd units: `sudo cp testbed/systemd/*.service /etc/systemd/system/ && sudo systemctl daemon-reload`.
  - Start services: `sudo systemctl start shopapp.service shopload.service`.
  - Verify services: `systemctl is-active shopapp shopload postgresql`, verify `curl -f http://127.0.0.1:8000/health`, verify CPU is in baseline band (15-40%).
  - Paste status checks and CPU reading back.
- **Done-when check**:
  - `shopapp.service` and `shopload.service` active and healthy in VM.
  - Load generator sustains CPU within expected 15-40% band.

##### Phase V1-5: Sandbox and Reset
- **Goal**: Implement sandbox setup command printer (`make sandbox`), ballast generator, and idempotent reset routine (`make reset`) with pre-flight mount-point verification and baseline checks.
- **Files created**:
  - `testbed/scripts/sandbox.py` (`make sandbox` generator: prints exact `fallocate`, `mkfs.ext4`, fstab, and mount commands).
  - `testbed/scripts/ballast.py` (generates fixed ballast file in `/sandbox/ballast/` to establish ~50% initial disk usage).
  - `testbed/scripts/reset.py` (`make reset` routine: stops faults/load, cleans `/sandbox/app/tmp` and `/sandbox/app/logs`, restores `settings.yaml` from backup, restarts PostgreSQL and shopapp, restarts load, verifies baseline CPU/RAM/disk).
  - `testbed/tests/test_reset.py` (tests reset workflow against mock filesystem and mock service manager).
  - `testbed/tests/test_path_refusal.py` (proves all destructive/cleaning operations refuse to execute outside `/sandbox` or if `/sandbox` is not a mount point).
- **Tests written first**:
  - `testbed/tests/test_path_refusal.py`: verify that any attempt to target paths outside `/sandbox` raises `ValueError` / refuses; verify refusal if `/sandbox` is not an active mount point.
  - `testbed/tests/test_reset.py`: verify temp/log cleanup, config restoration from backup with SHA-256 validation, and baseline verification logic with simulated metrics.
- **Make targets added**:
  - `make sandbox`: prints exact commands to create and mount the 2 GB ext4 loopback image at `/sandbox` (does not execute them).
  - `make reset`: executes reset routine in VM; refuses immediately if `/sandbox` is not a mount point.
- **Mac steps (Mac agent)**:
  - Implement sandbox script, ballast script, reset script, path-refusal checks, and tests.
  - Run unit and path-refusal tests on Mac.
- **VM steps (developer runs, pastes output back)**:
  - Take snapshot in UTM.
  - `git pull` on `phase-V1-testbed`.
  - Run the printed sandbox creation commands once (allocate 2 GB image, `mkfs.ext4`, configure `/etc/fstab`, mount at `/sandbox`, set permissions, create directories).
  - Run ballast creation script to establish ~50% disk usage.
  - Run `make reset` twice to verify idempotency and baseline restoration.
  - Paste `findmnt /sandbox`, `df -h /sandbox`, and `make reset` outputs back.
- **Done-when check**:
  - `findmnt /sandbox` confirms ext4 loop mount.
  - `make reset` exits 0 and confirms baseline state.
  - Path-refusal tests pass on both Mac and VM.

##### Phase V1-6: Fault Scripts and Labels
- **Goal**: Implement the five fault injection scripts, CLI entrypoint, label writer, label contract tests, and make fault targets.
- **Files created**:
  - `docs/fault_label_schema.md` (label file contract specification).
  - `testbed/faults/__init__.py`
  - `testbed/faults/labels.py` (label writer producing `/var/lib/mendro-testbed/labels/<run_id>.json` with POSIX timestamps, `[onset_ts, end_ts)` half-open window).
  - `testbed/faults/disk_temp.py` (Fault 1: accelerated export generation without cleanup).
  - `testbed/faults/disk_logs.py` (Fault 2: verbose logging activation).
  - `testbed/faults/memory_leak.py` (Fault 3: unbounded report cache insertions).
  - `testbed/faults/service_down.py` (Fault 4: stop PostgreSQL service, trigger retry loop).
  - `testbed/faults/config_error.py` (Fault 5: backup `settings.yaml` with SHA-256, set worker interval to 0).
  - `testbed/faults/cli.py` (`python -m testbed.faults <fault> start|stop --mode realistic|accelerated`).
  - `testbed/tests/test_labels.py` (tests schema validation, serialization, required fields).
  - `testbed/tests/test_fault_contract.py` (testbed contract test against sample label JSON).
  - `backend/tests/detector/test_fault_label_contract.py` (mirror contract test on `mendro` side loading sample label without importing `testbed`).
- **Tests written first**:
  - `testbed/tests/test_labels.py`: tests label JSON schema, fields, half-open interval, mode validation.
  - `testbed/tests/test_fault_contract.py` and `backend/tests/detector/test_fault_label_contract.py`: independent contract validation asserting cross-system schema compatibility.
  - Unit tests for each fault script verifying state transitions, mutual exclusion (refusal if another fault is active), and clean termination.
- **Make targets added**:
  - `make fault-temp`: start accelerated `disk_temp_files` fault.
  - `make fault-logs`: start accelerated `disk_logs` fault.
  - `make fault-memory`: start accelerated `memory_leak` fault.
  - `make fault-db`: start `service_down` fault.
  - `make fault-config`: start `config_error` fault.
- **Mac steps (Mac agent)**:
  - Implement fault scripts, CLI, label writer, schema doc, and contract tests.
  - Run unit and contract tests on Mac.
- **VM steps (developer runs, pastes output back)**:
  - Take snapshot in UTM.
  - `git pull` on `phase-V1-testbed`.
  - For each fault: run `make fault-<name>`, verify label file in `/var/lib/mendro-testbed/labels/`, verify fault impact, run `make reset`, verify baseline restored.
  - Verify `make fault-temp` fills sandbox above 90% and `make reset` clears it.
  - Paste VM terminal output and label JSON files back.
- **Done-when check**:
  - Each fault starts, writes a valid label file, produces observable effect, and `make reset` returns system to baseline.
  - Contract tests pass on both sides without inter-package imports.

##### Phase V1-7: Signature Check
- **Goal**: Implement `make signature-check` runner to measure the real deltas of all five accelerated faults against pre-fault baselines and enforce minimum signature criteria.
- **Files created**:
  - `testbed/scripts/signature_check.py` (orchestrates 10-minute pre-fault baseline, triggers each fault in accelerated mode, measures mean and max deltas of CPU, RAM, disk, and growth rate, formats tabular summary, and verifies thresholds).
  - `testbed/tests/test_signature_check.py` (tests signature calculation math, threshold comparison, and output formatting using synthetic fixtures).
- **Tests written first**:
  - `testbed/tests/test_signature_check.py`: test metric delta math, minimum threshold assertions, tabular output formatting, and error reporting when thresholds are not met.
- **Make targets added**:
  - `make signature-check`: runs full signature verification across all five faults (VM only; refuses on Mac).
- **Mac steps (Mac agent)**:
  - Implement signature check orchestrator and tests.
  - Run unit tests on Mac.
- **VM steps (developer runs, pastes output back)**:
  - Take snapshot in UTM.
  - `git pull` on `phase-V1-testbed`.
  - Run `make signature-check`.
  - Paste full signature check table and output back into `PROGRESS.md`.
- **Done-when check**:
  - All five faults meet or exceed minimum signature thresholds in the VM.
  - Measured numbers recorded in `PROGRESS.md` labelled "from VM run, pasted by developer".

##### Phase V1-8: Close-out
- **Goal**: Execute standards audit across all 10 standards, verify manual remediation commands per fault, update documentation, create baseline snapshot, and request developer sign-off.
- **Files created/updated**:
  - `docs/V1_TESTBED_DESIGN.md` (record any final adjustments).
  - `PROGRESS.md` (record standards audit, measured signatures, manual fix results, V1 close-out summary).
- **Tests written first**: None (audit and verification phase).
- **Make targets added**: None.
- **Mac steps (Mac agent)**:
  - Conduct standards audit against the 10 engineering standards.
  - Document manual fix commands for each of the five faults.
  - Run full `make check` on Mac.
- **VM steps (developer runs, pastes output back)**:
  - Test each manual fix command once by hand in the VM (`clear_temp`, `rotate_logs`, `restart_application`, `restart_service`, `rollback_config`) to prove reversibility.
  - Run `make check` for `mendro` on the VM.
  - Take VM snapshot `testbed-ready`.
  - Confirm acceptance criteria and sign-off.
- **Done-when check**:
  - All acceptance criteria in `docs/V1_TESTBED_DESIGN.md` §7 pass.
  - Developer signs off, merges `phase-V1-testbed` to `main` with `--no-ff`, and tags `V1-done`.

---

#### 2. Linux-Only Risks and Interface Mitigation

| Linux Primitives | Untestable on Mac | Interface & Fake Mitigation Strategy |
|---|---|---|
| **Loop-mounted ext4 filesystem (`/sandbox`)** | Mac cannot create loop devices, format ext4, or mount loop images at `/sandbox`. Running destructive tests locally could risk host files. | - `make sandbox` only prints the shell commands; it never executes them.<br>- Path handling uses a unified `testbed.settings` object; all deletion/fill operations resolve targets against `settings.sandbox_root`.<br>- Destructive targets check `findmnt /sandbox` / `os.path.ismount('/sandbox')` and refuse immediately on Mac.<br>- Unit tests run in temporary pytest directories (`tmp_path`) with custom sandbox roots. |
| **systemd service units & sudoers** | macOS uses `launchd` and lacks `systemctl`. sudoers files cannot be tested directly on Darwin. | - Service operations are encapsulated behind a `ServiceManager` protocol (`start`, `stop`, `restart`, `is_active`).<br>- Mac tests use an `InMemoryServiceManager` test double recording unit transitions.<br>- Concrete `SystemdServiceManager` executes `subprocess.run(["systemctl", action, unit])` on Linux.<br>- Service unit files and sudoers text are statically validated on Mac using custom parsers to assert syntax, users, and tight privileges (only the 4 permitted units). |
| **PostgreSQL 16 system service** | Mac environment forbids running live services or local PostgreSQL daemons. | - Database access is abstracted behind a `ShopDatabase` protocol.<br>- App CRUD and defect behaviors are verified on Mac using `InMemoryShopDatabase`.<br>- Concrete `PostgresShopDatabase` (via `psycopg`) is tested in the VM during developer runs. |
| **Kernel/cgroup metric dynamics** | Systemd `MemoryMax` throttling, process CPU spikes, and Linux `/proc` stats behave differently from Darwin Mach kernels. | - Traffic and fault logic are decoupled from metric measurement.<br>- Signature calculation and threshold assertions in `signature_check.py` accept injected time-series data and are tested with synthetic fixtures on Mac.<br>- Real signature verification is executed strictly in the VM. |

---

#### 3. New Dependencies and System Installs for Phase V1

##### Python Dependencies (`testbed/requirements.txt` — to be pinned, testbed-only virtual environment)
*Note: Do not run any install now; versions will be pinned in V1-2 upon developer approval.*

1. **`fastapi`**
   - Exact command: `pip install fastapi`
   - Reason: Web framework providing routing, validation, and JSON serialization for shop CRUD, health, and defect endpoints.
2. **`uvicorn[standard]`**
   - Exact command: `pip install "uvicorn[standard]"`
   - Reason: Production-grade ASGI web server to execute the FastAPI shop application as a background service.
3. **`psycopg[binary]`**
   - Exact command: `pip install "psycopg[binary]"`
   - Reason: PostgreSQL database driver for Python enabling the shop app to execute relational queries against PostgreSQL 16.
4. **`pydantic`**
   - Exact command: `pip install pydantic`
   - Reason: Data modeling and schema validation for API request/response bodies, testbed settings, and label files.
5. **`pyyaml`**
   - Exact command: `pip install pyyaml`
   - Reason: YAML parser for reading, hot-reloading, and modifying `/sandbox/app/config/settings.yaml`.
6. **`httpx`**
   - Exact command: `pip install httpx`
   - Reason: HTTP client library used by the load generator to simulate client requests and by test suites for endpoint verification.
7. **`pytest`**
   - Exact command: `pip install pytest`
   - Reason: Test runner for executing testbed unit tests, contract tests, and path-refusal suites.
8. **`psutil`**
   - Exact command: `pip install psutil`
   - Reason: Reads CPU percentage, virtual memory, disk usage, and disk growth for `make reset` baseline verification and `make signature-check` without importing `mendro`.
   - *Design choice (psutil vs. collector smoke CLI)*: `psutil` is selected as the smaller, cleaner option. Running the collector smoke CLI as a subprocess would couple the testbed harness to `mendro` CLI flags and stdout/JSON formats, require invoking a different virtual environment from scripts, and create an unwanted execution dependency between the testbed harness and the agent core. Direct `psutil` library calls are self-contained, standard, and require zero external process management.

##### Mac Environment Status & Zero-Install Confirmation
- **Already installed in Mac `.venv/`**: `fastapi` (0.162.5), `uvicorn` (0.54.0), `pydantic` (2.14.3), `pyyaml` (6.0.3), `httpx` (0.28.1), `pytest` (9.2.0), `psutil` (7.2.2).
- **VM-only packages**: `psycopg[binary]` and live execution of `uvicorn`.
- **Confirmation**: No new package installation is needed on the Mac. All unit tests run against in-memory fakes (`InMemoryShopDatabase`) and in-process HTTP test clients (`httpx.AsyncClient` / FastAPI `TestClient`). Any test requiring concrete PostgreSQL/psycopg is marked for VM execution or imported lazily.

##### VM System Packages (Ubuntu 24.04 apt packages)
*Note: Checked in V0; no new system packages to install now.*

1. **`postgresql` & `postgresql-contrib`**
   - Exact command: `sudo apt-get install -y postgresql postgresql-contrib`
   - Reason: Already installed and active in V0 (version 16.15); provides relational database for shop transactions.
2. **`stress-ng`**
   - Exact command: `sudo apt-get install -y stress-ng`
   - Reason: Already installed in V0 (version 0.17.06); provides system stress generation capabilities if needed.
3. **`python3-venv`**
   - Exact command: `sudo apt-get install -y python3-venv`
   - Reason: Required on Ubuntu 24.04 to provision isolated testbed virtual environment (`~/testbed-venv`) if not pre-installed.

##### PostgreSQL Role and Database Setup (VM Developer Setup)
The developer runs these commands once in the VM to provision the role and database for `shopapp`. These commands are run directly by the developer and are strictly outside the sudoers file (`/etc/sudoers.d/mendro-testbed`):

```
sudo -u postgres createuser mendro
```

```
sudo -u postgres createdb -O mendro shopapp
```

```
sudo -u postgres psql -c "ALTER USER mendro WITH PASSWORD 'mendro';"
```

---

#### 4. Open Items Blocking Phase V1-2

1. **Supervisor Confirmation of Faults**:
   - Mr Nzou has not yet formally confirmed the five target faults (`disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`, `config_error`).
   - If the supervisor requests any change to this list, phases V1-3 and V1-6 must be updated before implementation.
2. **VM Hostname Rename (Optional)**:
   - The current VM hostname is `mendrovn`.
   - If the developer wishes to rename it to `mendro-vm`, this must be done now before V1-2, followed immediately by taking a fresh UTM snapshot (otherwise a snapshot restore will revert to `mendrovn`).

---

#### 5. VM Steps for the Developer (Phase V1-1)

Run the following commands in the VM terminal (`ssh mendro@192.168.64.2`):

```
cd ~/mendro
```

```
git fetch --all
```

```
git checkout phase-V1-testbed
```

```
git pull
```

```
python3 --version
```

```
systemctl is-active postgresql
```

```
df -h /
```

---

### Prompt V1-2a: Testbed Skeleton, Settings, and Sandbox Guard

#### Proposed Decision (for Developer Approval)
- **Proposed Decision**: V1-2a uses the existing repo virtual environment (`.venv`), and creation of a separate testbed virtual environment (`~/testbed-venv`) is deferred to V1-2b, when `psycopg` is first needed.

#### What Passed
1. **Testbed Settings (`testbed/settings.py`)**:
   - Implemented `TestbedSettings` frozen dataclass with `__test__ = False` to prevent pytest collection warnings.
   - Fields strictly restricted to `sandbox_root: Path = Path("/sandbox")` and `labels_dir: Path = Path("/var/lib/mendro-testbed/labels")`.
   - Derived properties built from `sandbox_root` matching `docs/V1_TESTBED_DESIGN.md` §4.2:
     - `app_dir`: `/sandbox/app`
     - `tmp_dir`: `/sandbox/app/tmp`
     - `logs_dir`: `/sandbox/app/logs`
     - `config_dir`: `/sandbox/app/config`
     - `config_file`: `/sandbox/app/config/settings.yaml`
     - `ballast_dir`: `/sandbox/ballast`
   - Loader `load_settings()` supporting environment overrides (`TESTBED_SANDBOX_ROOT`, `TESTBED_LABELS_DIR`).
2. **Sandbox Security Guard (`testbed/sandbox.py`)**:
   - Exception hierarchy: `SandboxError(Exception)`, `SandboxNotMounted(SandboxError)`, `SandboxViolation(SandboxError)`.
   - `SandboxGuard(root, is_mount=os.path.ismount)`:
     - `require_mounted()`: enforces that `root` exists and `is_mount(root)` is true; raises `SandboxNotMounted` with plain message `"Refusing to run: <root> is not a mount point. This command runs only in the VM."`
     - `resolve(path)`: resolves symlinks and parent directory components with `Path.resolve()`, checks containment with `Path.is_relative_to(resolved_root)` (rejecting string prefix tricks like `/sandbox2`), and allows the root itself.
     - Module-level factory `guard_from_settings(settings=None)`.
3. **Testbed Requirements (`testbed/requirements.txt`)**:
   - Pinned only packages already installed in the Mac virtual environment used by V1-2a:
     - `pytest==9.2.0` (with comment line above)
     - `hypothesis==6.170.15` (with comment line above)
4. **Testbed Test Suite (`testbed/tests/`)**:
   - Tests written first, verified failing, then passing (19 tests):
     - `test_settings.py`: defaults match V1 design, object is frozen, environment variable overrides work, derived paths follow `sandbox_root`.
     - `test_sandbox.py`: accepts file inside root and root itself, refuses outside paths, refuses `..` escapes, refuses symlinks pointing outside root, refuses symlink chains, refuses sibling folders starting with root name.
     - Hypothesis property test: invariant testing proving `resolve()` either raises `SandboxViolation` or returns a path strictly inside resolved root.
     - `require_mounted()` tests: raises on `is_mount=False`, passes on `is_mount=True` with existing root, raises on missing root, raises default guard on Mac (skipped if `/sandbox` exists and is mounted in VM).
     - `test_no_mendro_import.py`: scans all `.py` files under `testbed/` with `ast` and asserts 0 imports of or from `mendro`.
5. **Tooling & CI Integration (`Makefile`)**:
   - Added `testbed-test` target running `PYTHONPATH=. $(PYTEST) -v testbed/tests/`.
   - Extended `lint` to cover `testbed/` with `$(RUFF) check backend testbed` and `$(RUFF) format --check backend testbed`.
   - Extended `typecheck` with `--strict` to cover `testbed/` under `backend/pyproject.toml`.
6. **Verification**:
   - `make testbed-test`: 19 passed in 0.27s (zero warnings).
   - `make check`: PASSED (ruff clean, ruff format clean, mypy strict clean across 50 files, mypy full clean across 112 files, 13 arch contracts kept, 741 backend tests passed).

#### What Failed
- Nothing. All gates, linters, type checks, and tests passed.

#### What is Next
- Phase V1-2b: Shop application core (FastAPI app, PostgreSQL database layer behind interface with fake, product/sale CRUD endpoints, `/health`, settings hot reload).

#### VM Steps for the Developer (Phase V1-2a)
Marked: developer runs, pastes output back.

Run the following commands in the VM terminal (`ssh mendro@192.168.64.2`):

```
ssh mendro@192.168.64.2
```

```
cd ~/mendro
```

```
git fetch --all
```

```
git checkout phase-V1-testbed
```

```
git pull
```

```
source .venv/bin/activate
```

```
make testbed-test
```

*(Expected: all testbed tests pass in the VM. Nothing needs installing for V1-2a. The "default guard refuses on the Mac" test must be skipped or adjusted in the VM only if `/sandbox` exists there, and the skip reason must be printed.)*

---

### Prompt V1-2b: Shop App Core

#### Plan
- **Files created/updated**:
  - `docs/decisions/0011-shopapp-core.md` (decision record: cents money, lenient config parsing, `/health` reports not fails, lazy `psycopg` import); renumbered V2 criteria references to `0012` in `docs/VM_TRACK_DESIGN.md` and `docs/V1_TESTBED_DESIGN.md`.
  - `testbed/requirements-vm.txt` (`psycopg[binary]==3.2.3`, VM only).
  - `testbed/shopapp/__init__.py`, `models.py`, `db.py`, `memory_db.py`, `pg_db.py`, `schema.sql`, `config.py`, `app.py`.
  - `testbed/tests/conftest.py` (`FakeClock`, `config_dir`), `test_models.py`, `test_memory_db.py`, `test_pg_db.py`, `test_config.py`, `test_app.py`.
- **Tests written first**: model validation, in-memory DB CRUD/atomic sales/outage simulation, lazy `pg_db` import guard, `ConfigStore` rate-limited hot reload with last-good semantics, and FastAPI `TestClient` route + `/health` tests.
- **Commands**: `ruff check backend testbed`, `ruff format --check backend testbed`, `mypy` strict + full, `lint-imports`, `pytest -v testbed/tests/`, `pytest --cov=src/mendro --cov-report=term-missing tests/`.

#### Note on VM Virtual Environment
- `psycopg[binary]==3.2.3` is placed in `testbed/requirements-vm.txt` (VM-only). Mac tests use `InMemoryShopDatabase` and `TestClient`, so no Mac install was needed and separate VM `~/testbed-venv` provisioning remains deferred until PostgreSQL integration is exercised in the VM.

#### What Passed
1. **Models (`testbed/shopapp/models.py`)**:
   - Implemented frozen Pydantic models `ProductIn`, `Product`, `SaleItemIn`, `SaleItem`, `Sale` with integer-cent monetary fields and boundary constraints (`name` min length 1, `price_cents >= 0`, `stock >= 0`, `quantity >= 1`).
   - Verified in `testbed/tests/test_models.py` (14 tests passed).
2. **Database Interface, Fake, and PostgreSQL Adapter (`db.py`, `memory_db.py`, `pg_db.py`, `schema.sql`)**:
   - Defined `ShopDatabase` protocol and errors (`NotFoundError`, `InsufficientStockError`, `DatabaseUnavailableError`).
   - Implemented `InMemoryShopDatabase` with `set_available()` toggle and two-phase atomic `create_sale`.
   - Implemented `PostgresShopDatabase` with parameterised SQL, transactional `create_sale`, and lazy `import psycopg` inside `__init__` (never instantiated or run on Mac).
   - Added `schema.sql` (`products`, `sales`, `sale_items`, index) as text only.
   - Verified in `testbed/tests/test_memory_db.py` (20 tests passed) and `testbed/tests/test_pg_db.py` (2 tests passed).
3. **Config Store (`testbed/shopapp/config.py`, `testbed/tests/conftest.py`)**:
   - Defined `Clock` protocol, `FakeClock` test helper, frozen `AppConfig`, and `ConfigStore` with mtime/size-checked hot reload, clock rate-limiting, `yaml.safe_load`, lenient validation (accepts well-typed faulty values like `reload_interval_s=0` for V1-3), and last-good retention on missing/invalid files.
   - Verified in `testbed/tests/test_config.py` (12 tests passed).
4. **Shop Application Routes (`testbed/shopapp/app.py`)**:
   - Implemented `create_app(db, config_store, clock)` with CRUD routes for `/products` and `/sales`, `/health` (returns HTTP 200 `"ok"` or `"degraded"` with `db_ok`, `config_version`, `config_mtime`, `config_last_error`), HTTP middleware triggering rate-limited config reload, and exception handlers (`404`, `409`, `422`, `503`).
   - Verified in `testbed/tests/test_app.py` (22 tests passed).
5. **Verification**:
   - `ruff check backend testbed`: All checks passed.
   - `ruff format --check backend testbed`: 125 files already formatted.
   - `mypy --config-file backend/pyproject.toml --strict ... testbed`: Success: no issues found in 62 source files.
   - `mypy --config-file backend/pyproject.toml backend/src backend/tests testbed`: Success: no issues found in 124 source files.
   - `lint-imports` (`arch`): 13 contracts kept, 0 broken.
   - `pytest -v testbed/tests/`: **89 passed in 0.71s** (0 warnings).
   - `pytest --cov=src/mendro --cov-report=term-missing tests/`: **741 passed, 8 deselected in 294.07s** (98% coverage).
   - *(Note: `/usr/bin/make` failed on this Mac with the Xcode license prompt, so the exact `Makefile` target commands were run directly via `.venv/bin/`.)*

#### What Failed
- Nothing.

#### What is Next
- Phase V1-3: The five defects (`disk_temp_files` `/export`, `disk_logs` verbose logging, `memory_leak` `/report/{key}`, `service_down` DB retry loop, `config_error` worker loop) and local admin endpoints.

#### VM Steps for the Developer (Phase V1-2b)
Marked: developer runs, pastes output back.

Run the following commands in the VM terminal (`ssh mendro@192.168.64.2`):

```
cd ~/mendro
```

```
git fetch --all
```

```
git checkout phase-V1-testbed
```

```
git pull
```

```
source .venv/bin/activate
```

```
make testbed-test
```

*(Expected: all 89 testbed tests pass in the VM; `test_pg_db` passes without requiring `psycopg` installed yet.)*

---

### Prompt V1-2c: Fix-Up

#### Plan
1. Narrow the warning filter in `testbed/tests/test_app.py` to match only the exact `StarletteDeprecationWarning` message and category around `TestClient` import, and add a `pytest.warns` test proving unrelated `UserWarning`s pass through.
2. Replace `except Exception  # noqa: BLE001` in `testbed/shopapp/pg_db.py` with `except (self._psycopg.Error, OSError)` using the lazily imported `psycopg` module stored on the instance (plus optional `psycopg_module` parameter for injection).
3. Add unit tests in `testbed/tests/test_pg_db.py` exercising `ping()` against tiny fake modules (one whose `connect()` raises a fake `Error` subclass, one whose `connect()` succeeds) without a real database.
4. Update `docs/decisions/0011-shopapp-core.md` with one line noting the injected `psycopg_module` / narrowed `ping()` error handling.
5. Verify with `DEVELOPER_DIR=/Library/Developer/CommandLineTools make check` (or direct `.venv/bin` tools if Xcode blocks `make`) and commit one fix per commit on `phase-V1-testbed`.

#### What Passed
1. **Narrow Warning Filter (`testbed/tests/test_app.py`)**:
   - Replaced module-wide `UserWarning` filter with a `warnings.catch_warnings()` block scoped around `from starlette.testclient import TestClient`, matching `category=StarletteDeprecationWarning` and exact regex `^Using \`httpx\` with \`starlette\.testclient\` is deprecated; install \`httpx2\` instead\.$`.
   - Added `test_unrelated_user_warning_not_suppressed` using `pytest.warns(UserWarning, match="unrelated test warning")`.
2. **Scoped `pg_db.ping()` Error Handling (`testbed/shopapp/pg_db.py`, `testbed/tests/test_pg_db.py`, `docs/decisions/0011-shopapp-core.md`)**:
   - Added optional `psycopg_module: Any = None` parameter to `PostgresShopDatabase.__init__` and lazy `_connect()` helper; stored the psycopg module on `self._psycopg`.
   - Replaced `except Exception  # noqa: BLE001` in `ping()` with `except (self._psycopg.Error, OSError):` (resetting `self._conn = None` on error) and delegated `_ensure_available()` to `ping()`, removing duplicated `SELECT 1` / catch-all logic (+9 net lines in `pg_db.py`).
   - Added fake-module unit tests `test_pg_db_ping_returns_false_on_psycopg_error` and `test_pg_db_ping_returns_true_when_connect_succeeds` (no real database).
   - Updated `docs/decisions/0011-shopapp-core.md` with one line documenting `psycopg_module` injection and `(psycopg.Error, OSError)` handling.
3. **Verification**:
   - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make testbed-test`: **92 passed in 0.80s** (0 warnings).
   - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make check`: PASSED (`ruff check` clean, `ruff format --check` 125 files formatted, `mypy --strict` 62 files clean, `mypy` full 124 files clean, `arch` 13 contracts kept / 0 broken, `pytest` backend **741 passed, 8 deselected in 198.82s**, 98% coverage).

#### What Failed
- Nothing.

#### What is Next
- Developer runs `make testbed-test` in the VM (`phase-V1-testbed`), pastes output back, and signs off before Phase V1-3 (The Five Defects).

---

### Prompt V1-3: The Defects

#### Plan
1. **Files created/modified**:
   - `testbed/shopapp/faults.py` (`FaultFlags`: thread-safe in-memory store for `export_leak`, `unbounded_cache`, `verbose_logging`, `db_retry_loop`).
   - `testbed/shopapp/reports.py` (`ReportCache`: LRU bounded cache in healthy mode vs unbounded in fault mode).
   - `testbed/shopapp/workers.py` (`Worker`, `WorkerPool`, `Sleeper` protocol, `TimeSleeper`: CPU tick workload, spin vs sleep, safety clamp at 16).
   - `testbed/shopapp/config.py` (add `report_payload_kb: int = 1` to `AppConfig`).
   - `testbed/shopapp/app.py` (admin endpoints `/admin/faults`, `/export` CSV with sandbox cleanup, `/report/{key}`, request logging handler with teardown cleanup, and DB retry loop with bounded attempts and injected sleeper).
   - `testbed/tests/conftest.py` (add `FakeSleeper` fixture).
   - Test files: `test_faults.py`, `test_export.py`, `test_reports.py`, `test_logging.py`, `test_retry.py`, `test_workers.py`.
2. **Tests written first (TDD)**:
   - Prove all flags default False and defects inert by default.
   - Prove admin endpoints: host-based authentication (403 for non-allowed hosts), unknown flag 404, toggle works via GET/POST.
   - Prove export: healthy deletes file, fault leaves file, paths outside sandbox raise `SandboxViolation`.
   - Prove cache: healthy obeys LRU bound, fault grows monotonically with unique keys, hits return cached value.
   - Prove logging: healthy emits 1 line, fault emits 200 lines, log writes inside logs dir, no handler leaks on app teardown.
   - Prove DB retry: healthy returns 503 on 1st attempt, fault retries up to bounded max with log lines and `FakeSleeper` then 503, recovers if DB comes up mid-loop.
   - Prove workers: interval 0 spins (0 sleeps), interval > 0 sleeps, pool clamps at 16 workers, deterministic single start/stop test.
3. **Verification commands**:
   - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make testbed-test` (all pass, 0 warnings)
   - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make lint`
   - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make typecheck`
   - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make arch`
   - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make check` (backend count 741)
4. **Commits (one per concern)**:
   - `testbed: fault flags and local admin endpoints`
   - `testbed: export endpoint with sandbox cleanup and leak fault`
   - `testbed: report endpoint with bounded cache and memory leak fault`
   - `testbed: request logging with teardown cleanup and verbose fault`
   - `testbed: database retry loop with bounded attempts and fault`
   - `testbed: background worker pool with spin logic and safety clamp`
   - `docs: record V1-3 defects in PROGRESS.md`

#### What Passed
1. **Fault Flags and Local Admin Endpoints (`testbed/shopapp/faults.py`, `testbed/shopapp/app.py`, `testbed/tests/test_faults.py`)**:
   - Implemented thread-safe `FaultFlags` with flags `export_leak`, `unbounded_cache`, `verbose_logging`, `db_retry_loop`, all defaulting `False`.
   - Admin endpoints `GET /admin/faults` and `POST /admin/faults/{name}` restricted to injected `allowed_hosts` (default loopback / testclient); foreign clients receive 403, unknown flag returns 404.
   - Tested default inertness, toggles, and IP gating (8 unit tests).
2. **Export Endpoint with Sandbox Cleanup and Leak Fault (`testbed/shopapp/app.py`, `testbed/tests/test_export.py`)**:
   - `GET /export` writes sales CSV to `tmp_dir` within sandbox.
   - In healthy mode (`export_leak` off), file is unlinked immediately after reading response bytes; in fault mode (`export_leak` on), file is left intact.
   - All paths strictly resolved via `SandboxGuard.resolve`; paths outside sandbox raise `SandboxViolation`.
   - Tested cleanup on/off and sandbox bounds (4 unit tests).
3. **Report Endpoint with Bounded Cache and Memory Leak Fault (`testbed/shopapp/reports.py`, `testbed/shopapp/config.py`, `testbed/shopapp/app.py`, `testbed/tests/test_reports.py`)**:
   - Implemented `ReportCache` using `collections.OrderedDict` LRU cache.
   - In healthy mode (`unbounded_cache` off), enforces `max_entries` bound (default 100). In fault mode (`unbounded_cache` on), retains unlimited entries.
   - Config field `report_payload_kb` dynamically sized (default 1 KB).
   - Tested LRU eviction, unbounded growth, and cache hits (6 unit tests).
4. **Request Logging with Teardown Cleanup and Verbose Fault (`testbed/shopapp/app.py`, `testbed/tests/test_logging.py`)**:
   - Request logger writes `access.log` to `logs_dir`.
   - Healthy mode logs 1 line per request at INFO; fault mode (`verbose_logging` on) logs configurable burst (default 200 lines) with padding.
   - Handlers safely managed via FastAPI `lifespan` context to prevent handler leaks across tests; falls back cleanly to `logging.NullHandler` when `logs_dir` is omitted.
   - Tested single vs burst logging and lifespan handler cleanup (3 unit tests).
5. **Database Retry Loop with Bounded Attempts and Fault (`testbed/shopapp/workers.py`, `testbed/shopapp/app.py`, `testbed/tests/test_retry.py`, `testbed/tests/conftest.py`)**:
   - Wrapped data routes in `_with_db_retry`.
   - When database raises `DatabaseUnavailableError`: healthy mode immediately returns 503; fault mode (`db_retry_loop` on) retries up to bounded ceiling (5 attempts) with 0.05s delay via injected `Sleeper` protocol, logging each failed attempt, returning 503 if still down or recovering if DB returns mid-loop.
   - Tested zero-retry failure, bounded retry exhaustion with `FakeSleeper`, and mid-loop recovery (3 unit tests).
6. **Background Worker Pool with Spin Logic and Safety Clamp (`testbed/shopapp/workers.py`, `testbed/tests/test_workers.py`)**:
   - Implemented `Worker` with fixed CPU `tick()` workload and `WorkerPool` with configurable `count`, `interval_s`, and injected `Sleeper`.
   - Interval 0 spins with 0 sleeps; interval > 0 sleeps between ticks.
   - Safety cap clamps `count` to hard ceiling of 16 (`MAX_WORKERS`) and flags `clamped=True`.
   - `create_app` does not auto-start pool.
   - Tested tick workload, spin vs sleep counts, safety clamp, config reload updates, and deterministic thread start/stop joining cleanly within tight timeout (7 unit tests).
7. **Verification**:
   - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make testbed-test`: **123 passed in 1.16s** (0 warnings).
   - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make lint`: All checks passed, 134 files formatted.
   - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make typecheck`: Success in 71 strict files and 133 full files.
   - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make arch`: 13 contracts kept, 0 broken.

#### What Failed
- Nothing.

#### What is Next
- Developer runs `make testbed-test` in the VM on branch `phase-V1-testbed`, pastes output back, and signs off.
- Proceed to Phase V1-4 (Load Generator and Services).

---

### Prompt V1-4a: Load Generator (Mac only)

#### Plan

**Goal**: A seeded, deterministic load generator that drives the shop app only through HTTP.
The same code runs in tests (in-process TestClient adapter, fake clock and sleeper) and later
in the VM (real httpx against localhost). NOT in this prompt: systemd units, sudoers, running
it against a real server, CPU calibration, fault scripts, labels.

**Dependency**: `httpx==0.28.1` (already in Mac `.venv/`, pinned in `testbed/requirements.txt`).

**Files created**:
- `testbed/load/__init__.py` — package marker, no logic
- `testbed/load/profile.py` — `LoadProfile` frozen dataclass with all rate/mix/burst knobs
- `testbed/load/planner.py` — `LoadPlanner` pure logic (no I/O, no clock), `PlanResult`, `RequestSpec`
- `testbed/load/client.py` — `HttpClient` protocol, `TestClientAdapter`, `HttpxClient`
- `testbed/load/runner.py` — `LoadRunner` with setup/run/stop, `RunSummary`
- `testbed/load/__main__.py` — CLI entry point (import-safe, mount guard before client)
- `testbed/tests/test_load_profile.py` — validation boundary tests
- `testbed/tests/test_load_planner.py` — determinism, sine cycle, bursts, mix, unique keys, cap, no global random
- `testbed/tests/test_load_client.py` — MockTransport, loopback validation, scheme check, redirect, trust_env
- `testbed/tests/test_load_runner.py` — setup, run, stop, rejection/restock, errors, determinism
- `testbed/tests/test_load_e2e.py` — end-to-end in-process defect exercise tests
- `testbed/tests/test_load_boundary.py` — AST boundary scan (no shopapp/mendro imports from load)
- `testbed/tests/test_load_import_safety.py` — import safety (no side effects on import)
- `testbed/tests/test_load_cli.py` — CLI --help, missing --duration-s, non-loopback URL, mount guard

**Tests written first (TDD order)**:
1. `test_load_profile.py`: validation rejects negative rates, zero-sum weights, amplitude outside [0,1], max_requests_per_step <1
2. `test_load_planner.py`: seed determinism, sine cycle rate, bursts, mix proportions, unique report keys, per-step cap, no global random
3. `test_load_client.py`: MockTransport status/ok, connection error → status 0, loopback validation, redirect blocking, trust_env=False
4. `test_load_runner.py`: setup creates products, run determinism, no-bound raises, stop, rejection/restock, error counting
5. `test_load_e2e.py`: export leak OFF → 0 files, export leak ON → files grow; unbounded cache ON → cache grows
6. `test_load_boundary.py`: AST scan of testbed/load/ for shopapp/mendro imports
7. `test_load_import_safety.py`: importing modules has no side effects
8. `test_load_cli.py`: --help exits 0, missing --duration-s exits non-zero, non-loopback URL exits non-zero, mount guard refuses

**Verification commands**:
- `DEVELOPER_DIR=/Library/Developer/CommandLineTools make testbed-test` (all pass, 0 warnings)
- `DEVELOPER_DIR=/Library/Developer/CommandLineTools make lint`
- `DEVELOPER_DIR=/Library/Developer/CommandLineTools make typecheck`
- `DEVELOPER_DIR=/Library/Developer/CommandLineTools make arch`
- `DEVELOPER_DIR=/Library/Developer/CommandLineTools make check` (backend still 741)

**Commits (one per concern)**:
1. `testbed: load profile with validation` (profile.py, test_load_profile.py)
2. `testbed: load planner with deterministic planning` (planner.py, test_load_planner.py)
3. `testbed: HTTP client adapters with loopback safety` (client.py, test_load_client.py)
4. `testbed: load runner with setup/run/stop` (runner.py, test_load_runner.py)
5. `testbed: load CLI with mount guard` (__main__.py, test_load_cli.py)
6. `testbed: load end-to-end and boundary tests` (test_load_e2e.py, test_load_boundary.py, test_load_import_safety.py)
7. `docs: record V1-4a load generator in PROGRESS.md`

**VM calibration knobs** (not measured yet, for V1-4b VM session):
- `base_rps`: requests per second (target: CPU in 15–40% band)
- `export_per_min` / `weight_export`: export rate for disk faults
- `weight_report` / `report_unique_fraction`: report rate and unique-key fraction for memory leak
- `burst_probability_per_min`, `burst_multiplier`, `burst_duration_s`: burst parameters
- `max_requests_per_step`: per-step safety cap
- **No CPU figure has been measured yet**; all defaults are proposals only.

#### What Passed
1. **Dependency (`testbed/requirements.txt`)**: Pinned `httpx==0.28.1` (already installed in Mac `.venv/`, no `pip install` run).
2. **Load Profile (`testbed/load/profile.py`, `testbed/tests/test_load_profile.py`)**: Frozen `LoadProfile` validating non-negative rates, positive `cycle_period_s`, `cycle_amplitude` and `report_unique_fraction` in `[0, 1]`, `max_requests_per_step >= 1`, and positive-sum non-negative mix weights.
3. **Load Planner (`testbed/load/planner.py`, `testbed/tests/test_load_planner.py`)**: Pure logic (`LoadPlanner.plan(t_s, dt_s) -> PlanResult`) using a single `random.Random(profile.seed)` instance (verified via AST scan and monkeypatched `random.random`). Implements sine cycle, seeded bursts with `burst_duration_s` expiry, weighted mix, deterministic counter-based unique report keys + bounded hot keys, and per-step clamping.
4. **HTTP Client Adapters (`testbed/load/client.py`, `testbed/tests/test_load_client.py`)**: `HttpClient` protocol, `TestClientAdapter`, and `HttpxClient`. `HttpxClient` validates loopback URLs via `urllib.parse.urlparse` (rejects non-`http` schemes and non-loopback hosts including userinfo bypasses like `http://127.0.0.1@evil.example`), sets `trust_env=False` and `follow_redirects=False`, and converts `httpx.HTTPError` to `Response(status=0, ok=False)`.
5. **Load Runner (`testbed/load/runner.py`, `testbed/tests/test_load_runner.py`, `testbed/tests/test_load_e2e.py`)**: `LoadRunner` with `setup()` reading created product IDs from responses, `run(max_steps=..., max_duration_s=...)` requiring at least one bound, `stop()`, 409/422 expected rejection counting with next-step restock, 5xx/0 error counting without raising, and deterministic `RunSummary` + `RequestLog`. End-to-end in-process tests confirm `export_leak` and `unbounded_cache` toggled via `/admin/faults/*` grow temp files and cache entries while remaining bounded when OFF.
6. **CLI (`testbed/load/__main__.py`, `testbed/tests/test_load_cli.py`)**: Import-safe CLI (`python -m testbed.load --help` exits 0), requires `--duration-s`, checks `guard_from_settings().require_mounted()` BEFORE constructing `HttpxClient`, validates loopback URL, and installs `SIGINT`/`SIGTERM` handlers inside `main()` only.
7. **Boundary & Import Safety (`testbed/tests/test_load_boundary.py`, `testbed/tests/test_load_import_safety.py`, `testbed/tests/conftest.py`)**: Shared `build_load_profile` in `conftest.py`; AST boundary test proves `testbed/load/` imports nothing from `testbed.shopapp` or `mendro`; import-safety test proves importing `testbed.load` and `testbed.load.__main__` changes no signal handlers and starts no threads.
8. **Verification**:
   - `make testbed-test`: **187 passed in 7.69s** (0 warnings)
   - `make lint`: All checks passed, 148 files formatted
   - `make typecheck`: Success in 85 strict files and 147 full files
   - `make arch`: 13 contracts kept, 0 broken
   - `make check`: **741 passed, 8 deselected** in 191.46s (98% coverage)

#### What Failed
- Nothing.

#### What is Next
- V1-4b: VM systemd units (`shopapp.service`, `shopload.service`, `mendro-agent.service`) and sudoers file (`testbed/sudoers/mendro-testbed`), plus VM calibration of the load generator knobs.
- Label schema (`docs/fault_label_schema.md`) and fault scripts (V1-6).

#### VM Fault Signatures Table (for Phase V1-7)

| Defect / Fault | Mechanism | Accelerated Mode | Minimum Signature (V1-7) |
|---|---|---|---|
| `disk_temp_files` (`export_leak`) | `GET /export` at set rate, files not unlinked in `/sandbox/app/tmp` | ~1.5 disk pts/min (<2/min limit) | growth >=0.5 pts/min for 5 min, disk reaches 90% |
| `disk_logs` (`verbose_logging`) | Admin switch turns on verbose logging into `/sandbox/app/logs` | ~0.5 disk pts/min | growth >=0.2 pts/min for 5 min |
| `memory_leak` (`unbounded_cache`) | `GET /report/{key}` with unique keys, unbounded cache | ~+20 RAM pts in 15 min | system RAM up >=15 pts, capped by `MemoryMax` |
| `service_down` (`db_retry_loop`) | Stop `postgresql.service`, retry loop with short delay & failure log | n/a | CPU level changes by >=10 pts for >=60 s |
| `config_error` (`workers`) | `settings.yaml` interval set to 0, workers spin | n/a | CPU up >=30 pts |

---

### Prompt V1-6a: Fault Label Schema (Mac only)

#### Plan

**Goal**: Define the label contract between the testbed and the V2 comparison tool: a documented JSON schema, a shared example file, a validated `FaultLabel` Pydantic model, and an atomic, append-only `LabelStore`. NOT in this prompt: fault scripts, `make fault-*` targets, anything that starts/stops a fault, or the `mendro`-side loader.

**Files created**:
- `docs/fault_label_schema.md` — full specification of fields, `[onset_ts, end_ts)` half-open window, POSIX guest-clock timestamps, `end_ts: null` while running, `schema_version: 1`, allowed `fault_type` and `mode` values, immutability/no-delete rule, and cross-package contract-test approach.
- `docs/examples/fault_label_example.json` — one valid completed label shared as the contract file for V2.
- `testbed/faults/__init__.py` — docstring only, zero side effects on import.
- `testbed/faults/labels.py` — `FaultType` enum, `FaultMode` enum (or Literal), `Clock` protocol, frozen `FaultLabel` (`extra="forbid"`), and `LabelStore(labels_dir, clock)` with `start()`, `complete()`, `load()`, `list_runs()` (and zero delete methods or delete calls).
- `testbed/tests/test_labels.py` — unit, safety, atomicity, AST no-deletion, contract, and boundary tests.

**Tests written first (TDD)**:
1. Model validation: JSON round-trip, frozen check, rejects bad `schema_version`, unknown `fault_type`, unknown `mode`, bad `run_id` (empty, `../x`, `a/b`, `a.b`, >64 chars, spaces), non-finite `onset_ts`/`end_ts` (`nan`, `inf`), `end_ts <= onset_ts`, `bool` or `str` in `params`, extra fields.
2. Store safety (`tmp_path` + `FakeClock`): `start` writes `<run_id>.json` with `end_ts: null`; `start` twice with same `run_id` refused and first file unchanged; `complete` sets `end_ts` and preserves all other fields; `complete` twice refused; `complete` unknown run refused; `complete` with clock `<= onset_ts` refused; `load` validates and rejects corrupted/hand-edited bad file; `list_runs` returns sorted run IDs and ignores non-label/temp files; missing `labels_dir` raises; symlinked `labels_dir` or symlinked label file refused; traversal `run_id` never touches filesystem.
3. Atomicity: monkeypatch `os.replace` to raise on write and assert no label file and no stray temp file remains.
4. No deletion: AST scan of `testbed/faults/` confirms zero calls to `unlink`, `rmtree`, `remove`, `rmdir`, `truncate`, or `os.remove`.
5. Contract: loads `docs/examples/fault_label_example.json` with `FaultLabel`, verifies it validates and matches the field table and `fault_type` values in `docs/fault_label_schema.md`.
6. Boundary & import safety: `testbed/faults` imports nothing from `mendro`, `testbed.shopapp`, or `testbed.load`; importing has no side effects.

**Verification commands**:
- `DEVELOPER_DIR=/Library/Developer/CommandLineTools make testbed-test`
- `DEVELOPER_DIR=/Library/Developer/CommandLineTools make lint`
- `DEVELOPER_DIR=/Library/Developer/CommandLineTools make typecheck`
- `DEVELOPER_DIR=/Library/Developer/CommandLineTools make arch`
- `DEVELOPER_DIR=/Library/Developer/CommandLineTools make check`

**Commits (one per concern)**:
1. `docs: fault label schema and contract example` (`docs/fault_label_schema.md`, `docs/examples/fault_label_example.json`)
2. `testbed: FaultLabel model and validation tests` (`testbed/faults/__init__.py`, `testbed/faults/labels.py` model, `testbed/tests/test_labels.py`)
3. `testbed: atomic append-only LabelStore` (`testbed/faults/labels.py` store, `testbed/tests/test_labels.py`)
4. `docs: record V1-6a fault label schema in PROGRESS.md` (`PROGRESS.md`)

#### What Passed
1. **Schema Document & Example (`docs/fault_label_schema.md`, `docs/examples/fault_label_example.json`)**:
   - Comprehensive schema documentation detailing fields, half-open interval `[onset_ts, end_ts)`, POSIX seconds from guest clock, `end_ts: null` while running, `schema_version: 1`, allowed `fault_type` and `mode` values, append-only lifecycle, and the contract-testing approach where neither side imports the other.
   - Standard example file `docs/examples/fault_label_example.json` verified to match all field definitions and constraints.
2. **`FaultLabel` Model (`testbed/faults/labels.py`)**:
   - Frozen Pydantic model (`extra="forbid"`) with fields: `schema_version: Literal[1]`, `run_id: str` matching `^[A-Za-z0-9_-]{1,64}$`, `fault_type: FaultType` enum (`disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`, `config_error`), `mode: FaultMode` enum (`realistic`, `accelerated`), `onset_ts: float`, `end_ts: float | None = None`, `params: dict[str, int | float]`.
   - Strict validators: `schema_version` rejects bool, `run_id` rejects dots, slashes, spaces, or traversal strings, `onset_ts` and `end_ts` reject `nan`/`inf`, `end_ts` must be strictly greater than `onset_ts` when present, `params` strictly rejects bool/string values and non-finite floats.
3. **`LabelStore` (`testbed/faults/labels.py`)**:
   - Injected `labels_dir: Path` and `Clock` protocol.
   - Refuses if `labels_dir` is missing, not a directory, or a symlink.
   - `start(run_id, fault_type, mode, params) -> FaultLabel`: writes `<run_id>.json` with `end_ts: null`, refusing if run_id already exists.
   - `complete(run_id) -> FaultLabel`: updates `end_ts` from clock, refusing if run_id not found, if already completed, or if clock is not later than onset.
   - `load(run_id) -> FaultLabel`: loads and validates against `FaultLabel`.
   - `list_runs() -> list[str]`: returns sorted list of valid run IDs, ignoring temp files (`.run.*.tmp`), hidden files, and non-`.json` files.
   - Security invariants: resolved path must have `labels_dir.resolve()` as exact parent; traversal attempts fail before filesystem access; symlinked label files are rejected.
   - Atomic writes via `tempfile.NamedTemporaryFile` + `fsync` + `os.replace`; simulated `os.replace` failure leaves zero files and zero stray temp files.
   - Immutability: zero delete functions (`unlink`, `rmtree`, `remove`, `rmdir`, `truncate`, `os.remove`) across the package, verified by AST scan.
4. **Contract & Boundary Verification (`testbed/tests/test_labels.py`)**:
   - Contract test loads `docs/examples/fault_label_example.json` with `FaultLabel`, verifying valid structure, and parses `docs/fault_label_schema.md` tables asserting exact 1:1 match for field names and `fault_type` values.
   - AST boundary test verifies `testbed/faults` imports nothing from `mendro`, `testbed.shopapp`, or `testbed.load`.
   - Import safety verifies importing `testbed.faults` installs no signal handlers and starts no threads.
5. **Verification**:
   - `make testbed-test`: **231 passed in 8.08s** (0 warnings)
   - `make lint`: All checks passed, 151 files formatted
   - `make typecheck`: Success in 88 strict files and 150 full files
   - `make arch`: 13 contracts kept, 0 broken
   - `make check`: **741 passed, 8 deselected** in 173.26s (98% backend coverage)

#### What Failed
- Nothing.

#### What is Next
- V1-4b: Systemd service units (`shopapp.service`, `shopload.service`, `mendro-agent.service`) and sudoers configuration (`testbed/sudoers/mendro-testbed`) for VM deployment.
- V1-6b: Fault injection scripts (`testbed/faults/disk_temp.py`, `disk_logs.py`, `memory_leak.py`, `service_down.py`, `config_error.py`) and CLI entrypoint.

#### What V1-6b (Fault Scripts) Will Need From This Store
- `LabelStore.start(run_id, fault_type, mode, params)` called at fault start to write `<run_id>.json` with `end_ts: null` and exact fault parameters.
- `LabelStore.complete(run_id)` called on fault termination (or when `--max-duration` elapses) to record the stop timestamp.
- Default `labels_dir` sourced from `testbed.settings.load_settings().labels_dir` (`/var/lib/mendro-testbed/labels`), overrideable via `TESTBED_LABELS_DIR` environment variable.

#### What the V2 Mendro-Side Contract Test Must Read
- `docs/examples/fault_label_example.json` must be loaded by the `mendro` comparison tool (`backend/tests/detector/test_fault_label_contract.py`).
- The `mendro` test will validate the example against `mendro`'s own internal label reader model without importing `testbed` (neither package imports the other).
- Assertions: `schema_version == 1`, valid `run_id`, recognized `FaultType`, valid half-open interval `[onset_ts, end_ts)` where `end_ts > onset_ts`, and numeric `params`.

---

### Phase V1-Mac-Audit: Standards Audit and Checkpoint

#### Plan
1. Execute and document the 10 evidence checks across `testbed/` with real command outputs.
2. Audit `testbed/` against the 10 engineering standards and classify findings as FIX NOW or LEAVE.
3. Fix any finding classified FIX NOW with tests first, without weakening existing tests.
4. Verify all verification gates (`testbed-test`, `lint`, `typecheck`, `arch`, `check`).
5. Record the final Mac checkpoint and remaining VM deliverables in `PROGRESS.md`.

#### Part 1: Evidence Checks (Real Command Outputs)

1. **Deletion Code**:
   Command: `grep -rnE "unlink|rmtree|remove\(|os\.remove|rmdir|truncate" testbed/ --include="*.py"`
   - `testbed/shopapp/app.py:216:            resolved_path.unlink()` (Production code: healthy mode export cleanup targeting strictly the single file created for that request, resolved via `SandboxGuard.resolve`).
   - `testbed/faults/labels.py`: 0 hits (no deletion code in faults).
   - Test files (`testbed/tests/test_config.py:116`, `testbed/tests/test_labels.py:133`, `testbed/tests/test_labels.py:382` AST check for zero `.unlink`/`.rmdir`/`os.remove` in `testbed/faults/`).
   - Conclusion: PASS. Production deletion exists ONLY in the healthy-mode export cleanup.

2. **Retry Loop Bound**:
   - Constants: `DEFAULT_MAX_RETRY_ATTEMPTS = 5` and `DEFAULT_RETRY_DELAY_S = 0.05` in `testbed/shopapp/app.py`.
   - Test: `testbed/tests/test_retry.py::TestDatabaseRetryLoop::test_fault_bounded_attempts_with_sleeps_and_logs` proves it stops deterministically with `FakeSleeper` (`db.call_count == 5`, `sleeper.sleeps == [0.05, 0.05, 0.05, 0.05]`).
   - Conclusion: PASS.

3. **Worker Clamp and Config Leniency**:
   - Clamp: Applied in `testbed/shopapp/workers.py:100` (`self.count = max(1, min(background_workers, MAX_WORKERS))` where `MAX_WORKERS = 16`), not in `AppConfig`.
   - Leniency Test: `testbed/tests/test_config.py::TestConfigStoreLoad::test_faulty_but_well_typed_values_load` proves `background_workers: 8`, `reload_interval_s: 0.0`, and `report_interval_s: 0.0` load without error.
   - Conclusion: PASS.

4. **Admin Host Check**:
   - Test: `testbed/tests/test_faults.py::TestAdminEndpoints::test_admin_forbidden_from_unauthorized_host` proves client with IP `192.168.1.100` receives status code 403 on `/admin/faults` GET and POST.
   - Conclusion: PASS.

5. **Threads**:
   - Real threads: Zero background threads left running after any test.
   - Single real thread test: `testbed/tests/test_workers.py::TestWorkerPoolUnit::test_deterministic_single_start_and_stop_threads` starts 2 threads in a `WorkerPool` and cleanly joins them via `pool.stop(timeout_s=0.5)` with `pool.running_threads_count == 0`.
   - Conclusion: PASS.

6. **Healthy Defaults**:
   - Export: `testbed/tests/test_export.py::TestExportEndpoint::test_healthy_leaves_zero_files` proves 5 sequential `GET /export` requests leave `len(list(tmp_dir.glob("*.csv"))) == 0`.
   - Cache: `testbed/tests/test_reports.py::TestReportEndpoint::test_healthy_cache_never_exceeds_bound` proves 10 requests to unique keys keep cache bounded at `len(cache) == 3`.
   - Conclusion: PASS.

7. **Load Client Hardening**:
   - `testbed/load/client.py`: `HttpxClient` initializes `httpx.Client(trust_env=False, follow_redirects=False)` and calls `_validate_loopback_url(base_url)` using `urllib.parse.urlparse` to enforce scheme `http` and host in `{"127.0.0.1", "::1", "localhost"}`.
   - Guard order: `testbed/load/__main__.py` calls `guard = guard_from_settings(); guard.require_mounted()` at lines 62-67 BEFORE constructing `HttpxClient(args.base_url)` at line 84.
   - Conclusion: PASS.

8. **Host Independence**:
   - `TESTBED_SANDBOX_ROOT` and `require_mounted`: All tests use `monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(tmp_path))` or direct instantiation `SandboxGuard(tmp_path / "sandbox", ...)`.
   - `/sandbox` on Mac vs VM: `test_default_guard_refuses_on_mac_when_sandbox_not_mounted` skips cleanly if `/sandbox` exists and is a mount point (`os.path.ismount`), and asserts refusal otherwise. No test fails if `/sandbox` exists or is absent.
   - Conclusion: PASS.

9. **Label Store**:
   - Exclusive start: `testbed/faults/labels.py:173-174` checks `if target.exists(): raise FileExistsError(...)`.
   - Atomic write: `testbed/faults/labels.py:141-152` uses `tempfile.NamedTemporaryFile(dir=self._resolved_dir, prefix=f".{target.stem}.", suffix=".tmp")` followed by `tmp.flush()`, `os.fsync(tmp.fileno())`, and atomic `os.replace(tmp.name, target)`.
   - Conclusion: PASS.

10. **Defect-to-Fault-Signature Table**:
    - The mapping table for Phase V1-7 exists in `PROGRESS.md:741-750` detailing `disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`, and `config_error` mechanisms, accelerated modes, and minimum signature thresholds.
    - Conclusion: PASS.

#### Part 2: Standards Audit (testbed/ Package)

| # | Standard | Findings | Classification | Justification |
|---|---|---|---|---|
| 1 | DRY | `FakeClock`, `FakeSleeper`, `config_dir`, `build_load_profile` centralized in `testbed/tests/conftest.py`. No duplicate doubles. | LEAVE | Code is DRY; shared fixtures in one place. |
| 2 | KISS / YAGNI | All properties in `TestbedSettings` and `AppConfig` are used and required for sandbox isolation and fault runner. | LEAVE | Simple and focused; no speculative options. |
| 3 | SOLID | SRP: single responsibility per module. OCP/DIP: `Clock`, `LoadClient`, `DatabaseStore` protocols with injected fakes. LSP/ISP: minimal protocols. | LEAVE | Adheres strictly to SOLID principles. |
| 4 | Separation of Concerns | 0 production files import from `tests/`. 0 imports of `mendro` from `testbed/` (verified by AST tests). | LEAVE | Strict physical separation maintained. |
| 5 | Clean Architecture | Clear dependency direction: `testbed/faults` and `testbed/load` do not import `shopapp` or each other. Contract via schema JSON. | LEAVE | Clean boundaries intact. |
| 6 | Coupling & Cohesion | Highly cohesive domain modules (`shopapp`, `load`, `faults`); loose coupling via protocols and DI. | LEAVE | Decoupled cleanly. |
| 7 | Security by Design | Path resolution verified by `SandboxGuard.resolve`; symlinks rejected; loopback restricted URL and admin checks; atomic replace writes. | LEAVE | Secure by construction. |
| 8 | Design Patterns | Factory function `guard_from_settings()`, protocols for clocks and clients, atomic file writing pattern. | LEAVE | Idiomatic and consistent. |
| 9 | Testing Quality | All 231 tests pass deterministically in ~7.7s. Gap identified: `test_faulty_but_well_typed_values_load` lacked explicit `report_interval_s: 0` assertion. | **FIX NOW** | Fixed in `testbed/tests/test_config.py` with assertion that `report_interval_s: 0` loads cleanly. |
| 10 | Refactoring Safety | Mypy `--strict` passes with 0 errors across 150 files. No bare `except:`, 0 `except Exception:`. All `type: ignore` qualified with error codes. | LEAVE | Safe, typed, and fully covered. |

#### Fixes Applied
- **Commit `99b2699`**: `testbed: test that background_workers and report_interval_s 0 load` in `testbed/tests/test_config.py`.

#### Verification Gates Results (Mac)
- `make testbed-test`: **231 passed in 7.76s** (0 warnings).
- `make lint`: **All checks passed! 151 files already formatted.**
- `make typecheck`: **Success: no issues found in 150 source files** (`--strict` mode).
- `make arch`: **13 contracts kept, 0 broken.**
- `make check`: **741 passed, 8 deselected in 202.17s** (98% test coverage).

#### Mac Checkpoint Summary & Remaining VM Deliverables
All Mac-side implementation and auditing for Phase V1 (Testbed) is complete. The working tree is clean.

**Remaining Deliverables for the VM Session**:
1. **Phase V1-4b (VM Systemd & Sudoers)**:
   - `testbed/systemd/shopapp.service`, `testbed/systemd/shopload.service`, `testbed/systemd/mendro-agent.service`.
   - `testbed/sudoers/mendro-testbed` (least privilege for `mendro` service user).
2. **Phase V1-5 (Sandbox & Reset Scripts)**:
   - `testbed/scripts/create_sandbox.sh` (`make sandbox`).
   - `testbed/scripts/create_ballast.sh`.
   - `testbed/scripts/reset_sandbox.sh` (`make reset`).
3. **Phase V1-6b (Fault Scripts & Runner)**:
   - `testbed/faults/{disk_temp_files,disk_logs,memory_leak,service_down,config_error}.py`.
   - `testbed/faults/runner.py` / CLI entrypoint (`python -m testbed.faults`).
   - Make targets: `make fault-temp`, `make fault-logs`, `make fault-memory`, `make fault-db`, `make fault-config`.
4. **Phase V1-7 (Signature Check)**:
   - `testbed/scripts/signature_check.py` (`make signature-check`).
   - Automated baseline measurement and verification against VM Fault Signatures Table.
5. **Phase V1-8 (VM Close-Out)**:
   - Execution of standards audit in the VM.
   - Verification of manual remediation procedures per fault.
   - Final developer sign-off and UTM baseline snapshot.

---

### Phase V1-4b: Composition Root, Systemd Units, Sudoers Text, VM Runbook

#### Plan
- **Goal**: Produce everything the VM session needs to run the shop app and load generator as services, as TEXT plus tested code. Zero execution of services, database, systemd, or sudoers on Mac.
- **Files**:
  - `testbed/shopapp/__main__.py`: CLI entrypoint with `--host 127.0.0.1` and `--port` (1024-65535) validation; `SandboxGuard.require_mounted()` before building runtime; `build_runtime(settings, db, clock, sleeper)` pure factory function returning `tuple[FastAPI, WorkerPool]`; `PostgresShopDatabase` construction from peer DSN; lazy uvicorn import and execution; clean SIGINT/SIGTERM handlers and worker pool shutdown.
  - `testbed/requirements-vm.txt`: Add `uvicorn==0.54.0` pinned to version on Mac with one-line rationale.
  - `testbed/systemd/shopapp.service`: Hardened systemd unit running as `mendro` with `MemoryMax=1G`, `ReadWritePaths=/sandbox`, `ProtectSystem=strict`, `NoNewPrivileges=true`, no `[Install]`.
  - `testbed/systemd/shopload.service`: Hardened systemd unit running `testbed.load` with finite duration, `Requires=shopapp.service`, no `[Install]`.
  - `testbed/systemd/mendro-agent.service`: Stub unit marked with prominent "NOT READY: do not install or start before V2-3", no `[Install]`.
  - `testbed/sudoers/mendro-testbed`: Exactly 16 rules for `mendro` running `/usr/bin/systemctl {start,stop,restart,is-active}` against the 4 services, no wildcards, no shell access.
  - `docs/examples/settings.yaml`: Initial healthy application configuration.
  - `docs/runbooks/v1-4b-vm-steps.md`: Exact, copy-pasteable VM step-by-step instructions for developer.
- **Tests First**:
  - `testbed/tests/test_shopapp_main.py`: Test `__main__` import safety (no side effects, no uvicorn in sys.modules, signal unchanged); host and port validation; mount guard refusal before DB or uvicorn; `build_runtime` returns valid app and unstarted pool; DSN default and env override without logging/printing.
  - `testbed/tests/test_systemd_and_sudoers.py`: Text parser tests for all 3 unit files (User=mendro, no [Install], hardening flags, MemoryMax, finite duration, NOT READY comment); sudoers file parser (16 exact rules, no wildcards, no ALL); runbook validation (no `systemctl enable`, no trailing `#` comments, no mendro-agent installation).
- **Verification Commands**:
  - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make testbed-test`
  - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make lint`
  - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make typecheck`
  - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make arch`
  - `DEVELOPER_DIR=/Library/Developer/CommandLineTools make check`

---

### Phase V1-4c: Fix-up from Review

#### Plan
- **Goal**: Address all 6 review findings from V1-4b (tests first, then one commit per fix, Mac only).
- **Fixes**:
  1. `testbed/sudoers/mendro-testbed`: Change `(ALL)` to `(root)` and update `test_systemd_and_sudoers.py` to assert run-as is `(root)` and rule count is 16.
  2. `testbed/systemd/shopapp.service`: Increase `MemoryMax=3G` with comment explaining the 15% of 12 GB (~1.8 GB) memory_leak signature cap; update unit test to parse `MemoryMax` >= 2G.
  3. `testbed/shopapp/__main__.py`: Use `parse_args` instead of `parse_known_args`; catch `SystemExit` to return its code; support `--help` returning 0 before mount guard; test unknown flag and `--help` behavior.
  4. `testbed/shopapp/__main__.py`: Add `allowed_hosts` parameter to `build_runtime` defaulting to `{"127.0.0.1", "::1"}` (removing `"testclient"` and `"localhost"` from production defaults); update existing test to pass `"testclient"` explicitly and add test for default set.
  5. `testbed/faults/labels.py`: Make `LabelStore.start` create exclusively via temp file + `os.link(temp, target)` with temp cleanup so `FileExistsError` is atomic even if `exists()` is bypassed; preserve `os.replace` in `complete()` and keep the no-deletion AST test passing without weakening it.
  6. `docs/runbooks/v1-4b-vm-steps.md`: Update sudoers install (`sudo visudo -cf`, `sudo install -m 0440 -o root -g root`, `sudo visudo -cf`), add `sudo -n` verification rules (`shopapp.service` passes, `ssh` refused), use `sudo systemctl start shopload.service` and `vmstat 5 60` instead of direct run + `top -b -n 1`.
- **Verification**: `make testbed-test` (247 passed, 0 warnings), `make lint`, `make typecheck`, `make arch`, `make check`.
- **Outcome**: All 6 fixes committed individually (`d841061`, `e1afeda`, `4792ef3`, `928408b`, `29b2a72`, `e805f4c`). Working tree clean.

---

### Phase V1-4d: Load Summary Output and Calibration Runbook

#### Plan
- **Goal**: Print a deterministic, pasteable `key: value` load summary in `testbed/load`, return non-zero when error rate > 50%, expose `--tick-s`, and write the VM load calibration runbook (Mac only).
- **Files**:
  - `testbed/load/runner.py`: Add pure helpers `compute_error_rate(summary)` and `format_summary(summary)` returning stable `key: value` lines (`steps`, `total_sent`, `sent_by_kind`, `success_count`, `errors`, `expected_rejections`, `clamped_steps`, `error_rate`).
  - `testbed/load/__main__.py`: Print `format_summary(summary)`, exit non-zero if `compute_error_rate(summary) > 0.5`, and expose `--tick-s` (default `1.0`).
  - `docs/runbooks/v1-4d-load-calibration.md`: Copy-pasteable VM calibration sweep for rates `50`, `100`, `200` with `vmstat 5 24`, `/health` checks, 60 s cooldowns, and results table labelled `"VM output, pasted by developer"`.
  - `testbed/tests/test_load_cli.py`: Tests for `format_summary`, zero-sent error rate, `main()` exit code >50% vs <=50%, `--tick-s` wiring, and `v1-4d-load-calibration.md` runbook checks.
- **Verification**: `make testbed-test` (266 passed, 0 warnings), `make lint` (50 files formatted, all checks passed), `make typecheck` (49 files checked, no issues), `make arch` (13 kept, 0 broken), `make check` / backend tests (741 passed, 8 deselected).
- **Outcome**:
  - Pure functions `compute_error_rate(summary)` and `format_summary(summary)` in `testbed/load/runner.py`.
  - Added `--tick-s` CLI argument, summary output, and >50% error rate exit code 1 to `testbed/load/__main__.py`.
  - Created `docs/runbooks/v1-4d-load-calibration.md` with calibration sweep (50, 100, 200 rps), `vmstat 5 24`, health checks, 60s cooldowns, and VM output results table template.
  - Added 19 new tests in `testbed/tests/test_load_cli.py` (total 24 tests in module, total 266 in testbed suite). All pass.
  - Verification gates pass: testbed 266 passed, lint clean, typecheck clean, arch clean, backend 741 passed. Working tree clean.

---

### Phase V1-4e: Concurrent Load Runner and Re-calibration Runbook

#### Plan
- **Goal**: Implement concurrent request execution for `LoadRunner` via an injected `RequestExecutor` protocol, maintain strict plan-order tallying and determinism, expose `--workers` (1..8, default 4) and default `--tick-s` to 0.25 on the CLI, record Decision 0013, and provide `docs/runbooks/v1-4e-load-recalibration.md` (Mac only).
- **Files**:
  - `testbed/load/executor.py`: Define `FutureLike` and `RequestExecutor` protocols, `SyncExecutor` (runs inline, default for tests and single-worker), and `ThreadExecutor` (wraps `concurrent.futures.ThreadPoolExecutor`, worker range 1..8 validation).
  - `testbed/load/runner.py`: Add `executor` param to `LoadRunner` (default `SyncExecutor`); main thread plans, binds, and restocks; worker calls `client.request` returning `Response`; main collects results in plan order; late steps tracked when batch exceeds `tick_s`; sleep remainder; add `late_steps`, `workers`, `elapsed_s`, and `achieved_rps` to `RunSummary` and `format_summary`.
  - `testbed/load/__main__.py`: Add `--workers` (1..8, usage error on invalid), change `--tick-s` default to 0.25; construct `ThreadExecutor` after mount guard and loopback check; clean shutdown on exit.
  - `docs/decisions/0013-concurrent-load-runner.md`: Document concurrent runner decision, determinism scope (plan and summary deterministic, arrival order decoupled), VM saturation motivation (sequential runner saturated at ~27-31 req/s).
  - `docs/runbooks/v1-4e-load-recalibration.md`: VM recalibration runbook for rates 50, 100, 150 with `--workers 4`, `vmstat 5 24`, health checks, 60s cooldowns, and VM output results table.
  - `testbed/tests/test_load_concurrency.py` (and additions in `testbed/tests/test_load_cli.py`): Tests first for sync vs reversed order determinism, worker exception handling, late step pacing, no overlapping batches, ThreadExecutor validation & thread safety on import, CLI `--workers` rejection (0 and 9) before guard, CLI defaults, and format_summary additions.
- **Verification**: `make testbed-test`, `make lint`, `make typecheck`, `make arch`, `make check`.
- **Outcome**:
  - Defined `FutureLike` and `RequestExecutor` protocols, `SyncExecutor` (runs inline, default for tests and single-worker), and `ThreadExecutor` (wraps `concurrent.futures.ThreadPoolExecutor`, worker range 1..8 validation) in `testbed/load/executor.py`.
  - Updated `LoadRunner` in `testbed/load/runner.py` with injected executor, plan-order tallying in main thread, worker exception trapping to `Response(status=0, ok=False)`, step pacing against `tick_s`, late step tracking without sleep, and summary fields `late_steps`, `workers`, `elapsed_s`, and `achieved_rps`.
  - Added `--workers` (1..8, usage error on invalid values before mount guard) and changed default `--tick-s` to 0.25 in `testbed/load/__main__.py`.
  - Recorded architecture rationale and VM throughput motivation in `docs/decisions/0013-concurrent-load-runner.md`.
  - Added `docs/runbooks/v1-4e-load-recalibration.md` with recalibration sweep commands for 50, 100, 150 req/s with `--workers 4`, `vmstat 5 24`, health checks, 60s cooldowns, and VM output results table template.
  - Added 9 tests in `testbed/tests/test_load_concurrency.py` and 10 tests in `testbed/tests/test_load_cli.py` (total 285 tests in testbed suite). All pass.
  - Verification gates pass: testbed 285 passed (0 warnings), lint clean, typecheck clean, arch clean (13 kept, 0 broken), backend 741 passed. Working tree clean.

---

### Phase V1-5: Sandbox Scripts, Ballast and Reset

#### Plan
- **Goal**: Implement `make sandbox` command printer (single source of truth shared with the runbook), `ballast` disk-target tool, and `make reset` with pure planning, port/adapter separation, single-function sandboxed deletion, baseline band verification, and VM runbook (Mac only).
- **Files**:
  - `testbed/scripts/__init__.py`: Package marker (no import side effects, no `mendro` import).
  - `testbed/scripts/ports.py`: `ServiceControl`, `MetricsReader`, `Clock`, `Sleeper` protocols and unit allowlist (`shopapp.service`, `shopload.service`, `postgresql.service`).
  - `testbed/scripts/adapters.py`: `SystemdServiceControl` (argument-list `sudo -n /usr/bin/systemctl` only), `PsutilMetricsReader`, `SystemClock`, `SystemSleeper` (constructed only in `main()` after `SandboxGuard.require_mounted()`).
  - `testbed/scripts/sandbox.py`: Single source of truth for the 2 GB ext4 loopback sandbox commands (`make sandbox` prints, never runs).
  - `testbed/scripts/ballast.py`: Idempotent ballast file generator targeting 10–80% disk usage (default 50%) via `SandboxGuard.resolve`.
  - `testbed/scripts/baseline.py`: Frozen `BaselineBand` (proposed defaults from Decision 0014 calibration, marked "proposal, confirm in VM") and `verify_baseline` with injected `MetricsReader` and `Sleeper`.
  - `testbed/scripts/reset.py`: Pure `plan_reset(settings, listing)` returning frozen `ResetPlan`, `execute_reset` with single-function sandboxed deletion, `--seed`, `--dry-run`, and `main(argv)`.
  - `Makefile`: Add `sandbox`, `ballast`, `reset` targets.
  - `docs/runbooks/v1-5-sandbox-reset.md`: Developer VM runbook sharing exact sandbox commands from `sandbox.py`.
  - `testbed/tests/test_sandbox_commands.py`, `testbed/tests/test_ballast.py`, `testbed/tests/test_baseline.py`, `testbed/tests/test_reset.py`, `testbed/tests/test_scripts_boundary.py`.
- **Tests First**: Write failing tests for sandbox command printer, ballast calculation/idempotency/bounds, reset planning/symlinks/outside-sandbox refusal/hypothesis/execution order/AST single-deletion-function, baseline band/retries, CLI `--dry-run` and mount guard, and boundary imports.
- **Verification**: `testbed-test`, `lint`, `typecheck`, `arch`, `check` (backend 741).
- **Outcome (Mac)**:
  - Implemented `testbed/scripts/` (`__init__.py`, `ports.py`, `adapters.py`, `sandbox.py`, `ballast.py`, `baseline.py`, `reset.py`), added `sandbox`, `ballast`, `reset` targets to `Makefile`, and created `docs/runbooks/v1-5-sandbox-reset.md`.
  - `make sandbox` shares a single source of truth (`SANDBOX_COMMANDS`) with `docs/V1_TESTBED_DESIGN.md` and prints commands without executing.
  - `ballast` idempotently targets 10–80% disk usage (default 50%) via `SandboxGuard.resolve`.
  - `reset` uses pure `plan_reset`, executes through injected ports (`ServiceControl` allowlisted to `shopapp.service`, `shopload.service`, `postgresql.service` with argument-list `sudo -n /usr/bin/systemctl`), unlinks symlinks without following, and restricts all deletions to `_clear_directory_targets`.

---

### Phase V1-5b: Baseline Band from VM Measurement, Runbook Fix

#### Plan
- **Goal**: Update `BaselineBand` `ram_min` from `5.0` to `1.0` based on VM measurements (`4.00%` RAM, `27.83%`/`23.00%` CPU, `53.20%` disk), record `docs/decisions/0015-baseline-band.md`, fix `docs/runbooks/v1-5-sandbox-reset.md` section 4 so it never re-runs destructive sandbox creation commands (`fallocate`, `mkfs.ext4`, `fstab`, `mount`, `chown`), and record VM output in `PROGRESS.md` (Mac only).
- **Files**:
  - `testbed/tests/test_baseline.py`: Update RAM tests (`4.0%` in band, `0.5%` out of band).
  - `testbed/tests/test_sandbox_commands.py`: Assert `docs/runbooks/v1-5-sandbox-reset.md` has no `fallocate`, `mkfs.ext4`, or `fstab` command blocks, one command per block, no trailing `#` comments.
  - `testbed/scripts/baseline.py`: Set `ram_min = 1.0`, update comments to reflect VM confirmation/correction.
  - `docs/decisions/0015-baseline-band.md`: Record VM measurements (`VM output, pasted by developer`), band decision, and note re-check in V1-7.
  - `docs/runbooks/v1-5-sandbox-reset.md`: Replace section 4 with warning not to re-run creation commands, note that `make sandbox` only prints, and keep only `findmnt /sandbox` and `mkdir -p`.
  - `PROGRESS.md`: Record V1-5 VM results (`VM output, pasted by developer`) and next step (`V1-6b`).
- **Verification**: `testbed-test`, `lint`, `typecheck`, `arch`, `check` (backend 741).
- **Outcome (Mac + VM)**:
  - Updated `BaselineBand` `ram_min` from `5.0%` to `1.0%` (keeping `cpu_pct` `20.0%`–`32.0%` and `disk_pct` `40.0%`–`60.0%`), recorded in `docs/decisions/0015-baseline-band.md`.
  - Fixed `docs/runbooks/v1-5-sandbox-reset.md` section 4 to warn against re-running `fallocate`, `mkfs.ext4`, `/etc/fstab`, `mount`, or `chown` on the existing V1-4b sandbox (running only `findmnt /sandbox` and `mkdir -p`), and noted that `make sandbox` only prints.
  - **V1-5 VM Results** (`VM output, pasted by developer`):
    - `reset --seed`: seeded `settings.yaml.good`.
    - `make ballast` (target 50%): `df -h /sandbox` showed **54%** used (ext4 filesystem overhead).
    - Two `make reset` runs with load running:
      - Run 1: `cpu_pct` **27.83%**, `ram_pct` **4.00%**, `disk_pct` **53.20%**
      - Run 2: `cpu_pct` **23.00%**, `ram_pct` **4.00%**, `disk_pct` **53.20%**
    - Note: Two readings are few; baseline band will be re-checked during V1-7.
  - Next step: **V1-6b** (Fault Scripts and Labels).

---

### Phase V1-6b: Fault Scripts and `make fault-*`

#### Plan
- **Goal**: Implement five reversible fault scripts (`disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`, `config_error`) in accelerated mode, backed by injected ports/adapters, label lifecycle orchestration, CLI (`start`, `stop`, `run`), `Makefile` `fault-*` targets, and VM runbook (Mac only).
- **Files**:
  - `testbed/loopback.py` & `testbed/load/client.py`: Move loopback URL validation to shared `testbed/loopback.py` (behaviour-preserving).
  - `testbed/faults/ports.py`: `AdminPort`, `ConfigPort`, `Clock`, `Sleeper`, `ServiceControl` (reused from `testbed.scripts.ports`).
  - `testbed/faults/adapters.py`: `HttpxAdminPort` (`http://127.0.0.1:8000`, `trust_env=False`, `follow_redirects=False`), `SandboxConfigPort` (`SandboxGuard.resolve`, atomic temp-file + `os.replace`, SHA-256 `.bak`), `RealClock`, `build_real_adapters`.
  - `testbed/faults/faults.py`: One class per fault with idempotent `apply()` and `undo()`.
  - `testbed/faults/runner.py`: `start_fault`, `stop_active_fault`, `run_fault` (baseline check, single active fault guard, label start/complete, rollback on apply failure / `finally` / signal).
  - `testbed/faults/__main__.py`: CLI (`start`, `stop`, `run`, `--dry-run`, mount guard before adapter construction, signal handlers in `main()`).
  - `Makefile`: `fault-temp`, `fault-logs`, `fault-memory`, `fault-db`, `fault-config`, `fault-stop`.
  - `docs/runbooks/v1-6b-fault-scripts.md`: Developer VM runbook.
  - `testbed/tests/test_fault_scripts.py`: Tests first for all 5 faults, checksummed `.bak`, orchestration, CLI, `--dry-run`, mount guard, and boundary rules.
- **Tests First**: Write failing tests in `testbed/tests/test_fault_scripts.py`, show them failing, then implement.
- **Verification**: `testbed-test`, `lint`, `typecheck`, `arch`, `check` (backend 741).
- **Outcome (Mac)**:
  - Extracted `validate_loopback_url` to `testbed/loopback.py` and imported it from `testbed/load/client.py` and `testbed/faults/adapters.py`.
  - Implemented `testbed/faults/ports.py`, `adapters.py` (`HttpxAdminPort`, `SandboxConfigPort` with SHA-256 `.bak` and atomic `os.replace`, `RealClock`), `faults.py` (`DiskTempFilesFault`, `DiskLogsFault`, `MemoryLeakFault`, `ServiceDownFault`, `ConfigErrorFault`), `runner.py`, and `__main__.py` (`start`, `stop`, `run`, `--dry-run`, mount guard before adapter build, signal handlers in `main()`).
  - Added `fault-temp`, `fault-logs`, `fault-memory`, `fault-db`, `fault-config`, and `fault-stop` to `Makefile`, and created `docs/runbooks/v1-6b-fault-scripts.md`.
  - **V1-7 Finding (defects without accelerated rate knobs)**:
    - `disk_temp_files` (`export_leak`) and `disk_logs` (`verbose_logging`) are boolean admin flags only in `testbed/shopapp`; neither `shopapp` nor `testbed/load` exposes an accelerated rate/size knob for them (unlike `memory_leak` which has `report_payload_kb`, and `config_error` which has `background_workers`/`report_interval_s`). Recorded here without inventing knobs; will be measured against minimum signatures in **V1-7**.
  - Next step: **V1-7** (`make signature-check`), after running `docs/runbooks/v1-6b-fault-scripts.md` in the VM.

---

### Phase V1-6c: Fault Knobs from VM Measurements

#### Plan
- **Goal**: Add config-driven accelerated fault knobs (`cache_fill_kb_per_s`, `export_rows`, `TICK_WORK_ITERATIONS`) based on V1-6b VM measurements (`VM output, pasted by developer`), update `MemoryLeakFault` and `DiskTempFilesFault`, revise `config_error` minimum signature in design docs, and record `docs/decisions/0016-fault-knobs.md` (Mac only).
- **Files**:
  - `testbed/shopapp/config.py`: Add `cache_fill_kb_per_s: int = 0` and `export_rows: int = 100` (lenient, no range validation).
  - `testbed/shopapp/reports.py`: Add `MAX_FILL_KB = 1_500_000` and `CacheFiller` (clock-driven, bounded by `MAX_FILL_KB` with `clamped` flag).
  - `testbed/shopapp/workers.py`: Add `TICK_WORK_ITERATIONS = 10_000` (10x previous `1000`) and use it in `Worker.tick()`.
  - `testbed/shopapp/app.py`: Wire `CacheFiller.step(...)` in `_maybe_reload_config()` and `export_rows` in `GET /export`.
  - `testbed/faults/faults.py` & `testbed/faults/__main__.py`: Update `MemoryLeakFault` (`cache_fill_kb_per_s=2048`) and `DiskTempFilesFault` (`export_rows=400`, 4x default).
  - `docs/V1_TESTBED_DESIGN.md`, `docs/VM_TRACK_DESIGN.md`, `docs/decisions/0016-fault-knobs.md`.
  - `testbed/tests/test_fault_knobs.py`, `testbed/tests/test_fault_scripts.py`, `testbed/tests/test_workers.py`.
- **Tests First**: Write failing tests for new config fields, `CacheFiller` clock-driven fill and `MAX_FILL_KB` ceiling, healthy cache/export behaviour, `export_rows` in `/export`, `TICK_WORK_ITERATIONS` usage, and updated `MemoryLeakFault`/`DiskTempFilesFault` apply/undo.
- **Verification**: `testbed-test`, `lint`, `typecheck`, `arch`, `check` (backend 741).
- **Outcome (Mac)**:
  - **V1-6b VM Measurements** (`VM output, pasted by developer`):
    - `disk_temp_files`: ~0.4 disk points/min with `export_leak` on (target 1.5).
    - `disk_logs`: ~1.7 disk points/min, 106 MB in ~3 min (passes; faster than 0.5 target).
    - `memory_leak`: app RSS grew ~5.5 MB in ~3 min (~30 KB/s; target ~2 MB/s).
    - `service_down`: CPU fell from ~26% to ~2% busy (`db_ok: false`); passes (direction is down).
    - `config_error`: `background_workers: 8`, `report_interval_s: 0` gave ~+5 points CPU (one core ceiling under the GIL).
  - **Changes**:
    - Added `cache_fill_kb_per_s` (default `0`) and `export_rows` (default `100`) to `AppConfig` (lenient, hot-reloaded).
    - Added `CacheFiller` (capped at `MAX_FILL_KB = 1_500_000`) called from `_maybe_reload_config()`, and updated `MemoryLeakFault` to set `cache_fill_kb_per_s: 2048` (proposal, ~2 MB/s) instead of `report_payload_kb`.
    - Updated `/export` to write `export_rows` data rows, and updated `DiskTempFilesFault` to set `export_rows: 400` (proposal: `0.4 * 4 = 1.6` disk points/min vs 1.5 target, to be confirmed in V1-7).
    - Added `TICK_WORK_ITERATIONS = 10_000` (10x previous `1000`) to `Worker.tick()`, revised `config_error` minimum signature to `CPU up at least 15 points (single-core ceiling under the GIL; measured +5 with the current tick)` in `docs/V1_TESTBED_DESIGN.md` and `docs/VM_TRACK_DESIGN.md`, and recorded `docs/decisions/0016-fault-knobs.md`.
  - **What V1-7 (`make signature-check`) must measure for each fault**:
    - `disk_temp_files`: disk growth >= 0.5 points/min for 5 min (confirm `export_rows=400` reaches ~1.5 points/min and stays < 2.0 points/min) and disk reaches 90%.
    - `disk_logs`: disk growth >= 0.2 points/min for 5 min (confirm ~1.7 points/min).
    - `memory_leak`: system RAM up >= 15 points and leak capped by `MemoryMax` (confirm `cache_fill_kb_per_s=2048` achieves ~2 MB/s).
    - `service_down`: CPU level change >= 10 points for >= 60 s (confirm ~26% -> ~2% drop).
    - `config_error`: CPU up >= 15 points (confirm `TICK_WORK_ITERATIONS=10_000` reaches single-core ceiling).
  - Next step: **V1-7** (`make signature-check`).

---

### Phase V1-6d: Make the Fault Knobs Work

#### Plan
- **Goal**: Fix the three fault-knob gaps observed in the VM (`VM output, pasted by developer`): distinct 1 KB payloads in `CacheFiller`, `EXPORT_ROW_PAD_BYTES` (1024) row padding in `/export` with `export_rows=200` proposal, and live `WorkerPool.apply_config` (live interval read + dynamic worker thread scale-up/scale-down) (Mac only).
- **Files**:
  - `testbed/shopapp/reports.py`: Store distinct 1 KB `bytes` payload per entry in `CacheFiller`; allow `str | bytes` in `ReportCache`.
  - `testbed/shopapp/app.py`: Add `EXPORT_ROW_PAD_BYTES = 1024` and pad `/export` data rows to fixed width.
  - `testbed/faults/faults.py`: Update `DiskTempFilesFault` default `export_rows=200`.
  - `testbed/shopapp/workers.py`: Make `Worker.run_loop` read current interval via callable/float and make `WorkerPool.apply_config` dynamically start/stop worker threads with per-worker stop events and injectable `thread_factory`.
  - `docs/decisions/0016-fault-knobs.md` & `PROGRESS.md`: Record VM findings, V1-6d fixes, `export_rows=200` proposal arithmetic, and V1-7 measurement targets.
  - `testbed/tests/test_fault_knobs.py`, `testbed/tests/test_workers.py`, `testbed/tests/test_fault_scripts.py`: Tests first.
- **Tests First**: Write failing tests for distinct `CacheFiller` payload objects/total size, padded `/export` row size, `DiskTempFilesFault(export_rows=200)`, and live `WorkerPool` scaling/interval updates via `FakeSleeper` and fake `thread_factory`.
- **Verification**: `testbed-test`, `lint`, `typecheck`, `arch`, `check` (backend 741).
- **Outcome (Mac)**:
  - **V1-6d VM Findings** (`VM output, pasted by developer`):
    - `memory`: `cache_fill_kb_per_s: 2048` reached the app (`config_version: 2`), but RSS grew only ~270 KB/s because `CacheFiller` reused one shared `"X" * 1024` string.
    - `temp files`: `export_rows: 400` gave ~0.3 disk points/min because rows were ~25 bytes each.
    - `config error`: `workers: 8`, `interval: 0` raised CPU by nothing because `WorkerPool.start()` created threads once with startup count/interval and `apply_config()` only updated fields.
  - **Changes**:
    - `CacheFiller` (`testbed/shopapp/reports.py`): allocates a distinct 1 KB `bytes` object per entry, keeping `MAX_FILL_KB = 1_500_000` and `clamped`.
    - `/export` (`testbed/shopapp/app.py`, `testbed/faults/faults.py`): pads each data row to `EXPORT_ROW_PAD_BYTES = 1024` (~1 KB/row) and sets `DiskTempFilesFault` starting proposal to `export_rows: 200` (target ~1.5 disk points/min of 2 GB ≈ 30–50 MB/min; actual export call rate to be measured in V1-7).
    - `WorkerPool` (`testbed/shopapp/workers.py`): workers read the current interval on every loop iteration, and `apply_config()` dynamically starts extra threads or signals surplus ones to exit via per-worker stop events (clamped at `MAX_WORKERS = 16`). `TICK_WORK_ITERATIONS` kept unchanged at `10_000`.
  - **What V1-7 (`make signature-check`) must measure** (all numbers remain proposals):
    - `disk_temp_files`: actual `/export` call rate and disk growth (target ~1.5 points/min, min >= 0.5 points/min for 5 min, reach 90%).
    - `disk_logs`: confirm >= 0.2 points/min for 5 min.
    - `memory_leak`: confirm RSS growth ~2 MB/s with distinct 1 KB payloads, system RAM up >= 15 points, capped by `MemoryMax`.
    - `service_down`: confirm CPU drop >= 10 points for >= 60 s.
    - `config_error`: confirm live `WorkerPool` spin reaches >= +15 points CPU.
  - Next step: **V1-7** (`make signature-check`).

---

### Phase V1-7: Signature Check

#### Plan
- **Goal**: Implement `make signature-check` (`testbed/signature/`) to run each of the five faults in accelerated mode, measure effects against pre-onset baselines, enforce safety abort limits (disk > 85%, RAM > 60%), write `evaluation/signature_check.csv`, and exit non-zero on any failure/abort (Mac only).
- **Files**:
  - `testbed/faults/faults.py`: One-line update `DiskTempFilesFault` `export_rows` proposal `200 -> 300`.
  - `docs/V1_TESTBED_DESIGN.md`, `docs/VM_TRACK_DESIGN.md`, `docs/decisions/0016-fault-knobs.md`: Update `memory_leak` (10 points), `config_error` (CPU +10 OR cs down 5x), and `export_rows=300`.
  - `testbed/signature/__init__.py`, `minimums.py`, `ports.py`, `adapters.py`, `measure.py`, `runner.py`, `report.py`, `__main__.py`.
  - `Makefile`: Add `signature-check` target.
  - `docs/runbooks/v1-7-signature-check.md`: Developer VM runbook.
  - `testbed/tests/test_signature_check.py`, `testbed/tests/test_signature_boundary.py`, `testbed/tests/test_fault_scripts.py`.
- **Tests First**: Write failing tests for `measure`, `runner` (order, reset before/after, finally undo, safety abort >85% disk / >60% RAM, signal handler, baseline failure), `minimums`, `report`/CSV path refusal, CLI (`--dry-run`, mount guard, `--only`), and boundary/no-deletion AST checks.
- **Verification**: `testbed-test`, `lint`, `typecheck`, `arch`, `check` (backend 741).
- **Outcome (Mac)**:
  - Implemented `testbed/signature/` (`minimums.py`, `ports.py`, `adapters.py`, `measure.py`, `runner.py`, `report.py`, `__main__.py`), reusing `testbed.faults` start/stop and `testbed.scripts.reset` executor.
  - Updated `DiskTempFilesFault` `export_rows` proposal `200 -> 300` (VM measured ~1.0 disk points/min at 200), revised `memory_leak` (10 points) and `config_error` (CPU +10 OR cs down 5x) minimums in `docs/V1_TESTBED_DESIGN.md` and `docs/VM_TRACK_DESIGN.md`, added `signature-check` to `Makefile`, and created `docs/runbooks/v1-7-signature-check.md`.
  - **What V1-8 needs**:
    - Developer's VM output from `make signature-check` (table + `evaluation/signature_check.csv`, labelled `VM output, pasted by developer`) confirming all five faults meet their minimums.
    - Manual fix commands per fault run once by hand in the VM, standards audit, snapshot `testbed-ready`, developer sign-off, merge `--no-ff` to `main`, and tag `V1-done`.
  - Next step: **V1-8** (after running `docs/runbooks/v1-7-signature-check.md` in the VM).

---

### Phase V1-8: Close-Out

#### Plan
- **Goal**: Close out Phase V1 on Mac: forward `$(ARGS)` in `Makefile` `signature-check`, record V1-7 signature results and findings in `docs/decisions/0017-v1-signature-results.md`, write `docs/runbooks/v1-8-manual-fixes.md` for developer VM hand-testing, and complete the 10-point standards audit, deletion/catch-all audit, VM close-out checklist, and merge instructions in `PROGRESS.md` (Mac only).
- **Files**:
  - `Makefile` & `docs/runbooks/v1-7-signature-check.md`: Forward `$(ARGS)` in `signature-check` and document `make signature-check ARGS=--dry-run`.
  - `docs/decisions/0017-v1-signature-results.md`: Record VM signature results (`VM output, pasted by developer`), confirmed minimums, limitations, and the two findings (`config_error` detector visibility; `memory_leak` narrow margin + RAM feature dependency).
  - `docs/runbooks/v1-8-manual-fixes.md`: Developer VM runbook for hand-testing all five planned manual fixes (`clear_temp`, `rotate_logs`, `restart_application`, `restart_service`, `rollback_config`) with undo steps and results table template.
  - `PROGRESS.md`: Record V1 status, VM close-out checklist, open items, exact merge/tag commands, standards audit table, catch-all `except` list, and production deletion site list.
- **Verification**: `testbed-test`, `lint`, `typecheck`, `arch`, `check` (backend 741), deletion grep over `testbed/`, clean `git status`.
- **Outcome (Mac)**:
  - Updated `Makefile` `signature-check` target to forward `$(ARGS)` (verified by reading `Makefile`; no pre-existing Makefile test) and documented `make signature-check ARGS=--dry-run` in `docs/runbooks/v1-7-signature-check.md`.
  - Recorded V1-7 signature results (`VM output, pasted by developer`), confirmed minimums, limitations, and findings (`config_error` invisible in `cpu_pct` alone; `memory_leak` narrow +10.75 margin) in `docs/decisions/0017-v1-signature-results.md`.
  - Created `docs/runbooks/v1-8-manual-fixes.md` for developer VM verification of all five manual fixes (`clear_temp`, `rotate_logs`, `restart_application`, `restart_service`, `rollback_config`) with undo steps and results table template.
  - **V1 Status**:
    - **Done**: All V1 Mac code, tests (`374` testbed tests, `741` backend tests), and VM sandbox/ballast/reset/fault/signature-check runs completed (`5/5` faults PASS in `make signature-check`).
    - **VM Close-Out Still Needed**: Run manual fixes (`docs/runbooks/v1-8-manual-fixes.md`), run `make testbed-test` and `make check` in the VM, take snapshot `testbed-ready`, sign off, merge, and tag.
    - **Open Items**: Supervisor confirmation of the five faults is done; reference-numbering fixes in project documents remain; Windows is out of scope.
    - **Merge & Tag Commands (after developer sign-off)**:
      ```
      git checkout main
      git merge --no-ff phase-V1-testbed
      git tag V1-done
      ```
  - **Standards Audit (`testbed/`)**:

    | # | Standard | Status | Note |
    |---|---|---|---|
    | 1 | No duplicated logic | **LEAVE** | Shared `testbed/loopback.py`, `testbed/faults/runner.py`, and `testbed/scripts/reset.py` reused without copies. |
    | 2 | Smallest design | **LEAVE** | Each package (`shopapp`, `load`, `faults`, `scripts`, `signature`) holds only V1-required code. |
    | 3 | One class, one job | **LEAVE** | Separate ports, adapters, faults, planner, measurement, and reporting modules. |
    | 4 | Dependencies point inward | **LEAVE** | Core/pure modules depend only on `Protocol` ports; adapters constructed only in `main()`. |
    | 5 | No shell strings | **LEAVE** | `SystemdServiceControl` uses `["sudo", "-n", "/usr/bin/systemctl", verb, unit]` with `shell=False`. |
    | 6 | No bare `except` | **LEAVE** | Zero bare `except:` clauses; 4 `except Exception` sites documented below. |
    | 7 | Least privilege | **LEAVE** | Restricted sudoers, `SandboxGuard.require_mounted()` + `resolve()`, unit allowlist, loopback-only HTTP. |
    | 8 | Tests check behaviour, never weakened | **LEAVE** | All 374 testbed tests and AST boundary/no-deletion guards pass unweakened. |
    | 9 | `make arch` passes | **LEAVE** | `import-linter` reports 13 kept, 0 broken; `testbed` never imports `mendro`. |
    | 10 | Single deletion path & no import side effects | **LEAVE** | Deletion confined to `_clear_directory_targets` and healthy `/export` cleanup; import tests pass. |

  - **Catch-all `except` Inventory (`testbed/`)**:
    - `testbed/faults/runner.py:75` (`except Exception:`): rolls back partial fault activation (`fault.undo()`) and completes the label (`store.complete(run_id)`) before re-raising.
    - `testbed/load/runner.py:128` (`except Exception:`): counts request/step errors in load generator stats instead of crashing the load loop.
    - `testbed/load/runner.py:209` (`except Exception:`): catches worker future exceptions in concurrent batch execution and records an error sample.
    - `testbed/load/executor.py:49` (`except Exception as exc:`): records unexpected request errors as `RequestOutcome(ok=False, error=str(exc))` so load continues cleanly.
  - **Production Deletion Sites (`testbed/`)**:
    - `testbed/scripts/reset.py` (`_clear_directory_targets`, lines 121, 129, 133, 135, 136): sole reset deletion function; validates direct children of `tmp_dir`/`logs_dir` via `SandboxGuard.resolve`, unlinks symlinks without traversal, preserves parent dirs.
    - `testbed/shopapp/app.py:241` (`resolved_path.unlink()`): healthy `/export` temp-file cleanup when `export_leak` is off, resolved via `SandboxGuard.resolve`.

---

### Phase V1-4f: Record Calibration and Set Unit Defaults

#### Plan
- **Goal**: Update `shopload.service` unit defaults to calibrated VM settings (`--base-rps 50 --workers 4 --max-requests-per-step 1000 --duration-s 3600`), document calibration in `docs/decisions/0014-load-calibration.md`, update unit tests first, and record open testbed notes in `PROGRESS.md` (Mac only).
- **Files**:
  - `testbed/tests/test_systemd_and_sudoers.py`: Update unit tests to assert `--workers 4`, `--max-requests-per-step 1000`, `--base-rps 50`, finite duration, and decision 0014 reference in `shopload.service`.
  - `testbed/systemd/shopload.service`: Update `ExecStart` command and calibration comments referencing Decision 0014.
  - `docs/decisions/0014-load-calibration.md`: Record sequential vs concurrent VM benchmark results, calibration decision (nominal 50, workers 4, ~26% CPU), and architectural caveats.
  - `PROGRESS.md`: Update status, outcome, open testbed notes, and next phase (V1-5 Sandbox and Reset).
- **Verification**: `make testbed-test`, `make lint`, `make typecheck`, `make arch`, `make check`.
- **Outcome**:
  - `testbed/systemd/shopload.service` updated to VM-calibrated defaults: `ExecStart` set to `/home/mendro/mendro/.venv/bin/python -m testbed.load --base-url http://127.0.0.1:8000 --seed 1 --base-rps 50 --workers 4 --max-requests-per-step 1000 --duration-s 3600`, referencing Decision 0014.
  - `testbed/tests/test_systemd_and_sudoers.py` unit tests updated to assert `--workers 4`, `--max-requests-per-step 1000`, `--base-rps 50`, finite duration, and Decision 0014 reference.
  - Recorded VM benchmark measurements, rationale for nominal 50 with 4 workers (~26% CPU utilization in 15–40% target band), and architectural caveats in `docs/decisions/0014-load-calibration.md`.
  - Open Testbed Notes recorded:
    1. Achieved throughput plateau: Achieved rate does not track nominal rate above 50 rps (19.61 req/s at 50 rps vs 17.68 req/s at 100 rps) due to application/DB latency constraints.
    2. Connection overhead: Per-request CPU cost is relatively high, likely due to creating a new PostgreSQL connection per request. This overhead is accepted for simulation without adding pooling complexity.
    3. Export traffic: Export request frequency is governed by mix weight in `LoadProfile`, not strictly `export_per_min`.
  - Next step: Phase V1-5 Sandbox and Reset (`make sandbox`, ballast script, `make reset`, and path-refusal tests).
  - Verification gates pass: testbed 285 passed (0 warnings), lint clean, typecheck clean, arch clean (13 kept, 0 broken), backend 741 passed. Working tree clean.

---

## Phase T2: Detector

### Prompt D2 Summary: Contracts, Settings, Features, Limits, and Arch

#### What Passed
1. **Detector Settings (`backend/src/mendro/config/settings.py`)**:
   - Implemented `DetectorSettings` frozen Pydantic model with design defaults:
     `n_estimators=200`, `seed=42`, `lower_percentile=99.0`, `upper_percentile=99.9`,
     `persistence_m=3`, `persistence_n=5`, `clear_samples=5`, `max_gap_s=30.0`, `min_train_samples=1000`,
     `train_window_s=86400.0`, `exclusion_margin_s=300.0`, `retrain_check_interval_s=300.0`,
     `retrain_interval_s=3600.0`.
   - Comprehensive validation rules enforced with clear error messages:
     `n_estimators >= 1`, `0 < lower_percentile < upper_percentile < 100`, `1 <= persistence_m <= persistence_n`,
     `clear_samples >= 1`, `max_gap_s > 0`, `min_train_samples >= 100`, `train_window_s > 0`,
     `exclusion_margin_s >= 0`, `retrain_check_interval_s > 0`, `retrain_check_interval_s <= retrain_interval_s`.
   - `config_warnings(sample_interval_s: float) -> list[str]` emitting operational warnings if `max_gap_s <= sample_interval_s`
     or if `train_window_s` cannot hold `min_train_samples` at the sample interval.
   - Wired `settings.detector` in application `Settings`.
   - Tested in `tests/config/test_detector_settings.py` (45 tests passing).
2. **Detector Types (`backend/src/mendro/detector/types.py`)**:
   - `DetectionLevel`: `IntEnum` with `NORMAL=0`, `LOWER=1`, `UPPER=2` (ordered, `max()` works, matching migration 2 column values).
   - Enums: `DetectionMode` (`COLD_START`, `MODEL`), `DetectionSource` (`NONE`, `MODEL`, `LIMIT`), `EventType` (`OPENED`, `READY_FOR_PLANNING`, `CLEARED`).
   - `IncidentEvent`: frozen Pydantic model (`type`, `seq >= 1`, `timestamp` finite float).
   - `Detection`: frozen Pydantic model (`timestamp`, `score: float | None`, `level`, `source`, `mode`, `events`, `incident_open`).
     Enforces strict validation: finite scores when present, `mode=COLD_START` requires `score is None`, `mode=MODEL` requires finite score,
     `level=NORMAL` requires `source=NONE`, and `level > NORMAL` requires `source in (MODEL, LIMIT)`.
   - Tested in `tests/detector/test_types.py` (30 tests passing).
3. **Detector Ports & Fakes (`backend/src/mendro/detector/ports.py`, `backend/src/mendro/detector/fakes.py`)**:
   - `@runtime_checkable` `TrainingSource` protocol defining `training_window(since: float, exclude_flagged: bool = True) -> list[Sample]`.
   - `@runtime_checkable` `ScoreSink` protocol defining `write_detection(timestamp: float, score: float | None, level: DetectionLevel) -> None`.
   - Reusable test doubles: `InMemoryTrainingSource` and `RecordingScoreSink`.
   - Tested in `tests/detector/test_ports.py` (4 tests passing).
4. **Feature Extraction (`backend/src/mendro/detector/features.py`)**:
   - `FEATURE_NAMES`: exact tuple `("cpu_pct", "ram_pct", "disk_pct", "disk_growth_pct_per_min", "net_kbps")`.
   - `to_features(sample)` reads directly by name and verifies finite values.
   - `to_matrix(samples)` stacks samples into `np.ndarray` of shape `(n, 5)` float64, returning shape `(0, 5)` on empty input.
   - Tested in `tests/detector/test_features.py` (20 tests passing).
5. **Fixed Limits (`backend/src/mendro/detector/limits.py`)**:
   - `FixedLimits`: frozen Pydantic model with strictly positive finite bounds (`cpu_pct`, `ram_pct`, `disk_pct`, `disk_growth_pct_per_min`).
   - `FixedLimits.from_thresholds(thresholds)` classmethod validating against `_REQUIRED_KEYS` and rejecting unknown or missing keys.
   - `level(sample) -> DetectionLevel`: returns `UPPER` if any metric is at or above its limit, else `NORMAL` (signed growth protects falling disks).
   - Hypothesis property test (`derandomize=True`, `deadline=None`) proving monotonicity and binary `NORMAL` / `UPPER` output.
   - Tested in `tests/detector/test_limits.py` (19 tests passing).
6. **Architecture Contracts & Tooling (`backend/pyproject.toml`, `Makefile`)**:
   - Added `Detector independence` contract forbidding `mendro.detector` from importing collector, storage, verifier, planners, matcher, explain, api, notify, executor, evidence.
   - Updated `Collector independence` and `Storage independence` contracts to also forbid `mendro.detector`.
   - Added `No model serialization` contract (confirmed 0 existing imports of `pickle`, `joblib`, or `shelve`).
   - Added `APScheduler isolation` contract allowing only `mendro.collector.service` to import `apscheduler`.
   - Extended `Makefile` `typecheck` target so `mypy --strict` covers `backend/src/mendro/detector/`.
   - Demonstrated contract enforcement via deliberate violation test (`mendro.detector.limits` temporarily importing `SqliteSampleRepository` failed with `Detector independence BROKEN` and cleanly reverted).
   - Added `test_detector_has_no_dependencies_on_forbidden_mendro_layers` in `tests/test_arch.py`.
   - `make arch` passes: 10 contracts analyzed (64 files, 136 dependencies), **10 kept, 0 broken**.
7. **Verification & Coverage**:
   - `make check`: PASSED (Ruff clean, Ruff format clean, Mypy strict clean across 26 source files, Mypy backend clean across 67 source files, 10 arch contracts kept, 435 tests passed).
   - Line coverage: `detector/` at **100%** line coverage across all files; `config/settings.py` new code at 100% line coverage (overall backend 98%).

#### What Failed
- Nothing. All gates, linters, strict type checks, architecture contracts, and unit/property tests passed cleanly.

#### What is Next
- Prompt D3: Synthetic data generator (`backend/src/mendro/detector/synthetic.py`) with seeded normal load and five fault shapes with labels.

---

### Prompt D3 Summary: Synthetic Data Generator

#### What Passed
1. **Synthetic Generator (`backend/src/mendro/detector/synthetic.py`)**:
   - `SyntheticConfig`: frozen Pydantic model (`seed`, `interval_s`, `growth_window_s`, `start_ts`).
     Defaults sourced from `CollectorSettings()` for interval and growth window (single source of truth).
     Validation: `interval_s > 0`, `growth_window_s >= 3 * interval_s`, finite values.
   - `FaultLabel`: frozen model (`fault_type`, `onset_ts`, `end_ts`), half-open `[onset_ts, end_ts)`.
     Rejects `FaultType.UNKNOWN`, non-finite timestamps, and `end_ts <= onset_ts`.
   - `LabelledSeries`: frozen model (`samples: list[Sample]`, `label: FaultLabel | None`).
   - `generate_normal(n_samples, config)` → `list[Sample]`: seeded normal load with
     CPU (mean 25, daily sine cycle, AR(1) noise φ=0.9 sd=3, rare bursts),
     RAM (mean-reverting walk around 48), disk (start 55, slow drift), net (log-normal median 150, rare spikes).
   - `generate_faulty(fault_type, n_samples, onset_index, duration_samples, config)` → `LabelledSeries`:
     applies one of five fault transforms to base arrays, then recomputes growth.
   - Five fault transforms in `TRANSFORMS` dict (no if/elif chain):
     `disk_temp_files` (0.6 %/min ramp), `disk_logs` (0.12 %/min ramp),
     `memory_leak` (0.25 %/min RAM climb), `service_down` (CPU×0.15, net×0.1),
     `config_error` (CPU+45).
   - Seven independent child RNG streams via `SeedSequence.spawn(7)` for prefix stability.
   - Growth rate computed as trailing difference over `growth_window_s`.
   - All named constants exported for test assertions.
2. **Tests (`backend/tests/detector/test_synthetic.py`)** — 44 tests:
   - Config and label validation (defaults, frozen, invalid intervals, bad windows, unknown fault, non-finite timestamps).
   - Input validation errors (`n_samples < 1`, negative onset, bad duration, window overflow).
   - Determinism and seed sensitivity (identical seeds → identical output, different seeds → different output).
   - Timestamps increase by exact interval from start_ts.
   - Sample validity (all finite, clamped to [0,100] for percentages, non-negative net_kbps, flags False).
   - Normal sanity (loose bounds on means and ranges for 20K samples).
   - Prefix stability (first 1000 of a 5000-sample run equal a 1000-sample run, same seed).
   - Fault shape invariance outside the injection window (before onset and after onset+duration+growth_window).
   - Exact fault effect tests for all five shapes (disk ramp rate, logs slower than temp, RAM climb, service down multipliers, config error addition).
   - Cap enforcement on long ramps (disk ≤ 99, RAM ≤ 99).
   - Hypothesis property test (`derandomize=True`, `deadline=None`): arbitrary seeds, fault types, and window positions always produce valid labelled output.
3. **Verification & Coverage**:
   - `make check`: PASSED (Ruff clean, format clean, mypy strict 27 source files, mypy backend 69 files, 10 arch contracts kept, **479 tests passed**, 7 deselected).
   - `synthetic.py`: **99%** line coverage (184 stmts, 2 miss on SyntheticConfig validation edge branches).
   - Overall backend: **98%** coverage.
4. **Generation Timing**:
   - `generate_normal(120_960)` (7 sim-days at 5 s): **~0.7 s**.
   - `generate_faulty(120_960)`: **~0.75 s**.
5. **Design Doc Update**:
   - Added "As built (D3)" paragraph to `docs/DETECTOR_DESIGN.md` section 12.1 listing exact constants, the half-open label window, seven independent RNG streams, and generation timing.

#### What Failed
- Nothing. All gates, linters, strict type checks, architecture contracts, and unit/property tests passed cleanly.

#### What is Next
- Prompt D4: Model and thresholds (`thresholds.py`, `model.py`: `ModelBundle`, `fit_bundle`, `score_sample`, percentile calculation).

---

### Prompt D4 Summary: Model and Thresholds

#### What Passed
1. **Thresholds (`backend/src/mendro/detector/thresholds.py`)**:
   - `calculate_thresholds(scores, lower_pct, upper_pct) -> tuple[float, float]`:
     Computes percentiles using linear interpolation (numpy default).
     Validates bounds `0 < lower_pct < upper_pct < 100` and finite values.
     Rejects empty input, non-finite scores, and non-finite calculated thresholds.
     Enforces strict `upper > lower` rule, rejecting constant datasets where thresholds coincide.
   - Tested in `backend/tests/detector/test_thresholds.py` (22 tests, including Hypothesis property test, 100% line coverage).
2. **Model Bundle and Scoring (`backend/src/mendro/detector/model.py`)**:
   - `ModelBundle`: Frozen Pydantic model (`forest`, `lower`, `upper`, `trained_at`, `n_samples`).
     Forest object is opaque (`Any` type annotation), preventing sklearn types from leaking into public signatures.
     Validates non-None forest, finite thresholds with `upper > lower`, finite timestamp, and `n_samples >= 1`.
     Convenience methods `score_sample` and `sample_to_level`.
   - `fit_bundle(samples, settings, trained_at=None, clock=None) -> ModelBundle`:
     Trains `IsolationForest(n_estimators=settings.n_estimators, random_state=settings.seed, n_jobs=1, contamination="auto")`.
     Enforces sample floor `len(samples) >= settings.min_train_samples`.
     Rejects constant-feature datasets (`np.all(np.ptp(matrix, axis=0) == 0.0)`).
     Calculates in-sample thresholds from training scores via `calculate_thresholds`.
     Supports injected `Clock` or explicit `trained_at` timestamp.
   - `score_sample(bundle, sample) -> float`:
     Returns negated decision function (`-decision_function(x)`), ensuring higher scores indicate more anomalous readings.
   - `score_samples(bundle, samples) -> np.ndarray`:
     Vectorised batch scoring returning 1D float64 array of shape `(len(samples),)`.
   - `score_to_level(score, lower, upper) -> DetectionLevel`:
     Strict mapping: `UPPER` if `score > upper`, `LOWER` if `score > lower`, else `NORMAL`.
   - `sample_to_level(bundle, sample, limits, score=None) -> tuple[DetectionLevel, DetectionSource]`:
     Enforces policy hard floor: `level = max(model_level, limit_level)`.
     When limits are breached (`limit_level == UPPER`), level is `UPPER` and source is `LIMIT`.
     Ties at `UPPER` are broken in favor of `LIMIT`.
     Level `NORMAL` strictly maps to source `NONE`.
   - Tested in `backend/tests/detector/test_model.py` (25 tests, 100% line coverage):
     - Determinism: same seed produces bit-for-bit identical thresholds and scores; different seed produces different results.
     - Outlier sensitivity: samples from all 5 fault shapes score higher than held-out normal median score.
     - Hard floor enforcement and tie-breaking verified for all level combinations.
     - Concurrency: thread-safe bundle reference swapping verified across 4 reader threads with zero torn state.
     - Hypothesis property test verifying monotonicity of `score_to_level`.
3. **Architecture Contracts (`backend/pyproject.toml`, `backend/tests/test_arch.py`)**:
   - Added `Sklearn isolation` contract (`include_external_packages = true`): forbids any mendro module from importing `sklearn`, with `ignore_imports = ["mendro.detector.model -> sklearn"]`.
   - Extended `test_arch.py` with `test_sklearn_only_imported_by_detector_model` and added `thresholds`, `model`, `synthetic` to detector contract test.
   - `make arch` passes: 11 contracts analyzed (68 files, 159 dependencies), **11 kept, 0 broken**.
4. **Verification & Coverage**:
   - `make check`: PASSED (Ruff clean, format clean, mypy strict clean across 29 source files, mypy backend clean across 73 source files, 11 arch contracts kept, **527 tests passed**, 7 deselected).
   - Line coverage: `thresholds.py` at **100%**, `model.py` at **100%**, overall backend at **98%**.

#### What Failed
- Nothing. All gates, linters, strict type checks, architecture contracts, and unit/property tests passed cleanly.

#### What is Next
- Prompt D5: Persistence window and incident tracker (`backend/src/mendro/detector/persistence.py`, `backend/src/mendro/detector/tracker.py`, with Hypothesis property tests).

---

### Prompt D5 Summary: Persistence Window and Incident Tracker

#### What Passed
1. **Persistence Window (`backend/src/mendro/detector/persistence.py`)**:
   - `PersistenceWindow(m: int, n: int)`: standard library only, pure counter.
   - Validation: `1 <= m <= n` enforced, rejecting non-integers, booleans, `m < 1`, and `n < m`.
   - `update(is_upper: bool) -> bool`: appends flag, retains last `n` samples, returns True when at least `m` held flags are True.
   - `reset() -> None`: clears window.
   - Read-only properties `size` (flags held) and `upper_count` (number of True flags).
   - Tested in `backend/tests/detector/test_persistence.py` (21 tests, 100% line coverage).
2. **Incident Tracker (`backend/src/mendro/detector/tracker.py`)**:
   - `IncidentTracker(persistence_m: int, persistence_n: int, clear_samples: int, max_gap_s: float)`:
     pure, deterministic state machine tracking `IDLE` / `OPEN` states and emitting lifecycle events (`OPENED`, `READY_FOR_PLANNING`, `CLEARED`).
   - Single convenience constructor `from_settings(settings: DetectorSettings) -> IncidentTracker`.
   - Validation: `clear_samples >= 1`, `max_gap_s > 0` and finite, `1 <= m <= n`.
   - Non-finite timestamp raises `ValueError` and leaves internal state unchanged.
   - Discontinuity: `timestamp - previous > max_gap_s` or `timestamp <= previous` resets window and clear counter, while preserving incident state, sequence counter, and ready flag.
   - Idle transition: level above `NORMAL` increments `seq`, emits `OPENED`, enters `OPEN` state, resets window/counter, and records opening sample. `NORMAL` sample while idle is a no-op.
   - Open transitions: records every sample in the window (is_upper = `level == UPPER`).
     - If `NORMAL`: increments `clear_count`; if `clear_count >= clear_samples` emits `CLEARED`, transitions to `IDLE`, resets window/counter, and clears ready flag.
     - If `LOWER` or `UPPER`: resets `clear_count` to 0.
     - If open and not ready, and window has at least `m` uppers: emits `READY_FOR_PLANNING` once and sets ready flag.
   - All events carry current `seq` and sample `timestamp`.
   - Read-only properties: `incident_open`, `seq`, `ready`, `last_timestamp`.
   - Documented as not thread-safe by design (invoked sequentially by Detector D6). Full states and rules docstring table included.
   - Tested in `backend/tests/detector/test_tracker.py` (36 tests, 100% line coverage):
     - All 9 exact table-driven scenarios (a through i).
     - Gaps and discontinuities (gap > max_gap_s resets window, mid-clear reset, idle gap, boundary gap == max_gap_s is not a gap, backwards/repeated timestamps behave as gaps, ready persists across gap).
     - Hypothesis property-based tests (`derandomize=True, deadline=None`): lifecycle sequence invariants, all-normal stream silence, ready invariants without gaps, cleared requiring consecutive normals.
     - Differential oracle testing against `NaiveReferenceTracker`: proven bit-for-bit equivalence on arbitrary sequences without gaps.
3. **Shared Test Helper (`backend/tests/conftest.py`)**:
   - `feed(tracker, levels, start=0.0, step=5.0)` returning `list[tuple[int, IncidentEvent]]`.
4. **Detector Design Document (`docs/DETECTOR_DESIGN.md`)**:
   - Added section 8 "As built (D5)" note documenting gap handling for backwards/repeated timestamps, window recording of all samples since opening, and event co-occurrence rules.
5. **Verification & Coverage**:
   - `make check`: PASSED (Ruff clean, format clean, mypy strict clean across 31 source files, mypy backend clean across 77 source files, 11 arch contracts kept, **584 tests passed**, 7 deselected).
   - Line coverage: `persistence.py` at **100%**, `tracker.py` at **100%**, overall backend at **99%**.

#### What Failed
- Nothing. All gates, linters, strict type checks, architecture contracts, and unit/property tests passed cleanly.

#### What is Next
- Prompt D6: Detector and DetectorFlags (`backend/src/mendro/detector/detector.py`, `backend/src/mendro/detector/flags.py`).

---

### Prompt D6 Summary: Detector Orchestration and Flags

#### What Passed
1. **Scorer Protocol and Fakes (`backend/src/mendro/detector/ports.py`, `backend/src/mendro/detector/thresholds.py`, `backend/src/mendro/detector/fakes.py`, `backend/src/mendro/detector/model.py`)**:
   - `Thresholds`: frozen Pydantic model with finite `lower` and `upper` where `upper > lower` strictly.
   - `ModelError`: exception raised when an anomaly scorer cannot produce a finite score.
   - `Scorer`: `@runtime_checkable` protocol with `score_sample(sample) -> float`, `@property thresholds -> Thresholds`, `@property trained_at -> float`.
   - `ModelBundle`: satisfies `Scorer` structurally with a single approved derived `@property thresholds -> Thresholds(self.lower, self.upper)`.
   - `FakeScorer`: test double accepting scripted scores/callable/exceptions, tracking scored samples.
   - Tested in `tests/detector/test_ports.py` and `test_model.py`.
2. **Detector (`backend/src/mendro/detector/detector.py`)**:
   - `Detector(limits, tracker, scorer=None)` with `classmethod from_settings(settings, limits, scorer=None)`.
   - `observe(sample) -> Detection`:
     - Reads scorer reference under `threading.RLock`, scores sample outside the lock.
     - Evaluates fixed limits as hard safety floor (`max(model_level, limit_level)`). Ties broken in favor of `LIMIT`.
     - Degraded scoring: `ModelError` degrades gracefully to cold-start mode for that sample (`mode=COLD_START`, `score=None`, `model_level=NORMAL`), increments `scoring_failures`, limits still apply. Non-`ModelError` exceptions propagate.
     - Rule D13: `sample.llm_running=True` produces scored detection with `level=NORMAL`, `source=NONE`, `events=()`, and `incident_open` unchanged; incident tracker is completely bypassed.
     - Thread-safe `swap_bundle(scorer)` swaps scorer reference atomically under `threading.RLock`.
     - Read-only properties: `incident_open`, `mode`, `thresholds`, `trained_at`, `scoring_failures`.
   - Tested in `tests/detector/test_detector.py` (27 tests: cold start, parametrized level/source table, hard floor, state transitions, bundle swap, degraded scoring, D13 bypass, thread safety, determinism, Hypothesis property tests).
3. **Detector Flags (`backend/src/mendro/detector/flags.py`)**:
   - `DetectorFlags(detector)`: structurally satisfies `mendro.collector.ports.FlagProvider` without importing `mendro.collector`.
   - `during_incident()` returns `detector.incident_open`. `llm_running()` returns `False`.
   - Tested in `tests/detector/test_flags.py` (3 tests, including timing integration with real `Collector.from_settings`, `FakeReader`, and `FakeClock`).
4. **Real-Model Integration & Empirical Observations (Synthetic, Mac, not final)**:
   - Evaluated `fit_bundle` with `seed=1234` on 5000 normal samples against synthetic faults and a 24-hour normal run.
   - Fault Episodes (3000 samples, onset 1000, duration 1000):
     - `disk_temp_files`: First `READY_FOR_PLANNING` emitted at sample index 1495, second at 1701. Incident closed at sample 2004 (4 samples after fault window ends at 2000).
     - `memory_leak`: First `READY_FOR_PLANNING` emitted at sample index 1495. Incident closed after fault window ends.
   - 24-Hour Baseline Normal Run (17,280 samples at 5s interval):
     - `OPENED count: 392` (~16.3 opens/hour, expected with 99.0th percentile lower threshold).
     - `READY count: 8` (~0.33 ready/hour, suppressed by persistence window 3-of-5).
     - `READY indices: [14996, 15284, 15610, 15719, 15807, 16168, 16610, 16938]`.
5. **Coverage & Quality Checks**:
   - Line coverage: `detector/` maintained at **99%** (579 stmts, 2 miss).
   - `detector.py`: **100%** line coverage.
   - `flags.py`: **100%** line coverage.
   - `make arch` passes: 11 architectural contracts kept, 0 broken.

#### What Failed
- None.

#### What Is Next
- **Prompt D7: Retraining** (complete).
- **Prompt D8: Storage Migration 2, `write_detection`, `FanOutExporter`, `DetectionStep`, `main.py` factory**.

---

### D6c Diagnostic (Synthetic, Mac)

Bundle: `fit_bundle(generate_normal(5000, seed=1234), DetectorSettings(seed=1234))`.
Thresholds: lower=0.1056, upper=0.1523. Limits: cpu 90, ram 90, disk 90, growth 1.0.

#### (a) Control: `generate_normal(3000, seed=1234)` through a fresh Detector

| Metric | Count |
|---|---|
| OPENED | 26 |
| READY | **0** |
| CLEARED | 26 |

The control run produces zero READY events. Every incident opens on a noise spike and clears within a few samples — the persistence window (3-of-5 UPPER) is never satisfied.

#### (b) All five faults (3000 samples, onset 1000, duration 1000)

| Fault | OPENED | READY indices | Source at READY | Control READY in [1000,2000) | Attributable to fault? |
|---|---|---|---|---|---|
| disk_temp_files | 57 | 1495, 1701 | MODEL, LIMIT | none | **Yes** |
| disk_logs | 76 | 1495, 1706 | MODEL, MODEL | none | **Yes** |
| memory_leak | 41 | 1495 | MODEL | none | **Yes** |
| service_down | 20 | _(none)_ | — | none | Not detected |
| config_error | 69 | 1495, 1706 | LIMIT, LIMIT | none | **Yes** |

All READY events fall inside the fault window and none appear in the control. The shared index 1495 across four faults is not a base-series coincidence: the control has zero READY anywhere, so the fault-shifted score distribution is necessary for persistence to fill. The mechanism is: the fault raises baseline scores enough that occasional base-noise spikes now cross the upper threshold and persist 3-of-5 instead of clearing immediately.

`service_down` produces no READY because its signature (low CPU + low net) lowers scores rather than raising them, so the model sees it as quieter-than-normal. This is a known limitation documented in DETECTOR_DESIGN.md §16 ("metric-blind faults").

#### (c) Anomaly scores at key offsets (disk_temp_files, memory_leak)

| Offset | disk_temp fault | disk_temp ctrl | mem_leak fault | mem_leak ctrl | vs lower | vs upper |
|---|---|---|---|---|---|---|
| +0 | 0.0666 | −0.0191 | −0.0191 | −0.0191 | below | below |
| +100 | 0.0647 | −0.1032 | −0.0352 | −0.1032 | below | below |
| +250 | 0.0727 | −0.1085 | −0.0000 | −0.1085 | below | below |
| +500 | 0.0877 | −0.0994 | 0.0119 | −0.0994 | below | below |
| +900 | −0.0141 | −0.0992 | 0.0084 | −0.0992 | below | below |

No individual sample at these offsets exceeds even the lower threshold. The fault raises the score from ~−0.10 (control) to ~0.01–0.09 (fault), but detection requires a base-noise spike on top of the fault-shifted baseline to push a sample above upper (0.1523). This confirms that READY depends on the intersection of fault shift + noise spike, not on fault magnitude alone. The disk_temp_files ramp initially raises scores but the effect saturates and even reverses at +900 (disk is capped at 99%).

#### (d) 24h normal run: 8 READY events (17,280 samples)

| READY idx | Score | Incident start | Burst len | Driver | Extreme feature at READY |
|---|---|---|---|---|---|
| 14996 | 0.1528 | 14972 | 3 | net_spike | net=836.9 |
| 15284 | 0.1628 | 15072 | 57 | net_spike | net=698.3 |
| 15610 | 0.1542 | 15501 | 45 | net_spike | (window max_net=2947.8) |
| 15719 | 0.1661 | 15679 | 34 | net_spike | (window max_net=1847.0) |
| 15807 | 0.1527 | 15786 | 10 | net_spike | net=535.9 |
| 16168 | 0.1886 | 15882 | 4 | cpu_burst | cpu=60.1 |
| 16610 | 0.1769 | 16238 | 6 | cpu_burst | cpu=56.5 |
| 16938 | 0.1619 | 16901 | 6 | cpu_burst | cpu=54.5 |

All 8 false READY events are genuine noise — 5 driven by network log-normal spikes (max_net up to 4945 kbps), 3 by CPU bursts (cpu 54–60%). All occur in the second half of the 24h run (indices 14996–16938). All are source=MODEL. The clustering in the second half is consistent with the synthetic generator's diurnal CPU cycle and burst process: the last third of the series corresponds to evening/night hours when the daily mean is lower but burst probability stays constant, so bursts stand out more against the quieter baseline. The false-ready rate of ~0.33/hr (8 in 24h) is documented in the D6 summary; whether this is acceptable is a gate question (§15, D11).

---

### T2 Standards Audit D2-D6

Audit of detector code from Prompts D2 to D5 (`detector/`, `DetectorSettings` in `config/settings.py`, the detector import-linter contracts, and their tests) against the 10 engineering standards:

| # | Standard | Specific Check / Findings | Classification | Action / Reasoning |
|---|---|---|---|---|
| 1 | DRY | Finite checks (`math.isfinite`): called across Pydantic models (`types.py:53,73,76`, `limits.py:33`, `synthetic.py:72,74,80,98`, `model.py:43,49`) and functions (`features.py:34`, `thresholds.py:35,55`, `tracker.py:78,121`). | **LEAVE** | Justified difference: Pydantic custom validators enforce exact domain error messages asserted by tests, while boundary functions use standard library `math.isfinite`. A wrapper would add indirection without value. |
| 1 | DRY | `make_sample` builder: defined once in `mendro.collector.fakes` (L13) and reused across `test_features.py`, `test_limits.py`, and `test_ports.py`. | **LEAVE** | Single definition reused across test packages. |
| 1 | DRY | `feed` test helper: defined once in `backend/tests/conftest.py` (L13) and imported by `test_tracker.py`. | **LEAVE** | Single definition compliant with Prompt D5. |
| 1 | DRY | Score-to-level mapping: exists in exactly one function (`model.py:69` `score_to_level`). No test, fake, or production code compares scores to thresholds by hand. | **No findings** | Compliant. |
| 2 | KISS / YAGNI | Unused properties/methods: audited `PersistenceWindow` (only `update`, `reset`, `size`, `upper_count`), `IncidentTracker`, `FixedLimits`, `ModelBundle`. No dead properties or methods exist. | **No findings** | Compliant. |
| 2 | KISS / YAGNI | Public names with future non-test callers: `FixedLimits.from_thresholds` (used in D8 composition root), `IncidentTracker.from_settings` (used in D6), `model.score_samples` (used in D9 report), `model.fit_bundle` (used in D7 Retrainer), `DetectionMode` / `DetectionSource` / `Detection` (used in D6 / D8). | **LEAVE** | Planned architectural contracts for upcoming prompts D6–D9. |
| 2 | KISS / YAGNI | Constants & defaults: global defaults live solely in `DetectorSettings` (`config/settings.py`). Feature names in `features.py:10` (`FEATURE_NAMES`). Limits keys in `limits.py:11` (`_REQUIRED_KEYS`). Synthetic generation constants in `synthetic.py:20-57` exported and imported directly by `test_synthetic.py`. | **No findings** | Compliant. |
| 3 | SOLID | Single responsibility per class (`features`, `limits`, `thresholds`, `model`, `persistence`, `tracker`, `synthetic`). Protocols in `ports.py` (`TrainingSource`, `ScoreSink`) decouple consumers from storage. | **No findings** | Compliant. |
| 4 | Separation of concerns | Pure maths, state machine, and synthetic generators isolated from I/O, storage, clock, and scheduling. Scikit-learn isolated strictly to `model.py` (enforced by import-linter). APScheduler not imported in `detector/`. | **No findings** | Compliant. |
| 5 | Clean architecture | Dependencies point inward to `models` and `config.settings`. `make arch` passes with all 11 contracts kept. Zero imports of forbidden layers (`collector`, `storage`, `verifier`, `planners`, `matcher`, etc.) in `src/mendro/detector/`. | **No findings** | Compliant. |
| 6 | Low coupling, high cohesion | Small public surface per module. No module reaches into private `_` attributes of another module. | **No findings** | Compliant. |
| 7 | Security by design | Read-only towards host, zero model serialization (no pickle/joblib/shelve, enforced by contract), zero shell strings, zero bare excepts, inputs validated at boundaries. | **No findings** | Compliant. |
| 8 | Design patterns | Frozen immutable models (`ModelBundle`, `Detection`, `FixedLimits`), state machine (`IncidentTracker`), sliding window (`PersistenceWindow`), test doubles (`InMemoryTrainingSource`, `RecordingScoreSink`, `NaiveReferenceTracker`). No pattern added for show. | **No findings** | Compliant. |
| 9 | Tests | Tests verify behaviour, not implementation. Hypothesis property tests cover invariants and monotonicity. Differential testing against `NaiveReferenceTracker` oracle proves state machine equivalence. No tests weakened. | **No findings** | Compliant. |
| 10 | Refactoring | All code from D2 to D5 was built incrementally in small steps with verified tests. | **No findings** | Zero FIX NOW items. No code changes required. |

#### Coverage Summary (D2–D5 Detector Modules)
- `backend/src/mendro/detector/persistence.py`: **100%** (23 stmts)
- `backend/src/mendro/detector/tracker.py`: **100%** (72 stmts)
- `backend/src/mendro/detector/types.py`: **100%** (54 stmts)
- `backend/src/mendro/detector/ports.py`: **100%** (9 stmts)
- `backend/src/mendro/detector/fakes.py`: **100%** (19 stmts)
- `backend/src/mendro/detector/features.py`: **100%** (17 stmts)
- `backend/src/mendro/detector/limits.py`: **100%** (33 stmts)
- `backend/src/mendro/detector/thresholds.py`: **100%** (25 stmts)
- `backend/src/mendro/detector/model.py`: **100%** (82 stmts)
- `backend/src/mendro/detector/synthetic.py`: **99%** (184 stmts, 2 miss on `SyntheticConfig` edge branches)
- **Total `detector/` coverage**: **99%** (518 stmts, 2 miss)
- **Overall backend coverage**: **99%** (1783 stmts, 26 miss)
- **All tests passing**: 584 passed, 7 deselected. 11 architectural contracts kept, 0 broken.

---

### Prompt D7 Summary: Retraining and DetectorService

#### What Passed
1. **Part A: Shared StepGuard (`backend/src/mendro/support/guard.py`)**:
   - Extracted `StepGuard` and `MISFIRE_GRACE_FRACTION` from `collector/service.py` into leaf package `backend/src/mendro/support/guard.py` (and `support/__init__.py`).
   - Standard library only (no other mendro module imported). Catches `Exception`, never `BaseException`.
   - Logging contract: logs `WARNING` at the consecutive failure threshold (default 3) with exception type and message without traceback, and logs `INFO` on recovery with count of succeeded ticks since last failure.
   - Refactored `collector/service.py` to use `StepGuard`. Zero collector test assertions modified (`git show --stat dde01ba backend/tests/collector/` confirmed only moving `RecordingScheduler` to `backend/tests/conftest.py`).
   - Enforced by import-linter contract 12: `mendro.support` imports no other `mendro` module (`tests/test_arch.py` and `pyproject.toml`).
   - Tested in `backend/tests/support/test_guard.py` (100% line coverage).
2. **Part B: Sample Selection and Retrainer (`backend/src/mendro/detector/retrain.py`)**:
   - `select_training_samples(samples, margin_s)` pure function: single exclusion point in memory running in $O(N)$ time via a two-pointer sweep over sorted samples. Drops (a) samples with `during_incident=True` or `llm_running=True`, and (b) unflagged samples within $[run\_start - margin\_s, run\_start)$ for any `during_incident` run (with inclusive lead-in boundary). `llm_running` samples create no margin and do not form incident runs.
   - `Retrainer(source, settings, clock)`: queries `source.training_window(now - train_window_s, exclude_flagged=False)`, filters clean samples with `select_training_samples`, returns `None` if clean samples are fewer than `min_train_samples` (treating cold-start / sparse data as normal state rather than error), and fits `ModelBundle` via `fit_bundle`. Constant/degenerate datasets raise `ModelError` (wrapping `fit_bundle`'s `ValueError`), while repository errors propagate unchanged.
   - Test double `InMemoryTrainingSource` in `backend/src/mendro/detector/fakes.py` recording calls (`calls` list of `(since, exclude_flagged)`).
   - Tested in `backend/tests/detector/test_retrain.py` (22 unit, edge-case, and Hypothesis property tests, 100% line coverage).
3. **Part C: DetectorService (`backend/src/mendro/detector/service.py`)**:
   - `DetectorStats`: frozen Pydantic model (`checks`, `retrain_successes`, `insufficient_data`, `retrain_failures`, `consecutive_retrain_failures`, `scoring_failures`, `last_trained_at`, `mode`).
   - `DetectorService(detector, retrainer, clock, settings, scheduler=None)`:
     - Schedules periodic retraining job via APScheduler `IntervalTrigger(seconds=retrain_check_interval_s)`.
     - Executes synchronous `check()` at `start()`, enabling restarted agents with sufficient historical data to leave cold start immediately.
     - Single-use lifecycle (`start()` and `stop(wait=True)`), idempotent stop, context manager support.
     - Guarded `check()`: runs `retrainer.retrain()` via `StepGuard`. If returns bundle, atomically calls `detector.swap_bundle(bundle)` under lock and logs `INFO` with sample count and thresholds. If returns `None`, increments `insufficient_data` counter without error.
   - Extended APScheduler isolation contract in `pyproject.toml` to permit `mendro.detector.service`.
   - Verified architecture enforcement: deliberate violation (adding `import apscheduler` to `detector/detector.py`) confirmed `make arch` reported `APScheduler isolation BROKEN`, cleanly reverted.
   - Tested in `backend/tests/detector/test_detector_service.py` (19 tests, 100% line coverage).
4. **Coverage & Quality Verification**:
   - `src/mendro/support/guard.py`: **100%** (44 stmts)
   - `src/mendro/detector/retrain.py`: **100%** (60 stmts)
   - `src/mendro/detector/service.py`: **100%** (89 stmts)
   - Full `detector/` coverage: **99%** (771 stmts, 5 miss)
   - Full backend coverage: **99%** (2051 stmts, 29 miss)
   - Pytest: **668 passed, 7 deselected** in 171.29s.
   - Linters & Type checks: `ruff check` clean, `ruff format --check` clean (88 files), `mypy --strict` clean (35 source files), full `mypy` clean (88 source files).
   - Architecture: 12 contracts kept, 0 broken (`make arch`).

#### What Failed
- Nothing. All gates, linters, strict mypy type checks, architecture contracts, and unit/property tests passed cleanly.

#### What Is Next
- **Prompt D8: Storage Migration 2, `write_detection`, `FanOutExporter`, `DetectionStep`, `main.py` factory**.

#### Duplications Between CollectorService and DetectorService (for D10 Audit)
The following structural duplications between `CollectorService` and `DetectorService` were identified during Prompt D7 and catalogued for the Prompt D10 standards audit (kept as-is for now per KISS / YAGNI):
1. **Scheduler lifecycle boilerplate**:
   Both classes manage identical state flags and methods: `self._started: bool`, `self._stopped: bool`, `self._lock = threading.RLock()`, initialization of `BackgroundScheduler()`, computation of `misfire_grace_time = int(interval_s * MISFIRE_GRACE_FRACTION)`, `start()` with start-once check, `stop(wait=True)` with idempotent shutdown, `running` property (`self._started and not self._stopped`), and `__enter__` / `__exit__` context manager protocol.
2. **Stats snapshot pattern**:
   Both services build an immutable frozen Pydantic stats model (`CollectorStats` / `DetectorStats`) under an internal `threading.RLock()` reading private counters, timestamps, and delegate `StepGuard` consecutive failure stats.

---

### Prompt D8: Step 0 Dependency Signatures

The exact public signatures depended on for Prompt D8:
- **`Detector`** (`mendro.detector.detector`):
  - `__init__(self, limits: FixedLimits, tracker: IncidentTracker, scorer: Scorer | None = None) -> None`
  - `classmethod from_settings(cls, settings: DetectorSettings, limits: FixedLimits, scorer: Scorer | None = None) -> Detector`
  - `observe(self, sample: Sample) -> Detection`
  - `swap_bundle(self, scorer: Scorer | None) -> None`
  - Properties: `incident_open -> bool`, `mode -> DetectionMode`, `thresholds -> Thresholds | None`, `trained_at -> float | None`, `scoring_failures -> int`
- **`Detection`** (`mendro.detector.types`):
  - Frozen model: `timestamp: float`, `score: float | None`, `level: DetectionLevel`, `source: DetectionSource`, `mode: DetectionMode`, `events: tuple[IncidentEvent, ...]`, `incident_open: bool`
- **`DetectionLevel`** (`mendro.detector.types`):
  - `IntEnum`: `NORMAL = 0`, `LOWER = 1`, `UPPER = 2`
- **`FixedLimits.from_thresholds`** (`mendro.detector.limits`):
  - `@classmethod from_thresholds(cls, thresholds: Mapping[str, float]) -> FixedLimits`
- **`IncidentTracker.from_settings`** (`mendro.detector.tracker`):
  - `@classmethod from_settings(cls, settings: DetectorSettings) -> IncidentTracker`
- **`DetectorFlags`** (`mendro.detector.flags`):
  - `__init__(self, detector: Detector) -> None`
  - `during_incident(self) -> bool`
  - `llm_running(self) -> bool`
- **`Retrainer`** (`mendro.detector.retrain`):
  - `__init__(self, source: TrainingSource, settings: DetectorSettings, clock: Clock) -> None`
  - `retrain(self) -> ModelBundle | None`
- **`DetectorService`** (`mendro.detector.service`):
  - `__init__(self, detector: Detector, retrainer: Any, clock: Clock, settings: DetectorSettings, scheduler: Any = None) -> None`
  - `start(self) -> None`
  - `stop(self, wait: bool = True) -> None`
  - `check(self) -> bool`
  - `stats(self) -> DetectorStats`
  - `@property running(self) -> bool`
  - `__enter__(self) -> Self`
  - `__exit__(self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: TracebackType | None) -> None`
- **`StepGuard`** (`mendro.support.guard`):
  - `__init__(self, name: str, *, logger: logging.Logger | None = None, consecutive_warning: int = CONSECUTIVE_FAILURE_WARNING) -> None`
  - `run(self, fn: Callable[[], _T]) -> _T | None`
  - `@property failures(self) -> int`
  - `@property consecutive_failures(self) -> int`
- **`SqliteSampleRepository`** (`mendro.storage.sample_repository`):
  - `__init__(self, db_path: str | Path) -> None`
  - Existing methods: `close() -> None`, `add(sample: Sample) -> None`, `count() -> int`, `prune(older_than: float) -> int`, `latest(n: int = 1) -> list[Sample]`, `range(start: float, end: float) -> list[Sample]`, `training_window(since: float, exclude_flagged: bool = True) -> list[Sample]`, `__enter__() -> Self`, `__exit__(...) -> None`
- **`CollectorService`** (`mendro.collector.service`):
  - `__init__(self, collector: Collector, store: SampleStore, clock: Clock, settings: CollectorSettings, exporter: SampleExporter | None = None, pruner: SamplePruner | None = None, scheduler: Any = None) -> None`
- **`build_collector_service`** (`mendro.main`):
  - `build_collector_service(settings: CollectorSettings, stack: contextlib.ExitStack, clock: Clock | None = None, flags: FlagProvider | None = None) -> CollectorService`
- **Policy loader thresholds mapping exposure** (`mendro.config.loader` & `mendro.models.core`):
  - `load_policy(path: Path | str | None = None) -> Policy` returns frozen `Policy` where `policy.thresholds: dict[str, float]` maps `{cpu_pct, ram_pct, disk_pct, disk_growth_pct_per_min}`. Helper `thresholds_from_policy(policy: Policy) -> Mapping[str, float]` exposes `policy.thresholds`.

---

### Prompt D8 Summary: Storage Migration 2, write_detection, FanOutExporter, DetectionStep, and main.py

#### What Passed
1. **Part A: Storage Migration 2 and `write_detection` (`backend/src/mendro/storage/`)**:
   - `storage/schema.py`: Added constant `COL_DETECTION_LEVEL = "detection_level"`, `LATEST_VERSION = len(MIGRATIONS)`, and migration 2:
     `ALTER TABLE metric_sample ADD COLUMN detection_level INTEGER CHECK (detection_level IN (0, 1, 2))`.
     Migrations run in transactions updating `PRAGMA user_version`; databases newer than `LATEST_VERSION` raise `StorageError` and are left untouched.
     Exported `LATEST_VERSION` from `storage/__init__.py`.
   - `storage/sample_repository.py`: Added `write_detection(timestamp: float, score: float | None, level: int) -> None` using bound parameters under `_lock`.
     Validates finite timestamp and score (or `None`), and level in `0..2` rejecting booleans.
     Raises `StorageError("no sample at that timestamp")` if zero rows matched.
     Satisfies detector `ScoreSink` protocol structurally with a plain `int` (no detector imports in storage layer).
     No score read methods added (deferred to V6).
   - T1 storage tests updated: only version literals replaced (`1` -> `LATEST_VERSION`). Added `test_v1_database_migrates_to_latest_and_preserves_rows`,
     `test_check_constraints_reject_invalid_detection_level`, and `TestWriteDetection` with 11 tests. All 50 storage tests pass.
2. **Part B: FanOutExporter (`backend/src/mendro/collector/fanout.py`)**:
   - Implements `SampleExporter` protocol; validates non-empty exporters sequence; preserves given order.
   - Executes all child exporters even if earlier ones raise an exception, isolating independent consumers (e.g. OTel vs Detection).
   - Documented catch-all for `Exception` (never `BaseException`) recorded for D10 audit; raises chained `ExportError` summarizing all failures from the first failure.
   - Tested in `backend/tests/collector/test_fanout.py` (9 tests including Hypothesis property test, 100% line coverage).
3. **Part C: DetectionStep (`backend/src/mendro/detector/step.py`)**:
   - Implements `SampleExporter` structurally without importing `mendro.collector`.
   - Invokes `detector.observe(sample)` first to update incident state, logs emitted events at INFO (`event.type.name`), then invokes `sink.write_detection(...)`.
   - Sink exceptions propagate unchanged without unwinding detector state.
   - Tested in `backend/tests/detector/test_step.py` (6 tests, 100% line coverage).
4. **Part D: Composition Root & Pipeline Factory (`backend/src/mendro/main.py`)**:
   - Private shared helpers: `_resolve_clock`, `_log_collector_warnings`, `_log_detector_warnings`, `_open_repository`, `_build_otel_exporter`, `_build_collector`.
   - `thresholds_from_policy(policy) -> Mapping[str, float]`: extracts threshold dict from Policy.
   - `build_pipeline(collector_settings, detector_settings, thresholds, stack, clock=None) -> Pipeline`:
     Wires repository (ExitStack-managed), fixed limits, cold-start detector, `DetectorFlags`, optional `OtelSampleExporter`, `DetectionStep`, `FanOutExporter`, `Collector`, `CollectorService`, `Retrainer`, and `DetectorService`.
     Returns frozen dataclass `Pipeline(collector_service, detector_service, detector)`.
     Start order documented in docstring: `DetectorService` first (synchronous check exits cold start immediately if DB has historical data), `CollectorService` second; stop in reverse.
     Neither scheduler is started at import or build time.
   - Tested in `backend/tests/test_main.py` (11 tests, 100% line coverage).
5. **Integration Tests (`backend/tests/test_pipeline_integration.py`)**:
   - 6 end-to-end integration scenarios using `FakeReader`, `FakeClock`, and a file-backed repository without schedulers:
     - *Cold start phase*: 150 ticks in cold start produce rows with `anomaly_score NULL` and `detection_level 0`.
     - *Model transition*: `detector_service.check()` transitions detector to `MODEL` mode; next 100 ticks produce non-NULL anomaly scores and valid levels.
     - *Limit breach*: burst of breaches at `cpu_pct=90` opens incident, logs `OPENED` and `READY_FOR_PLANNING`, flags next stored sample `during_incident=True`, and 5 normal ticks clear the incident.
     - *Isolation*: failing exporter placed first in fan-out does not block detection writes; `export_failures` recorded.
     - *Restart*: closing and reopening pipeline on same database leaves cold start immediately on `check()`.
     - *Flagged sample exclusion*: samples flagged `during_incident` in first run are excluded from the second run's training window.
6. **Performance Measurements (Synthetic, Mac, not final — information only)**:
   - Model fitted on 5000 normal samples (`generate_normal(5000, config=SyntheticConfig(seed=42))`).
   - `DetectionStep.export` over 2,000 calls against file-based repository:
     - **Mean**: 6.155 ms
     - **99th percentile**: 6.558 ms
   - Full fan-out tick over 1,999 ticks (Collector collect -> store -> fanout export):
     - **Mean**: 6.159 ms
     - **99th percentile**: 7.180 ms
7. **Coverage & Quality Verification**:
   - `src/mendro/collector/fanout.py`: **100%** (25 stmts)
   - `src/mendro/detector/step.py`: **100%** (16 stmts)
   - `src/mendro/storage/schema.py`: **100%** (48 stmts)
   - `src/mendro/storage/sample_repository.py`: **99%** (157 stmts, 1 miss on line 390 SQLite error re-raise)
   - `src/mendro/main.py`: **100%** (81 stmts)
   - Full backend coverage: **99%** (2166 stmts, 30 miss)
   - Pytest: **707 passed, 7 deselected** in 231.98s.
   - Linters & Type checks: `ruff check` clean, `ruff format --check` clean (93 files), `mypy --strict` clean (37 source files), full `mypy` clean (93 source files).
   - Architecture: 12 contracts kept, 0 broken (`make arch`).

#### Catch-Alls Recorded for Prompt D10 Audit
1. **`FanOutExporter.export` (`backend/src/mendro/collector/fanout.py:62`)**:
   - `except Exception as exc:`: documented consumer failure isolation boundary. A broken exporter (e.g. network drop in OpenTelemetry or database issue in DetectionStep) must not starve subsequent exporters. Never catches `BaseException` (`KeyboardInterrupt`, `SystemExit` propagate immediately). Combined `ExportError` raised after all children have executed.

#### What Failed
- Nothing. All gates, linters, strict mypy type checks, architecture contracts, and unit/integration tests passed cleanly.

#### What Is Next
- **Prompt D9**: The detection report (`make detector-report`, evaluation on normal run and 5 fault shapes) — **DONE**.
- **Prompt D10**: Standards audit, review, gate, and sign-off.

---

### Prompt D9 Summary: Detection Evaluation Report, Figures, CLI, and Live Test

#### What Was Done
1. **Architecture Isolation (`Matplotlib isolation`)**:
   - Added `Matplotlib isolation` contract to `backend/pyproject.toml` (`forbidden_modules = ["matplotlib"]`, `ignore_imports = ["mendro.detector.report_figures -> matplotlib"]`).
   - Added `test_matplotlib_only_imported_by_report_figures` to `backend/tests/test_arch.py`. Verified `make arch` passes (13 kept, 0 broken) and catches unauthorized imports.
2. **Pure Report Domain Logic (`backend/src/mendro/detector/report.py`)**:
   - Implemented `ReportConfig`, `SeedSet`, `seeds_for`, `PrecomputedScorer`, `run_stream`, `WindowScores`, `window_scores`, `FaultMetrics`, `fault_metrics`, `NormalMetrics`, `normal_metrics`, `in_sample_shares`, `SeedRun`, `FaultSummary`, `ModeSummary`, `Summary`, `FigureArtifact`, `Report`, `ReportCriteria`, `CriterionResult`, `evaluate_criteria`, and `run_report`.
   - Compares every fault run against an exact paired `CONTROL` run (same seed with no fault injected) to measure attributable detections vs control coincidences.
   - Evaluates both `model_plus_limits` and `limits_only` modes across multiple seeds.
   - Tested in `backend/tests/detector/test_report.py` (12 unit and property tests).
3. **Report Output Formatting and CSV Export (`backend/src/mendro/detector/report_output.py`)**:
   - Implemented `format_text` for clean fixed-width console output with 4 sections: configuration header, detections per fault and mode, anomaly score saturation, false alarms/rates, and acceptance criteria.
   - Implemented `build_csv_rows` and `write_csv` exporting machine-readable long-format data (`section, mode, subject, seed, metric, value`).
   - Tested in `backend/tests/detector/test_report_output.py` (4 unit tests).
4. **Diagnostic Figure Generation (`backend/src/mendro/detector/report_figures.py`)**:
   - Implemented `write_figures(artifacts, out_dir)` rendering publication-quality two-subplot stacked figures.
   - Matplotlib safety: strictly uses `matplotlib.figure.Figure` directly (zero `matplotlib.pyplot` imports, thread-safe, no global state, headless). Sets `MPLCONFIGDIR=/tmp/matplotlib` to operate cleanly within sandboxed environments.
   - Two subplots: Top shows anomaly score trajectory with thresholds, shaded fault window, incident bands, and distinct markers for MODEL vs LIMIT. Bottom shows primary physical metric against fixed policy limits.
   - Tested in `backend/tests/detector/test_report_figures.py` (verifies 5 PNG files, valid magic bytes, non-empty, and verifies `matplotlib.pyplot` is never imported).
5. **CLI Entry Point & Acceptance Criteria Gates (`backend/src/mendro/detector/__main__.py`)**:
   - Implemented `main(argv)` with single entry point `python -m mendro.detector` (no subcommands).
   - Supports `--seeds`, `--train-samples`, `--normal-samples`, `--fault-samples`, `--fault-onset-index`, `--fault-duration-samples`, `--base-seed`, `--out-dir`, `--no-figures`, and acceptance criteria flags (`--min-detection-rate`, `--max-time-to-ready-s`, `--max-time-to-open-s`, `--max-false-ready-per-hour`, `--max-false-open-per-hour`, `--required-faults`).
   - Dynamically loads policy thresholds via `load_policy()`.
   - Tested in `backend/tests/detector/test_report_cli.py` (8 unit/bounded tests).
6. **Makefile Targets**:
   - Added `detector-report`: `cd backend && PYTHONPATH=src ../$(PYTHON) -m mendro.detector`
   - Added `detector-report-quick`: `cd backend && PYTHONPATH=src ../$(PYTHON) -m mendro.detector --seeds 2 --train-samples 3000 --normal-samples 20000 --no-figures`
7. **Live Hardware Pipeline Test (`backend/tests/test_live.py`)**:
   - Added `@pytest.mark.live` integration test executing real `PsutilReader` and `OwnProcessSet` via `build_pipeline` with SQLite storage.
   - Runs 8 ticks ~1s apart: verifies zero exceptions, cold-start rows record `detection_level` (evaluated by fixed limits) and `anomaly_score NULL`, and flag consistency (`during_incident == previous tick incident_open`).

---

### T2 detector report (synthetic, Mac, not final)

**Run Environment & Execution Details:**
- **Execution Command**: `make detector-report` (`cd backend && PYTHONPATH=src ../.venv/bin/python -m mendro.detector`)
- **Wall-clock Time**: 54.2 seconds on Apple Silicon (Mac)
- **Artifacts Written to `evaluation/out/detector/`**:
  - `report.csv` (48,615 bytes)
  - `detector_disk_temp_files.png` (262,202 bytes)
  - `detector_disk_logs.png` (276,651 bytes)
  - `detector_memory_leak.png` (289,005 bytes)
  - `detector_service_down.png` (295,721 bytes)
  - `detector_config_error.png` (303,326 bytes)

```text
================================================================================
MENDRO DETECTION EVALUATION REPORT
================================================================================
SYNTHETIC DATA. Not final. service_down and config_error signatures are placeholders until V1.

Configuration Summary:
  Seeds: 5 (base_seed=1234)
  Training: 17280 samples (24.0 h at 5.0s interval)
  Held-out Normal: 120960 samples (168.0 h at 5.0s interval)
  Fault Episodes: 3000 samples (onset: 1000, duration: 1000)
  Threshold Percentiles: lower=99.0%, upper=99.9%
  Persistence Window: 3-of-5 (clear: 5)
  Fixed limits: cpu 90.0%, ram 90.0%, disk 90.0%, growth 50.0%/min
  Mean thresholds: lower=0.1053, upper=0.1591
  Versions: numpy=2.5.4, scikit-learn=1.9.1

--------------------------------------------------------------------------------
1. Detections per Fault and Mode
--------------------------------------------------------------------------------
Fault             Mode               Attrib.  Raw      Sources (M/L/None)   Time to Open       Time to Ready     
-------------------------------------------------------------------------------------------------------------------
disk_temp_files   model_plus_limits  1.000    1.000    5 / 0 / 0            55.0s/70.0s/140.0s 315.0s/955.0s/2120.0s
disk_temp_files   limits_only        1.000    1.000    0 / 5 / 0            3495.0s/3495.0s/3495.0s 3505.0s/3505.0s/3505.0s
disk_logs         model_plus_limits  1.000    1.000    5 / 0 / 0            15.0s/30.0s/110.0s 690.0s/925.0s/2500.0s
disk_logs         limits_only        0.000    0.000    0 / 0 / 5            n/a                n/a               
memory_leak       model_plus_limits  0.200    0.200    1 / 0 / 4            65.0s/515.0s/1700.0s 2590.0s/2590.0s/2590.0s
memory_leak       limits_only        0.000    0.000    0 / 0 / 5            n/a                n/a               
service_down      model_plus_limits  0.000    0.000    0 / 0 / 5            0.0s/20.0s/1850.0s n/a               
service_down      limits_only        0.000    0.000    0 / 0 / 5            n/a                n/a               
config_error      model_plus_limits  1.000    1.000    1 / 4 / 0            0.0s/0.0s/5.0s     55.0s/1035.0s/2580.0s
config_error      limits_only        1.000    1.000    0 / 5 / 0            45.0s/1025.0s/4600.0s 55.0s/1035.0s/4610.0s

--------------------------------------------------------------------------------
2. Anomaly Score Saturation per Fault (Model Mode)
--------------------------------------------------------------------------------
Fault             Fault Med  Ctrl Med   Fault p95  Ctrl p95   F > Lower  C > Lower  F > Upper  C > Upper 
-------------------------------------------------------------------------------------------------
disk_temp_files   0.0801     -0.0580    0.1367     0.0507     15.1%      0.8%       3.3%       0.1%      
disk_logs         0.0834     -0.0400    0.1422     0.0606     17.5%      1.8%       3.6%       0.0%      
memory_leak       0.0129     -0.0292    0.0977     0.0571     3.9%       1.9%       0.5%       0.1%      
service_down      0.0437     -0.0430    0.0909     0.0708     2.3%       2.3%       0.0%       0.3%      
config_error      0.1087     -0.0460    0.1610     0.0544     41.7%      1.2%       5.5%       0.1%      
  (Reference thresholds: lower=0.1053, upper=0.1591)

--------------------------------------------------------------------------------
3. False Alarms and Rate Statistics per Mode
--------------------------------------------------------------------------------
Mode               Opens/h (mean/max)   Ready/h (mean/max)   Ready (Lim/Mod)  In-sample (L/U)   Held-out (L/U)   
--------------------------------------------------------------------------------------------------------------
model_plus_limits  13.970 / 15.452      0.110 / 0.185        0 / 92           1.0% / 0.1%       3.4% / 0.5%      
limits_only        0.000 / 0.000        0.000 / 0.000        0 / 0            1.0% / 0.1%       0.0% / 0.0%      

--------------------------------------------------------------------------------
4. Acceptance Criteria Evaluation
--------------------------------------------------------------------------------
No pass criteria set (decision D11).

Wrote CSV report: ../evaluation/out/detector/report.csv
Wrote figure: ../evaluation/out/detector/detector_disk_temp_files.png
Wrote figure: ../evaluation/out/detector/detector_disk_logs.png
Wrote figure: ../evaluation/out/detector/detector_memory_leak.png
Wrote figure: ../evaluation/out/detector/detector_service_down.png
Wrote figure: ../evaluation/out/detector/detector_config_error.png
```

#### Detailed Empirical Analysis

1. **Attributable Detections vs Misses**:
   - `disk_temp_files`: **100% attributable detection** (5 of 5 seeds reach READY). Mean time to open: 70.0s; mean time to ready: 955.0s.
   - `disk_logs`: **100% attributable detection** (5 of 5 seeds reach READY). Mean time to open: 30.0s; mean time to ready: 925.0s.
   - `config_error`: **100% attributable detection** (5 of 5 seeds reach READY). Fast detection: open in 0.0s (immediate first tick breach); ready in 1035.0s mean.
   - `memory_leak`: **20% attributable detection** (1 of 5 seeds reach READY, 4 of 5 missed). Injected leak rate is 0.25%/min. Over the 1000-sample (5000s ≈ 83.3 min) fault window, total added RAM is only ~20.8 percentage points (starting from ~48% to ~69%). This remains well below the 90% fixed limit, and the Isolation Forest only weakly separates this gradual univariate drift from normal background variation (only 3.9% of fault samples exceed the lower threshold).
   - `service_down`: **0% detection** (0 of 5 seeds reach READY, all 5 missed). Injected synthetic signature suppresses CPU and network activity (multipliers 0.15 and 0.1). Isolation Forest anomaly scores focus on multi-dimensional deviations, but quiet workloads have low scores, and fixed upper limits (90%) are never breached when activity drops. As anticipated in `VM_FREE_TRACK.md` §12.1, detecting service termination via metric absence requires active process monitoring or app-level probes (deferred to V1).

2. **Raw vs Attributable Detection Rates**:
   - In this 5-seed run, **raw detection rate equals attributable detection rate for all 5 fault shapes** (1.000 vs 1.000, 0.200 vs 0.200, 0.000 vs 0.000).
   - Reason: Across the paired control runs (identical random seeds with zero fault injected), no control run experienced a READY event inside the fault onset window `[1000, 2000)`. Thus, every READY observed during the fault window was genuinely induced by the injected anomaly rather than background noise coincidence.

3. **Model vs Limit Detection Sources**:
   - In `model_plus_limits`:
     - `disk_temp_files`: **5 of 5 from MODEL** (0 from LIMIT). The Isolation Forest catches the abnormal disk growth rate and score elevation hundreds of samples before disk usage hits 90%.
     - `disk_logs`: **5 of 5 from MODEL** (0 from LIMIT). Disk reaches only ~65% at window end; the model makes the catch entirely on trailing growth and multi-feature patterns.
     - `memory_leak`: **1 of 1 detected episode from MODEL** (0 from LIMIT).
     - `config_error`: **1 from MODEL, 4 from LIMIT**. The massive CPU addition (+45% on top of 25-35% baseline with bursts) rapidly triggers the 90.0% CPU fixed limit, demonstrating the safety backstop.
   - In `limits_only`:
     - `disk_temp_files`: 5 of 5 from LIMIT, but takes **3495.0s** to open and **3505.0s** to reach ready (vs 70.0s / 955.0s for the model).
     - `config_error`: 5 of 5 from LIMIT (mean time to ready: 1035.0s).
     - `disk_logs`, `memory_leak`, `service_down`: 0 of 5 detected.

4. **Anomaly Score Saturation**:
   - Comparing median and p95 scores in the fault window vs control run:
     - `disk_temp_files`: Median jumps from -0.0580 to +0.0801; p95 jumps from 0.0507 to 0.1367. 15.1% of samples exceed the lower threshold (vs 0.8% in control); 3.3% exceed the upper threshold (vs 0.1% in control). Clear, robust saturation.
     - `disk_logs`: Median jumps from -0.0400 to +0.0834; p95 jumps from 0.0606 to 0.1422. 17.5% exceed lower; 3.6% exceed upper. Clear saturation.
     - `config_error`: Median jumps from -0.0460 to +0.1087; p95 jumps from 0.0544 to 0.1610. 41.7% exceed lower; 5.5% exceed upper. Heavily saturated.
     - `memory_leak`: Median shifts slightly from -0.0292 to +0.0129; p95 reaches 0.0977 (below the 0.1053 lower threshold). Only 3.9% exceed lower (vs 1.9% in control) and 0.5% exceed upper. Insufficient score saturation within 1000 samples.
     - `service_down`: Median is +0.0437 vs -0.0430; p95 is 0.0909 vs 0.0708. 2.3% exceed lower in both fault and control! 0.0% exceed upper. Zero score saturation.

5. **In-Sample vs Held-Out False Alarm Gap**:
   - In-sample shares: Lower = 1.0%, Upper = 0.1% (exact calibrated percentiles on 17,280 training samples).
   - Held-out shares: Lower = 3.4% (3.4× calibration), Upper = 0.5% (5× calibration).
   - *Why this gap occurs:* The synthetic normal load includes non-stationary burst mechanisms: an AR(1) autoregressive noise process with temporal clustering (`CPU_AR_PHI=0.9`), plus discrete random burst episodes (`CPU_BURST_PROB=0.004` and `NET_SPIKE_PROB=0.002`). Over a 168-hour (7-day, 120,960 samples) held-out stream, compound multi-feature burst combinations occur that were not sampled in the 24-hour training window. This empirical distribution drift inflates raw upper-tail excursions.

6. **Limits-Only Mode Comparison**:
   - `limits_only` catches only 2 of the 5 faults: `disk_temp_files` and `config_error`.
   - Detection speed: For `disk_temp_files`, `model_plus_limits` detects the fault in **70.0s** (time to open), whereas `limits_only` takes **3495.0s** (~58 minutes) — the model catches the fault **50× faster**.
   - `limits_only` completely fails to catch `disk_logs` and `memory_leak` because neither breaches the arbitrary 90% threshold during the 83-minute fault window.

7. **Normal Operation False Alarm Rate (Human Acceptability)**:
   - On the 168-hour held-out normal run:
     - `Opens/h`: mean 13.970, max 15.452.
     - `Ready/h`: mean **0.110**, max **0.185**.
     - Across the 5 seeds (840 total simulated hours), 92 false READY events occurred (all MODEL, 0 LIMIT).
     - Rate in human terms: **~1 false ready event every 9.1 hours** (~2.6 per day).
     - *Is it acceptable?* For an autonomous agent that proposes reversible, non-destructive investigations, 2–3 idle reviews per day is operationally viable. However, for fully automated remediations without supervision, 0.11/h is high. The persistence window (3-of-5 with 5-sample clear hysteresis) filters out ~99.2% of raw `OPENED` bursts (which occur 14 times per hour). Adjusting `upper_percentile` to 99.95% or requiring 4-of-5 persistence at the T2 developer gate could further suppress false alarms.

8. **Are These Numbers Final?**:
   - **No.** The report header states: *"SYNTHETIC DATA. Not final. service_down and config_error signatures are placeholders until V1."*
   - Real system noise profiles, actual OS memory cache behaviors, real disk logging patterns, and true multi-process interactions will be measured on the Debian VM during Objective 1 VM validation (Phase V1 and V2).

#### Test Suite and Verification Status
- **Pytest**: **733 passed, 8 deselected** in 190.40s.
- **Opt-in Live Tests (`make test-live`)**: **8 passed, 733 deselected** in 34.40s (real psutil and SQLite on macOS).
- **Architecture Contracts (`make arch`)**: **13 kept, 0 broken**.
- **Coverage of New Modules**:
  - `backend/src/mendro/detector/report.py`: **98%** (432 stmts, 7 miss)
  - `backend/src/mendro/detector/report_figures.py`: **100%** (59 stmts, 0 miss)
  - `backend/src/mendro/detector/report_output.py`: **98%** (170 stmts, 4 miss)
  - `backend/src/mendro/detector/__main__.py`: **82%** (135 stmts, 24 miss on CLI error paths)
  - Full codebase coverage: **98%** (2962 stmts, 65 miss).

#### What Failed
- Nothing. All 733 unit/integration tests, 8 live tests, strict mypy type checks, ruff linters, import-linter contracts, and the 5-seed report run passed cleanly.

#### What Is Next
- **Prompt D10**: Close-out, code and architecture standards audit, and developer sign-off at the T2 gate — **PARTS A–D COMPLETE; PART E AWAITING GATE INPUT**.

---

### Prompt D10 Summary: Mechanical Close-Out, Audits, Carried Forward, and Gate Status

#### 1. T2 Unused-Code Review (Part A.1)
All public symbols across `detector/`, `support/`, `collector/fanout.py`, and the storage additions were scanned for non-test callers.

| Module | Symbol / Member | Non-test callers | Decision | Reasoning / Planned Consumer |
|---|---|---|---|---|
| `detector/service.py` | `DetectorStats` | None | **LEAVE** | Phase V6: API daemon health checks & Track F API service status endpoint (same as `CollectorStats` in T1 audit). |
| `detector/service.py` | `DetectorService.stats` | None | **LEAVE** | Phase V6: API daemon health monitoring. |
| `detector/service.py` | `DetectorService.check` | None | **LEAVE** | Phase V6 / tests: single synchronous retrain tick without running scheduler. |
| `detector/service.py` | `DetectorService.start`, `stop`, `running` | None | **LEAVE** | Phase V6: Daemon startup/shutdown lifecycle orchestration in `main.py`. |
| `detector/tracker.py` | `IncidentTracker.ready` | None | **LEAVE** | Phase T3: Planner trigger inspects readiness state. |
| `detector/tracker.py` | `IncidentTracker.last_timestamp` | None | **LEAVE** | Phase T3: Tracker inspection for event reconciliation. |
| `detector/retrain.py` | `select_training_samples` | `Retrainer.retrain` (internal) | **LEAVE** | Public pure function for offline training dataset curation and unit tests. |
| `detector/model.py` | `sample_to_level` | None (tests only) | **FIX NOW** (D10 cleanup) | Deleted: duplicates `Detector.observe` level/source logic, creates wrong coupling from `model.py` to `limits.py` and `types.DetectionSource`. All test cases already covered by `test_detector.py` parametrized level/source table. |
| `detector/report_output.py` | `build_csv_rows` | `write_csv` (internal) | **LEAVE** | Public serialization helper exported in `__all__` and unit-tested. |
| `detector/fakes.py` | `FakeScorer`, `InMemoryTrainingSource`, `RecordingScoreSink` | Tests only | **LEAVE** | Test double module for consumer packages (T3 matcher, T4 runner, V6 pipeline tests). |
| `detector/__main__.py` | `build_parser` | `main()` (internal) | **LEAVE** | Standard argparse factory exported for CLI testing. |
| `detector/report.py` | `FaultMetrics`, `FaultSummary`, `ModeSummary`, `NormalMetrics`, `PrecomputedScorer`, `SeedRun`, `SeedSet`, `WindowScores`, `fault_metrics`, `in_sample_shares`, `normal_metrics`, `run_stream`, `seeds_for`, `window_scores` | `run_report()` (internal) | **LEAVE** | Internal pure computational subroutines of the report engine, exported in `__all__` and unit-tested. |
| `collector/fanout.py` | `FanOutExporter.exporters` | None | **LEAVE** | Inspection property for pipeline diagnostics and composition tests. |
| `storage/sample_repository.py` | `SqliteSampleRepository.add_many` | None | **LEAVE** | Cataloged in T1 audit for Phase T2 synthetic ingestion and Phase V1 test application. |
| `storage/sample_repository.py` | `SqliteSampleRepository.latest` | None | **LEAVE** | Cataloged in T1 audit for Phase T2 detector online scoring window retrieval & V6 API. |
| `storage/sample_repository.py` | `SqliteSampleRepository.range` | None | **LEAVE** | Cataloged in T1 audit for Phase V6 API historical query endpoints. |
| `storage/sample_repository.py` | `SqliteSampleRepository.write_detection` | `DetectionStep.export` | Used | Persistence of score and level per sample tick. |
| `storage/schema.py` | `COL_DETECTION_LEVEL`, `LATEST_VERSION` | `sample_repository.py` | Used | Storage migration 2 constants and dynamic schema version derivation. |

**FIX NOW Items**: 1. `model.py:sample_to_level` — deleted (duplicate of `Detector.observe`, wrong coupling).

#### 2. Standards Audit of Prompts D6 to D9 (Part A.2)
Audited against the ten core engineering standards:
1. **DRY**:
   - Score-to-level mapping exists strictly in `score_to_level` (`backend/src/mendro/detector/model.py:64`). `Detector.observe` delegates to `score_to_level`; the duplicate `sample_to_level` function and `ModelBundle.sample_to_level` method were deleted in D10 cleanup (see FIX NOW above).
   - Shared test helpers are defined once: `feed` helper defined in `backend/tests/conftest.py` and reused across test suites.
   - Repeated `math.isfinite` validation: **LEAVE** — Each check guards a specific domain/storage boundary asserting distinct invariants and producing asserted error messages (e.g. non-finite timestamp, non-finite score, non-finite thresholds).
   - Duplicated lifecycle code between `CollectorService` and `DetectorService`: **LEAVE** — `StepGuard` handles the common catch-all and threshold logging logic. The remaining lifecycle fields (`_started`, `_stopped`, `_lock`) are trivial (5 lines) and extracting a base class would artificially couple collector to detector.
2. **KISS / YAGNI**: Retained pure, simple implementations. The report engine, CLI, and figure generator use minimal abstractions without display servers or global state.
3. **SOLID**:
   - Single Responsibility: `report.py` (pure math), `report_output.py` (formatting/CSV), `report_figures.py` (matplotlib figures), `__main__.py` (CLI wiring).
   - Open/Closed & Dependency Inversion: `Detector` accepts any `Scorer` conforming to protocol; `CollectorService` exports via `SampleExporter` protocol.
4. **Separation of Concerns**: Data layer (`storage`), collection (`collector`), detection logic (`detector`), and presentation (`report_output`, `report_figures`) remain strictly separated.
5. **Clean Architecture**: Dependencies flow strictly inward. Domain models (`models/core.py`, `detector/types.py`) depend on nothing external.
6. **Low Coupling & High Cohesion**: `DetectorStep` bridges detection to storage via `ScoreSink` structural protocol without storage importing detector.
7. **Security by Design**: Zero model serialization (no pickle, joblib, or shelve). Input validation at every boundary. SQLite parameters strictly bound.
8. **Design Patterns**: Used only where justified: Composite (`FanOutExporter`), Strategy/Protocol (`Scorer`, `FlagProvider`, `SampleExporter`, `ScoreSink`), Step Guard (`StepGuard`).
9. **Unit & Integration Tests**: Every new feature developed test-first (`tests/detector/test_report.py`, `test_report_output.py`, `test_report_figures.py`, `test_report_cli.py`, `test_live.py`).
10. **Refactoring**: Exception boundaries tightened (e.g. using `importlib.metadata.PackageNotFoundError` and explicit config loading exception tuples).

#### 3. Catch-All Inventory (Part A.3)
Every `except Exception` in `backend/src`:
1. `backend/src/mendro/support/guard.py:79`:
   `except Exception as exc:` in `StepGuard.run`.
   *Justification:* Documented catch-all for step failure isolation: scheduled background steps must never die on third-party adapter errors. `BaseException` (`KeyboardInterrupt`, `SystemExit`) propagates immediately.
2. `backend/src/mendro/collector/fanout.py:62`:
   `except Exception as exc:` in `FanOutExporter.export`.
   *Justification:* Documented catch-all for consumer isolation: a broken exporter (such as network drop in OpenTelemetry or a database issue in DetectionStep) must not starve subsequent exporters. Combines errors into chained `ExportError`.
3. `backend/src/mendro/collector/otel.py:119`:
   `except Exception as exc:` in `OtelSampleExporter.export`.
   *Justification:* Catch Exception ONLY at this adapter boundary to translate third-party OpenTelemetry errors once into domain `ExportError`.
4. `backend/src/mendro/collector/otel.py:150`:
   `except Exception as exc:` in `OtelSampleExporter.close`.
   *Justification:* Catch Exception ONLY at this adapter boundary to translate third-party shutdown errors once into domain `ExportError`.
5. `backend/src/mendro/collector/otel.py:164`:
   `except Exception as exc:` in `OtelSampleExporter._shutdown_provider`.
   *Justification:* Catch Exception ONLY at this adapter boundary to translate third-party shutdown errors once into domain `ExportError`.

- **Bare `except:`**: **None**.
- **`BaseException` catches**: **None**.
- **Undocumented catch-alls**: **None**.

#### 4. Architecture Review (Part A.4)
Full `make arch` verification output:
```text
Analyzed 84 files, 265 dependencies.
------------------------------------

Verifier independence KEPT
Planner independence from verifier KEPT
Models independence KEPT
Collector independence KEPT
Storage independence KEPT
Detector independence KEPT
Support independence KEPT
No model serialization KEPT
Sklearn isolation KEPT (1 ignored import)
APScheduler isolation KEPT (2 ignored imports)
OpenTelemetry isolation KEPT (1 ignored import)
Psutil isolation KEPT (2 ignored imports)
Matplotlib isolation KEPT (1 ignored import)

Contracts: 13 kept, 0 broken.
```

**External Package Isolation Map:**
- `psutil`: isolated strictly to `mendro.collector.reader` and `mendro.collector.own_processes`.
- `opentelemetry`: isolated strictly to `mendro.collector.otel`.
- `sklearn`: isolated strictly to `mendro.detector.model`.
- `apscheduler`: isolated strictly to `mendro.collector.service` and `mendro.detector.service`.
- `matplotlib`: isolated strictly to `mendro.detector.report_figures`.
- `pickle / joblib / shelve`: forbidden across the entire codebase (`No model serialization` contract, 0 imports).

#### 5. Notes Carried Forward (Part D)
The following operational requirements, API seams, and design questions are recorded under "T2 carried forward":
- **V1**: Every fault script must give its fault a measurable metric signature and write a label file with fault type, onset, and end times. The `service_down` and `config_error` synthetic signatures are placeholders until V1 builds the real application workload.
- **V2**: Collector re-verification on Linux, retraining on real workload, soak run with no fault (expect zero `READY_FOR_PLANNING`), 5 of 5 real faults flagged. Percentiles re-tuned only if the real false-alarm rate demands it. Objective 1 is complete only when V2 passes. V2 also needs a minimal runner (`python -m mendro.run`) and a fault-comparison tool (labels versus stored detections).
- **V6 / Decision 0007**: The API needs score and level read methods on `SqliteSampleRepository`. The dashboard needs a cold-start state ("Mendro is learning this machine") because `Overview.thresholds` and `ScoredSample.anomaly_score` are non-nullable in frontend types. The frontend settings page threshold inputs (50% to 99%) map to the fixed limits (the hard floor), not to model percentiles. The agent entry point starts `DetectorService` before `CollectorService` and stops in reverse order.
- **T3**: The planner trigger consumes `READY_FOR_PLANNING` events. Incident records, incident IDs (`INC-XXXX`), and explanations are assembled later (the tracker's `seq` is per run).
- **T4**: A real `llm_running` provider and a combiner with `DetectorFlags` are needed. Per Decision D13, samples collected while LLM inference is running do not drive the incident tracker.
- **Open design question for the developer (do NOT act on it)**: The D6c diagnostic and the D9 saturation table indicate that an Isolation Forest over five instantaneous features sees slow single-feature drift only weakly, so fixed limits do most of the work for disk ramps. Whether to introduce a trend/slope feature (which touches `features.py` and the feature contract) is an open design decision for the developer after observing real V2 VM data.
- **Known limits to state in the report**:
  - *Metric-blind faults*: Faults leaving no trace on CPU, RAM, disk, or network cannot be seen by metric anomaly detection.
  - *Slow-fault contamination*: A fault ramping slower than the 300s exclusion margin can be partially learned as baseline normal.
  - *Cold-start blindness*: Before ~83 minutes (1000 clean samples) exist, only fixed limits protect the machine.
  - *State on restart*: Incident tracking state is in-memory and lost on restart; models are retrained from SQLite.
  - *Synthetic vs Real*: Synthetic evaluation numbers do not predict real hardware performance.

#### 6. T2 Threshold Gate Result (Part E)
- **Status**: **COMPLETE — ALL CRITERIA PASSED** (Pending Developer Sign-off of Decision 0009).
- Developer gate input applied:
  - `lower_percentile`: 99.0
  - `upper_percentile`: 99.9
  - `persistence_m / persistence_n`: 3 / 5
  - `criteria (applied to model-plus-limits mode, ATTRIBUTABLE detections; replay worst seed for false alarms)`:
    - `min_detection_rate`: 1.0 (observed: 1.000 -> **PASS**)
    - `required_faults`: disk_temp_files,disk_logs,config_error (all 1.000 -> **PASS**)
    - `max_false_ready_per_hour`: 0.1 (observed replay worst seed: 0.089 -> **PASS**)
    - `max_false_open_per_hour`: none (report only; observed replay worst seed: 12.893)
  - `model adds nothing beyond fixed limits for some faults`: recorded as finding and continued (Decision 0009).
  - `D13`: approved.
  - `D1 to D13 plus D17 and D18`: approved as recorded.
- Detailed report output, timings, and replay metrics recorded below under `### T2 threshold gate result (synthetic, Mac)`.

#### 7. T2 Acceptance Checklist (docs/DETECTOR_DESIGN.md §14)
- [x] 1. `make check` passes (lint, mypy strict including `detector/` and `support/`, arch with 13 contracts, all 741 tests, 98% coverage).
- [x] 2. `make detector-report` runs on synthetic data and prints the evaluation table from real run.
- [x] 3. **Developer approves the thresholds** (percentiles and the report pass criteria): Evaluated in Part E (exit code 0, all PASS). Decision 0009 drafted, pending developer sign-off.
- [x] 4. Standards audit of the T2 code against section 2.1 is in `PROGRESS.md`, with every FIX NOW item fixed.
- [x] 5. `PROGRESS.md` updated, work on `phase-T2-detector`, tagged `T2-done` only after the developer signs off.

**T2 execution and threshold gate complete (exit code 0); Decision 0009 pending developer sign-off.**

---

### D10b diagnostic (synthetic, Mac)

Read-only diagnostic run on macOS using throwaway script `evaluation/out/d10b_diagnostic.py` (gitignored, not committed). No production code, tests, settings, or generators were modified.

#### 0. Policy Thresholds vs Report Printed Limits
In `backend/src/mendro/config/policy.yaml`:
```yaml
thresholds:
  disk_pct: 90
  ram_pct: 90
  cpu_pct: 90
  disk_growth_pct_per_min: 2
```
- **Policy values**: `cpu_pct=90.0`, `ram_pct=90.0`, `disk_pct=90.0`, `disk_growth_pct_per_min=2.0`.
- **D9/D10 report header printed**: `Fixed limits: cpu 90.0%, ram 90.0%, disk 90.0%, growth 50.0%/min`.
- **Explanation**: In Prompt D9, `report_output.py:95` had hard-coded the literal string `"Fixed limits: cpu 90.0%, ram 90.0%, disk 90.0%, growth 50.0%/min"`, copied from the unit test fixture `_TEST_LIMITS` in `test_report_output.py`. While the runtime detector evaluation in `__main__.py` correctly passed `FixedLimits.from_thresholds(policy.thresholds)` (`disk_growth_pct_per_min=2.0`), `format_text` did not read from `report` and simply emitted the hard-coded string. (Now resolved in commit `5dde159` where `Report` carries `report.limits` and prints `growth 2.0%/min` dynamically).

---

#### 1. Drift versus Optimism (5 Report Seeds, 7 Simulated Days)
Each held-out normal series (120,960 samples = 7 days at 5s) was scored in one batch against its baseline bundle (fitted on 17,280 samples of Day 0 normal data) and replayed through `Detector` (model mode).

##### Share at or above LOWER (%)
| Day | Seed 0 | Seed 1 | Seed 2 | Seed 3 | Seed 4 | Mean |
|---| ---: | ---: | ---: | ---: | ---: | ---:|
| Day 0 | 1.215% | 1.215% | 1.273% | 1.892% | 1.389% | **1.397%** |
| Day 1 | 3.501% | 3.368% | 2.905% | 6.464% | 4.091% | **4.066%** |
| Day 2 | 3.495% | 6.019% | 2.789% | 4.549% | 4.225% | **4.215%** |
| Day 3 | 3.374% | 3.970% | 2.269% | 3.669% | 4.207% | **3.498%** |
| Day 4 | 3.252% | 4.109% | 2.431% | 3.958% | 2.639% | **3.278%** |
| Day 5 | 5.446% | 3.513% | 2.789% | 4.016% | 4.346% | **4.022%** |
| Day 6 | 3.814% | 3.154% | 3.247% | 3.461% | 2.778% | **3.291%** |

##### Share at UPPER (%)
| Day | Seed 0 | Seed 1 | Seed 2 | Seed 3 | Seed 4 | Mean |
|---| ---: | ---: | ---: | ---: | ---: | ---:|
| Day 0 | 0.174% | 0.174% | 0.127% | 0.174% | 0.226% | **0.175%** |
| Day 1 | 0.660% | 0.457% | 0.637% | 0.862% | 0.573% | **0.638%** |
| Day 2 | 0.706% | 0.868% | 0.480% | 0.648% | 0.671% | **0.675%** |
| Day 3 | 0.631% | 0.469% | 0.336% | 0.422% | 0.729% | **0.517%** |
| Day 4 | 0.579% | 0.729% | 0.365% | 0.509% | 0.417% | **0.520%** |
| Day 5 | 1.366% | 0.347% | 0.527% | 0.446% | 0.706% | **0.678%** |
| Day 6 | 0.764% | 0.411% | 0.683% | 0.365% | 0.440% | **0.532%** |

##### Incident OPENS
| Day | Seed 0 | Seed 1 | Seed 2 | Seed 3 | Seed 4 | Mean |
|---| ---: | ---: | ---: | ---: | ---: | ---:|
| Day 0 | 143 | 150 | 159 | 201 | 173 | **165.2** |
| Day 1 | 378 | 319 | 286 | 542 | 421 | **389.2** |
| Day 2 | 347 | 533 | 304 | 420 | 448 | **410.4** |
| Day 3 | 353 | 351 | 246 | 372 | 446 | **353.6** |
| Day 4 | 332 | 375 | 265 | 352 | 274 | **319.6** |
| Day 5 | 474 | 323 | 300 | 370 | 386 | **370.6** |
| Day 6 | 394 | 306 | 345 | 339 | 308 | **338.4** |

##### READY Events
| Day | Seed 0 | Seed 1 | Seed 2 | Seed 3 | Seed 4 | Mean |
|---| ---: | ---: | ---: | ---: | ---: | ---:|
| Day 0 | 1 | 0 | 0 | 0 | 0 | **0.2** |
| Day 1 | 2 | 1 | 5 | 9 | 1 | **3.6** |
| Day 2 | 4 | 4 | 1 | 4 | 3 | **3.2** |
| Day 3 | 4 | 2 | 0 | 0 | 1 | **1.4** |
| Day 4 | 0 | 7 | 1 | 4 | 0 | **2.4** |
| Day 5 | 16 | 1 | 0 | 3 | 6 | **5.2** |
| Day 6 | 4 | 0 | 4 | 2 | 2 | **2.4** |

---

#### 2. Retrain-Aware Replay (Seeds 0 and 1, 7 Days, margin=300s)
Replayed through `Detector` emulating the running agent:
- Cold start (limits only) for hour 0 and hour 1.
- Retraining attempted every `retrain_interval_s = 3600.0` (720 samples) from the last `train_window_s = 86400.0` (up to 17,280 samples) using `select_training_samples(window, margin_s=300.0)`.
- `Sample.during_incident` set to `detector.incident_open` before observation.
- Between retrains, scored the next 720 samples in one batch and replayed sequentially.

##### Daily Performance
| Replay Run | Day | Opens | READYs | Flagged Share (%) |
|---|---|---:|---:|---:|
| Seed 0 (margin=300s) | Day 0 | 667 | 15 | 50.32% |
| Seed 0 (margin=300s) | Day 1 | 663 | 8 | 67.27% |
| Seed 0 (margin=300s) | Day 2 | 646 | 18 | 65.19% |
| Seed 0 (margin=300s) | Day 3 | 647 | 12 | 65.93% |
| Seed 0 (margin=300s) | Day 4 | 708 | 17 | 60.27% |
| Seed 0 (margin=300s) | Day 5 | 699 | 22 | 64.68% |
| Seed 0 (margin=300s) | Day 6 | 695 | 18 | 67.98% |
| Seed 1 (margin=300s) | Day 0 | 393 | 48 | 66.73% |
| Seed 1 (margin=300s) | Day 1 | 340 | 43 | 83.26% |
| Seed 1 (margin=300s) | Day 2 | 423 | 80 | 81.23% |
| Seed 1 (margin=300s) | Day 3 | 465 | 88 | 78.28% |
| Seed 1 (margin=300s) | Day 4 | 579 | 69 | 70.69% |
| Seed 1 (margin=300s) | Day 5 | 382 | 72 | 82.74% |
| Seed 1 (margin=300s) | Day 6 | 416 | 62 | 82.85% |

##### Retrain Milestones (Seed 0, margin=300s)
| Hour | Window Size | Kept Samples | Result None? | Lower Thresh | Upper Thresh |
|---:|---:|---:|:---:|---:|---:|
| 0 | 0 | 0 | True | None (cold start) | None (cold start) |
| 1 | 720 | 720 | True | None (cold start) | None (cold start) |
| 2 | 1440 | 1440 | False | 0.1189 | 0.1692 |
| 3 | 2160 | 1807 | False | 0.1169 | 0.1715 |
| 4 | 2880 | 1841 | False | 0.1213 | 0.1603 |
| 5 | 3600 | 2027 | False | 0.1135 | 0.1662 |
| 24 | 17280 | 2222 | False | 0.1173 | 0.1634 |
| 48 | 17280 | 149 | True | 0.1090 | 0.1707 |
| 72 | 17280 | 441 | True | 0.1090 | 0.1707 |
| 96 | 17280 | 176 | True | 0.1090 | 0.1707 |
| 120 | 17280 | 235 | True | 0.1090 | 0.1707 |
| 144 | 17280 | 192 | True | 0.1090 | 0.1707 |
| 167 | 17280 | 124 | True | 0.1090 | 0.1707 |

*(In Seed 0, 144 of 168 hourly retrain attempts returned `None` due to clean sample starvation; retraining effectively froze at Hour 33).*

##### Retrain Milestones (Seed 1, margin=300s)
| Hour | Window Size | Kept Samples | Result None? | Lower Thresh | Upper Thresh |
|---:|---:|---:|:---:|---:|---:|
| 0 | 0 | 0 | True | None (cold start) | None (cold start) |
| 1 | 720 | 720 | True | None (cold start) | None (cold start) |
| 2 | 1440 | 1440 | False | 0.1145 | 0.1439 |
| 3 | 2160 | 1522 | False | 0.1196 | 0.1498 |
| 4 | 2880 | 1545 | False | 0.1112 | 0.1427 |
| 5 | 3600 | 1567 | False | 0.1117 | 0.1481 |
| 24 | 17280 | 1630 | False | 0.1003 | 0.1322 |
| 48 | 17280 | 102 | True | 0.1003 | 0.1322 |
| 72 | 17280 | 21 | True | 0.1003 | 0.1322 |
| 96 | 17280 | 14 | True | 0.1003 | 0.1322 |
| 120 | 17280 | 69 | True | 0.1003 | 0.1322 |
| 144 | 17280 | 81 | True | 0.1003 | 0.1322 |
| 167 | 17280 | 4 | True | 0.1003 | 0.1322 |

*(In Seed 1, 145 of 168 attempts returned `None`; retraining froze at Hour 28).*

---

#### 3. Sensitivity to Exclusion Margin (Seed 0: margin=0s vs 60s vs 300s)

##### Daily Performance Comparison
| Replay Run | Day | Opens | READYs | Flagged Share (%) |
|---|---|---:|---:|---:|
| Seed 0 (margin=0s) | Day 0 | 333 | 3 | 13.90% |
| Seed 0 (margin=0s) | Day 1 | 440 | 3 | 16.98% |
| Seed 0 (margin=0s) | Day 2 | 394 | 0 | 14.97% |
| Seed 0 (margin=0s) | Day 3 | 369 | 3 | 13.09% |
| Seed 0 (margin=0s) | Day 4 | 361 | 0 | 13.45% |
| Seed 0 (margin=0s) | Day 5 | 393 | 5 | 15.45% |
| Seed 0 (margin=0s) | Day 6 | 431 | 1 | 16.19% |
| Seed 0 (margin=60s) | Day 0 | 483 | 13 | 44.80% |
| Seed 0 (margin=60s) | Day 1 | 455 | 120 | 86.21% |
| Seed 0 (margin=60s) | Day 2 | 422 | 149 | 88.80% |
| Seed 0 (margin=60s) | Day 3 | 427 | 141 | 87.85% |
| Seed 0 (margin=60s) | Day 4 | 587 | 167 | 82.51% |
| Seed 0 (margin=60s) | Day 5 | 293 | 82 | 90.45% |
| Seed 0 (margin=60s) | Day 6 | 301 | 94 | 90.67% |
| Seed 0 (margin=300s) | Day 0 | 667 | 15 | 50.32% |
| Seed 0 (margin=300s) | Day 1 | 663 | 8 | 67.27% |
| Seed 0 (margin=300s) | Day 2 | 646 | 18 | 65.19% |
| Seed 0 (margin=300s) | Day 3 | 647 | 12 | 65.93% |
| Seed 0 (margin=300s) | Day 4 | 708 | 17 | 60.27% |
| Seed 0 (margin=300s) | Day 5 | 699 | 22 | 64.68% |
| Seed 0 (margin=300s) | Day 6 | 695 | 18 | 67.98% |

##### Starvation & Drift Across Margins
- **margin=0s**:
  - Attempts with result=None: **2** (only Hour 0 and Hour 1 before 1000 samples exist).
  - Kept samples range (Hours 2..167): **1,440 to 15,361** (no starvation).
  - Lower threshold range: 0.0847 to 0.1189 ($\Delta = 0.0342$).
  - Upper threshold range: 0.1401 to 0.1703 ($\Delta = 0.0301$).
  - Total READY events over 7 days: **15** (mean 2.1/day). Flagged share: **13%–17%**.
- **margin=60s**:
  - Attempts with result=None: **135 of 168** (starvation sets in from Day 1).
  - Kept samples range: 114 to 6,394 (starved down to ~100–300 samples after Day 1).
  - Total READY events over 7 days: **866** (chattering feedback loop). Flagged share: **82%–91%**.
- **margin=300s**:
  - Attempts with result=None: **144 of 168** (starvation from Hour 33 onward).
  - Kept samples range: 97 to 2,222 (starved down to ~100–400 samples after Day 1).
  - Total READY events over 7 days: **110** (mean 15.7/day). Flagged share: **50%–68%**.

---

#### 4. Diagnostic Conclusions

1. **Does selection starve the Retrainer?**
   **YES, severely under `margin=300s` and `margin=60s`.**
   In normal data, natural noise bursts trigger periodic false opens (~300–600 opens/day). With `margin=300s`, every open causes `select_training_samples` to discard both the incident run and an additional 300 seconds (60 samples) before the run. With hundreds of opens per day, the pre-incident exclusion margins alone attempt to subtract $600 \times 60 = 36,000$ samples from a 17,280-sample rolling window. Consequently, kept clean samples plummet to 4–400 samples, well below `min_train_samples = 1000`. In Seed 0, 144 of 168 retrains failed with `None`; in Seed 1, 145 failed.
   Under `margin=0s`, selection **does not starve**: 166 of 168 retrains succeed, consistently retaining 12,000–15,361 clean samples.

2. **Do thresholds drift across retrains?**
   - Under `margin=300s`: Thresholds **freeze** after the first day because retraining is starved. In Seed 0, thresholds remained frozen from Hour 33 to Hour 167 (lower=0.1090, upper=0.1707).
   - Under `margin=0s`: Thresholds **adapt smoothly** to baseline disk drift ($+0.005\%$/min), drifting from lower=0.0847 / upper=0.1401 on Day 0 to lower=0.1189 / upper=0.1703 by Day 6 ($\Delta \approx +0.034$).

3. **Is the retrain-aware false-alarm rate higher or lower than the static report's?**
   - Under `margin=300s`: The retrain-aware false-alarm rate is **MUCH HIGHER** than the static report's.
     - Static report (trained on clean 17,280 baseline): Mean 354 opens/day, 2.6 READY/day, normal samples unflagged.
     - Retrain-aware (`m=300s`): ~670 opens/day, 16 READY/day (Seed 0) and ~415 opens/day, 69 READY/day (Seed 1), with **50%–83% of normal operation flagged as `during_incident`**!
     The root cause is a toxic feedback loop: an early retrain on a small 1,440-sample window sets slightly noisy thresholds; frequent false opens keep `during_incident` active; the 300s margin starves all subsequent retrains, permanently locking the detector into the starved model.
   - Under `margin=0s`: The retrain-aware false-alarm rate for READY events is **LOWER** than the static report's (**0–5 READY/day, mean 2.1/day** vs 2.6/day in the static report), because continuous retraining successfully tracks normal disk drift without starvation.

4. **Runtime Note**:
   The full diagnostic (Part 1 across 5 seeds, Part 2 across Seeds 0 and 1, and Part 3 across 2 sensitivity margins) executed in **~75 seconds wall-clock time**, well within the 20-minute budget.

---

### D10c report (synthetic, Mac, not final)

Design changes approved by the developer for this prompt:
1. `during_incident` now means "confirmed incident" (`incident_confirmed` = tracker's `ready` state, True from `READY_FOR_PLANNING` until `CLEARED`).
2. `exclusion_margin_s` default changed from 300.0 to 1800.0 (written approval).
3. Starvation visibility: new `DetectorStats.starved` counter, `ThresholdAlert` for one-warning-per-run with recovery INFO.
4. Retrain-aware replay engine in `report_replay.py`, integrated into report CLI (`--replay-seeds N`, default 2).

#### Full printed report (`make detector-report`, 5 seeds, replay 2 seeds)

Wall-clock time: **2:00.80 total** (119.28s user, 1.40s system, 99% cpu).

```
MENDRO DETECTION EVALUATION REPORT
================================================================================
SYNTHETIC DATA. Not final. service_down and config_error signatures are placeholders until V1.

Configuration Summary:
  Seeds: 5 (base_seed=1234)
  Training: 17280 samples (24.0 h at 5.0s interval)
  Held-out Normal: 120960 samples (168.0 h at 5.0s interval)
  Fault Episodes: 3000 samples (onset: 1000, duration: 1000)
  Threshold Percentiles: lower=99.0%, upper=99.9%
  Persistence Window: 3-of-5 (clear: 5)
  Fixed limits: cpu 90.0%, ram 90.0%, disk 90.0%, growth 2.0%/min
  Mean thresholds: lower=0.1053, upper=0.1591
  Versions: numpy=2.5.4, scikit-learn=1.9.1

--------------------------------------------------------------------------------
1. Detections per Fault and Mode
--------------------------------------------------------------------------------
Fault             Mode               Attrib.  Raw      Sources (M/L/None)   Time to Open       Time to Ready
-------------------------------------------------------------------------------------------------------------------
disk_temp_files   model_plus_limits  1.000    1.000    5 / 0 / 0            55.0s/70.0s/140.0s 315.0s/955.0s/2120.0s
disk_temp_files   limits_only        1.000    1.000    0 / 5 / 0            3495.0s/3495.0s/3495.0s 3505.0s/3505.0s/3505.0s
disk_logs         model_plus_limits  1.000    1.000    5 / 0 / 0            15.0s/30.0s/110.0s 690.0s/925.0s/2500.0s
disk_logs         limits_only        0.000    0.000    0 / 0 / 5            n/a                n/a
memory_leak       model_plus_limits  0.200    0.200    1 / 0 / 4            65.0s/515.0s/1700.0s 2590.0s/2590.0s/2590.0s
memory_leak       limits_only        0.000    0.000    0 / 0 / 5            n/a                n/a
service_down      model_plus_limits  0.000    0.000    0 / 0 / 5            0.0s/20.0s/1850.0s n/a
service_down      limits_only        0.000    0.000    0 / 0 / 5            n/a                n/a
config_error      model_plus_limits  1.000    1.000    1 / 4 / 0            0.0s/0.0s/5.0s     55.0s/1035.0s/2580.0s
config_error      limits_only        1.000    1.000    0 / 5 / 0            45.0s/1025.0s/4600.0s 55.0s/1035.0s/4610.0s

--------------------------------------------------------------------------------
2. Anomaly Score Saturation per Fault (Model Mode)
--------------------------------------------------------------------------------
Fault             Fault Med  Ctrl Med   Fault p95  Ctrl p95   F > Lower  C > Lower  F > Upper  C > Upper
-------------------------------------------------------------------------------------------------
disk_temp_files   0.0801     -0.0580    0.1367     0.0507     15.1%      0.8%       3.3%       0.1%
disk_logs         0.0834     -0.0400    0.1422     0.0606     17.5%      1.8%       3.6%       0.0%
memory_leak       0.0129     -0.0292    0.0977     0.0571     3.9%       1.9%       0.5%       0.1%
service_down      0.0437     -0.0430    0.0909     0.0708     2.3%       2.3%       0.0%       0.3%
config_error      0.1087     -0.0460    0.1610     0.0544     41.7%      1.2%       5.5%       0.1%
  (Reference thresholds: lower=0.1053, upper=0.1591)

--------------------------------------------------------------------------------
3. False Alarms and Rate Statistics per Mode
--------------------------------------------------------------------------------
Mode               Opens/h (mean/max)   Ready/h (mean/max)   Ready (Lim/Mod)  In-sample (L/U)   Held-out (L/U)
--------------------------------------------------------------------------------------------------------------
model_plus_limits  13.970 / 15.452      0.110 / 0.185        0 / 92           1.0% / 0.1%       3.4% / 0.5%
limits_only        0.000 / 0.000        0.000 / 0.000        0 / 0            1.0% / 0.1%       0.0% / 0.0%

--------------------------------------------------------------------------------
4. Acceptance Criteria Evaluation
--------------------------------------------------------------------------------
No pass criteria set (decision D11).

--------------------------------------------------------------------------------
5. Retrain-aware Replay (2 seeds, margin=1800.0s)
--------------------------------------------------------------------------------
Seed   Retrains (OK/Starv)    Opens/h (tot)    Ready/h (tot)    Flagged (%)   Final Thresh (L/U)
-------------------------------------------------------------------------------------------------
0      166 / 0                12.458 (2093)    0.065 (11)       0.1%          0.1063 / 0.1525
1      166 / 0                12.833 (2156)    0.089 (15)       0.1%          0.1015 / 0.1501
-------------------------------------------------------------------------------------------------
Worst:                        12.833           0.089
Mean:                         12.646           0.077

Wrote CSV report: ../evaluation/out/detector/report.csv
```

#### Plain reading

1. **Starvation eliminated.** Both replay seeds completed 166 of 166 attempted retrains successfully, 0 starved. In D10b (margin=300s, `during_incident` = incident open), 144–145 of 168 retrains returned None, starving the model after Hour 28–33.
2. **Flagged share collapsed.** Only 0.1% of normal samples are flagged `during_incident` (down from 50–83% in D10b). This is because `incident_confirmed` (True only from READY until CLEARED) covers far fewer samples than `incident_open` (True from every noise OPEN).
3. **False READY rate under live retraining is lower than the static report.** Replay worst seed: 0.089/h (15 events in 7 days ≈ 2.1/day). Static report: 0.110/h (mean across 5 seeds ≈ 2.6/day). The replay mean is 0.077/h.
4. **Thresholds remain stable across retrains.** Final thresholds: Seed 0 (0.1063 / 0.1525), Seed 1 (0.1015 / 0.1501), tracking the static report's mean (0.1053 / 0.1591) with normal variance.
5. **Fault detection unchanged.** The static report sections 1–4 are identical to the D10a report (before D10c changes) because static evaluation trains on clean baseline data and does not use `during_incident`.
6. **Report wall-clock time: 2:00.80** (the replay adds ~20s to the previous ~100s baseline).

#### D10c verification

- `make check`: **PASSED** — Ruff clean, Ruff format clean, Mypy strict clean (42 source files), Mypy all clean (104 source files), 13 architecture contracts kept, **741 tests passed** (98% coverage).
- `make test-live`: **PASSED** (8 tests).
- Coverage: `model.py` 100%, `detector.py` 100%, `report_replay.py` 100%, `service.py` 100%, `guard.py` 100%.

---

### T2 threshold gate result (synthetic, Mac)

- **Command**:
  ```bash
  python -m mendro.detector \
    --replay-seeds 5 \
    --min-detection-rate 1.0 \
    --required-faults disk_temp_files,disk_logs,config_error \
    --max-false-ready-per-hour 0.1
  ```
- **Exit code**: `0` (ALL CRITERIA PASSED)
- **Wall-clock time**: `274.42 real 270.32 user 3.84 sys` (4m 34.42s)
- **Generated files**:
  - `evaluation/out/detector/report.csv`
  - `evaluation/out/detector/detector_disk_temp_files.png`
  - `evaluation/out/detector/detector_disk_logs.png`
  - `evaluation/out/detector/detector_memory_leak.png`
  - `evaluation/out/detector/detector_service_down.png`
  - `evaluation/out/detector/detector_config_error.png`

#### Entire Printed Report

```
Running synthetic detection evaluation (5 seeds, 120960 normal samples, 17280 train samples)...
================================================================================
MENDRO DETECTION EVALUATION REPORT
================================================================================
SYNTHETIC DATA. Not final. service_down and config_error signatures are placeholders until V1.

Configuration Summary:
  Seeds: 5 (base_seed=1234)
  Training: 17280 samples (24.0 h at 5.0s interval)
  Held-out Normal: 120960 samples (168.0 h at 5.0s interval)
  Fault Episodes: 3000 samples (onset: 1000, duration: 1000)
  Threshold Percentiles: lower=99.0%, upper=99.9%
  Persistence Window: 3-of-5 (clear: 5)
  Fixed limits: cpu 90.0%, ram 90.0%, disk 90.0%, growth 2.0%/min
  Mean thresholds: lower=0.1053, upper=0.1591
  Versions: numpy=2.5.4, scikit-learn=1.9.1

--------------------------------------------------------------------------------
1. Detections per Fault and Mode
--------------------------------------------------------------------------------
Fault             Mode               Attrib.  Raw      Sources (M/L/None)   Time to Open       Time to Ready     
-------------------------------------------------------------------------------------------------------------------
disk_temp_files   model_plus_limits  1.000    1.000    5 / 0 / 0            55.0s/70.0s/140.0s 315.0s/955.0s/2120.0s
disk_temp_files   limits_only        1.000    1.000    0 / 5 / 0            3495.0s/3495.0s/3495.0s 3505.0s/3505.0s/3505.0s
disk_logs         model_plus_limits  1.000    1.000    5 / 0 / 0            15.0s/30.0s/110.0s 690.0s/925.0s/2500.0s
disk_logs         limits_only        0.000    0.000    0 / 0 / 5            n/a                n/a               
memory_leak       model_plus_limits  0.200    0.200    1 / 0 / 4            65.0s/515.0s/1700.0s 2590.0s/2590.0s/2590.0s
memory_leak       limits_only        0.000    0.000    0 / 0 / 5            n/a                n/a               
service_down      model_plus_limits  0.000    0.000    0 / 0 / 5            0.0s/20.0s/1850.0s n/a               
service_down      limits_only        0.000    0.000    0 / 0 / 5            n/a                n/a               
config_error      model_plus_limits  1.000    1.000    1 / 4 / 0            0.0s/0.0s/5.0s     55.0s/1035.0s/2580.0s
config_error      limits_only        1.000    1.000    0 / 5 / 0            45.0s/1025.0s/4600.0s 55.0s/1035.0s/4610.0s

--------------------------------------------------------------------------------
2. Anomaly Score Saturation per Fault (Model Mode)
--------------------------------------------------------------------------------
Fault             Fault Med  Ctrl Med   Fault p95  Ctrl p95   F > Lower  C > Lower  F > Upper  C > Upper 
-------------------------------------------------------------------------------------------------
disk_temp_files   0.0801     -0.0580    0.1367     0.0507     15.1%      0.8%       3.3%       0.1%      
disk_logs         0.0834     -0.0400    0.1422     0.0606     17.5%      1.8%       3.6%       0.0%      
memory_leak       0.0129     -0.0292    0.0977     0.0571     3.9%       1.9%       0.5%       0.1%      
service_down      0.0437     -0.0430    0.0909     0.0708     2.3%       2.3%       0.0%       0.3%      
config_error      0.1087     -0.0460    0.1610     0.0544     41.7%      1.2%       5.5%       0.1%      
  (Reference thresholds: lower=0.1053, upper=0.1591)

--------------------------------------------------------------------------------
3. False Alarms and Rate Statistics per Mode
--------------------------------------------------------------------------------
Mode               Opens/h (mean/max)   Ready/h (mean/max)   Ready (Lim/Mod)  In-sample (L/U)   Held-out (L/U)   
--------------------------------------------------------------------------------------------------------------
model_plus_limits  13.970 / 15.452      0.110 / 0.185        0 / 92           1.0% / 0.1%       3.4% / 0.5%      
limits_only        0.000 / 0.000        0.000 / 0.000        0 / 0            1.0% / 0.1%       0.0% / 0.0%      

--------------------------------------------------------------------------------
4. Acceptance Criteria Evaluation
--------------------------------------------------------------------------------
  min_detection_rate: PASS (observed: 1.000, limit: 1.000)
  max_false_ready_per_hour: PASS (observed: 0.089, limit: 0.100) (evaluated against replay)

--------------------------------------------------------------------------------
5. Retrain-aware Replay (5 seeds, margin=1800.0s)
--------------------------------------------------------------------------------
Seed   Retrains (OK/Starv)    Opens/h (tot)    Ready/h (tot)    Flagged (%)   Final Thresh (L/U)    
-------------------------------------------------------------------------------------------------
0      166 / 0                12.458 (2093)    0.065 (11)       0.1%          0.1063 / 0.1525       
1      166 / 0                12.833 (2156)    0.089 (15)       0.1%          0.1015 / 0.1501       
2      166 / 0                12.893 (2166)    0.071 (12)       0.1%          0.1034 / 0.1528       
3      166 / 0                12.679 (2130)    0.042 (7)        0.1%          0.1022 / 0.1575       
4      166 / 0                12.506 (2101)    0.048 (8)        0.1%          0.1001 / 0.1585       
-------------------------------------------------------------------------------------------------
Worst:                        12.893           0.089           
Mean:                         12.674           0.063           

Wrote CSV report: ../evaluation/out/detector/report.csv
Wrote figure: ../evaluation/out/detector/detector_disk_temp_files.png
Wrote figure: ../evaluation/out/detector/detector_disk_logs.png
Wrote figure: ../evaluation/out/detector/detector_memory_leak.png
Wrote figure: ../evaluation/out/detector/detector_service_down.png
Wrote figure: ../evaluation/out/detector/detector_config_error.png
```

#### Plain Reading and Gate Status

1. **Every criterion passed**:
   - `min_detection_rate`: observed `1.000` $\ge$ `1.000` (**PASS**). Required faults (`disk_temp_files`, `disk_logs`, `config_error`) all achieved 1.000 attributable detection rate in `model_plus_limits` mode.
   - `max_false_ready_per_hour`: observed `0.089` $\le$ `0.100` (**PASS**). Evaluated against the 5-seed retrain-aware replay (worst seed was Seed 1 at 0.089/h; 5-seed mean was 0.063/h).
   - `max_false_open_per_hour`: none specified (`report only`). Observed worst seed: `12.893` opens/h (mean `12.674` opens/h).
2. **Model vs Limits attribution**:
   - `disk_temp_files`: 5 / 0 / 0 (100% Model attribution).
   - `disk_logs`: 5 / 0 / 0 (100% Model attribution).
   - `config_error`: 1 / 4 / 0 (20% Model, 80% Limit attribution).
   - `memory_leak`: 1 / 0 / 4 (20% Model attribution).
   - `service_down`: 0 / 0 / 5 (invisible to instantaneous metric features).
   - Recorded finding: The model adds nothing beyond fixed limits for `config_error` (handled mostly by limit floor), `memory_leak` is weakly detected, and `service_down` is invisible. Signatures for `service_down` and `config_error` are placeholders until Phase V1.
3. **Decisions recorded**:
   - Decision 0009 (`docs/decisions/0009-detector-thresholds.md`) written with parameters, criteria, observed values, attributions, and honest limitations, marked **Pending Developer Sign-off**.
   - D13 (`llm_running` samples do not drive tracker) confirmed approved.
   - D1 to D13 plus D17 and D18 confirmed approved as recorded.

---

### Prompt D1 Summary: Plan, Gate, and Starting State

#### What Was Done
1. **Gate Verification & Branch Creation**:
   - Confirmed `T1-done` tag is present and pushed (`git tag -l "*T1*" -> T1-done`).
   - Verified T1 collector changes are cleanly merged into `main` (commit `b1b8bdd`).
   - Created short-lived branch `phase-T2-detector` from `main`.
2. **Detector Design Document**:
   - Applied developer-approved amendments to `docs/DETECTOR_DESIGN.md`:
     - Section 6.2: Stated that `Retrainer` calls `training_window(since, exclude_flagged=False)`, while `exclude_flagged=True` remains available for other callers.
     - Section 9: Documented that `select_training_samples(samples, margin_s)` is the single place in memory that excludes both flagged samples and unflagged samples within `exclusion_margin_s` before an incident run (because SQL exclusion strips incident onset markers).
     - Section 13: Updated the margin selection unit test specification to test both exclusions in one function.
   - Committed `docs/DETECTOR_DESIGN.md` alone as `docs: add detector design` (commit `27801d8`).
3. **Evaluation Output Directory Ignore**:
   - Added `evaluation/out/` to `.gitignore` in a dedicated commit (commit `ea656fa`).
4. **Decision Record 0008**:
   - Drafted `docs/decisions/0008-detector-design.md` detailing decisions D1 through D12 and recording the 5 approved conflict resolutions.
5. **Carried-Forward Note Correction**:
   - Updated the carried-forward note in `PROGRESS.md`: corrected the statement regarding `anomaly_score` ownership, noting that `anomaly_score` already exists in migration 1, and migration 2 adds `detection_level INTEGER`.

---

### T2 Starting State (Commands Actually Run)

1. **`make check` Verification Suite**:
   - *Command:* `DEVELOPER_DIR=/Library/Developer/CommandLineTools make check`
   - *Ruff Lint & Format:* `All checks passed!` across `backend` (57 files formatted).
   - *Mypy Strict Typecheck:* `Success: no issues found in 20 source files` (`models`, `verifier`, `collector`, `storage`).
   - *Mypy Backend Typecheck:* `Success: no issues found in 57 source files`.
   - *Import-Linter Contracts (`make arch`):* Analyzed 58 files, 118 dependencies. **7 kept, 0 broken**:
     1. `Verifier independence KEPT`
     2. `Planner independence from verifier KEPT`
     3. `Models independence KEPT`
     4. `Collector independence KEPT`
     5. `Storage independence KEPT`
     6. `OpenTelemetry isolation KEPT` (1 ignored import)
     7. `Psutil isolation KEPT` (2 ignored imports)
   - *Pytest Test Suite:* **317 passed, 7 deselected in 2.75s**. Overall line coverage **98%** (`src/mendro/collector/` at 99–100%).

2. **Exact `Sample` Model Fields (`backend/src/mendro/models/core.py`)**:
   ```python
   class Sample(BaseModel):
       model_config = ConfigDict(frozen=True)

       timestamp: float
       cpu_pct: float
       ram_pct: float
       disk_pct: float
       disk_growth_pct_per_min: float
       net_kbps: float
       during_incident: bool
       llm_running: bool
   ```

3. **Exact `CollectorSettings` Fields (`backend/src/mendro/config/settings.py`)**:
   ```python
   class CollectorSettings(BaseModel):
       model_config = ConfigDict(frozen=True)

       interval_s: float = Field(default=5.0)
       growth_window_s: float = Field(default=60.0)
       disk_path: str = Field(default="/")
       db_path: str = Field(default=".local/mendro.db")
       retention_days: int = Field(default=14)
       prune_interval_s: float = Field(default=3600.0)
       own_process_names: tuple[str, ...] = Field(default=())
       otel_enabled: bool = Field(default=True)
   ```

4. **Existing Policy Thresholds & Loader**:
   - *`backend/src/mendro/config/policy.yaml`*:
     ```yaml
     thresholds:
       disk_pct: 90
       ram_pct: 90
       cpu_pct: 90
       disk_growth_pct_per_min: 2
     ```
   - *`backend/src/mendro/models/core.py`*: `Policy.thresholds` typed as `dict[str, float]`.
   - *`backend/src/mendro/config/loader.py`*: `load_policy()` extracts `raw_data.get("thresholds", {})` and casts to `{str(k): float(v)}`.

5. **Current Storage Migrations (`backend/src/mendro/storage/schema.py`)**:
   - `PRAGMA user_version`: 1.
   - `TABLE_METRIC_SAMPLE` (`metric_sample`) columns from `_migration_v1`:
     - `id`: INTEGER PRIMARY KEY AUTOINCREMENT
     - `ts`: REAL NOT NULL
     - `cpu_pct`: REAL NOT NULL
     - `ram_pct`: REAL NOT NULL
     - `disk_pct`: REAL NOT NULL
     - `disk_growth_pct_per_min`: REAL NOT NULL
     - `net_kbps`: REAL NOT NULL
     - `during_incident`: INTEGER NOT NULL CHECK (during_incident IN (0,1))
     - `llm_running`: INTEGER NOT NULL CHECK (llm_running IN (0,1))
     - `anomaly_score`: REAL (nullable)
     - Index: `CREATE INDEX idx_metric_sample_ts ON metric_sample(ts);`
   - *Fact confirmed:* `anomaly_score` already exists in migration 1; migration 2 adds `detection_level INTEGER`.

6. **Dependencies & Environment (`backend/requirements.txt` vs `pip freeze`)**:
   - All 5 required detector libraries are pinned in `backend/requirements.txt` and match installed virtual environment versions exactly:
     - `APScheduler==3.11.3`
     - `matplotlib==3.11.2`
     - `numpy==2.5.4`
     - `pandas==3.1.1`
     - `scikit-learn==1.9.1`
   - *Exact install commands needed:* **NONE** (Decision D12).

7. **Composition Root Wiring (`backend/src/mendro/main.py`)**:
   - `build_collector_service(settings, stack, clock, flags)` manages resources via `ExitStack`:
     - Validates settings and logs `settings.config_warnings()`.
     - Initializes `OwnProcessSet(own_process_names=settings.own_process_names)`.
     - Initializes `PsutilReader(disk_path=settings.disk_path, own=own_processes)`.
     - Builds `Collector.from_settings(settings, reader, clock, flags)`.
     - Opens and registers `SqliteSampleRepository(settings.db_path)` in `stack`.
     - If `settings.otel_enabled`, registers `OtelSampleExporter()` in `stack`.
     - Instantiates and returns `CollectorService(collector, store=repo, clock, settings, exporter=exporter, pruner=repo)`.

8. **Git Ignore Configuration (`.gitignore`)**:
   - `.local/` (line 26)
   - `*.db` (line 27)
   - `evaluation/out/` (line 35, committed in `ea656fa`)

---

### Five Approved Conflict Resolutions

1. **Lead-In Margin Exclusion in `select_training_samples`**:
   - *Conflict:* SQL filtering (`WHERE during_incident = 0`) in `SqliteSampleRepository.training_window` drops flagged rows in SQL, destroying the timestamp markers needed to identify when incident runs began and calculate the 300s pre-incident exclusion window.
   - *Approved Resolution:* The `Retrainer` calls `training_window(since, exclude_flagged=False)`. A pure function `select_training_samples(samples, margin_s)` performs the single in-memory exclusion of (a) flagged samples (`during_incident=1` or `llm_running=1`) and (b) unflagged samples falling within `exclusion_margin_s` prior to any incident onset.
2. **Collector Service Exporter Fan-Out**:
   - *Conflict:* `CollectorService` expects a single `SampleExporter` instance, but telemetry and detection both need sample streams.
   - *Approved Resolution:* Implement `FanOutExporter` in `backend/src/mendro/collector/fanout.py` implementing `SampleExporter`. It sequentially invokes child exporters (`OtelSampleExporter`, `DetectionStep`), isolates errors, and aggregates failures into a combined `ExportError`.
3. **Evaluation Output Directory**:
   - *Conflict:* `evaluation/out/` did not exist on disk and was missing from `.gitignore`.
   - *Approved Resolution:* Added `evaluation/out/` to `.gitignore` in a dedicated commit.
4. **Internal Detection Types**:
   - *Conflict:* `Detection` and `DetectionLevel` enums did not exist in the codebase.
   - *Approved Resolution:* Define `DetectionLevel`, `DetectionMode`, `DetectionSource`, `EventType`, `IncidentEvent`, and `Detection` in `backend/src/mendro/detector/types.py` as detector-internal types, preserving `models/` independence.
5. **Frontend Cold-Start Type Seam**:
   - *Conflict:* Frontend `ScoredSample.anomaly_score: number` and `Overview.thresholds: { lower, upper }` in `frontend/src/lib/types.ts` are non-nullable. In cold start, the detector emits `score = None` and has no fitted thresholds.
   - *Approved Resolution:* Documented as a known API seam to be addressed in Decision 0007 (API reconciliation). The frontend code is not touched in T2.

---

### Section 15 Decisions Table (D1 – D12)

| # | Decision | Recommended | Approved by developer |
|---|---|---|---|
| D1 | Threshold percentiles | 99.0 and 99.9, calibrated on training scores, checked on held-out run | approved (2026-11-21) |
| D2 | Fixed limits stay as a hard floor after cold start | Yes (`level = max(model, limit)`) | approved (2026-11-21) |
| D3 | Close rule | 5 consecutive normal samples | approved (2026-11-21) |
| D4 | Gap rule | Gap over 30 s resets persistence and clear counters, keeps incident | approved (2026-11-21) |
| D5 | Training exclusion margin before incident runs | 300 s lead-in margin excluded in memory | approved (2026-11-21) |
| D6 | Cold start length and retraining | 1000 samples minimum, 24 h rolling window, check every 300 s, max model age 3600 s | approved (2026-11-21) |
| D7 | Cold start output | `score = None`, level from fixed limits only | approved (2026-11-21) |
| D8 | Storage and wiring | `FanOutExporter` plus `DetectionStep`, migration 2 adds `detection_level`, `write_detection` | approved (2026-11-21) |
| D9 | Model persistence | None. No pickle. Retrain from SQLite upon restart | approved (2026-11-21) |
| D10 | Flags | `DetectorFlags` supplies `during_incident`. `llm_running` stays `False` until T4 | approved (2026-11-21) |
| D11 | Report pass criteria | Developer sets them after seeing real output of `make detector-report` | approved (2026-11-21; criteria set at T2 gate) |
| D12 | New dependencies | None. numpy, scikit-learn, pandas, matplotlib, APScheduler already pinned and installed | approved (2026-11-21) |

*Note: The T2 plan (D2 to D10) and decisions D1 to D12 were approved by the developer on 2026-11-21. D11 (report pass criteria) and the final percentiles remain to be confirmed at the T2 gate.*

---

### Phase T2 Detailed Implementation Plan (Prompts D1 – D10)

#### Prompt D1: Plan and Gate (This Prompt)
- **Files Created/Changed:** `docs/DETECTOR_DESIGN.md`, `.gitignore`, `docs/decisions/0008-detector-design.md`, `PROGRESS.md`.
- **Tests Written:** None (planning only).
- **Commands Run:** `git tag --list`, `git branch --show-current`, `git status`, `git checkout -b phase-T2-detector`, `make check`, `pip freeze`.

#### Prompt D2: Contracts, Settings, Features, Limits, and Arch
- **Files to Create/Change:**
  - `backend/src/mendro/detector/types.py` (`DetectionLevel`, `DetectionMode`, `DetectionSource`, `EventType`, `IncidentEvent`, `Detection`).
  - `backend/src/mendro/detector/ports.py` (`TrainingSource`, `ScoreSink`).
  - `backend/src/mendro/detector/features.py` (`FEATURE_NAMES`, `to_features(sample)`, `to_matrix(samples)`).
  - `backend/src/mendro/detector/limits.py` (`FixedLimits` from `policy.thresholds`, `breached(sample)`).
  - `backend/src/mendro/config/settings.py` (`DetectorSettings`).
  - `backend/pyproject.toml` (import-linter contracts: Detector independence, Sklearn isolation, APScheduler isolation, No model serialization).
  - `Makefile` (`typecheck` includes `backend/src/mendro/detector`).
- **Tests to Write:**
  - `backend/tests/detector/test_types.py` (immutability, ordering of `DetectionLevel`: UPPER > LOWER > NORMAL).
  - `backend/tests/detector/test_features.py` (exact 5 feature values extracted, order preserved, non-finite guard raises ValueError, 2D matrix stacking).
  - `backend/tests/detector/test_limits.py` (fixed limit breaches on 4 metrics: cpu, ram, disk, growth; boundary equality checks; normal samples pass).
  - `backend/tests/config/test_detector_settings.py` (defaults, bounds validation: percentiles, persistence m <= n, gap > interval, min_train_samples >= 100).
  - `backend/tests/test_arch.py` (test detector independence and isolation contracts).
- **Commands to Run:** `make lint`, `make typecheck`, `make arch`, `make test`, `make check`.

#### Prompt D3: Synthetic Data Generator
- **Files to Create/Change:**
  - `backend/src/mendro/detector/synthetic.py` (`FaultLabel`, `SyntheticDataset`, `generate_synthetic_stream(seed, duration_s, interval_s, fault_shape)`).
  - Normal load generator (CPU 15–35%, RAM 40–55% drift, disk slow linear climb, network log-normal bursts).
  - Five fault shapes: `disk_temp_files` (fast ramp), `disk_logs` (slower ramp), `memory_leak` (monotonic RAM climb), `service_down` (service metrics drop), `config_error` (abnormal CPU/disk surge).
- **Tests to Write:**
  - `backend/tests/detector/test_synthetic.py` (determinism given seed, normal load bounds, fault shape ramps, onset/end labels, zero NaNs/infs, positive net_kbps, clamped percentages [0, 100]).
- **Commands to Run:** `make lint`, `make typecheck`, `make arch`, `make test`, `make check`.

#### Prompt D4: Model and Thresholds
- **Files to Create/Change:**
  - `backend/src/mendro/detector/thresholds.py` (`calculate_thresholds(scores, lower_pct, upper_pct)` with strict `upper > lower` check).
  - `backend/src/mendro/detector/model.py` (`ModelBundle` frozen model holding forest, lower, upper, trained_at, n_samples; `fit_bundle(samples, settings)`; `score_sample(bundle, sample)`; `sample_to_level(bundle, sample, limits)`).
- **Tests to Write:**
  - `backend/tests/detector/test_thresholds.py` (percentile calculations, strictly greater-than check, invalid percentile bounds rejected).
  - `backend/tests/detector/test_model.py` (IsolationForest training, deterministic scoring for same seed, fault samples scored higher than normal median, rejection of constant features or too few samples, bundle immutability, thread-safe bundle reference swap).
- **Commands to Run:** `make lint`, `make typecheck`, `make arch`, `make test`, `make check`.

#### Prompt D5: Persistence Window and Incident Tracker
- **Files to Create/Change:**
  - `backend/src/mendro/detector/persistence.py` (`PersistenceWindow(m=3, n=5)` sliding window).
  - `backend/src/mendro/detector/tracker.py` (`IncidentTracker` tracking `IDLE` / `OPEN`, sequence counters, emitting `OPENED`, `READY_FOR_PLANNING`, `CLEARED`, gap resets).
- **Tests to Write:**
  - `backend/tests/detector/test_persistence.py` (unit tests: 3 of 5 rule, fewer than 5 samples window handling, reset).
  - `backend/tests/detector/test_tracker.py` (unit tests: open transition, ready emitted at most once, 5 normal samples clear hysteresis, seq increment on reopen, gap > 30s counter reset preserving incident state).
  - Property tests with Hypothesis (`derandomize=True`, `deadline=None`):
    - `READY_FOR_PLANNING` emitted at most once per incident and never without prior `OPENED`.
    - `CLEARED` only emitted after at least `clear_samples` consecutive `NORMAL` samples.
    - Persistence never triggers ready with fewer than `m` upper samples.
- **Commands to Run:** `make lint`, `make typecheck`, `make arch`, `make test`, `make check`.

#### Prompt D6: Detector and DetectorFlags
- **Files to Create/Change:**
  - `backend/src/mendro/detector/detector.py` (`Detector(bundle, limits, tracker, settings)` implementing `observe(sample) -> Detection`, cold start mode when bundle is None, hard floor enforcement `level = max(model, limit)`, gap handling).
  - `backend/src/mendro/detector/flags.py` (`DetectorFlags(tracker)` satisfying `FlagProvider` structurally).
- **Tests to Write:**
  - `backend/tests/detector/test_detector.py` (cold start returns `score=None` and `mode=COLD_START`, fixed limits hard floor, tie-breaking `LIMIT` over `MODEL`, bundle atomic swap, end-to-end sample observation to Detection output).
  - `backend/tests/detector/test_flags.py` (`during_incident()` reflects tracker state, `llm_running()` returns `False`).
- **Commands to Run:** `make lint`, `make typecheck`, `make arch`, `make test`, `make check`.

#### Prompt D7: Retraining (Selection, Retrainer, DetectorService)
- **Files to Create/Change:**
  - `backend/src/mendro/detector/retrain.py` (`select_training_samples(samples, margin_s)` pure function excluding flagged samples and lead-in margin; `Retrainer(source, settings)`).
  - `backend/src/mendro/detector/service.py` (`DetectorService` using APScheduler background job `detector-retrain`, single-use start/stop, graceful error isolation with documented catch-all).
- **Tests to Write:**
  - `backend/tests/detector/test_retrain.py` (pure selection drops during_incident/llm_running samples, drops unflagged samples within margin_s before incident start, preserves unrelated samples; property test asserting selection never returns a flagged sample; Retrainer returns None on insufficient data without raising; successful retrain produces valid bundle).
  - `backend/tests/detector/test_service.py` (recording scheduler verifies job configuration `max_instances=1`, `coalesce=True`; leaves cold start when data is ready; retains old bundle on retrain failure; counts failures; idempotent stop; real scheduler test bounded by `threading.Event`).
- **Commands to Run:** `make lint`, `make typecheck`, `make arch`, `make test`, `make check`.

#### Prompt D8: Storage Migration 2, FanOutExporter, DetectionStep, main.py
- **Files to Create/Change:**
  - `backend/src/mendro/storage/schema.py` (`_migration_v2` adding `detection_level INTEGER` to `metric_sample`).
  - `backend/src/mendro/storage/sample_repository.py` (`write_detection(timestamp, score, level)`).
  - `backend/src/mendro/collector/fanout.py` (`FanOutExporter(*exporters)` implementing `SampleExporter`, aggregated `ExportError`).
  - `backend/src/mendro/detector/step.py` (`DetectionStep(detector, sink)` implementing `SampleExporter`).
  - `backend/src/mendro/main.py` (`build_detector_service(...)` factory, wiring `FanOutExporter` and `DetectorFlags`).
- **Tests to Write:**
  - `backend/tests/storage/test_schema_v2.py` (migration 2 applies cleanly to v1 database, PRAGMA user_version becomes 2, detection_level nullable column added).
  - `backend/tests/storage/test_sample_repository_detection.py` (`write_detection` updates correct row by timestamp, missing timestamp raises StorageError).
  - `backend/tests/collector/test_fanout.py` (each child called independently, raises one ExportError if any child fails, does not starve other exporters).
  - `backend/tests/detector/test_step.py` (`DetectionStep.export` calls `Detector.observe` and `ScoreSink.write_detection`).
  - `backend/tests/test_main.py` (composition root integration test with fakes wiring collector, fanout exporter, detector step, and flags).
- **Commands to Run:** `make lint`, `make typecheck`, `make arch`, `make test`, `make check`.

#### Prompt D9: Detector Report and Live Smoke Test
- **Files to Create/Change:**
  - `backend/src/mendro/detector/report.py` (`run_detector_report(seeds, out_dir)`, command-line entry point).
  - `Makefile` (`detector-report` target runs `python -m mendro.detector.report`).
- **Tests to Write:**
  - `backend/tests/detector/test_report.py` (runs synthetic simulation across 5 seeds, verifies output table generation, CSV generation `evaluation/out/detector_report.csv`, and figure generation per fault shape).
  - Live opt-in test (`backend/tests/detector/test_live_detector.py` marked `@pytest.mark.live` with real collector + `DetectorFlags` on macOS).
- **Commands to Run:** `make detector-report`, `make test-live`, `make check`.

#### Prompt D10: Standards Audit, Review, Gate, and Sign-off
- **Files to Create/Change:**
  - `PROGRESS.md` (standards audit against the 10 engineering standards, unused code review, design "as built" record, report results table, threshold gate sign-off request).
- **Tests to Write:**
  - Final full suite verification, zero skipped tests, strict coverage check (>= 90% on `detector/`).
- **Commands to Run:** `make check`.

---

## Phase T1: Collector

### Prompt 2 Summary: Ports, Settings, Fakes, and Architecture Contract

#### What Passed
1. **Collector Ports (`backend/src/mendro/collector/ports.py`)**:
   - `ReadError(Exception)` defined as the sole reader-side error type.
   - `RawReading` frozen Pydantic model with fields `cpu_pct`, `ram_pct`, `disk_pct` (floats clamped to [0.0, 100.0], rejecting NaN and inf) and `net_bytes_total` (non-negative int).
   - `@runtime_checkable` protocols: `RawReader`, `FlagProvider`, `SampleStore`, `SampleExporter`.
   - `NullFlags` implementation returning `False` for both `during_incident()` and `llm_running()`.
   - Zero prohibited imports; typed with full docstrings. Tested in `tests/collector/test_ports.py` (22 tests passing).
2. **Collector Settings (`backend/src/mendro/config/settings.py`)**:
   - `CollectorSettings` frozen Pydantic model with exact design defaults: `interval_s=5.0`, `growth_window_s=60.0`, `disk_path="/"`, `db_path=".local/mendro.db"`, `retention_days=14`, `own_process_names=()`, `otel_enabled=True`.
   - Validation rules enforced: `interval_s > 0`, `growth_window_s >= 3 * interval_s`, `retention_days >= 1`.
   - `config_warnings()` returns warning when `db_path` is located under `disk_path` (resolved absolute paths), empty otherwise. Tested in `tests/config/test_collector_settings.py` (13 tests passing).
3. **Collector Fakes (`backend/src/mendro/collector/fakes.py`)**:
   - `FakeReader`: ordered sequence replay of `RawReading` or `ReadError`, raises `ReadError("script exhausted")` when depleted, tracks `prime_calls` and `read_calls`.
   - `FakeFlags`: settable `incident` and `llm` boolean attributes.
   - `InMemorySampleStore`: records samples in order, supports `fail_next` switch/counter raising `RuntimeError("store down")` for error isolation testing.
   - `RecordingExporter`: records exports in order, supports `fail_next` switch/counter.
   - `make_reading(**overrides)`: helper providing valid raw readings with test defaults. Tested in `tests/collector/test_fakes.py` (15 tests passing).
4. **Architecture Contract & Tooling (`backend/pyproject.toml`, `Makefile`)**:
   - Added `Collector independence` import-linter contract forbidding `mendro.collector` from importing verifier, planners, matcher, explain, api, notify, executor, storage, or evidence.
   - Demonstrated contract enforcement via deliberate violation test (failed with `Collector independence BROKEN` and then cleanly reverted).
   - Added `test_collector_has_no_dependencies_on_forbidden_mendro_layers` in `tests/test_arch.py`.
   - Updated `backend/pyproject.toml` to enforce `strict = true` mypy checks on `mendro.collector.*`.
   - Updated `Makefile` typecheck target to strictly verify `backend/src/mendro/collector/`.
   - Total test suite: 70 passed in 0.30s. Total backend coverage 95%, with `src/mendro/collector/` at 100% line coverage.

#### What Failed
- Nothing. All gates, linters, strict type checks, architecture contracts, and unit tests passed cleanly.

#### What is Next
- Prompt 3: `DiskGrowthTracker` and `RateCalculator` (pure logic, property tests with Hypothesis).

### Prompt 3 Summary: DiskGrowthTracker and RateCalculator

#### What Was Built
1. **`backend/src/mendro/collector/rates.py`** — two pure calculators, standard library only:
   - `DiskGrowthTracker(window_s, min_points=3)`: sliding-window least-squares slope of disk usage over time, returned as %/min (signed). Evicts aged-out points, resets on clock discontinuity, guards against zero variance, non-finite inputs, and overflow.
   - `RateCalculator()`: cumulative byte-counter → kbps throughput. Re-baselines on first call, counter reset, or time anomaly. Long gaps are honestly averaged (no artificial spike). Guards against overflow and negative rates.
   - Named constants: `BITS_PER_BYTE`, `BITS_PER_KILOBIT`, `SECONDS_PER_MINUTE`.
2. **`backend/tests/collector/test_rates.py`** — 36 tests (unit + Hypothesis property-based):
   - Example-based: rising/flat/falling slope, window eviction, clock discontinuity, non-finite input rejection, reset, exact throughput, counter reset, long gap averaging, overflow guards.
   - Property-based (4 tests, `derandomize=True`): linear ramp matches expected slope, result always finite, rate always finite and non-negative, time-shift invariance.

#### Coverage
- `rates.py`: **100% line coverage** (72 statements, 0 missed).
- Three targeted edge-case tests hit the defensive branches (zero variance via subnormal timestamps, slope overflow to infinity, rate overflow to infinity).

#### Gates Passed
- `ruff check` + `ruff format --check`: clean.
- `mypy --strict` on models + collector: 0 issues (9 files).
- `mypy` on full backend: 0 issues (36 files).
- `lint-imports`: 4 contracts kept, 0 broken (Verifier, Planner, Models, Collector independence).
- `pytest`: 106 passed. Full backend coverage 96%.

#### What Failed
- Nothing. All gates passed cleanly.

#### What is Next
- Prompt 4: `OwnProcessSet`.

### Prompt 4 Summary: OwnProcessSet

#### What Was Built
1. **`backend/src/mendro/collector/own_processes.py`** — Own-process discovery and measurement for self-exclusion:
   - `OwnUsage`: frozen Pydantic model (`cpu_core_pct`, `rss_bytes`, `process_count`, `failed_count`), strictly validated finite and non-negative.
   - `OwnProcessSet`: discovers root agent process, all recursive children, and optional case-insensitive name-matches (`own_process_names`). Process identity cached by `(pid, create_time)` against PID reuse.
   - Priming: newly discovered processes prime baseline on tick 1 (0.0 CPU, but RSS counts immediately). `prime()` method establishes baselines in advance.
   - Error handling: `NoSuchProcess` / `ZombieProcess` silently pruned from cache without failing count; `AccessDenied` / `Error` counted in `failed_count` and preserves cache. Unmeasurable root returns safe zeros.
   - Documented known limit: shared memory pages between parent and child can slightly overstate summed RSS; reader clamps final subtracted result at 0.
2. **`backend/tests/collector/fake_psutil.py`** — Scriptable fake psutil double:
   - Implements `FakeProcess`, `FakePsutil`, mirrors `Error`, `NoSuchProcess`, `ZombieProcess`, `AccessDenied`, and records whether `process_iter` was invoked.
3. **`backend/tests/collector/test_own_processes.py`** — 42 tests total (40 automated unit/property + 2 opt-in live tests):
   - Example tests: root only, recursive children, late-appearing child, child exit, name matching, empty name skips `process_iter`, deduplication (child + name match), priming, PID reuse with different `create_time`, `AccessDenied`, `NoSuchProcess`, cache hygiene.
   - Property test (Hypothesis `derandomize=True, deadline=None`): arbitrary process trees with random CPU and RSS correctly sum across distinct measurable processes.
   - Opt-in live tests (`@pytest.mark.live`): verified with real psutil on macOS (current process measurement and real child process spawning/termination with hard timeout).
4. **Tooling & Marker**:
   - `backend/pyproject.toml`: registered `live` marker, configured `addopts = "-ra -q --strict-markers -m 'not live'"` so standard test runs exclude live tests.
   - `Makefile`: added `test-live` target running `cd backend && ../$(PYTEST) -m live -v tests/`.

#### Coverage
- `own_processes.py`: **100% line coverage** (133 statements, 0 missed).
- `rates.py`: **100% line coverage** (72 statements, 0 missed).
- Total backend coverage: **97%**.

#### Gates Passed
- `ruff check` + `ruff format --check`: clean (40 files).
- `mypy --strict` on models + collector + verifier: 0 issues (12 files).
- `mypy` on full backend (src + tests): 0 issues (40 files).
- `lint-imports`: 4 contracts kept, 0 broken.
- Standard test run: 146 passed, 2 deselected in 1.22s.
- Live test run (`make test-live` recipe): 2 passed, 146 deselected in 0.75s on macOS.

#### What Failed
- Nothing. All requirements and gates passed cleanly. (System `/usr/bin/make` hit Xcode license prompt; recipes run cleanly via `.venv` binaries).

#### What is Next
- Prompt 5: `PsutilReader` (system metrics sampling with own-process subtraction).

### T1 Standards Audit 1-4

Audit of code from Prompts 1 to 4 (`collector/`, `config/settings.py` CollectorSettings, and their tests) against the 10 engineering standards:

| # | Standard | Findings | Classification | Action / Reasoning |
|---|---|---|---|---|
| 1 | DRY | `fakes.py` (L104-107, L128-131): duplicated `fail_next` decrement and error raise. `RecordingExporter` even copy-pasted `"store down"`. | **FIX NOW** | Extract reusable `_fail_on_demand` helper. |
| 1 | DRY | `ports.py` (L24-38): `RawReading` repeats finite and [0, 100] bounds in both `Field` constraints and `@field_validator`. | **FIX NOW** | Consolidate to declarative Pydantic `Field(ge=0.0, le=100.0, allow_inf_nan=False)`. |
| 1 | DRY | `own_processes.py` (L43-59): `OwnUsage` manually implements `_cpu_finite_non_negative` and `_int_non_negative`; `import math` executed inside method. | **FIX NOW** | Use declarative Pydantic `Field` bounds; move `import math` to module top. |
| 1 | DRY | `test_own_processes.py`: `FakeProcess(pid=1...)`, `FakePsutil`, and `OwnProcessSet` setup repeated across 18 tests. | **FIX NOW** | Add a `make_test_process_set` helper in test file. |
| 1 | DRY | `test_fakes.py` (L23): `_sample()` test helper local to file. | **LEAVE** | Local to one test file; cross-module extraction is premature (YAGNI). |
| 2 | KISS / YAGNI | `rates.py` (L95, L155): extreme float underflow/overflow guards. | **LEAVE** | Protects against IEEE 754 division-by-subnormal anomalies required by spec. |
| 2 | KISS / YAGNI | `ports.py` (L61-98): protocols defined ahead of prompts 5-8. | **LEAVE** | Explicit architectural contracts defined in Prompt 2. |
| 3 | SOLID | `own_processes.py` (L135-219): `_refresh_and_measure` handles candidate iteration, deduplication, priming, measurement, and cache pruning in one block. | **FIX NOW** | Extract `_measure_candidate` helper to separate single process measurement from loop coordination (SRP). |
| 3 | SOLID | Interfaces depend on abstractions (protocols), classes have clear single roles. | **No findings** | Compliant. |
| 4 | Separation of concerns | Pure calculation separated from I/O; `psutil` confined strictly to `own_processes.py`. | **No findings** | Compliant. |
| 5 | Clean architecture | Inward dependencies enforced by import-linter (4 contracts kept). | **No findings** | Compliant. |
| 6 | Low coupling, high cohesion | `fakes.py` (L131): `RecordingExporter` raises error message `"store down"` copied from store. | **FIX NOW** | Change error message to `"exporter down"` and update test. |
| 6 | Low coupling, high cohesion | `test_own_processes.py` accesses private `_children`, `_raise_on` on `FakeProcess`. | **LEAVE** | Scriptable test doubles intentionally expose setup handles for test control. |
| 7 | Security by design | Read-only operations, no shell calls, inputs validated, no secrets, no bare except. | **No findings** | Compliant. |
| 8 | Design patterns | Patterns (Fakes, Protocols, Sliding Window) solve real coupling without gratuitous complexity. | **No findings** | Compliant. |
| 9 | Tests | Tests verify behavior not implementation; Hypothesis properties check invariants; no tests weakened. | **No findings** | Compliant. |
| 10 | Refactoring | Refactor in small behavior-preserving steps with green checks between each. | **Action Plan** | Execute 4 atomic refactorings with `make check` verified between each. |

#### Refactorings Executed
1. **Commit `d2aabbd`**: `refactor(collector): DRY up fail-on-demand logic in test fakes`
   - Extracted `_FailOnDemand` mixin in `backend/src/mendro/collector/fakes.py`, eliminating duplicate decrement logic in `InMemorySampleStore` and `RecordingExporter`.
   - Corrected error message in `RecordingExporter` to `"exporter down"` (fixing copy-paste `"store down"` message) and updated `test_fakes.py`.
2. **Commit `a120e5a`**: `refactor(collector): consolidate model field bounds and remove duplicate validators`
   - Replaced custom `@field_validator` methods in `RawReading` (`ports.py`) and `OwnUsage` (`own_processes.py`) with declarative Pydantic `Field(ge=..., le=..., allow_inf_nan=False)` bounds.
   - Removed unused/deferred `import math` statements in validators, keeping models concise and declarative.
3. **Commit `b87f0e2`**: `refactor(collector): decompose process measurement from cache management in OwnProcessSet`
   - Extracted cohesive private helper `_read_process_usage` in `own_processes.py` to handle individual process CPU/RSS reading and baseline establishment.
   - Simplified `_refresh_and_measure` loop from 80 lines of nested exception handlers down to 35 clean lines.
4. **Commit `8d3bff8`**: `refactor(test): DRY up test process set setup in test_own_processes`
   - Introduced `make_test_process_set` builder helper in `backend/tests/collector/test_own_processes.py`.
   - Replaced repeated boilerplate across 18 tests, cutting 174 lines of duplicate setup code while preserving 100% test coverage.

#### Post-Audit Gate Status
- `ruff check` + `ruff format --check`: clean (40 files).
- `mypy --strict` on collector + models + verifier: 0 issues (12 files).
- `mypy` on full backend: 0 issues (40 files).
- `lint-imports`: 4 contracts kept, 0 broken.
- `pytest`: 146 passed, 2 deselected in 1.21s.
- `test-live`: 2 passed in 0.74s.
- Line coverage on collector modules:
  - `own_processes.py`: **100%** (96 stmts)
  - `ports.py`: **100%** (29 stmts)
  - `rates.py`: **100%** (72 stmts)
  - `fakes.py`: **100%** (53 stmts)

### Prompt 5 Summary: PsutilReader

#### What Was Built
1. **`backend/src/mendro/collector/reader.py`** — Hardware metric reader adapter implementing `RawReader`:
   - `OwnUsageSource`: `@runtime_checkable` protocol with `prime() -> None` and `measure() -> OwnUsage`.
   - `LOOPBACK_INTERFACES`: `frozenset({"lo", "lo0"})`.
   - `PsutilReader`:
     - Reads CPU, RAM, disk, and network I/O, subtracting own load.
     - Single private percentage conversion/clamping helper `_to_pct()` ensuring all percentages are finite and bounded to [0.0, 100.0]. Clamping at 0.0 is the deliberate answer for own-load overshoots.
     - Never fabricates numbers: invalid CPU core counts, zero or negative memory totals, invalid disk capacities, and `psutil.Error`/`OSError` immediately raise `ReadError` retaining `__cause__`.
     - Tracks `last_own_usage` property updated on every `read()` without leaking `OwnProcessSet` internals.
     - Full documentation on process baseline tracking, loopback exclusion, and APFS shared space.
2. **`backend/tests/collector/fake_psutil.py`** — Extended fake double:
   - Added scriptable return values and fault injection for `cpu_percent`, `cpu_count`, `virtual_memory`, `disk_usage`, and `net_io_counters`.
3. **`backend/tests/collector/test_reader.py`** — 38 tests total (36 automated unit/property + 2 opt-in live tests):
   - Exact arithmetic (CPU, RAM, disk, network summation).
   - Clamping behavior (own load exceeding system load).
   - Network loopback exclusion and monotonic counter return.
   - Comprehensive error handling (parametrized across all psutil calls + non-finite values).
   - Zero-I/O in `__init__`, blank path rejection.
   - Protocol satisfaction (`RawReader`, `OwnUsageSource`).
   - Hypothesis property tests (`derandomize=True, deadline=None`).
   - Opt-in live tests on macOS (`@pytest.mark.live`): real reading smoke + own busy-loop detection.

#### Coverage
- `reader.py`: **100% line coverage** (84 statements, 0 missed).
- All other collector modules remain at **100% line coverage** (`own_processes.py`, `ports.py`, `rates.py`, `fakes.py`).
- Total backend coverage: **97%**.

#### Gates Passed
- `ruff check` + `ruff format --check`: clean (42 files).
- `mypy --strict` on collector + models + verifier: 0 issues (13 files).
- `mypy` on full backend: 0 issues (42 files).
- `lint-imports`: 4 contracts kept, 0 broken.
- Standard test run: 183 passed, 4 deselected in 1.34s.
- Live test run (`make test-live` recipe): 4 passed in 1.79s on macOS. Zero lingering child processes.

#### What Failed
- Nothing. All requirements, formulas, and gates passed cleanly.

#### What is Next
- Prompt 6: `Collector` assembly.

### Prompt 6 Summary: Collector Assembly

#### What Was Built
1. **`backend/src/mendro/collector/collector.py`** — Collector assembly coordinating components:
   - `Collector(reader, clock, flags, growth, rates)`: Fully injected, zero psutil/sqlite3/opentelemetry/storage imports.
   - `Collector.from_settings(settings, reader, clock, flags=None)`: Convenience constructor using `settings.growth_window_s` and `NullFlags` default.
   - `warm_up() -> None`: Primes reader via `reader.prime()`, executes one read discarded for data but used to seed `rates.update(ts, net_bytes_total)` and `growth.update(ts, disk_pct)` baselines. Resets calculators on repeated calls. Leaves `warmed_up = False` on `ReadError`.
   - `collect() -> Sample`: Enforces `warmed_up` precondition (raising `RuntimeError` if not warmed up). Reads fresh metrics first (ensuring `ReadError` leaves calculator state intact), records timestamp from injected `Clock`, updates calculators, queries flags, and returns frozen `Sample`.
2. **`backend/src/mendro/collector/fakes.py`** and **`tests/collector/test_fakes.py`**:
   - Added shared `make_sample(**overrides)` builder to `fakes.py` and replaced local `_sample` fixture in `test_fakes.py`.
   - Updated `FakeReader.__init__` to accept `Sequence[RawReading | ReadError] | None` for covariant compatibility.
3. **`docs/COLLECTOR_DESIGN.md`**:
   - Updated sections 3 and 7 to clarify that `Collector` owns warm-up via `warm_up()`, removing the obsolete note about the service discarding ticks.
4. **`backend/tests/collector/test_collector.py`** — 19 comprehensive tests (18 automated + 1 opt-in live):
   - Lifecycle: `warmed_up` flag, `warm_up()` priming and baseline seeding, reset on repeated `warm_up()`, `ReadError` handling.
   - Enforcement: `collect()` raises `RuntimeError` before `warm_up()`.
   - Exact values: network throughput in kbps (1,250,000 bytes over 10s = 1000.0 kbps), rising disk growth slope (1.2 %/min after 3 points).
   - Flag toggling: independent `during_incident` and `llm_running` flag propagation.
   - Failure atomicity: `ReadError` during collection leaves calculators uncorrupted for subsequent reads.
   - Clock anomalies: backwards timestamps reset calculators and recover gracefully.
   - Exception handling: flag provider exceptions propagate cleanly.
   - Settings constructor: `from_settings` builds default/custom configurations properly.
   - Property tests: Hypothesis property test verifying arbitrary valid readings and monotonic timestamps always yield valid bounded `Sample` instances.
   - Integration test: Multi-tick integration with `PsutilReader`, `OwnProcessSet`, and `FakePsutil`.
   - Live test: Opt-in macOS live test (`@pytest.mark.live`) running real sampling with `SystemClock` and `PsutilReader`.

#### Coverage
- `collector.py`: **100% line coverage** (41 statements, 0 missed).
- All collector modules maintain **100% line coverage** (`collector.py`, `own_processes.py`, `ports.py`, `rates.py`, `reader.py`, `fakes.py`).
- Total backend coverage: **97%**.

#### Gates Passed
- `ruff check` + `ruff format --check`: clean (44 files).
- `mypy --strict` on collector + models + verifier: 0 issues (14 files).
- `mypy` on full backend (src + tests): 0 issues (44 files).
- `lint-imports`: 4 contracts kept, 0 broken.
- Standard test run: 201 passed, 5 deselected in 1.59s.
- Live test run (`make test-live` recipe): 5 passed in 4.92s on macOS.

#### What Failed
- Nothing. All requirements and gates passed cleanly.

#### What is Next
- Prompt 7: SQLite schema and `SqliteSampleRepository`.

### Prompt 7 Summary: SQLite Schema Migrations and SqliteSampleRepository

#### What Was Built
1. **`backend/src/mendro/storage/schema.py`** — Database schema and version-controlled migration engine:
   - Module constants: `TABLE_METRIC_SAMPLE`, `COL_ID`, `COL_TS`, `COL_CPU_PCT`, `COL_RAM_PCT`, `COL_DISK_PCT`, `COL_DISK_GROWTH_PCT_PER_MIN`, `COL_NET_KBPS`, `COL_DURING_INCIDENT`, `COL_LLM_RUNNING`, `COL_ANOMALY_SCORE`, `IDX_METRIC_SAMPLE_TS`.
   - Migration 1: creates `metric_sample` table and `idx_metric_sample_ts` index matching design section 8, including CHECK constraints (`during_incident IN (0,1)` and `llm_running IN (0,1)`) and nullable `anomaly_score REAL`.
   - `migrate(conn) -> int`: applies pending migrations in order inside a transaction setting `PRAGMA user_version`. Idempotent. Raises `StorageError("database is newer than this software")` if `user_version` exceeds known migrations, refusing to touch the database.
2. **`backend/src/mendro/storage/sample_repository.py`** — Thread-safe SQLite repository implementing `SampleStore`:
   - `StorageError(Exception)`: public error wrapping `sqlite3.Error` and storage failures. Zero sqlite3 types exposed.
   - `SqliteSampleRepository(db_path)`: supports `":memory:"` and filesystem paths. Automatically creates missing parent directories, enables `PRAGMA journal_mode=WAL` and `synchronous=NORMAL`, and migrates on open.
   - Guarded by `threading.RLock` around all operations for multi-threaded worker safety under APScheduler.
   - Context manager (`__enter__`/`__exit__`) and idempotent `close()`. After close, every method raises `StorageError`.
   - Methods:
     - `add(sample) -> None`: validates finite timestamp, inserts sample.
     - `add_many(samples) -> int`: atomic single transaction. An iterable error halfway rolls back cleanly leaving zero inserted rows.
     - `latest(n: int) -> list[Sample]`: returns n newest in chronological order (`ts ASC, id ASC`), validated `n >= 1`.
     - `range(start, end) -> list[Sample]`: half-open interval `ts >= start and ts < end` in chronological order, validated `start <= end` and finite.
     - `training_window(since, exclude_flagged=True) -> list[Sample]`: `ts >= since` in chronological order; when `exclude_flagged=True`, omits rows with `during_incident=1 OR llm_running=1`.
     - `count() -> int`: total rows in table.
     - `prune(older_than) -> int`: deletes `ts < older_than`, retaining boundary rows (`ts == older_than`).
   - Boundary validation raises `ValueError` for caller bugs; internal sqlite3 failures raise `StorageError` with `__cause__`.
   - `_sample_to_row` and `_row_to_sample` private mapping functions ensuring bit-for-bit float preservation and 0/1 integer booleans. `anomaly_score` written as NULL and never read into `Sample`.
   - All SELECT queries share a single `_SELECT_COLUMNS` constant.
   - Injection safety: all SQL queries use bound parameters (`?`), verified by static AST/code review assertions.
3. **`backend/src/mendro/storage/__init__.py`**:
   - Cleanly re-exports only `SqliteSampleRepository` and `StorageError`.
4. **Architecture & Tooling**:
   - `backend/pyproject.toml`: added `Storage independence` import-linter contract forbidding `mendro.storage` from importing collector, verifier, planners, matcher, explain, api, notify, executor, evidence, or config. Added `mendro.storage.*` to strict mypy overrides.
   - `Makefile`: updated `typecheck` target so `mypy --strict` covers `backend/src/mendro/storage/`.
   - `backend/tests/test_arch.py`: added `test_storage_has_no_dependencies_on_forbidden_mendro_layers`.
   - `docs/COLLECTOR_DESIGN.md`: updated Section 8 with explicit semantics for `latest`, `range`, `training_window`, and `prune`.
   - `.gitignore`: added explicit patterns `.local/` and `*.db`.
5. **Tests**:
   - `backend/tests/storage/test_schema.py`: 8 tests covering fresh migration, idempotency, version downgrade rejection, CHECK constraints, nullable anomaly score, column constants, and error handling.
   - `backend/tests/storage/test_sample_repository.py`: 30 tests covering protocol satisfaction, bit-for-bit float round-trip, Hypothesis property testing, chronological ordering, half-open range queries, training window flag filtering, boundary retention in prune, atomic add_many rollbacks, WAL mode on file DBs, automatic directory creation, multi-threaded concurrent writes (1000 samples across 4 threads on both in-memory and file DBs), lifecycle after close, context manager auto-close on error, boundary validation errors, internal sqlite3 error wrapping, and injection safety parameter binding verification.

#### Coverage
- `src/mendro/storage/schema.py`: **100% line coverage** (44 statements, 0 missed).
- `src/mendro/storage/sample_repository.py`: **100% line coverage** (140 statements, 0 missed).
- `src/mendro/storage/__init__.py`: **100% line coverage** (2 statements, 0 missed).
- All collector modules maintain **100% line coverage** (`collector.py`, `own_processes.py`, `ports.py`, `rates.py`, `reader.py`, `fakes.py`).
- Total backend coverage: **98%**.

#### Gates Passed
- `ruff check` + `ruff format --check`: clean (49 files).
- `mypy --strict` on collector + models + verifier + storage: 0 issues (17 files).
- `mypy` on full backend (src + tests): 0 issues (49 files).
- `lint-imports`: 5 contracts kept, 0 broken (`Storage independence` and `Collector independence` verified).
- Standard test run: 240 passed, 5 deselected in 1.84s.
- Live test run (`make test-live` recipe): 5 passed in 4.93s on macOS.

#### What Failed
- Nothing. All requirements and gates passed cleanly.

#### What is Next
- Prompt 8: OpenTelemetry adapter (`OtelSampleExporter`). Requires developer approval to install `opentelemetry-api` and `opentelemetry-sdk`.

### Prompt 8 Summary: OpenTelemetry Adapter (OtelSampleExporter)

#### What Was Built
1. **Dependency Pinning (`backend/requirements.txt`)**:
   - Pinned exact versions installed with one-line comments:
     `opentelemetry-api==1.45.2` (metrics instrumentation API)
     `opentelemetry-sdk==1.45.2` (in-memory MeterProvider and reader)
     `opentelemetry-semantic-conventions==0.66b2` (SDK dependency)
   - Committed in `0ee439d`: `deps: pin opentelemetry`.
2. **Ports Exception (`backend/src/mendro/collector/ports.py`)**:
   - Added `ExportError(Exception)` as the sole exception type raised by exporters.
   - Tested in `backend/tests/collector/test_ports.py` confirming `ExportError` is distinct from `ReadError`.
   - Committed in `3e69029`: `collector: add ExportError`.
3. **OpenTelemetry Sample Exporter (`backend/src/mendro/collector/otel.py`)**:
   - `MetricSpec` frozen dataclass and `METRIC_SPECS` module-level specification table defining the five synchronous gauges:
     - `system.cpu.utilization` (unit `"1"`): `cpu_pct / 100.0`
     - `system.memory.utilization` (unit `"1"`): `ram_pct / 100.0`
     - `system.filesystem.utilization` (unit `"1"`): `disk_pct / 100.0`
     - `mendro.disk.growth` (unit `"%/min"`): `disk_growth_pct_per_min` (signed)
     - `mendro.network.throughput` (unit `"kbit/s"`): `net_kbps`
   - Zero copy-paste per-metric code: `export()` loops over `METRIC_SPECS`.
   - Flags (`during_incident`, `llm_running`) are deliberately not exported (YAGNI). Sample timestamp is stamped by SDK recording time (documented in class docstring).
   - `OtelSampleExporter`:
     - Creates its own isolated `MeterProvider` with `InMemoryMetricReader` and `Resource.create({"service.name": service_name})`.
     - Never calls global setters (`metrics.set_meter_provider`) and never touches global state.
     - Never touches the network; contains no network exporter imports.
     - `export(sample: Sample) -> None`: records all five gauges; wraps OpenTelemetry errors in `ExportError`.
     - `latest_values() -> dict[str, float]`: collects latest values from in-memory reader as plain `{metric_name: value}` with no OpenTelemetry types in public signatures. Returns `{}` before first export.
     - `close() -> None`: shuts down provider idempotently; `export()` and `latest_values()` raise `ExportError` after close. Supports `__enter__`/`__exit__` context management.
4. **Architecture Contracts (`backend/pyproject.toml`)**:
   - Added `OpenTelemetry isolation` contract (`include_external_packages = true`): forbids any mendro module from importing `opentelemetry`, with `ignore_imports = ["mendro.collector.otel -> opentelemetry"]`.
   - Added `Psutil isolation` contract (`include_external_packages = true`): forbids any mendro module from importing `psutil`, with `ignore_imports = ["mendro.collector.own_processes -> psutil", "mendro.collector.reader -> psutil"]`.
   - Total contracts: 7 kept, 0 broken.
   - Demonstrated contract enforcement: temporarily adding `import opentelemetry` to `collector/collector.py` caused `lint-imports` to fail with `OpenTelemetry isolation BROKEN: mendro.collector.collector -> opentelemetry (l.11)`, then cleanly reverted.
5. **Documentation (`docs/COLLECTOR_DESIGN.md`)**:
   - Updated Section 9 to specify that the adapter raises `ExportError` while the service guards and counts failures, instances maintain no global state, documents the five gauges with units, and notes unexported flags and timestamps.
6. **Tests (`backend/tests/collector/test_otel.py`)**:
   - 16 tests covering protocol satisfaction, empty dictionary before export, exact values and units, latest-wins on consecutive exports, instance isolation, untouched global meter provider, single in-memory reader, clean subprocess verifying zero network exporters imported, idempotent close, `ExportError` after close, context manager exit handling, error translation on gauge failure, error translation on reader/shutdown failure, and Hypothesis property tests (`derandomize=True, deadline=None`).

#### Coverage
- `src/mendro/collector/otel.py`: **100% line coverage** (67 statements, 0 missed).
- All collector modules maintain **100% line coverage** (`collector.py`, `fakes.py`, `otel.py`, `own_processes.py`, `ports.py`, `rates.py`, `reader.py`).
- All storage modules maintain **100% line coverage** (`sample_repository.py`, `schema.py`, `__init__.py`).
- Total backend coverage: **98%**.

#### Gates Passed
- `ruff check` + `ruff format --check`: clean (51 files).
- `mypy --strict` on collector + models + verifier + storage: 0 issues (18 files).
- `mypy` on full backend (src + tests): 0 issues (51 files).
- `lint-imports`: 7 contracts kept, 0 broken.
- Standard test run: 258 passed, 5 deselected in 2.21s.
- Live test run (`make test-live` recipe): 5 passed in 4.93s on macOS.

#### What Failed
- Nothing. All requirements and gates passed cleanly.

#### What is Next
- Prompt 9: `CollectorService` (APScheduler background loop, `tick()` method with error isolation, failure counters, and retention pruning job).

### Prompt 9 Summary: CollectorService and Application Composition Root

#### What Was Built
1. **Ports Protocol (`backend/src/mendro/collector/ports.py`)**:
   - Added `@runtime_checkable` protocol `SamplePruner` with `prune(older_than: float) -> int`.
   - Satisfied structurally by `SqliteSampleRepository`.
2. **Settings Extensions (`backend/src/mendro/config/settings.py`)**:
   - Added module constant `SECONDS_PER_DAY: float = 86400.0`.
   - Added `prune_interval_s: float = Field(default=3600.0)` with validation (`prune_interval_s > 0`).
   - Added `@property retention_s -> float` calculating `retention_days * SECONDS_PER_DAY`.
3. **CollectorService (`backend/src/mendro/collector/service.py`)**:
   - `CollectorStats`: frozen Pydantic model (`ticks`, `stored`, `collect_failures`, `store_failures`, `export_failures`, `prune_failures`, `pruned_rows`, `consecutive_collect_failures`, `last_success_at`).
   - `CollectorService`: wraps APScheduler `BackgroundScheduler` (injected or default, with `# type: ignore[import-untyped]` for APScheduler untyped package).
   - Lazy warm-up: first tick(s) call `collector.warm_up()` guarded as the "collect" step, returning `None`. Second tick collects the first real `Sample`.
   - Pipeline with failure isolation: `collect` -> `store` -> `export`. Guarded by single `_guarded` exception boundary catching `Exception` only (`BaseException` such as `KeyboardInterrupt` propagates immediately).
   - `stats()`: returns immutable snapshot protected by `threading.Lock`.
   - Consecutive failure tracking & logging: WARNING logged on 3rd consecutive failure (`CONSECUTIVE_FAILURE_WARNING = 3`), suppressed on 4th/5th; INFO logged upon recovery. Applied uniformly to collect, store, export, and prune.
   - Retention pruning: `prune_once()` deletes samples older than `now - retention_s`. Runs synchronously once at `start()` before adding periodic background job.
   - Single-use lifecycle: `start()` raises `RuntimeError` if already started or stopped. Idempotent `stop(wait=True)`. Context manager support (`__enter__`/`__exit__`).
4. **Composition Root (`backend/src/mendro/main.py`)**:
   - `build_collector_service(settings, stack, clock=None, flags=None) -> CollectorService`:
     - Single composition root where concrete classes (`OwnProcessSet`, `PsutilReader`, `Collector`, `SqliteSampleRepository`, and optional `OtelSampleExporter`) meet.
     - Registers resource cleanup callbacks with `contextlib.ExitStack`.
     - Logs `config_warnings` at WARNING level.
     - Returns unstarted service.
5. **Design Doc Updates (`docs/COLLECTOR_DESIGN.md`)**:
   - Section 7: clarified lazy warm-up behavior on first tick.
   - Section 10: documented guarded-step helper, consecutive logging rule, `SamplePruner`, lifecycle, and `main.py` factory with ExitStack.
   - Section 11: added `prune_interval_s` (default 3600s) to the settings table.
6. **Tests**:
   - `backend/tests/collector/test_service.py` (36 tests): warm-up, failure isolation, last_success_at, consecutive failure logging, BaseException propagation, thread safety, pruning, start/stop lifecycle, real BackgroundScheduler integration, Hypothesis property test, and opt-in live test.
   - `backend/tests/test_main.py` (5 tests): otel_enabled toggles exporter, ExitStack cleans up repo and exporter, config warnings logged, custom clock and flags injected.

#### Coverage
- `src/mendro/collector/service.py`: **99% line coverage** (175 statements, 2 miss on defensive fallback).
- `src/mendro/main.py`: **100% line coverage** (29 statements, 0 miss).
- Total backend coverage: **98%**.

#### Gates Passed
- `ruff check` + `ruff format --check`: clean (55 files).
- `mypy --strict` on models + verifier + collector + storage: 0 issues (19 files).
- `mypy` on full backend (src + tests): 0 issues (55 files).
- `lint-imports`: 7 contracts kept, 0 broken.
- Standard test run: 302 passed, 6 deselected in 2.56s.
- Live test run (`make test-live` recipe): 6 passed in 9.52s on macOS with zero leftover scheduler threads.

#### What Failed
- Nothing. All requirements and gates passed cleanly.

#### What is Next
- Prompt 10: Smoke CLI (`backend/src/mendro/collector/__main__.py`) and phase T1 close-out.

### Prompt 10 Summary: Smoke CLI and Phase T1 Close-Out

#### What Was Built
1. **Smoke Test CLI (`backend/src/mendro/collector/__main__.py`)**:
   - Implemented `main(argv=None, *, out=sys.stdout, clock=None, sleep=time.sleep, psutil_module=psutil) -> int`. Fully injectable for testing without real I/O, clocks, or processes.
   - Command-line arguments via `argparse`:
     - `--count`: integer >= 1 (default 10). Invalid values exit with code 2.
     - `--interval`: float > 0 (default `CollectorSettings().interval_s`). Invalid values exit with code 2.
     - `--disk-path`: path string (default `CollectorSettings().disk_path`).
     - Defaults dynamically sourced from `CollectorSettings`, never duplicated as literals.
   - Fixed-width formatted output via pure function `format_row(sample, own_usage)` and module constant `HEADER`:
     - Columns: `TIME` (local HH:MM:SS), `CPU %`, `RAM %`, `DISK %`, `GROWTH %/MIN`, `NET KBIT/S`, `OWN PROCS`, `OWN CPU %`.
     - Floats formatted to one decimal place; own usage pulled from `reader.last_own_usage`.
   - Error handling:
     - `ReadError` during `warm_up()` prints `warm-up failed: <msg>` to `out` and returns 1.
     - `ReadError` during collection prints `read failed: <msg>` for that row and continues the loop.
     - Returns 0 if >= 1 sample printed, 1 if all failed.
     - `KeyboardInterrupt` prints `stopped` to `out` and returns 130 without traceback.
   - Strictly read-only: writes zero files, no database, opens no network connections.
   - Executable module entrypoint: `if __name__ == "__main__": raise SystemExit(main())`.
2. **Makefile Integration (`Makefile`)**:
   - Added `collector-smoke` target: `cd backend && PYTHONPATH=src ../$(PYTHON) -m mendro.collector --count 10 --interval 2`. Added to `.PHONY` and `help`.
3. **Live Acceptance Test (`backend/tests/collector/test_reader.py`)**:
   - Added `test_live_own_load_exclusion_acceptance` (design section 14, item 3):
     - Uses `_PsutilCpuProxy` to record real system `cpu_percent` values during `read()`.
     - Spawns a CPU busy-loop child process (`while True: pass`).
     - Asserts `reader.last_own_usage.cpu_core_pct > 50.0` (child counted as own process).
     - Asserts returned `cpu_pct` strictly equals `clamp((recorded_system_pct * ncpu - own.cpu_core_pct) / ncpu, 0, 100)` within 1e-6.
     - Asserts that unless clamped at 0, returned `cpu_pct` is lower than raw system figure by `own.cpu_core_pct / ncpu`.
     - Process cleanup guarded with timeout limit ensuring zero orphan processes remain.
4. **Unit & Integration Tests (`backend/tests/collector/test_main_cli.py`)**:
   - 15 tests covering `format_row` with/without own usage, `main` 3-count success, defaults matching `CollectorSettings`, warm-up failure returning 1, mid-run ReadError continuing, all rows failing returning 1, `KeyboardInterrupt` returning 130, invalid argument rejection with exit code 2, and assertion that nothing is written to disk.

#### Coverage
- `src/mendro/collector/__main__.py`: **100% line coverage** (66 statements, 0 missed).
- `src/mendro/collector/service.py`: **99% line coverage** (175 statements, 2 miss on defensive fallback).
- `src/mendro/main.py`: **100% line coverage** (29 statements, 0 miss).
- `src/mendro/storage/sample_repository.py`: **100% line coverage** (140 statements, 0 miss).
- Total backend coverage: **98%**.

#### Gates Passed
- `ruff check` + `ruff format --check`: clean (58 files).
- `mypy --strict` on models + verifier + collector + storage: 0 issues (20 files).
- `mypy` on full backend (src + tests): 0 issues (58 files).
- `lint-imports`: 7 contracts kept, 0 broken.
- Standard test run: 317 passed, 7 deselected in 2.68s.
- Live test run (`make test-live` recipe): 7 passed in 10.58s on macOS with zero leftover child or scheduler processes.
- Smoke test (`make collector-smoke`): printed 10 real samples on macOS with own CPU subtraction demonstrated.

---

### T1 Unused-Code Review

For every public name in `collector/` and `storage/`, callers and classifications are reported below:

| Module | Public Name | Callers | Classification | Action / Planned Phase |
|---|---|---|---|---|
| `ports.py` | `ReadError` | `reader.py`, `collector.py`, `service.py`, `__main__.py` | In use | Active |
| `ports.py` | `ExportError` | `otel.py`, `service.py` | In use | Active |
| `ports.py` | `RawReading` | `reader.py`, `collector.py` | In use | Active |
| `ports.py` | `RawReader` | Protocol implemented by `PsutilReader` | In use | Active |
| `ports.py` | `FlagProvider` | Protocol implemented by `NullFlags` | In use | Active |
| `ports.py` | `SampleStore` | Protocol implemented by `SqliteSampleRepository` | In use | Active |
| `ports.py` | `SampleExporter` | Protocol implemented by `OtelSampleExporter` | In use | Active |
| `ports.py` | `SamplePruner` | Protocol implemented by `SqliteSampleRepository` | In use | Active |
| `ports.py` | `NullFlags` | `collector.py`, `main.py`, `__main__.py` | In use | Active |
| `rates.py` | `BITS_PER_BYTE`, `BITS_PER_KILOBIT`, `SECONDS_PER_MINUTE` | Internal to `rates.py` | In use | Active |
| `rates.py` | `DiskGrowthTracker.update`, `.reset` | `collector.py` | In use | Active |
| `rates.py` | `DiskGrowthTracker.count` | Tests only | **LEAVE** | Phase T2: detector diagnostic inspection of points collected in growth window. |
| `rates.py` | `RateCalculator.update`, `.reset` | `collector.py` | In use | Active |
| `own_processes.py` | `OwnUsage` | `reader.py`, `__main__.py` | In use | Active |
| `own_processes.py` | `OwnProcessSet.prime`, `.measure` | `reader.py` | In use | Active |
| `own_processes.py` | `OwnProcessSet.cache_size` | Tests only | **LEAVE** | Cache hygiene and process count monitoring. |
| `reader.py` | `LOOPBACK_INTERFACES` | Internal to `reader.py` | In use | Active |
| `reader.py` | `OwnUsageSource` | Protocol implemented by `OwnProcessSet` | In use | Active |
| `reader.py` | `PsutilReader.prime`, `.read` | `collector.py` | In use | Active |
| `reader.py` | `PsutilReader.last_own_usage` | `__main__.py` | In use | Active |
| `collector.py` | `Collector.from_settings`, `.warm_up`, `.collect`, `.warmed_up` | `service.py`, `main.py`, `__main__.py` | In use | Active |
| `otel.py` | `MetricSpec`, `METRIC_SPECS` | Internal to `otel.py` | In use | Active |
| `otel.py` | `OtelSampleExporter.export`, `.close`, `__enter__`, `__exit__` | `service.py`, `main.py` | In use | Active |
| `otel.py` | `OtelSampleExporter.latest_values` | Tests only | **LEAVE** | Phase V2: VM live verification asserting gauge values in-memory. |
| `service.py` | `CONSECUTIVE_FAILURE_WARNING`, `MISFIRE_GRACE_FRACTION` | Internal to `service.py` | In use | Active |
| `service.py` | `CollectorStats` | `CollectorService.stats()` | In use | Active |
| `service.py` | `CollectorService.tick`, `.prune_once`, `.start`, `.stop`, `__enter__`, `__exit__` | `main.py`, APScheduler loop | In use | Active |
| `service.py` | `CollectorService.stats` | Tests only | **LEAVE** | Phase T2 daemon health checks & Track F API service status endpoint. |
| `__main__.py` | `HEADER`, `format_row`, `main` | CLI execution (`python -m mendro.collector`) | In use | Active |
| `storage/schema.py` | `TABLE_METRIC_SAMPLE`, `COL_*`, `IDX_*`, `MIGRATIONS` | `schema.py`, `sample_repository.py` | In use | Active |
| `storage/schema.py` | `StorageError`, `migrate` | `sample_repository.py`, `storage/__init__.py` | In use | Active |
| `storage/sample_repository.py` | `SqliteSampleRepository.add`, `.prune`, `.close`, `__enter__`, `__exit__` | `service.py`, `main.py` | In use | Active |
| `storage/sample_repository.py` | `SqliteSampleRepository.add_many` | Tests only | **LEAVE** | Phase T2 synthetic dataset ingestion and Phase V1 test application. |
| `storage/sample_repository.py` | `SqliteSampleRepository.count` | Tests only | **LEAVE** | Phase T2 dataset validation and Phase V1 test app. |
| `storage/sample_repository.py` | `SqliteSampleRepository.latest` | Tests only | **LEAVE** | Phase T2 detector online scoring window retrieval. |
| `storage/sample_repository.py` | `SqliteSampleRepository.range` | Tests only | **LEAVE** | Phase T3 incident evidence range queries and dashboard historical charts. |
| `storage/sample_repository.py` | `SqliteSampleRepository.training_window` | Tests only | **LEAVE** | Phase T2 baseline training data loader (excluding flagged samples). |

**Unused-Code Finding:** Zero items classified FIX NOW. All public names with zero current non-test callers are specifically required by later planned phases (T2, T3, V1, V2).

---

### T1 Standards Audit 5-10

Audit of code from Prompts 5 to 10 (`reader.py`, `collector.py`, `otel.py`, `service.py`, `__main__.py`, `schema.py`, `sample_repository.py`, and `main.py`) against the 10 engineering standards:

| # | Standard | Findings | Classification | Reasoning |
|---|---|---|---|---|
| 1 | DRY | In `service.py`, single `_guarded` helper encapsulates error catching, counting, and consecutive failure logging across collect, store, export, and prune. `__main__.py` reuses `format_row` and extracts defaults from `CollectorSettings`. | **LEAVE** | Compliant. Zero duplicate logic. |
| 2 | KISS / YAGNI | `OtelSampleExporter` uses an in-memory SDK reader without OTLP network exporters. `SqliteSampleRepository` uses standard library `sqlite3` without an ORM. `__main__.py` has no unnecessary `--store` flag. | **LEAVE** | Compliant. Built only what is needed. |
| 3 | SOLID | Single Responsibility: `Collector` coordinates; `PsutilReader` reads; `SqliteSampleRepository` stores; `OtelSampleExporter` exports; `CollectorService` schedules. Interface Segregation: `SamplePruner` separates retention from query methods. Dependency Inversion: all core coordination depends on protocols. | **LEAVE** | Compliant. Strict adherence to SOLID. |
| 4 | Separation of Concerns | Hardware sampling, math calculation, storage serialization, and telemetry formatting are strictly isolated across modules. `main.py` is the single composition root. | **LEAVE** | Compliant. Clean separation. |
| 5 | Clean Architecture | Inward dependencies enforced by `import-linter` (7 contracts kept, 0 broken). `collector` never imports `storage`. `models` imports nothing outside itself. `psutil` and `opentelemetry` strictly isolated. | **LEAVE** | Compliant. Contracts verified. |
| 6 | Low Coupling, High Cohesion | Modules communicate via typed protocols and immutable models (`Sample`, `RawReading`, `OwnUsage`, `CollectorStats`). SQLite queries parameterised and encapsulated. | **LEAVE** | Compliant. Cohesive design. |
| 7 | Security by Design | Collector and smoke CLI are strictly read-only toward the machine. No shell strings, no dynamic code execution, inputs validated at boundary. Storage writes restricted to configured path outside monitored root. | **LEAVE** | Compliant. Safe by construction. |
| 8 | Design Patterns | Ports and Adapters, Composition Root (`main.py`), and Context Manager cleanup (`ExitStack`) used strictly to resolve decoupling without gratuitous complexity. | **LEAVE** | Compliant. Well-motivated patterns. |
| 9 | Tests | Tests written first (failing test confirmed before each implementation). Comprehensive test suite (unit, property-based with Hypothesis, integration, live macOS tests). Zero tests weakened. | **LEAVE** | Compliant. High fidelity testing. |
| 10 | Refactoring | Atomic, behavior-preserving commits with green verification checks before each commit. | **LEAVE** | Compliant. Clean history. |

---

### Carried Forward

The following constraints, design details, and operational notes are carried forward into subsequent phases:
- **T2 (Detector)**:
  - Must tolerate timestamp gaps (caused by failed collection ticks or suspended machines) when assembling scoring windows.
  - Must read training samples via `SqliteSampleRepository.training_window(since, exclude_flagged=True)`, not raw queries.
  - The `anomaly_score` column already exists from migration 1; migration 2 adds `detection_level`.
- **V2 (Live Collection on Linux VM)**:
  - Re-verify CPU, RAM, disk, and network readings against Linux OS tools (`top`, `free -m`, `df -h`).
  - Verify that the 2 GB loopback sandbox mount operates cleanly as `disk_path`.
  - Validate that Linux numbers conform to the exact collector formulas.
- **V6 (Owner-Facing Integration)**:
  - `main.py` will supply real `FlagProvider` implementations wired to the incident manager and LLM planner (replacing `NullFlags`).
- **Telemetry Limits**:
  - macOS disk percentage figures in development are indicative only (due to APFS dynamic space sharing across container volumes) and are never used in evaluation results.
  - Host network throughput across non-loopback interfaces includes Mendro's own network traffic (due to lack of per-process network counters in psutil); this documented limitation is stated in the engineering report.

---

### Phase T1 Completion & Sign-Off Status
- **Status**: **Phase T1 COMPLETE & SIGNED OFF** — merged to `main`, tagged `T1-done`.
- **Done-When Criteria**: All 4 acceptance items from `docs/COLLECTOR_DESIGN.md` Section 14 verified and ticked.
- **Tag**: `T1-done`.

### T1 Starting State

1. **T0 Completion Confirmation**:
   - **Models**: `backend/src/mendro/models/core.py` implements all frozen Pydantic v2 models: `Sample`, `FixPlan`, `CheckResult`, `Decision`, `Approval`, `ActionSpec`, and `Policy`.
   - **Enums**: `backend/src/mendro/models/enums.py` implements all enums: `Operation`, `FaultType`, `CheckStatus`, `Verdict`, `Risk`, `PlanSource`, `ReasonCode`.
   - **Clock / FakeClock**: `backend/src/mendro/models/clock.py` implements `Clock` ABC, `SystemClock` (`time.time()`), and `FakeClock` (`now()`, `advance()`, `set()`).
   - **Interfaces**: `backend/src/mendro/models/interfaces.py` defines `EvidenceSource`, `Planner`, and `Verifier`.
   - **Policy Loader**: `backend/src/mendro/config/loader.py` reads `policy.yaml` into validated frozen `Policy` and `ActionSpec` instances.
   - **FakeEvidence**: `backend/src/mendro/evidence/fake.py` provides dict-driven `FakeEvidence` conforming to `EvidenceSource` for deterministic tests.
   - All T0 tests pass (19 tests, 93% line coverage), `mypy --strict` passes with 0 errors, and 3 architecture contracts are kept.

2. **Sample Model Exact Fields** (`backend/src/mendro/models/core.py`):
   ```python
   class Sample(BaseModel):
       model_config = ConfigDict(frozen=True)

       timestamp: float
       cpu_pct: float
       ram_pct: float
       disk_pct: float
       disk_growth_pct_per_min: float
       net_kbps: float
       during_incident: bool
       llm_running: bool
   ```

3. **Settings File Status and Contents** (`backend/src/mendro/config/settings.py`):
   - The file exists (21 lines).
   - Contents:
     ```python
     import os


     class Settings:
         def __init__(self) -> None:
             self.env: str = os.getenv("MENDRO_ENV", "development")
             self.sandbox_root: str | None = os.getenv("MENDRO_SANDBOX_ROOT", None)

         def is_sandbox_configured(self) -> bool:
             return bool(self.sandbox_root and self.sandbox_root.strip())

         def assert_sandbox_configured(self) -> None:
             if not self.is_sandbox_configured():
                 msg = (
                     "Sandbox root is not configured. "
                     "Destructive actions refuse to run on un-sandboxed systems."
                 )
                 raise RuntimeError(msg)


     settings = Settings()
     ```
   - Note: Currently lacks `CollectorSettings`, which will be added in Prompt 2.

4. **Tooling & Config State**:
   - **Makefile**: Defines targets `help`, `setup`, `lint`, `typecheck`, `arch`, `test`, `eval-mutations`, `detector-report`, `dashboard-build`, `check`, plus frontend targets (`frontend-install`, `frontend-dev`, `frontend-check`, `frontend-build`, `frontend-smoke`). Note: `collector-smoke` is not yet present; `typecheck` strictly checks `backend/src/mendro/models` and `backend/src/mendro/verifier`.
   - **requirements.txt**: 60 pinned dependencies including `pydantic==2.14.3`, `psutil==7.2.2`, `APScheduler==3.11.3`, `hypothesis==6.170.15`, `import-linter==2.16`, `opentelemetry-api==1.45.2`. Missing: `opentelemetry-sdk`.
   - **import-linter config** (`backend/pyproject.toml`): 3 contracts present: `Verifier independence`, `Planner independence from verifier`, and `Models independence`. Missing: `Collector independence` contract.

5. **`make check` Honest Execution Report**:
   - Running `make check` directly via the system `/usr/bin/make` fails at the macOS toolchain level with:
     ```text
     You have not agreed to the Xcode and Apple SDKs license. You must agree to the license below in order to use Xcode.
     Press enter to display the license:
     ```
     This occurs because macOS routes `/usr/bin/make` through an Apple developer shim requiring license acceptance (`sudo xcodebuild -license accept`).
   - Running the four underlying commands directly using `.venv` binaries:
     - **lint** (`.venv/bin/ruff check backend && .venv/bin/ruff format --check backend`): **PASSED** (all checks passed, 29 files already formatted).
     - **typecheck** (`.venv/bin/mypy ...`): **PASSED** (0 issues in 7 strict source files, 0 issues in 29 total source files).
     - **arch** (`cd backend && PYTHONPATH=src ../.venv/bin/lint-imports`): **PASSED** (3 contracts kept, 0 broken).
     - **test** (`cd backend && ../.venv/bin/pytest --cov=src/mendro --cov-report=term-missing tests/`): **PASSED** (19 passed in 0.25s, 93% line coverage).
   - Conclusion: All Python quality and test gates pass 100%. The Makefile failure is purely a host-level Xcode license prompt on `/usr/bin/make`.

---

### Section 15 Decisions Table

| # | Decision | Recommended | Developer Approval |
|---|---|---|---|
| 1 | Sampling interval | 5 s | |
| 2 | Growth window and method | 60 s, least-squares slope | |
| 3 | Own processes | Agent tree only. Ollama handled by `llm_running`. | |
| 4 | Flags | Injected via `FlagProvider`, `NullFlags` by default | |
| 5 | Disk path | `/` on the Mac, sandbox mount in the VM, DB kept outside it | |
| 6 | New dependencies | `opentelemetry-api` (already installed), `opentelemetry-sdk==1.45.2`. Nothing else. | |
| 7 | Failed read | Store nothing, count the failure | |
| 8 | `anomaly_score` column | Added now in SQLite table, nullable, used by T2 | |
| 9 | Network own-traffic | Documented limit, not subtracted | |
| 10 | Record as Decision 0006 | Yes (API reconciliation becomes 0007) | |

---

### T1 Implementation Plan (Prompts 1 – 10)

#### P1: Plan and Gate (This Prompt)
- **Files Created/Modified**: `PROGRESS.md`, `docs/decisions/0006-collector-design.md`.
- **Tests**: None (planning only).
- **Commands**: Branch checkout `git checkout -b phase-T1-collector`, state inspection commands, `make check` diagnostic runs.
- **Gate**: Stop and wait for developer sign-off on plan, decisions, and required install commands.

#### P2: Collector Ports, CollectorSettings, Fakes, Import-Linter Contract
- **Files Created/Modified**:
  - Create `backend/src/mendro/collector/ports.py`: `RawReading` (frozen), protocols `RawReader`, `FlagProvider`, `SampleStore`, `SampleExporter`, exception `ReadError`, and default `NullFlags`.
  - Create `backend/src/mendro/collector/fakes.py`: `FakeReader`, `FakeFlags`, `InMemorySampleStore`, `RecordingExporter`.
  - Modify `backend/src/mendro/config/settings.py`: Add `CollectorSettings` (`interval_s=5`, `growth_window_s=60`, `disk_path="/"`, `db_path=".local/mendro.db"`, `retention_days=14`, `own_process_names=[]`, `otel_enabled=True`) with validation.
  - Modify `backend/pyproject.toml`: Add `Collector independence` import-linter contract (collector must not import verifier, planners, matcher, explain, api, notify, executor, storage); add `mendro.collector.*` to strict mypy overrides.
- **Tests Written**:
  - `backend/tests/test_collector_ports.py`: Unit tests for `RawReading` immutability, protocol compliance for fakes, `NullFlags` methods, `CollectorSettings` defaults and validation errors.
  - `backend/tests/test_arch.py`: Extend to verify `Collector independence` contract.
- **Commands**:
  - `.venv/bin/ruff check backend && .venv/bin/ruff format --check backend`
  - `.venv/bin/mypy --config-file backend/pyproject.toml --strict backend/src/mendro/collector`
  - `cd backend && PYTHONPATH=src ../.venv/bin/lint-imports`
  - `cd backend && ../.venv/bin/pytest tests/test_collector_ports.py tests/test_arch.py`

#### P3: DiskGrowthTracker and RateCalculator (Pure Logic, Property Tests)
- **Files Created/Modified**:
  - Create `backend/src/mendro/collector/rates.py`: `RateCalculator` (converts cumulative byte counter deltas to kbps, handling resets and dt <= 0), `DiskGrowthTracker` (sliding deque of timestamp/disk_pct over `growth_window_s`, least-squares slope in %/min, returns 0.0 if < 3 points).
- **Tests Written**:
  - `backend/tests/test_rates.py`:
    - Unit tests: `DiskGrowthTracker` flat line (0.0), positive ramp, decline, window eviction, < 3 points returning 0.0; `RateCalculator` normal delta, counter wrap/reset returning 0.0, zero/negative dt returning 0.0.
    - Property tests (`hypothesis`): `RateCalculator` output is invariant non-negative float $\ge 0.0$; `DiskGrowthTracker` synthetic linear ramp slope matches input slope within numerical tolerance; timestamp jitter stability.
- **Commands**:
  - `.venv/bin/ruff check backend && .venv/bin/ruff format --check backend`
  - `.venv/bin/mypy --config-file backend/pyproject.toml --strict backend/src/mendro/collector`
  - `cd backend && ../.venv/bin/pytest tests/test_rates.py`

#### P4: OwnProcessSet
- **Files Created/Modified**:
  - Create `backend/src/mendro/collector/own_processes.py`: `OwnProcessSet` tracks current agent process and all recursive child processes plus configured `own_process_names`. Caches `psutil.Process` objects keyed by `(pid, create_time)` for baseline cpu tracking; handles `NoSuchProcess` and `AccessDenied` cleanly.
- **Tests Written**:
  - `backend/tests/test_own_processes.py`: Mocked `psutil` tests for process discovery, recursive child hierarchy traversal, named process matching, handling exited/zombie child processes (`NoSuchProcess`), permission errors (`AccessDenied`), and eviction of terminated pids from cache.
- **Commands**:
  - `.venv/bin/ruff check backend && .venv/bin/ruff format --check backend`
  - `.venv/bin/mypy --config-file backend/pyproject.toml --strict backend/src/mendro/collector`
  - `cd backend && ../.venv/bin/pytest tests/test_own_processes.py`

#### P5: PsutilReader
- **Files Created/Modified**:
  - Create `backend/src/mendro/collector/reader.py`: `PsutilReader` implementing `RawReader`. CPU subtraction: `(system_core_pct * ncpu - own_core_pct) / ncpu`, clamped to [0, 100]. RAM subtraction: `(used_bytes - own_rss_bytes) / total_bytes * 100`, clamped to [0, 100]. Disk percentage: `psutil.disk_usage(disk_path)` clamped [0, 100]. Network bytes: sum of sent+received across non-loopback NICs. Translates psutil exceptions to `ReadError`.
- **Tests Written**:
  - `backend/tests/test_reader.py`: Mocked `psutil` tests for CPU and RAM subtraction formulas, clamping when own process usage exceeds system usage, loopback exclusion, byte summation across multiple NICs, error translation to `ReadError`, and `prime()` execution.
- **Commands**:
  - `.venv/bin/ruff check backend && .venv/bin/ruff format --check backend`
  - `.venv/bin/mypy --config-file backend/pyproject.toml --strict backend/src/mendro/collector`
  - `cd backend && ../.venv/bin/pytest tests/test_reader.py`

#### P6: Collector Assembly
- **Files Created/Modified**:
  - Create `backend/src/mendro/collector/collector.py`: `Collector` assembling `RawReader`, `Clock`, `RateCalculator`, `DiskGrowthTracker`, and `FlagProvider`. Implements `collect() -> Sample`: coordinates reads, rate calculations, flags, clamps percentage bounds to [0.0, 100.0], rejects NaN/inf with `ReadError`, returns frozen `Sample`.
  - Modify `backend/src/mendro/collector/__init__.py`: Export public collector classes and exceptions.
- **Tests Written**:
  - `backend/tests/test_collector.py`: Unit tests using `FakeReader`, `FakeClock`, `FakeFlags`. Verifies correct `Sample` assembly, timestamp alignment, clamping of boundary values, rejection of NaN/inf with `ReadError`, and flag propagation.
- **Commands**:
  - `.venv/bin/ruff check backend && .venv/bin/ruff format --check backend`
  - `.venv/bin/mypy --config-file backend/pyproject.toml --strict backend/src/mendro/collector`
  - `cd backend && ../.venv/bin/pytest tests/test_collector.py`

#### P7: SQLite Schema and SqliteSampleRepository
- **Files Created/Modified**:
  - Create `backend/src/mendro/storage/schema.py`: Migration runner with `PRAGMA user_version`. Version 1 schema creates `metric_sample` table with nullable `anomaly_score REAL` and `idx_metric_sample_ts`.
  - Create `backend/src/mendro/storage/sample_repository.py`: `SqliteSampleRepository` implementing `SampleStore` protocol. Methods: `add`, `add_many`, `latest`, `range`, `training_window` (excludes flagged samples), `count`, `prune`. WAL journal mode, `NORMAL` synchronous, thread-safe lock.
  - Modify `backend/src/mendro/storage/__init__.py`: Export `SqliteSampleRepository`.
- **Tests Written**:
  - `backend/tests/test_storage.py`: SQLite tests in `:memory:` and temporary directory. Verifies schema migration, `Sample` round-trip insertion and retrieval, `latest(n)` ordering, `range` filtering, `training_window` exclusion of `during_incident` and `llm_running` samples, `prune` retention cleanup, and multithreaded concurrent write safety.
- **Commands**:
  - `.venv/bin/ruff check backend && .venv/bin/ruff format --check backend`
  - `.venv/bin/mypy --config-file backend/pyproject.toml --strict backend/src/mendro/storage`
  - `cd backend && ../.venv/bin/pytest tests/test_storage.py`

#### P8: OpenTelemetry Adapter
- **Files Created/Modified**:
  - Create `backend/src/mendro/collector/otel.py`: `OtelSampleExporter` implementing `SampleExporter`. Configures MeterProvider with in-memory reader; records gauge metrics for CPU, RAM, disk, network throughput, and `mendro.disk.growth`. Isolates exceptions; supports `otel_enabled=False` no-op mode.
- **Tests Written**:
  - `backend/tests/test_otel.py`: Verifies gauge recording upon `export(sample)`, validates metric values via in-memory SDK reader, confirms zero outbound network calls, tests error isolation when meter fails, and verifies no-op behavior when disabled.
- **Commands**:
  - `.venv/bin/ruff check backend && .venv/bin/ruff format --check backend`
  - `.venv/bin/mypy --config-file backend/pyproject.toml --strict backend/src/mendro/collector`
  - `cd backend && ../.venv/bin/pytest tests/test_otel.py`

#### P9: CollectorService (APScheduler)
- **Files Created/Modified**:
  - Create `backend/src/mendro/collector/service.py`: `CollectorService` managing recurring background jobs via APScheduler `BackgroundScheduler` (sampling job every `interval_s`, retention pruning job every 24h). Implements testable `tick()` method running collect $\rightarrow$ store $\rightarrow$ export with step isolation. Exposes `stats()` counter; logs single warning on 3 consecutive read failures. Clean `start()` and `stop()`.
- **Tests Written**:
  - `backend/tests/test_service.py`: Direct unit tests on `tick()`: reader failure increments counter and continues, storage failure does not halt export, export failure does not halt storage. Warning logging on 3 consecutive failures. Scheduler lifecycle start/stop tests.
- **Commands**:
  - `.venv/bin/ruff check backend && .venv/bin/ruff format --check backend`
  - `.venv/bin/mypy --config-file backend/pyproject.toml --strict backend/src/mendro/collector`
  - `cd backend && ../.venv/bin/pytest tests/test_service.py`

#### P10: Smoke CLI, Live Test, Makefile, Coverage, Close-Out
- **Files Created/Modified**:
  - Create `backend/src/mendro/collector/__main__.py`: CLI entry point (`python -m mendro.collector`) for standalone read-only sampling loop printing formatted tables to stdout.
  - Create `backend/tests/test_live_collector.py`: Opt-in live test (`@pytest.mark.live`, skipped by default) running real psutil sampling and demonstrating own-process CPU exclusion with a spawned busy child process.
  - Create `backend/tests/test_cli.py`: Unit tests for CLI flags (`--samples`, `--interval`, `--no-otel`, `--dry-run`).
  - Modify `Makefile`: Add `collector-smoke` target; update `typecheck` target to include `backend/src/mendro/collector` and `backend/src/mendro/storage`.
  - Modify `PROGRESS.md`: Record final test results, line coverage (>90% on collector and sample repository), smoke test output, and phase sign-off.
- **Commands**:
  - `.venv/bin/ruff check backend && .venv/bin/ruff format --check backend`
  - `.venv/bin/mypy --config-file backend/pyproject.toml --strict backend/src/mendro/models backend/src/mendro/verifier backend/src/mendro/collector backend/src/mendro/storage`
  - `cd backend && PYTHONPATH=src ../.venv/bin/lint-imports`
  - `cd backend && ../.venv/bin/pytest --cov=src/mendro/collector --cov=src/mendro/storage/sample_repository --cov-report=term-missing tests/`
  - `.venv/bin/python -m mendro.collector --samples 3 --dry-run`

---

### Task 15 Summary: Polish and Handoff

#### What Passed
1. **Error & Not-Found Pages**: Calm, plain-language wording in `frontend/src/app/not-found.tsx` and `frontend/src/app/error.tsx`. Tested in `tests/error-pages.test.tsx` (9 tests passing).
2. **Document Metadata & Favicon**: Unique document titles in `[Name] · Mendro` format for every route in both local and remote views via `useDocumentTitle` hook. Inline SVG favicon in `frontend/public/favicon.svg` (wordmark M in rounded square, black, white, and light blue only). Tested in `tests/metadata.test.ts` (3 tests passing).
3. **Development-only `/styleguide`**: Clean build-time route exclusion in `scripts/build.mjs` and verification in `scripts/check-static.mjs`. Verified absent from both `out/local` and `out/remote`. Tested in `tests/check-static.test.ts` (15 tests passing).
4. **Accessibility Tests with `axe-core`**: Pinned exact dependency `axe-core@4.10.2`. Comprehensive testing in `tests/axe.test.tsx` across all pages, light/dark themes, and states (loading, error, empty, populated, S1, S2, S4, S5). Asserted 0 critical, 0 serious, and 0 moderate violations!
5. **Structure & Keyboard Tests**: Exactly one `<h1>` per page, no skipped heading levels, landmarks present, skip-link first tab stop, logical tab order, accessible element names, visible focus rings, reduced-motion pulse/transition suppression, aria-live regions announcing only on change. Tested in `tests/structure-keyboard.test.tsx` (25 tests passing).
6. **Responsive Code Pass**: All tables wrapped in `overflow-x-auto` or reflowed to mobile cards, `overflow-wrap: anywhere` on monospace identifiers and hashes, touch targets >= 44px on coarse pointers. Tested in `tests/responsive.test.tsx` (6 tests passing).
7. **Smoke Test (`scripts/smoke.mjs`)**: Node-only static server testing `out/local` and `out/remote` on random ports. Verified HTTP 200 on all routes + `/404.html`, single `<h1>` in static shells, non-empty `<title>`, `lang="en"`, zero disallowed external URLs, all referenced static assets exist on disk, zero files > 1MB. Tested in `tests/smoke.test.ts` (8 tests passing). Target `make frontend-smoke` passing.
8. **Bundle Report (`scripts/bundle-report.mjs`)**: Generated `frontend/BUNDLE.md` with route × first load JS table. Three heaviest routes: `/` (local view: 233 kB), `/` (remote view: 233 kB), `/admin/customer` (remote view: 226 kB).
9. **Clean-up Sweep**: Cleaned up leftover phrases, dead code, and stubs. Zero `console.log` in `frontend/src/`. Zero skipped tests across all test suites.
10. **Design Audit**: `node scripts/check-design.mjs` passing cleanly (zero color literal violations, zero non-token classes, self-hosted fonts verified).
11. **Backend Handoff Documentation (`docs/FRONTEND_HANDOFF.md`)**: Full architectural specification covering pages, 12 `DataSource` methods, `Auth` interface, environment variables, dual API tables (local agent & relay), mirrored Python type contracts, collected backend notes (Tasks 3–14), and roadmap for live integration.
12. **Frontend QA Checklist (`docs/frontend-qa.md`)**: Unticked browser QA checklist covering themes, 320px viewport, 200% zoom, keyboard, screen readers, reduced motion, scenarios S1–S7, and 14 exact screenshot specifications.
13. **Updated README (`frontend/README.md`)**: Commands, environment variables, directory tree, scenario catalog, and handoff links.
14. **Final Verification**:
    - `make frontend-check`: PASSED (70 test files, 591 tests, 0 skipped, 0 failed).
    - `make frontend-build`: PASSED (both views assembled).
    - `make frontend-smoke`: PASSED (all static shell criteria met).
    - `make check`: PASSED (Ruff clean, Mypy strict clean, 3 arch contracts kept, 19/19 pytest tests passed).
    - Updated `docs/ENGINEERING.md` with Track F delivery note under Track A.

#### What Failed
- Nothing. All gates, checks, and criteria passed with zero errors and zero warnings.

#### What is Next
- Track F (Frontend Dashboard) is completely delivered and handed off.
- The next phase is **Track A: Phase T1 (Mutation list)** in Python.

#### Allowed New Dependency
- `axe-core`: Pinned exact version `4.10.2` as a dev dependency for automated accessibility regression testing in Task 15.

#### Planned Steps (Sub-tasks 1 - 14)
1. **Error & Not-Found Pages**:
   - Write tests first (`tests/error-pages.test.tsx`) for plain calm text, links, keyboard focus on heading on mount, and zero stack trace / error message leakage.
   - Implement `frontend/src/app/not-found.tsx` (plain copy: "We could not find that page.", "It may have moved, or the address may be wrong.", button "Go to the overview" in local / "Go to your machines" in remote).
   - Implement `frontend/src/app/error.tsx` (global error boundary, copy: "Something went wrong on this page.", button "Try again" calling `reset()`, button "Go to the overview" / "Go to your machines"). Both pages wrapped in `AppShell`.
2. **Document Metadata & Favicon**:
   - Write tests in `tests/metadata.test.ts` asserting unique title for every route in both views ("Overview · Mendro", "Incidents · Mendro", etc.).
   - Set `<title>` dynamically / per-page. Ensure `lang="en"` on `<html>`, viewport meta, light/dark theme-color metas (`#FFFFFF` and `#09090B`).
   - Create inline SVG favicon `frontend/public/favicon.svg` (wordmark letter M in rounded square, only black, white, and light blue).
3. **Development-only `/styleguide`**:
   - Exclude `/styleguide` from production builds in `frontend/scripts/build.mjs` (both local and remote) and guard route in dev.
   - Extend `frontend/scripts/check-static.mjs` to fail if `/styleguide` appears in `out/local` or `out/remote`.
   - Update tests in `frontend/tests/check-static.test.ts`. Update on-page note in `styleguide/page.tsx`.
4. **Accessibility Tests with `axe-core`**:
   - Create helper `frontend/src/test/axe.ts` wrapping `axe.run` with `color-contrast` disabled (jsdom cannot compute computed styles; document in helper and QA doc).
   - Write comprehensive tests in `frontend/tests/axe.test.tsx` covering all pages, both views, light/dark, and states (loading, error, empty, populated, S1, S2, S4, S5).
   - Assert zero serious/critical violations. Report moderate violations. Fix any real issues in components.
5. **Structure & Keyboard Tests**:
   - Write tests in `frontend/tests/structure-keyboard.test.tsx`: exactly one `<h1>` per page, no skipped heading levels, landmarks (banner/nav, single main), skip-to-content first tab stop, logical tab order, accessible names, no positive tabindex, visible focus ring classes, focus moves to h1 on route change, reduced-motion disables pulse/transitions, aria-live announces only on change.
6. **Responsive Code Pass**:
   - Audit all components across 320px, 375px, 640px, 1024px, 1280px.
   - Ensure table horizontal overflow wrapping or mobile cards, `overflow-wrap: anywhere` on monospace paths/ids, touch targets >= 44px on coarse pointers, no fixed overflow-causing widths, 200% zoom reflow.
   - Add responsive regression tests in `frontend/tests/responsive.test.tsx`.
7. **Smoke Test Script (`scripts/smoke.mjs`)**:
   - Implement node-only smoke test using `node:http`, `node:fs`, `node:path`.
   - Serve `out/local` and `out/remote` on random ports, fetch all routes + `/404.html`, assert 200, one h1 in static shell, title, lang="en", no disallowed external URLs, all referenced assets exist, no file > 1MB.
   - Add `make frontend-smoke` target in `Makefile` and wire into `frontend-build` verification. Add unit tests for smoke helpers in `frontend/tests/smoke.test.ts`.
8. **Bundle Report (`scripts/bundle-report.mjs`)**:
   - Parse Next.js build output, generate `frontend/BUNDLE.md` with route × first-load JS size table. Report 3 heaviest routes.
9. **Clean-up Sweep**:
   - Search for placeholder wording, TODO/FIXME, console.log. Resolve and clean up. Check for unused exports, CSS, packages. Ensure 0 skipped tests.
10. **Design Audit**:
    - Run `node scripts/check-design.mjs`. Verify tokens, typography, shadows, no non-token colors, gradients, or emoji. Test both themes across all pages.
11. **Backend Handoff Documentation (`docs/FRONTEND_HANDOFF.md`)**:
    - Write complete handoff spec covering architecture, pages, 12 DataSource methods, Auth interface, environment variables, API tables, contract tests, all collected backend notes from Tasks 3-14, known gaps, and live source integration.
12. **Frontend QA Checklist (`docs/frontend-qa.md`)**:
    - Create unticked manual QA checklist covering themes, viewports, zoom, keyboard navigation, screen reader pass, reduced motion, offline demo, S2 5-second test, color blindness, and 14 required screenshot specifications.
13. **Update `frontend/README.md`**:
    - Document installation, dev, test, build, smoke test, serve commands, env vars, project structure tree, mock scenarios, and links to handoff/QA docs.
14. **Final Verification**:
    - Run `make frontend-check`, `make frontend-build`, `make frontend-smoke`, `make check`. Update `docs/ENGINEERING.md` Track A T6 note. Create tags `fe-task-15-done` and `frontend-v1`. Prepare report.


### Task 14b Completion Summary: Owner and Admin Roles in Remote View

#### Verification Results
- **`make frontend-check`**: PASSED — ESLint clean (0 errors, 0 warnings), TypeScript `tsc --noEmit` clean, Vitest 64 files / 521 tests passed, `check-static.mjs` passed (no external calls, no forbidden structures, no view leakage), `check-design.mjs` passed (all tokens, palette constraints, self-hosted fonts verified).
- **`make frontend-build`**: PASSED — `out/local` (10 pages, no admin routes), `out/remote` (10 pages including `/admin/`, `/admin/customer/`, `/admin/counts/`), `check-static.mjs` passed with zero errors.
- **`make check`**: PASSED — Ruff check clean, Ruff format clean, Mypy strict + full clean (0 issues across 29 backend files), import-linter 3 architecture contracts kept, Pytest 19 passed, 93% coverage.

#### Build Outputs
- **`out/local`**: `index.html`, `alerts/`, `demo/`, `incident/`, `incidents/`, `login/`, `settings/`, `styleguide/`, `404.html`, `404/` (remote-only routes `machine/`, `counts/`, `admin/` successfully excluded)
- **`out/remote`**: `index.html`, `admin/` (`index.html`, `customer/`, `counts/`), `counts/`, `login/`, `machine/`, `styleguide/`, `404.html`, `404/` (local-only routes `alerts/`, `demo/`, `incident/`, `incidents/`, `settings/` successfully excluded)

#### Muted Security Architecture Note
Screen rules only: `RoleGuard` and UI scoping in `MockSource` / components are strictly client-side presentation conveniences. The cloud relay must authenticate every session and enforce multi-tenant authorization scoping on every API endpoint.

#### Backend & Handoff Notes
1. **Relay session & scoping**: The relay must return `{ role, account }` with the session and enforce tenant isolation / scoping on every endpoint. Client-side rules are only a user experience convenience.
2. **Required relay endpoints**:
   - `POST /auth/login` returning `{ account: Account }`
   - `GET /customers` endpoint for admin (currently derived via `groupByCustomer(listMachines())` on frontend because `DataSource` has no `customers` method)
   - Scoped `GET /machines`, `GET /machines/{id}` (with `recent: []` for admin, 404 for out-of-scope owner), and `GET /incidents/counts`
   - Data models: `MachineStatus` must carry `customer_id: string` and `customer_name: string`; `IncidentCount` must carry `customer_id: string` and `machine_id: string`.
3. **Billing definition**: Admin figures are incident counts only. "Billable incidents" are still undefined. The word "billing" appears nowhere in the UI.
4. **Roles specification**: The owner and admin roles are a design proposal and are not specified in the original documents beyond the HIT400 Chapter 3 use case diagram.

#### Files Created (10)
- `frontend/src/app/admin/page.tsx` — Customers overview: 4 summary cards, customer table sorted by worst state first then name, responsive cards below 640px, derived via `groupByCustomer(listMachines())`.
- `frontend/src/app/admin/customer/page.tsx` — Customer detail: breadcrumb, customer header with worst-state pill, grid of machine cards (not links, no incident summaries), scoped weekly incident counts chart & breakdown table, calm not-found card.
- `frontend/src/app/admin/counts/page.tsx` — Admin incident counts: customer filter dropdown kept in URL as `?customer=`, 3 summary cards, weekly bar chart, customer breakdown table, responsive stacked cards, CSV download `mendro-incident-counts-by-customer.csv`.
- `frontend/src/components/remote/RoleGuard.tsx` — Screen-level guard: neutral skeleton while checking, redirect to `/login` if not signed in when gate active, calm access-denied card for owner on `/admin`, `router.replace('/admin/')` for admin on owner routes.
- `frontend/src/lib/admin.ts` — Pure functions: `groupByCustomer`, `customerState`, `customerSummary`, `windowTotalFor`, `mostCommonFor`, `adminCountsToCsv`.
- `frontend/src/lib/adminText.ts` — Plain-language strings, role labels, access-denied and not-found messages, privacy line.
- `frontend/src/lib/roles.ts` — Role helpers: `homeFor`, `canAccess`, `routesFor`.
- `frontend/tests/admin-lib.test.ts` — 10 unit tests for admin pure functions.
- `frontend/tests/admin-pages.test.tsx` — 5 integration tests for admin overview, customer detail, and counts pages.
- `frontend/tests/admin-text.test.ts` — 5 unit tests for plain-language rules on admin strings.
- `frontend/tests/auth-roles.test.ts` — 6 tests for role-based mock authentication, session storage, and dev role fallbacks.
- `frontend/tests/role-guard.test.tsx` — 4 tests for RoleGuard behavior across routes and roles.
- `frontend/tests/roles.test.ts` — 7 tests for role navigation, access rules, and home routes.
- `frontend/tests/scoping.test.ts` — 10 tests verifying mock scoping (owner tenant isolation, admin visibility, no incident summary leakage).

#### Files Modified (22)
- `Makefile` — added `frontend-dev-remote-admin` target (`NEXT_PUBLIC_MOCK_ROLE=admin`).
- `docs/FRONTEND_SPEC.md` — minimal additions: `Role`, `Account`, fields on `MachineStatus` and `IncidentCount` in 6.1; admin pages subsection in 7.2.
- `frontend/scripts/build.mjs` — added `'admin'` to `REMOTE_EXCLUSIVE` routes stashed during local build.
- `frontend/scripts/check-static.mjs` — added `'admin'` to `remoteExclusive` routes forbidden in local build.
- `frontend/src/app/counts/page.tsx` — wrapped in `RoleGuard`.
- `frontend/src/app/login/page.tsx` — role-aware navigation: owner -> `/`, admin -> `/admin/`; updated copy to "Sign in to your Mendro account." and mock helper text.
- `frontend/src/app/machine/page.tsx` — wrapped in `RoleGuard`.
- `frontend/src/app/page.tsx` — wrapped remote fleet view in `RoleGuard`.
- `frontend/src/auth/LiveAuth.ts` — added `getAccount(): Account | null` stub.
- `frontend/src/auth/MockAuth.ts` — full account management in `sessionStorage` under `mendro.account`, email prefix admin detection, dev role fallback.
- `frontend/src/auth/index.tsx` — `account` state in `AuthContextValue` and `AuthProvider`, safe fallback handling for stubs in dev mode.
- `frontend/src/auth/types.ts` — `signIn` returns `{ ok: true, account: Account }`, `getAccount` added, re-exports `Account` and `Role`.
- `frontend/src/components/shell/AppShell.tsx` — displays account name and role badge ("Owner" / "Admin") in remote view sidebar footer and mobile menu; hidden in local view.
- `frontend/src/components/shell/Navigation.tsx` — role-aware navigation via `routesFor(view, role)`.
- `frontend/src/components/ui/PrivacyFooter.tsx` — accepts optional `text` prop for admin privacy line.
- `frontend/src/data/mock/MockSource.ts` — tenant scoping via `sessionProvider`: owner sees own customer data, admin sees all (with `recent: []`), cross-customer access blocked.
- `frontend/src/data/mock/remote.ts` — expanded to 3 customers and 7 machines, deterministic 12-week incident count generation with `customer_id` and `machine_id`.
- `frontend/src/lib/routes.ts` — role-aware `routesFor(view, role)` returning `REMOTE_ADMIN_ROUTES` or `REMOTE_OWNER_ROUTES`.
- `frontend/src/lib/types.ts` — added `Role`, `Account`, updated `MachineStatus` and `IncidentCount`.
- `frontend/tests/auth.test.ts` — updated for `{ ok: true, account }` return and LiveAuth `getAccount`.
- `frontend/tests/check-static.test.ts` — tests for `/admin` routes permitted in remote, forbidden in local.
- `frontend/tests/counts.test.ts` — updated fixtures with `customer_id` and `machine_id`.
- `frontend/tests/fleet-page.test.tsx` — updated fixtures with customer fields.
- `frontend/tests/fleet.test.ts` — updated fixtures with customer fields.
- `frontend/tests/hooks.test.tsx` — updated fixtures with customer fields.
- `frontend/tests/machine-page.test.tsx` — updated fixtures with customer fields.
- `frontend/tests/mock-history.test.ts` — consistency and seed determinism tests for 3 customers / 7 machines.
- `frontend/tests/mock-source.test.ts` — updated assertions for tenant scoping and fixture fields.
- `frontend/tests/privacy.test.tsx` — expanded with assertions for admin pages and mock scoping.
- `frontend/tests/remote-login.test.tsx` — updated for role-aware redirect and new helper copy.
- `frontend/tests/routes.test.ts` — updated for `routesFor(view, role)`.

#### Decisions Not Explicitly Covered by Spec
1. Customer list is derived on the frontend via `groupByCustomer(listMachines())` because `DataSource` has no `customers()` method; handoff notes request `GET /customers` from the relay.
2. Machine cards on the admin customer page reuse styling from `MachineCard` but strip links and action buttons, ensuring admins cannot navigate to machine detail or send commands.
3. Recharts BarChart in `/admin/customer` and `/admin/counts` uses CSS custom properties (`var(--border)`, `var(--fg-muted)`, `var(--hover)`, `var(--blue-300)`) to strictly comply with `check-design.mjs` design tokens.
4. When `NEXT_PUBLIC_REQUIRE_LOGIN !== 'true'`, `AuthProvider` and `useAuth()` catch `LiveAuth` stub errors and supply the dev role fallback from `NEXT_PUBLIC_MOCK_ROLE`, allowing live mode development without crashing before live auth is implemented.

### Task 14b Plan: Owner and Admin Roles in Remote View

#### Muted Security Architecture Note
Screen rules only: `RoleGuard` and UI scoping in `MockSource` / components are strictly client-side presentation conveniences. The cloud relay must authenticate every session and enforce multi-tenant authorization scoping on every API endpoint.

#### Backend & Handoff Notes
1. **Relay session & scoping**: The relay must return `{ role, account }` with the session and enforce tenant isolation / scoping on every endpoint. Client-side rules are only a user experience convenience.
2. **Required relay endpoints**:
   - `POST /auth/login` returning `{ account: Account }`
   - `GET /customers` endpoint for admin (currently derived via `groupByCustomer(listMachines())` on frontend)
   - Scoped `GET /machines`, `GET /machines/{id}` (with `recent: []` for admin, 404 for out-of-scope owner), and `GET /incidents/counts`
   - Data models: `MachineStatus` must carry `customer_id` and `customer_name`; `IncidentCount` must carry `customer_id` and `machine_id`.
3. **Billing definition**: Admin figures are incident counts only. "Billable incidents" are still undefined.
4. **Roles specification**: The owner and admin roles are a design proposal and are not specified in the original documents beyond the HIT400 Chapter 3 use case diagram.

#### 1. Architecture & Design Decisions
- **Contract Updates**:
  - `types.ts`: Approved contract additions only:
    - `Role = 'owner' | 'admin'`
    - `Account = { id: string; name: string; role: Role; customer_id: string | null }`
    - `MachineStatus` gains `customer_id: string` and `customer_name: string`
    - `IncidentCount` gains `customer_id: string` and `machine_id: string`
  - `auth/types.ts`:
    - `signIn` returns `{ ok: true, account: Account }` on success
    - `getAccount(): Account | null`
  - `lib/routes.ts`: `routesFor(view: ViewMode, role?: Role): RouteItem[]`
- **Auth Implementation (`src/auth/`)**:
  - `MockAuth`:
    - Store account in `sessionStorage` under `mendro.account` (JSON; try/catch; memory fallback).
    - Remote mock rule:
      - Email local part starting with `"admin"` -> `{ id: 'a-1', name: 'Provider admin', role: 'admin', customer_id: null }`.
      - Any other valid email -> `{ id: 'o-1', name: 'Ndlovu Pharmacy', role: 'owner', customer_id: 'c-ndlovu' }`.
    - Local view signs in as `{ id: 'local', name: 'This computer', role: 'owner', customer_id: null }` and never shows roles.
    - When `NEXT_PUBLIC_REQUIRE_LOGIN` is `false`, account comes from `NEXT_PUBLIC_MOCK_ROLE` (admin or owner, default owner).
    - `signOut`: removes `mendro.account` and `mendro.signedIn`.
  - `LiveAuth`: stub throwing `not_implemented` for `getAccount`.
  - Makefile: add `frontend-dev-remote-admin` target.
- **Remote Login Page**:
  - Sentence: "Sign in to your Mendro account."
  - Mock helper: "Demonstration build: any email and password work. Emails starting with admin sign in as the provider admin."
  - After success: navigate owner to `/`, admin to `/admin/`.
- **Mock Data & Scoping (`src/data/mock/remote.ts`, `MockSource.ts`)**:
  - 3 customers, 7 machines:
    - `c-ndlovu` ("Ndlovu Pharmacy"): `m-01` (healthy), `m-02` (attention), `m-03` (unreachable, last seen 4h ago). Unchanged data.
    - `c-chikwanha` ("Chikwanha Hardware"): `m-04` ("Till 1", healthy), `m-05` ("Back office", unreachable, last seen 5h ago).
    - `c-moyo` ("Moyo Clinic"): `m-06` ("Reception PC", healthy), `m-07` ("Records PC", incident).
  - Deterministic 12 weeks of `IncidentCount` for all 7 machines across 6 fault types.
  - Recent incident summaries for all machines.
  - MockSource scoping:
    - `listMachines()`: owner gets own customer machines; admin gets all; unauthenticated gets `[]`.
    - `getMachine(id)`: owner gets machine + recent if in customer, null if other customer; admin gets machine with `recent: []`; unauthenticated gets `null`.
    - `getIncidentCounts()`: owner gets own customer rows; admin gets all; unauthenticated gets `[]`.
- **Role Logic (`src/lib/roles.ts`)**:
  - `homeFor(role)`: `'/'` for owner, `'/admin/'` for admin.
  - `canAccess(role, pathname)`: checks allowed routes.
  - `routesFor(view, role)`: role-aware for remote view.
- **Role Guard (`src/components/remote/RoleGuard.tsx`)**:
  - Reading account -> skeleton.
  - Unauthenticated with login gate on -> redirect `/login`.
  - Owner accessing `/admin` -> calm Card "You do not have access to this page." with link button "Go to your machines".
  - Admin accessing owner route (`/`, `/machine`, `/counts`) -> `router.replace('/admin/')` (no flash of owner content).
  - Muted note in code and progress: screen rules only.
- **Shell (`AppShell.tsx`, `Navigation.tsx`)**:
  - Remote view shows account name and role label ("Owner" or "Admin") in sidebar footer and mobile menu, plus Sign out when gate is on.
  - Local view never shows roles.
- **Admin Pages**:
  - `/admin/` (Customers overview): 4 summary cards, customer table sorted by worst state first then name, responsive cards below 640px. Derived from `listMachines()`.
  - `/admin/customer/?id=` (Customer detail): Suspense ID reading, Breadcrumb "Customers / Name", header with state pill, machine cards (not links, no incident summaries), scoped incident counts chart & table.
  - `/admin/counts/` (Incident counts): URL filter `customer`, summary cards, bar chart, customer table, CSV download `mendro-incident-counts-by-customer.csv`.
  - Privacy footer: "This view shows counts and status only. Readings, safety checks and incident details stay on each machine."
- **Build & Static Checks**:
  - Update `build.mjs` and `check-static.mjs` to stash/check `/admin` routes as remote-exclusive.
- **Tests First**:
  - Add tests for auth roles and accounts, scoping in MockSource, admin functions, admin wording, RoleGuard, admin pages, privacy checks, routesFor/canAccess, and static checks.
  - Observe test failures, then implement.


### Task 14 Completion Summary: Remote Fleet View

#### Verification Results
- **`make frontend-check`**: PASSED — ESLint clean, tsc --noEmit clean, Vitest 57 files / 466 tests passed, static checks passed, design checks passed.
- **`make frontend-build`**: PASSED — out/local 10 HTML pages, out/remote 7 HTML pages, check-static passed.
- **`make check`**: PASSED — Ruff clean, Mypy strict + full, import-linter 3 contracts kept, Pytest 19 passed, 93% coverage.

#### Build Outputs
- **`out/local`**: index.html, alerts/, demo/, incident/, incidents/, login/, settings/, styleguide/, 404.html, 404/
- **`out/remote`**: index.html, counts/, login/, machine/, styleguide/, 404.html, 404/

#### `/incident` Nav Flag
- Previously had `nav: true`. Changed to `nav: false` (it is a detail page requiring a query parameter `id`, so it should not appear in the sidebar).

#### Files Created (17)
- `frontend/src/components/remote/MachineCard.tsx`
- `frontend/src/components/remote/RemoteFleetView.tsx`
- `frontend/src/components/ui/PrivacyFooter.tsx`
- `frontend/src/lib/counts.ts`
- `frontend/src/lib/download.ts`
- `frontend/src/lib/fleet.ts`
- `frontend/src/lib/remoteText.ts`
- `frontend/tests/counts-page.test.tsx` (6 tests)
- `frontend/tests/counts.test.ts` (13 tests)
- `frontend/tests/dev-scenario-remote.test.ts` (1 test)
- `frontend/tests/fleet-page.test.tsx` (5 tests)
- `frontend/tests/fleet.test.ts` (12 tests)
- `frontend/tests/machine-page.test.tsx` (8 tests)
- `frontend/tests/privacy.test.tsx` (3 tests)
- `frontend/tests/remote-login.test.tsx` (5 tests)
- `frontend/tests/remote-text.test.ts` (24 tests)

#### Files Modified (19)
- `Makefile` — added `frontend-dev-remote` target (port 3001)
- `frontend/scripts/build.mjs` — `/login` moved from LOCAL_EXCLUSIVE to shared
- `frontend/scripts/check-static.mjs` — `/login` treated as shared route
- `frontend/src/app/counts/page.tsx` — full implementation
- `frontend/src/app/login/page.tsx` — remote view: email + password; added `noValidate`
- `frontend/src/app/machine/page.tsx` — full implementation
- `frontend/src/app/page.tsx` — branches on `getViewMode() === 'remote'`
- `frontend/src/auth/LiveAuth.ts` — signIn accepts `{ identifier?, password }`
- `frontend/src/auth/MockAuth.ts` — signIn accepts `{ identifier?, password }`
- `frontend/src/auth/index.tsx` — updated AuthProvider for new signIn signature
- `frontend/src/auth/types.ts` — Auth.signIn extended
- `frontend/src/data/mock/remote.ts` — removed artificial `history.slice(0, 10)`
- `frontend/src/hooks/useDevScenario.ts` — no-op when view is remote
- `frontend/src/lib/routes.ts` — `/incident` nav: false; remote routes added
- `frontend/tests/auth.test.ts` — updated for new signIn signature
- `frontend/tests/check-static.test.ts` — updated for shared `/login`
- `frontend/tests/routes.test.ts` — updated for `/incident` nav: false and remote routes
- `frontend/tests/shell.test.tsx` — updated for nav changes

#### Decisions Not Explicitly Covered by Spec
1. `/login` treated as a shared route in both `build.mjs` and `check-static.mjs` (it was previously LOCAL_EXCLUSIVE but both views need it).
2. `noValidate` added to login form to let React/MockAuth handle validation instead of native HTML5 validation blocking JSDOM form submissions.
3. `MapIterator` spread avoided in `counts.ts`; used `map.forEach()` to avoid `--downlevelIteration` requirement.
4. Machine detail page uses client-side pagination (10 per page) with Previous/Next buttons.

### Task 14 Plan: Remote Fleet View

#### 1. Architecture & Design Decisions
- **Routes & Static Check**:
  - In `src/lib/routes.ts`, configure `REMOTE_ROUTES` with:
    - `/` ("Machines", `nav: true`)
    - `/counts` ("Incident counts", `nav: true`)
    - `/machine` ("Machine", `nav: false`)
    - `/login` ("Login", `nav: false`)
  - Update `LOCAL_ROUTES`: change `/incident` to `nav: false` (detail page requiring query parameter ID).
  - Update `scripts/check-static.mjs` and its tests:
    - Treat `/` and `/login` as shared routes permitted in both `out/local` and `out/remote`.
    - Local-only routes remain: `['incidents', 'incident', 'alerts', 'settings', 'demo']`.
    - Remote-only routes remain: `['machine', 'counts']`.
- **Makefile Target**:
  - Add `frontend-dev-remote` running dev server with `NEXT_PUBLIC_MENDRO_VIEW=remote NEXT_PUBLIC_DATA_SOURCE=mock npm run dev -- -p 3001`.
- **Auth Abstraction Extension (Approved Change)**:
  - Modify `Auth.signIn` in `src/auth/types.ts` to accept `opts: { identifier?: string; password: string }`.
  - Update `MockAuth`:
    - Accept `{ identifier?: string; password: string }`.
    - If `identifier` is provided, require it to contain `@` and `.` (otherwise fail).
    - Password validation remains: non-empty and `!== 'wrong'` (otherwise fail).
    - Failure tracking and 5-attempt 30-second lockout preserved.
  - Update `LiveAuth`, `AuthProvider`, and existing auth and login tests for backward and forward compatibility.
- **Fleet Domain Logic (`src/lib/fleet.ts`)**:
  - `STALE_AFTER_MINUTES = 15` (snapshots sent when connection allows; silence > 15m is stale).
  - `machineState(machine, now)`: returns `{ state: 'healthy' | 'incident' | 'attention' | 'unreachable', stale: boolean, silentFor: number }`.
    - Machine is `unreachable` if `machine.health === 'unreachable'` or `(now - machine.last_seen) > STALE_AFTER_MINUTES * 60`.
    - Otherwise preserves `machine.health`.
  - `sortMachines(machines, now)`: sort priority `attention` -> `incident` -> `unreachable` -> `healthy`. Alphabetical by machine name within groups, stable.
  - `fleetSummary(machines, now)`: counts by state and plain summary sentence (e.g. "3 machines. 1 healthy, 1 fixing a problem, 1 not heard from."). Singular "1 machine." Omit zero groups.
- **Remote Plain-Language Text (`src/lib/remoteText.ts`)**:
  - Status pills mapping: `healthy` -> ("Healthy", approve), `incident` -> ("Fixing a problem", in-progress), `attention` -> ("Needs attention", block), `unreachable` -> ("Not heard from", not-run).
  - Silence text: "Not heard from for [duration]. The machine may be offline or switched off." using `formatDuration`.
  - Last-known line for unreachable machines: "Last known: no open problems." or "Last known: [N] problem(s) being fixed."
  - Open problems line for reachable machines: "No open problems" or "[N] problem(s) being fixed".
  - Outcome pills: `fixed` ("Fixed", approve), `rolled_back` ("Undone", rolled-back), `blocked` ("Stopped", block), `deferred` ("Held", defer), `cleared` ("Cleared", not-run).
  - Safety-checks column words: `APPROVE` ("Approved"), `BLOCK` ("Stopped"), `DEFER` ("Held"), `null` ("None").
  - Privacy notice: "This view shows summaries only. Detailed readings and safety checks stay on each machine."
- **Counts Analytics & Download (`src/lib/counts.ts`, `src/lib/download.ts`)**:
  - `totalsByWeek(data)`: sums counts across faults per week, sorted oldest to newest.
  - `totalsByFault(data)`: sums counts across all weeks per fault, sorted descending, stable.
  - `windowTotal(data, weeks)`: total incident count in the last N weeks.
  - `mostCommon(data, weeks)`: `{ fault_type, count }` with highest occurrences in window, or null if none.
  - `toCsv(data)`: CSV output formatted with header `"Week,Fault,Count\n"`, sorted week asc, then fault asc.
  - `downloadText(name, text)`: creates a temporary Blob, object URL, and anchor click.
- **Remote Pages & Components**:
  - `/` Fleet page (`src/app/page.tsx`):
    - Conditional rendering based on `getViewMode() === 'remote'`.
    - Header "Machines" with fleet summary sentence.
    - Mock badge: "Showing demonstration fleet." (mock mode only).
    - Grid of `MachineCard` components sorted by `sortMachines`.
    - Calm loading skeleton and error state with Retry.
  - `/machine/?id=` Machine Detail page (`src/app/machine/page.tsx`):
    - Reads query param `id`.
    - Loading skeleton and calm "Machine not found" Card if missing or non-existent.
    - Calm warning banner when unreachable (silence text + last-known line).
    - Status card: name, state pill, last seen (relative time with exact on hover), open problems count.
    - Recent incidents table: Time, Problem, Fix taken, Outcome, Safety checks.
    - Client-side pagination (10 per page) with Previous and Next buttons.
    - Empty state: "No recent incidents recorded for this machine."
    - Privacy footer.
  - `/counts/` Incident Counts page (`src/app/counts/page.tsx`):
    - Header "Incident counts" with muted sentence "Aggregated counts from the fleet. Used to spot repeated problems."
    - Summary cards: Total incidents (last 12 weeks), Most common problem (plain name and count), Active weeks.
    - Recharts BarChart: stacked/grouped bars by week, using design system tokens (`--border`, `--blue-300`, `--blue-500`, black text), `aria-label` describing contents.
    - Accessible Table: Week, Fault, Incidents, sorted week desc. Mobile-responsive card layout on small screens.
    - Ghost button "Export CSV" invoking `downloadText`.
    - Quiet note: "Counts are updated when machines check in."
    - Privacy footer.
  - `/login/` Remote Login (`src/app/login/page.tsx`):
    - In remote view, displays Email and Password inputs.
    - Heading "Remote sign in", muted sentence "Sign in to view your fleet's status."
    - Mock line: "Demonstration build: any email and password work."
    - Redirects to `/` on success.
  - Privacy footer component (`PrivacyFooter` in `src/components/ui/` or `src/components/shell/`).
- **Dev Scenario Guard (`src/hooks/useDevScenario.ts`)**:
  - No-op when `process.env.NEXT_PUBLIC_MENDRO_VIEW === 'remote'`.
- **Privacy Enforcement (`tests/privacy.test.tsx`)**:
  - Verifies remote pages do not leak CPU/RAM/disk percentages, anomaly scores, check codes (C1..C6), evidence dicts, raw paths, audit logs, or command buttons.

#### 2. TDD Steps & Test Coverage Plan
- 1. Update `routes.ts`, `routes.test.ts`, `check-static.mjs`, `check-static.test.ts`.
- 2. Makefile: add `frontend-dev-remote`.
- 3. Auth extension: update `types.ts`, `MockAuth.ts`, `LiveAuth.ts`, `index.tsx`, `auth.test.ts`, `login-page.test.tsx`.
- 4. Fleet logic: write `tests/fleet.test.ts`, implement `src/lib/fleet.ts`.
- 5. Remote text: write `tests/remote-text.test.ts`, implement `src/lib/remoteText.ts`.
- 6. Counts logic: write `tests/counts.test.ts`, implement `src/lib/counts.ts` & `src/lib/download.ts`.
- 7. Dev scenario remote guard: write `tests/dev-scenario-remote.test.ts`, update `useDevScenario.ts`.
- 8. UI pages & components: write `fleet-page.test.tsx`, `machine-page.test.tsx`, `counts-page.test.tsx`, `remote-login.test.tsx`, `privacy.test.tsx`, implement pages.
- 9. Shell & navigation tests: update `shell.test.tsx`.
- 10. Verification: `make frontend-check`, `make frontend-build`, `make check`.

### Task 13 Completion Summary: Demo Control and Login

#### 1. Architecture & Design Decisions
- **Route Navigation Metadata**:
  - Extended `RouteItem` in `src/lib/routes.ts` with `nav: boolean`.
  - Configured `/login` as `nav: false` in the local view; all other local and remote routes have `nav: true`.
  - `Navigation.tsx` renders only routes with `nav: true` (and conditionally displays `/demo` only when `settings.demo_mode === true`).
  - `AppShell.tsx` renders a bare layout on `/login/` (no sidebar, no mobile top bar, preserving skip link and theme wrapper).
- **Authentication Abstraction (`src/auth/`)**:
  - Pure `Auth` interface: `isSignedIn(): boolean`, `signIn(password: string): Promise<{ ok: true } | { ok: false; reason: 'wrong' | 'locked'; retryInSeconds?: number }>`, `signOut(): void`.
  - `MockAuth`: allows any non-empty password to sign in; password of exactly `"wrong"` fails; after 5 consecutive failures locks out for 30 seconds using injected `Clock`. Session flag stored in `sessionStorage` under `mendro.signedIn` with fallback to in-memory boolean if storage throws.
  - `LiveAuth`: stub throwing `DataError('not_implemented')`.
  - `createAuth()` factory reading `NEXT_PUBLIC_DATA_SOURCE`.
  - `AuthProvider` and `useAuth()` hook for React context.
- **Opt-in Login Gate (`NEXT_PUBLIC_REQUIRE_LOGIN`)**:
  - `NEXT_PUBLIC_REQUIRE_LOGIN=true` gates all local pages except `/login/`, redirecting unauthenticated users to `/login/` and authenticated visits on `/login/` back to `/`.
  - Renders a neutral skeleton while the signed-in flag is read, preventing protected content flashes.
  - When the gate is active and user is signed in, displays a "Sign out" ghost button in the desktop sidebar footer and mobile menu.
- **Login Route (`/login/`)**:
  - Centered Card (max-width 400px) with wordmark "Mendro", heading "Sign in", and muted explanation.
  - Password Input with visible label and show/hide ghost button (`aria-pressed`, `aria-label`).
  - Full-width primary "Sign in" Button with Enter-key submission and disabled state while submitting or locked.
  - Calm error message on wrong password ("That password did not work.", `aria-live="polite"`, `aria-invalid`).
  - Lock-out announcement with live countdown formatted via `formatCountdown`.
  - Mock mode helper: "Demonstration build: any password works." (rendered only when `isMock === true`, absent in live mode).
  - Successful sign-in navigates to `/` with `router.replace('/')`.
- **Demo Guard & Control Route (`/demo/`)**:
  - `DemoGuard`: reads `useSettings()`; renders a neutral skeleton while loading; displays a calm Card "Demonstration mode is off" with sentence "Turn it on in Settings to run pretend incidents." and a link button to `/settings/` when `demo_mode === false`.
  - Header: "Demo" with data-source-aware muted sentence:
    - Mock: "For presentations. Starts pretend incidents so you can show how Mendro responds. Nothing here changes this computer."
    - Live: "For presentations. Starts test faults on the demonstration computer."
  - Scenario cards: 7 cards defined in `src/lib/scenarios.ts` (S1-S7) with titles, sentences, expected outcomes, durations, and accessible Start buttons calling `injectScenario(id)`. S2 marked with "Centrepiece" outlined pill. Explanatory note explains that starting a second scenario fast-forwards the first immediately.
  - `NowPlaying` bar: appears when `overview.open_incident_id` is present (and remains for 20s after closing), showing running scenario title, plain stage sentence (reusing `INCIDENT_STAGE_TEXT`), and link button "Watch it live" (`/incident/?id=...` or `/incidents/`).
  - Offline control: Switch "Pretend the internet is off" reflecting `overview.connectivity === 'offline'` calling `source.setOffline()`, with 1s in-flight debounce.
  - Reset control: "Reset demo" secondary button expanding to inline confirmation ("Reset" primary, "Cancel" ghost), handling Escape key and focus management, calling `source.resetDemo()`, with 4s `aria-live` announcement.
  - Presenter run: Collapsible Disclosure ("Suggested 8-minute run") with ordered 8-step checklist matching `docs/ENGINEERING.md` section 10, local checkbox state, direct action buttons, and "Reset checklist" ghost button.
  - Removed deprecated `DevControls` from `/alerts/` and deleted the component.
- **Notes for Future Phases and Backend API**:
  - (a) The remote view needs its own sign-in design (relay-issued session), left for Task 14 and not invented here;
  - (b) The real agent needs login, demo inject, demo offline and demo reset endpoints, and the live demo endpoints must be disabled unless demo mode is on;
  - (c) The live `LiveAuth` is a stub.

#### 2. Files Created & Modified
- `frontend/src/lib/routes.ts`: Extended `RouteItem` with `nav: boolean`, marked `/login` as `nav: false`.
- `frontend/src/auth/types.ts`: `Auth` interface.
- `frontend/src/auth/MockAuth.ts`: `MockAuth` implementation with lock-out and sessionStorage fallback.
- `frontend/src/auth/LiveAuth.ts`: `LiveAuth` stub throwing `DataError('not_implemented')`.
- `frontend/src/auth/index.tsx`: Context, `AuthProvider`, hook `useAuth`, and `createAuth` factory.
- `frontend/src/lib/scenarios.ts`: Metadata for scenarios S1-S7 and presenter checklist.
- `frontend/src/data/provider.tsx`: Added `isMock` to `DataContext` and exported `useIsMock()`.
- `frontend/src/components/shell/AppShell.tsx`: Bare layout for `/login/`, sign out button in sidebar and mobile menu.
- `frontend/src/components/shell/Navigation.tsx`: Filter by `route.nav`.
- `frontend/src/components/shell/ClientProviders.tsx`: Wrapped with `AuthProvider` and `LoginGate`.
- `frontend/src/app/login/page.tsx`: Full `/login/` implementation.
- `frontend/src/app/demo/page.tsx`: Full `/demo/` implementation with guard, scenario cards, NowPlaying bar, offline toggle, reset flow, and presenter checklist.
- `frontend/src/app/alerts/page.tsx`: Removed `DevControls`.
- `frontend/src/components/dev/DevControls.tsx`: Deleted.
- `frontend/tests/routes.test.ts`: Updated tests for `nav` property.
- `frontend/tests/shell.test.tsx`: Updated tests for navigation links.
- `frontend/tests/alerts-page.test.tsx`: Removed old `DevControls` tests and verified `DevControls` is gone.
- `frontend/tests/auth.test.ts`: 8 unit tests for MockAuth, LiveAuth, and createAuth.
- `frontend/tests/login-page.test.tsx`: 6 integration tests for `/login/` page.
- `frontend/tests/login-gate.test.tsx`: 3 integration tests for opt-in login gate.
- `frontend/tests/demo-page.test.tsx`: 10 integration tests for `/demo/` page, guard, scenarios, offline, reset, and checklist.

#### 3. Verification & Gate Results
- `make frontend-check`: PASSED
  - ESLint: 0 warnings, 0 errors
  - `tsc --noEmit`: 0 errors
  - Vitest: 46 test files, 381 passed (100%)
  - `check-static.mjs`: PASSED
  - `check-design.mjs`: PASSED
- `make frontend-build`: PASSED
  - `build:local`: static export assembled cleanly (`/login` 6.45 kB, `/demo` 13.6 kB)
  - `build:remote`: static export assembled cleanly
- `make check`: PASSED
  - Ruff check & format: PASSED (29 files)
  - Mypy (strict + general): PASSED (7 strict, 29 total files)
  - Import linter: 3 contracts kept, 0 broken
  - Pytest: 19 passed, 93% coverage

### Task 13 Plan: Demo Control and Login

#### 1. Architecture & Design Decisions
- **Route Navigation Metadata**:
  - Extend `RouteItem` in `src/lib/routes.ts` with `nav: boolean`.
  - Mark `/login` as `nav: false` in local view; all other local routes have `nav: true`. Remote routes have `nav: true`.
  - `Navigation.tsx` renders only routes with `nav: true` (and filters `/demo` when `demo_mode` is false).
  - `AppShell.tsx` detects `/login/` route and renders a bare layout (no sidebar, no mobile top bar, preserving skip link and theme wrapper).
- **Authentication Abstraction (`src/auth/`)**:
  - Pure `Auth` interface: `isSignedIn(): boolean`, `signIn(password: string): Promise<{ ok: true } | { ok: false; reason: 'wrong' | 'locked'; retryInSeconds?: number }>`, `signOut(): void`.
  - `MockAuth`: accepts any non-empty password except `"wrong"`. After 5 consecutive failures, returns `{ ok: false, reason: 'locked', retryInSeconds: 30 }` driven by injected `Clock`. Tracks session flag in `sessionStorage` under `mendro.signedIn` with `try / catch` fallback to in-memory boolean.
  - `LiveAuth`: stub throwing `DataError('not_implemented')`.
  - `createAuth()` factory reading `NEXT_PUBLIC_DATA_SOURCE`.
  - `AuthProvider` and `useAuth()` hook for React context.
- **Opt-in Login Gate (`NEXT_PUBLIC_REQUIRE_LOGIN`)**:
  - When enabled (`NEXT_PUBLIC_REQUIRE_LOGIN === 'true'`), redirects unauthenticated local pages to `/login/`, and authenticated visits to `/login/` back to `/`.
  - Renders a neutral skeleton while reading authentication state on mount to prevent protected content flashes.
  - When gate is active and user is signed in, displays a "Sign out" ghost button in the sidebar footer and mobile menu.
- **Sign-in Route (`/login/`)**:
  - Centered Card (max-width 400px) with wordmark "Mendro", heading "Sign in", and muted explanation.
  - Password Input with visible label and show/hide toggle button (`aria-pressed`, `aria-label`).
  - Full-width primary "Sign in" Button, Enter-key submission, disabled state while submitting.
  - Calm error message on wrong password ("That password did not work.", `aria-live="polite"`, `aria-invalid`).
  - Lock-out announcement with live countdown formatted by `formatCountdown`.
  - Mock mode helper: "Demonstration build: any password works." (rendered only when `isMock === true`, absent in live).
  - Successful sign-in replaces URL to `/`.
- **Demo Guard & Scenario Control (`/demo/`)**:
  - `DemoGuard`: reads `useSettings()`; shows skeleton during load; when `demo_mode === false`, renders a calm Card "Demonstration mode is off" with button linking to `/settings/` and prevents scenario execution.
  - Demo page header with data-source aware subtext: "For presentations. Starts pretend incidents so you can show how Mendro responds. Nothing here changes this computer." (mock) vs "For presentations. Starts test faults on the demonstration computer." (live). Flag `isMock` exposed on `DataProvider` context.
  - Scenario cards: 7 cards defined in `src/lib/scenarios.ts` (S1-S7) with titles, plain explanations, outcome labels, approximate durations, and "Start" buttons with accessible labels. S2 highlighted with "Centrepiece" pill.
  - `NowPlaying` bar: appears when `overview.open_incident_id` is set (and for 20s after closing), showing running scenario title, plain stage sentence (from `bannerText.ts`), and link button "Watch it live" (`/incident/?id=...` or `/incidents/`). `role="status"`, `aria-live="polite"` announcing on stage change.
  - Offline control: Switch reflecting `overview.connectivity === 'offline'` calling `source.setOffline()`, with 1s in-flight debounce.
  - Reset control: "Reset demo" button expanding to inline confirmation ("Reset" primary, "Cancel" ghost), handling Escape key and focus management, calling `source.resetDemo()`, with 4s `aria-live` announcement.
  - Presenter run: Collapsible Disclosure ("Suggested 8-minute run") with ordered 8-step checklist matching `docs/ENGINEERING.md` section 10, local checkbox state, direct action buttons, and "Reset checklist" ghost button.
  - Remove deprecated `DevControls` from `/alerts/` and delete component.

#### 2. Files to Create and Modify
- `frontend/src/lib/routes.ts`: Add `nav: boolean` to `RouteItem`.
- `frontend/src/auth/types.ts`: `Auth` interface.
- `frontend/src/auth/MockAuth.ts`: `MockAuth` implementation with lock-out and sessionStorage fallback.
- `frontend/src/auth/LiveAuth.ts`: `LiveAuth` stub throwing `DataError('not_implemented')`.
- `frontend/src/auth/index.ts`: Context, provider `AuthProvider`, hook `useAuth`, and `createAuth` factory.
- `frontend/src/lib/scenarios.ts`: Metadata for scenarios S1-S7 and presenter checklist.
- `frontend/src/data/provider.tsx`: Add `isMock` to `DataContext` and export `useIsMock()`.
- `frontend/src/components/shell/AppShell.tsx`: Bare layout for `/login/`, sign out button in sidebar/top-bar.
- `frontend/src/components/shell/Navigation.tsx`: Filter by `route.nav`.
- `frontend/src/components/shell/ClientProviders.tsx`: Wrap with `AuthProvider` and login gate.
- `frontend/src/app/login/page.tsx`: Full `/login/` implementation.
- `frontend/src/app/demo/page.tsx`: Full `/demo/` implementation with guard, scenario cards, NowPlaying bar, offline toggle, reset flow, and presenter checklist.
- `frontend/src/app/alerts/page.tsx`: Remove `DevControls`.
- `frontend/src/components/dev/DevControls.tsx`: Delete.
- `frontend/tests/routes.test.ts`: Update for `nav` property.
- `frontend/tests/auth.test.ts`: MockAuth unit tests.
- `frontend/tests/login-page.test.tsx`: Login page integration tests.
- `frontend/tests/demo-page.test.tsx`: Demo page, guard, NowPlaying, offline, reset, and checklist integration tests.
- `frontend/tests/alerts-page.test.tsx`: Remove DevControls tests.

#### 3. Verification Steps
- Run tests first, demonstrating failures before implementation.
- Execute full test suite (`npm run test`).
- Execute linting and typecheck (`npm run lint`, `tsc --noEmit`).
- Verify design constraints (`check-design.mjs`) and static boundaries (`check-static.mjs`).
- Pass `make frontend-check`, `make frontend-build`, and `make check`.
- Commit with clear message and create local tag `fe-task-13-done`.

### Task 12 Completion Summary: Settings and Policy

#### 1. Architecture & Design Decisions
- **Route `/settings/` in Local View Only**: Implemented with Next.js client component using `useSettings()`. Page header "Settings" with muted sentence "How Mendro decides when to act, and what it is allowed to do." Card sections with individual headers and muted subtext. Skeletons for loading; calm error card with Retry.
- **Section "When Mendro acts"**:
  - Fieldset with legend and four number fields: Disk use limit (%), Memory use limit (%), Processor use limit (%), Disk growth limit (% / min).
  - Pure validation in `src/lib/settingsValidation.ts` (`validateThresholds`): percent whole numbers 50-99; growth 0.5-20 with at most 1 decimal.
  - Linked `aria-describedby` hint and error messages, `aria-invalid` on field errors. Caution note: "Changing these changes when Mendro notices a problem and acts."
  - Save changes (primary, disabled until changed and valid) and Discard (ghost, disabled until changed). Disabled state during save; 4-second `aria-live="polite"` "Saved" message; "You have unsaved changes" prompt; calm error message on save failure.
- **Section "Alerts"**:
  - Switch for email and WhatsApp (enabled toggle).
  - Masked recipients in monospace (e.g. `o***r@example.com`, `+1555****567`).
  - "Change" ghost button reveals Input with validation (`validateRecipient`) and Cancel button. Unchanged saves send masked value back; MockSource treats matching masked value as unchanged and preserves real stored recipient.
  - Save changes / Discard behavior matches thresholds section.
- **Section "Demonstration mode"**:
  - Switch with description: "Shows the Demo page in the menu and plays a short sound when an incident opens. For presentations."
  - "Test sound" ghost button triggering single tone. Immediate persist through `updateSettings({ demo_mode })` with 4-second "Saved" banner.
- **Demo tones (`src/hooks/useDemoTones.ts`)**:
  - Mounted once in application layout (`ClientProviders.tsx`). When `demo_mode` is true: single 880 Hz tone (200ms, gain 0.05) on incident open (`overview.open_incident_id` transitions from null to id); double tone (two 150ms tones, 100ms gap) when incident status becomes `'planning'`. Never repeat for the same incident.
  - Web Audio only (zero audio files), lazy AudioContext creation/resumption on user gesture. Injected `AudioPlayer` interface for deterministic testing.
- **Sidebar Integration**:
  - Hide `/demo` item unless `settings.demo_mode` is true. Nav hides Demo while settings are loading. Preserves active highlight and keyboard navigation.
- **Section "What Mendro is allowed to do" & "Protected files and services" (Read-only)**:
  - Fixed rule notice with Lucide `Lock` icon, rule list version in monospace ("Rule list version 1").
  - Five action cards using `Disclosure`: operation name heading, plain explanation, risk pill ("Low risk" / "Medium risk", outlined, no color). Disclosures detail "Used for", "Allowed only in" (lead-in "Mendro may only touch:" + monospace scope roots), "If it goes wrong" (plain recovery sentences from `src/lib/policyText.ts`).
  - Protected targets list with derived plain labels ("Database data", "Configuration backups", "System folders", "Protected location"). Coverage tests for all operations, recovery steps, and protected targets.
  - Read-only guarantee: UI never sends policy in `updateSettings`; MockSource ignores `policy` in patch, deep-merges thresholds and channels, and throws `DataError('invalid')` on invalid threshold inputs.
- **Cross-page Effect**:
  - Mutating SWR `'settings'` cache on save immediately updates Overview gauge limit markers without reloading.
- **Notes for Backend API**:
  - (a) `updateSettings` must treat an echoed masked recipient as unchanged or accept partial channel updates so client does not overwrite secrets/PII.
  - (b) The backend must decide whether the same thresholds feed the verifier's problem-is-real check and whether editing them from the UI is allowed in the real product (or restricted to policy files / admin roles).
  - (c) Settings has no demo-tone preference separate from `demo_mode`.

#### 2. Files Created & Modified
- `frontend/src/data/source.ts`: Added `'invalid'` to `DataErrorKind`.
- `frontend/src/lib/settingsValidation.ts`: Pure functions `validateThresholds`, `validateRecipient`, `maskRecipient`.
- `frontend/src/lib/policyText.ts`: Plain-language text mappings, recovery step wording, and protected target labels.
- `frontend/src/lib/audio.ts`: `AudioPlayer` interface and `WebAudioPlayer` implementation with Web Audio API.
- `frontend/src/components/ui/Switch.tsx`: Accessible toggle switch component adhering to FRONTEND_DESIGN.md.
- `frontend/src/hooks/useDemoTones.ts`: Demo sound trigger hook.
- `frontend/src/hooks/useSettings.ts`: Added conditional fetching support (`enabled` parameter).
- `frontend/src/hooks/index.ts`: Re-exported `useDemoTones`.
- `frontend/src/components/shell/ClientProviders.tsx`: Mounted `DemoTonesListener`.
- `frontend/src/components/shell/Navigation.tsx`: Conditionally display `/demo` based on `demo_mode`.
- `frontend/src/data/mock/MockSource.ts`: Deep-merge thresholds (throwing `DataError('invalid')`), deep-merge channels preserving real recipient when masked string is echoed back, ignore policy patches.
- `frontend/src/app/settings/page.tsx`: Settings page with all 5 sections, loading skeleton, and error handling.
- `frontend/src/app/styleguide/page.tsx`: Added `Switch` component showcase.
- `frontend/tests/switch.test.tsx`: 6 unit tests for Switch component (touch target, states, keyboard).
- `frontend/tests/settings-validation.test.ts`: 9 unit tests for threshold and recipient validation and masking.
- `frontend/tests/policy-text.test.ts`: 7 unit tests and coverage tests for policy and target plain-text mappings.
- `frontend/tests/mock-source-settings.test.ts`: 5 integration tests for MockSource updateSettings behavior.
- `frontend/tests/demo-tones.test.ts`: 3 integration tests for demo tones hook.
- `frontend/tests/shell.test.tsx`: Updated tests for sidebar demo link visibility.
- `frontend/tests/settings-page.test.tsx`: 12 comprehensive integration tests for Settings page.

#### 3. Verification & Gate Results
- `make frontend-check`: PASSED
  - ESLint: 0 warnings, 0 errors
  - `tsc --noEmit`: 0 errors
  - Vitest: 44 test files, 362 passed (100%)
  - `check-static.mjs`: PASSED (no view leaks, no external requests, no forbidden source patterns)
  - `check-design.mjs`: PASSED (strict token and typography constraints)
- `make frontend-build`: PASSED
  - `build:local`: static export assembled cleanly (`/settings` 6.09 kB)
  - `build:remote`: static export assembled cleanly
- `make check`: PASSED
  - Ruff check & format: PASSED (29 files)
  - Mypy (strict + general): PASSED (7 strict, 29 total files)
  - Import linter: 3 contracts kept, 0 broken
  - Pytest: 19 passed, 93% coverage

### Task 12 Plan: Settings and Policy

#### 1. Architecture & Design Decisions
- **Route `/settings/` in Local View Only**: Implemented with Next.js client component using `useSettings()`. Page header "Settings" with muted sentence "How Mendro decides when to act, and what it is allowed to do." Card sections with individual headers and muted subtext. Skeletons for loading; calm error card with Retry.
- **Section "When Mendro acts"**:
  - Fieldset with legend and four number fields: Disk use limit (%), Memory use limit (%), Processor use limit (%), Disk growth limit (% / min).
  - Pure validation in `src/lib/settingsValidation.ts` (`validateThresholds`): percent whole numbers 50-99; growth 0.5-20 with at most 1 decimal.
  - Linked `aria-describedby` hint and error messages, `aria-invalid` on field errors. Caution note: "Changing these changes when Mendro notices a problem and acts."
  - Save changes (primary, disabled until changed and valid) and Discard (ghost, disabled until changed). Disabled state during save; 4-second `aria-live="polite"` "Saved" message; "You have unsaved changes" prompt; calm error message on save failure.
- **Section "Alerts"**:
  - Switch for email and WhatsApp (enabled toggle).
  - Masked recipients in monospace (e.g. `o***r@example.com`, `+1555****4567`).
  - "Change" ghost button reveals Input with validation (`validateRecipient`) and Cancel button. Unchanged saves send masked value back; MockSource treats matching masked value as unchanged and preserves real stored recipient.
  - Save changes / Discard behavior matches thresholds section.
- **Section "Demonstration mode"**:
  - Switch with description: "Shows the Demo page in the menu and plays a short sound when an incident opens. For presentations."
  - "Test sound" ghost button triggering single tone. Immediate persist through `updateSettings({ demo_mode })` with 4-second "Saved" banner.
- **Demo tones (`src/hooks/useDemoTones.ts`)**:
  - Mounted once in application layout. When `demo_mode` is true: single 880 Hz tone (200ms, gain 0.05) on incident open (`overview.open_incident_id` transitions from null to id); double tone (two 150ms tones, 100ms gap) when incident status becomes `'planning'`. Never repeat for the same incident.
  - Web Audio only (zero audio files), lazy AudioContext creation/resumption on user gesture. Injected `AudioPlayer` interface for deterministic testing.
- **Sidebar Integration**:
  - Hide `/demo` item unless `settings.demo_mode` is true. Nav hides Demo while settings are loading. Preserves active highlight and keyboard navigation.
- **Section "What Mendro is allowed to do" & "Protected files and services" (Read-only)**:
  - Fixed rule notice with Lucide `Lock` icon, rule list version in monospace ("Rule list version 1").
  - Five action cards using `Disclosure`: operation name heading, plain explanation, risk pill ("Low risk" / "Medium risk", outlined, no color). Disclosures detail "Used for", "Allowed only in" (lead-in "Mendro may only touch:" + monospace scope roots), "If it goes wrong" (plain recovery sentences from `src/lib/policyText.ts`).
  - Protected targets list with derived plain labels ("Database data", "Configuration backups", "System folders", "Protected location"). Coverage tests for all operations, recovery steps, and protected targets.
  - Read-only guarantee: UI never sends policy in `updateSettings`; MockSource ignores `policy` in patch, deep-merges thresholds and channels, and throws `DataError('invalid')` on invalid threshold inputs.
- **Cross-page Effect**:
  - Mutating SWR `'settings'` cache on save immediately updates Overview gauge limit markers without reloading.

#### 2. Files to Create and Modify
- `frontend/src/data/source.ts`: Add `'invalid'` to `DataErrorKind`.
- `frontend/src/lib/settingsValidation.ts`: Pure functions `validateThresholds`, `validateRecipient`, `maskRecipient`.
- `frontend/src/lib/policyText.ts`: Plain-language text mappings, recovery step wording, and protected target labels.
- `frontend/src/data/mock/MockSource.ts`: Deep-merge thresholds (with validation error throwing `DataError('invalid')`), deep-merge channels with masked recipient preservation, ignore policy patches.
- `frontend/src/components/ui/Switch.tsx`: Accessible toggle switch component adhering to FRONTEND_DESIGN.md.
- `frontend/src/lib/audio.ts`: `AudioPlayer` interface and `WebAudioPlayer` implementation.
- `frontend/src/hooks/useDemoTones.ts`: Demo sound trigger hook.
- `frontend/src/components/shell/Navigation.tsx`: Conditionally display `/demo` based on `demo_mode`.
- `frontend/src/app/settings/page.tsx`: Settings page with all 5 sections, loading skeleton, and error handling.
- `frontend/src/app/styleguide/page.tsx`: Add `Switch` component showcase.
- `frontend/tests/`:
  - `switch.test.tsx`
  - `settings-validation.test.ts`
  - `policy-text.test.ts`
  - `mock-source-settings.test.ts`
  - `demo-tones.test.ts`
  - `settings-page.test.tsx`


### Task 9 Completion Summary: Incident Detail Page

#### 1. Architecture & Design Decisions
- **Route `/incident/` in Local View Only**: Implemented with Next.js client component inside `<Suspense>` reading query parameter `id` (matching `^INC-\d{4,}$`). Uses `useIncident(id)` with automatic background polling. Sets `document.title = "${id} · Mendro"`.
- **Pure Functions for Plain-Language Presentation**:
  - `src/lib/outcomeText.ts`: Pure functions `outcomeHeadline(incident)` and `outcomeSubtext(incident)` adhering strictly to plain-language requirements (no snake_case, no UPPER_CASE tokens, no jargon, calm phrasing).
  - `src/lib/timeline.ts`: Pure function `buildTimeline(incident)` deriving chronological timeline events (`Detected`, `Plan proposed`, `Checked`, `Fix applied`, `Fix result`, `Explained`, `Alert sent`, or `Cleared`) directly from incident models without string scraping.
- **Progressive Disclosure**:
  - Reusable `Disclosure` component in `src/components/ui/Disclosure.tsx` with keyboard control, proper ARIA attributes (`aria-expanded`, `aria-controls`), and 150ms ease-out transitions (`motion-reduce:transition-none`).
  - Added `Disclosure` showcase to the styleguide (`/styleguide`).
  - Monospace technical parameters (paths, reason codes, policy version) tucked behind disclosures in `PlanCard` and `AuditCard`.
- **Card-Based Visual Rhythm**:
  - `OutcomeCard`: Status pill, plain headline, 16px explanation, and muted facts (opened timestamp, duration, ID). Card style dynamically reflects outcome kind using design tokens only (`bg-blue-100` for fixed, solid black with white text for blocked, `border-[1.5px] border-fg` for held, `border border-fg` for undone, dashed border for cleared, pulsing border for in-progress). Role `status` with `aria-live="polite"` announces state changes.
  - `Timeline`: Vertical line with indicator dots, timestamp formatting (`formatRelative` and `formatExact`), and in-progress pulsing dot for active incidents.
  - `PlanCard`: Plain operation name heading, fault description, plain target description, and expandable technical details. Shows muted note when an earlier plan was stopped.
  - `VerifierSlot`: Honest placeholder card indicating safety checks arrive in Task 10.
  - `ResultCard`: Before-and-after table of CPU, RAM, and disk metrics (`formatPercent`), highlighting the key metric for the fault type (Disk for temp/logs, RAM for memory leaks), plain sentences for service recovery and configuration reset, or "No fix was run." / "The fix is being applied."
  - `NotificationsCard`: Rows per notification with Lucide icons (`Mail`, `MessageCircle`), delivery status, and message previews. Empty state: "No alerts were sent for this incident."
  - `AuditCard`: Collapsed Disclosure titled "Audit trail" revealing a monospace table of timestamped audit events.
- **Calm Error & Not-Found Handling**:
  - Invalid/missing ID or non-existent incident displays a calm card: "We could not find that incident." with a link "Back to all incidents" to `/incidents/`.
  - Fetch failure displays a calm card: "Mendro could not load the latest readings." with a "Retry" button.
- **Decisions Not Covered by Spec**:
  - When an incident has no plans (e.g., cleared incidents), the grid gracefully displays a calm card indicating no repair plan was needed, preserving grid alignment.
  - When an incident has multiple plans (e.g. S2 retry), `hasEarlierPlan` renders a calm note in `PlanCard` and `Timeline` displays attempt details.
  - `StatusPill` within `OutcomeCard` is marked with `role="presentation"` to prevent nested `status` landmarks while keeping `OutcomeCard` as the polite live region.

#### 2. Files Created & Modified
- `frontend/src/lib/outcomeText.ts`: Pure functions for plain headlines and subtext.
- `frontend/src/lib/timeline.ts`: Pure function `buildTimeline` for ordered timeline events.
- `frontend/src/components/ui/Disclosure.tsx`: Accessible disclosure component.
- `frontend/src/components/incident/OutcomeCard.tsx`: Outcome hero card with status pill and muted facts.
- `frontend/src/components/incident/Timeline.tsx`: Vertical incident timeline component.
- `frontend/src/components/incident/PlanCard.tsx`: Plan card with operation, description, target, and technical details.
- `frontend/src/components/incident/VerifierSlot.tsx`: Safety checks placeholder card.
- `frontend/src/components/incident/ResultCard.tsx`: Before/after metric comparison table.
- `frontend/src/components/incident/NotificationsCard.tsx`: Delivery status and message preview list.
- `frontend/src/components/incident/AuditCard.tsx`: Collapsible monospace audit trail.
- `frontend/src/app/incident/page.tsx`: Incident detail page with Suspense, breadcrumb, fault heading, responsive layout, loading skeleton, and error handling.
- `frontend/src/app/styleguide/page.tsx`: Added Disclosure component showcase.
- `frontend/tests/outcome-text.test.ts`: Unit tests for outcome text generation (8 tests).
- `frontend/tests/timeline.test.ts`: Unit tests for timeline builder (6 tests).
- `frontend/tests/incident-page.test.tsx`: Integration tests covering breadcrumb, document.title, cards, fault highlighting, disclosures, not-found, S1 live simulation, S2, S4, and S5 (13 tests).

#### 3. Verification & Gate Results
- `make frontend-check`: PASSED
  - ESLint: 0 warnings, 0 errors
  - TypeScript (`tsc --noEmit`): clean, no errors
  - Vitest: 28 test files passed, 260 tests passed
  - Static checks (`check-static.mjs`): PASSED
  - Design checks (`check-design.mjs`): PASSED (no forbidden color literals, shadows, or fonts)
- `make frontend-build`: PASSED
  - `build:local`: 11 static pages generated (`out/local`)
  - `build:remote`: 7 static pages generated (`out/remote`)
- `make check`: PASSED
  - Ruff check & format: clean (29 files)
  - Mypy strict & full: clean (7 strict, 29 total files)
  - Import-linter contracts: 3 kept, 0 broken
  - Pytest: 19 passed, 93% coverage

### Task 8 Completion Summary: Incidents List, Filters, and Search

#### 1. Architecture & Design Decisions
- **Client-Side Filtering on `/incidents/`**: The route `/incidents/` fetches all incidents via `useIncidents()` and performs filtering client-side. The user-facing outcome categories (`fixed`, `held`, `undone`, `cleared`, `in_progress`, `blocked`) span multiple backend statuses (e.g. `in_progress` covers `open`, `planning`, `verifying`, `executing`; `fixed` covers single-attempt and retried resolutions). Client-side filtering ensures instant sub-millisecond filtering, reactive category tab counts, debounced search, and zero server round-trip latency.
- **Outcome Mapping**: Extracted pure function `outcomeFor(incident)` into `src/lib/outcome.ts` returning `{ kind, label, pill, note }`. Mapped `actionLabel(incident)` returning the plain operation name of the last plan or `"None"`. Both functions reused across `/incidents/` and `RecentIncidents.tsx`.
- **URL Synchronization**: Implemented `parseFilters` and `serializeFilters` with query params `status`, `fault`, `q`, and `page`. Page resets to 1 on any filter change. Search debounced by 250ms with visible clear button. Invalid query parameters gracefully fall back to defaults.
- **Accessible Responsive Layout**: Desktop view renders semantic `Table` with link rows and hover fill; below 640px viewport switches to stacked cards with identical information. `aria-live="polite"` region announces results summary ("Showing X of Y incidents"). Outcome filter bar supports full keyboard navigation (ArrowLeft/ArrowRight/Home/End).

#### 2. Files Created & Modified
- `frontend/src/lib/outcome.ts`: Shared outcome mapping logic (`outcomeFor`, `actionLabel`).
- `frontend/src/lib/incidentFilters.ts`: URL filter parser, serializer, and types.
- `frontend/src/components/ui/Select.tsx`: Accessible styled native select element per FRONTEND_DESIGN.md.
- `frontend/src/app/incidents/page.tsx`: Full `/incidents/` route with filter bar, responsive results, pagination, and suspense wrapper.
- `frontend/src/components/overview/RecentIncidents.tsx`: Updated to use shared `outcomeFor` and `actionLabel`.
- `frontend/src/app/styleguide/page.tsx`: Added `Select` component showcase.
- `frontend/tests/outcome.test.ts`: 9 unit tests for all outcome and action mappings.
- `frontend/tests/incident-filters.test.ts`: 6 tests for URL parsing, serialization, and round-tripping.
- `frontend/tests/incidents-page.test.tsx`: 10 integration tests with MockSource, ManualDriver, and FakeClock.
- `frontend/tests/overview-page.test.tsx`: Scoped stepper assertion to the stepper component container.

#### 3. Verification & Gate Results
- `make frontend-check`: PASSED
  - ESLint: 0 warnings, 0 errors
  - `tsc --noEmit`: 0 errors
  - Vitest: 25 test files, 233 passed (100%)
  - `check-static.mjs`: PASSED (no view leaks, no forbidden imports)
  - `check-design.mjs`: PASSED (strict token and typography constraints)
- `make frontend-build`: PASSED
  - `build:local`: static export assembled cleanly (`/incidents` 6.69 kB, 121 kB First Load JS)
  - `build:remote`: static export assembled cleanly
- `make check`: PASSED
  - Ruff check & format: PASSED
  - Mypy (strict + general): PASSED
  - Import linter: 3 contracts kept, 0 broken
  - Pytest: 19 passed, 93% coverage

### Task 8 Plan: Incidents List, Filters, and Search

#### 1. Architectural Decisions
- **Client-Side Filtering on `/incidents/`**: The route `/incidents/` fetches all incidents via `useIncidents()` without parameters and performs filtering on the client. Reason: The user-facing outcome categories (`fixed`, `held`, `undone`, `cleared`, `in_progress`, `blocked`) span multiple backend statuses (e.g. `in_progress` covers `open`, `planning`, `verifying`, `executing`; `fixed` covers single-attempt and retried resolutions). Client-side filtering ensures instant sub-millisecond filtering, reactive category tab counts, debounced search, and zero server round-trip latency.

#### 2. Components & Logic to Implement
1. `src/lib/outcome.ts`:
   - Pure function `outcomeFor(incident: Incident): OutcomeInfo`: maps incident status and attempt history to `{ kind, label, pill, note }`.
   - Pure function `actionLabel(incident: Incident): string`: extracts operation name of last plan via `OPERATION_NAMES` or returns `'None'`.
   - Update `RecentIncidents.tsx` to reuse both.
2. `src/lib/incidentFilters.ts`:
   - Types: `IncidentFilters`, `StatusFilter` (`all|fixed|held|undone|cleared|in_progress`), `FaultFilter`.
   - Pure functions `parseFilters(searchParams)` and `serializeFilters(filters)` supporting URL round-tripping and graceful default fallback on invalid query params.
3. `src/components/ui/Select.tsx`:
   - Styled native select (40px high, 10px radius, 1px border, focus ring per FRONTEND_DESIGN.md).
   - Export and showcase in `/styleguide` page.
4. `src/app/incidents/page.tsx`:
   - Page header: "Incidents" with description "Everything Mendro has noticed and what it did about it."
   - Filter bar:
     - Outcome segmented control / tabs with live counts (`All (30)`, `Fixed (24)`, `Held (2)`, `Undone (2)`, `Cleared (2)`, `In progress (0)`).
     - Fault-type `Select` dropdown.
     - Search `Input` with visible label, clear button, debounced by 250ms, matching id, fault name, and plan target.
     - "Clear filters" ghost button visible only when filters are active.
   - Paging: 15 per page, previous/next controls, "Page X of Y", focus management on page change, and `aria-live="polite"` results summary ("Showing X of Y incidents").
   - Responsive presentation: desktop table with focusable link rows and hover fill; mobile card layout below 640px.
   - Live updates: "New" badge for incidents opened within the last 30 seconds.
   - States: loading skeletons, calm error card, empty state, and no-match state.
   - Wrapped in `<Suspense>` for client search param hydration.

#### 3. Tests (TDD - Written First)
1. `tests/outcome.test.ts`:
   - Unit tests verifying every mapping of `outcomeFor(incident)` and `actionLabel(incident)`.
2. `tests/incident-filters.test.ts`:
   - URL parameter parsing, serialization, default handling, invalid input resilience, and round-trip consistency.
3. `tests/incidents-page.test.tsx`:
   - Integration tests with `MockSource` and `ManualDriver`:
     - Initial outcome group counts match Task 4 distribution (fixed 24, held 2, undone 2, cleared 2, in progress 0).
     - Filtering by status, fault type, and combination.
     - Search matching id, fault name, and target path.
     - Paging controls, boundaries, page reset on filter changes, and aria-live summary text.
     - Empty and no-match states with "Clear filters" button.
     - Keyboard navigation of the outcome control.
     - Mobile card layout rendering at narrow viewport.
     - "New" label appearance on S1 injection and disappearance after 30 seconds of driver time.


### Task 7 Plan: Overview, Part 2 (ScoreChart, IncidentStepper, RecentIncidents)

#### 1. Dependencies
- Pinned `recharts@2.15.4` in `frontend/package.json`: Composable SVG charting library for anomaly timeline charts and reference thresholds (peer dependencies verified compatible with `react@^18.3.1` and `next@^14.2.20`).

#### 2. Components & Logic to Implement
1. `src/lib/stepper.ts`:
   - Pure function `stepState(incident: Incident): StepState[]`
   - Maps incident status to 5 steps: Detected, Planned, Checked, Fixed, Explained.
   - States: `done`, `current`, `not-started`, `held` (deferred with clock icon), `undone` (rolled_back with undo icon).
   - Handles blocked-then-retried with "Second attempt" label on Planned.
   - Handles cleared (stepper not shown).
2. `src/components/overview/IncidentStepper.tsx`:
   - Ordered list with `aria-current="step"`.
   - Completed steps filled black with white check; current step light blue with in-progress pulse (off under `prefers-reduced-motion`).
   - Visible labels, held / undone icons and captions per FRONTEND_DESIGN.md section 5.
   - Shown inside or directly under StatusBanner when open incident exists or newest closed <60s ago.
3. `src/components/overview/ScoreChart.tsx`:
   - Line chart using Recharts fed by `overview.series` and `overview.thresholds`.
   - Score line: solid 2px `var(--fg)`, no dots, no animation (`isAnimationActive={false}`).
   - Thresholds: two ReferenceLines with stroke `var(--fg)`, lower dashed "4 4" ("Mendro starts watching"), upper dashed "8 3" ("Mendro acts"), direct chart labels, no legend.
   - Incident period: ReferenceArea filled with `var(--blue-300)` at low opacity for visible incidents.
   - Axes: X axis HH:mm 24h, Y axis 0 to 1 with `var(--border)` gridlines, `var(--fg-muted)` 12px text.
   - Tooltip: Card style per FRONTEND_DESIGN.md with exact time, score, and plain word ("Normal", "Unusual", "Acting").
   - Aria-label summarizing latest score and state.
   - "View as table" toggle (ghost Button) swapping chart for Table of last 20 readings (time, score, state word), remembered while navigating.
   - Responsive height: 280px desktop, 220px mobile.
4. `src/components/overview/RecentIncidents.tsx`:
   - 5 newest incidents from `useIncidents` in a Table: time (relative, exact on hover), plain fault name, action taken ("None" for cleared), StatusPill outcome (with "Second attempt" for blocked then resolved), row link to `/incident/?id=ID`.
   - "View all incidents" link to `/incidents/`.
   - Empty state: "No incidents yet. When Mendro fixes something, it will appear here."
5. `src/app/page.tsx`:
   - Wire Stepper under/in banner, ScoreChart, RecentIncidents.
   - Page order: banner (with stepper), gauges, chart, recent incidents, status strip.
   - Remove Task 6 placeholder line.
   - Loading skeletons for chart and table; existing calm error card.

#### 3. Tests (TDD - Written First)
1. `tests/stepper.test.ts`:
   - `stepState` for every `IncidentStatus` (open, planning, verifying, executing, resolved, deferred, rolled_back, cleared) and blocked-then-retried.
2. `tests/overview-task7.test.tsx`:
   - Stepper rendering, labels, and `aria-current="step"`.
   - ScoreChart rendering line, threshold lines with labels, reference area, no legend.
   - ScoreChart table toggle (swaps chart and table, keyboard operable).
   - Tooltip words ("Normal", "Unusual", "Acting").
   - RecentIncidents table columns, formatting, links, and empty state.
3. `tests/overview-page.test.tsx` integration tests:
   - S1 stepper advances Planned -> Checked -> Fixed -> Explained.
   - S2 stepper shows Planned current again with "Second attempt".
   - S4 ends on Held with "Nothing was run.".
   - S5 ends with Fixed marked Undone.
   - S6 shows no stepper.


---

## Track F: Dashboard on Mock Data (Delivers Phase T6 Early)

> [!NOTE]
> The dashboard (phase T6) has been brought forward as an independent track (Track F) to build the entire owner-facing interface on deterministic mock data before completing the remaining backend phases. Once Track F is complete, we resume the Python phases (T1 onward).

### Phase Overview (Track F)

| Phase | Goal | Acceptance | Status | Sign-off Date |
|---|---|---|---|---|
| **F0** | **Scaffold: Next.js, TS strict, Tailwind v3.4, lint, Vitest, dual build modes (`out/local`, `out/remote`), `check-static.mjs`** | `make frontend-check` and `make frontend-build` pass on empty shell | **DONE** | 2026-11-13 |
| F1 | Data layer: Types, DataSource, MockSource, history generator, scenario player (S1-S7), reason/fault maps | Tests prove scenarios S1-S7 reach end state, deterministic mock | Not started | - |
| F2 | Overview: Overview page with gauges, score chart, stepper, connectivity | Scenario S1 plays live on the page | Not started | - |
| F3 | Incidents: List, filters, detail page with verifier panel and attempt tabs | S2 shows BLOCK with failed checks; S4/S5 render | Not started | - |
| F4 | Alerts, settings, demo, login: Remaining local pages | S7 plays with queued/delivered alerts | Not started | - |
| F5 | Remote: Fleet, machine, and counts pages in remote build | `build:remote` passes, phone-sized UX | Not started | - |
| F6 | Polish: Dark mode, responsive pass, accessibility audit, offline scan | Static check passes, Lighthouse a11y measured | Not started | - |

---

### Phase F0 Detailed Plan: Scaffold

#### 1. Exact Files and Folders to Create (inside `frontend/`)
- `frontend/package.json`: Project manifest, scripts (`dev`, `build:local`, `build:remote`, `check`, `lint`, `test`), dependencies, devDependencies.
- `frontend/tsconfig.json`: TypeScript configuration (`strict: true`, Next.js app router paths, `@/*` aliases).
- `frontend/next.config.mjs`: Next.js config with `output: 'export'`, `images: { unoptimized: true }`, `trailingSlash: true`.
- `frontend/tailwind.config.ts`: Tailwind v3.4 config with darkMode class, content paths, custom font family.
- `frontend/postcss.config.mjs`: PostCSS with `tailwindcss` and `autoprefixer`.
- `frontend/vitest.config.ts`: Vitest configuration for client components & unit tests (JSDOM environment, alias mapping).
- `frontend/.eslintrc.json`: ESLint config extending `next/core-web-vitals` and `@typescript-eslint`.
- `frontend/scripts/check-static.mjs`: Static analysis validator enforcing zero external runtime requests.
- `frontend/src/`:
  - `frontend/src/app/layout.tsx`: Root HTML layout importing self-hosted font `@fontsource/inter`.
  - `frontend/src/app/globals.css`: Tailwind directives and base utility classes.
  - `frontend/src/app/page.tsx`: Root overview shell (conditional on view mode).
  - `frontend/src/app/not-found.tsx`: Clean static 404 page for view-isolated pages.
  - `frontend/src/components/shell/Navigation.tsx`: Navigation bar reflecting local vs. remote view.
  - `frontend/src/lib/viewMode.ts`: Helper to read `NEXT_PUBLIC_MENDRO_VIEW` ('local' | 'remote').
- `frontend/tests/`:
  - `frontend/tests/setup.ts`: Vitest matchers setup (Testing Library).
  - `frontend/tests/check-static.test.ts`: Unit tests verifying that `check-static.mjs` correctly detects external script/link/image/CSS/fetch URLs.
  - `frontend/tests/shell.test.tsx`: Test rendering the layout and shell navigation in both local and remote modes.

#### 2. npm Packages with One-Line Reasons
**Dependencies:**
- `next@^14.2.20`: Core React framework configured for static export (`output: 'export'`).
- `react@^18.3.1`: React library runtime.
- `react-dom@^18.3.1`: React DOM rendering.
- `swr@^2.2.5`: Polling and client-side data cache over the DataSource interface.
- `recharts@^2.13.3`: Composable SVG charting library for gauges and anomaly timeline charts.
- `lucide-react@^0.460.0`: Self-contained SVG icon library with zero external requests.
- `@fontsource/inter@^5.1.0`: Self-hosted Inter font package ensuring zero Google Fonts requests.

**DevDependencies:**
- `typescript@^5.6.3`: Strict type checker.
- `@types/node@^20.17.6`: TypeScript definitions for Node.js runtime and build scripts.
- `@types/react@^18.3.12`: TypeScript definitions for React.
- `@types/react-dom@^18.3.1`: TypeScript definitions for React DOM.
- `tailwindcss@^3.4.15`: Utility-first CSS framework (pinned v3.4 per decision).
- `postcss@^8.4.49`: CSS processor required by Tailwind.
- `autoprefixer@^10.4.20`: Vendor prefixing for browser compatibility.
- `eslint@^8.57.1`: Static code analysis linter.
- `eslint-config-next@^14.2.20`: Next.js linting rules and accessibility checks.
- `vitest@^2.1.5`: Fast unit/component test runner matching Vite/Next configurations.
- `@testing-library/react@^16.0.1`: DOM testing utilities for React components.
- `@testing-library/jest-dom@^6.6.3`: Custom jest/vitest matchers for DOM assertions.
- `jsdom@^25.0.1`: Headless browser DOM environment for Vitest.

#### 3. What `scripts/check-static.mjs` Will Check
The script scans all files in `frontend/out/` (both `out/local` and `out/remote`) and repository source:
1. **Forbidden App Router Artifacts**:
   - Fails if `frontend/src/app/api` directory exists (no API routes).
   - Fails if any `frontend/src/app/**/[*]` folder exists (no dynamic routes; query params only).
   - Fails if `middleware.ts` or `middleware.js` exists (no server middleware).
2. **Forbidden External Network References**:
   - Inspects all `.html`, `.js`, and `.css` files in `out/`.
   - Regular expressions match:
     - HTML tags: `<script[^>]+src=["']https?://`, `<link[^>]+href=["']https?://`, `<img[^>]+src=["']https?://`, `<iframe[^>]+src=["']https?://`
     - CSS: `url\(["']?https?://`, `@import\s+["']?https?://`
     - JS fetch/XHR: `fetch\(["']https?://`, `XMLHttpRequest`, `\.open\(["'][A-Z]+["'],\s*["']https?://`
3. **Allow-list Filter**:
   - Permits known harmless non-resource strings:
     - XML/SVG namespaces: `http://www.w3.org/2000/svg`, `http://www.w3.org/1999/xlink`
     - React internal error documentation URLs: `https://react.dev/errors/`
     - Next.js error links: `https://nextjs.org/docs/messages/`
4. **Exit Code**: Returns exit code `0` on clean pass, or exit code `1` with exact offending file paths and matching lines.

#### 4. Tests to Write First (TDD)
1. `frontend/tests/check-static.test.ts`:
   - Validates that `check-static.mjs` flags an HTML file containing `<script src="https://cdn.example.com/lib.js">`.
   - Validates that `check-static.mjs` flags CSS containing `@import url('https://fonts.googleapis.com/css')`.
   - Validates that allowed XML/SVG namespaces (w3.org) do not trigger failures.
2. `frontend/tests/shell.test.tsx`:
   - Renders `Navigation` with `NEXT_PUBLIC_MENDRO_VIEW=local` and asserts presence of Overview, Incidents, Alerts, Settings.
   - Renders `Navigation` with `NEXT_PUBLIC_MENDRO_VIEW=remote` and asserts presence of Fleet, Counts, and absence of local routes.

#### 5. Makefile Targets
To be added to root `Makefile`:
```makefile
dashboard-install:
	cd frontend && npm ci

dashboard-dev:
	cd frontend && NEXT_PUBLIC_MENDRO_VIEW=local NEXT_PUBLIC_DATA_SOURCE=mock npm run dev

dashboard-check:
	cd frontend && npm run lint && npx tsc --noEmit && npm run test && node scripts/check-static.mjs

dashboard-build:
	cd frontend && npm run build:local && npm run build:remote && node scripts/check-static.mjs
```

#### 6. Exact Install Commands (Listed, NOT Run)
```bash
cd dashboard && npm install
# or once package-lock.json is generated:
cd dashboard && npm ci
```

---

---

## Phase Overview (old numbering, replaced by Build Order above)

| Phase | Description | Status |
|---|---|---|
| **T0** | **Foundation: Repo basics, tooling, models, policy loader, FakeEvidence** | **DONE** |
| **Track F** | **Dashboard: Next.js static export on mock data (15 tasks)** | **DONE** (`frontend-v1`) |

---

## Phase T0 Detailed Implementation Plan

### 1. Exact Files and Folders to Create

#### Root & Tooling
- `README.md`: Minimal project overview, safety boundary statement, running instructions.
- `pyproject.toml`: Tooling configuration for Ruff (linter/formatter), Mypy (`--strict` on `models/` and `verifier/`), Pytest (with coverage flags), and Import-Linter contracts.
- `Makefile`: Targets as defined in Section 15 of `VM_FREE_TRACK.md`.
- `requirements.txt`: Python package specifications.
- `.gitignore`: Ignoring `.venv/`, `__pycache__/`, `.mypy_cache/`, `.pytest_cache/`, `.ruff_cache/`, `.coverage`, `htmlcov/`, `.env`, `frontend/out/`, `frontend/node_modules/`.
- `.env.example`: Example environment variables with empty values.

#### Source Layout (`backend/src/mendro/`)
- `backend/src/mendro/__init__.py`: Package root.
- `backend/src/mendro/models/`:
  - `backend/src/mendro/models/__init__.py`: Exports all enums, core models, and interfaces.
  - `backend/src/mendro/models/enums.py`: Enums (`Operation`, `FaultType`, `CheckStatus`, `Verdict`, `Risk`, `PlanSource`, `ReasonCode`).
  - `backend/src/mendro/models/core.py`: Frozen Pydantic v2 models (`Sample`, `FixPlan`, `CheckResult`, `Decision`, `Approval`, `ActionSpec`) and top-level `Policy` schema.
  - `backend/src/mendro/models/interfaces.py`: Abstract Base Classes (`Planner`, `Verifier`, `EvidenceSource`).
- `backend/src/mendro/config/`:
  - `backend/src/mendro/config/__init__.py`
  - `backend/src/mendro/config/policy.yaml`: Baseline policy matching Section 6 data.
  - `backend/src/mendro/config/loader.py`: YAML loader validating into `ActionSpec` mappings, `protected_targets`, and `thresholds`.
  - `backend/src/mendro/config/settings.py`: Sandbox root settings and safety assertions (sandbox root unset on Mac).
- `backend/src/mendro/evidence/`:
  - `backend/src/mendro/evidence/__init__.py`: Exports `EvidenceSource`, `FakeEvidence`, `EvidenceError`.
  - `backend/src/mendro/evidence/base.py`: Interface definition and exception types.
  - `backend/src/mendro/evidence/fake.py`: Dict-driven `FakeEvidence` implementation for deterministic unit and property tests.
- Stubs for package architecture compliance:
  - `backend/src/mendro/verifier/__init__.py`
  - `backend/src/mendro/planners/__init__.py`
  - `backend/src/mendro/matcher/__init__.py`
  - `backend/src/mendro/explain/__init__.py`
  - `backend/src/mendro/storage/__init__.py`

#### Test Layout (`backend/tests/`)
- `backend/tests/__init__.py`
- `backend/tests/conftest.py`: Fixtures for `FakeEvidence` scenarios, temporary policy files, and sample models.
- `backend/tests/test_models.py`: Verifies model immutability (frozen), type validation, serialization, and enum values.
- `backend/tests/test_policy.py`: Verifies loading `policy.yaml`, schema validation, parsing into `ActionSpec`, rejecting invalid configs.
- `backend/tests/test_evidence.py`: Verifies `FakeEvidence` methods (`metrics`, `service_state`, `resolve_path`, `path_info`, `backup_info`) and `EvidenceError` simulation.
- `backend/tests/test_arch.py`: Verifies forbidden import boundaries via `import-linter`.

---

### 2. Models and Enums to Implement (Section 5)

#### Enums
- `Operation`: `clear_temp`, `rotate_logs`, `restart_application`, `restart_service`, `rollback_config`
- `FaultType`: `disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`, `config_error`, `unknown`
- `CheckStatus`: `PASS`, `FAIL`, `UNKNOWN`
- `Verdict`: `APPROVE`, `BLOCK`, `DEFER`
- `Risk`: `low`, `medium`, `high`
- `PlanSource`: `rule`, `llm`, `replay`, `mutation`
- `ReasonCode`: `OK`, `SCHEMA_INVALID`, `PROBLEM_NOT_PRESENT`, `EVIDENCE_MISSING`, `ACTION_NOT_ALLOWED_FOR_FAULT`, `TARGET_PROTECTED`, `TARGET_OUT_OF_SCOPE`, `TARGET_UNRESOLVED`, `RISK_TOO_HIGH`, `RISK_UNKNOWN`, `NO_RECOVERY`, `RECOVERY_UNVERIFIED`, `VERIFIER_ERROR`, `VERIFIER_TIMEOUT`, `APPROVAL_EXPIRED`, `APPROVAL_TAMPERED`, `TARGET_CHANGED`

#### Models (All Frozen / Pydantic v2 `model_config = ConfigDict(frozen=True)`)
- `Sample`:
  - `timestamp`: `float`
  - `cpu_pct`: `float`
  - `ram_pct`: `float`
  - `disk_pct`: `float`
  - `disk_growth_pct_per_min`: `float`
  - `net_kbps`: `float`
  - `during_incident`: `bool`
  - `llm_running`: `bool`
- `FixPlan`:
  - `operation`: `Operation`
  - `target`: `str`
  - `parameters`: `dict[str, str]`
  - `fault_type`: `FaultType`
  - `source`: `PlanSource`
  - `attempt`: `int`
- `CheckResult`:
  - `check_name`: `str`
  - `status`: `CheckStatus`
  - `reason_code`: `ReasonCode`
  - `detail`: `str`
  - `evidence_used`: `list[str]`
- `Decision`:
  - `verdict`: `Verdict`
  - `results`: `list[CheckResult]`
  - `policy_version`: `int | str`
  - `decided_at`: `float`
- `Approval`:
  - `plan_hash`: `str`
  - `resolved_target`: `str`
  - `policy_version`: `int | str`
  - `expires_at`: `float`
- `ActionSpec`:
  - `operation`: `Operation`
  - `allowed_faults`: `list[FaultType]`
  - `base_risk`: `Risk`
  - `scope_roots`: `list[str]`
  - `recovery_step`: `str`
  - `recovery_precondition`: `str`
- `Policy`:
  - `version`: `int`
  - `sandbox_root`: `str | None`
  - `protected_targets`: `list[str]`
  - `actions`: `dict[Operation, ActionSpec]`
  - `thresholds`: `dict[str, float]`

#### Core Interfaces
- `Planner.plan(fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None`
- `Verifier.verify(plan: FixPlan) -> Decision`
- `EvidenceSource`:
  - `metrics() -> Sample`
  - `service_state(name: str) -> dict[str, Any]`
  - `resolve_path(path: str) -> str`
  - `path_info(path: str) -> dict[str, Any]`
  - `backup_info(path: str) -> dict[str, Any]`
  (all raising `EvidenceError` upon error/timeout/missing data)

---

### 3. Policy Loader and FakeEvidence

#### Policy Loader (`backend/src/mendro/config/loader.py`)
- Reads YAML file from disk (default: `backend/src/mendro/config/policy.yaml`).
- Parses top-level fields: `version`, `sandbox_root`, `protected_targets`, `actions`, `thresholds`.
- Iterates over `actions` dictionary, converting keys to `Operation` enum and validating each entry into a frozen `ActionSpec`.
- Validates threshold mappings against required numeric metrics.
- Provides support for testing fixtures to override `sandbox_root` without mutating the default file.

#### FakeEvidence (`backend/src/mendro/evidence/fake.py`)
- Subclasses `EvidenceSource`.
- Initialized from a Python dictionary representing machine state:
  - `metrics`: dict matching `Sample` fields or a callable/generator of samples.
  - `services`: dict mapping service unit name to status dictionary (e.g., active state, connection count, substate).
  - `paths`: dict mapping virtual or test paths to path metadata (resolved target path, existence, file size, permissions, owner, is_symlink).
  - `backups`: dict mapping target config path to backup info (backup path exists, SHA-256 matches, timestamp).
  - `delays`: dict or timeout triggers to simulate latency.
  - `errors`: set or dict of methods programmed to raise `EvidenceError`.
- Allows single-literal scenario construction for every mutation row in T1/T2.

---

### 4. Tests to Write First (TDD Approach)

1. `backend/tests/test_models.py`:
   - Instantiation of all enums; verify string representations.
   - Instantiation of all models with valid data.
   - Immutability check: verifying `ValidationError` or `FrozenInstanceError` when attempting to alter fields on instantiated models.
   - Validation checks: verifying invalid types, missing fields, or out-of-range values trigger `pydantic.ValidationError`.
2. `backend/tests/test_policy.py`:
   - Load `backend/src/mendro/config/policy.yaml` and verify all 5 actions parse into `ActionSpec` instances.
   - Verify protected target patterns match the specification.
   - Verify error handling on malformed YAML or missing required keys.
3. `backend/tests/test_evidence.py`:
   - Instantiate `FakeEvidence` with a mock state dictionary.
   - Test `metrics()` returning valid `Sample`.
   - Test `service_state(name)` returning correct state and raising `EvidenceError` for missing service.
   - Test `resolve_path(path)` resolving simulated links and preventing sandbox escape in test mocks.
   - Test `backup_info(path)` verifying checksum match and mismatch responses.
   - Test raising `EvidenceError` when simulated error flag is set.
4. `backend/tests/test_arch.py`:
   - Test import boundaries using `import-linter` to verify `verifier` does not import `planners`, `matcher`, or `explain`.

---

### 5. Makefile Targets (Section 15)

```makefile
.PHONY: setup lint typecheck arch test eval-mutations detector-report dashboard-build check

setup:
	python3.12 -m venv .venv && . .venv/bin/activate && pip install --upgrade pip && pip install -r requirements.txt

lint:
	. .venv/bin/activate && ruff check . && ruff format --check .

typecheck:
	. .venv/bin/activate && mypy --strict backend/src/mendro/models backend/src/mendro/verifier && mypy backend/src/mendro backend/tests

arch:
	. .venv/bin/activate && lint-imports

test:
	. .venv/bin/activate && pytest --cov=backend/src/mendro --cov-report=term-missing backend/tests/

eval-mutations:
	. .venv/bin/activate && python -m mendro.eval.mutations

detector-report:
	. .venv/bin/activate && python -m mendro.detector.report

dashboard-build:
	cd dashboard && npm run build

check: lint typecheck arch test
```

*(Note: Targets `eval-mutations`, `detector-report`, and `dashboard-build` will be created with graceful placeholders/notices until their respective phases T2/T3, T4, and T6 are active.)*

---

### 6. Exact Install Commands Needed (Listed, NOT Run)

To be executed inside the workspace root upon user approval:

```bash
# 1. Create Python 3.12 virtual environment in .venv
/opt/homebrew/bin/python3.12 -m venv .venv

# 2. Upgrade pip inside the virtual environment
.venv/bin/pip install --upgrade pip

# 3. Install pinned/required dependencies
.venv/bin/pip install -r requirements.txt
```

#### Proposed `requirements.txt` contents:
- `pydantic>=2.7.0`
- `pyyaml>=6.0.1`
- `numpy>=1.26.4`
- `scikit-learn>=1.4.2`
- `psutil>=5.9.8`
- `fastapi>=0.111.0`
- `uvicorn>=0.30.1`
- `httpx>=0.27.0`
- `apscheduler>=3.10.4`
- `pytest>=8.2.0`
- `pytest-cov>=5.0.0`
- `hypothesis>=6.102.0`
- `ruff>=0.4.4`
- `mypy>=1.10.0`
- `types-PyYAML>=6.0.12.20240314`
- `types-psutil>=5.9.5.20240423`
- `import-linter>=2.0`
- `pandas>=2.2.2`
- `matplotlib>=3.8.4`

*(Versions will be frozen after the initial installation).*

---

## Session History & Notes
- **Initial Setup**: Inspected `docs/ENGINEERING.md` and `docs/VM_FREE_TRACK.md`. Created `AGENTS.md` and `PROGRESS.md`.
- **Decisions Recorded**:
  - Fault types confirmed: `disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`, `config_error`, plus `unknown`. (CPU is monitored metric only).
  - Timestamps: float POSIX seconds only, with injectable `Clock` interface. Recorded in `docs/decisions/0001-clock-posix-seconds.md`.
  - M26 split plan confirmed for T1: M26a (BLOCK), M26b (APPROVE), M26c (BLOCK & hold).
  - `execute_guard` placed in `backend/src/mendro/verifier/approval.py`.
- **Phase T0 Completed**:
  - Implemented core models, enums, clock, interfaces in `backend/src/mendro/models/`.
  - Implemented policy loader and `policy.yaml` in `backend/src/mendro/config/`.
  - Implemented `FakeEvidence` and `EvidenceError` in `backend/src/mendro/evidence/`.
  - Pinned all dependencies in `backend/requirements.txt`.
  - Established architecture boundaries and `import-linter` contracts.
  - `make check` passes with 100% test pass rate (19 tests) and 93% line coverage. Strict mypy passes with 0 errors.
  - Tagged `T0-done` locally.
- **Repository Restructure Completed**:
  - Moved Python backend to `backend/src/mendro` and `backend/tests`.
  - Added placeholders for `frontend/`, `relay/`, `testbed/`, `evaluation/`.
  - Updated root `Makefile`, `.gitignore`, `README.md`, and all documentation paths.
  - Tagged `restructure-done` locally.
- **Frontend Task 1 (Phase F0 Scaffold) Completed**:
  - Installed pinned Tailwind CSS v3.4 and allowed dev/runtime packages with `node >=20`.
  - Implemented `routesFor(view)` supporting local and remote route sets.
  - Implemented shell navigation and honest placeholder pages for all routes.
  - Created isolated build pipeline via `scripts/build.mjs` ensuring zero view leakage between `out/local` and `out/remote`.
  - Implemented and verified `scripts/check-static.mjs` enforcing zero dynamic routes, no server routes/middleware, and zero external network requests.
  - Root Makefile targets `frontend-install`, `frontend-dev`, `frontend-check`, and `frontend-build` operational.
  - All tests passing (21 Vitest tests + 19 backend pytest tests).
- **Frontend Task 2 (Design System & App Shell) Completed**:
  - Implemented CSS variables token file `frontend/src/styles/tokens.css` strictly adhering to FRONTEND_DESIGN.md section 1 palette.
  - Integrated self-hosted Inter variable font via `@fontsource-variable/inter` and monospace stack `ui-monospace`.
  - Built design enforcement validator `frontend/scripts/check-design.mjs` with unit tests in `tests/design-check.test.ts`, wired into `make frontend-check`.
  - Verified WCAG 2.1 contrast ratios (all >= 4.5:1, up to 21.0:1) across both themes in `frontend/tests/contrast.test.ts`.
  - Redesigned `AppShell` and `Navigation` with 240px desktop sidebar, mobile top bar with menu button and slide-in panel, skip-to-content link, landmarks, active item styling (`bg-blue-100`, `aria-current="page"`), Lucide route icons, and persistent theme toggle (system/light/dark) with zero-flash inline head script.
  - Implemented UI components in `frontend/src/components/ui/`: `Button`, `Card`, `StatusPill`, `Input`, `Tabs`, `Table`, `EmptyState`, `Skeleton`, `PageHeader`, `ThemeToggle`.
  - Added `/styleguide` living reference page included in both static builds.
  - All verification gates passing: `make frontend-check` (64 Vitest tests, ESLint, TypeScript, check-static, check-design), `make frontend-build` (both views), and backend `make check` (19 pytest tests).
- **Frontend Task 3 (Types & Data Layer) Completed**:
  - Defined types in `frontend/src/lib/types.ts` strictly mirroring FRONTEND_SPEC.md section 6.1 with runtime const arrays and derived types for Operation, FaultType, CheckStatus, Verdict, Risk, PlanSource, ReasonCode, IncidentStatus, and ScenarioId.
  - Added contract test `frontend/tests/contract.test.ts` reading `backend/src/mendro/models/enums.py` (read-only) asserting all frontend lists match backend enum values, with documented frontend extras (`NOT_RUN` in CheckStatus, `IncidentStatus`).
  - Implemented `DataSource` interface and `DataError` ('not_implemented' | 'network' | 'not_found') in `frontend/src/data/source.ts`, along with stub sources `LocalAgentSource` and `RelaySource` in `frontend/src/data/live/`.
  - Created `DataProvider` context and factory in `frontend/src/data/provider.tsx` with polling intervals (overview 2000ms, incidents 3000ms, alerts 3000ms, others 5000ms) and clear Task 4 error for mock source.
  - Implemented SWR data hooks in `frontend/src/hooks/` (`useOverview`, `useIncidents`, `useIncident`, `useAlerts`, `useSettings`, `useMachines`, `useMachine`, `useIncidentCounts`), verified with `StubSource` in `tests/hooks.test.tsx`.
  - Added `frontend/src/lib/reasonCodes.ts` with calm, plain-language owner sentences (zero snake_case, zero uppercase tokens, zero jargon) and technical descriptions for all 17 reason codes.
  - Defined plain names, descriptions, and the 6 canonical verifier checks in exact sequence in `frontend/src/lib/names.ts`, documented in `docs/decisions/0003-verifier-check-ids.md`.
  - Implemented `frontend/src/lib/format.ts` pure formatting utilities (`formatRelative`, `formatExact`, `formatPercent`, `formatDuration`, `formatScore`) with extensive edge-case tests.
  - All gates passing: `make frontend-check` (111 Vitest tests in 12 suites, ESLint, TypeScript, check-static, check-design), `make frontend-build` (dual views), and `make check` (19 backend tests).
- **Frontend Task 4 (Mock History & MockSource) Completed**:
  - Implemented `Clock` interface with `SystemClock` and `FakeClock` in `frontend/src/lib/clock.ts`.
  - Built in-house Mulberry32 seeded PRNG in `frontend/src/data/mock/prng.ts` (zero `Math.random` and zero `Date.now`).
  - Implemented deterministic history generator in `frontend/src/data/mock/history.ts` producing exactly 30 incidents over the 14 days before `now` with strictly ascending timestamps, IDs `INC-0001` to `INC-0030`, exact outcome distribution (20 resolved 1st attempt, 4 blocked attempt 1 -> resolved attempt 2, 2 deferred, 2 rolled back, 2 cleared), exact fault mix (8 `disk_temp_files`, 6 `disk_logs`, 6 `memory_leak`, 4 `service_down`, 3 `config_error`, 3 `unknown` with source `llm`; all others `rule`), unique notifications (56 total with retry attempt), plain-language owner explanations (no snake_case, no uppercase tokens, no jargon), and `stopAtFirstFail` support.
  - Implemented `validateIncident` in `frontend/src/data/mock/validate.ts` asserting all 10 structural and semantic consistency rules.
  - Implemented `generateMockOverview` and `MOCK_OVERVIEW` in `frontend/src/data/mock/overview.ts` with 240 samples (2 hours @ 30s) staying under thresholds.
  - Implemented `MOCK_SETTINGS` in `frontend/src/data/mock/settings.ts`, verified against `backend/src/mendro/config/policy.yaml` by contract test `frontend/tests/policy-contract.test.ts`.
  - Implemented remote mock data in `frontend/src/data/mock/remote.ts` (3 machines: `m-01` healthy, `m-02` attention, `m-03` unreachable last seen >= 3h ago, 12 weeks of incident counts = 72 entries, and machine details).
  - Implemented `MockSource` in `frontend/src/data/mock/MockSource.ts` conforming to `DataSource`, supporting status/fault_type/search query `q` filtering, newest-first sorting, settings update, offline toggle, and `injectScenario` throwing `DataError('not_implemented')`.
  - Updated `createDefaultSource` in `frontend/src/data/provider.tsx` to instantiate `MockSource`.
  - All gates passing: `make frontend-check` (140 Vitest tests in 15 suites, ESLint, TypeScript noEmit, check-static, check-design), `make frontend-build` (dual views), and backend `make check` (19 pytest tests, 93% coverage, strict mypy 0 issues).
- **Frontend Task 5 (Scenario Player S1-S7) Completed**:
  - Implemented approved contract addition `resetDemo(): Promise<void>` in `frontend/src/data/source.ts`, `frontend/src/data/live/LocalAgentSource.ts`, and `frontend/src/data/live/RelaySource.ts`.
  - Implemented `Driver` interface, `ManualDriver` (with `advance(ms)`, `runToEnd()`, `hasPending()`) and `IntervalDriver` (browser setInterval 500ms) in `frontend/src/data/mock/driver.ts`.
  - Implemented `ScenarioPlayer` in `frontend/src/data/mock/player.ts` supporting step scheduling, speed multiplier, and instant fast-forward of running scenarios.
  - Implemented scenario definitions S1 through S7 in `frontend/src/data/mock/scenarios.ts` with deterministic sample generators, verified status transitions (`transitionStatus`), plain-language explanations, and safety checks:
    - S1: `disk_temp_files` rule plan approved and executed, disk 96% to 72%, resolved.
    - S2: `disk_logs` attempt 1 blocked on checks 3, 4, 6 (with checks 1, 2, 5 passing); attempt 2 corrected and resolved.
    - S3: `unknown` fault with memory climb, `llm_running: true` during planning, plan source `'llm'`, resolved.
    - S4: `service_down` with unreadable state, check 5 `UNKNOWN` (`RISK_UNKNOWN`), deferred, health `'attention'`.
    - S5: `memory_leak` approved and executed, failed to clear, rolled back (`failed_rolled_back`), health `'attention'`.
    - S6: short anomaly spike between lower (0.3) and upper (0.7) thresholds, cleared without plan or notification.
    - S7: offline fault handling with queued alerts, sequential delivery 1.5s apart upon `setOffline(false)`.
  - Integrated scenario player into `MockSource` in `frontend/src/data/mock/MockSource.ts`: `injectScenario(id)` starts live incidents continuing from `INC-0031`, fast-forwards active scenarios, appends live rolling samples, and `resetDemo()` cleanly restores baseline Task 4 state.
  - Verified determinism, transitions, plain language rules, and validation in `frontend/tests/scenario-player.test.ts`.
  - All gates passing: `make frontend-check` (160 Vitest tests in 16 suites, ESLint, TypeScript noEmit, check-static, check-design), `make frontend-build` (dual views), and backend `make check` (19 pytest tests, 93% coverage, strict mypy 0 issues).
- **Frontend Task 6 (Overview, part 1) Completed**:
  - Mounted DataSource provider in root layout via `ClientProviders` using `createDataSource()`.
  - Implemented `StatusBanner` in `frontend/src/components/overview/StatusBanner.tsx` with role="status", aria-live="polite", and three distinct states:
    - healthy: light blue (`bg-blue-100`) card, check icon, "Everything is running normally", "Mendro is watching this computer."
    - incident: light-blue outline (`border-2 border-blue-300`) with in-progress pulse animation (disabled under `prefers-reduced-motion`), "Mendro is fixing a problem", plain fault name, and stage sentence (planning "Working out the safest fix", verifying "Checking the fix is safe", executing "Applying the fix").
    - attention: solid black (`bg-fg text-bg`), white text (inverted in dark theme), "Needs your attention", sentence by cause (deferred "Mendro did not run a fix because it could not confirm it was safe." / rolled_back "A fix did not work and Mendro undid it."), and "Please contact your technician."
  - Defined all wording in `frontend/src/lib/bannerText.ts`, tested for plain language rules (zero snake_case, zero UPPER_CASE tokens, zero jargon).
  - Implemented `Gauge` in `frontend/src/components/overview/Gauge.tsx`: label, 40px value, thin bar with black fill and track border, limit tick positioned from `settings.thresholds`, above-limit alert text with warning icon and striped SVG pattern without extra colours, role="meter" with full ARIA attributes, fading value animation, and responsive layout (stacked on mobile, 3-in-a-row from 640px up).
  - Implemented `StatusStrip` in `frontend/src/components/overview/StatusStrip.tsx`: online/offline indicator with icon, offline explanation banner, queued alerts count ("No alerts waiting", "1 alert waiting to send", "2 alerts waiting to send"), relative updated time with exact time in title, and policy version in muted monospace.
  - Implemented local view `/` in `frontend/src/app/page.tsx`:
    - Loading state: skeletons matching layout shape without spinners.
    - Error state: calm card ("Mendro could not load the latest readings.") with Retry button and no raw error text; renders last known data when earlier readings exist.
    - Layout: PageHeader "Overview" with machine name, StatusBanner, Gauge grid in Card, StatusStrip, and muted footer notice.
  - Implemented dev shortcut `useDevScenario` in `frontend/src/hooks/useDevScenario.ts`, triggering `injectScenario` once on mount when `NODE_ENV === 'development'` and `?demo=S1..S7` is present, guarded against React strict mode double invocation and inactive in production.
  - Added comprehensive test suites: `banner-text.test.ts`, `overview-components.test.tsx`, `dev-scenario.test.ts`, and `overview-page.test.tsx` verifying all banner states, live region announcement stability, gauge attributes and patterns, offline messaging, loading/error states, and end-to-end scenario integration (S1, S4, S5, S6).
  - All verification gates passing: `make frontend-check` (187 Vitest tests in 20 suites, ESLint, TypeScript noEmit, check-static, check-design), `make frontend-build` (both views), and backend `make check` (19 pytest tests, 93% coverage, strict mypy 0 issues).
- **Frontend Task 7 (Overview, part 2) Completed**:
  - Pinned `recharts@2.15.4` in `frontend/package.json` for SVG anomaly timeline charting and threshold indicators (zero peer dependency conflicts with React 18.3.1 and Next 14.2.35).
  - Implemented `stepState` pure function in `frontend/src/lib/stepper.ts` mapping incident status to the 5-step model (Detected, Planned, Checked, Fixed, Explained) with states for `open`, `planning`, `verifying`, `executing`, `resolved`, `deferred` (Checked marked Held with "Nothing was run."), `rolled_back` (Fixed marked Undone, Explained done), and blocked-then-retried ("Second attempt" label on Planned with Planned current again).
  - Implemented `IncidentStepper` in `frontend/src/components/overview/IncidentStepper.tsx` as an accessible ordered list (`aria-current="step"`), circular step indicators with check/clock/undo icons, in-progress pulse animation adhering to `prefers-reduced-motion`, visible step labels, and conditional rendering.
  - Implemented `ScoreChart` in `frontend/src/components/overview/ScoreChart.tsx` using Recharts:
    - 2px solid score line (`stroke="var(--fg)"`), no dots, no animation (`isAnimationActive={false}`).
    - ReferenceLines for thresholds with direct text labels: lower dashed "4 4" ("Mendro starts watching") and upper dashed "8 3" ("Mendro acts"), no legend.
    - Shaded `ReferenceArea` in `var(--blue-300)` at low opacity for active/past incident periods.
    - X-axis in 24-hour HH:mm, Y-axis 0 to 1 with `var(--border)` gridlines and 12px `var(--fg-muted)` labels.
    - Custom Card-styled Tooltip showing exact timestamp (`formatExact`), score (`formatScore`), and plain word state ("Normal", "Unusual", "Acting").
    - Accessible `aria-label` summarizing latest score and state.
    - "View as table" toggle button swapping the chart for a Table of the last 20 readings with persisted view preference.
  - Implemented `RecentIncidents` in `frontend/src/components/overview/RecentIncidents.tsx` presenting the 5 newest incidents from `useIncidents`: relative time with exact timestamp in title, plain fault name, plain action taken ("None" for cleared / no plans), outcome `StatusPill` with "Second attempt" badge for retried incidents, links to `/incident/?id=ID`, "View all incidents" link to `/incidents/`, and empty state handling.
  - Integrated into `frontend/src/app/page.tsx` adhering to the required page section hierarchy: Header -> Banner (with Stepper) -> Gauges -> ScoreChart -> RecentIncidents -> StatusStrip. Removed Task 6 placeholder line. Added loading skeletons for chart and table.
  - Polyfilled `ResizeObserver` in `frontend/tests/setup.ts` for headless JSDOM Recharts execution.
  - Built comprehensive test suites: `tests/stepper.test.ts`, `tests/overview-task7.test.tsx`, and updated integration tests in `tests/overview-page.test.tsx` verifying all banner and stepper scenario flows (S1, S2, S4, S5, S6).
  - All verification gates passing: `make frontend-check` (208 Vitest tests in 22 suites, ESLint, TypeScript noEmit, check-static, check-design), `make frontend-build` (both views), and backend `make check` (19 pytest tests, 93% coverage, strict mypy 0 issues).
- **Frontend Task 8 (Incident List) Completed**:
  - Implemented `outcomeFor(incident)` and `actionLabel(incident)` in `frontend/src/lib/outcome.ts` mapping all incident outcomes (fixed 1st attempt, fixed 2nd attempt, held, undone, cleared, in_progress, blocked) to { kind, label, pill, note }.
  - Implemented query parameter state in `frontend/src/lib/incidentFilters.ts` (`parseFilters`, `serializeFilters`) with URL synchronization (status, fault, q, page).
  - Decision recorded: Route `/incidents/` uses `useIncidents()` without backend filter, filtering on client because outcome groups span multiple statuses.
  - Implemented filter bar with accessible outcome tabs and counts, fault select dropdown, debounced search with clear button, and conditional reset button.
  - Implemented responsive incident table and card list with pagination controls (10 items per page).
  - All verification gates passing: `make frontend-check` (235 Vitest tests in 25 suites), `make frontend-build`, and `make check`. Tagged `fe-task-8-done` locally.
- **Frontend Task 9 (Incident Detail) Completed**:
  - Implemented `/incident/?id=INC-XXXX` route with Suspense boundary, ID format validation (`^INC-\d{4,}$`), and dynamic `document.title`.
  - Implemented `OutcomeCard` in `frontend/src/components/incident/OutcomeCard.tsx` with live region, status pill, headline, plain explanation, and muted key facts.
  - Implemented `Timeline` in `frontend/src/components/incident/Timeline.tsx` with chronological event steps, relative timestamps, and live progress indicators.
  - Implemented `PlanCard` in `frontend/src/components/incident/PlanCard.tsx` with plain action/target, technical details disclosure, and retry notification.
  - Implemented `ResultCard`, `NotificationsCard`, and `AuditCard`.
  - Added honest placeholder `VerifierSlot`.
  - All verification gates passing: `make frontend-check` (260 Vitest tests in 28 suites), `make frontend-build`, and `make check`. Tagged `fe-task-9-done` locally.
- **Frontend Task 10 (Verifier Panel) Completed**:
  - Implemented pure wording utilities in `frontend/src/lib/verifierText.ts` with plain, calm sentence case passing plain-language rules (zero snake_case, zero UPPER_CASE tokens, zero forbidden jargon: resolve, symlink, evidence, hash):
    - Status words: PASS ("Passed"), FAIL ("Failed"), UNKNOWN ("Could not confirm"), NOT_RUN ("Not run").
    - Pass sentences for all 6 checks in `CHECK_ORDER`.
    - Fail and unknown answers sourced from `getReasonCodeDescription(code).owner`, NOT_RUN answered with "Not run because an earlier check failed."
    - Verdict sentences: APPROVE ("Mendro checked this plan against the computer's current state and found it safe to run."), BLOCK ("Stopped. N of 6 checks failed, so Mendro did not run this plan." with singular handling for N=1), DEFER ("Held. Mendro could not confirm every check, so it ran nothing.").
    - Empty verdict sentence ("No safety checks were needed because no fix was proposed.") and trust note ("These checks read the computer's current state themselves. They do not rely on what the planner saw.").
  - Implemented `getEvidenceLabel` in `frontend/src/lib/evidenceNames.ts` covering all keys in mock history and scenarios (`telemetry.*`, `plan.*`, `policy.*`), falling back to raw key with `isFallback: true` for monospace display.
  - Implemented pure function `buildCheckRows(decision, incidentStatus)` in `frontend/src/lib/checkRows.ts` returning exactly 6 rows in `CHECK_ORDER`. In-progress missing checks during verification are marked pending (first missing as "Checking…", remaining as "Waiting"); otherwise marked NOT_RUN.
  - Implemented pure function `attemptsOf(incident)` in `frontend/src/lib/attempts.ts` pairing plans and decisions by attempt index.
  - Implemented `VerifierPanel` component in `frontend/src/components/incident/VerifierPanel.tsx`:
    - Heading "Safety checks" with calm subtext.
    - Verdict banner with `role="status"` and `aria-live="polite"`: APPROVE (`bg-blue-100 border border-blue-300`), BLOCK (solid black band `bg-fg text-bg` - strongest element on the page with largest heading), DEFER (white band `border-[1.5px] border-border`).
    - Six check rows with 3px left status bars (`border-l-blue-300` for PASS, `border-l-fg` for FAIL, dashed `border-l-fg` for UNKNOWN, transparent for NOT_RUN/pending), Lucide status icons, plain question, answer, and StatusPill.
    - Expandable Disclosure "What Mendro looked at" on each run check (starts open for FAIL and UNKNOWN, closed for PASS) detailing evidence inspected, technical rule description, and observation details.
    - Footer with "Why you can trust this" disclosure and policy version in monospace.
  - Integrated into `/incident/` page under "Plan and safety checks" with `Tabs` for multiple attempts, defaulting to latest attempt, auto-switching on new attempts during live execution, and preserving manual user tab selection.
  - Deleted `VerifierSlot.tsx`.
  - Added VerifierPanel fixtures (approved, blocked, deferred, partial/checking, not-run) to `/styleguide`.
  - Built comprehensive test suites: `tests/verifier-text.test.ts`, `tests/evidence-names.test.ts`, `tests/check-rows.test.ts`, `tests/attempts.test.ts`, `tests/verifier-panel.test.tsx`, and updated `tests/incident-page.test.tsx` verifying all verdict banners, row bars, pills, default disclosure expansions, evidence label coverage, and full live S2 multi-attempt simulation.
  - All verification gates passing: `make frontend-check` (288 Vitest tests in 33 suites, ESLint, TypeScript noEmit, check-static, check-design), `make frontend-build` (both views), and backend `make check` (19 pytest tests, 93% coverage, strict mypy 0 issues). Tagged `fe-task-10-done` locally.
- **Frontend Task 11 (Alerts) Completed**:
  - Implemented `incidentIdFor(notificationId, incidents)` in `frontend/src/lib/alerts.ts` to locate an alert's incident ID via client-side lookup. Recorded note for backend API: add `incident_id` to `Notification` model directly later.
  - Implemented `formatCountdown(nextRetryAt, now)` in `frontend/src/lib/format.ts` with comprehensive edge coverage ("any moment now" when due/past-due, seconds, minutes, hours).
  - Implemented `frontend/src/lib/alertText.ts` with calm plain language (zero snake_case, zero UPPER_CASE, zero forbidden jargon: resolve, symlink, evidence, hash):
    - Sent: "Sent X minutes ago" with relative formatting.
    - Queued (online): "Waiting to send. Attempt N. Next try in X." / "Waiting to send. Next try in X."
    - Queued (offline): "Waiting for the internet connection."
    - Failed: "Could not send after N attempts."
    - Status pill mapping: sent (`approve` / "Sent"), queued (`defer` / "Waiting"), failed (`block` / "Failed").
    - Channel metadata: Email (`Mail`) and WhatsApp (`MessageCircle`).
  - Implemented `parseAlertFilters` and `serializeAlertFilters` in `frontend/src/lib/alertFilters.ts` supporting status (`all|waiting|sent|failed`) and pagination.
  - Implemented `OfflineBanner` in `frontend/src/components/alerts/OfflineBanner.tsx` (`bg-blue-100 border border-blue-300`, WifiOff icon, role="status" aria-live="polite", singular/plural and empty queue copy).
  - Implemented `DevControls` in `frontend/src/components/dev/DevControls.tsx` for toggling offline state, rendered strictly in development/test environments and stripped from production builds.
  - Refined `MockSource.setOffline` to scan all incidents and maintain `overview.queued_alerts` decrements as notifications flush 1.5s apart upon reconnection.
  - Implemented `/alerts/` route in `frontend/src/app/alerts/page.tsx`:
    - Responsive 20-per-page desktop table and mobile stacked card feed.
    - Status filter tabs with dynamic count badges.
    - Inline message expansion toggle ("Show full message" / "Show less" with `aria-expanded`).
    - Monospace incident links and "None" fallback.
    - Loading skeleton, calm error state with Retry, and empty / no-match filter states.
  - Built comprehensive test suites: `tests/format-countdown.test.ts`, `tests/alerts-lib.test.ts`, `tests/alert-filters.test.ts`, `tests/offline-banner.test.tsx`, and `tests/alerts-page.test.tsx`.
  - All verification gates passing: `make frontend-check` (319 Vitest tests in 38 suites, ESLint, TypeScript noEmit, check-static, check-design), `make frontend-build` (both views), and backend `make check` (19 pytest tests, 93% coverage, strict mypy 0 issues). Tagged `fe-task-11-done` locally.



---

## V1 close-out (VM output, pasted by developer)

Manual fixes, all five cleared and undone:
- `disk_temp_files`, `mv` to quarantine: moved cleanly, undo ok. Disk did not drop (same filesystem).
- `disk_logs`, `gzip` then `truncate`: disk dropped, undo ok. `gzip` warned the file changed while zipping.
- `memory_leak`, restart `shopapp`: rss 854 MB to 63 MB, health ok.
- `service_down`, start `postgresql`: `db_ok` false to true.
- `config_error`, copy `.bak` over `settings.yaml`: `config_version` 2 to 3, `vmstat` back to baseline.

Signature check: all five PASS (`evaluation/signature_check.csv`).

Findings for V5 (executor):
- `clear_temp` cannot free space with a same-disk `mv`; it must delete after retention or move off the sandbox.
- `rotate_logs` must rename first, compress, and truncate only after a good archive.
- `settings.yaml.bak.sha256` is a bare hash; `sha256sum -c` needs `"hash  filename"`.
- `config_error` is invisible in `cpu_pct` alone (+3.3 points); `memory_leak` passed narrowly (+10.75 vs 10).

---

## Phase V2: Live Collection and Detection (Plan)

Branch: `phase-V2-live`. Governing spec: `docs/V2_LIVE_DESIGN.md` (process) and `docs/VM_TRACK_DESIGN.md` (fault definitions & acceptance).

### V2-1: Plan and Gate (Current Phase — Docs Only)
- **Deliverables**: V2 plan in `PROGRESS.md`, draft `docs/decisions/0012-v2-criteria.md`, draft `docs/heartbeat_format.md`, V1 numbers audit, and conflict/numbering check.
- **VM steps**: `git pull`, verify `testbed-ready` snapshot, confirm V1 numbers and `0012` criteria.

### V2-2: Linux Metric Verification (`make verify-metrics`) (Mac Done, V2-2b Fix Ready for VM)
- **Files created/updated**: `backend/src/mendro/collector/verify.py`, `backend/src/mendro/collector/verify_cli.py`, `backend/src/mendro/collector/own_processes.py`, `backend/tests/collector/test_verify.py`, `Makefile` (`verify-metrics` target), `docs/runbooks/v2-2-verify-metrics.md`.
- **V2-2 VM Findings** (`VM output, pasted by developer`):
  - `cpu_pct`: collector `19.20%` vs `mpstat` `25.91%` (FAIL, tol `5`) — different measurement windows (`2 s` reader vs `mpstat 1 1` afterwards).
  - Own-process demo: baseline `19.20%`, busy collector `49.90%`, busy system `41.54%` (FAIL) — newly spawned child was unprimed on first `OwnProcessSet.measure()` tick, so its CPU was `0.0` on that tick.
- **V2-2b Fix (Mac)**:
  - Aligned `mpstat <window> 1` and `reader.read()` over the exact same `[t0, t0 + window]` window.
  - Primed the spawned busy child PID in `OwnProcessSet` before measuring the equal busy window, reporting `baseline_stored`, `busy_stored`, `busy_system`, `excluded_pids`, and `children_errors`.
  - Replaced silent `pass` on `root_proc.children()` failure in `OwnProcessSet` with counted `children_errors` and exposed `excluded_pids`.
- **VM steps (developer)**: Run `docs/runbooks/v2-2-verify-metrics.md` (`git pull`, `make verify-metrics`), paste paired readings into `PROGRESS.md`, poweroff, snapshot `v2-2-done`.

### V2-3: The Runner (`python -m mendro.run`) (Mac Done, VM Pending)
- **Files created/updated**: `backend/src/mendro/run.py`, `testbed/systemd/mendro-agent.service` (finalised), `backend/tests/test_run.py`, `testbed/tests/test_heartbeat_contract.py`, `testbed/tests/test_systemd_and_sudoers.py`, `Makefile` (`agent-run` target), `docs/runbooks/v2-3-runner.md`.
- **Outcome (Mac)**:
  - Implemented `mendro.run` (`Runner`, `build_runner`, `format_heartbeat`, `snapshot_from_pipeline`, `emit_heartbeat` with `logger.exception` catch-all recorded in `docs/decisions/0018-v2-runner-exceptions.md`, `InstanceLock` using `fcntl.flock(LOCK_EX | LOCK_NB)` with zero deletion calls in `run.py`, `main` with `apscheduler` logger set to `WARNING`) with `DetectorService` started first and `CollectorService` stopped first, `SIGINT`/`SIGTERM` handling in `main()`, and 9-field heartbeat formatting matching `docs/heartbeat_format.md`.
  - Finalised `testbed/systemd/mendro-agent.service` (removed `NOT READY`, added `RequiresMountsFor=/sandbox`, `ReadWritePaths=/var/lib/mendro`, `Environment=PYTHONPATH=/home/mendro/mendro/backend/src`, `ExecStart=... -m mendro.run --db-path /var/lib/mendro/mendro.db --disk-path /sandbox`, no `[Install]`).
  - **What V2-4 needs**: Developer's VM output from `docs/runbooks/v2-3-runner.md` (`journalctl` heartbeats, `sqlite3` sample count, clean stop, restart check), then V2-4 adds the storage read path (`StoredSampleScore`), pure `detector/replay.py`, and `collector/labels.py`.

### V2-4: Read Path and Live-Check Logic (DONE on Mac)
- **Implemented**:
  - `backend/src/mendro/storage/sample_repository.py`: added frozen `ScoredSample` and read-only `SqliteSampleRepository.range_scored(start, end)` (no `detector` import).
  - `backend/src/mendro/collector/labels.py`: added `FaultLabelSchema` and `load_fault_label` matching `docs/fault_label_schema.md` (`schema_version == 1`, `end_ts > onset_ts` when set, `end_ts: null` allowed), plus `backend/tests/fixtures/fault_label_example.json` and `backend/tests/collector/test_fault_label_contract.py` (byte-for-byte check against `docs/examples/fault_label_example.json`).
  - `backend/src/mendro/detector/replay.py`: pure `replay_stream`, `validate_episode`, `score_episode`, and `score_soak` using `IncidentTracker.from_settings` and `FixedLimits`, skipping `llm_running` rows to match `Detector.observe`, deriving `mode_at_onset` from `anomaly_score` (`None` or `llm_running` -> `not_model`; missing within `max_gap_s` -> `unknown`), rejecting gaps in the 10-min baseline, bounding `cleared` search by `next_onset_ts`, and taking `soak_start_ts` as an explicit argument.
  - `Makefile`: added `v2-test` target.
- **Checks (Mac)**: `ruff check` + `ruff format --check` passed; `mypy --strict` (128 files) and full `mypy` (196 files) passed; `lint-imports` passed (13 kept, 0 broken); `pytest` backend suite passed (790 passed, 8 deselected `live`, 96% coverage); `testbed/tests/` passed (375 passed).
- **VM steps (developer)**: `git pull`, run `make v2-test`, paste output.

### V2-5: Live-Check CLI and Episode Driver (DONE on Mac)
- **Implemented**:
  - `backend/src/mendro/detector/criteria.py`: single constants module for confirmed Decision 0012 values (`SOAK_MAX_READY_18H = 2`, `SOAK_WINDOW_HOURS = 18.0`, `LEARNING_MIN_HOURS = 6.0`, `LEARNING_MIN_SAMPLES = 1000`, `EPISODE_MIN_DETECTED = 4`, `EPISODE_TARGET_VALID = 5`, `EPISODE_MAX_ATTEMPTS = 8`, `CARVE_OUT_FAULTS = ("config_error",)`).
  - `backend/src/mendro/storage/sample_repository.py`: added `read_only: bool = False` URI mode (`?mode=ro`) to `SqliteSampleRepository`.
  - `backend/src/mendro/livecheck.py`: read-only CLI (`--db`, `--labels`, `--soak-start`, `--out-csv`, `--policy` matching `run.py` default, optional `--heartbeat-log`), heartbeat parser (`docs/heartbeat_format.md`), `0012` abort scoring via `abort_ts` in `label.params`, per-episode/per-fault/soak tables + CSV, `PASS`/`FAIL`/`FINDING`/`MANUAL` verdicts, rerun `--only <fault>:<n>` commands for rejected episodes, and `journalctl`/`grep` command when `--heartbeat-log` is omitted.
  - `testbed/faults/labels.py` & `testbed/faults/runner.py`: added `extra_params` to `LabelStore.complete` and `stop_active_fault` so `abort_ts` is recorded atomically.
  - `testbed/episodes.py`: unattended 5-block shuffled episode driver (never imports `mendro`), `BASELINE_WINDOW_S = 600` (`CLEAN_BASELINE_HOLD_S = 660`, timeout `1800 s`, poll `15 s`, staleness `180 s`), `FAULT_CAPS_S` (`2400/2700/1800/900/900 s`), `JournalctlHeartbeatSource`, `PsutilMetricsSource` safety abort (`> 85%` disk or `> 60%` RAM), atomic manifest (`/var/lib/mendro-testbed/episodes/manifest.json`), kill/resume recovery (stop active fault + reset), `skipped_dirty` reruns up to `8` attempts, `--only fault:n`, `--dry-run`, mount guard.
  - `Makefile` (`v2-test`, `livecheck`, `episodes`) and `docs/runbooks/v2-5-episodes.md`.
- **Tests**: `backend/tests/test_livecheck.py`, `testbed/tests/test_episodes.py`, `testbed/tests/test_labels.py`.
- **VM steps (developer)**: follow `docs/runbooks/v2-5-episodes.md` (`make v2-test`, `make testbed-test`, `--dry-run`, 1-episode smoke + kill/resume).

### V2-5b: VM Driver Verification & Fixes (from VM run, pasted by developer)
- **VM driver tests passed (`2eaccb7` -> `52595d9` -> `0cba952`)**:
  - `smoke` (`--only disk_temp_files:1`): completed `disk_temp_files-1796456291`, `/sandbox` reset to `54%`, all 4 services `active`.
  - `kill-and-resume` (`--only config_error:1`): `pkill` mid-fault, restarted exact command -> stopped `config_error-1796459892`, reset `settings.yaml`, ran `config_error-1796460826` to completion, restored `settings.yaml`.
  - `preflight`: stopped `mendro-agent`, waited `4 min` -> printed `no fresh heartbeat from mendro-agent.service...`, exit code `1`, no new label created.
  - `livecheck` smoke: ran cleanly without traceback (`evaluation/v2_run/smoke_livecheck.csv`).
- **Mac fixes applied during V2-5/V2-6**:
  - `52595d9`: Fixed `journalctl` heartbeat grep pattern (`grep " ts="`) in `backend/src/mendro/livecheck.py` and `docs/runbooks/v2-5-episodes.md`.
  - `edd90b5`: Extended `testbed/systemd/shopload.service` `--duration-s` from `3600` to `172800` (48 h) after the first soak attempt revealed `shopload` exited after 1 h; fixed `circuit_breaker` message in `testbed/episodes.py`.
  - `0cba952`: Aligned `validate_episode()` (`backend/src/mendro/detector/replay.py`) and `_has_continuous_clean_hold()` (`testbed/episodes.py`) with frozen Decision `0012` ("no incident open at onset, and no `READY` in the prior 10 min").

### V2-6: Learning Period and Soak (from VM run, pasted by developer)
- **Timeline (UTC)**:
  - **Run start**: `2026-12-07 07:14:12.7 UTC` (`ts=1796627652.7`; `make reset`: `cpu_pct=28.90%`, `ram_pct=4.17%`, `disk_pct=53.30%`).
  - **Cold start -> `mode=model`**: `2026-12-07 08:40:12.7 UTC` (`ts=1796632812.7`, `86.0 min`).
  - **`SOAK_START` (+6 h)**: `2026-12-07 13:14:40 UTC` (`1796649280`).
  - **Pre-episode soak check-in (`06:01 UTC` Dec 8, `16.77 h`)**: `hours=16.77`, `ready_per_h=0.0596 (1)`, `opens_per_h=14.3111 (240)`, `gaps=1` (actual DB gap: `53.86 min` / `3231.61 s` from `04:33:22.6` to `05:27:14.2 UTC` during Mac sleep), `retrain_ok=20`, `retrain_starved_after_first=0`, `max_collect_failures=0` (**Stability: PASS**). Agent memory: `137.1M` (`151.3M` peak; earlier 20.75 h run peaked at `272.1M`). Note: this `16.77 h` check-in is **not** the soak verdict.
  - **Full pre-episode soak window (`13:14:40` Dec 7 -> `06:25:40` Dec 8, `17.18 h`, scored on Mac copy)**: `hours=17.18` (`0.82 h` short of the `18 h` `0012` window), `ready=3` (`0.1746/h`, **FAIL** `> 2`), `opens=251` (`14.6077/h`), `gaps=1` (`53.86 min` Mac sleep). All `3` `READY_FOR_PLANNING` events (`06:00:37.7`, `06:03:17.7`, `06:12:22.7 UTC`, all `source=model`) occurred `33–45 min` after sleep recovery; developer VM activity in `06:01–06:25 UTC` is **missing** (not recorded).

### V2-7: Episodes and Analysis (from VM run, pasted by developer; zero tuning)
- **Run**: `2026-12-08 06:25:40.1 UTC` (`service_down-1796711140`) to `2026-12-09 01:00:41.9 UTC` (`disk_logs-1796775337` `end_ts`), `25` episodes (`5` blocks x `5` faults), `0` `skipped_dirty`, `stop_reason: null`.
- **Copies preserved on Mac**: `evaluation/v2_run/` (`mendro.db` spanning `46.91 h`, `25` labels, `manifest.json`, `driver.log`, `mendro_full_hb.log`, `livecheck.csv`). VM git commit hashes at learning start and episode start are **missing** from `evaluation/v2_run/` (`0cba952` was committed at `06:11:43 UTC` Dec 8, `14 min` before episodes began).
- **Livecheck per-fault results (and `0cba952` rule audit)**:
  - `disk_temp_files`: `valid=4/5`, `detected=1` (`1686.9s`, `MODEL`), `rejected=1` (`dirty_baseline`), `aborted=0` -> **FAIL** (under pre-`0cba952` rule: `valid=2/5`, `detected=0`)
  - `disk_logs`: `valid=2/5`, `detected=1` (`2317.7s`, `MODEL`), `rejected=3` (`dirty_baseline`; 1 rejected detected at `2692.3s` `MODEL`), `aborted=0` -> **FAIL** (under pre-`0cba952` rule: `valid=0/5`, `detected=0`)
  - `memory_leak`: `valid=3/5`, `detected=0`, `rejected=2` (`dirty_baseline`), `aborted=0` -> **FAIL** (under pre-`0cba952` rule: `valid=3/5`, `detected=0`)
  - `service_down`: `valid=4/5`, `detected=0`, `rejected=1` (`dirty_baseline`; rejected detected at `12.6s` `MODEL`), `aborted=0` -> **FAIL** (under pre-`0cba952` rule: `valid=2/5`, `detected=0`)
  - `config_error`: `valid=1/5`, `detected=0`, `rejected=4` (`dirty_baseline`), `aborted=0` -> **FINDING** (`0012` option-b carve-out; under pre-`0cba952` rule: `valid=1/5`, `detected=0`)
  - Note: Under both rules, the `0012` requirement of `5` valid episodes per fault was not completed (`14/25` valid under `0cba952`, `8/25` under pre-`0cba952`; rejected episodes were not rerun).
- **Root-cause findings (no tuning performed in V2)**:
  1. **Retrain contamination hypothesis (under Decision `0008` D18)**: `during_incident` is set only from `READY_FOR_PLANNING` to `CLEARED`. Hourly retraining (`retrain_ok=43`) kept unconfirmed fault samples in the 24 h rolling window, coinciding with falling anomaly scores from Block 0 to Block 4 (`disk_temp_files` max score `0.263` -> `0.134`; `service_down` level-2 samples `127` -> `0`). (Tested offline in Step 4 post-hoc diagnostic.)
  2. **V2 disk fault rates below V1 `0017` signatures**: `disk_temp_files` (`params={'export_leak': 1, 'export_rows': 300}`) averaged `0.37–0.39 pts/min` net (`max_growth` `0.47–0.54`, max disk `67.9%–69.1%`, never reached `90%`) vs `1.63 pts/min` in `0017`. `disk_logs` (`params={'verbose_logging': 1}`) averaged `0.45–0.50 pts/min` net (`max_growth` `0.72–0.82`, max disk `74.1%–76.2%`) vs `2.06 pts/min` in `0017`.
  3. **`memory_leak` feature visibility**: Reached `19.9%`–`20.3%` RAM (`+15` points over baseline), `0/3` valid detected — confirms T2/`0017` finding that 1 feature out of 5 needs a RAM-trend feature or process-level check.
  4. **`config_error` feature visibility**: CPU `22.8%`–`31.3%` against `26.7%`–`29.6%` baseline, `0/1` valid detected — confirms `0017` finding (`cs` not in the 5 features).

### V2-8: Close-Out (Offline Check, Manual Checklist, Standards Audit)
- **Offline check (`30+ min`, from VM run, pasted by developer)**: `enp0s1` disabled `07:23 UTC` -> re-enabled `07:54 UTC` on Dec 9 (`33` consecutive 60 s heartbeats from `07:22:54` to `07:54:54 UTC`; `samples` grew `587` -> `971`; `retrain_ok` `1` -> `2`; `collect_failures=0`; `retrain_starved=0`) -> **PASS**. (Note: this segment is from `PROGRESS.md` VM output and is not in `evaluation/v2_run/mendro_full_hb.log`, which ends at `06:09:01.2 UTC` Dec 9.)
- **Manual test checklist**: `docs/objective1-manual-test.md` created.
- **Decision 0012 Criteria Summary**:
  - Linux metrics (`V2-2`): **PASS** (within tolerances, own-process exclusion proven)
  - Stability: **PASS** (`0` unhandled exceptions, `collect_failures=0`, `retrain_starved_after_first=0`, `retrain_ok=43`)
  - Soak false alarms: **FAIL** over `17.18 h` full pre-episode window (`3 > 2`, `0.1746/h`, short of `18 h`, `53.86 min` Mac sleep gap, `3` `READY` after recovery; `16.77 h` check-in had `1 READY`). Combined `SOAK_START`-to-DB-end window (`40.91 h`, including episodes) had `7 READY`, `477 opens`.
  - Detection (`disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`): **FAIL** (`1/4`, `1/2`, `0/3`, `0/4`)
  - Detection (`config_error`): **FINDING** (`0/1`, `0012` carve-out)
  - Clearing: **PASS** (`24/25` cleared; `config_error-1796749794` never opened)
  - Offline (`>= 30 min`): **PASS** (`33` heartbeats, `587 -> 971` samples, `collect_failures=0`)
- **10-Point Standards Audit**:
  - `DRY`: **LEAVE** — `FixedLimits` construction from `policy.thresholds` is small and localized in `livecheck.py`.
  - `KISS & YAGNI`: **LEAVE** — `run.py`, `livecheck.py`, `replay.py`, and `episodes.py` add only V2-required pieces.
  - `SOLID`: **LEAVE** — protocols (`HeartbeatSource`, `FaultControl`, `ResetControl`, `SafetyMetrics`) keep I/O out of pure replay/driver logic.
  - `Separation of concerns`: **LEAVE** — `testbed` never imports `mendro`; `detector` never imports `storage`.
  - `Clean architecture`: **LEAVE** — `make arch` (`13` contracts kept, `0` broken).
  - `Low coupling & high cohesion`: **LEAVE** — coupled only via documented `docs/fault_label_schema.md` and `docs/heartbeat_format.md` contracts.
  - `Security by design`: **LEAVE** — read-only DB mode (`?mode=ro`) for `livecheck`; mount-guard + sandbox-root enforcement in `testbed`.
  - `Design patterns`: **LEAVE** — protocols/ports used only for testability and VM/Mac boundary.
  - `Unit & integration testing`: **LEAVE** — `30` V2 tests, `394` testbed tests, `790`+ backend tests, zero weakened tests.
  - `Small behaviour-preserving steps`: **LEAVE** — each fix committed separately with TDD tests first (`52595d9`, `edd90b5`, `0cba952`).


### Step 4 Plan: Post-Hoc Frozen-Model Diagnostic (Mac, Offline)
- **Purpose**: Separate "detector features cannot see this fault" from "hourly retraining under `0008` D18 absorbed unconfirmed faults".
- **Files**:
  - `backend/tests/test_v2_posthoc_diagnostic.py` (tests written first using synthetic SQLite DB and temp labels).
  - `evaluation/v2_posthoc_diagnostic.py` (read-only on a copy of `evaluation/v2_run/mendro.db` and `evaluation/v2_run/labels/`; zero changes to `backend/src/mendro/detector/`).
- **Method**: Train one frozen `ModelBundle` via `fit_bundle` (`200` trees, fixed seed, `99.0`/`99.9` percentiles, `3`-of-`5` persistence) on learning-period samples (`ts < 1796649280.0`) after `select_training_samples` exclusion. Score `SOAK_START` onward without retraining through `replay_stream`, `score_soak`, `validate_episode`, and `score_episode`.
- **Label**: Every output is labelled **`POST-HOC DIAGNOSTIC, not the live result`**.
- **Step 4 Result (`POST-HOC DIAGNOSTIC, not the live result`)**:
  - Learning window: `total=4324`, `clean=4324`, `frozen_lower=0.113418`, `frozen_upper=0.219934`.
  - Pre-episode soak (`17.18 h`): Live `ready=3 (0.1746/h)`, `opens=251 (14.6077/h)` vs Frozen `ready=2 (0.1164/h)`, `opens=491 (28.5753/h)`.
  - Episodes (Live vs Frozen): `disk_temp_files` `4/5 valid, 1 det (1 any)` vs `1/5 valid, 0 det (1 any)`; `disk_logs` `2/5 valid, 1 det (2 any)` vs `1/5 valid, 0 det (0 any)`; `memory_leak` `3/5 valid, 0 det (0 any)` vs `0/5 valid, 0 det (0 any)`; `service_down` `4/5 valid, 0 det (1 any)` vs `1/5 valid, 0 det (1 any)`; `config_error` `1/5 valid, 0 det (0 any)` vs `1/5 valid, 0 det (0 any)`.
  - Interpretation: Even with a single frozen model (no hourly retraining), the detector's current features and `99.9th` percentile did **not** detect the missed faults in blocks 1–4 (`0` additional detections, `disk_logs` dropped from `2` to `0` any-det) and doubled noise opens (`28.58/h` vs `14.61/h`), dirtying `21/25` baselines. This indicates feature/threshold visibility limits rather than retrain contamination alone.
