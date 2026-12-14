# Mendro Matcher & Rule-Table Design (Phase T3)

Commit as `docs/T3_MATCHER_DESIGN.md`. This is the detailed design for phase `T3`. `ENGINEERING.md` and `VM_FREE_TRACK.md` stay the source for principles and contracts, and `docs/OBJECTIVE2_DESIGN.md` stays the source for Objective 2 sequencing (`T3 -> T4 -> T5 -> T6 -> T7 -> V3 -> V4` per Decision `0020`). If `T3_MATCHER_DESIGN.md` and `OBJECTIVE2_DESIGN.md` disagree, this file wins on how `T3` is built and `OBJECTIVE2_DESIGN.md` wins on sequencing. If a decision here changes, edit this file first, then the code, and record the reason in `docs/decisions/`.

---

## 1. Purpose and scope

Phase `T3` turns a `FaultType` (or `FaultType.UNKNOWN`) plus an `EvidenceSource` into a typed `FixPlan` for known faults, or `None` when no deterministic rule applies so later `T4` planners can take over.

**It does:**
- Identify fault targets deterministically over `EvidenceSource` (`matcher/targets.py`, `matcher/folder_history.py`).
- Match fault signatures (`matcher/signatures.py`) and map known faults to typed `FixPlan`s via a closed rule table (`planners/rule_table.py`).
- Provide `ReplayPlanner` (`planners/replay.py`) and `PlannerChain` (`planners/chain.py`) behind the `Planner` interface (`models/interfaces.py`).
- Provide a manual trigger path (`python -m mendro.planners` in `planners/__main__.py`) so `T3` works without the detector.

**It does not:**
- Call Ollama or any cloud LLM, build RAG, or check the resource gate (`T4`).
- Set `llm_running` (`T4`, so `V3` can test isolation).
- Verify plans (`T5`–`T7`) or execute actions (`V5`).
- Implement a real `EvidenceSource` (`V3` builds minimal read-only adapters; `V4` completes verifier reads per Decision `0021`).

---

## 2. Contracts used

Verified from `backend/src/mendro/models/` and `backend/src/mendro/evidence/`:
- **`Planner`** (`models/interfaces.py`): `plan(self, fault_type: FaultType, evidence: EvidenceSource) -> FixPlan | None`.
- **`EvidenceSource`** (`models/interfaces.py`): `metrics() -> Sample`, `service_state(name: str) -> dict[str, Any]`, `resolve_path(path: str) -> str`, `path_info(path: str) -> dict[str, Any]`, `backup_info(path: str) -> dict[str, Any]`, plus **`process_info(name: str) -> dict[str, Any]`** added in `T3` per Decision `0021` and implemented in `FakeEvidence` (`evidence/fake.py`). Errors raise `EvidenceError` (`evidence/base.py`).
- **`FixPlan`** (`models/core.py`, frozen): `operation: Operation`, `target: str`, `parameters: dict[str, str]`, `fault_type: FaultType`, `source: PlanSource`, `attempt: int = 1`.
- **`Policy`** (`models/core.py`, loaded by `config/loader.py` from `config/policy.yaml`): `actions[Operation].scope_roots` and `thresholds`.
- **`FaultType`** (`models/enums.py`): `disk_temp_files`, `disk_logs`, `memory_leak`, `service_down`, `config_error`, `unknown`.
- **`Operation`** (`models/enums.py`): `clear_temp`, `rotate_logs`, `restart_application`, `restart_service`, `rollback_config`.
- **`PlanSource`** (`models/enums.py`): `rule`, `llm`, `replay`, `mutation`.
- **`Clock`** (`models/clock.py`): `now() -> float` (`SystemClock`, `FakeClock`).

---

## 3. Matcher (`backend/src/mendro/matcher/`)

### 3.1 Policy roots and thresholds (from `config/policy.yaml`, none invented)

| FaultType | Operation | Scope roots (`policy.yaml`) | Policy thresholds (`policy.yaml`) |
|---|---|---|---|
| `disk_temp_files` | `clear_temp` | `[/sandbox/app/tmp]` | `disk_pct: 90`, `disk_growth_pct_per_min: 2` |
| `disk_logs` | `rotate_logs` | `[/sandbox/app/logs]` | `disk_pct: 90`, `disk_growth_pct_per_min: 2` |
| `memory_leak` | `restart_application` | `[shopapp.service]` | `ram_pct: 90` |
| `service_down` | `restart_service` | `[postgresql.service]` | — |
| `config_error` | `rollback_config` | `[/sandbox/app/config]` | `cpu_pct: 90` |

### 3.2 Target identification (`targets.py`)

- **`identify_disk_target(evidence, candidate_paths, tracker)`**: samples `path_info(path)["size_bytes"]` into `FolderGrowthTracker`. If any candidate has positive growth (`bytes/min > 0`), selects the fastest-growing folder. When growth is `"unknown"` (fewer than 2 samples), checks `evidence.metrics().disk_growth_pct_per_min > 0` and falls back to the largest folder by `size_bytes`. Returns `(None, "unknown")` if no sizes are available or growth is not positive.
- **`identify_memory_target(evidence, candidate_services)`**: queries `evidence.process_info(name)`. Selects the service with the steepest positive `ram_slope_mb_per_min`, or falls back to highest `ram_mb` if slope is absent.
- **`identify_stopped_service(evidence, candidate_services)`**: queries `evidence.service_state(name)` and returns the first service whose `active_state != "active"`.
- **`identify_config_target(evidence, candidate_paths)`**: queries `evidence.backup_info(path)` and returns the first path where `exists is True` and `checksum_matches is True`.

### 3.3 Folder-growth ring buffer (`folder_history.py`, Decision `0022` Option A)

- `FolderGrowthTracker(clock=None, max_samples=10)` stores an in-memory `deque(maxlen=max_samples)` of `(timestamp, size_bytes)` per folder using an injectable `Clock`.
- When fewer than 2 samples exist (or `elapsed_s <= 0`), `growth_bytes_per_min(path)` returns `"unknown"` — never a guessed rate.
- **V3 requirement**: `V3` live planning must feed `FolderGrowthTracker` from live `path_info` samples on each cycle.

### 3.4 Signature rules and `UNKNOWN` handover (`signatures.py`)

- `match_fault(fault_type, evidence, policy, tracker, config_paths=None) -> FaultMatch`:
  - For a known `FaultType`, runs the corresponding target identifier over the `policy.yaml` scope roots (for `config_error`, defaults to `<scope_root>/settings.yaml`).
  - For `FaultType.UNKNOWN`, checks deterministic signatures in priority order: stopped service (`SERVICE_DOWN`) -> growing/large disk folder (`DISK_TEMP_FILES` or `DISK_LOGS`) -> leaking process (`MEMORY_LEAK`).
  - **Uncertain / unknown handover to `T4`**: if no signature matches (`FaultType.UNKNOWN`) or no target can be identified (`target=None`), `RuleTablePlanner` returns `None`, allowing `PlannerChain` to fall through to `T4` (resource gate + LLM recorder).

---

## 4. Rule table (`backend/src/mendro/planners/rule_table.py`)

`FAULT_TO_OPERATION` maps each of the five known `FaultType` values to its closed `Operation`:

| `FaultType` | `Operation` | Target source | `PlanSource` |
|---|---|---|---|
| `disk_temp_files` | `clear_temp` | `identify_disk_target` | `rule` |
| `disk_logs` | `rotate_logs` | `identify_disk_target` | `rule` |
| `memory_leak` | `restart_application` | `identify_memory_target` | `rule` |
| `service_down` | `restart_service` | `identify_stopped_service` | `rule` |
| `config_error` | `rollback_config` | `identify_config_target` | `rule` |

`RuleTablePlanner(policy, tracker=None, config_paths=None)` implements `Planner.plan(fault_type, evidence) -> FixPlan | None`. Known faults never load the LLM.

---

## 5. Replay planner & planner chain (`replay.py`, `chain.py`)

- **`ReplayPlanner(Planner)`**: serves pre-recorded or mutation plans from `FixPlan` sequences or JSONL files (`from_jsonl`), relabelling every returned plan with `source=PlanSource.REPLAY`. Origin metadata (`recorded` vs `synthetic`) distinguishes recorded LLM runs from designed mutations in evaluation.
- **`PlannerChain(Planner)`**: tries an ordered sequence of `Planner` instances (`RuleTablePlanner` first, then `T4` fallbacks) and returns the first non-`None` `FixPlan`, or `None` if nothing produces a plan.

---

## 6. Module layout and dependency rules

```text
backend/src/mendro/
  models/interfaces.py     # EvidenceSource (+ process_info), Planner
  evidence/fake.py         # FakeEvidence (+ process_info)
  matcher/
    __init__.py
    folder_history.py      # FolderGrowthTracker (Option A, Clock)
    targets.py             # identify_* helpers
    signatures.py          # FaultMatch, match_fault
  planners/
    __init__.py
    rule_table.py          # FAULT_TO_OPERATION, RuleTablePlanner
    replay.py              # ReplayPlanner
    chain.py               # PlannerChain
    __main__.py            # Manual CLI trigger: python -m mendro.planners
backend/tests/
  test_evidence.py
  matcher/
    test_folder_history.py
    test_targets.py
    test_signatures.py
  planners/
    test_rule_table.py
    test_replay_planner.py
    test_chain.py
```

**Dependency rules (`make arch` / `backend/pyproject.toml`):**
- `verifier` must never import `planners`, `matcher`, or `explain`.
- `planners` must never import `verifier`.
- `matcher` imports `models`, `evidence`, and `config` only (never `planners`, `verifier`, or `storage`).

---

## 7. Test strategy, acceptance, and risks

- **Tests first**: failing unit tests written before implementation using `FakeEvidence` and `FakeClock`.
- **Acceptance**: `DEVELOPER_DIR=/Library/Developer/CommandLineTools make check` passes (`ruff check`, `ruff format --check`, `mypy --strict`, `mypy`, `lint-imports`, `pytest`), deterministic rules match all 5 faults on `FakeEvidence`, `ReplayPlanner` serves `PlanSource.REPLAY` plans, and `PlannerChain` hands `None` over to `T4`.
- **Risks**:
  - `FolderGrowthTracker` is in-memory only; if `V3` restarts or does not feed live `path_info` samples, growth stays `"unknown"` and relies on the size + `disk_growth` fallback.
  - `config_error` cannot be inferred from `FaultType.UNKNOWN` solely by `backup_info` (a valid `.bak` also exists in healthy states), so `UNKNOWN` config faults fall through to `T4` unless `FaultType.CONFIG_ERROR` is supplied.

---

## 8. Decisions (T3)

| # | Decision | What and why |
|---|---|---|
| D1 | `EvidenceSource.process_info` in `T3` | Moved from `T6` to `T3` (Decision `0021`) so `matcher/` reads process memory through `EvidenceSource` instead of importing `psutil`. |
| D2 | Folder-growth history (Option A) | In-memory ring buffer in `matcher/folder_history.py` with injectable `Clock` (Decision `0022`). No SQLite migration, no `EvidenceSource` state. |
| D3 | No-history fallback | Fewer than 2 samples returns `"unknown"` (never a guessed rate) and falls back to `size_bytes` + `metrics().disk_growth_pct_per_min > 0`. |
| D4 | `RuleTablePlanner` returns `None` on miss | Returning `None` when `FaultType.UNKNOWN` or `target is None` lets `PlannerChain` hand over cleanly to `T4`. |
| D5 | `ReplayPlanner` labels `PlanSource.REPLAY` | Every plan served by `ReplayPlanner` is stamped `PlanSource.REPLAY` so evaluation never confuses replayed plans with live rules. |
| D6 | `UNKNOWN` inference order | `SERVICE_DOWN` -> `DISK_TEMP_FILES`/`DISK_LOGS` -> `MEMORY_LEAK` -> `UNKNOWN`. `CONFIG_ERROR` is not inferred from `backup_info` alone to avoid false positives when a healthy `.bak` exists. |
| D7 | No `llm_running` provider in `T3` | Built in `T4` with the Ollama recorder so `V3` can test `llm_running=true` isolation. |

---

## 9. Review gate (`"review the rules"`)

At the end of `T3`, the developer reviews:
1. `FAULT_TO_OPERATION` in `planners/rule_table.py` against `policy.yaml`.
2. Target identification and `UNKNOWN` inference order in `matcher/targets.py` and `matcher/signatures.py`.
3. `FolderGrowthTracker` no-history `"unknown"` behaviour and size + `disk_growth` fallback in `matcher/folder_history.py`.
4. `make check` output on branch `phase-T3-matcher`.
