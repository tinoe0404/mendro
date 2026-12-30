# Phase T8 Design: Explain, Notify, and Relay

- **Phase:** T8 (Objective 4, Mac track — pure logic, fakes, and local test servers only)
- **Branch:** `phase-T8-explain-notify`
- **Status:** Revised draft awaiting final developer approval (no code written, no packages installed)
- **Decisions recorded:** D1–D9 approved (`2026-12-29`) — see Section 13.
- **Related docs:** `docs/ENGINEERING.md`, `docs/VM_FREE_TRACK.md`, `docs/ROADMAP.md`, `docs/FRONTEND_SPEC.md`, `docs/FRONTEND_HANDOFF.md`, `docs/decisions/` (notably reserved Decision `0007`, plus `0001`, `0002`, `0025`, `0028`, `0029`, `0030`, `0031`).

---

## 0. Current Baseline & Existing Code

Everything T8 touches as of tag `V4-done` (`main` at `e4b1909`):

| Area | Path | Current state |
| --- | --- | --- |
| Enums | `backend/src/mendro/models/enums.py` | `Operation` (5), `FaultType` (6), `CheckStatus` (3: `PASS`, `FAIL`, `UNKNOWN`), `Verdict` (3), `Risk` (3), `PlanSource` (4), `ReasonCode` (**18** values including `RESOURCES_INSUFFICIENT`). |
| Models | `backend/src/mendro/models/core.py` | Frozen Pydantic models: `Sample`, `FixPlan`, `CheckResult`, `Decision`, `Approval`, `ActionSpec`, `Policy`. **Does not exist yet:** `Incident`, `IncidentStatus`, `Execution`, `Notification`, `AuditEntry`. |
| Interfaces | `backend/src/mendro/models/interfaces.py` | `EvidenceSource`, `Planner`, `Verifier`. **Does not exist yet:** `ConnectivityProbe`, `NotificationSender`, `OutboxRepository`. |
| Approval guard | `backend/src/mendro/verifier/approval.py` | `execute_guard()` returns `APPROVAL_TAMPERED` for **two** non-signature conditions: (1) `approval.plan_hash != plan_hash(plan)` (SHA-256 mismatch), and (2) `approval.policy_version != policy.version` (policy version changed since approval). |
| Settings | `backend/src/mendro/config/settings.py` | `CollectorSettings`, `DetectorSettings`, `MatcherSettings`, `LLMSettings` (`model_tag="qwen2.5:3b"`, `ollama_base_url="http://127.0.0.1:11434"`, `connect_timeout_s=5.0`, `read_timeout_s=30.0`, `max_response_bytes=65_536`, `max_tokens=100`, `min_free_ram_mb=6144`, `min_free_disk_mb=8192`), `VerifierSettings`, `Settings`. **Does not exist yet:** `ExplainSettings`, `NotifySettings`, `RelaySettings`. |
| Storage | `backend/src/mendro/storage/schema.py` | `LATEST_VERSION = 2`. `_migration_v1` creates `metric_sample`; `_migration_v2` adds `detection_level`. Migration runner keyed by `PRAGMA user_version` with `StorageError`. |
| Storage repo | `backend/src/mendro/storage/sample_repository.py` | `SqliteSampleRepository` (samples only). **Does not exist yet:** outbox repository. |
| LLM recorder | `backend/src/mendro/planners/llm_recorder.py` | `OllamaTransport`, `HttpOllamaTransport`, `LLMGenerationResult`, `LLMRecorderError`, `build_structured_prompt()`. Uses `httpx.Client` with loopback validation and response cap. |
| Explain package | `backend/src/mendro/explain/` | Empty stub (`__init__.py` only). |
| Notify package | `backend/src/mendro/notify/` | Empty stub (`__init__.py` only). |
| Relay app | `relay/` | `relay/README.md` only (no Python files yet). |
| Env template | `backend/.env.example` | Contains only `MENDRO_ENV` and `MENDRO_SANDBOX_ROOT`. |
| Frontend types | `frontend/src/lib/types.ts` | `REASON_CODES` (18), `CHECK_STATUSES` (4, adds `NOT_RUN`), `INCIDENT_STATUSES` (9), `Sample`, `ScoredSample`, `FixPlan`, `CheckResult`, `Decision`, `Execution`, `Notification`, `AuditEntry`, `Incident`, `Overview`, `Settings`, `Role`, `Account`, `MachineStatus`, `RemoteIncidentSummary`, `IncidentCount`. |
| Frontend wording | `frontend/src/lib/reasonCodes.ts` | `REASON_CODE_DESCRIPTIONS: Record<ReasonCode, { owner: string; technical: string }>` for all 18 codes; `getReasonCodeDescription()`. |
| Frontend labels | `frontend/src/lib/names.ts`, `frontend/src/lib/outcomeText.ts`, `frontend/src/lib/alertText.ts` | `FAULT_TYPE_NAMES`, `OPERATION_NAMES`, `INCIDENT_STATUS_NAMES`, `VERDICT_NAMES`, `VERIFIER_CHECKS`, `outcomeHeadline()`, `outcomeSubtext()`, `CHANNEL_INFO` (`email`, `whatsapp`). *(Note: `frontend/src/lib/faultNames.ts` referenced in `FRONTEND_SPEC.md` does not exist; fault names live in `frontend/src/lib/names.ts`.)* |
| Frontend contract test | `frontend/tests/contract.test.ts` | Parses `backend/src/mendro/models/enums.py` and checks all enums (including all 18 `ReasonCode` values). **Does not yet test wording parity.** |
| Architecture rules | `backend/pyproject.toml` | `import-linter` contracts enforce `verifier` cannot import `planners`, `matcher`, `explain`; `models` cannot import any other layer; `storage` cannot import `collector`, `verifier`, `planners`, `matcher`, `explain`, `api`, `notify`, `executor`, `evidence`, `config`, `detector`. |

**Non-changes enforced by this design:** T8 does **not** edit `policy.yaml`, `docs/mutations.md`, detector/matcher/verifier thresholds, `docs/decisions/success-criteria.md`, `models/enums.py`, or `models/core.py`. Proposed contract additions are listed in Section 12 for approval.

---

## 1. Wording: Single Source of Truth (D1, D2)

### 1.1 Rule

- **Single source of truth (D2):** one committed JSON file, `backend/src/mendro/explain/wording.json`, holds:
  1. every `ReasonCode` (all 18 values in `backend/src/mendro/models/enums.py`) with `owner` and `technical` strings,
  2. every outcome (`APPROVE`, `BLOCK`, `DEFER`, `no_plan`, `not_run`, `fixed`, `fix_failed`, `rolled_back`, `undo_failed`) with its `owner` string, optional `follow_up` (`rolled_back`), and `urgent` flag,
  3. the 3 reversible `undo_sentences` (`clear_temp`, `rotate_logs`, `rollback_config`),
  4. the 6 plain-language `fault_sentences` (`FaultType`), and
  5. the 5 plain-language `operation_names` (`Operation`).
- Urgent messages (`undo_failed`) always **start with `"Urgent"`** (outcome sentence placed before fault sentence).
- `IncidentRecord` rejects `rolled_back` **and** `undo_failed` for restart actions or with no plan, and rejects `not_run` without a `guard_reason_code` or failing/unknown check.
- Python (`backend/src/mendro/explain/reason_codes.py`) loads and validates `wording.json` at import time (asserting exact key parity with `ReasonCode` and outcome keys).
- The frontend test (`frontend/tests/reason-code-wording.test.ts`) reads `backend/src/mendro/explain/wording.json` directly (no Python execution needed in `npm test`) and asserts exact string parity with `REASON_CODE_DESCRIPTIONS` in `frontend/src/lib/reasonCodes.ts`.
- **Owner-facing sentences (D1):**
  - Must be true for **both `BLOCK` and `DEFER`** — use `"Mendro did not run this fix because..."` rather than `"stopped"` or `"deferred"` (except `OK`, which approved the fix, and `RESOURCES_INSUFFICIENT`, which skipped the local helper).
  - Must contain no raw enum names, no `snake_case`, no `UPPER_CASE` tokens, and no technical jargon.
  - `APPROVAL_TAMPERED` reflects `backend/src/mendro/verifier/approval.py`: it is a **plan hash mismatch or policy version change**, **not** a cryptographic signature.

### 1.2 Full Wording Table — All 18 `ReasonCode` Values

| `ReasonCode` | Plain-language sentence (`owner`) | Technical one-liner (`technical`) |
| --- | --- | --- |
| `OK` | Everything checked out safely, and the fix was approved. | All verifier checks passed within policy boundaries. |
| `SCHEMA_INVALID` | Mendro did not run this fix because the proposed plan was incomplete. | Plan validation failed schema or parameter structure checks. |
| `PROBLEM_NOT_PRESENT` | Mendro did not run this fix because the problem was no longer detected. | Current system telemetry shows metric values inside normal thresholds. |
| `EVIDENCE_MISSING` | Mendro did not run this fix because system readings were incomplete. | Required telemetry readings and system state could not be gathered. |
| `ACTION_NOT_ALLOWED_FOR_FAULT` | Mendro did not run this fix because this action is not allowed for this problem. | Operation is not mapped to the detected fault type in policy specification. |
| `TARGET_PROTECTED` | Mendro did not run this fix because it would touch a protected file. | Target path matches a protected path pattern in policy configuration. |
| `TARGET_OUT_OF_SCOPE` | Mendro did not run this fix because the target location is outside permitted folders. | Target path does not reside within allowed scope roots for this action. |
| `TARGET_UNRESOLVED` | Mendro did not run this fix because the target location could not be confirmed safely. | Target path validation failed due to missing directory or symbolic reference. |
| `RISK_TOO_HIGH` | Mendro did not run this fix because the estimated risk exceeds the safety limit. | Action risk level exceeds maximum allowed threshold in policy. |
| `RISK_UNKNOWN` | Mendro did not run this fix because the safety risk could not be determined. | Risk assessment returned unknown risk classification. |
| `NO_RECOVERY` | Mendro did not run this fix because there was no way to undo the action if needed. | Action specification lacks an undo or recovery procedure. |
| `RECOVERY_UNVERIFIED` | Mendro did not run this fix because the undo step could not be confirmed. | Recovery procedure verification failed pre-execution check. |
| `VERIFIER_ERROR` | Mendro did not run this fix because an unexpected error happened during the safety check. | Internal error raised during verifier check execution. |
| `VERIFIER_TIMEOUT` | Mendro did not run this fix because the safety check took too long. | Verification check execution exceeded allotted timeout window. |
| `APPROVAL_EXPIRED` | Mendro did not run this fix because the approval expired before the fix started. | Approval expiry timestamp passed before execution. |
| `APPROVAL_TAMPERED` | Mendro did not run this fix because the plan or the safety rules changed after it was approved. | Plan hash mismatch or policy version changed since the approval was issued. |
| `TARGET_CHANGED` | Mendro did not run this fix because the target changed after it was checked. | Approved resolved target no longer matches the target before execution. |
| `RESOURCES_INSUFFICIENT` | Mendro skipped the local helper because the computer does not have enough free memory or disk space right now. | Available RAM or free disk space is below the minimum threshold required to load the local LLM. |

*Note on frontend alignment:* Existing strings in `frontend/src/lib/reasonCodes.ts` will be updated in Task `T8-2` (once approved) so they match `wording.json` verbatim.

### 1.3 Full Wording Table — Outcomes

| Outcome key | Produced by | Urgent? | Plain-language sentence |
| --- | --- | --- | --- |
| `APPROVE` | Verifier (`T6`/`V4`) | No | All safety checks passed, and Mendro approved the fix. |
| `BLOCK` | Verifier (`T6`/`V4`) | No | Mendro blocked the proposed fix because it did not pass all safety checks. |
| `DEFER` | Verifier (`T6`/`V4`) | No | Mendro held the fix and ran nothing because the safety checks could not be completed. |
| `no_plan` | Planner chain (`T3`/`T4`/`V3`) | No | Mendro noticed an issue but could not prepare a safe automatic fix, so nothing was changed. |
| `not_run` | **`execute_guard` (`T6`/`V5`)** | No | Mendro approved this fix earlier, but did not run it because the safety check before running refused it. |
| `fixed` | **Executor (`V5`)** | No | Mendro ran the approved fix and confirmed the problem is cleared. |
| `fix_failed` | **Executor (`V5`)** | No | The approved fix ran, but the problem did not clear. Please check this computer. |
| `rolled_back` | **Executor (`V5`)** | No | The fix did not solve the problem. *[Action-specific undo sentence — see Section 1.4.]* Please check this computer. |
| `undo_failed` | **Executor (`V5`)** | **Yes (urgent)** | Urgent: the fix did not solve the problem, and Mendro could not undo it cleanly. Please check this computer right away. |

*Notes:*
- **For `not_run` (`execute_guard` refused):** the template always says nothing was run and appends the exact Section 1.2 `owner` sentence for the refusing `ReasonCode` (`APPROVAL_EXPIRED`, `APPROVAL_TAMPERED`, `TARGET_CHANGED`, or the failing/unknown re-verify check).
- **V5 produces:** `not_run` (when `execute_guard` refuses before `do()`), `fixed`, `fix_failed` (defined below), `rolled_back`, and `undo_failed` (urgent). The earlier four outcomes (`APPROVE`, `BLOCK`, `DEFER`, `no_plan`) are produced before execution by the planner/verifier.
- **Exact definition of `fix_failed`:** the approved fix ran (`do()` executed) and the post-action `check()` failed (fault did not clear or something else got worse), with no undo applied. For `restart_application` and `restart_service`, a failed check is **always `fix_failed`**, **never `rolled_back`**. The `rolled_back` outcome applies **only** to `clear_temp`, `rotate_logs`, and `rollback_config` when an undo step ran and succeeded. When an undo step *was* attempted on one of those three actions and failed or raised an error, the outcome is `undo_failed` (urgent).

### 1.4 What Undo Really Does (All 5 Actions from `policy.yaml`)

Mendro must **never** say *"put things back"* when that is not true. Only the three reversible file/config actions can ever produce `rolled_back`:

| Operation | `policy.yaml` `recovery_step` | What undo really does | Can produce `rolled_back`? | `rolled_back` undo sentence |
| --- | --- | --- | --- | --- |
| `clear_temp` | `restore_from_quarantine` | Moves quarantined files back using the manifest. | Yes | Mendro put the temporary files back from quarantine. |
| `rotate_logs` | `restore_from_archive` | Restores the log file from the compressed archive. | Yes | Mendro put the previous log file back from the archive. |
| `rollback_config` | `restore_current_copy` | Restores the saved copy of the config file from before the rollback. | Yes | Mendro put the previous settings file back. |
| `restart_application` | `restart_previous_state` | Restarts `shopapp.service` again; **cannot restore lost in-memory state** (cache or active sessions). | **No** (always `fix_failed` on failed check) | — |
| `restart_service` | `restart_again_or_report` | Retries restarting `postgresql.service` or reports to the owner; **cannot undo a restart that already happened**. | **No** (always `fix_failed` on failed check) | — |

---

## 2. Incident Record (D7)

An explanation is built strictly from structured data — never from raw logs or free-form planner prose.

### 2.1 Fields Required to Build an Explanation

| Field | Type | Source / Meaning | Exists today? |
| --- | --- | --- | --- |
| `incident_id` | `str` | Stable ID (e.g. `INC-0042`) | **No** (frontend `Incident.id` only) |
| `machine_id` | `str` | Machine identifier for alerts & relay | **No** (frontend `MachineStatus.id` only) |
| `fault_type` | `FaultType` | Detected/matched fault | Yes (`enums.FaultType`) |
| `opened_at` | `float` | POSIX seconds when incident opened (Decision `0001`) | Yes (frontend only; no backend `Incident`) |
| `closed_at` | `float \| None` | POSIX seconds when closed/resolved | Yes (frontend only; no backend `Incident`) |
| `plan` | `FixPlan \| None` | Proposed fix (`operation`, `target`, `parameters`, `fault_type`, `source`, `attempt`) | Yes (`core.FixPlan`) |
| `decision` | `Decision \| None` | Verifier verdict (`verdict`, 6 `CheckResult` items, `policy_version`, `decided_at`) | Yes (`core.Decision`, `core.CheckResult`) |
| `outcome_key` | `APPROVE \| BLOCK \| DEFER \| no_plan \| not_run \| fixed \| fix_failed \| rolled_back \| undo_failed` | Outcome from planner/verifier, `execute_guard`, or V5 executor | **No** (T8 local model) |
| `before_sample` | `Sample \| None` | Metric snapshot before execution | Yes (`core.Sample`) |
| `after_sample` | `Sample \| None` | Metric snapshot after execution | Yes (`core.Sample`) |
| `rolled_back` | `bool` | Whether executor triggered undo | **No** (frontend `Execution.rolled_back` only) |
| `rollback_succeeded` | `bool \| None` | Whether undo succeeded cleanly (`False` maps to `undo_failed`) | **No** (**V5 must supply**) |
| `action_error` | `str \| None` | Short non-sensitive failure summary from executor | **No** (**V5 must supply**) |
| `retry_of` | `str \| None` | Previous `incident_id` / attempt link if retried after `BLOCK` | **No** |

### 2.2 Placement (D7)

`IncidentRecord` stays inside `backend/src/mendro/explain/record.py` as a frozen Pydantic model composing the existing frozen models (`FaultType`, `FixPlan | None`, `Decision | None`, `Sample | None`). `backend/src/mendro/models/core.py` is **not** modified in T8.

### 2.3 What V5 (Executor) Must Supply

When V5 adds the executor and outcome check, it must populate and pass to `explain`:
1. `before_sample: Sample` (captured right before `do()`).
2. `after_sample: Sample | None` (captured after settle window when running `check()`).
3. Outcome mapping: `not_run` (`execute_guard` refused), `fixed`, `fix_failed`, `rolled_back`, or `undo_failed` (urgent). *(Mapping into frontend `Execution.outcome` — which currently only has `'fixed' | 'failed_rolled_back' | 'not_run'` — is reconciled in Decision `0007` / V6.)*
4. `rolled_back: bool` and `rollback_succeeded: bool | None`.
5. `started_at: float` and `finished_at: float` (POSIX seconds, injected clock).
6. Resolved target string used at execution time (already carried by `Approval.resolved_target`).
7. Stable `incident_id` linking plan, decision, execution, explanation, and notifications (resolving `FRONTEND_HANDOFF.md` §6.2).

---

## 3. Explanation Generation (D8)

### 3.1 Official Explanation: Always-Available Fixed Template

`build_template_explanation(record: IncidentRecord) -> ExplanationResult` is pure, deterministic, synchronous, and requires no network or LLM.

**The fixed template is ALWAYS:**
- the **official explanation** of the incident, and
- the **only text ever sent in alerts** (email and WhatsApp).

It assembles up to 4 short sentences from structured fields only:
1. **What happened:** plain name for `record.fault_type` (e.g. *"Temporary files filled the disk."*).
2. **Outcome sentence:** exact sentence from Section 1.3 for `record.outcome_key` (with urgent prefix when `outcome_key == "undo_failed"`).
3. **Reason sentence(s):** for `BLOCK` or `DEFER`, the exact Section 1.2 `owner` sentence for every `CheckResult` whose status is `FAIL` (or `UNKNOWN` when verdict is `DEFER`), deduplicated in check order. For `no_plan`, include `RESOURCES_INSUFFICIENT` wording if the resource gate skipped the local model.
4. **Metrics / action summary (when present):** plain-language action name (matching `OPERATION_NAMES` in `frontend/src/lib/names.ts`) and bounded numeric readings (`before_sample.disk_pct` -> `after_sample.disk_pct`, rounded to 1 decimal).

`ExplanationResult` (frozen):
- `text: str` — **always** the fixed template text (official explanation, used in alerts).
- `urgent: bool` — `True` when `outcome_key == "undo_failed"`.
- `facts_hash: str` — SHA-256 of canonical structured facts used to generate it.
- `ai_summary: str | None` — optional separate paraphrase from the local model (`None` by default). **Never** replaces `text` and **never** sent in alerts.
- `ai_label: Literal["AI-written"] | None` — `"AI-written"` whenever `ai_summary` is non-`None`.
- `ai_fallback_reason: str | None` — `None` if AI wording succeeded and passed grounding, else one of `"disabled"`, `"resources_insufficient"`, `"timeout"`, `"error"`, `"grounding_failed"`.

### 3.2 Optional Local Model Wording (Off by Default, Separate & Labelled)

Reuses existing T4/V3 infrastructure (D8 — `make arch` must pass; `verifier` never imports `explain` or `planners`):
- `LLMSettings` (`qwen2.5:3b` per Decision `0029`, loopback `127.0.0.1:11434`, `max_response_bytes`, `max_tokens`).
- `ResourceGate` (`backend/src/mendro/planners/resource_gate.py`) — checks free RAM and disk before loading; skips with `ReasonCode.RESOURCES_INSUFFICIENT` if insufficient.
- `LLMFlagProvider` (`backend/src/mendro/planners/llm_flags.py`) — keeps `llm_running = True` during wording generation so the collector/detector never mistakes wording load for a fault.
- `OllamaTransport` protocol (`backend/src/mendro/planners/llm_recorder.py`) — fake transport in all T8 tests; zero real HTTP calls.
- **Off by default:** `ExplainSettings.llm_wording_enabled: bool = False`.
- **Always parses structured JSON:** `OllamaTransport.generate()` uses `"format": _PARAPHRASE_SCHEMA`, so `build_explanation()` parses `generated.raw_text` as JSON and accepts **only** `{"summary": "<non-empty string>"}` (no extra keys, no plain-text fallback).
- **Gate & flags required:** when `llm_wording_enabled=True`, `resource_gate` and `flag_provider` are required (otherwise returns `ai_fallback_reason="disabled"` without calling the transport).
- **Grounding check:** also enforces required reason keywords for `BLOCK`/`DEFER`, forbids false `"fixed"` claims across non-fixed outcomes, and enforces `no_plan` wording.

**Input allowlist:** The prompt contains only the structured `template_text` and the canonical `AllowedFacts` dictionary (plain fault name, plain action name, verdict/outcome, reason sentences, rounded numeric readings). Raw logs, file contents, and credentials are never passed to the model.

### 3.3 Grounding Check & Known Limitation

Before populating `ai_summary`, `verify_explanation_grounding(candidate: str, facts: AllowedFacts) -> GroundingCheck` runs deterministic checks:
1. **Non-empty and bounded length:** `10 <= len(candidate.strip()) <= 600` characters, plain text (no markdown code blocks, URLs, or control chars).
2. **No invented numbers:** Every numeric token (`\d+(?:\.\d+)?`) in `candidate` must appear in `facts.allowed_numbers` (integer or 1-decimal form).
3. **No wrong verdict / polarity flip:**
   - If `outcome_key == "APPROVE"` or `"fixed"`, forbid `"blocked"`, `"stopped"`, `"deferred"`, `"held"`, `"did not run"`, `"failed"`.
   - If `outcome_key == "BLOCK"`, require a refusal word (`"blocked"`, `"stopped"`, `"did not run"`, `"refused"`) and forbid `"approved"`, `"fixed"`, `"succeeded"`.
   - If `outcome_key == "DEFER"`, require a hold word (`"deferred"`, `"held"`, `"waiting"`, `"did not run"`) and forbid `"approved"`, `"fixed"`.
   - If `outcome_key == "not_run"`, require `"did not run"` / `"refused"` and forbid `"fixed"` / `"succeeded"`.
   - If `outcome_key == "fix_failed"`, require `"did not clear"` / `"failed"` and `"check"`, and forbid `"fixed"` / `"succeeded"`.
   - If `outcome_key == "rolled_back"`: valid **only** for `clear_temp`, `rotate_logs`, and `rollback_config`; require undo wording (`"put ... back"`, `"rolled back"`, `"undone"`, `"reverted"`). (`restart_application` and `restart_service` never produce `rolled_back`.)
   - If `outcome_key == "undo_failed"`, require failure/attention wording (`"could not undo"`, `"check"`, `"urgent"`, `"manual"`) and forbid `"put things back"` / `"fixed"`.
4. **No wrong action names:** If `candidate` mentions any known phrase from the 5 `OPERATION_NAMES`, it must match `facts.operation_name` (and if `facts.plan is None`, no operation may be claimed as run).
5. **No raw enum / jargon leakage:** Reject any uppercase token matching a `ReasonCode` or `Verdict` literal, or any `snake_case` identifier (`[a-z]+_[a-z]+`).
6. **Required reason keywords preserved:** For `BLOCK` / `DEFER`, at least one distinguishing phrase from each failing/unknown reason sentence must remain present.

If **any** check fails, `ai_summary` is `None`, `ai_label` is `None`, and `ai_fallback_reason = "grounding_failed"`. The official `text` (template) is unaffected.

> **Explicit limitation:** The grounding check **cannot catch every invented claim**. A language model can still add plausible-sounding but untrue causes, advice, or subtle phrasing errors (for example, inventing why a disk filled up or suggesting an unnecessary step) without adding new numbers, raw enums, or forbidden keywords. That is why the fixed template is always the official explanation and the only text sent in alerts, and why any model text is off by default, shown separately, and labelled `"AI-written"`.

### 3.4 Safety Non-Blocking Rule

- Explanation generation runs **after** verification and (when applicable) execution/rollback have already completed and been logged.
- It never runs inside the verifier, never sits on the `execute_guard` path, and never delays a rollback.
- Any exception, timeout, low-resource gate skip, or grounding failure immediately returns the official template with `ai_summary = None`.

---

## 4. SQLite Outbox (D4)

### 4.1 Schema Migration (`_migration_v3`)

Current `backend/src/mendro/storage/schema.py` is at `LATEST_VERSION = 2`. T8 proposes `_migration_v3` bumping `LATEST_VERSION` to `3` (additive only; `metric_sample` untouched):

```sql
CREATE TABLE notification_outbox (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  idempotency_key   TEXT    NOT NULL UNIQUE,
  incident_id       TEXT,
  channel           TEXT    NOT NULL CHECK (channel IN ('email', 'whatsapp')),
  recipient         TEXT    NOT NULL,
  subject           TEXT,
  message           TEXT    NOT NULL,
  status            TEXT    NOT NULL CHECK (status IN ('queued', 'sent', 'failed')),
  error_kind        TEXT    CHECK (error_kind IN ('transient', 'credential', 'config', 'permanent')),
  attempts          INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  next_retry_at     REAL,
  last_error        TEXT,
  created_at        REAL    NOT NULL,
  updated_at        REAL    NOT NULL,
  sent_at           REAL
);

CREATE INDEX idx_outbox_status_retry
  ON notification_outbox(status, next_retry_at);
```

- Keeps the 3-state `status` contract (`queued`, `sent`, `failed`) matching `frontend/src/lib/types.ts`.
- Adds `error_kind` (`transient`, `credential`, `permanent`) so the agent and UI can distinguish temporary outages and broken credentials from genuinely unsendable messages **without ever losing alerts**.
- Follows `storage/schema.py` conventions: table/column name constants, transactional `with conn:` migration, `PRAGMA user_version = 3`.
- Keeps `Storage independence` intact: `mendro.storage` imports nothing from `notify`, `explain`, or `config`.
- `recipient` is stored locally in SQLite so retries work across restarts, and **masked** in all logs, `last_error`, and non-settings views (Section 5.3).

### 4.2 States & Recovery Rules (No Lost Alerts)

```text
  enqueue() ──► queued
                  ├──(send ok / provider accepted)──────────────────► sent
                  ├──(network / timeout / 429 / 5xx / 4xx SMTP /
                  │   ANY unrecognised error)───────────────────────► queued  (error_kind='transient',  capped backoff, NEVER fails)
                  ├──(bad password / expired token / 401 / 403)─────► queued  (error_kind='credential', capped backoff, cleared on restart)
                  ├──(template / phone-number-ID / config 400/404)──► queued  (error_kind='config',     capped backoff, cleared on restart)
                  └──(clearly invalid recipient)────────────────────► failed  (error_kind='permanent',  no retry)
```

- **Temporary and unrecognised errors never become permanently `failed`:** network errors, timeouts, DNS failures, HTTP `429`/`5xx`, SMTP `4xx`/disconnects, **and any unrecognised exception or unexpected response code** keep `status = 'queued'`, `error_kind = 'transient'`, and reschedule with capped exponential backoff indefinitely until delivery succeeds.
- **Credential and configuration errors never lose alerts and clear on restart:**
  - A bad SMTP password, expired WhatsApp token, or HTTP `401`/`403` sets `status = 'queued'`, `error_kind = 'credential'`.
  - WhatsApp template errors, wrong phone-number-ID, or other configuration `400`/`404` errors set `status = 'queued'`, `error_kind = 'config'`.
  - Both record a sanitized `last_error` (never secrets), surface a visible problem flag on the dispatcher/health summary, retry slowly at `max_backoff_s`, and clear their pause on agent startup (`next_retry_at = NULL`), so fixing `.env` / Meta setup and restarting retries queued alerts immediately.
- **`failed` (`error_kind = 'permanent'`) is strictly for errors that clearly mean an invalid recipient** (e.g. invalid email syntax, invalid E.164 phone format, SMTP `5xx` recipient refused, or WhatsApp invalid-recipient error code) where retrying cannot succeed.

### 4.3 Exponential Backoff (Capped)

Defaults in proposed `NotifySettings`:
- `base_backoff_s: float = 30.0`
- `max_backoff_s: float = 3600.0` (1 hour cap)
- `credential_backoff_s: float = 3600.0` (1 hour between credential checks until reset/fixed)

Formula (deterministic, injectable `Clock`, no random jitter needed in tests):

```text
delay_s = min(base_backoff_s * (2 ** min(attempts - 1, 10)), max_backoff_s)
next_retry_at = now + delay_s
```

Attempt schedule for transient errors: `30s`, `60s`, `120s`, `240s`, `480s`, `960s`, `1920s`, `3600s`, `3600s`, ... (capped, never overflows exponent, never gives up).

### 4.4 Restart Safety & Duplicate Prevention

- **Duplicate prevention:** `idempotency_key` is `UNIQUE` in SQLite (`"{incident_id}:{channel}:{event_kind}"`). Calling `enqueue()` twice returns the existing row without inserting a duplicate or resetting status.
- **Restart safety:** Every transition commits immediately in its own SQLite transaction. Reopening the same DB file preserves all `queued` rows, `error_kind`, `attempts`, and `next_retry_at`. On startup, `clear_pauses()` resets `next_retry_at = NULL` on any `error_kind IN ('credential', 'config')` rows so updated credentials or configuration take effect immediately.
- **Single-worker assumption:** Dispatch runs in one serialized tick. Adapters include `idempotency_key` where supported (e.g. deterministic email `Message-ID`) to help downstream deduplication if a crash occurs between remote accept and local commit.

### 4.5 Offline Then Online

- Behind a `ConnectivityProbe` protocol (`def is_online(self) -> bool`), implemented in T8 with `FakeConnectivity(online: bool)`.
- When `is_online()` is `False`:
  - `dispatch_due()` calls **no** adapter.
  - It does **not** increment `attempts` or set `error_kind`; alerts stay cleanly `queued`.
- When `is_online()` flips back to `True`:
  - `dispatch_due()` delivers due `queued` rows in `created_at ASC` order and marks them `sent`.

### 4.6 Which Outcomes Enqueue an Alert

| Outcome key | Enqueue alert? | Priority | Note |
| --- | --- | --- | --- |
| `APPROVE` | No (wait for execution outcome) | — | Avoids duplicate alerts for one normal fix. |
| `BLOCK` | Yes | Normal | Tells the owner a proposed fix was blocked and why. |
| `DEFER` | Yes | Normal | Tells the owner checks could not finish and nothing ran. |
| `no_plan` | Yes | Normal | Tells the owner no safe automatic fix could be prepared. |
| `not_run` | Yes | Normal | Tells the owner an approved fix was refused before running and why. |
| `fixed` | Yes | Low / informational | Confirms the problem was cleared automatically. |
| `fix_failed` | Yes | High (check computer) | Problem did not clear; asks the owner to check the computer. |
| `rolled_back` | Yes | High (check computer) | Undo ran; states honestly what undo did and asks the owner to check. |
| `undo_failed` | **Yes** | **Urgent** | Could not undo cleanly; asks the owner to check right away. |

---

## 5. Email and WhatsApp Adapters (D4, D5, D9)

Email and WhatsApp **only** — **no SMS adapter** (D5). Both adapters live in the **agent** (`backend/src/mendro/notify/`), never in the relay (D4). Both always send the **fixed template text** (Section 3.1), never AI-written text.

Both sit behind a `NotificationSender` protocol (`channel: Literal["email", "whatsapp"]`, `send(item: OutboxItem) -> SendResult`) returning `SendResult(ok: bool, error_kind: Literal["transient", "credential", "config", "permanent"] | None, error_summary: str | None)`.

### 5.1 Email Adapter (`backend/src/mendro/notify/email.py`)

- Uses Python stdlib `smtplib`, `ssl.create_default_context()` (verifying certificates and hostnames for `starttls` and `ssl`), and `email.message.EmailMessage` (no third-party package).
- Configurable host, port, TLS mode (`none` for local test server, `starttls`, `ssl`), username, password, `from_addr`, timeout (`10.0s`).
- Sets deterministic `Message-ID` derived from `idempotency_key` (`<{sha256(key)[:16]}@mendro.local>`).
- Error classification:
  - `TimeoutError`, `OSError`, `smtplib.SMTPServerDisconnected`, `smtplib.SMTPResponseException` (`4xx`), and **any unrecognised exception/code** -> `error_kind="transient"`.
  - `smtplib.SMTPAuthenticationError` (`535` etc.) -> `error_kind="credential"`.
  - `smtplib.SMTPRecipientsRefused` (`5xx`) -> `error_kind="permanent"` **only** when the message clearly states the address does not exist (e.g. `"no such user"`, `"user unknown"`, `"does not exist"`). Relay/policy refusals (e.g. `"Relay access denied"`, `"Blocked by policy"`) stay `queued` as `transient`.
  - Malformed recipient email syntax -> `error_kind="permanent"`.
- **T8 testing (D9):** tested strictly against a small stdlib `socketserver.TCPServer` loopback SMTP stub on `127.0.0.1:0` (zero new packages).

### 5.2 WhatsApp Adapter (`backend/src/mendro/notify/whatsapp.py`)

- Uses `httpx.Client` (already pinned in `backend/requirements.txt` as `httpx==0.28.1`), calling the Meta WhatsApp Cloud API format (`POST {api_base_url}/{phone_number_id}/messages`) with `Bearer` token.
- Timeout `10.0s`, response body capped (`65_536` bytes).
- **Always sent as template messages:** Mendro alerts are **always** dispatched as Meta pre-approved **Utility** message templates (never free-form text), so delivery does not depend on whether a 24-hour customer service window happens to be open.
- **Official Meta WhatsApp Cloud API rules** (checked against official Meta docs):
  - **24-hour customer service window** (`https://developers.facebook.com/docs/whatsapp/cloud-api/messages/service-messages`): free-form text ("service messages") can only be sent within 24 hours of the owner's last *inbound* message. Outbound business messages do **not** reset or extend the window.
  - **Message templates** (`https://developers.facebook.com/docs/whatsapp/business-platform/message-templates`): any business-initiated alert sent outside the 24-hour window **must** use a Meta pre-approved template (Mendro alerts belong in the **Utility** category, with variable parameters populated from the fixed template explanation). Free-form text outside the window will fail.
  - **Acceptance vs delivery status** (`https://developers.facebook.com/docs/whatsapp/cloud-api/webhooks`): HTTP `200 OK` from `POST /{phone_number_id}/messages` returns `"message_status": "accepted"` and a `wamid`. That confirms Meta *accepted and queued* the request — **not** that it reached the owner's phone. Actual `sent`, `delivered`, `read`, and `failed` updates arrive asynchronously via webhooks (`statuses` array).
  - **Honest outbox meaning:** because Mendro runs locally with no public webhook receiver in T8, `status = 'sent'` means **"accepted/handed off to the provider"**, **never** "delivered to the owner's phone".
  - *Unverified in T8:* live template approval, real 24-hour window enforcement, and webhook delivery callbacks cannot be verified without a Meta developer account and public webhook URL.
- Error classification:
  - `httpx.TimeoutException`, `httpx.NetworkError`, HTTP `429`, HTTP `5xx`, and **any unrecognised exception/status code** -> `error_kind="transient"`.
  - HTTP `401`, HTTP `403` -> `error_kind="credential"` (stays `queued`, surfaced as a problem, clears pause on restart).
  - Template errors, wrong phone-number-ID, configuration errors, and other HTTP `400`/`404` responses — **including Meta codes `131026` ("Message undeliverable") and `131009` ("Parameter value is not valid")**, which are broad catch-all codes per Meta docs — -> `error_kind="config"` (stays `queued`, surfaced as a problem, clears pause on restart).
  - **Only** client-side invalid E.164 recipient format (or a future code that unambiguously means only an invalid number) -> `error_kind="permanent"` (`failed`).
- **T8 testing:** tested strictly with `httpx.MockTransport` (zero external network calls).

### 5.3 Secrets and Recipient Masking

- **Secrets only in `.env`** (never committed, never logged, never returned in API responses). Proposed additions to `backend/.env.example` (Section 12):
  - `MENDRO_SMTP_HOST=`, `MENDRO_SMTP_PORT=587`, `MENDRO_SMTP_USER=`, `MENDRO_SMTP_PASSWORD=`, `MENDRO_SMTP_FROM=`, `MENDRO_SMTP_TLS=starttls`
  - `MENDRO_WHATSAPP_TOKEN=`, `MENDRO_WHATSAPP_PHONE_NUMBER_ID=`, `MENDRO_WHATSAPP_API_BASE_URL=`
  - `MENDRO_RELAY_URL=`, `MENDRO_RELAY_SECRET=`, `MENDRO_MACHINE_ID=`
  - (Relay server side only) `MENDRO_RELAY_READ_TOKENS_JSON=` (or read-token registry file path)
- **Recipient masking helper** (`mask_recipient(channel, recipient) -> str`), used in all log messages, `last_error`, and audit strings:
  - Email: `a***@example.com` (first char of local part + `***` + `@domain`).
  - Phone/WhatsApp: `***1234` (last 4 digits only).
  - Unrecognized format: `***`.

---

## 6. Relay (`relay/`) & Agent-to-Relay Sending (D3, D4)

A standalone, minimal, **read-only** FastAPI app (reusing `fastapi==0.162.5` and `pydantic==2.14.3` already in `backend/requirements.txt`). It stores **snapshots, incident summaries, and counts only** in its own SQLite file. It **never** sends email or WhatsApp (D4).

### 6.1 Security Invariants

1. **No raw telemetry:** no `Sample` time series, no CPU/RAM/disk sample history, no logs, no file contents, no target paths.
2. **No AI:** no LLM client, no prompts, no embeddings, no Ollama.
3. **No commands to the machine:** strictly no `POST /command`, `/exec`, `/restart`, `/inject`, or control channel back to the SME agent.
4. **HMAC-SHA256 request signing with replay protection** on write endpoints (`POST /snapshot`, `POST /alert`):
   - Required headers: `X-Mendro-Machine`, `X-Mendro-Timestamp`, `X-Mendro-Nonce`, `X-Mendro-Signature`.
   - Signed string: `f"{timestamp}.{nonce}.{method}.{path}.{sha256(body).hexdigest()}"` using the signing machine's secret from the relay's machine registry.
   - **Startup validation:** `create_app()` refuses any `owner` read token with no `customer_id` and any machine entry with an empty HMAC secret.
   - **HMAC-SHA256 signing & replay protection:**
     - Verification order:
       1. Missing headers -> `401`.
       2. Unknown `machine_id` -> `401`.
       3. Timestamp outside `±300s` (injectable clock) -> `401`.
       4. Constant-time `hmac.compare_digest` mismatch -> `401`.
       5. Replayed `(machine_id, nonce)` retained for **`2 * skew_s`** (`600s` default) in SQLite `relay_nonces` so even future-dated accepted timestamps cannot be replayed while still valid -> `409`.
     - **Monotonic snapshots:** an older snapshot (`payload.last_seen < existing.last_seen`) never overwrites a newer one (`{"ok": true, "updated": false}`).
   - **Relay outcomes:** accepts all 9 outcomes (`fixed`, `fix_failed`, `rolled_back`, `undo_failed`, `blocked`, `deferred`, `not_run`, `no_plan`, `cleared`). Mapping into the frontend's current 5-value `RemoteIncidentSummary.outcome` is deferred to **V6 (Decision `0007`)**.
   - **Identity binding (mandatory):**
     - Request body `machine_id` **must equal** `X-Mendro-Machine` (mismatch -> `403 Forbidden`).
     - **`customer_id` is never accepted from the request body.** It is looked up solely from the relay's own machine registry (`machine_id -> {customer_id, customer_name, secret}`). **The relay requires the real HMAC shared secret** (not a hash) to recompute and verify the HMAC-SHA256 signature.
5. **Read routes fail closed — no client-chosen scoping header:**
   - Every read route (`GET /machines`, `GET /machines/{machine_id}`, `GET /incidents/counts`) requires `Authorization: Bearer <read_token>`.
   - **If no read tokens are configured on the relay, every read route refuses all requests** (`503 Service Unavailable`). It never falls open.
   - Invalid or missing bearer token -> `401 Unauthorized`.
   - Role and `customer_id` scoping come **only** from the relay's server-side token registry (`sha256(token) -> {role: "owner" | "admin", customer_id: str | None}`), compared with `hmac.compare_digest`. Any client-sent scoping header (such as `X-Customer-Id` or `X-Role`) is **ignored**.
   - Owner querying another customer's `machine_id` -> `404 Not Found`. Admin querying `GET /machines/{machine_id}` -> receives `recent: []`.
6. **Duplicate & out-of-order incident protection:**
   - `POST /alert` stores rows in SQLite `relay_incidents` with `UNIQUE (machine_id, incident_id)` and a monotonic `updated_at` timestamp (POSIX seconds from the agent summary).
   - A **later** summary for the same `(machine_id, incident_id)` (`incoming.updated_at >= existing.updated_at`) **updates** the existing row (e.g. from `deferred` to `fixed`) without inserting a second row or counting it twice (`200 OK`, `{"ok": true, "duplicate": true, "updated": true}`).
   - An **older** summary (`incoming.updated_at < existing.updated_at`) **never overwrites** a newer one (`200 OK`, `{"ok": true, "duplicate": true, "updated": false}`).
   - `week_start` (ISO Monday `YYYY-MM-DD`) is computed from the incident's `opened_at` timestamp (UTC), not the arrival time — so delayed offline deliveries still land in the correct week.
7. **Strict payload validation:** Pydantic models with `extra="forbid"` reject unexpected fields (such as `raw_samples` or a spoofed `customer_id`).

### 6.2 Endpoints (D3 — `ENGINEERING.md` routes; login deferred to V6)

| Method & Path | Auth | Purpose | Allowed payload |
| --- | --- | --- | --- |
| `POST /snapshot` | HMAC + nonce | Agent pushes latest machine status snapshot | `machine_id`, `name`, `health`, `last_seen`, `open_incidents` (`customer_id` forbidden — derived from registry) |
| `POST /alert` | HMAC + nonce | Agent pushes read-only incident summary | `incident_id`, `machine_id`, `fault_type`, `operation`, `verdict`, `outcome`, `opened_at`, `closed_at`, `updated_at` (`customer_id` forbidden — derived from registry) |
| `GET /machines` | Bearer read token (fail-closed) | Returns `MachineStatus[]` scoped by token | Same shape as `frontend/src/lib/types.ts` `MachineStatus` |
| `GET /machines/{machine_id}` | Bearer read token (fail-closed) | Returns `{ machine, recent }` | Owner sees summaries; admin gets `recent: []`; cross-customer owner gets `404` |
| `GET /incidents/counts` | Bearer read token (fail-closed) | Returns `IncidentCount[]` grouped by `week_start`, `fault_type`, `customer_id`, `machine_id` | Aggregate counts only |
| `GET /health` | None | Liveness probe | `{"ok": true}` |

*Note:* Owner/admin login (`POST /api/v1/auth/login`), bearer session issuance, lockout rate limiting, and `/api/v1/*` path alignment are explicitly deferred to **V6 / Decision `0007`**.

### 6.3 Agent-to-Relay Sending & Offline Incident Counts

- **Decision for T8:** Agent-side **live scheduling, deployed relay URL, and startup wiring** are explicitly **deferred to V6** (alongside login and real credentials).
- **What T8 builds (Task `T8-10`):** A small HMAC-signing `RelayClient` (`backend/src/mendro/notify/relay_client.py`) using `httpx` (`MockTransport` / FastAPI `TestClient` in tests) that signs `POST /snapshot` and `POST /alert` payloads with `X-Mendro-Machine`, `X-Mendro-Timestamp`, `X-Mendro-Nonce`, and `X-Mendro-Signature`.
- **How incident counts survive being offline:**
  - The relay does not count "live pings" — it counts unique `(machine_id, incident_id)` rows in `relay_incidents`, bucketed by `week_start` derived from `opened_at`.
  - When the machine is offline, incidents remain persisted locally on the agent (in SQLite) with their original `incident_id` and `opened_at`.
  - When connectivity returns (in V6 live wiring), the agent sends each unsent summary via `RelayClient.send_alert()` using the same durable outbox retry pattern (capped backoff, never drops on transient errors).
  - Because `POST /alert` is idempotent on `(machine_id, incident_id)` and derives `week_start` from `opened_at`, retries and delayed offline syncs **never lose an incident** and **never double-count it**.

---

## 7. Tests First Plan

All T8 tests run on the Mac with zero real network calls, zero real credentials, and temporary SQLite files (`tmp_path`).

1. **Wording & frontend contract** (`backend/tests/explain/test_reason_codes.py`, `frontend/tests/reason-code-wording.test.ts`):
   - `wording.json` covers all 18 `ReasonCode` values and all 9 outcome keys (`APPROVE`, `BLOCK`, `DEFER`, `no_plan`, `not_run`, `fixed`, `fix_failed`, `rolled_back`, `undo_failed`).
   - All `BLOCK`/`DEFER` reason sentences start with `"Mendro did not run this fix because..."` (except `OK`, `RESOURCES_INSUFFICIENT`).
   - `APPROVAL_TAMPERED` mentions plan or safety rules change, not a signature.
   - No `owner` string contains `snake_case` or raw enum literals.
   - Frontend test reads `backend/src/mendro/explain/wording.json` and verifies verbatim parity with `REASON_CODE_DESCRIPTIONS`.
2. **Template explanation** (`backend/tests/explain/test_templates.py`):
   - Covers all 9 outcome keys including `not_run` (says nothing was run + exact reason), `fixed`, `fix_failed` (asks owner to check computer; used for `restart_application` and `restart_service` on failed check), `rolled_back` (only for `clear_temp`, `rotate_logs`, and `rollback_config`, with their three exact undo sentences), and `undo_failed` (`urgent=True`).
   - Covers single/multiple failing checks, `VERIFIER_ERROR`/`VERIFIER_TIMEOUT`, and `no_plan` with/without `RESOURCES_INSUFFICIENT`.
   - Always populates `text` from template; alerts only read `text`.
3. **Optional LLM wording & grounding** (`backend/tests/explain/test_llm_wording.py`):
   - Default config has `llm_wording_enabled=False` -> `ai_summary=None`, `ai_fallback_reason="disabled"`.
   - When enabled and grounding passes -> `text` stays the fixed template, `ai_summary` holds model wording, `ai_label="AI-written"`.
   - Invented number, polarity flip, wrong action, raw enum / `snake_case` leakage, timeout, HTTP error, or `ResourceGate` failure -> `ai_summary=None`, `ai_label=None`, `text` unchanged.
   - `llm_running` flag is `True` during call and always `False` after return or exception.
4. **SQLite outbox & recovery** (`backend/tests/storage/test_outbox_repository.py`, `backend/tests/notify/test_outbox.py`):
   - Migrates v2 -> v3 cleanly leaving `metric_sample` intact.
   - Idempotent `enqueue()` with same `idempotency_key` creates exactly one row.
   - **Offline queue then delivery:** `FakeConnectivity(online=False)` -> enqueue 2 alerts -> `dispatch_due()` sends 0 and keeps both `queued` (`attempts == 0`) -> flip online -> delivers both in order and marks `sent`.
   - **Probe says online, sending keeps failing:** `FakeConnectivity(online=True)` with sender returning `transient` errors 12+ times -> rows stay `queued` (never `failed`), `error_kind == "transient"`, backoff caps at `max_backoff_s`.
   - **Unrecognised errors stay `queued`:** unknown exception / unexpected code maps to `error_kind == "transient"`, never `failed`.
   - **Credentials/config fixed later / restart clears pause:** sender returns `credential` or `config` error -> rows stay `queued` (not lost), problem flag surfaced, masked recipient in `last_error` -> simulate restart (`clear_pauses()` resets `next_retry_at = NULL`) with fixed credentials/config -> queued alerts deliver immediately and transition to `sent`.
   - Permanent error (`permanent` — invalid recipient only) transitions to `failed` immediately.
   - **Restart safety:** close DB while `queued`, reopen new repository on same file, confirm rows, `error_kind`, `attempts`, and `next_retry_at` survive and send once online.
5. **Email & WhatsApp adapters** (`backend/tests/notify/test_email.py`, `backend/tests/notify/test_whatsapp.py`):
   - Email adapter sends to stdlib `socketserver` loopback SMTP stub, sets deterministic `Message-ID`, classifies `4xx`/disconnect as `transient`, auth failure as `credential`, `5xx` recipient error as `permanent`.
   - WhatsApp adapter uses `httpx.MockTransport`, verifies **template message** payload, URL, and bearer header, classifies `429`/`5xx`/timeout/unrecognised as `transient`, `401`/`403` as `credential`, template/phone-number-ID/other `400`/`404` as `config` (stays `queued`, surfaced as a problem), and only clear invalid-recipient errors as `permanent`, and enforces response size cap.
   - `mask_recipient()` masks emails and phones; tests assert full recipient and secrets never appear in logs or `last_error`.
6. **Relay** (`relay/tests/test_relay.py` using FastAPI `TestClient`):
   - Valid HMAC-signed `POST /snapshot` and `POST /alert` succeed and persist.
   - Missing header, unknown machine, bad signature, expired timestamp (`> 300s`), replayed nonce -> rejected.
   - **Body `machine_id` mismatch** with `X-Mendro-Machine` -> `403`.
   - **Spoofed `customer_id`** in body -> rejected (`422`); stored `customer_id` comes strictly from relay registry.
   - **Duplicate & monotonic incident update:** sending the same `(machine_id, incident_id)` twice counts it **once**; sending a **newer** `updated_at` updates the summary in place (`updated: true`); sending an **older** `updated_at` never overwrites the newer row (`updated: false`).
   - **Delayed offline incident:** `POST /alert` with older `opened_at` lands in the week of `opened_at`, not today.
   - **Fail-closed reads:** relay with no read tokens configured refuses `GET /machines`, `GET /machines/{id}`, `GET /incidents/counts` (`503`).
   - **No client-chosen scoping header:** sending `X-Customer-Id` / `X-Role` has no effect on returned data; scope follows bearer token only.
   - Cross-customer owner `GET /machines/{id}` -> `404`; admin `GET /machines/{id}` -> `recent: []`.
   - Extra fields (e.g. `raw_samples`) rejected with `422`; no command endpoint exists in OpenAPI schema.
7. **Agent `RelayClient`** (`backend/tests/notify/test_relay_client.py`):
   - Signs `POST /snapshot` and `POST /alert` headers properly and round-trips against `relay/app.py` via `TestClient` / `httpx.MockTransport`.
8. **End-to-end offline-to-email flow** (`backend/tests/integration/test_explain_notify_e2e.py`):
   - `IncidentRecord` -> official template `ExplanationResult` -> enqueue alert (for alert-worthy outcomes) while `FakeConnectivity(online=False)` -> confirm 0 sent, row `queued` -> flip online -> dispatch to local stdlib SMTP stub -> verify SMTP stub receives exact official template text (never AI text), masked recipient in logs, and outbox row transitions to `sent`.
9. **Architecture & `make check`:** `make check` runs lint, format, mypy, `import-linter`, backend pytest, and **relay** lint/format/mypy/pytest. `make arch` passes (`verifier` still never imports `explain`, `notify`, `planners`, or `matcher`).

---

## 8. Task List (One Concern Per Commit)

No coding starts until this revised design is approved.

| # | Task | Files | Done when |
| --- | --- | --- | --- |
| T8-1 | Add failing tests, `wording.json`, and `explain/reason_codes.py` loader | `backend/src/mendro/explain/wording.json`, `backend/src/mendro/explain/reason_codes.py`, `backend/tests/explain/test_reason_codes.py` | All 18 `ReasonCode` + 9 outcomes validated, plain-language lint passes, `make check` passes. |
| T8-2 | Add frontend wording contract test & align `reasonCodes.ts` to `wording.json` | `frontend/tests/reason-code-wording.test.ts`, `frontend/src/lib/reasonCodes.ts` | `npm --prefix frontend test` passes with verbatim parity against `wording.json`. |
| T8-3 | Add `IncidentRecord` & fixed template builder | `backend/src/mendro/explain/record.py`, `backend/src/mendro/explain/templates.py`, `backend/tests/explain/test_templates.py` | All 9 outcomes (including `not_run`, `fix_failed`, and urgent `undo_failed`) produce deterministic official templates; `mypy --strict` passes. |
| T8-4 | Add `ExplainSettings` & optional AI wording (`ai_summary`, `ai_label="AI-written"`) + grounding check | `backend/src/mendro/explain/llm_wording.py`, `backend/tests/explain/test_llm_wording.py` | Grounding rejections, default-off, separate field, `llm_running` guard, and `make arch` all pass. |
| T8-5 | Add SQLite migration v3 (`notification_outbox` with `error_kind`) & repository | `backend/src/mendro/storage/schema.py`, `backend/src/mendro/storage/outbox_repository.py`, `backend/tests/storage/test_outbox_repository.py` | v2->v3 migration, uniqueness, restart safety, capped backoff, and never-lose-alerts tests pass. |
| T8-6 | Add `ConnectivityProbe`, `FakeConnectivity`, `OutboxDispatcher`, `mask_recipient`, `NotifySettings` | `backend/src/mendro/notify/outbox.py`, `backend/src/mendro/notify/masking.py`, `backend/tests/notify/test_outbox.py` | Offline->online, online-but-failing, and credentials-fixed-later tests pass; masking verified. |
| T8-7 | Add email adapter (`smtplib`) tested against stdlib loopback SMTP stub | `backend/src/mendro/notify/email.py`, `backend/tests/notify/test_email.py` | Success, `transient`, `credential`, `permanent`, and no-secret-leak tests pass. |
| T8-8 | Add WhatsApp template-message adapter (`httpx`) tested against `MockTransport` | `backend/src/mendro/notify/whatsapp.py`, `backend/tests/notify/test_whatsapp.py` | Template payload, `transient`, `credential`, `config` (non-recipient `400`/`404` stay `queued`), invalid-recipient `permanent`, and size-cap tests pass. |
| T8-9 | Add `relay/` FastAPI app (HMAC, nonce replay, machine-id binding, registry `customer_id`, dedup counts, fail-closed reads) | `relay/app.py`, `relay/models.py`, `relay/storage.py`, `relay/README.md`, `relay/tests/test_relay.py` | All security, scoping, dedup, and no-raw-telemetry/no-command tests pass via `TestClient`. |
| T8-10 | Add HMAC-signing agent `RelayClient` (live background loop & deployment deferred to V6) | `backend/src/mendro/notify/relay_client.py`, `backend/tests/notify/test_relay_client.py` | Signing headers and round-trip against relay `TestClient` pass. |
| T8-11 | Add end-to-end offline->SMTP integration test | `backend/tests/integration/test_explain_notify_e2e.py` | `IncidentRecord` -> template -> outbox offline -> online -> local SMTP stub passes. |
| T8-12 | Update `pyproject.toml` (`mypy`/`import-linter`), `backend/.env.example`, and close-out check | `backend/pyproject.toml`, `backend/.env.example`, `PROGRESS.md` | `make check` green, `make arch` green, developer wording review signed off. |

---

## 9. Cut List (If Time Runs Short)

Ordered from **cut first** to **keep last** (aligns with `docs/ENGINEERING.md` §15):

1. **Relay, `RelayClient`, and remote view** (`T8-9`, `T8-10`, `relay/`): cut first. Local dashboard and local alerts still work completely.
2. **WhatsApp adapter** (`T8-8`, `notify/whatsapp.py`): cut second. Email remains the guaranteed alert channel.
3. **Optional AI wording** (`T8-4`, `explain/llm_wording.py`): cut third. Fixed plain-language templates always work offline, are strictly grounded, and are already the official explanation and alert text.
4. **Polish** (extra wording tweaks, relay admin filter conveniences).

**Never cut:** fixed plain-language wording (`T8-1`–`T8-3`), SQLite outbox with offline queue -> online delivery and credential recovery (`T8-5`–`T8-6`), and email adapter (`T8-7`). After every cut, the **offline demo** still works end to end.

---

## 10. New Dependencies

**No new dependencies are required for T8 (D9).** Install nothing.

| Need | Already available |
| --- | --- |
| Outbox storage & relay DB | Python stdlib `sqlite3` |
| Email adapter | Python stdlib `smtplib`, `email.message` |
| Local SMTP test server | Python stdlib `socketserver` / `threading` |
| HMAC signing & constant-time compare | Python stdlib `hmac`, `hashlib`, `secrets` |
| WhatsApp adapter, `RelayClient` & fake HTTP tests | `httpx==0.28.1` (already in `backend/requirements.txt`) |
| Relay API & `TestClient` | `fastapi==0.162.5`, `starlette==1.10.0`, `uvicorn==0.54.0` (already in `backend/requirements.txt`) |
| Models & validation | `pydantic==2.14.3` (already in `backend/requirements.txt`) |
| Test runner | `pytest==9.2.0`, `pytest-cov==7.1.0` (already in `backend/requirements.txt`) |

---

## 11. Resolved Conflicts & Remaining Minor Discrepancies

### Resolved by developer (`2026-12-29`)
- **C1 / D3 (relay endpoints & login):** `ENGINEERING.md` routes (`POST /snapshot`, `POST /alert`, `GET /machines`, `GET /machines/{machine_id}`, `GET /incidents/counts`); HMAC on `POST`, fail-closed bearer read tokens on `GET`; login UI/session issuance deferred to **V6**.
- **C2 / D4 (who sends alerts):** the **agent** sends email and WhatsApp from its local SQLite outbox; the **relay** only records dashboard summaries and counts.
- **C3 / D5 (SMS):** **no SMS** — email and WhatsApp only.
- **C4 / D6 (reserved Decision `0007`):** full `0007` stays deferred to **V6**; T8 relies only on frozen channel list (`email`, `whatsapp`), local `IncidentRecord`, and `ENGINEERING.md` relay paths.

### Minor Repo Discrepancies (Not Changed in T8)
| # | Item | Version A | Version B | Handling |
| --- | --- | --- | --- | --- |
| C5a | `ReasonCode` count | `ENGINEERING.md`, `VM_FREE_TRACK.md`, `FRONTEND_SPEC.md` list 17 codes (`RESOURCES_INSUFFICIENT` pending) | `enums.py`, `types.ts`, `reasonCodes.ts`, `contract.test.ts` already have **18** | Use real code (18). Update stale docs later. |
| C5b | `relay/README.md` phase label | Says *"built in Phase T5"* | `ROADMAP.md`, `ENGINEERING.md`, `VM_FREE_TRACK.md` assign relay to **T8** | Update `relay/README.md` in `T8-9`. |
| C5c | `faultNames.ts` path | `FRONTEND_SPEC.md` §8 refers to `lib/faultNames.ts` | Fault names live in `frontend/src/lib/names.ts` | Reference `names.ts`; no rename. |

---

## 12. Proposed Changes Requiring Approval (Not Applied Here)

None of these files were edited on this docs-only branch:
1. **`backend/src/mendro/storage/schema.py`**: add `_migration_v3` (`notification_outbox` with `error_kind`) and bump `LATEST_VERSION` from `2` to `3`.
2. **`backend/src/mendro/config/settings.py`**: add frozen `ExplainSettings`, `NotifySettings`, `RelaySettings` (and attach to `Settings`).
3. **`backend/.env.example`**: add empty placeholder keys for SMTP, WhatsApp, and Relay (Section 5.3).
4. **`backend/pyproject.toml`**: add `mendro.explain.*` and `mendro.notify.*` to `mypy` strict overrides; verify `make arch` passes with D8 (`explain` importing `planners` protocols).
5. **`frontend/src/lib/reasonCodes.ts`** and **`frontend/tests/reason-code-wording.test.ts`**: align wording strings to `wording.json` and add contract test.
6. **`Notification.incident_id`** (`str | None`): stored in SQLite outbox now; frontend `Notification` type updated only in V6 / Decision `0007`.

---

## 13. Decisions Recorded (`2026-12-29`)

- [x] **D1:** All `BLOCK`/`DEFER` reason sentences use *"Mendro did not run this fix because..."* (true for both). `APPROVAL_TAMPERED` reflects plan hash mismatch or policy version change (not a signature).
- [x] **D2:** One committed JSON wording file (`backend/src/mendro/explain/wording.json`), read by Python and the frontend contract test.
- [x] **D3:** `ENGINEERING.md` relay routes; login deferred to V6.
- [x] **D4:** Agent sends email and WhatsApp; relay only records summaries.
- [x] **D5:** No SMS.
- [x] **D6:** Keep full Decision `0007` for V6; T8 uses minimal frozen subset.
- [x] **D7:** Keep `IncidentRecord` inside `mendro.explain` (no `models/core.py` edit in T8).
- [x] **D8:** `explain/llm_wording.py` may reuse `OllamaTransport`, `ResourceGate`, `LLMFlagProvider` from `mendro.planners`; `make arch` must pass.
- [x] **D9:** Zero new packages; stdlib `socketserver` loopback SMTP stub for email tests.
