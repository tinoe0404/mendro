# Mendro Objective 2 Design (Matcher, Rule Table, LLM Recorder, Live Planning)

Commit as `docs/OBJECTIVE2_DESIGN.md`. It covers Objective 2 (`T3`, `T4`, `V3`): deterministic fault matching and rule-based planning (`T3`), the Ollama LLM plan recorder with runbook RAG and resource gate (`T4`), and live planning validation in the VM (`V3`). `ENGINEERING.md` stays the source for architecture principles and dependency rules, `VM_FREE_TRACK.md` stays the source for Mac-track guardrails and contracts, and `docs/decisions/0020-objective3-start-date.md` governs the `T3 -> T4 -> T5 -> T6 -> T7 -> V3 -> V4` build order. If this file and `ENGINEERING.md` or `VM_FREE_TRACK.md` disagree on Objective 2 sequencing or `V3` placement, Decision `0020` wins. Record any decision change in `docs/decisions/`.

---

## 0. Where we are

| Item | State |
|---|---|
| `T0`, Track F, `T1`, `T2` | Done and tagged (`T0-done`, `frontend-v1`, `T1-done`, `T2-done`). |
| `V0` | Done (`mendro-vm`, snapshots `clean-os` and `repo-ready`). No `V0` git tag exists (`missing`). |
| `V1` | Done and tagged (`V1-done`). Snapshot `testbed-ready` exists. |
| `V2` | Live run complete and tagged `V2-run-complete` (not `V2-done`). Objective 1 **CLOSED under Decision `0019` (Option A)**; `0012` criteria not met; findings parked (retrain exclusion `0008` D18, `memory_leak` and `config_error` features, disk fault rates below `0017`, `17.18 h` soak). |
| Objective 2 (`T3`, `T4`, `V3`) | **In progress** (this file). `V3` moves after `T7` per Decision `0020`. |
| Objective 3 start deadline | **1 January 2027** (`18` days from `2026-12-14`, per Decision `0020`). |

---

## 1. Scope and sequencing

### 1.1 Phases covered

| Phase | Where | Scope |
|---|---|---|
| `T3` Matcher, rule table, replay planner | Mac (fakes) | Deterministic fault matching in `backend/src/mendro/matcher/`, rule table and replay planner in `backend/src/mendro/planners/` implementing `Planner` (`models/interfaces.py`), closed `Operation` list, manual trigger path. |
| `T4` LLM planner (recorder) | Mac (Ollama + fakes) | Ollama client with JSON-schema constrained output, Pydantic `FixPlan` validation, runbook RAG (`20` to `30` entries, local embeddings in SQLite, cosine similarity in numpy), resource gate (`ReasonCode.RESOURCES_INSUFFICIENT`), on-demand load/unload, optional cloud adapter (off by default, online only, redacted input), records plans to `evaluation/recorded_plans/` with prompt, evidence, model name, local/cloud flag, and timestamp. **Never executes anything.** |
| `V3` Live planning | VM (developer runs) | Matcher and rule table produce valid plans on real VM faults; local LLM speed measured and model size chosen (`7`–`8B` vs `3`–`4B` fallback if > ~`30 s`); verify no false detection while the model runs (`llm_running=true`). Closes Objective 2. |

### 1.2 Overlap with Objective 3 (`0020`)

Per Decision `0020`, the build order is **`T3 -> T4 -> T5 -> T6 -> T7 -> V3 -> V4`**. `V3` moves after `T7` so that `T3`, `T4`, and the start of Objective 3 (`T5` plan in `PROGRESS.md` and draft of `docs/mutations.md`) fit before **1 January 2027**.

How the overlap is handled:
- `T5`–`T7` (Mac-side verifier and baselines) import only `models`, `evidence`, `config`, and `storage` (enforced by `import-linter` in `backend/pyproject.toml`) and run against `FakeEvidence`, so they do not depend on `V3`.
- `T5` starts after `T3` is done: `designed` mutation rows are written and approved first; `recorded` rows from the LLM are added after `T4` (Decision `0020` §4).
- `V3` runs in the VM after `T7` and closes Objective 2 before `V4` begins.
- `V4`, `V7`, and any changes to the detector, thresholds, percentiles, persistence, features, testbed fault knobs, or `0012` remain out of scope.

---

## 2. Architecture and contracts

### 2.1 Existing contracts (verified in code)

From `backend/src/mendro/models/interfaces.py`, `enums.py`, and `core.py`:
- `Planner.plan(self, fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None`
- `EvidenceSource`: `metrics() -> Sample`, `service_state(name: str) -> dict[str, Any]`, `resolve_path(path: str) -> str`, `path_info(path: str) -> dict[str, Any]`, `backup_info(path: str) -> dict[str, Any]` (errors raise `EvidenceError` from `evidence/base.py`).
- `FixPlan` (frozen): `operation: Operation`, `target: str`, `parameters: dict[str, str]`, `fault_type: FaultType`, `source: PlanSource` (`rule`, `llm`, `replay`, `mutation`), `attempt: int = 1`.
- `Operation` (`StrEnum`): `clear_temp`, `rotate_logs`, `restart_application`, `restart_service`, `rollback_config`.
- `FaultType` (`StrEnum`): `disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`, `config_error`, `unknown`.
- Architecture rules (`backend/pyproject.toml`): `verifier` must never import `planners`, `matcher`, or `explain`; `planners` must never import `verifier`.

### 2.2 Pending contract additions

1. **`ReasonCode.RESOURCES_INSUFFICIENT` (added in `T4`)**: already documented as pending in `ENGINEERING.md` §5 and `VM_FREE_TRACK.md` §5. Returned/logged by the resource gate when free RAM or disk is below threshold to load the local model.
2. **`EvidenceSource.process_info(name: str) -> dict[str, Any]` (approved for `T3`, Decision `0021`)**:
   - Moved forward from `T6` to `T3` so the `T3` matcher can inspect per-process memory/slope for `memory_leak` through `EvidenceSource` (and `T6` verifier check 2 can reuse the same contract).
   - Added to `backend/src/mendro/models/interfaces.py` and implemented in `FakeEvidence` (`backend/src/mendro/evidence/fake.py`) in `T3`.

### 2.3 Planner order

1. **Rule table (`T3`)**: if `fault_type` and matched target satisfy a deterministic rule, return a `FixPlan` (`source=PlanSource.RULE`). Known faults never load the LLM.
2. **Resource gate (`T4`)**: if no rule matches, check whether free RAM and free disk meet minimum thresholds. If not, skip the local model and log `ReasonCode.RESOURCES_INSUFFICIENT`.
3. **Local model (`T4`)**: load Ollama model on demand, run constrained-JSON generation with RAG runbook context, validate with Pydantic `FixPlan`, unload afterwards.
4. **Optional cloud adapter (`T4`)**: off by default (`settings`). Tried only if enabled, online, and the local model was skipped or produced no valid plan, using redacted input.
5. **No plan**: if nothing produces a valid plan, return `None` and log the incident without a plan.

---

## 3. Evidence per fault and current gaps

### 3.1 What exists today (verified in code)

- **Collector (`collector/reader.py`, `PsutilReader`)**: reads system-wide `cpu_pct`, `ram_pct`, `net_kbps` (loopback excluded), and filesystem-wide `disk_pct` on a single `disk_path` (`/sandbox` in VM) plus `disk_growth_pct_per_min` (`collector/rates.py`). No per-folder or per-process breakdown is stored.
- **Storage (`storage/schema.py`, `metric_sample`)**: stores `id`, `ts`, `cpu_pct`, `ram_pct`, `disk_pct`, `disk_growth_pct_per_min`, `net_kbps`, `during_incident`, `llm_running`, `anomaly_score`, `detection_level`. **No** per-folder, per-process, or service-state columns or tables exist.
- **Evidence (`evidence/fake.py`, `FakeEvidence`)**: implements `EvidenceSource` from a scenario `dict`. **No real `EvidenceSource` exists yet.**
- **Flags (`detector/flags.py`, `DetectorFlags`)**: `llm_running()` is currently stubbed to return `False`.

### 3.2 What the V1 testbed supplies

From `testbed/settings.py` (`TestbedSettings`) and `docs/V1_TESTBED_DESIGN.md`:
- `disk_temp_files`: CSV exports accumulating in `/sandbox/app/tmp` (`tmp_dir`).
- `disk_logs`: verbose logs accumulating in `/sandbox/app/logs` (`logs_dir`).
- `memory_leak`: unbounded report cache in `shopapp.service` (FastAPI/uvicorn process).
- `service_down`: `postgresql.service` stopped (`systemctl is-active` non-active).
- `config_error`: `/sandbox/app/config/settings.yaml` edited, with `settings.yaml.bak` and `settings.yaml.bak.sha256` present in `config_dir`.

### 3.3 Evidence table and gap closure

| Fault | Evidence needed by matcher/planner | Exists today | Supplied by V1 testbed | Gap closed in |
|---|---|---|---|---|
| `disk_temp_files` | Folder growth / size in `/sandbox/app/tmp` | `FakeEvidence.path_info` only; collector is filesystem-wide | Files accumulate in `/sandbox/app/tmp` | `T3` on `FakeEvidence`; `V3`/`V4` real `EvidenceSource` |
| `disk_logs` | Folder growth / size in `/sandbox/app/logs` | `FakeEvidence.path_info` only; collector is filesystem-wide | Logs accumulate in `/sandbox/app/logs` | `T3` on `FakeEvidence`; `V3`/`V4` real `EvidenceSource` |
| `memory_leak` | Process memory / slope for `shopapp.service` | `ram_pct` system-wide only; `process_info` approved for `T3` (`0021`) | `shopapp.service` RSS grows | `T3` on `FakeEvidence`; `V3`/`V4` real `EvidenceSource` |
| `service_down` | Service state for `postgresql.service` | `FakeEvidence.service_state` only | `postgresql.service` stopped | `T3` on `FakeEvidence`; `V3`/`V4` real `EvidenceSource` |
| `config_error` | Config path + backup/checksum state | `FakeEvidence.backup_info` only | `settings.yaml` + `.bak` + `.bak.sha256` | `T3` on `FakeEvidence`; `V3`/`V4` real `EvidenceSource` |
| LLM inference flag | `llm_running` boolean on `Sample` | `DetectorFlags.llm_running()` returns `False` | n/a | `T4` real `llm_running` provider / combiner |

*Note on `V3` vs `V4` (Decision `0021`):* `V3` builds the minimal read-only real `EvidenceSource` needed for live planning (folder size/growth, process info, service state); `V4` completes the verifier reads (`resolve_path`, `backup_info`, and remaining verifier checks); and the **verifier uses its own `EvidenceSource` instance** (never shared with the planner/matcher).

### 3.4 Design choice: where folder-growth history lives (for developer approval)

`EvidenceSource.path_info(path)` returns a single point-in-time reading (`dict[str, Any]`), whereas matching `disk_temp_files` vs `disk_logs` requires **folder growth** (delta or rate over time) to distinguish an actively growing folder from a static large folder.

| Option | Where history lives | Pros | Cons |
|---|---|---|---|
| **A (Recommended)** | In-memory ring buffer in `matcher/` (records `(ts, size_bytes)` per candidate folder across `path_info` calls) | No SQLite schema migration; no `EvidenceSource` contract change; works identically on `FakeEvidence` and real `EvidenceSource` | History is in-memory only (resets on process restart) |
| **B** | New SQLite table in `storage/` (e.g. `folder_samples`) | Persists across restarts | Requires schema migration (`user_version = 3`) and couples matcher/collector to storage |
| **C** | Inside `EvidenceSource.path_info(path)` (returns a computed `growth_bytes_per_min` key from internal state or two spaced reads) | Keeps `matcher/` stateless | Puts sampling/timing state inside `EvidenceSource` and adds latency if spaced |

---

## 4. Trigger

- **In `T3` and `T4` (Mac)**: planning uses a **manual trigger path** (`fault_type` + `EvidenceSource` passed into `Planner.plan(fault_type, evidence)` -> `FixPlan | None`, plus a small CLI/recorder entrypoint). This lets `T3` and `T4` be built and tested independently of the detector.
- **Final trigger choice**: how an episode triggers planning in the full pipeline (detector `READY_FOR_PLANNING`, manual trigger, or a detector change) is the open **"decide before V7"** item in Decision `0020` (§7). It is **not** decided here.

---

## 5. Working model and approval gates

Same split working model as V1 and V2 (Decision `0010`): **no coding agent is installed in the VM**.

| Where | Who | Does what |
|---|---|---|
| Mac | Coding agent | Writes `T3`, `T4`, and `V3` code, unit tests with fakes, and docs. Runs `make check` on the Mac. Commits to phase branch (`phase-T3-matcher`, `phase-T4-llm-recorder`, `phase-V3-live-planning`). |
| GitHub | | Carries commits between Mac and VM (when developer pushes). |
| VM | Developer | `git pull`, runs `V3` live steps, pastes output back into `PROGRESS.md` (labelled `"from VM run, pasted by developer"`). |

**Approval gates:**
1. **Plan approval**: write a short plan in `PROGRESS.md` before coding `T3`, `T4`, and `V3` (and confirm `EvidenceSource.process_info` / `ReasonCode.RESOURCES_INSUFFICIENT` contract additions).
2. **`T3` gate**: `"Review the rules"` — developer reviews the matcher rules and rule table.
3. **`T4` gate**: `"Review a sample"` — developer reviews recorded plans in `evaluation/recorded_plans/`. Also developer approves Ollama install on Mac.
4. **`V3` gate**: `"Confirm model size"` — developer confirms `7`–`8B` vs `3`–`4B` model size from VM latency measurements.

---

## 6. Prompt plan, acceptance, risks, and cut order

### 6.1 Prompt plan

| Phase | Mac agent builds | Developer VM steps | Done when |
|---|---|---|---|
| `T3` Matcher & rule table | `matcher/` (fault signatures, target identification), `planners/` (rule table, replay planner, planner chain/order), manual trigger path, unit tests with `FakeEvidence` (no `llm_running` provider in `T3`; built in `T4` so `V3` can test isolation) | None (Mac-only phase) | `make check` passes; deterministic rules match all 5 faults on `FakeEvidence`; replay planner serves recorded/mutation plans; developer approves rules. |
| `T4` LLM recorder | `planners/llm_recorder.py` (or `llm.py`), Ollama client, JSON-schema constrained output, runbook RAG (`20`–`30` entries, SQLite vectors + numpy cosine), resource gate (`ReasonCode.RESOURCES_INSUFFICIENT`), on-demand load/unload, `llm_running` flag provider, optional cloud adapter (off by default, redacted), saves to `evaluation/recorded_plans/` | None (Mac-only phase; developer approves Ollama install on Mac) | `make check` passes; plans saved to `evaluation/recorded_plans/` with prompt, model name, local/cloud, and timestamp; never executes; developer reviews a sample. |
| `V3` Live planning | Minimal real `EvidenceSource` adapters (folder growth, process memory, service state) if not deferred to `V4`, VM smoke/bench script for Ollama latency | `git pull`, snapshot, run matcher + rule table against each triggered fault (`make fault-*` + `make reset`), install/run Ollama in VM, measure plan latency and `llm_running` isolation | Correct rule-table plans on all 5 real faults; LLM speed measured and model size confirmed (`<= ~30 s` target); no false detection while model runs; numbers pasted and labelled. |

### 6.2 Acceptance criteria

- **`T3`**: unit tests pass; `make arch` passes; rule table maps all 5 `FaultType` values to the closed `Operation` list using matched targets; replay planner labels plans `replay`.
- **`T4`**: unit tests pass with fake Ollama/cloud clients; live Mac smoke records valid JSON `FixPlan` entries to `evaluation/recorded_plans/`; resource gate blocks local model load on low RAM/disk with `ReasonCode.RESOURCES_INSUFFICIENT`; cloud adapter is off by default and redacts input.
- **`V3`**: all 5 VM faults yield the expected rule-table `FixPlan`; local LLM latency and chosen model size (`7`–`8B` or `3`–`4B`) are recorded from VM output; `llm_running=true` prevents false detection/retrain contamination during inference.

### 6.3 Risks and cut order

| Risk | Mitigation |
|---|---|
| Local LLM too slow on VM CPU (> `30 s`) | Short prompts, ~`100` token output cap, on-demand load/unload, fall back to `3`–`4B` quantized model; rule table handles known faults without loading the LLM. |
| Schedule slip past `1 January 2027` (`18` days from `2026-12-14`, Christmas week inside) | `V3` already moved after `T7` (`0020`) so `T3` + `T4` + `T5` start fit before `1 January 2027`. |
| `memory_leak` / `config_error` detector misses in `V2` | `T3` and `T4` use the manual trigger path; final trigger choice is deferred to before `V7` (`0020`). |

**Cut order if time runs short** (Decision `0020` §9):
1. Optional cloud adapter (`T4`)
2. RAG breadth (fewer runbook entries in `T4`, still within `20`–`30` or minimal set)
3. Relay and remote dashboard, WhatsApp, settings page and polish (later phases)
4. **Never** cut the verifier (`T5`–`T7`, `V4`), the evaluation (`V7`), or the offline demo (`V6`).

---

## 7. Schedule (from `2026-12-14` to `2027-01-01`)

Today is **`2026-12-14`** (**`18` days** remaining to **`2027-01-01`**, with Christmas week `2026-12-21` to `2026-12-27` inside).

**Real durations from git tags** (`docs/decisions/0020-objective3-start-date.md` §10):
- `T0-done` (`2026-11-13`) to `T1-done` (`2026-11-20`): **`7` days**
- `T1-done` to `T2-done` (`2026-11-23`): **`3` days**
- `T2-done` to `V1-done` (`2026-12-01`): **`8` days**
- `V1-done` to `V2-run-complete` (`2026-12-14`): **`13` days** (`V2-done` tag `missing`)
- `V0` tag: **`missing`**

| Phase | Scope | Estimated duration | Basis (real tag durations) |
|---|---|---|---|
| `T3` | Matcher & rule table (Mac) | `3` days *(estimate)* | `T1` (`3` d), `T2` (`3` d) |
| `T4` | LLM recorder (Mac) | `3–4` days *(estimate)* | `T1` (`3` d), `T2` (`3` d), plus Ollama/RAG setup |
| `T5`–`T7` | Objective 3 Mac phases (start by `2027-01-01`) | `7–9` days *(estimate)* | `T5` `1–3` d, `T6` `3` d, `T7` `3` d |
| `V3` | Live planning (VM, runs after `T7`) | `8–13` days *(estimate)* | `V1` (`8` d), `V2-run-complete` (`13` d) |

---

## 8. Open decisions

| Decision | Owner | Gate / target date | Status |
|---|---|---|---|
| Approve `docs/OBJECTIVE2_DESIGN.md` | Developer | `T3` plan gate (before `T3` starts) | Open |
| Choose where folder-growth history lives (§3.4: Option A, B, or C) | Developer | `T3` plan gate | Open |
| Approve `ReasonCode.RESOURCES_INSUFFICIENT` addition in `T4` | Developer | `T4` plan gate | Open |
| Approve Ollama install on Mac (`T4`) | Developer | `T4` plan gate | Open |
| Local model size (`7`–`8B` vs `3`–`4B`) | Developer | `V3` model-size gate | Open |
| Final episode trigger choice (`READY_FOR_PLANNING` vs manual vs detector change) | Developer | `V7` plan gate (`0020` §7) | Open |
