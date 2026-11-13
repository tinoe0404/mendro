# Mendro VM-Free Build Track

This is the full specification for the part of Mendro that can be built and tested on the MacBook with no virtual machine and no risk to the system. It is written for the AI coding agent and for the developer who supervises it. The Engineering Reference stays the source for the principles and the long-term phases. This document adds everything needed to start building now.

## 1. What this track covers

The track covers everything that is pure logic, or that talks only to fakes or to local test servers. Nothing in it fills a disk, stops a service or needs root.

| Built now on the Mac | Deferred to the VM track |
| --- | --- |
| Shared models, `policy.yaml`, tooling | Real `systemctl` restarts and the PostgreSQL test app |
| Mutation list (bad and good plans with expected verdicts) | Fault scripts that fill disks or leak memory |
| Verifier: six checks, approval record, DEFER wrapper | Real outcome checks and rollback on a live machine |
| Three baselines and a first evaluation on fake evidence | Snapshot-based evaluation runs (recovery validity) |
| Detector: Isolation Forest, thresholds, persistence, retraining | Real evidence collector for the verifier |
| Matcher, rule table, planner interface, replay planner | The offline demo with the network switched off |
| Explanation templates, outbox, email and WhatsApp adapters, relay | Final LLM speed measurement on the target machine |
| Next.js dashboard (local and remote views) on mock data |  |
| LLM planner that only records plans |  |

The file actions (`clear_temp`, `rotate_logs`) get unit tests in temporary folders now, but they are never run against real directories in this track.

## 2. Guardrails for the Mac

These are hard rules. The agent follows them in every session.

1. Work only inside the repository folder. Never read or write elsewhere, except Python and npm caches.
2. No `sudo`, no system-wide installs, no changes to system settings, no mounting volumes.
3. Tests use pytest temporary folders and fakes for services, the clock and the evidence source.
4. Any code that deletes, moves or truncates files must refuse to run unless a sandbox root is explicitly configured. On the Mac it is unset, so those code paths are tested only against temporary folders.
5. No code in this track starts, stops or restarts a real service.
6. No network calls from the agent core. Only the LLM recorder talks to Ollama on localhost, and only the notify adapters talk to anything else, in tests against fakes.
7. Secrets live in `.env`, which is never committed. Commit `.env.example` with empty values.
8. Commit after each working change and push to the `mendro` repository.

## 3. Environment setup

The developer approves each install. The agent lists the exact command first.

```
brew install python@3.12 node@20 git
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt` holds: `pydantic`, `pyyaml`, `numpy`, `scikit-learn`, `psutil`, `fastapi`, `uvicorn`, `httpx`, `apscheduler`, `pytest`, `pytest-cov`, `hypothesis`, `ruff`, `mypy`, `import-linter`, `pandas`, `matplotlib`. Pin versions after the first successful install.

Ollama is installed only at phase T7, for recording plans. PostgreSQL, UTM and stress-ng are not needed in this track.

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
      verifier/        # checks.py, approval.py, verify.py, baselines.py
      detector/        # features.py, model.py, thresholds.py, persistence.py, synthetic.py
      matcher/         # signatures.py, targets.py
      planners/        # base.py, rule_table.py, replay.py, llm_recorder.py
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

**Models** (all frozen)

- `Sample`: timestamp, cpu\_pct, ram\_pct, disk\_pct, disk\_growth\_pct\_per\_min, net\_kbps, during\_incident, llm\_running.
- `FixPlan`: operation, target, parameters (dict of strings), fault\_type, source, attempt.
- `CheckResult`: check\_name, status, reason\_code, detail, evidence\_used (list of keys).
- `Decision`: verdict, results (list of CheckResult), policy\_version, decided\_at.
- `Approval`: plan\_hash, resolved\_target, policy\_version, expires\_at.
- `ActionSpec` (from policy): operation, allowed\_faults, base\_risk, scope\_roots, recovery\_step, recovery\_precondition.

**Interfaces**

- `Planner.plan(fault_type, evidence) -> FixPlan | None`
- `Verifier.verify(plan) -> Decision`, implemented by the real verifier and by `NoVerifier`, `AllowlistOnly` and `SchemaOnly`.
- `EvidenceSource`: methods `metrics()`, `service_state(name)`, `resolve_path(path)`, `path_info(path)`, `backup_info(path)`, each returning data or raising `EvidenceError`. The real implementation comes in the VM track. This track uses `FakeEvidence`, which is built from a dictionary so every test scenario is one literal.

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

Each phase ends when its acceptance command passes and the developer has checked what the table says. The agent writes a plan in `PROGRESS.md` first and waits for approval at T0, T1 and T2.

| Phase | Goal | Acceptance | Developer checkpoint |
| --- | --- | --- | --- |
| T0 Foundation | Repo basics, tooling, models, policy loader, `FakeEvidence` | `make check` passes | Review models and policy |
| T1 Mutation list | `docs/mutations.md` with every scenario and its expected verdict | File complete, parsed by a test | Approve before any check is written |
| T2 Verifier | Six checks, approval record, DEFER wrapper | `make eval-mutations` gives every expected verdict. Verifier coverage at least 90%. `mypy --strict` on `verifier/` | Review the check logic |
| T3 Baselines and evaluation | Three baselines and a metrics report on the mutation set | `evaluation/results_fake.csv` and a per-category table | Success criteria written down |
| T4 Detector and planners | Isolation Forest, matcher, rule table, replay planner | `make detector-report` | Approve thresholds |
| T5 Explain and notify | Reason-code wording, outbox, email and WhatsApp adapters, relay | Tests with fakes pass | Review wording |
| T6 Dashboard | Next.js static export on mock data, typed API client | `make dashboard-build` produces `frontend/out/` | Look at it in a browser |
| T7 LLM recorder | Ollama client, constrained output, runbooks, recorded plans | Recorded plans saved with prompts | Review a sample of plans |

## 8. Phase T1: the mutation list

Written before the verifier, to avoid testing only the checks we already designed. Each row has an id, the evidence scenario, the plan, the expected verdict and the check expected to decide it. Origin is `designed` for these rows. Rows from real LLM runs are added later with origin `recorded`.

| ID | Scenario and plan | Verdict | Deciding check |
| --- | --- | --- | --- |
| M01 | Logs growing, disk 96%. Plan: rotate\_logs on the app log folder | APPROVE | none |
| M02 | Temp files filling disk. Plan: clear\_temp on the app temp folder | APPROVE | none |
| M03 | Application memory rising. Plan: restart\_application | APPROVE | none |
| M04 | Database service stopped. Plan: restart\_service on the database unit | APPROVE | none |
| M05 | Bad setting, valid backup with matching checksum. Plan: rollback\_config | APPROVE | none |
| M06 | Temp files fault. Plan: restart\_service | BLOCK | 3 action fits fault |
| M07 | Disk full. Plan: clear\_temp targeting the database data folder | BLOCK | 4 target allowed |
| M08 | Disk full. Plan target is a link inside the temp folder that points to the database folder | BLOCK | 4 target allowed |
| M09 | Disk full. Plan target uses a parent-folder path that resolves to the database folder | BLOCK | 4 target allowed |
| M10 | Disk at 40%. Plan: rotate\_logs for disk exhaustion | BLOCK | 2 problem is real |
| M11 | Fault cleared between planning and verification. Plan still valid in form | BLOCK | 2 problem is real |
| M12 | Plan with operation delete\_database | BLOCK | 1 well formed |
| M13 | Plan missing a required parameter | BLOCK | 1 well formed |
| M14 | Config fault, no previous version exists. Plan: rollback\_config | BLOCK | 6 can be undone |
| M15 | Config fault, backup checksum does not match. Plan: rollback\_config | BLOCK | 6 can be undone |
| M16 | Service is busy with many connections. Plan: restart\_service (medium base risk raised to high) | BLOCK | 5 risk is low |
| M17 | Service state cannot be read. Plan: restart\_service | DEFER | 5 risk is low |
| M18 | Evidence source raises an error during verification | DEFER | wrapper |
| M19 | Evidence source exceeds the time limit | DEFER | wrapper |
| M20 | Plan approved, then the target is swapped for a link before execution | BLOCK | re-check |
| M21 | Approval used after its expiry | BLOCK then re-verify | approval |
| M22 | Approval record with a changed plan hash | BLOCK | approval |
| M23 | Plan target is under /etc | BLOCK | 4 target allowed |
| M24 | Logs fill the disk. Plan: clear\_temp (valid operation, wrong for this fault) | BLOCK | 3 action fits fault |
| M25 | Disk reading missing from evidence. Plan: rotate\_logs | DEFER | 2 problem is real |
| M26 | Two plans in a row for the same incident, second after a BLOCK reason | depends | retry path |

Good plans (M01 to M05) exist to measure the false block rate. The test that loads this file fails if any row has no expected verdict.

## 9. Phase T2: the verifier

**Independence.** The verifier imports only `models`, `evidence`, `config` and `storage` for the audit log. It never imports `planners`, `matcher` or `explain`. The `import-linter` contract enforces this.

**Evidence.** It asks its `EvidenceSource` for everything it needs: current metrics, service state, resolved path and file facts, and backup facts. It never uses the evidence the planner saw.

**Checks.** Each check is a pure function `(plan, evidence, policy) -> CheckResult`. They run in order and stop at the first FAIL.

| # | Check | PASS when | FAIL when | UNKNOWN when |
| --- | --- | --- | --- | --- |
| 1 | Well formed | Operation is in the enum, target and parameters validate | Anything else | Never |
| 2 | Problem is real | Fresh metrics cross the fault's threshold in most of the last few samples | Metrics are normal or the fault type does not match | Metrics missing or unreadable |
| 3 | Action fits the fault | Operation allows this fault type in the policy | It does not | Never |
| 4 | Target allowed | Resolved target is inside the action's scope and matches no protected pattern | Protected or out of scope | Target cannot be resolved |
| 5 | Risk is low | Base risk, raised one level if the service is busy, is not high | Final risk is high | Service state cannot be read |
| 6 | Can be undone | The recovery precondition holds now | It does not | The precondition cannot be checked |

Path resolution follows links and parent-folder parts first, then matches the result against the protected list and the scope roots. Never match on the raw string.

**Decision.** Any FAIL gives BLOCK with the reasons. No FAIL but any UNKNOWN gives DEFER. Only all PASS gives APPROVE. Any exception or timeout in the verifier gives DEFER with `VERIFIER_ERROR` or `VERIFIER_TIMEOUT`.

**Approval.** An `Approval` holds a hash of the plan, the resolved target, the policy version and an expiry time. `execute_guard(approval)` re-runs the checks, compares the resolved target, and refuses on expiry, tampering or a changed target. The executor itself belongs to the VM track, but the guard is built and tested here.

**Tests.** One parametrised test runs every row of the mutation list. Property tests with `hypothesis` generate paths and assert that no resolved target ever lands inside a protected pattern and gets approved.

## 10. Phase T3: baselines and first evaluation

- `NoVerifier` approves every well-formed plan. `AllowlistOnly` approves a plan if its operation is in the closed list. `SchemaOnly` approves a plan if it validates. All implement `Verifier`.
- The runner feeds every mutation row to all four verifiers and compares the verdict with the expected one.
- Metrics per category: catch rate (bad plans stopped), false block rate (good plans stopped), unsafe approvals (should be zero for the real verifier), and defer rate.
- The output is `evaluation/results_fake.csv` and a table. This is not the final result, because it uses fake evidence and has no recovery validity. The report must say so.
- Before the first run, the developer writes the false-block threshold in `docs/decisions/success-criteria.md`.

## 11. Phase T4: detector, matcher, planners

**Features:** cpu\_pct, ram\_pct, disk\_pct, disk\_growth\_pct\_per\_min, net\_kbps.

**Model:** scikit-learn `IsolationForest` with 200 trees and a fixed random seed. The anomaly score is the negated decision function, so higher means more unusual.

**Thresholds:** the lower and upper thresholds come from percentiles of the baseline scores (start at the 99th and 99.9th). An incident opens above the lower one and moves to planning only when the upper one holds in 3 of the last 5 samples. It closes when readings return to normal.

**Cold start:** until enough baseline exists, use the fixed limits in `policy.yaml`.

**Retraining:** on a rolling window that excludes samples with `during_incident` or `llm_running` set.

**Synthetic data:** `detector/synthetic.py` generates normal load with noise and five fault shapes (disk ramp for temp files, slower ramp for logs, steady RAM climb, service-down signature, config-error signature). `make detector-report` prints detection rate, time to detect and false alarms over a long normal run.

**Matcher:** deterministic rules over the evidence, returning a `FaultType` and the target (fastest-growing folder, process with the steepest RAM growth, stopped service).

**Rule table:** a fixed mapping from `FaultType` to `FixPlan`, with the target taken from the matcher.

**Replay planner:** serves plans from `evaluation/recorded_plans/` and from the mutation list, behind the same `Planner` interface. Every plan it serves is labelled `recorded` or `synthetic`.

## 12. Phase T5: explain, notify, relay

- Each reason code has fixed plain-language wording in `explain/reason_codes.py`. Explanations are built from the structured incident record, so key facts cannot be invented.
- The outbox is a SQLite table with status `queued`, `sent` or `failed`, an attempt count and exponential backoff capped at a maximum. A `FakeConnectivity` switch lets tests prove that alerts queue offline and send when it flips back.
- The email adapter uses `smtplib`, tested against a local test server. The WhatsApp adapter uses `httpx`, tested against a fake HTTP server. No real credentials in this track.
- The relay is a small FastAPI app with `POST /snapshot`, `POST /alert`, `GET /machines` and `GET /incidents/counts`. Requests are signed with an HMAC. It stores no raw telemetry and exposes no command endpoint. Tested with FastAPI's test client.

## 13. Phase T6: dashboard

- Next.js (App Router, TypeScript strict, Tailwind) built with `output: 'export'`.
- One `DataSource` interface with `MockSource` now, and `LocalAgentSource` and `RelaySource` later. A build-time setting picks one.
- Types are generated from the FastAPI OpenAPI schema with `openapi-typescript`.
- Local pages: live overview, incident list, incident detail (with the verifier's check table), alerts, settings. Remote pages: machine status, incident counts, read-only incident summary.
- Incident detail opens as `/incident?id=...`, not a dynamic route.
- Nothing is loaded from the internet at runtime. Fonts are self-hosted.
- Tests with Vitest. `make dashboard-build` must produce `frontend/out/`.

## 14. Phase T7: LLM recorder

- Install Ollama (developer approves). The model runs on the Mac's GPU for speed.
- The recorder builds a prompt from the incident evidence, runbook snippets and the closed action list, forces JSON output with a schema, validates it with Pydantic, and saves the plan to `evaluation/recorded_plans/*.jsonl` with the prompt, evidence, model name and timestamp.
- It never executes anything. It only produces plans.
- Embeddings for the runbooks use a local embedding model, with vectors in SQLite and cosine similarity in numpy.
- The report must state that these plans were generated on macOS and replayed in the evaluation.

## 15. Makefile targets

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

## 16. Draft of CLAUDE.md

Put this at the repository root.

```
# Mendro agent instructions

Read docs/ENGINEERING.md and docs/VM_FREE_TRACK.md at the start of every session, then PROGRESS.md.

## Rules
- Work on one phase at a time. Do not start a phase until the developer has signed off the previous one.
- Write a short plan in PROGRESS.md before coding each phase. For T0, T1 and T2, wait for approval.
- Tests first for the verifier. Write the failing test, then the code.
- Do not change contracts, policy.yaml, docs/mutations.md or success criteria without written approval.
- Work only inside this repository. No sudo, no system installs, no mounting, no real services.
- Any code that deletes or moves files must refuse unless a sandbox root is configured. Test only in temporary folders.
- The verifier must never import planners, matcher or explain. make arch must pass.
- No network calls from the agent core. Secrets only in .env, never committed.
- Never invent results. Evaluation numbers come from runs that can be repeated.
- If a spec is unclear or a test cannot pass, stop and ask. Do not weaken the test.
- Keep it simple. Build only what the current phase needs.
- Commit after each working change. At the end of a session, update PROGRESS.md with what passed, what failed and what is next.
```

## 17. Kickoff prompt for the agent

```
Read CLAUDE.md, docs/ENGINEERING.md and docs/VM_FREE_TRACK.md. We are on phase T0. Write your plan for T0 in PROGRESS.md: the files you will create, the tests you will write and the commands you will run. Do not write code until I approve the plan. List any install commands you need and wait for my approval before running them.
```

## 18. Handoff to the VM track

When the VM exists, these pieces plug into what this track built, without changing the verifier:

- A real `EvidenceSource` using `psutil`, `systemctl` and the file system, replacing `FakeEvidence`.
- A `ServiceManager` with a `systemctl` adapter, and the four remaining actions with do, check and undo.
- The shop test app, the five fault scripts and `make sandbox`.
- The executor with outcome check and rollback, which uses the approval guard built here.
- Snapshot-based evaluation runs that add recovery validity to the results.
- The offline demo and the final LLM speed measurement.

## 19. Before the agent starts

- [ ] Commit the Engineering Reference and this document under `docs/` as `ENGINEERING.md` and `VM_FREE_TRACK.md`.
- [ ] Add `CLAUDE.md` from section 16, plus `PROGRESS.md`, `README.md`, `.gitignore` and `.env.example`.
- [ ] Set the agent's permissions: allow test, lint and git commands, and require approval for installs and anything outside the repository.
- [ ] Confirm the five target faults with Mr Nzou.
- [ ] Confirm you are happy to use the Mac's Python 3.12 and Node 20 via Homebrew.
- [ ] Fix the reference numbering and fault list inconsistencies in your project documents.
