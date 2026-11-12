# Mendro Progress & Tracking

## Current Status
- **Current Track**: Track A (VM-free, MacBook local)
- **Current Phase**: T0 (Foundation)
- **Status**: Planning & Waiting for Approval (No code written yet)

---

## Phase Overview

| Phase | Description | Acceptance Criteria | Status | Sign-off Date |
|---|---|---|---|---|
| **T0** | **Foundation: Repo basics, tooling, models, policy loader, FakeEvidence** | `make check` passes | **IN PROGRESS (Plan submitted)** | - |
| T1 | Mutation list: `docs/mutations.md` with scenarios and expected verdicts | File complete, parsed by test | Not started | - |
| T2 | Verifier: 6 checks, approval record, DEFER wrapper | `make eval-mutations` passes; coverage >= 90%; `mypy --strict` passes | Not started | - |
| T3 | Baselines & evaluation: 3 baselines, `eval/results_fake.csv` | Baseline comparison table generated | Not started | - |
| T4 | Detector & planners: Isolation Forest, thresholds, matcher, rule table | `make detector-report` passes | Not started | - |
| T5 | Explain & notify: Reason-code wording, outbox, email/whatsapp fakes, relay | All fake integration tests pass | Not started | - |
| T6 | Dashboard: Next.js static export on mock data | `make dashboard-build` creates `dashboard/out/` | Not started | - |
| T7 | LLM recorder: Ollama client, constrained JSON output, recorded plans | Plans saved with prompts/evidence | Not started | - |

---

## Phase T0 Detailed Implementation Plan

### 1. Exact Files and Folders to Create

#### Root & Tooling
- `README.md`: Minimal project overview, safety boundary statement, running instructions.
- `pyproject.toml`: Tooling configuration for Ruff (linter/formatter), Mypy (`--strict` on `models/` and `verifier/`), Pytest (with coverage flags), and Import-Linter contracts.
- `Makefile`: Targets as defined in Section 15 of `VM_FREE_TRACK.md`.
- `requirements.txt`: Python package specifications.
- `.gitignore`: Ignoring `.venv/`, `__pycache__/`, `.mypy_cache/`, `.pytest_cache/`, `.ruff_cache/`, `.coverage`, `htmlcov/`, `.env`, `dashboard/out/`, `dashboard/node_modules/`.
- `.env.example`: Example environment variables with empty values.

#### Source Layout (`src/mendro/`)
- `src/mendro/__init__.py`: Package root.
- `src/mendro/models/`:
  - `src/mendro/models/__init__.py`: Exports all enums, core models, and interfaces.
  - `src/mendro/models/enums.py`: Enums (`Operation`, `FaultType`, `CheckStatus`, `Verdict`, `Risk`, `PlanSource`, `ReasonCode`).
  - `src/mendro/models/core.py`: Frozen Pydantic v2 models (`Sample`, `FixPlan`, `CheckResult`, `Decision`, `Approval`, `ActionSpec`) and top-level `Policy` schema.
  - `src/mendro/models/interfaces.py`: Abstract Base Classes (`Planner`, `Verifier`, `EvidenceSource`).
- `src/mendro/config/`:
  - `src/mendro/config/__init__.py`
  - `src/mendro/config/policy.yaml`: Baseline policy matching Section 6 data.
  - `src/mendro/config/loader.py`: YAML loader validating into `ActionSpec` mappings, `protected_targets`, and `thresholds`.
  - `src/mendro/config/settings.py`: Sandbox root settings and safety assertions (sandbox root unset on Mac).
- `src/mendro/evidence/`:
  - `src/mendro/evidence/__init__.py`: Exports `EvidenceSource`, `FakeEvidence`, `EvidenceError`.
  - `src/mendro/evidence/base.py`: Interface definition and exception types.
  - `src/mendro/evidence/fake.py`: Dict-driven `FakeEvidence` implementation for deterministic unit and property tests.
- Stubs for package architecture compliance:
  - `src/mendro/verifier/__init__.py`
  - `src/mendro/planners/__init__.py`
  - `src/mendro/matcher/__init__.py`
  - `src/mendro/explain/__init__.py`
  - `src/mendro/storage/__init__.py`

#### Test Layout (`tests/`)
- `tests/__init__.py`
- `tests/conftest.py`: Fixtures for `FakeEvidence` scenarios, temporary policy files, and sample models.
- `tests/test_models.py`: Verifies model immutability (frozen), type validation, serialization, and enum values.
- `tests/test_policy.py`: Verifies loading `policy.yaml`, schema validation, parsing into `ActionSpec`, rejecting invalid configs.
- `tests/test_evidence.py`: Verifies `FakeEvidence` methods (`metrics`, `service_state`, `resolve_path`, `path_info`, `backup_info`) and `EvidenceError` simulation.
- `tests/test_arch.py`: Verifies forbidden import boundaries via `import-linter`.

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

#### Policy Loader (`src/mendro/config/loader.py`)
- Reads YAML file from disk (default: `src/mendro/config/policy.yaml`).
- Parses top-level fields: `version`, `sandbox_root`, `protected_targets`, `actions`, `thresholds`.
- Iterates over `actions` dictionary, converting keys to `Operation` enum and validating each entry into a frozen `ActionSpec`.
- Validates threshold mappings against required numeric metrics.
- Provides support for testing fixtures to override `sandbox_root` without mutating the default file.

#### FakeEvidence (`src/mendro/evidence/fake.py`)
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

1. `tests/test_models.py`:
   - Instantiation of all enums; verify string representations.
   - Instantiation of all models with valid data.
   - Immutability check: verifying `ValidationError` or `FrozenInstanceError` when attempting to alter fields on instantiated models.
   - Validation checks: verifying invalid types, missing fields, or out-of-range values trigger `pydantic.ValidationError`.
2. `tests/test_policy.py`:
   - Load `src/mendro/config/policy.yaml` and verify all 5 actions parse into `ActionSpec` instances.
   - Verify protected target patterns match the specification.
   - Verify error handling on malformed YAML or missing required keys.
3. `tests/test_evidence.py`:
   - Instantiate `FakeEvidence` with a mock state dictionary.
   - Test `metrics()` returning valid `Sample`.
   - Test `service_state(name)` returning correct state and raising `EvidenceError` for missing service.
   - Test `resolve_path(path)` resolving simulated links and preventing sandbox escape in test mocks.
   - Test `backup_info(path)` verifying checksum match and mismatch responses.
   - Test raising `EvidenceError` when simulated error flag is set.
4. `tests/test_arch.py`:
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
	. .venv/bin/activate && mypy --strict src/mendro/models src/mendro/verifier && mypy src/mendro tests

arch:
	. .venv/bin/activate && lint-imports

test:
	. .venv/bin/activate && pytest --cov=src/mendro --cov-report=term-missing tests/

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
  - `execute_guard` placed in `src/mendro/verifier/approval.py`.

