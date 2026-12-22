# Mendro Live Planning Design (Phase V3)

Commit as `docs/V3_LIVE_PLANNING_DESIGN.md`. This is the detailed design for phase `V3` (Objective 2 VM validation). `ENGINEERING.md` and `VM_FREE_TRACK.md` stay the source for principles and contracts, and `docs/OBJECTIVE3_DESIGN.md` stays the source for Objective 3 sequencing (`T5 -> T6 -> T7 -> V3 -> V4` per Decision `0020`). If this file and `OBJECTIVE3_DESIGN.md` disagree, this file wins on how `V3` is built and `OBJECTIVE3_DESIGN.md` wins on sequencing. If a decision here changes, edit this file first, then the code/runbook, and record the reason in `docs/decisions/`.

> **Status: DRAFT — awaiting developer approval. No code in this step.**
> `V3` runs in the VM after `T7` and before `V4`. It validates Objective 2 (Plan) on real faults. It does not close Objective 3.

---

## 1. Purpose and scope

Phase `V3` proves that the planning path works on live VM evidence without executing any fix. It feeds real metric/rate signals into the matcher and rule table, measures local LLM recorder latency, confirms the model-size choice by a pre-written rule, and shows that LLM load does not create false fault detections.

**It does:**
- Run the existing collector + detector stack in the VM (`python -m mendro.run`) and collect real samples in `metric_sample` (`.local/mendro.db` or `/var/lib/mendro/mendro.db` as chosen by the run command).
- Feed live observations into `FolderGrowthTracker` and `ProcessMemoryTracker` (real classes in `backend/src/mendro/matcher/folder_history.py` and `backend/src/mendro/matcher/process_history.py`) so matcher rules that depend on folder growth / process RAM rise have real inputs.
- Add a minimal read-only real `EvidenceSource` for the VM (Linux/psutil/systemd/filesystem reads only) so planners can read fresh evidence through the existing port.
- Measure local LLM latency end to end and record enough evidence to choose the default model size by the pre-written rule (`qwen2.5:7b` first; `3-4B` fallback only if the rule says so).
- Prove `llm_running=true` samples do not cause false detection / false planning evidence.
- Produce a VM evidence bundle (commands, logs, recorded plans, latency table, tracker snapshots) for developer review.

**It does not:**
- Implement or run the verifier on live evidence (`V4`).
- Execute any fix, issue approvals for execution, or wire `execute_guard` into a real executor (`V5`).
- Measure recovery validity or run V7 episodes.
- Change `config/policy.yaml`, `docs/mutations.md`, verifier logic, model contracts, or detector thresholds except by a new decision record.
- Add relay/remote dashboard/WhatsApp/settings UI work.
- Add new fault types or new planner operations.
- Make network calls from the agent core except the existing loopback Ollama transport (`http://127.0.0.1:11434`, `LLMSettings.ollama_base_url`).

---

## 2. Real code names (read before this design)

| Item | Real name / location |
|---|---|
| Runner entry point | `python -m mendro.run` (`backend/src/mendro/run.py`); args: `--db-path`, `--disk-path`, `--interval-s`, `--policy`, `--log-level`, `--heartbeat-s` |
| Rule-table manual CLI (FakeEvidence JSON only) | `python -m mendro.planners` (`backend/src/mendro/planners/__main__.py`); args: `--fault`, `--scenario`, `--policy` |
| LLM smoke recorder (FakeEvidence only) | `python -m mendro.planners.smoke_record` (`backend/src/mendro/planners/smoke_record.py`); args: `--output`, `--rag-db` (no `--model-tag` arg) |
| Planner chain | `PlannerChain` (`backend/src/mendro/planners/chain.py`) |
| Rule planner | `RuleTablePlanner` (`backend/src/mendro/planners/rule_table.py`) |
| LLM recorder | `LocalLLMRecorder` (`backend/src/mendro/planners/llm_recorder.py`) |
| Resource gate / flag | `ResourceGate` (`backend/src/mendro/planners/resource_gate.py`), `LLMFlagProvider` (`backend/src/mendro/planners/llm_flags.py`) |
| Matcher | `match_fault()` (`backend/src/mendro/matcher/signatures.py`) |
| Folder tracker | `FolderGrowthTracker` (`backend/src/mendro/matcher/folder_history.py`); methods: `record(path, size_bytes)`, `growth_bytes_per_min(path)`, `sample_from_evidence(path, evidence)` |
| Process tracker | `ProcessMemoryTracker` (`backend/src/mendro/matcher/process_history.py`); methods: `record(name, ram_pct)`, `ram_rise_pct(name)`, `sample_from_evidence(name, evidence)` |
| Evidence port | `EvidenceSource` (`backend/src/mendro/models/interfaces.py`): `metrics()`, `service_state(name)`, `resolve_path(path)`, `path_info(path)`, `backup_info(path)`, `process_info(name)` |
| Fake evidence (tests/smoke only) | `FakeEvidence` (`backend/src/mendro/evidence/fake.py`) |
| Sample table | `metric_sample` (`backend/src/mendro/storage/schema.py`, constant `TABLE_METRIC_SAMPLE`) |
| Policy / scope roots | `backend/src/mendro/config/policy.yaml` — `clear_temp` -> `/sandbox/app/tmp`; `rotate_logs` -> `/sandbox/app/logs`; `restart_application` -> `shopapp.service`; `restart_service` -> `postgresql.service`; `rollback_config` -> `/sandbox/app/config` |
| Default LLM settings | `LLMSettings` (`backend/src/mendro/config/settings.py`): `model_tag="qwen2.5:7b"`, `embed_model_tag="nomic-embed-text"`, `ollama_base_url="http://127.0.0.1:11434"`, `read_timeout_s=30.0`, `max_response_bytes=65536`, `max_tokens=100`, `min_free_ram_mb=6144` (Mac placeholder until V3), `min_free_disk_mb=8192` (Mac placeholder until V3) |
| Fault make targets | `make fault-temp` (`disk_temp_files`), `make fault-logs` (`disk_logs`), `make fault-memory` (`memory_leak`), `make fault-db` (`service_down`), `make fault-config` (`config_error`), `make fault-stop`, `make reset` (see `Makefile`) |
| VM testbed runbook style | `docs/runbooks/v1-4b-vm-steps.md`, `docs/runbooks/v1-6b-fault-scripts.md`, `docs/runbooks/v2-3-runner.md` |

**Commands/names that do not exist (must not be invented):** there is no live planning CLI, no LinuxEvidenceSource, no live tracker-feed harness, no LLM latency-measurement CLI for real Ollama runs, and no `--model-tag` argument on `mendro.planners.smoke_record`. These are harness tasks (Section 7).

---

## 3. Contracts used and planned additions

### 3.1 Existing contracts (no change)

| Contract | Real location | V3 use |
|---|---|---|
| `EvidenceSource` | `backend/src/mendro/models/interfaces.py` | Real read-only VM implementation. |
| `Planner.plan(fault_type, evidence) -> FixPlan \| None` | `backend/src/mendro/models/interfaces.py` | Existing planner chain. |
| `Collector` / `PsutilReader` / `DiskGrowthTracker` / `RateCalculator` | `backend/src/mendro/collector/*` | Real sample collection; `Sample.llm_running` comes from `FlagProvider.llm_running()`. |
| `DetectorService` / `IncidentTracker` | `backend/src/mendro/detector/*` | Live detection state. |
| `FolderGrowthTracker.sample_from_evidence(path, evidence)` | `backend/src/mendro/matcher/folder_history.py` | Reads `evidence.path_info(path)["size_bytes"]` and records it. |
| `ProcessMemoryTracker.sample_from_evidence(name, evidence)` | `backend/src/mendro/matcher/process_history.py` | Reads `evidence.process_info(name)["ram_pct"]` and records it. |
| `RuleTablePlanner` / `PlannerChain` / `ResourceGate` / `LocalLLMRecorder` | `backend/src/mendro/planners/*` | Planning path. |
| `LLMFlagProvider` | `backend/src/mendro/planners/llm_flags.py` | Shared running flag. |

### 3.2 Planned additions (harness tasks; developer approval before code)

No change to `models/core.py`, `models/enums.py`, verifier code, `policy.yaml`, or `docs/mutations.md`.

| Task | Planned addition | Why |
|---|---|---|
| H1 | `LinuxEvidenceSource` implementing `EvidenceSource` (read-only) | Planners need real VM evidence; `FakeEvidence` is fake. |
| H2 | Live tracker feed wiring | `FolderGrowthTracker`/`ProcessMemoryTracker` need per-folder size / per-process RAM% observations; aggregate `Sample` is insufficient. |
| H3 | Live planning CLI/harness | No existing command plans against real evidence; `mendro.planners` uses FakeEvidence JSON scenario. |
| H4 | LLM latency measurement CLI/harness | `mendro.planners.smoke_record` uses FakeEvidence and has no `--model-tag`/latency output. |
| H5 | Evidence-bundle helper (script or documented manual checklist) | V3 needs repeatable artifact collection; may be manual-only if documented. |

---

## 4. Live data flow

```text
VM workload/fault
  -> PsutilReader + Collector + CollectorService (existing)
  -> Sample rows in metric_sample (llm_running included)
  -> DetectorService / IncidentTracker (existing)
  -> Live tracker feed (H2) calls:
       FolderGrowthTracker.sample_from_evidence(path, evidence) for watched paths
       ProcessMemoryTracker.sample_from_evidence(name, evidence) for watched services/process names
  -> LinuxEvidenceSource (H1, read-only) provides fresh evidence
  -> PlannerChain: RuleTablePlanner -> ResourceGate -> LocalLLMRecorder
  -> FixPlan or no plan (recorded only; NEVER executed)
```

V3 validates planning only. No plan is verified for execution, no approval is issued for execution, and no action is run.

---

## 5. Feeding FolderGrowthTracker and ProcessMemoryTracker

### 5.1 Real tracker APIs (must be used as-is)

`FolderGrowthTracker` (`matcher/folder_history.py`):
- `record(path, size_bytes)` stores a timestamped size sample.
- `growth_bytes_per_min(path)` returns `float` bytes/min or `"unknown"` when fewer than 2 samples or non-positive elapsed time.
- `sample_from_evidence(path, evidence)` calls `evidence.path_info(path)`, reads `size_bytes` (int/float, non-bool, >=0), records it, returns `size_bytes` or `None` on error.

`ProcessMemoryTracker` (`matcher/process_history.py`):
- `record(name, ram_pct)` stores a timestamped RAM% sample.
- `ram_rise_pct(name)` returns `latest - oldest` RAM percentage points or `"unknown"` when fewer than 2 samples or non-positive elapsed time.
- `sample_from_evidence(name, evidence)` calls `evidence.process_info(name)`, reads `ram_pct` (int/float, non-bool, >=0), records it, returns `ram_pct` or `None` on error.

### 5.2 Feed design

- H2 adds a small read-only feed that periodically samples watched targets and updates the same tracker instances used by `RuleTablePlanner`.
- Folder targets come from policy scope roots for disk actions: `/sandbox/app/tmp` (`clear_temp`) and `/sandbox/app/logs` (`rotate_logs`).
- Process/service targets come from policy scope roots for restart actions: `shopapp.service` (`restart_application`). `postgresql.service` is the service-down target; memory tracking is only meaningful where RAM% is available.
- Feed cadence: same as collector interval (`CollectorSettings.interval_s`, default 5.0s) or an explicit configured multiple; the V3 runbook records the chosen value.
- The feed uses `sample_from_evidence(...)` so evidence reads go through `EvidenceSource` and failures return `None` (no fabricated values).
- A missing/`unknown` rate is treated as insufficient evidence, never as zero growth.

### 5.3 Directory size ambiguity (real)

`FolderGrowthTracker.sample_from_evidence()` expects `path_info(... )["size_bytes"]`. For a directory, `size_bytes` can mean filesystem metadata size (not useful) or recursive content size (useful but potentially expensive). H1/H2 must define and test this explicitly:
- proposed default: for directory paths, `LinuxEvidenceSource.path_info()` returns recursive content size in bytes (bounded to the watched root only), and also returns `is_dir=true`.
- if bounded recursive sizing is too expensive, H2 may use a dedicated read-only directory-size probe; that is an implementation choice requiring approval in H2 plan.

---

## 6. Minimal read-only real EvidenceSource (H1)

### 6.1 Interface to satisfy

`EvidenceSource` methods (real names): `metrics()`, `service_state(name)`, `resolve_path(path)`, `path_info(path)`, `backup_info(path)`, `process_info(name)`.

### 6.2 Read-only behaviour

| Method | Required V3 behaviour | Read-only boundary |
|---|---|---|
| `metrics()` | Return a fresh `Sample` with real timestamp and current `llm_running` flag. | Uses existing read-only collector/psutil path; no writes. |
| `service_state(name)` | Return dict with at least `active_state`/status fields when available; `busy` only when sourced. | Read-only `systemctl is-active`/`systemctl show` or equivalent with timeout; no start/stop/restart. |
| `resolve_path(path)` | Return canonical absolute path (realpath semantics). | No writes. |
| `path_info(path)` | Return read-only metadata: `exists`, `is_dir`, `is_file`, `is_symlink`, `size_bytes`, `mode`/owner as available. | No chmod/chown/write. |
| `backup_info(path)` | Return backup metadata/checksum status needed by rollback-config evidence. | No backup creation/modification. |
| `process_info(name)` | Return `ram_pct` (required by `ProcessMemoryTracker`) and other read-only fields (`running`, rss/cpu if available). Must accept names used by matcher/policy (`shopapp.service` or mapped process name; mapping rule documented). | No signals, no kill, no restart. |

### 6.3 Errors/timeouts

- Read failures raise `EvidenceError`; timeouts raise `EvidenceTimeout`.
- Subprocesses (if any) use explicit timeouts and bounded output.
- No shell interpolation; paths/names passed as argv data.
- No `rm`, `mv`, `truncate`, `systemctl start/stop/restart`, `kill`, or write-capable command.

---

## 7. Harness tasks (missing commands/names)

No command below exists today. Do not invent commands. Each task requires tests first and my approval before code.

| ID | Task | Deliverable (name decided in implementation plan, not invented here) | Acceptance | Approval gate |
|---|---|---|---|---|
| H1 | Read-only LinuxEvidenceSource | Module/class implementing `EvidenceSource` + tests | All 6 methods work with fakes/real-safe tests; no write commands; timeouts/errors mapped; `process_info` returns `ram_pct`; `path_info` returns `size_bytes` for watched dirs per agreed rule | Approve H1 plan before code |
| H2 | Live tracker feed | Feed component wiring FolderGrowthTracker/ProcessMemoryTracker to real evidence/clock + tests | `sample_from_evidence` called for policy scope roots (`/sandbox/app/tmp`, `/sandbox/app/logs`, `shopapp.service`); no fabricated values; `llm_running` handling documented/tested | Approve H2 plan after H1 |
| H3 | Live planning CLI/harness | CLI command (name TBD) that builds real evidence + planner chain and prints/records plan JSON + evidence summary; no execution | Runs in VM on one fault type; records output under `evaluation/v3/`; never executes plan | Approve H3 plan after H2 |
| H4 | LLM latency measurement CLI/harness | CLI command (name TBD) for real Ollama runs with model tag arg, warm/cold runs, JSONL output | Runs in the same process as the collector (shares the same `LLMFlagProvider`/in-process Event) so `Sample.llm_running` is truthful; records model tag, digest, fault type, prompt/build/validate/total ms, accepted/rejected, llm_running; supports `qwen2.5:7b` and `qwen2.5:3b` | Approve H4 plan after H1/H2 |
| H5 | Evidence bundle procedure/script | Script or checklist command(s) | Collects DB count, heartbeat tail, tracker/plan/latency artifacts, and produces a paste-back list labelled `VM output` | Approve with runbook |

---

## 8. LLM latency measurement and model-size decision rule

### 8.1 Model tags

- Primary candidate: `qwen2.5:7b` (`LLMSettings.model_tag` default).
- Fallback candidate (pre-chosen): `qwen2.5:3b` (3-4B class). Pull it in Part 1 before any measurement so the choice is not made after seeing 7B numbers.
- Embedding model: `nomic-embed-text` (already configured; needed for RAG path).

### 8.2 Decision rule (recorded BEFORE measuring)

The model-size choice follows this rule (this rule is committed in docs before any measurement):

1. Run `qwen2.5:7b` first.
2. For one representative fault type (`disk_temp_files`, the H4 probe's fixed case), perform 1 cold/load run (reported separately) and at least 3 warm runs. (Amended 2026-12-22: the implemented H4 probe measures this one representative fault type, not every fault type; per-fault measurement would be a separate decision.)
3. Compute median warm total planning latency for `qwen2.5:7b`.
4. **Choose `qwen2.5:7b`** if median warm total planning latency is < 30 seconds **and** there are no resource-gate refusals and no Ollama timeout/error on warm runs **and** every cold run for that model finishes under 30 s with no timeout/error. (Amended 2026-12-22, before any measurement: because `LocalLLMRecorder` unloads after each plan (`keep_alive=0`), cold-start latency applies to every planner invocation, so a model passes only when the existing warm rule passes AND every cold run finishes under 30 s with no timeout/error. Cold runs are those in the Part 3 and Part 5 outputs; Part 5 only for `qwen2.5:3b`.)
5. **Otherwise measure `qwen2.5:3b`** with the same procedure.
6. **Choose `qwen2.5:3b`** if its median warm total planning latency is < 30 seconds and it has no resource-gate refusals/timeouts on warm runs and every cold run for that model finishes under 30 s with no timeout/error (same cold-run condition as step 4).
7. If neither candidate meets the rule, do not guess a default: record measurements and escalate as a developer decision.

**Timeout note:** `LLMSettings.read_timeout_s` is `30.0` seconds (real default in `config/settings.py`), which is the same as the 30 s decision threshold. A run that would be "just over 30 s" may appear as a timeout/error instead of a slow measured value. H4 must record timeout/error distinctly and the runbook must report this limitation; do not silently change `read_timeout_s`.

The choice is recorded in a decision record with the raw numbers. No code default is changed without that record.

### 8.3 Measurement fields

Per run: timestamp, model tag, model digest (if available), fault type, cold/warm, prompt/build ms, resource-gate ms, transport/inference ms, validation ms, total ms, accepted/rejected, error (if any), `llm_running` observed.

Amended 2026-12-22: `fault_type` is recorded on every run/summary row; the current H4 probe uses one representative fault type (`disk_temp_files`) as fixed in code/design §8.2.

---

## 9. No false detection while LLM runs (`llm_running`)

- `LLMFlagProvider` (`backend/src/mendro/planners/llm_flags.py`) is the real in-process flag source (`threading.Event`).
- `Collector` stores `llm_running=self._flags.llm_running()` in `Sample`.
- `LocalLLMRecorder` sets the flag active during generation (`llm_running` guard path already exists).
- V3 must use one shared `LLMFlagProvider` instance anywhere collector and recorder run together.
- **Same-process requirement:** H4 (and any LLM-load probe used for the Part 3 proof) must run in the same process as the collector so the in-process Event is visible to sample collection. A separate CLI process cannot set the collector's `llm_running` flag.
- V3 proof: a no-fault LLM-load-only run shows samples with `llm_running=true` during load and no false incident confirmation / no false planning action attributable to LLM CPU/RAM use.
- The Part 3 query must check `detection_level` / incident evidence for samples where `llm_running=1` during the probe window (not just the count of `llm_running=1` rows).
- The exact detector/planning suppression rule for `llm_running=true` samples is an implementation decision (see Ambiguities) but the acceptance check is mandatory.

---

## 10. VM steps (developer-run, UTM/QEMU VM)

The VM is `mendro-vm` (UTM/QEMU, Ubuntu, SSH access). Snapshots are taken in the UTM app (VM powered off unless stated otherwise). Do not use multipass.

Detailed copy-paste steps are in `docs/V3_VM_RUNBOOK.md`. This section is the high-level map:

- Part 0: prerequisites, UTM snapshot, `git pull`, `make check`.
- Part 1: install Ollama in VM, pull `qwen2.5:7b` and `nomic-embed-text`, loopback-only check.
- Part 2: baseline `mendro.run` no fault (uses real command).
- Part 3: LLM-load-only no-fault check (**BLOCKED** until H4 exists) because `llm_running` is an in-process Event and the probe must share collector process.
- Part 4: five faults one at a time (`make fault-temp/logs/memory/db/config` + `make reset`) with planning capture (**BLOCKED** until H1-H3 exist).
- Part 5: latency measurement and model-size decision by Section 8.2 (**BLOCKED** until H4 exists); rule committed before measurement; `qwen2.5:3b` pre-chosen fallback.
- Part 6: evidence bundle (`metric_sample` count, journal, artifacts) labelled `VM output`.
- Part 7: rollback/cleanup.

No command in V3 executes a fix plan.

---

## 11. What V3 does not do

- No Linux verifier-on-real-evidence run (`V4`).
- No `execute_guard` production wiring, no fix execution, no rollback execution (`V5`).
- No approval issuance for real actions.
- No recovery-validity measurement (`V7`).
- No new detector model features/retraining-policy changes.
- No `policy.yaml` mutation, no mutation-dataset edits, no success-criteria changes.
- No remote access, relay, WhatsApp, or dashboard UI work.
- No cloud LLM enablement by default.
- No change to the "verifier never imports planner/matcher/explain" boundary.

---

## 12. Open item: `memory_leak` has no designed bad row

`T7` reported that `memory_leak` has no designed bad row (designed set has only the good row in that fault group). This limits baseline challenge for `memory_leak`.

**Proposed handling (design only, no dataset edit now):**
- Do not invent a designed bad row in `docs/mutations.md` without a decision record.
- Add more **recorded** `memory_leak` plans during/after V3 by recording real LLM outputs (and optionally rule-table outputs) against VM memory-leak evidence, then manually labelling each as `valid` or `invalid` before adding to evaluation.

## 13. Open item: Check 5 busy signal for live restart plans

Check 5 returns `UNKNOWN` (`RISK_UNKNOWN`) when `busy` is absent from `service_state`. That means live restart plans (`restart_application`, `restart_service`) DEFER until `V4` decides and implements a sourced busy signal in the real Linux `EvidenceSource` (or an explicit approved rule for when busy is knowable). V3/V4 must not assume `busy=false`.
- Store new recordings as append-only JSONL under `evaluation/recorded_plans/` with provenance fields (`origin=recorded`, model tag/digest, prompt/evidence summary, timestamp, label, reviewer note).
- Only after developer review convert selected reviewed rows into mutation-dataset candidates through a new decision record; keep `designed` and `recorded` reported separately.
- A good first recorded bad candidate for `memory_leak` is an LLM plan that targets the wrong process/service, uses a wrong operation, or proposes an unsafe scope root; it must be labelled by developer review, not by the agent.

This keeps the mutation dataset honest while growing real LLM coverage.

---

## 13. Decisions table

| ID | Decision | Status | Notes |
|---|---|---|---|
| V3-D1 | V3 runs after T7 and before V4 | Fixed | Decision 0020 / Objective 3 design. |
| V3-D2 | V3 validates planning only; no fix execution | Proposed (default) | VM safety + Objective 2 scope. |
| V3-D3 | Real EvidenceSource is read-only and minimal | Proposed | Implements existing `EvidenceSource`; no action methods. |
| V3-D4 | Folder/process trackers fed through real tracker APIs (`sample_from_evidence` / `record`) using read-only evidence | Proposed | Aggregate `Sample` lacks per-folder size and per-process RAM%. |
| V3-D5 | One shared `LLMFlagProvider` instance for collector flags and recorder active window | Proposed | Needed for consistent `llm_running`. |
| V3-D6 | Model-size rule is fixed before measurement: choose `qwen2.5:7b` if median warm total < 30s and no resource-gate refusals/timeouts on warm runs; otherwise evaluate `qwen2.5:3b` by same rule; if neither passes, escalate to developer decision | Proposed | Pre-chosen fallback is `qwen2.5:3b`; rule committed before measurement; `read_timeout_s=30.0` equals threshold (report timeout limitation). |
| V3-D7 | New recorded plans are developer-labelled valid/invalid before dataset use | Fixed | ENGINEERING.md §9. |
| V3-D8 | `memory_leak` missing designed bad row handled by reviewed recorded plans, not silent dataset edits | Proposed | Decision record required before any mutation-row change. |
| V3-D9 | V3 evidence bundle includes latency table + llm_running false-detection check + per-fault plan outputs | Proposed | Minimum Objective 2 proof. |
| V3-D10 | VM is UTM/QEMU (`mendro-vm`), snapshots in UTM app, SSH access; not multipass | Fixed (this doc) | User instruction; matches V1/V2 runbooks. |

---

## 14. Ambiguity list

| # | Ambiguity | Why it matters | Proposed default / needed decision |
|---|---|---|---|
| A1 | Directory `size_bytes` semantics for `path_info()` on watched folders | `FolderGrowthTracker.sample_from_evidence()` needs `size_bytes`; directory metadata size is not useful | H1 defines recursive content bytes for watched directory roots (bounded) or H2 uses dedicated probe; approve in H1/H2 plan |
| A2 | `process_info(name)` name mapping | Policy/matcher pass `shopapp.service` but process may be named `uvicorn`/`python` | H1 accepts service name and resolves to process(es) deterministically; document mapping |
| A3 | How multiple same-name processes are aggregated | Affects `ram_pct`/rise | Sum RSS and compute RAM% against total RAM, or report max; choose one rule and test it |
| A4 | `service_state(name)` busy signal source | `busy` absent is allowed but less informative | Omit `busy` unless sourced from a real read-only signal; never guess |
| A5 | Detector/planning suppression rule for `llm_running=true` | "No false detection while model runs" needs a concrete boundary | Do not count `llm_running=true` samples toward incident confirmation/planning evidence; H4 probe must share process/Event with collector; implement/tests in H2/H3/H4 |
| A6 | Which 3-4B fallback tag is installed | Decision rule needs a real candidate | Pre-chosen as `qwen2.5:3b`; pull in Part 1 before measurement. If unavailable, record exact available tag and get developer approval before substituting. |
| A7 | `LLMSettings.read_timeout_s=30.0` equals the 30 s decision threshold | A run just over 30 s may time out instead of producing a measured latency | H4 records timeout/error distinctly; report limitation; no silent settings change. |
| A8 | `config_error` / `memory_leak` live fault evidence for planning may need process/service mapping details | Real VM fault behaviour differs by process name | Exercise all five faults; if a case is blocked by missing harness mapping, record as blocked with output |
| A9 | H5 manual vs scripted evidence bundle | Affects repeatability | Manual checklist acceptable for V3 if commands are exact; script optional |
| A10 | No-fault detection/confirmation under `llm_running` not proven in V3 | Part 3/H4 probe proves `llm_running` flag visibility (stored samples) only; it runs no detector | Treat as open. V4/V7 must run the real detector path with `llm_running` samples and confirm no false detection/confirmation. |

---

## 15. Order of work

| Order | Where | Task | Tests/approval gate |
|---|---|---|---|
| 1 | Mac | H1 read-only `LinuxEvidenceSource` (real interface, no writes) | Tests first; `make check` green; my approval before code and before merge |
| 2 | Mac | H2 live tracker feed using `FolderGrowthTracker.sample_from_evidence` / `ProcessMemoryTracker.sample_from_evidence` | Tests first; `make check` green; my approval before code |
| 3 | Mac | H3 live planning CLI/harness (real evidence + planner chain, record only, no execution) | Tests first; `make check` green; my approval before code |
| 4 | Mac | H4 LLM latency measurement CLI/harness (real Ollama path, model tag arg, warm/cold rows) | Tests first; `make check` green; my approval before code |
| 5 | Mac | H5 evidence-bundle checklist/script + finalize runbook commands | Docs/tests as needed; my approval before VM run |
| 6 | VM | Runbook Part 0-2 (prereqs, Ollama install/pull, baseline no fault) | Paste VM output; stop on failure |
| 7 | VM | Runbook Part 3 (LLM-load-only no-fault false-detection check) | Requires H4/approved probe; paste VM output |
| 8 | VM | Runbook Part 4 (five faults one at a time, plan only) | Requires H1-H3; paste VM output after each fault/reset |
| 9 | VM | Runbook Part 5 (latency + model-size decision by written rule) | Requires H4; decision must follow rule |
| 10 | VM | Runbook Part 6-7 (evidence bundle, cleanup, snapshot/restore) | Paste bundle labelled `VM output`; my approval for V3 closure |

## 16. Done when (V3)

V3 is done when:
- H1-H4 are approved, implemented with tests first, and `make check` passes.
- A minimal read-only `LinuxEvidenceSource` works in VM for required methods.
- `FolderGrowthTracker` and `ProcessMemoryTracker` are fed from live read-only observations and produce non-fabricated rates on the VM.
- Rule table / planner chain produces correct plans for the exercised real faults (no execution).
- LLM latency is measured for `qwen2.5:7b` and fallback candidate if required by rule; model choice follows the pre-written rule and is recorded.
- A no-fault LLM-load run shows `llm_running` flag visibility (Part 3 probe); false detection/confirmation is **not proven** in V3 (open item A10). V4/V7 must run the real detector with `llm_running` samples.
- Evidence bundle (commands, outputs, JSONL artifacts, latency summary) is captured and reviewed.
- VM steps/outputs are reported separately as `VM output`.
- Developer approves V3 closure; Objective 2 can then be marked done and V4 can begin.


## 14. H3 live planning note (RAG)

H3 live planning (`python -m mendro.planners.live`) runs the rule table -> resource gate -> local LLM chain with **RAG off** (`rag_enabled=false` in output). The local LLM recorder is wired without a runbook RAG index. Wiring RAG for live use is deferred to a later H3/V4 step if needed.
