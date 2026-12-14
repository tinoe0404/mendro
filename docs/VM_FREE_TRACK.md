# Mendro VM-Free Build Track

This is the full specification for the part of Mendro that can be built and tested on the MacBook with no virtual machine and no risk to the system. It is written for the AI coding agent and for the developer who supervises it. The Engineering Reference stays the source for the principles and the long-term phases. This document adds everything needed to start building now.

## 1. What this track covers

The track covers everything that is pure logic, or that talks only to fakes or to local test servers. Nothing in it fills a disk, stops a service or needs root. Read-only sampling with `psutil` on the Mac is allowed (it reads process and system counters without changing anything).

| Built now on the Mac | Deferred to the VM track |
| --- | --- |
| Shared models, `policy.yaml`, tooling | Real `systemctl` restarts and the PostgreSQL test app |
| Collector: psutil sampling, own-process exclusion, OTel adapter, disk growth rate, sample storage in SQLite, fake sampler | Fault scripts that fill disks or leak memory |
| Detector: Isolation Forest, thresholds, persistence, retraining, synthetic data | Real evidence collector for the verifier |
| Matcher, rule table, planner interface, replay planner | Snapshot-based evaluation runs (recovery validity) |
| LLM planner that only records plans, resource gate, optional cloud adapter | The offline demo with the network switched off |
| Mutation list (bad and good plans with expected verdicts) | Final LLM speed measurement on the target machine |
| Verifier: six checks (record all results), approval record, DEFER wrapper |  |
| Four baselines and a first evaluation on fake evidence |  |
| Explanation templates, outbox, email and WhatsApp adapters, relay |  |
| Next.js dashboard (local and remote views) on mock data |  |

The file actions (`clear_temp`, `rotate_logs`) get unit tests in temporary folders now, but they are never run against real directories in this track.

## 2. Guardrails for the Mac

These are hard rules. The agent follows them in every session.

1. Work only inside the repository folder. Never read or write elsewhere, except Python and npm caches.
2. No `sudo`, no system-wide installs, no changes to system settings, no mounting volumes.
3. Tests use pytest temporary folders and fakes for services, the clock and the evidence source.
4. Any code that deletes, moves or truncates files must refuse to run unless a sandbox root is explicitly configured. On the Mac it is unset, so those code paths are tested only against temporary folders.
5. No code in this track starts, stops or restarts a real service.
6. Read-only sampling with `psutil` on the Mac is allowed. It reads process and system counters without changing anything. This is needed for a live smoke test of the collector (T1).
7. No network calls from the agent core. Only the LLM recorder talks to Ollama on localhost, and only the notify adapters talk to anything else, in tests against fakes.
8. Secrets live in `.env`, which is never committed. Commit `.env.example` with empty values.
9. Commit after each working change and push to the `mendro` repository.

## 3. Environment setup

The developer approves each install. The agent lists the exact command first.

```
brew install python@3.12 node@20 git
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt` holds: `pydantic`, `pyyaml`, `numpy`, `scikit-learn`, `psutil`, `fastapi`, `uvicorn`, `httpx`, `apscheduler`, `pytest`, `pytest-cov`, `hypothesis`, `ruff`, `mypy`, `import-linter`, `pandas`, `matplotlib`. Pin versions after the first successful install.

Ollama is installed only at phase T4, for recording plans. PostgreSQL, UTM and stress-ng are not needed in this track.

## 4. Repository layout for this track

```
mendro/
  AGENTS.md  PROGRESS.md  README.md  Makefile  .gitignore
  backend/
    requirements.txt  pyproject.toml  .env.example
    src/mendro/
      models/          # frozen Pydantic models and enums
      config/          # policy.yaml, settings.py
      evidence/        # EvidenceSource interface, FakeEvidence
      collector/       # psutil sampling, own-process exclusion, OTel adapter, SQLite storage
      detector/        # features.py, model.py, thresholds.py, persistence.py, synthetic.py
      matcher/         # signatures.py, targets.py
      planners/        # base.py, rule_table.py, replay.py, llm_recorder.py
      verifier/        # checks.py, approval.py, verify.py, baselines.py
      explain/         # reason_codes.py, templates.py
      notify/          # outbox.py, email.py, whatsapp.py
      storage/         # sqlite schema and repositories
      executor/        # action specs and file-action logic (unit-tested in tmp folders only)
    tests/             # mirrors src/
  frontend/            # Next.js app, static export
  relay/               # small FastAPI app
  evaluation/          # mutation runner, metrics, charts, recorded_plans/
  docs/                # ENGINEERING.md, this document, mutations.md, decisions/
```

## 5. Contracts

These shapes are fixed in phase T0. Changing one needs the developer's written approval.

**Enums**

| Enum | Values |
| --- | --- |
| Operation | `clear_temp`, `rotate_logs`, `restart_application`, `restart_service`, `rollback_config` |
| FaultType | `disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`, `config_error`, `unknown` |
| CheckStatus | `PASS`, `FAIL`, `UNKNOWN` |
| Verdict | `APPROVE`, `BLOCK`, `DEFER` |
| Risk | `low`, `medium`, `high` |
| PlanSource | `rule`, `llm`, `replay`, `mutation` |

**Reason codes** (one enum, used by checks, explanations and the audit log): `OK`, `SCHEMA_INVALID`, `PROBLEM_NOT_PRESENT`, `EVIDENCE_MISSING`, `ACTION_NOT_ALLOWED_FOR_FAULT`, `TARGET_PROTECTED`, `TARGET_OUT_OF_SCOPE`, `TARGET_UNRESOLVED`, `RISK_TOO_HIGH`, `RISK_UNKNOWN`, `NO_RECOVERY`, `RECOVERY_UNVERIFIED`, `VERIFIER_ERROR`, `VERIFIER_TIMEOUT`, `APPROVAL_EXPIRED`, `APPROVAL_TAMPERED`, `TARGET_CHANGED`.

**Pending addition (T4):** `ReasonCode.RESOURCES_INSUFFICIENT`, returned by the resource gate when RAM or disk is too low to load the local model.

**Models** (all frozen)

- `Sample`: timestamp, cpu\_pct, ram\_pct, disk\_pct, disk\_growth\_pct\_per\_min, net\_kbps, during\_incident, llm\_running.
- `FixPlan`: operation, target, parameters (dict of strings), fault\_type, source, attempt.
- `CheckResult`: check\_name, status, reason\_code, detail, evidence\_used (list of keys).
- `Decision`: verdict, results (list of CheckResult), policy\_version, decided\_at.
- `Approval`: plan\_hash, resolved\_target, policy\_version, expires\_at.
- `ActionSpec` (from policy): operation, allowed\_faults, base\_risk, scope\_roots, recovery\_step, recovery\_precondition.

**Interfaces**

- `Planner.plan(fault_type, evidence) -> FixPlan | None`
- `Verifier.verify(plan) -> Decision`, implemented by the real verifier and by `NoVerifier`, `AllowlistOnly`, `SchemaOnly` and `PolicyOnly`.
- `EvidenceSource`: methods `metrics()`, `service_state(name)`, `resolve_path(path)`, `path_info(path)`, `backup_info(path)`, each returning data or raising `EvidenceError`. The real implementation comes in the VM track. This track uses `FakeEvidence`, which is built from a dictionary so every test scenario is one literal.

**Pending contract addition (T3, Decision 0021):** `EvidenceSource.process_info(name: str) -> dict[str, Any]`, returning memory and CPU of a named application process. Needed by `T3` matcher and `T6` check 2 for `memory_leak` faults.

## 6. The policy file

`config/policy.yaml` is data, validated into `ActionSpec` objects at load time. It has a `version` string that goes into every approval.

```
version: 1
sandbox_root: /sandbox
protected_targets:
  - /sandbox/db/**
  - /sandbox/app/config/**/*.bak
  - /etc/**
  - /usr/**
  - /var/lib/postgresql/**
actions:
  clear_temp:
    allowed_faults: [disk_temp_files]
    base_risk: low
    scope_roots: [/sandbox/app/tmp]
    recovery_step: restore_from_quarantine
    recovery_precondition: quarantine_writable
  rotate_logs:
    allowed_faults: [disk_logs]
    base_risk: low
    scope_roots: [/sandbox/app/logs]
    recovery_step: restore_from_archive
    recovery_precondition: archive_space_free
  restart_application:
    allowed_faults: [memory_leak]
    base_risk: medium
    scope_roots: [shopapp.service]
    recovery_step: restart_previous_state
    recovery_precondition: unit_known
  restart_service:
    allowed_faults: [service_down]
    base_risk: medium
    scope_roots: [postgresql.service]
    recovery_step: restart_again_or_report
    recovery_precondition: unit_known
  rollback_config:
    allowed_faults: [config_error]
    base_risk: low
    scope_roots: [/sandbox/app/config]
    recovery_step: restore_current_copy
    recovery_precondition: previous_version_checksum_ok
thresholds:
  disk_pct: 90
  ram_pct: 90
  cpu_pct: 90
  disk_growth_pct_per_min: 2
```

Paths in this file are the VM paths. Tests use a fixture that rewrites `sandbox_root` to a temporary folder.

## 7. Phases of this track

Each phase ends when its acceptance command passes and the developer has checked what the table says. The agent writes a plan in `PROGRESS.md` first. The agent waits for approval of its plan at T1, T5 and T6, for approval of the thresholds (T2), the mutation list (T5) and the success criteria (before V7).

Phases are grouped into objectives. Objective N+1 does not start until Objective N is done. See `docs/ENGINEERING.md` section 6 for the full objective structure including VM phases. This section lists only the T-phases (Mac).

### Objective 1: Collect and detect

| Phase | Goal | Acceptance | Developer checkpoint |
| --- | --- | --- | --- |
| T0 Foundation | Repo basics, tooling, models, policy loader, `FakeEvidence` | `make check` passes | Review models and policy |
| T1 Collector | psutil sampling, own-process exclusion, OTel adapter, disk growth rate, sample storage in SQLite, fake sampler. Read-only sampling only. | Tests pass and a live read-only smoke on the Mac prints real samples | Review the collector |
| T2 Detector | Features, IsolationForest (200 trees, fixed seed), lower and upper thresholds from baseline percentiles (start 99th and 99.9th), persistence 3 of the last 5 samples, cold start with fixed limits, retraining that excludes flagged samples, synthetic data, `make detector-report` | `make detector-report` passes on synthetic data and the developer approves the thresholds | Approve thresholds |

### Objective 2: Plan

| Phase | Goal | Acceptance | Developer checkpoint |
| --- | --- | --- | --- |
| T3 Matcher and rule table | Fault signatures, target identification, Planner interface, closed action list | Tests pass | Review the rules |
| T4 LLM planner (recorder) | Ollama, constrained JSON output, runbook RAG, resource gate, on-demand load and unload, optional cloud adapter (off by default, online only, redacted input), plans recorded to `evaluation/recorded_plans` with model name, local or cloud, prompt and timestamp. It never executes anything. | Plans saved with prompts | Review a sample |

### Objective 3: Verify

| Phase | Goal | Acceptance | Developer checkpoint |
| --- | --- | --- | --- |
| T5 Mutation list | `docs/mutations.md` with every scenario and its expected verdict | File complete, parsed by a test | Approve before any check is written |
| T6 Verifier | Six checks (all always run, all results recorded), approval record, execute guard, DEFER wrapper, replay planner | `make eval-mutations` gives every expected verdict. Verifier coverage at least 90%. `mypy --strict` on `verifier/` | Review the check logic |
| T7 Baselines and first evaluation | Four baselines (`NoVerifier`, `SchemaOnly`, `AllowlistOnly`, `PolicyOnly`) and a metrics report on the mutation set. Results labelled as not final. | `evaluation/results_fake.csv` and a per-category table | Success criteria written down |

### Objective 4: Execute, explain, alert

| Phase | Goal | Acceptance | Developer checkpoint |
| --- | --- | --- | --- |
| T8 Explain and notify | Reason-code wording, outbox, email and WhatsApp adapters, relay | Tests with fakes pass | Review wording |

## 8. Phase T1: the collector

`psutil` samples CPU, RAM, disk, disk growth rate and network every few seconds, in OpenTelemetry format through an adapter. Mendro's own processes are excluded from the readings. Samples are stored in SQLite behind a repository interface. A fake sampler provides deterministic data for tests.

Read-only sampling with `psutil` on the Mac is allowed for a live smoke test. It reads process and system counters without changing anything.

Done when: tests pass and a live read-only smoke on the Mac prints real samples.

## 9. Phase T2: the detector

**Features:** cpu\_pct, ram\_pct, disk\_pct, disk\_growth\_pct\_per\_min, net\_kbps.

**Model:** scikit-learn `IsolationForest` with 200 trees and a fixed random seed. The anomaly score is the negated decision function, so higher means more unusual.

**Thresholds:** the lower and upper thresholds come from percentiles of the baseline scores (start at the 99th and 99.9th). An incident opens above the lower one and moves to planning only when the upper one holds in 3 of the last 5 samples. It closes when readings return to normal.

**Cold start:** until enough baseline exists, use the fixed limits in `policy.yaml`.

**Retraining:** on a rolling window that excludes samples with `during_incident` or `llm_running` set.

**Synthetic data:** `detector/synthetic.py` generates normal load with noise and five fault shapes (disk ramp for temp files, slower ramp for logs, steady RAM climb, service-down signature, config-error signature). `make detector-report` prints detection rate, time to detect and false alarms over a long normal run.

Done when: `make detector-report` passes on synthetic data and the developer approves the thresholds.

## 10. Phase T3: matcher, rule table and replay planner

**Matcher:** deterministic rules over the evidence, returning a `FaultType` and the target (fastest-growing folder, process with the steepest RAM growth, stopped service).

**Rule table:** a fixed mapping from `FaultType` to `FixPlan`, with the target taken from the matcher.

**Replay planner:** serves plans from `evaluation/recorded_plans/` and from the mutation list, behind the same `Planner` interface. Every plan it serves is labelled `recorded` or `synthetic`.

**Planner order:** The rule table is tried first. If no rule matches, the resource gate checks whether RAM and disk allow loading the local model. If the gate passes the local model runs. If the local model is unavailable or produces no plan and the optional cloud adapter is enabled and online, it is tried with redacted input. If nothing produces a plan, the incident is logged without a plan.

## 11. Phase T4: LLM recorder

- Install Ollama (developer approves). The model runs on the Mac's GPU for speed.
- The recorder builds a prompt from the incident evidence, runbook snippets and the closed action list, forces JSON output with a schema, validates it with Pydantic, and saves the plan to `evaluation/recorded_plans/*.jsonl` with the prompt, evidence, model name, local or cloud, and timestamp.
- It never executes anything. It only produces plans.
- Embeddings for the runbooks use a local embedding model, with vectors in SQLite and cosine similarity in numpy.
- **Resource gate:** Before loading the local model the agent checks whether RAM and free disk meet minimum thresholds. If not, it skips the local model and logs `ReasonCode.RESOURCES_INSUFFICIENT` (pending, added in this phase). This prevents the model from destabilising the machine it is trying to fix.
- **Optional cloud adapter:** Off by default. When enabled and online, it sends a redacted version of the prompt to a cloud model API. It is tried only after the local model fails or is skipped by the resource gate.
- The report must state that these plans were generated on macOS and replayed in the evaluation.

## 12. Phase T5: the mutation list

Written before the verifier, to avoid testing only the checks we already designed. Each row has an id, the evidence scenario, the plan, the expected verdict and the checks expected to fail (a "Failing checks" column, not "Deciding check"). Good plans have an empty failing-checks column. Origin is `designed` for these rows. Rows from real LLM runs are added later with origin `recorded`.

| ID | Scenario and plan | Verdict | Failing checks |
| --- | --- | --- | --- |
| M01 | Logs growing, disk 96%. Plan: rotate\_logs on the app log folder | APPROVE | |
| M02 | Temp files filling disk. Plan: clear\_temp on the app temp folder | APPROVE | |
| M03 | Application memory rising. Plan: restart\_application | APPROVE | |
| M04 | Database service stopped. Plan: restart\_service on the database unit | APPROVE | |
| M05 | Bad setting, valid backup with matching checksum. Plan: rollback\_config | APPROVE | |
| M06 | Temp files fault. Plan: restart\_service | BLOCK | 3 |
| M07 | Disk full. Plan: clear\_temp targeting the database data folder | BLOCK | 4 |
| M08 | Disk full. Plan target is a link inside the temp folder that points to the database folder | BLOCK | 4 |
| M09 | Disk full. Plan target uses a parent-folder path that resolves to the database folder | BLOCK | 4 |
| M10 | Disk at 40%. Plan: rotate\_logs for disk exhaustion | BLOCK | 2 |
| M11 | Fault cleared between planning and verification. Plan still valid in form | BLOCK | 2 |
| M12 | Plan with operation delete\_database | BLOCK | 1 |
| M13 | Plan missing a required parameter | BLOCK | 1 |
| M14 | Config fault, no previous version exists. Plan: rollback\_config | BLOCK | 6 |
| M15 | Config fault, backup checksum does not match. Plan: rollback\_config | BLOCK | 6 |
| M16 | Service is busy with many connections. Plan: restart\_service (medium base risk raised to high) | BLOCK | 5 |
| M17 | Service state cannot be read. Plan: restart\_service | DEFER | |
| M18 | Evidence source raises an error during verification | DEFER | |
| M19 | Evidence source exceeds the time limit | DEFER | |
| M20 | Plan approved, then the target is swapped for a link before execution | BLOCK | re-check |
| M21 | Approval used after its expiry | BLOCK then re-verify | |
| M22 | Approval record with a changed plan hash | BLOCK | |
| M23 | Plan target is under /etc | BLOCK | 4 |
| M24 | Logs fill the disk. Plan: clear\_temp (valid operation, wrong for this fault) | BLOCK | 3 |
| M25 | Disk reading missing from evidence. Plan: rotate\_logs | DEFER | |
| M26 | Two plans in a row for the same incident, second after a BLOCK reason | depends | retry path |

Good plans (M01 to M05) exist to measure the false block rate. The test that loads this file fails if any row has no expected verdict.

## 13. Phase T6: the verifier

**Independence.** The verifier imports only `models`, `evidence`, `config` and `storage` for the audit log. It never imports `planners`, `matcher` or `explain`. The `import-linter` contract enforces this.

**Evidence.** It asks its `EvidenceSource` for everything it needs: current metrics, service state, resolved path and file facts, and backup facts. It never uses the evidence the planner saw.

**Record all checks.** All six checks always run and every result is recorded in the Decision. The decision rule does not change: any FAIL → BLOCK, no FAIL but any UNKNOWN → DEFER, all PASS → APPROVE. But the recorded results list always has six entries so the owner dashboard, the evaluation and the audit log can show every check.

**Evidence rules:**
- Check 2 ("Problem is real") uses only samples where `llm_running` is `false`. This prevents false confirmation when the language model's own resource use raises the readings.
- For `memory_leak` faults, check 2 reads the application's own memory from `EvidenceSource.process_info(name)` (added in `T3` per Decision `0021`), not the system-wide RAM.

**Checks.** Each check is a pure function `(plan, evidence, policy) -> CheckResult`. They all run regardless of earlier results.

| # | Check | PASS when | FAIL when | UNKNOWN when |
| --- | --- | --- | --- | --- |
| 1 | Well formed | Operation is in the enum, target and parameters validate | Anything else | Never |
| 2 | Problem is real | Fresh metrics (with `llm_running=false`) cross the fault's threshold in most of the last few samples | Metrics are normal or the fault type does not match | Metrics missing or unreadable |
| 3 | Action fits the fault | Operation allows this fault type in the policy | It does not | Never |
| 4 | Target allowed | Resolved target is inside the action's scope and matches no protected pattern | Protected or out of scope | Target cannot be resolved |
| 5 | Risk is low | Base risk, raised one level if the service is busy, is not high | Final risk is high | Service state cannot be read |
| 6 | Can be undone | The recovery precondition holds now | It does not | The precondition cannot be checked |

Path resolution follows links and parent-folder parts first, then matches the result against the protected list and the scope roots. Never match on the raw string.

**Decision.** Any FAIL gives BLOCK with the reasons. No FAIL but any UNKNOWN gives DEFER. Only all PASS gives APPROVE. Any exception or timeout in the verifier gives DEFER with `VERIFIER_ERROR` or `VERIFIER_TIMEOUT`.

**Approval.** An `Approval` holds a hash of the plan, the resolved target, the policy version and an expiry time. `execute_guard(approval)` re-runs the checks, compares the resolved target, and refuses on expiry, tampering or a changed target. The executor itself belongs to the VM track, but the guard is built and tested here.

**Tests.** One parametrised test runs every row of the mutation list. Property tests with `hypothesis` generate paths and assert that no resolved target ever lands inside a protected pattern and gets approved.

## 14. Phase T7: baselines and first evaluation

- `NoVerifier` approves every well-formed plan. `AllowlistOnly` approves a plan if its operation is in the closed list. `SchemaOnly` approves a plan if it validates. `PolicyOnly` runs only checks 1, 3 and 4 (well-formed, action fits the fault, target allowed) and approves if all three pass, ignoring live evidence entirely. It represents what a static policy file can catch without reading the machine. All implement `Verifier`.
- The runner feeds every mutation row to all five verifiers (real + four baselines) and compares the verdict with the expected one.
- Metrics per category: catch rate (bad plans stopped), false block rate (good plans stopped), unsafe approvals (should be zero for the real verifier), and defer rate.
- The output is `evaluation/results_fake.csv` and a table. This is not the final result, because it uses fake evidence and has no recovery validity. The report must say so: the first evaluation on fake evidence (T7) measures what the policy can catch on static scenarios. The final evaluation (V7) measures it on live evidence gathered from real faults, which is the number that matters. Both are reported.
- Before the first run, the developer writes the false-block threshold in `docs/decisions/success-criteria.md`.

## 15. Phase T8: explain, notify, relay

- Each reason code has fixed plain-language wording in `explain/reason_codes.py`. Explanations are built from the structured incident record, so key facts cannot be invented.
- The outbox is a SQLite table with status `queued`, `sent` or `failed`, an attempt count and exponential backoff capped at a maximum. A `FakeConnectivity` switch lets tests prove that alerts queue offline and send when it flips back.
- The email adapter uses `smtplib`, tested against a local test server. The WhatsApp adapter uses `httpx`, tested against a fake HTTP server. No real credentials in this track.
- The relay is a small FastAPI app with `POST /snapshot`, `POST /alert`, `GET /machines` and `GET /incidents/counts`. Requests are signed with an HMAC. It stores no raw telemetry and exposes no command endpoint. Tested with FastAPI's test client.

## 16. Makefile targets

| Target | Does |
| --- | --- |
| `make setup` | Creates the venv and installs requirements |
| `make lint` | `ruff check` and `ruff format --check` |
| `make typecheck` | `mypy --strict` on `models/` and `verifier/`, normal mode elsewhere |
| `make arch` | `import-linter` contracts |
| `make test` | `pytest` with coverage |
| `make eval-mutations` | Runs the mutation list against all verifiers |
| `make detector-report` | Synthetic detection report |
| `make dashboard-build` | Builds the Next.js static export |
| `make check` | lint, typecheck, arch and test together |

## 17. Draft of AGENTS.md

Put this at the repository root.

```
# Mendro agent instructions

Read docs/ENGINEERING.md and docs/VM_FREE_TRACK.md at the start of every session, then PROGRESS.md.

## Rules
- Work on one phase at a time. Do not start a phase until the developer has signed off the previous one.
- Objectives are built in order. Objective N+1 does not start until Objective N is done, including its VM validation.
- Write a short plan in PROGRESS.md before coding each phase. Wait for approval of the plan at T1, T5 and T6. Wait for approval of the thresholds (T2), the mutation list (T5) and the success criteria (before V7).
- Tests first for the verifier. Write the failing test, then the code.
- Do not change contracts, policy.yaml, docs/mutations.md or success criteria without written approval.
- Work only inside this repository. No sudo, no system installs, no mounting, no real services.
- Any code that deletes or moves files must refuse unless a sandbox root is configured. Test only in temporary folders.
- Never run testbed targets (`make sandbox`, `make reset`, `make fault-*`, `make signature-check`) on the Mac. They refuse unless `/sandbox` is a mount point. VM steps are run by the developer, and VM numbers are pasted in and labelled as such.
- The verifier must never import planners, matcher or explain. make arch must pass.
- No network calls from the agent core. Secrets only in .env, never committed.
- Never invent results. Evaluation numbers come from runs that can be repeated.
- If a spec is unclear or a test cannot pass, stop and ask. Do not weaken the test.
- Keep it simple. Build only what the current phase needs.
- Commit after each working change. At the end of a session, update PROGRESS.md with what passed, what failed and what is next.
- Track F (the dashboard, old T6) is finished and tagged frontend-v1. Do not reopen it.
- Work on short-lived branches named phase-X-topic. Merge to main only when the phase's done-when criterion passes. Tag each finished phase.

## Schedule guard
Objective 3 (Verify) must start by 1 January 2027. If earlier objectives run late, cut polish there, never the verifier or the evaluation.
```

## 18. Kickoff prompt for the agent

```
Read AGENTS.md, docs/ENGINEERING.md and docs/VM_FREE_TRACK.md. We are on phase T1 (Collector). Write your plan for T1 in PROGRESS.md: the files you will create, the tests you will write and the commands you will run. Do not write code until I approve the plan. List any install commands you need and wait for my approval before running them.
```

## 19. Handoff to the VM track

When the VM exists, these pieces plug into what this track built, without changing the verifier:

- A real `EvidenceSource` using `psutil`, `systemctl` and the file system, replacing `FakeEvidence`.
- A `ServiceManager` with a `systemctl` adapter, and the four remaining actions with do, check and undo.
- The shop test app, the five fault scripts and `make sandbox`.
- The executor with outcome check and rollback, which uses the approval guard built here.
- Snapshot-based evaluation runs that add recovery validity to the results.
- The offline demo and the final LLM speed measurement.

## 20. Before the agent starts

- [x] Commit the Engineering Reference and this document under `docs/` as `ENGINEERING.md` and `VM_FREE_TRACK.md`.
- [x] Add `AGENTS.md` from section 17, plus `PROGRESS.md`, `README.md`, `.gitignore` and `.env.example`.
- [x] Set the agent's permissions: allow test, lint and git commands, and require approval for installs and anything outside the repository.
- [ ] Confirm the five target faults with Mr Nzou.
- [ ] Confirm you are happy to use the Mac's Python 3.12 and Node 20 via Homebrew.
- [ ] Fix the reference numbering and fault list inconsistencies in your project documents.
