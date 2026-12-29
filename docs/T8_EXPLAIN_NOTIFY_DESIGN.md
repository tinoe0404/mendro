# Phase T8 Design: Explain, Notify, and Relay

- **Phase:** T8 (Objective 4, Mac track — pure logic, fakes, and local test servers only)
- **Branch:** `phase-T8-explain-notify`
- **Status:** Draft for developer approval (no code written, no packages installed)
- **Related docs:** `docs/ENGINEERING.md`, `docs/VM_FREE_TRACK.md`, `docs/ROADMAP.md`, `docs/FRONTEND_SPEC.md`, `docs/FRONTEND_HANDOFF.md`, `docs/decisions/` (notably reserved Decision `0007`, plus `0001`, `0002`, `0025`, `0028`, `0029`, `0030`, `0031`).

---

## 0. Current Baseline & Existing Code

Everything T8 touches as of tag `V4-done` (`main` at `e4b1909`):

| Area | Path | Current state |
| --- | --- | --- |
| Enums | `backend/src/mendro/models/enums.py` | `Operation` (5), `FaultType` (6), `CheckStatus` (3: `PASS`, `FAIL`, `UNKNOWN`), `Verdict` (3), `Risk` (3), `PlanSource` (4), `ReasonCode` (**18** values including `RESOURCES_INSUFFICIENT`). |
| Models | `backend/src/mendro/models/core.py` | Frozen Pydantic models: `Sample`, `FixPlan`, `CheckResult`, `Decision`, `Approval`, `ActionSpec`, `Policy`. **Does not exist yet:** `Incident`, `IncidentStatus`, `Execution`, `Notification`, `AuditEntry`. |
| Interfaces | `backend/src/mendro/models/interfaces.py` | `EvidenceSource`, `Planner`, `Verifier`. **Does not exist yet:** `ExplanationBuilder`, `ConnectivityProbe`, `NotificationSender`, `OutboxRepository`, `RelayClient`. |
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
| Frontend contract test | `frontend/tests/contract.test.ts` | Parses `backend/src/mendro/models/enums.py` and checks all enums (including all 18 `ReasonCode` values). **Does not yet test wording parity** against `backend/src/mendro/explain/`. |
| Architecture rules | `backend/pyproject.toml` | `import-linter` contracts enforce `verifier` cannot import `planners`, `matcher`, `explain`; `models` cannot import any other layer; `storage` cannot import `collector`, `verifier`, `planners`, `matcher`, `explain`, `api`, `notify`, `executor`, `evidence`, `config`, `detector`. |

**Non-changes enforced by this design:** T8 does **not** edit `policy.yaml`, `docs/mutations.md`, detector/matcher/verifier thresholds, `docs/decisions/success-criteria.md`, `models/enums.py`, or `models/core.py`. Proposed contract additions are listed in Section 12 for approval.

---

## 1. Wording: Single Source of Truth

### 1.1 Rule

- `backend/src/mendro/explain/reason_codes.py` becomes the **single source of truth** for owner-facing plain-language wording of:
  1. every `ReasonCode` (all 18 values in `backend/src/mendro/models/enums.py`), and
  2. every outcome (`APPROVE`, `BLOCK`, `DEFER`, `no_plan`, `rolled_back`).
- **Owner-facing sentences** must contain no raw enum names, no `snake_case`, no `UPPER_CASE` tokens, and no technical jargon.
- **Technical one-liners** stay separate (matching `frontend/src/lib/reasonCodes.ts`'s `{ owner, technical }` shape) and are shown only in expandable technical views.
- The frontend mirror (`frontend/src/lib/reasonCodes.ts` and outcome wording) is verified by a contract test (Section 1.4) so backend and frontend wording cannot drift.

### 1.2 Full Wording Table — All 18 `ReasonCode` Values

Baseline text matches the existing `owner` strings already approved in Track F (`frontend/src/lib/reasonCodes.ts`), shown in full below for developer review:

| `ReasonCode` | Plain-language sentence (`owner`) | Technical one-liner (`technical`) |
| --- | --- | --- |
| `OK` | Everything checked out safely, and the fix was approved. | All verifier checks passed within policy boundaries. |
| `SCHEMA_INVALID` | Mendro stopped this fix because the proposed plan was incomplete. | Plan validation failed schema or parameter structure checks. |
| `PROBLEM_NOT_PRESENT` | Mendro stopped this fix because the problem was no longer detected. | Current system telemetry shows metric values inside normal thresholds. |
| `EVIDENCE_MISSING` | Mendro deferred this fix because system readings were incomplete. | Required telemetry readings and system state could not be gathered. |
| `ACTION_NOT_ALLOWED_FOR_FAULT` | Mendro stopped this fix because this action is not permitted for this problem. | Operation is not mapped to the detected fault type in policy specification. |
| `TARGET_PROTECTED` | Mendro stopped this fix because it would touch a protected file. | Target path matches a protected path pattern in policy configuration. |
| `TARGET_OUT_OF_SCOPE` | Mendro stopped this fix because the target location is outside permitted folders. | Target path does not reside within allowed scope roots for this action. |
| `TARGET_UNRESOLVED` | Mendro stopped this fix because the target location could not be confirmed safely. | Target path validation failed due to missing directory or symbolic reference. |
| `RISK_TOO_HIGH` | Mendro stopped this fix because the estimated risk exceeds the safety limit. | Action risk level exceeds maximum allowed threshold in policy. |
| `RISK_UNKNOWN` | Mendro stopped this fix because the safety risk could not be determined. | Risk assessment returned unknown risk classification. |
| `NO_RECOVERY` | Mendro stopped this fix because there was no way to reverse the action if needed. | Action specification lacks an undo or recovery procedure. |
| `RECOVERY_UNVERIFIED` | Mendro stopped this fix because the reversal step could not be tested safely. | Recovery procedure verification failed pre-execution check. |
| `VERIFIER_ERROR` | Mendro stopped this fix because an unexpected internal check error occurred. | Internal error raised during verifier check execution. |
| `VERIFIER_TIMEOUT` | Mendro stopped this fix because the safety verification took too long. | Verification check execution exceeded allotted timeout window. |
| `APPROVAL_EXPIRED` | Mendro stopped this fix because the verification approval is no longer valid. | Execution token timestamp exceeded validity time window. |
| `APPROVAL_TAMPERED` | Mendro stopped this fix because the security signature was invalid. | Cryptographic signature or checksum verification of approval failed. |
| `TARGET_CHANGED` | Mendro stopped this fix because the target files changed since the check. | Target path modified or deleted between verification and execution. |
| `RESOURCES_INSUFFICIENT` | Mendro skipped the local helper because the computer does not have enough free memory or disk space right now. | Available RAM or free disk space is below the minimum threshold required to load the local LLM. |

*Review note for developer:* In `backend/src/mendro/verifier/`, `VERIFIER_ERROR` and `VERIFIER_TIMEOUT` return verdict **`DEFER`** (fail-safe), whereas the existing `frontend/src/lib/reasonCodes.ts` wording says *"Mendro stopped this fix"*. Confirm whether to keep *"stopped"* or change those two to *"deferred"* (see Open Decision D1 in Section 13).

### 1.3 Full Wording Table — Outcomes

| Outcome key | When used | Plain-language sentence |
| --- | --- | --- |
| `APPROVE` | Verifier returned `Verdict.APPROVE` (all 6 checks passed) | All safety checks passed, and Mendro approved the fix. |
| `BLOCK` | Verifier returned `Verdict.BLOCK` (at least one check failed) | Mendro blocked the proposed fix because it did not pass all safety checks. |
| `DEFER` | Verifier returned `Verdict.DEFER` (no failures, at least one check unknown or verifier error/timeout) | Mendro held the fix and ran nothing because the safety checks could not be completed. |
| `no_plan` | Neither the rule table nor the LLM produced a valid `FixPlan` | Mendro noticed an issue but could not prepare a safe automatic fix, so nothing was changed. |
| `rolled_back` | Fix executed, outcome check failed, automatic undo succeeded | The fix did not solve the problem, so Mendro put things back to how they were and asks you to check the machine. |

*Comparison note:* `frontend/src/lib/outcomeText.ts` currently uses shorter UI headlines (`"Fixed"`, `"Held. Nothing was run."`, `"Undone. The fix did not work, so Mendro put things back."`, `"Cleared by itself. No fix was needed."`, `"Stopped. Mendro did not run this fix because it was not safe."`). Keep the short headline for badges/cards and use the full plain sentence above for incident explanations and alerts.

### 1.4 Contract Test Against the Frontend

Two-part verification:
1. **Backend test** (`backend/tests/explain/test_reason_codes.py`): asserts every member of `ReasonCode` has a non-empty `owner` and `technical` string, every outcome key (`APPROVE`, `BLOCK`, `DEFER`, `no_plan`, `rolled_back`) has a non-empty plain sentence, and no `owner` string contains `snake_case` or raw enum names.
2. **Frontend contract test** (extend `frontend/tests/contract.test.ts` or add `frontend/tests/reason-code-wording.test.ts` when approved): reads `backend/src/mendro/explain/reason_codes.py` (or a canonical JSON table exported from it, e.g. `backend/src/mendro/explain/wording.json`, generated/checked by Python) and asserts exact string equality with `REASON_CODE_DESCRIPTIONS` in `frontend/src/lib/reasonCodes.ts` for all 18 codes. Using a committed JSON fixture or direct AST parse avoids adding a build-time Python requirement to `npm test`.

---

## 2. Incident Record

An explanation must be built strictly from structured data — never from raw logs or free-form planner prose.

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
| `outcome_key` | `APPROVE \| BLOCK \| DEFER \| no_plan \| rolled_back` | Derived from `decision.verdict`, `plan is None`, or `execution.rolled_back` | **No** (T8 local dataclass) |
| `before_sample` | `Sample \| None` | Metric snapshot before execution | Yes (`core.Sample`) |
| `after_sample` | `Sample \| None` | Metric snapshot after execution | Yes (`core.Sample`) |
| `rolled_back` | `bool` | Whether executor triggered undo | **No** (frontend `Execution.rolled_back` only) |
| `rollback_succeeded` | `bool \| None` | Whether undo succeeded cleanly | **No** (**V5 must supply**) |
| `action_error` | `str \| None` | Short non-sensitive failure summary from executor | **No** (**V5 must supply**) |
| `retry_of` | `str \| None` | Previous `incident_id` / attempt link if retried after `BLOCK` | **No** |

### 2.2 What T8 Uses Without Changing `models/core.py`

In T8, define an internal frozen dataclass (or frozen Pydantic model) `IncidentRecord` inside `backend/src/mendro/explain/record.py` that composes the **existing** frozen models (`FaultType`, `FixPlan | None`, `Decision | None`, `Sample | None`) plus the scalar metadata above (`incident_id`, `machine_id`, `opened_at`, `closed_at`, `outcome_key`, `rolled_back`, `rollback_succeeded`, `attempt_count`). This avoids modifying `models/core.py` before developer approval under Decision `0007`.

### 2.3 What V5 (Executor) Must Supply

When V5 adds the executor and outcome check, it must populate and pass to `explain`:
1. `before_sample: Sample` (captured right before `do()`).
2. `after_sample: Sample | None` (captured after settle window when running `check()`).
3. `outcome`: `'fixed' | 'failed_rolled_back' | 'not_run'` (matching `frontend/src/lib/types.ts` `Execution.outcome`).
4. `rolled_back: bool` and `rollback_succeeded: bool | None` (distinguishes clean rollback from failed rollback requiring urgent manual attention).
5. `started_at: float` and `finished_at: float` (POSIX seconds, injected clock).
6. Resolved target string used at execution time (already carried by `Approval.resolved_target`).
7. Stable `incident_id` linking plan, decision, execution, explanation, and notifications (resolving `FRONTEND_HANDOFF.md` §6.2).

---

## 3. Explanation Generation

### 3.1 Always-Available Fixed Template

`build_template_explanation(record: IncidentRecord) -> ExplanationResult` is pure, deterministic, synchronous, and requires no network or LLM.

It assembles up to 4 short sentences from structured fields only:
1. **What happened:** plain name for `record.fault_type` (e.g. *"Temporary files filled the disk."*).
2. **Outcome headline sentence:** exact sentence from Section 1.3 for `record.outcome_key`.
3. **Reason sentence(s):** for `BLOCK` or `DEFER`, the exact Section 1.2 `owner` sentence for every `CheckResult` whose status is `FAIL` (or `UNKNOWN` when verdict is `DEFER`), deduplicated in check order. For `no_plan`, include `RESOURCES_INSUFFICIENT` wording if the resource gate skipped the local model.
4. **Metrics / action summary (when present):** plain-language action name (matching `OPERATION_NAMES` in `frontend/src/lib/names.ts`) and bounded numeric readings (`before_sample.disk_pct` -> `after_sample.disk_pct`, rounded to 1 decimal).

`ExplanationResult` (frozen):
- `text: str` — final owner-facing explanation.
- `source: Literal["template", "llm"]` — always labelled honestly.
- `fallback_reason: str | None` — `None` if LLM succeeded and passed grounding, else one of `"disabled"`, `"resources_insufficient"`, `"timeout"`, `"error"`, `"grounding_failed"`.
- `facts_hash: str` — SHA-256 of canonical structured facts used to generate it.

### 3.2 Optional Local Model Wording

Reuses existing T4/V3 infrastructure (no new LLM client):
- `LLMSettings` (`qwen2.5:3b` per Decision `0029`, loopback `127.0.0.1:11434`, `max_response_bytes`, `max_tokens`).
- `ResourceGate` (`backend/src/mendro/planners/resource_gate.py`) — checks free RAM and disk before loading; skips with `ReasonCode.RESOURCES_INSUFFICIENT` if insufficient.
- `LLMFlagProvider` (`backend/src/mendro/planners/llm_flags.py`) — keeps `llm_running = True` during wording generation so the collector/detector never mistakes wording load for a fault.
- `OllamaTransport` protocol (`backend/src/mendro/planners/llm_recorder.py`) — fake transport in all T8 tests; zero real HTTP calls.
- Off by default (`ExplainSettings.llm_wording_enabled: bool = False`) and bounded by a tight timeout (`ExplainSettings.llm_timeout_s: float = 15.0`).

**Input allowlist:** The prompt contains only the structured `template_text` and the canonical `AllowedFacts` dictionary (plain fault name, plain action name, verdict, reason sentences, rounded numeric readings). Raw logs, file contents, and credentials are never passed to the model.

### 3.3 Grounding Check (Model Cannot Add or Change Facts)

Before accepting LLM wording, `verify_explanation_grounding(candidate: str, facts: AllowedFacts) -> GroundingCheck` runs deterministic checks:
1. **Non-empty and bounded length:** `10 <= len(candidate.strip()) <= 600` characters, plain text (no markdown code blocks, URLs, or control chars).
2. **No invented numbers:** Extract all numeric tokens (`\d+(?:\.\d+)?`) from `candidate`. Every number must appear in `facts.allowed_numbers` (formatted to integer or 1 decimal, e.g. `96`, `96.0`, `72`). Any extra number fails grounding.
3. **No wrong verdict / polarity flip:** Check verdict keyword groups:
   - If `facts.verdict == "APPROVE"`, `candidate` must not contain `"blocked"`, `"stopped"`, `"deferred"`, `"held"`, `"did not run"`.
   - If `facts.verdict == "BLOCK"`, `candidate` must contain at least one refusal word (`"blocked"`, `"stopped"`, `"did not run"`, `"refused"`) and must not contain `"approved"`, `"fixed"`, `"succeeded"`.
   - If `facts.verdict == "DEFER"`, `candidate` must contain at least one hold word (`"deferred"`, `"held"`, `"waiting"`, `"did not run"`) and must not contain `"approved"`, `"fixed"`.
   - If `facts.rolled_back`, `candidate` must mention rollback/undo (`"put things back"`, `"rolled back"`, `"undone"`, `"reverted"`).
4. **No wrong action names:** If `candidate` mentions any known operation phrase from the 5 `OPERATION_NAMES`, it must match `facts.operation_name` (and if `facts.plan is None`, no operation may be claimed as run).
5. **No raw enum / jargon leakage:** Reject any uppercase token matching a `ReasonCode` or `Verdict` literal, or any `snake_case` identifier (`[a-z]+_[a-z]+`).
6. **Required reason keywords preserved:** For `BLOCK` / `DEFER`, at least one distinguishing phrase from each failing/unknown reason sentence must remain present (or the template sentence is retained instead).

If **any** check fails, the candidate is discarded and the fixed template is returned with `source="template"` and `fallback_reason="grounding_failed"`.

### 3.4 Safety Non-Blocking Rule

- Explanation generation runs **after** verification and (when applicable) execution/rollback have already completed and been logged.
- It never runs inside the verifier, never sits on the `execute_guard` path, and never delays a rollback.
- Any exception, timeout, low-resource gate skip, or grounding failure immediately returns the deterministic template.

---

## 4. SQLite Outbox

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
  attempts          INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  max_attempts      INTEGER NOT NULL DEFAULT 5 CHECK (max_attempts >= 1),
  next_retry_at     REAL,
  last_error        TEXT,
  created_at        REAL    NOT NULL,
  updated_at        REAL    NOT NULL,
  sent_at           REAL
);

CREATE INDEX idx_outbox_status_retry
  ON notification_outbox(status, next_retry_at);
```

- Follows `storage/schema.py` conventions: table/column name constants, transactional `with conn:` migration, `PRAGMA user_version = 3`.
- Keeps `Storage independence` intact: `mendro.storage` imports nothing from `notify`, `explain`, or `config`.
- Note on `recipient` storage: stored locally in SQLite so retries work across restarts, **masked** in all logs and non-settings API views (Section 5.3).

### 4.2 States & Transitions

```text
  enqueue() ──► queued ──(send ok)──► sent
                  │
                  ├──(transient error / offline, attempts < max_attempts)──► queued (next_retry_at = now + backoff)
                  │
                  └──(attempts >= max_attempts or permanent error)─────────► failed
```

- **`queued`**: eligible for dispatch when `next_retry_at IS NULL OR next_retry_at <= clock.now()`.
- **`sent`**: terminal state. `sent_at` set to `clock.now()`, `next_retry_at = NULL`, `last_error = NULL`.
- **`failed`**: terminal state after retry exhaustion or non-retryable error (e.g. invalid recipient format, HTTP 400). `next_retry_at = NULL`, `last_error` holds a sanitized short message (no secrets, no full recipient).

### 4.3 Retry & Exponential Backoff

Defaults in proposed `NotifySettings`:
- `base_backoff_s: float = 30.0`
- `max_backoff_s: float = 3600.0` (1 hour cap)
- `max_attempts: int = 5`

Formula (deterministic, injectable `Clock`, no random jitter needed in tests):

```text
delay_s = min(base_backoff_s * (2 ** (attempts - 1)), max_backoff_s)
next_retry_at = now + delay_s
```

Attempt schedule at defaults: `30s`, `60s`, `120s`, `240s`, then `failed` on attempt 5 (capped at `3600s` if `max_attempts` is raised).

### 4.4 Restart Safety & Duplicate Prevention

- **Duplicate prevention:** `idempotency_key` is `UNIQUE` in SQLite. Deterministic key format: `"{incident_id}:{channel}:{event_kind}"` (e.g. `"INC-0042:email:blocked"`). Calling `enqueue()` twice with the same key returns the existing row without inserting a duplicate or resetting status.
- **Restart safety:** Every state change (`enqueue`, `mark_sent`, `mark_retry`, `mark_failed`) commits immediately in its own SQLite transaction. If the process stops while offline or mid-backoff, reopening the same DB file preserves all `queued` rows, `attempts`, and `next_retry_at`.
- **Single-worker assumption:** Outbox dispatch runs in one serialized loop/tick inside the agent process. If a process crashes *after* remote send succeeded but *before* `mark_sent` committed, at-least-once delivery is possible on restart; adapters include `idempotency_key` as an optional header / `Message-ID` where supported so downstream systems can deduplicate.

### 4.5 Offline Then Online

- Behind a `ConnectivityProbe` protocol (`def is_online(self) -> bool`), implemented in T8 with `FakeConnectivity(online: bool)`.
- When `is_online()` is `False`:
  - `dispatch_due()` does **not** call any email/WhatsApp adapter.
  - It does **not** increment `attempts` or transition rows to `failed` — alerts remain safely `queued` for as long as the machine is offline.
- When `is_online()` flips back to `True`:
  - `dispatch_due()` selects `queued` rows whose `next_retry_at` is due (or `NULL`) and delivers them in `created_at ASC` order.
  - A row delivered after being queued offline transitions `queued -> sent` with `attempts = 1` (plus any earlier online failures).

---

## 5. Email and WhatsApp Adapters

Both sit behind a small `NotificationSender` protocol (`channel: Literal["email", "whatsapp"]`, `send(item: OutboxItem) -> SendResult`) returning a typed result (`ok`, `retryable`, `error_summary`).

### 5.1 Email Adapter (`backend/src/mendro/notify/email.py`)

- Uses Python stdlib `smtplib` and `email.message.EmailMessage` (no third-party package).
- Configurable host, port, TLS mode (`none` for local test server, `starttls`, `ssl`), username, password, `from_addr`, timeout (`10.0s`).
- Sets deterministic `Message-ID` derived from `idempotency_key` (e.g. `<{sha256(key)[:16]}@mendro.local>`) to aid deduplication.
- Classifies errors:
  - `TimeoutError`, `OSError`, `smtplib.SMTPServerDisconnected`, `smtplib.SMTPResponseException` with `4xx` code -> `retryable=True`.
  - `smtplib.SMTPAuthenticationError`, `smtplib.SMTPRecipientsRefused` (`5xx`), malformed address -> `retryable=False`.
- **T8 testing:** tested strictly against a local in-process SMTP test server (bound to `127.0.0.1:0` ephemeral port using stdlib `socketserver` or a fake `SMTP` factory), never a real mail server.

### 5.2 WhatsApp Adapter (`backend/src/mendro/notify/whatsapp.py`)

- Uses `httpx.Client` (already pinned in `backend/requirements.txt` as `httpx==0.28.1`), calling the Meta WhatsApp Cloud API endpoint format (`POST {api_base_url}/{phone_number_id}/messages`) with `Bearer` token.
- Timeout `10.0s`, response body capped (`65_536` bytes).
- Classifies errors:
  - `httpx.TimeoutException`, `httpx.NetworkError`, HTTP `429`, HTTP `5xx` -> `retryable=True`.
  - HTTP `400`, `401`, `403`, `404` -> `retryable=False`.
- **T8 testing:** tested strictly with `httpx.MockTransport` (or a local fake HTTP server on `127.0.0.1:0`), never calling Meta servers.

### 5.3 Secrets and Recipient Masking

- **Secrets only in `.env`** (never committed, never logged, never returned in API responses). Proposed additions to `backend/.env.example` (listed for approval in Section 12):
  - `MENDRO_SMTP_HOST=`, `MENDRO_SMTP_PORT=587`, `MENDRO_SMTP_USER=`, `MENDRO_SMTP_PASSWORD=`, `MENDRO_SMTP_FROM=`, `MENDRO_SMTP_TLS=starttls`
  - `MENDRO_WHATSAPP_TOKEN=`, `MENDRO_WHATSAPP_PHONE_NUMBER_ID=`, `MENDRO_WHATSAPP_API_BASE_URL=`
  - `MENDRO_RELAY_URL=`, `MENDRO_RELAY_SECRET=`, `MENDRO_MACHINE_ID=`
- **Recipient masking helper** (`mask_recipient(channel, recipient) -> str`), used in all log messages, `last_error`, and audit strings:
  - Email: `a***@example.com` (first char of local part + `***` + `@domain`).
  - Phone/WhatsApp: `***1234` (last 4 digits only).
  - Unrecognized format: `***`.

---

## 6. Relay (`relay/`)

A standalone, minimal, **read-only** FastAPI app (reusing `fastapi==0.162.5` and `pydantic==2.14.3` already in `backend/requirements.txt`). It stores **snapshots and aggregate counts only** in its own SQLite file.

### 6.1 Security Invariants

1. **No raw telemetry:** no `Sample` time series, no CPU/RAM/disk sample history, no logs, no file contents, no paths.
2. **No AI:** no LLM client, no prompts, no embeddings, no Ollama.
3. **No commands to the machine:** strictly no `POST /command`, `/exec`, `/restart`, `/inject`, or control channel back to the SME agent.
4. **HMAC-SHA256 request signing with replay protection** on write endpoints (`POST /snapshot`, `POST /alert`):
   - Required headers:
     - `X-Mendro-Machine`: `machine_id`
     - `X-Mendro-Timestamp`: POSIX integer seconds
     - `X-Mendro-Nonce`: unique random/UUID string (per request)
     - `X-Mendro-Signature`: hex HMAC-SHA256 over `f"{timestamp}.{nonce}.{method}.{path}.{sha256(body).hexdigest()}"` using the machine's shared secret.
   - Verification order:
     1. Reject missing headers -> `401 Unauthorized`.
     2. Reject unknown `machine_id` -> `401 Unauthorized`.
     3. Reject timestamp outside `±300s` (configurable skew window, injectable clock) -> `401 Unauthorized`.
     4. Constant-time comparison with `hmac.compare_digest` -> `401 Unauthorized` on mismatch.
     5. Reject replayed `(machine_id, nonce)` already seen within the skew window (persisted in SQLite `relay_nonces` table, pruned after expiry) -> `409 Conflict` / `401 Unauthorized`.
5. **Payload validation:** Pydantic models with `extra="forbid"` so unexpected fields (like raw telemetry arrays) are rejected with `422`.

### 6.2 Endpoints Proposed for T8

Aligned with `ENGINEERING.md` §7 and `VM_FREE_TRACK.md` §15 (see Conflict C1 in Section 11 regarding `/api/v1/*` prefix and login):

| Method & Path | Auth | Purpose | Allowed payload |
| --- | --- | --- | --- |
| `POST /snapshot` | HMAC + nonce | Agent pushes latest machine status snapshot | `machine_id`, `customer_id`, `name`, `health`, `last_seen`, `open_incidents` (no raw samples) |
| `POST /alert` | HMAC + nonce | Agent pushes read-only incident summary / count increment | `id`, `machine_id`, `customer_id`, `fault_type`, `operation`, `verdict`, `outcome`, `opened_at`, `closed_at` (no raw metrics, no target path, no logs) |
| `GET /machines` | Read token / scoped header (stubbed for T8; full login in V6) | Returns `MachineStatus[]` | Same shape as `frontend/src/lib/types.ts` `MachineStatus` |
| `GET /machines/{machine_id}` | Read token / scoped header | Returns `{ machine, recent }` (`MachineStatus` + `RemoteIncidentSummary[]`) | Owner sees summaries; admin gets `recent: []` |
| `GET /incidents/counts` | Read token / scoped header | Returns `IncidentCount[]` grouped by `week_start`, `fault_type`, `customer_id`, `machine_id` | Aggregate counts only |
| `GET /health` | None | Liveness probe | `{"ok": true}` |

*Note:* If the developer chooses `FRONTEND_HANDOFF.md` paths (`/api/v1/...`) and login in Conflict C1, update the route table before coding.

---

## 7. Tests First Plan

All T8 tests run on the Mac with zero real network calls, zero real credentials, and temporary SQLite files (`tmp_path`).

1. **Wording & frontend contract** (`backend/tests/explain/test_reason_codes.py` + `frontend/tests/reason-code-wording.test.ts`):
   - Every `ReasonCode` (18/18) has non-empty `owner` and `technical` text.
   - Every outcome (`APPROVE`, `BLOCK`, `DEFER`, `no_plan`, `rolled_back`) has non-empty plain wording.
   - No `owner` string contains `snake_case` or raw enum literals.
   - Frontend `REASON_CODE_DESCRIPTIONS` matches backend single source of truth verbatim.
2. **Template explanation** (`backend/tests/explain/test_templates.py`):
   - Covers `APPROVE`, `BLOCK` (single & multiple failing checks), `DEFER` (including `VERIFIER_ERROR`, `VERIFIER_TIMEOUT`), `no_plan` (with and without `RESOURCES_INSUFFICIENT`), and `rolled_back`.
   - Verifies deterministic output and `source == "template"`.
3. **Optional LLM wording & grounding** (`backend/tests/explain/test_llm_wording.py`):
   - Valid paraphrase passes grounding and returns `source == "llm"`.
   - Model invents a number (e.g. `85%` not in facts) -> falls back to template (`fallback_reason="grounding_failed"`).
   - Model flips verdict (`"approved"` on a `BLOCK`) -> falls back to template.
   - Model mentions wrong operation or leaks raw `TARGET_PROTECTED` / `snake_case` -> falls back to template.
   - Model timeout / HTTP error -> falls back to template (`timeout` / `error`).
   - `ResourceGate` fails -> LLM never called, template returned (`resources_insufficient`), `llm_running` stays `False`.
   - `llm_running` flag is `True` during call and always `False` after return or exception.
4. **SQLite outbox & migration** (`backend/tests/storage/test_outbox_repository.py`):
   - Migrates v2 -> v3 cleanly leaving existing `metric_sample` rows intact.
   - Idempotent `enqueue()` with same `idempotency_key` creates exactly one row.
   - **Offline queue then delivery:** `FakeConnectivity(online=False)` -> enqueue 2 alerts -> `dispatch_due()` sends 0 and keeps both `queued` with `attempts == 0` -> flip `FakeConnectivity(online=True)` -> `dispatch_due()` delivers both in order and marks `sent`.
   - Exponential backoff calculation and cap (`30s`, `60s`, `120s`, `240s`, capped at `3600s`).
   - Retry exhaustion marks row `failed` after `max_attempts`.
   - Permanent error (`retryable=False`) marks `failed` immediately without retrying.
   - **Restart safety:** close SQLite connection while `queued`, reopen new repository on same file, confirm rows, `attempts`, and `next_retry_at` survive and send once online.
5. **Email & WhatsApp adapters** (`backend/tests/notify/test_email.py`, `backend/tests/notify/test_whatsapp.py`):
   - Email adapter sends to local loopback test SMTP server, sets `Message-ID`, handles `4xx` retryable vs `5xx`/auth non-retryable.
   - WhatsApp adapter uses `httpx.MockTransport`, verifies request URL/body/bearer header, handles `429`/`5xx`/timeout retryable vs `400`/`401` non-retryable, enforces response size cap.
   - `mask_recipient()` masks emails and phone numbers; tests assert full recipient and secrets never appear in logs or `last_error`.
6. **Relay** (`relay/tests/test_relay.py` using FastAPI `TestClient`):
   - Valid HMAC-signed `POST /snapshot` and `POST /alert` succeed and persist.
   - Missing header, unknown machine, bad signature, expired timestamp (`> 300s` old or future) -> `401`.
   - Replayed nonce within window -> rejected.
   - Extra fields (e.g. `raw_samples`) rejected with `422`.
   - `GET /machines`, `GET /machines/{id}`, `GET /incidents/counts` return expected shapes.
   - Assert no command endpoint exists in OpenAPI schema.
   - Owner vs admin scoping check on `/machines/{id}` (`recent: []` for admin).
7. **Architecture check:** `make arch` passes (no forbidden imports; verifier still never imports `explain`, `notify`, `planners`, or `matcher`).

---

## 8. Task List (One Concern Per Commit)

No coding starts until this design doc and open decisions are approved.

| # | Task | Files | Done when |
| --- | --- | --- | --- |
| T8-1 | Add failing tests & `explain/reason_codes.py` + wording table | `backend/tests/explain/test_reason_codes.py`, `backend/src/mendro/explain/reason_codes.py` | All 18 `ReasonCode` + 5 outcomes covered, plain-language lint test passes, `make check` passes. |
| T8-2 | Add frontend wording contract test (and align 2 words if D1 approved) | `frontend/tests/reason-code-wording.test.ts` (and `frontend/src/lib/reasonCodes.ts` if approved) | `npm --prefix frontend test` passes with verbatim parity check. |
| T8-3 | Add `IncidentRecord` & fixed template builder | `backend/src/mendro/explain/record.py`, `backend/src/mendro/explain/templates.py`, `backend/tests/explain/test_templates.py` | All outcomes and multi-check failures produce deterministic explanations; `mypy --strict` passes. |
| T8-4 | Add `ExplainSettings` & optional local LLM wording + grounding checker | `backend/src/mendro/explain/llm_wording.py`, `backend/tests/explain/test_llm_wording.py` | All grounding rejections and fallback paths pass with fake `OllamaTransport`; `llm_running` guard verified. |
| T8-5 | Add SQLite migration v3 (`notification_outbox`) & repository | `backend/src/mendro/storage/schema.py`, `backend/src/mendro/storage/outbox_repository.py`, `backend/tests/storage/test_outbox_repository.py` | v2->v3 migration, uniqueness, restart safety, backoff, and offline->online tests pass. |
| T8-6 | Add `ConnectivityProbe`, `FakeConnectivity`, `OutboxDispatcher`, `mask_recipient`, `NotifySettings` | `backend/src/mendro/notify/outbox.py`, `backend/src/mendro/notify/masking.py`, `backend/tests/notify/test_outbox.py` | Dispatcher delivers queued alerts when `FakeConnectivity` flips online; masking verified. |
| T8-7 | Add email adapter (`smtplib`) tested against local test server | `backend/src/mendro/notify/email.py`, `backend/tests/notify/test_email.py` | Local SMTP tests pass for success, `4xx` retry, `5xx`/auth permanent failure, no secret leakage. |
| T8-8 | Add WhatsApp adapter (`httpx`) tested against `MockTransport` | `backend/src/mendro/notify/whatsapp.py`, `backend/tests/notify/test_whatsapp.py` | Fake HTTP tests pass for success, `429`/`5xx`/timeout retry, `400`/`401` permanent failure, size cap. |
| T8-9 | Add `relay/` FastAPI app with HMAC + nonce replay protection | `relay/app.py`, `relay/models.py`, `relay/storage.py`, `relay/tests/test_relay.py` | All HMAC, replay, scoping, and no-raw-telemetry/no-command tests pass via `TestClient`. |
| T8-10 | Update `pyproject.toml` (`mypy`/`import-linter`), `backend/.env.example`, and close-out check | `backend/pyproject.toml`, `backend/.env.example`, `PROGRESS.md` | `make check` green, `make arch` green, developer wording review signed off. |

---

## 9. Cut List (If Time Runs Short)

Ordered from **cut first** to **keep last** (aligns with `docs/ENGINEERING.md` §15):

1. **Relay and remote view** (`T8-9`, `relay/`): cut first. Local dashboard and local alerts still work completely.
2. **WhatsApp adapter** (`T8-8`, `notify/whatsapp.py`): cut second. Email remains the guaranteed alert channel.
3. **Optional LLM wording** (`T8-4`, `explain/llm_wording.py`): cut third. Fixed plain-language templates always work offline and are faster and strictly grounded.
4. **Polish** (extra wording variations, technical-detail formatting extras, relay admin filter conveniences).

**Never cut:** fixed plain-language wording (`T8-1`–`T8-3`), SQLite outbox with offline queue -> online delivery (`T8-5`–`T8-6`), and email adapter (`T8-7`). After every cut, the **offline demo** (handle fault with network off, show explanation, queue alert, restore network, deliver alert) still works end to end.

---

## 10. New Dependencies

**No new dependencies are required for T8.** Install nothing.

| Need | Already available |
| --- | --- |
| Outbox storage & relay DB | Python stdlib `sqlite3` |
| Email adapter | Python stdlib `smtplib`, `email.message` |
| Local SMTP test server | Python stdlib `socketserver` / `threading` (or fake `SMTP` class) |
| HMAC signing & constant-time compare | Python stdlib `hmac`, `hashlib`, `secrets` |
| WhatsApp adapter & fake HTTP tests | `httpx==0.28.1` (already in `backend/requirements.txt`) |
| Relay API & `TestClient` | `fastapi==0.162.5`, `starlette==1.10.0`, `uvicorn==0.54.0` (already in `backend/requirements.txt`) |
| Models & validation | `pydantic==2.14.3` (already in `backend/requirements.txt`) |
| Test runner | `pytest==9.2.0`, `pytest-cov==7.1.0` (already in `backend/requirements.txt`) |

Optional (only if developer prefers a real async SMTP server package for tests instead of a tiny stdlib server):

- `aiosmtpd`: human-readable local SMTP server fixture in tests.
  - Exact command (do **not** run without approval): `pip install aiosmtpd`
  - **Recommendation:** skip `aiosmtpd` and use a ~35-line stdlib `socketserver.TCPServer` loopback SMTP stub in `backend/tests/notify/test_email.py`.

---

## 11. Conflicts Found (Both Versions, Recommendation, Your Decision)

### C1 — Relay endpoints and login (`ENGINEERING.md` / `VM_FREE_TRACK.md` vs `FRONTEND_SPEC.md` vs `FRONTEND_HANDOFF.md`)

- **`docs/ENGINEERING.md` §7 & `docs/VM_FREE_TRACK.md` §15:** `POST /snapshot`, `POST /alert`, `GET /machines`, `GET /incidents/counts`. HMAC-signed requests; no login endpoint mentioned.
- **`docs/FRONTEND_SPEC.md` §13:** `GET /machines`, `GET /machines/{id}`, `GET /incidents/counts`. No `/api/v1` prefix, no login endpoint.
- **`docs/FRONTEND_HANDOFF.md` §4 Table B:** `POST /api/v1/auth/login` (`{email, password}` -> bearer token + 429 lockout), `GET /api/v1/machines`, `GET /api/v1/machines/:id`, `GET /api/v1/counts?customer_id=...`. Requires `Authorization: Bearer <session_token>`.
- **Recommendation:** For **T8**, build the relay ingest + read routes from `ENGINEERING.md` (`POST /snapshot`, `POST /alert`, `GET /machines`, `GET /machines/{id}`, `GET /incidents/counts`) with HMAC on `POST`, and defer owner/admin login, bearer tokens, rate-limiting, and `/api/v1` prefix alignment to **Decision `0007` / V6**.
- **Decision needed:** Approve T8 route set (`ENGINEERING.md` paths, auth deferred to V6) OR adopt `/api/v1/*` + login now?

### C2 — Whether the agent or the relay sends email and WhatsApp

- **`docs/ENGINEERING.md` §3.1, §4, §7 & `docs/VM_FREE_TRACK.md` §15:** The **agent** (`backend/src/mendro/notify/`) owns the SQLite outbox (`queued`, `sent`, `failed`), email (`smtplib`), and WhatsApp (`httpx`), so alerts queue locally while offline and send when connectivity returns. The relay only carries snapshots/counts/read-only alerts.
- **`docs/FRONTEND_HANDOFF.md` §7.3:** Also says the **local daemon** wires SMTP/messaging.
- **Ambiguity:** `ENGINEERING.md` §7 mentions `POST /alert` on the relay, which can be misread as "relay sends email/WhatsApp."
- **Recommendation:** The **agent** sends email and WhatsApp from its local SQLite outbox (required for offline-first). Relay `POST /alert` only records a read-only `RemoteIncidentSummary` for the remote dashboard; it never sends email or WhatsApp.
- **Decision needed:** Confirm agent sends email/WhatsApp and relay `POST /alert` is dashboard-summary only.

### C3 — SMS in `FRONTEND_HANDOFF.md` vs Email and WhatsApp elsewhere

- **`docs/FRONTEND_HANDOFF.md` §1 (`/alerts` row) & §7.3:** Mentions `"email, SMS, audio"` and `"Twilio/Africa's Talking for SMS"`.
- **`docs/ENGINEERING.md`, `docs/VM_FREE_TRACK.md`, `docs/FRONTEND_SPEC.md`, `frontend/src/lib/types.ts`, `frontend/src/lib/alertText.ts`:** All use **`'email' | 'whatsapp'`** only (no SMS anywhere in code or other specs).
- **Recommendation:** Keep **email and WhatsApp** for T8 (matching code and `types.ts`), and treat SMS as out of scope (update `FRONTEND_HANDOFF.md` wording later in V6/docs cleanup).
- **Decision needed:** Confirm email + WhatsApp only (no SMS adapter in T8).

### C4 — Reserved Decision `0007` (API Reconciliation): What T8 Needs Now

- `docs/VM_TRACK_DESIGN.md`, `docs/DETECTOR_DESIGN.md`, `docs/V2_LIVE_DESIGN.md`, and `docs/decisions/0006-collector-design.md` reserve **Decision `0007`** for reconciling frontend types vs backend API (settings store, demo mode, local PIN login, relay scope, cold-start state, `mode` field, score/level reads). It is not due until **V6**.
- **What T8 needs from `0007` right now (minimal subset):**
  1. Freeze `Notification.channel` as `'email' | 'whatsapp'` and decide whether to add `incident_id: str | None` to `Notification` (requested in `FRONTEND_HANDOFF.md` §6.2).
  2. Confirm whether relay read paths use `/machines` + `/incidents/counts` (`ENGINEERING.md`/`FRONTEND_SPEC.md`) or `/api/v1/machines` + `/api/v1/counts` (`FRONTEND_HANDOFF.md`).
  3. Confirm whether T8 keeps `IncidentRecord` local to `mendro.explain` rather than adding `Incident` / `Execution` to `models/core.py`.
- Everything else in `0007` (local agent API `/api/*` vs `/api/v1/*`, `PUT` vs `PATCH /settings`, PIN login, cold-start UI mode, demo endpoints, `CheckStatus.NOT_RUN`) can stay deferred until **V6**.
- **Decision needed:** Confirm keeping full `0007` for V6 with only items 1–3 decided for T8.

### C5 — Additional Minor Discrepancies Found in Repo

| # | Item | Version A | Version B | Recommendation |
| --- | --- | --- | --- | --- |
| C5a | `ReasonCode` count | `ENGINEERING.md`, `VM_FREE_TRACK.md`, `FRONTEND_SPEC.md` list 17 codes (`RESOURCES_INSUFFICIENT` marked pending) | `enums.py`, `types.ts`, `reasonCodes.ts`, `contract.test.ts` already have **18** | Use the real code (18). Update stale docs later. |
| C5b | `relay/README.md` phase label | `relay/README.md` says *"built in Phase T5"* | `ROADMAP.md`, `ENGINEERING.md`, `VM_FREE_TRACK.md` place relay in **T8** | Update `relay/README.md` in `T8-9`. |
| C5c | `faultNames.ts` path | `FRONTEND_SPEC.md` §8 refers to `lib/faultNames.ts` | Fault names actually live in `frontend/src/lib/names.ts` | Reference `names.ts`; no frontend rename. |
| C5d | `VERIFIER_ERROR` / `VERIFIER_TIMEOUT` wording | Verifier returns `DEFER` (fail-safe) | `frontend/src/lib/reasonCodes.ts` says *"Mendro stopped this fix..."* | Decide in Open Decision D1 below. |

---

## 12. Proposed Changes Requiring Approval (Not Applied Here)

None of these files were edited in this turn:
1. **`backend/src/mendro/storage/schema.py`**: add `_migration_v3` (`notification_outbox` table) and bump `LATEST_VERSION` from `2` to `3`.
2. **`backend/src/mendro/config/settings.py`**: add frozen `ExplainSettings`, `NotifySettings`, `RelaySettings` (and attach to `Settings`).
3. **`backend/.env.example`**: add empty placeholder keys for SMTP, WhatsApp, and Relay (Section 5.3).
4. **`backend/pyproject.toml`**: add `mendro.explain.*` and `mendro.notify.*` to `mypy` strict overrides; add `import-linter` contract ensuring `mendro.explain` does not import `notify`/`api`/`verifier`/`planners`? *(Note: `explain/llm_wording.py` needs `OllamaTransport` / `ResourceGate` / `LLMFlagProvider` from `planners`, so confirm whether `explain -> planners` is allowed or those protocols should move later.)*
5. **`frontend/tests/reason-code-wording.test.ts`** (and optional 2-line tweak to `frontend/src/lib/reasonCodes.ts` if D1 approved).
6. **`Notification.incident_id`** (`str | None`): keep in outbox SQLite schema now, add to frontend `Notification` type only in V6 / Decision `0007`.

---

## 13. Open Decisions Checklist

Please confirm each before T8 coding begins:

- [ ] **D1 — `VERIFIER_ERROR` / `VERIFIER_TIMEOUT` wording:** keep existing *"Mendro stopped this fix..."* OR update to *"Mendro deferred this fix..."* to match the `DEFER` verdict?
- [ ] **D2 — Wording single-source mechanism:** parse `backend/src/mendro/explain/reason_codes.py` directly from Vitest (like `contract.test.ts` parses `enums.py`), OR export a checked-in JSON table?
- [ ] **D3 — Conflict C1 (relay routes & auth):** approve `ENGINEERING.md` routes (`POST /snapshot`, `POST /alert`, `GET /machines`, `GET /machines/{id}`, `GET /incidents/counts`) with HMAC on `POST` and full login deferred to V6, OR require `/api/v1/*` + login in T8?
- [ ] **D4 — Conflict C2 (who sends alerts):** confirm agent sends email/WhatsApp from its SQLite outbox; relay `POST /alert` only records dashboard summaries.
- [ ] **D5 — Conflict C3 (SMS):** confirm email + WhatsApp only (no SMS in T8).
- [ ] **D6 — Conflict C4 (Decision `0007`):** confirm keeping full `0007` for V6, resolving only items 1–3 now.
- [ ] **D7 — `IncidentRecord` placement:** approve keeping `IncidentRecord` inside `mendro.explain` (no edit to `models/core.py` in T8).
- [ ] **D8 — `explain` importing `planners` protocols:** confirm `explain/llm_wording.py` may reuse `OllamaTransport`, `ResourceGate`, and `LLMFlagProvider` from `mendro.planners` (no verifier import, `make arch` stays green).
- [ ] **D9 — Optional SMTP test dependency:** confirm using a small stdlib `socketserver` loopback SMTP stub (zero new packages) rather than installing `aiosmtpd`.
