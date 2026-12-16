# Mendro: End-to-End Engineering Reference

Single source of truth for building Mendro from the first commit to the final demo. Its main reader is an AI coding agent working in this repository, supervised by the developer. The detailed spec for the work that can be done on the MacBook without a VM is in `docs/VM_FREE_TRACK.md`. This file covers the whole project and links the two tracks together.

If a decision changes, edit this file first, then the code, and record the reason in `docs/decisions/`.

---

## 1. What we are building

Mendro is a self-healing system for one small business computer. Everything safety-critical runs on the machine and keeps working with no internet:

1. An **Isolation Forest** trained on the machine's own normal behaviour flags unusual readings.
2. A **rule table** plans the fix for known faults. A **quantized local language model with RAG** plans it for unknown faults. Both choose only from a closed list of five reversible actions.
3. An **independent rule-based verifier** re-reads the machine's live state and returns `APPROVE`, `BLOCK` or `DEFER` before anything runs. This is the core contribution of the project.
4. Approved fixes run with an **outcome check and automatic rollback**.
5. The owner gets a **plain-language explanation** on a local dashboard, plus WhatsApp and email alerts when a connection allows. A small cloud relay carries status snapshots for a remote view.

The verifier is evaluated against four baselines (no verifier, allowlist only, schema check only, policy only) on faults injected into a small test application, with results reported per fault type.

### The five target faults and fixes

| Fault type | How it is created | Fix (operation) |
|---|---|---|
| `disk_temp_files` | Export feature writes temp files and never removes them | `clear_temp` |
| `disk_logs` | Verbose logging mode | `rotate_logs` |
| `memory_leak` | Unbounded cache in one feature | `restart_application` |
| `service_down` | Database process stopped | `restart_service` |
| `config_error` | Settings file edited to a wrong value | `rollback_config` |

These are subject to supervisor confirmation.

---

## 2. Engineering principles

Mendro is a safety system that acts on a machine nobody is watching. Correctness and predictability matter more than cleverness.

| Principle | What it means here |
|---|---|
| Fail safe | Any error, timeout or missing evidence in the verifier returns `DEFER`, never `APPROVE`. Executor errors trigger undo. |
| Independence by construction | The verifier never imports the planner, matcher or explanation code. A tool (`import-linter`) enforces it. |
| Separation of concerns | One layer, one job: collect, detect, match, plan, verify, execute, explain, present. |
| Dependency rule | Dependencies point inward to the shared models. Core logic never imports FastAPI, Ollama or the database directly. |
| Ports and adapters | Anything external (OS services, Ollama, SMTP, WhatsApp, the clock, the evidence source) sits behind a small interface with a fake for tests. |
| Pure functions | Each verifier check is a pure function of (plan, evidence, policy). |
| Immutability | Plans, evidence and decisions are frozen objects. |
| Configuration as data | Action list, risk levels, scopes and protected targets live in `policy.yaml`. |
| Determinism | Fixed seeds, injectable clock, repeatable fault scripts. |
| YAGNI | Build only what the current phase needs. |
| Observability | Every plan, decision, evidence item and outcome goes to the audit log. |
| Small reversible steps | Small commits, one concern each, and every action has an undo. |

---

## 3. Tech stack

### 3.1 Core

| Concern | Choice | Why | Rejected |
|---|---|---|---|
| Language | Python 3.12 | One language for agent, verifier, relay, evaluation | Go or Rust: no scikit-learn, slower for one developer |
| Environment | `venv` and `pip`, pinned `requirements.txt` | Simple | Poetry, conda |
| Metrics | `psutil` | Cross-platform CPU, RAM, disk, network, processes | Raw `/proc` |
| Telemetry format | OpenTelemetry API/SDK (metrics only) behind a thin adapter | Matches the proposal without leaking OTel types | Custom format |
| Detection | scikit-learn `IsolationForest`, numpy | Supported by the cited literature, unsupervised, small | LSTM autoencoder |
| Scheduling | APScheduler | Sampling, retraining and outbox retries in one process | Cron, Celery |
| Models | Pydantic v2, frozen | Validation doubles as verifier check 1 | dataclasses |
| Policy | YAML validated into Pydantic | Editable, versioned, hashable | Hard-coded dicts |
| Storage | SQLite via stdlib `sqlite3` behind repositories | Zero setup, offline | An ORM |
| Local LLM | Ollama with Qwen2.5-7B or Llama 3.1 8B (Q4), JSON-schema constrained output | Constrained decoding forces the plan shape | llama.cpp directly |
| Embeddings and RAG | `nomic-embed-text` via Ollama, vectors in SQLite, cosine in numpy | 20 to 30 runbook entries do not need a vector database | Chroma, FAISS |
| Service control | `ServiceManager` interface with a `systemctl` adapter and a fake | Tests never touch real services | Inline shell calls |
| Dashboard | Next.js (App Router, TypeScript strict, Tailwind) as a static export | One codebase for local and remote views, no Node at runtime on the SME machine | Jinja2 with HTMX, Next.js server mode |
| Alerts | `smtplib` for email, `httpx` for WhatsApp Cloud API, SQLite outbox with backoff | Queue-until-online | Direct send |
| Relay | Small FastAPI app on a free tier, HMAC-signed requests | Snapshots and counts only | Anything with AI or raw telemetry |
| Test app | FastAPI and PostgreSQL 16 | A real database service to stop and restart | SQLite |

### 3.2 Quality tooling

| Concern | Tool |
|---|---|
| Tests | `pytest`, `pytest-cov` |
| Property tests | `hypothesis` |
| Lint and format | `ruff` |
| Types | `mypy --strict` on `models/` and `verifier/` |
| Architecture rules | `import-linter` |
| Git hooks | `pre-commit` |
| Task runner | `Makefile` |
| Dashboard tests | Vitest with Testing Library |
| API types | `openapi-typescript` generated from FastAPI's schema |
| Fault injection | Own fault scripts, `stress-ng` for generic pressure in the VM |

### 3.3 Dashboard rules

One Next.js codebase in `frontend/`, built with `output: 'export'`, used two ways:

| View | Runs where | Data source | Internet |
|---|---|---|---|
| Local | Static files served by the FastAPI agent on localhost or the shop network | Agent JSON API | Not needed |
| Remote | Free static host | Relay API (snapshots, incident counts) | Needed |

- No runtime server code, no Next.js API routes, no Node on the SME machine. Build on the laptop and copy the output into the agent.
- One `DataSource` interface with `MockSource`, `LocalAgentSource` and `RelaySource`, chosen at build time.
- No dynamic routes. Incident detail opens as `/incident?id=...`.
- The local build loads nothing from the internet at runtime. Fonts are self-hosted.
- Remote pages show status, counts and a read-only incident summary. No raw telemetry and no command buttons.

---

## 4. Architecture and repository layout

```
mendro/
  AGENTS.md  PROGRESS.md  README.md  Makefile  .gitignore
  backend/
    requirements.txt  pyproject.toml  .env.example
    src/mendro/
      models/          # frozen Pydantic models and enums
      config/          # policy.yaml, settings.py
      evidence/        # EvidenceSource interface, FakeEvidence, real source (VM track)
      platform/        # ServiceManager interface, linux.py (systemctl), fake
      collector/       # psutil sampling, own-process exclusion, OTel adapter
      detector/        # features, IsolationForest, thresholds, persistence, synthetic data
      matcher/         # fault signatures, target identification
      planners/        # base, rule_table, llm, replay
      verifier/        # checks, approval, verify, baselines
      executor/        # five actions with do/check/undo, runner, rollback
      explain/         # reason-code wording, LLM explanation
      notify/          # outbox, email, whatsapp
      storage/         # SQLite schema and repositories
      api/             # FastAPI JSON API, serves the built dashboard
      main.py          # wires everything together
    tests/             # mirrors src/
  frontend/            # Next.js app
  relay/               # small FastAPI app for the remote view
  testbed/             # shop CRUD app, fault scripts, sandbox, demo tools (VM track)
  evaluation/          # mutation runner, dataset, metrics, charts, recorded_plans/
  docs/                # ENGINEERING.md, VM_FREE_TRACK.md, mutations.md, decisions/
```

### Dependency rule

```
models  <-  platform, storage, config, evidence
models  <-  collector, detector, matcher
models  <-  planners        (may use matcher output)
models  <-  verifier        (may use evidence, config, storage for audit)
models  <-  executor        (may use platform)
main.py wires the layers together
```

Forbidden, enforced by `import-linter`:

- `verifier` must not import `planners`, `matcher` or `explain`.
- `planners` must not import `verifier`.
- `models` imports nothing from the rest of the project.
- Core packages must not import `api` or `notify`.

The verifier gets its evidence only from its own `EvidenceSource`. This is the technical meaning of "independent".

---

## 5. Core contracts

Fixed in phase T0. Changing one needs the developer's written approval. Full field lists are in `docs/VM_FREE_TRACK.md`, section 5.

- **Enums:** Operation (five values), FaultType (five plus `unknown`), CheckStatus (`PASS`, `FAIL`, `UNKNOWN`), Verdict (`APPROVE`, `BLOCK`, `DEFER`), Risk, PlanSource, and one ReasonCode enum.
- **Models:** `Sample`, `FixPlan`, `CheckResult`, `Decision`, `Approval`, `ActionSpec`.
- **Interfaces:** `Planner.plan(fault_type, evidence) -> FixPlan | None`. `Verifier.verify(plan) -> Decision`, implemented by the real verifier and by `NoVerifier`, `AllowlistOnly`, `SchemaOnly`, `PolicyOnly`. `EvidenceSource` with `FakeEvidence` now and a real source later.

**Pending contract additions** (documented now, implemented in their respective phases):

- `EvidenceSource.process_info(name: str) -> dict[str, Any]`: returns memory and CPU of the named application process. Needed by `T3` matcher and `T6` check 2 for `memory_leak` faults. Added in `T3` (Decision `0021`).
- `ReasonCode.RESOURCES_INSUFFICIENT`: returned by the resource gate when RAM or disk is too low to load the local model. Added in T4.

---

## 6. Build plan

The project is built in objectives, in order. Objective N+1 does not start until Objective N is done, including its VM validation where applicable. T-phases run on the Mac, V-phases in the VM. In V-phases the Mac agent writes the code and the developer runs the VM steps and pastes the output back (decision 0010).

T0 is done. The dashboard (old T6) was delivered early as Track F and is complete, tagged `frontend-v1`.

**Current status:**
- **Objective 1:** CLOSED under Decision 0019, tag `V2-run-complete`; `0012` criteria not met; findings parked (retrain exclusion `0008` D18, `memory_leak` and `config_error` features, disk fault rates).
- **Objective 2:** in progress (per Decision 0020, `V3` moves after `T7`: `T3 -> T4 -> T5 -> T6 -> T7 -> V3 -> V4`).

### Objective 1: Collect and detect

| Phase | Goal | Acceptance | Developer checkpoint |
|---|---|---|---|
| T1 Collector | psutil sampling, own-process exclusion, OpenTelemetry adapter, disk growth rate, sample storage in SQLite, a fake sampler for tests. Read-only sampling only. | Tests pass and a live read-only smoke on the Mac prints real samples | Review the collector |
| T2 Detector | Features, IsolationForest (200 trees, fixed seed), lower and upper thresholds from baseline percentiles (start 99th and 99.9th), persistence 3 of the last 5 samples, cold start with fixed limits, retraining that excludes flagged samples, synthetic data, `make detector-report` | `make detector-report` passes on synthetic data and the developer approves the thresholds | Approve thresholds |
| V0 VM ready | Ubuntu VM, snapshots tested | Snapshot restore proven after a deliberate break | Confirm |
| V1 Test app and faults | Shop app with PostgreSQL, the five fault scripts, label files, accelerated mode, sandbox, `reset.sh` | `make fault-temp` fills the sandbox above 90% and writes a label. `make reset` restores a clean state | Watch it once |
| V2 Live collection and detection | The collector is re-verified on Linux (it is developed on macOS). Detector trained on real load. | It flags 5 of 5 faults and gives no false alarms in a soak run. Objective 1 is done. | Approve live thresholds |

### Objective 2: Plan

| Phase | Goal | Acceptance | Developer checkpoint |
|---|---|---|---|
| T3 Matcher and rule table | Fault signatures, target identification, Planner interface, closed action list | Tests pass | Review the rules |
| T4 LLM planner (recorder) | Ollama, constrained JSON output, runbook RAG, resource gate, on-demand load and unload, an optional cloud adapter (off by default, online only, redacted input), plans recorded to `evaluation/recorded_plans` with model name, local or cloud, prompt and timestamp. It never executes anything. | Plans saved with prompts | Review a sample |
| V3 Live planning | Matcher and rule table give correct plans on real faults. LLM speed measured and model size chosen. No false detection while the model runs. Objective 2 is done. | Correct plans on all faults, model size confirmed | Confirm model size |

**Planner order:** The rule table is tried first. If no rule matches, the resource gate checks whether RAM and disk allow loading the local model. If the gate passes the local model runs. If the local model is unavailable or produces no plan and the optional cloud adapter is enabled and online, it is tried with redacted input. If nothing produces a plan, the incident is logged without a plan. The resource gate uses `ReasonCode.RESOURCES_INSUFFICIENT` (pending, added in T4).

### Objective 3: Verify

| Phase | Goal | Acceptance | Developer checkpoint |
|---|---|---|---|
| T5 Mutation list | `docs/mutations.md` with every scenario and expected verdict | File complete and parsed by a test | Approve before any check is written |
| T6 Verifier | Six checks, approval record, execute guard, DEFER wrapper, replay planner | `make eval-mutations` gives every expected verdict. Coverage at least 90%. `mypy --strict` passes | Review the check logic |
| T7 Baselines and first evaluation on fake evidence | `NoVerifier`, `SchemaOnly`, `AllowlistOnly`, `PolicyOnly`. Results are labelled as not final. | `evaluation/results_fake.csv` and a per-category table | Success criteria written down first |
| V4 Verifier on real evidence | A real `EvidenceSource` (psutil, systemctl, file system). The verifier approves and blocks correctly on real faults. Objective 3 build is done, its evaluation is V7. | Correct verdicts on all five faults | Review the evidence source |

**Verifier behaviour: record all checks.** All six checks always run and every result is recorded in the Decision, even after a FAIL. The decision rule does not change: any FAIL → BLOCK, no FAIL but any UNKNOWN → DEFER, all PASS → APPROVE. But the recorded results list always has six entries so the owner dashboard, the evaluation and the audit log can show every check.

The mutation list table in `docs/mutations.md` has a column "Failing checks" (not "Deciding check") listing every check expected to fail for that row. Good plans (M01–M05) have an empty failing-checks column.

**Evidence rules:**
- Check 2 ("Problem is real") uses only samples where `llm_running` is `false`. This prevents false confirmation when the language model's own resource use raises the readings. It evaluates the single freshest sample returned by `EvidenceSource.metrics()`; a multi-sample window is deferred to `V4` (Decision `0028`).
- For `memory_leak` faults, check 2 reads the application's own memory from `EvidenceSource.process_info(name)` (added in `T3` per Decision `0021`), not the system-wide RAM.
- Contract addition: `EvidenceSource.process_info(name: str) -> dict[str, Any]` added in `T3` (Decision `0021`).

### Objective 4: Execute, explain, alert

| Phase | Goal | Acceptance | Developer checkpoint |
|---|---|---|---|
| T8 Explain, notify, relay | Reason-code wording, outbox, email and WhatsApp adapters, relay, all against fakes | Tests with fakes pass | Review wording |
| V5 Executor | Five actions with do, check and undo, `ServiceManager`, outcome check, automatic rollback. End to end on all five faults. | `make e2e-all` fixes all five. A forced failed fix is rolled back | Review rollback behaviour |
| V6 Owner-facing | The agent API serves the frontend (replace `MockSource` with `LocalAgentSource`), real email and WhatsApp, relay deployed, remote dashboard connected, offline demo. The login gate is on by default in the real build. | `make demo-offline`: network off, incident handled, alert queued, then delivered | Run the offline demo |

### Closing

| Phase | Goal | Acceptance | Developer checkpoint |
|---|---|---|---|
| V7 Evaluation | Episodes per fault, per-fault results, four baselines, planners compared | `make eval` writes `evaluation/results.csv` with catch rate, false block rate, recovery validity, unsafe approvals | Success criteria already written down |
| V8 Hardening and write-up | Rehearsed demo script, `make demo`, backup video, report chapters | Three clean runs from a reset state | Final review |

**Approval gates:** The agent waits for the developer's approval of its plan at T1, T5, T6 and V7, and for approval of the thresholds (T2), the mutation list (T5) and the success criteria (before V7).

---

## 7. Component specifications

### Collector
`psutil` samples CPU, RAM, disk, disk growth rate and network every few seconds, in OpenTelemetry format through an adapter. Mendro's own processes are excluded from the readings.

### Detector
- Features: cpu_pct, ram_pct, disk_pct, disk_growth_pct_per_min, net_kbps.
- `IsolationForest`, 200 trees, fixed seed. Score is the negated decision function, higher means more unusual.
- Lower and upper thresholds come from percentiles of the baseline scores (start at 99th and 99.9th).
- An incident opens above the lower threshold and moves to planning only when the upper one holds in 3 of the last 5 samples. It closes when readings return to normal.
- Cold start uses the fixed limits in `policy.yaml`.
- Retraining uses a rolling window that excludes samples flagged `during_incident` or `llm_running`.

### Matcher and rule table
The matcher is deterministic rules over evidence and returns a fault type and a target (fastest-growing folder, process with steepest RAM growth, stopped service). The rule table maps a fault type to a typed plan. Known faults never load the language model.

### LLM planner
Loaded on demand only when no rule matches, unloaded afterwards. Ollama with a quantized 7 to 8B model, JSON-schema constrained output, validated again with Pydantic. RAG over 20 to 30 runbook entries. Prompts stay short and outputs under about 100 tokens. Resource caps apply at operating-system level. If a short plan takes more than about 30 seconds in the VM, use a 3 to 4B model.

**Resource gate:** Before loading the local model the agent checks whether RAM and free disk meet minimum thresholds. If not, it skips the local model and logs `ReasonCode.RESOURCES_INSUFFICIENT`. This prevents the model from destabilising the machine it is trying to fix.

### Verifier
Ordinary deterministic code, not a model. It reads its own evidence at the moment of checking: live metrics, target state, fixed policy. It never uses the planner's evidence or the language model's text.

All six checks always run and every result is recorded in the Decision, even after a FAIL.

| # | Check | PASS | FAIL | UNKNOWN |
|---|---|---|---|---|
| 1 | Well formed | Operation and parameters validate | Anything else | Never |
| 2 | Problem is real | The freshest sample (with `llm_running=false`) crosses the fault threshold; for `memory_leak`, reads `process_info(name)` | Metrics normal or fault type mismatch | Metrics missing or unreadable |
| 3 | Action fits the fault | Operation is allowed for this fault in the policy | It is not | Never |
| 4 | Target allowed | Resolved target is in scope and matches no protected pattern | Protected or out of scope | Cannot resolve |
| 5 | Risk is low | Base risk, raised one level if busy, is not high | Final risk high | Service state unreadable |
| 6 | Can be undone | Recovery precondition holds now | It does not | Cannot check |

Paths are resolved first (links and parent-folder parts) and only then matched. Any FAIL gives `BLOCK` and returns the reason to the planner for one retry. No FAIL but any UNKNOWN gives `DEFER`: nothing runs, the incident is logged and the owner is told. Only all PASS gives `APPROVE`. Any exception or timeout gives `DEFER`.

An `Approval` holds a hash of the plan, the resolved target, the policy version and a short expiry. The checks run again immediately before execution, and the executor acts only on the same resolved target.

The verifier cannot prove a fix is safe. It enforces explicit, testable conditions on independently gathered evidence. If the rule book permits something harmful, it will approve it. That is why its performance is measured.

### Executor
Each action has `do`, `check` and `undo`:

- `clear_temp` moves files to a quarantine folder with a manifest and deletes only after a retention period.
- `rotate_logs` compresses to an archive, then truncates.
- `restart_application` and `restart_service` use the `ServiceManager`, through a narrow sudoers rule naming only the project's units.
- `rollback_config` restores the stored previous version after checking its SHA-256 checksum.

After the action the executor waits for the machine to settle and recomputes the fault signature. The check passes only if the fault has cleared and nothing else got worse. Otherwise it rolls back automatically and tells the owner manual attention is needed.

### Explain, notify, relay
Each reason code has fixed plain-language wording, so key facts cannot be invented. The outbox is a SQLite table (`queued`, `sent`, `failed`) with exponential backoff, so nothing is lost offline and nothing safety-critical waits for it. The relay is read-only: `POST /snapshot`, `POST /alert`, `GET /machines`, `GET /incidents/counts`, HMAC-signed, no raw telemetry, no command endpoint.

---

## 8. Environments and safety

### Track A on the Mac
Hard rules: work only inside the repository, no `sudo`, no system-wide installs, no mounting volumes, no real services. Any code that deletes, moves or truncates files refuses unless a sandbox root is configured, and on the Mac it is unset. Tests use pytest temporary folders and fakes. Read-only sampling with `psutil` on the Mac is allowed (it reads process and system counters without changing anything). Python 3.12 and Node 20 come from Homebrew, and the developer approves each install.

### Track B in the VM
All destructive work runs in an Ubuntu 24.04 arm64 VM (UTM, QEMU backend, 4 CPUs, 12 GB RAM, 40 GB disk, NAT, no shared folders). **No coding agent is installed in the VM** (decision 0010). The Mac agent writes the code and pushes it to GitHub. The developer pulls it in the VM, runs the real steps and pastes the output back.

V0 is done: the VM `mendro-vm` exists with snapshots `clean-os` (restore proven) and `repo-ready`, SSH access from the Mac, a GitHub deploy key with write access created inside the VM, and git, make, Python 3.12, build-essential, PostgreSQL 16 and stress-ng installed. The details are in `docs/VM_TRACK_DESIGN.md` section 4.

Safety rules:

- Snapshot before every phase run, push to GitHub often, and copy results out before any restore, because a restore rewinds the guest.
- The sandbox is a 2 GB ext4 image loop-mounted at `/sandbox`, created with the commands `make sandbox` prints. Every destructive test stays on it. Testbed targets refuse to run unless `/sandbox` is a mount point, so they fail on the Mac.
- The only privileged commands are the sandbox mount and a narrow sudoers file, reviewed and installed by the developer, that allows `systemctl start|stop|restart|is-active` for the four project units only.
- The VM holds no agent credentials, only the repository deploy key. No Mac files or credentials are reachable from the VM.
- Real secrets (WhatsApp, SMTP) are added only in V6, and only test ones.
- The VM network is NAT. The offline demo disables the adapter.

## 9. Evaluation design

- **Dataset:** valid plans from the rule table, plans recorded from the real LLM (labelled valid or invalid by outcome or manual review), and synthetic mutations. Report recorded and synthetic separately.
- **No circularity:** the mutation list is written and approved before any check exists, and includes LLM plans we did not design.
- **Baselines:** `NoVerifier`, `AllowlistOnly`, `SchemaOnly`, `PolicyOnly`, all behind the same `verify(plan)` interface. `PolicyOnly` runs only checks 1, 3 and 4 (well-formed, action fits the fault, target allowed) and approves if all three pass, ignoring live evidence entirely. It represents what a static policy file can catch without reading the machine.
- **Measures per fault type, not one average:** catch rate (bad plans stopped), false block rate (good plans stopped), recovery validity (the final fix cleared the fault), and unsafe approvals (should be zero).
- **Planner configurations:** rule table only, LLM only and hybrid, each with and without the verifier.
- **Runs:** at least 10 episodes per fault per configuration, each as restore snapshot, inject, run pipeline, record outcome, automated overnight.
- **Side checks:** running the local model must not cause a false detection or measurably slow the monitored application.
- **Success criteria**, written in `docs/decisions/success-criteria.md` before the first run: the verifier achieves materially higher recovery validity than the best single baseline on the harder faults, while keeping its false block rate on the easier faults below a stated threshold.
- **Honest limits:** results show Mendro works on these five faults in a test app built to fail, not on every SME system. The R2Act figures come from Kubernetes microservices and are evidence for the problem, not a measurement of SME computers. The verifier is only as good as its rule book. The first evaluation on fake evidence (T7) measures what the policy can catch on static scenarios. The final evaluation (V7) measures it on live evidence gathered from real faults, which is the number that matters. Both are reported.

---

## 10. Demo plan (about 8 minutes)

1. Normal state: dashboard shows live metrics and a flat anomaly score.
2. Disable the VM network on camera.
3. Known fault (temp files): inject, incident opens, rule table plans, the verifier's six checks turn green, the fix runs, disk drops, the plain-language explanation appears.
4. Dangerous suggestion: replay the "delete the database files" plan. The verifier returns `BLOCK` with the failed checks (protected target, destructive, no recovery). This is the centrepiece.
5. Unknown fault: the LLM loads, proposes a plan, the verifier returns `APPROVE` or `DEFER`.
6. Failed fix: the config fault with a deliberately failing fix. The outcome check fails and automatic rollback runs.
7. Network back on: the queued alerts are delivered.
8. Results slide: the baseline comparison table.

Make it reliable: `make reset` restores everything in one command, fixed seeds and accelerated fault timings, a backup video of a perfect run, the demo phone registered early for WhatsApp with email as the guaranteed channel, and the verifier's check table as the biggest thing on screen.

---

## 11. Coding standards

- Type everything. `mypy --strict` on `models/` and `verifier/`.
- Small functions with one job. No hidden state: pass dependencies in (clock, service manager, database, evidence source).
- No bare `except`. The one deliberate catch-all is the verifier's `DEFER` wrapper.
- No magic numbers. Thresholds, intervals and retention periods live in `settings.py` or `policy.yaml`.
- Name by intent. Reason codes are an enum, not free text.
- Subprocess calls use argument lists, never shell strings, and only for named units.
- The agent runs as an unprivileged user.
- Docstrings on public functions: what it does, what it returns, when it fails.

## 12. Testing strategy

| Level | Covers | Tooling |
|---|---|---|
| Unit | Each check, each action's do, check and undo, thresholds, matcher rules | pytest |
| Property | Resolved paths never escape scope or land in protected patterns and get approved | hypothesis |
| Contract | Every `Verifier` implementation obeys the same interface | pytest, parametrised |
| Integration | Collector to executor with a fake service manager in temporary folders | pytest |
| Fault injection | Real faults in the test app, outcome checked | fault scripts and eval runner |
| Architecture | Forbidden imports fail the build | import-linter |
| Dashboard | Components and data sources | Vitest |

Target: verifier and executor above 90% line coverage.

## 13. Git workflow and definition of done

- `main` is always runnable. Work on short-lived branches named `phase-X-topic`.
- Commit messages like `verifier: block symlink into protected folder`. One concern per commit.
- Tag each finished phase, for example `T2-done`.
- Non-obvious decisions go in `docs/decisions/` (what, why, alternatives).
- Merge to `main` only when the phase's done-when criterion passes.

A phase is done only when its acceptance command passes, `make check` passes, `PROGRESS.md` is updated, and the work is committed and tagged.

## 14. Rules for the AI coding agent

1. At the start of each session, read this file, `docs/VM_FREE_TRACK.md` and `PROGRESS.md`. Work on one phase at a time.
2. Write a short plan in `PROGRESS.md` before coding each phase. Wait for approval at T1, T5, T6 and V7. Wait for approval of the thresholds (T2), the mutation list (T5) and the success criteria (before V7).
3. Tests first for the verifier and executor.
4. Do not change the contracts, `policy.yaml`, the mutation list or the success criteria without written approval. Propose the change in `PROGRESS.md` and stop.
5. Python and npm dependencies go in `requirements.txt` or `package.json` with a one-line reason. System software, system settings and mounting volumes need the exact command shown first.
6. Destructive actions run only inside the pytest temporary folders (Track A) or the VM sandbox (Track B). Paths come from `settings.py`, and any path outside the sandbox is refused.
7. Secrets live in `.env`, never committed. Commit `.env.example`.
8. The agent core makes no network calls except to Ollama on localhost. Email, WhatsApp and relay calls live only in `notify/`.
9. The verifier never imports planners, the matcher or explanation code. `make arch` must pass.
10. Never invent results. Evaluation numbers come only from real, repeatable runs.
11. Stop and ask when a spec is ambiguous or a test cannot pass. Never weaken a test.
12. Build only what the current phase needs.
13. End each session by committing and updating `PROGRESS.md` with what passed, what failed and what is next.

## 15. Risks and cut order

| Risk | Mitigation |
|---|---|
| One developer, many parts | Thin slice first, protect the verifier and the evaluation |
| LLM too slow on CPU in the VM | Short prompts, small outputs, on-demand load, fall back to a 3 to 4B model, rule table handles known faults |
| Circular evaluation | Mutation list written first, plus LLM plans we did not design |
| Verifier approves something harmful | Default to `DEFER`, property tests, protected-target list, explicit limits in the report |
| WhatsApp test-number restrictions | Register the demo phone early, email is the guaranteed channel |
| Demo failure on the day | Reset command, fixed seeds, backup video |
| Agent damages the machine | The Mac agent is confined to the repo. Destructive code runs only in the VM sandbox, started by the developer, with snapshots |
| Schedule slip | Objective 3 (Verify) must start by 1 January 2027. If earlier objectives run late, cut polish there, never the verifier or the evaluation. |

If time runs short, cut in this order: cloud LLM comparison, relay and remote dashboard, WhatsApp, settings page and polish. Never cut the verifier, the evaluation or the offline demo. Windows and macOS targets are out of scope.

## 16. Open decisions

| Decision | When | Status |
|---|---|---|
| Local model size (7B or 3 to 4B) | Measured in V3 | Open |
| Exact thresholds and M-of-N values | From baseline data in T2 and V2 | Open |
| False-block threshold for the success criterion | Before V7 | Open |
| Five target faults confirmed by supervisor | Before T0 | Open |
| VM snapshots confirmed working in UTM with QEMU | V0 | Done |
| Remote dashboard host and login method | V6 | Open |

## 17. Before the agent starts

- [x] Commit this file and `VM_FREE_TRACK.md` under `docs/`.
- [x] Add `AGENTS.md`, `PROGRESS.md`, `README.md`, `.gitignore` and `.env.example`.
- [x] Set the agent's permissions: allow test, lint and git commands, require approval for installs and anything outside the repository.
- [ ] Confirm the five target faults with the supervisor.
- [ ] Tell the supervisor about the Next.js dashboard (local and remote views), and later update Chapter 1.8 and proposal section 7.8.
- [ ] Fix inconsistencies in the project documents: reference numbering differs between the proposal and the chapters, platform wording (Linux in a VM only), and CPU saturation appears in objective 1 but not in the fault list.
- [ ] Start the slow account setups: Meta developer account with the WhatsApp test number and demo phone, an SMTP app password, and free accounts for the relay and dashboard hosts.
