# Mendro LLM Recorder Design (Phase T4)

Commit as `docs/T4_LLM_RECORDER_DESIGN.md`. This is the detailed design for phase `T4`. `ENGINEERING.md` and `VM_FREE_TRACK.md` stay the source for principles and contracts, and `docs/OBJECTIVE2_DESIGN.md` stays the source for Objective 2 sequencing (`T3 -> T4 -> T5 -> T6 -> T7 -> V3 -> V4` per Decision `0020`). If `T4_LLM_RECORDER_DESIGN.md` and `OBJECTIVE2_DESIGN.md` disagree, this file wins on how `T4` is built and `OBJECTIVE2_DESIGN.md` wins on sequencing. If a decision here changes, edit this file first, then the code, and record the reason in `docs/decisions/`.

---

## 1. Purpose and scope

Phase `T4` builds the fallback LLM planner (recorder) for incidents that the `T3` rule table does not handle (`FaultType.UNKNOWN` or unmatched targets). It generates and records `FixPlan` proposals without ever executing them.

**It does:**
- Check free RAM and free disk via a **resource gate** (`ReasonCode.RESOURCES_INSUFFICIENT`) before loading the local model.
- Load an Ollama quantized local model on demand (`qwen2.5:7b` pinned tag default, `3`–`4B` fallback in `V3`), enforce JSON-schema constrained output (~`100` tokens), re-validate with Pydantic `FixPlan` under untrusted-output rules, and unload afterwards.
- Support a **direct recorder mode** (`fault_type` + `evidence` in, `FixPlan` out, bypassing `PlannerChain`) to build the evaluation dataset across all five faults.
- Provide a real `llm_running` flag state (`LLMFlagProvider` backed by `threading.Event`, combined with `DetectorFlags` via `CompositeFlagProvider` in `main.py` only) so `Collector` samples taken during inference are flagged `llm_running=True`.
- Retrieve context from a **runbook RAG** (`20`–`30` entries, none recommending an action outside the five operations, `nomic-embed-text` embeddings via Ollama, vectors stored in SQLite, cosine similarity in `numpy`).
- Record every generated plan to `evaluation/recorded_plans/*.jsonl` with prompt (or `prompt_ref` sidecar if needed to stay under `MAX_REPLAY_LINE_BYTES`), structured evidence summary, pinned `model_name`, `model_digest`, local/cloud backend, `origin="recorded"`, `platform="macos"`, and timestamp.
- Provide an **optional cloud adapter** (off by default, deferred to the last optional task, online only, sending only the structured allowlist) tried only if the local model fails or is skipped by the resource gate.

**It does not:**
- Execute any action (`V5`) or verify plans (`T5`–`T7`).
- Run on known faults when `RuleTablePlanner` matches (known faults never load the LLM).
- Measure VM CPU latency or choose the final VM model size (`V3`).
- Change the detector, thresholds, features, or `0012`.

---

## 2. Contracts used & pending addition

- **Existing contracts**: `Planner`, `EvidenceSource`, `FixPlan` (`PlanSource.LLM`), `Operation`, `FaultType`, `Clock` (`models/`), `FlagProvider` (`collector/ports.py`), `ReplayEntry` / `PlanOrigin.RECORDED` (`planners/replay.py`).
- **Pending contract addition (requires developer approval at `T4` plan gate)**:
  - `ReasonCode.RESOURCES_INSUFFICIENT` in `backend/src/mendro/models/enums.py` (documented as pending in `ENGINEERING.md` §5 and `VM_FREE_TRACK.md` §5).

---

## 3. Planner order & architecture

Within `PlannerChain`:
1. `RuleTablePlanner` (`T3`) — deterministic rules first.
2. `ResourceGate` (`T4`) — checks free RAM and free disk against `LLMSettings`. If insufficient, logs `ReasonCode.RESOURCES_INSUFFICIENT` and skips local model.
3. `LocalLLMRecorder` (`T4`) — Ollama on loopback `localhost`, constrained JSON, RAG context, on-demand load/unload.
4. `CloudLLMRecorder` (`T4`, optional, deferred last) — off by default; tried only if enabled, online, and local model failed or was skipped, sending only the structured allowlist.
5. `None` — incident logged without a plan.

**Direct recorder mode (evaluation dataset generation):**
- `LocalLLMRecorder` also exposes a direct recording entrypoint (`fault_type` + `evidence` in -> `FixPlan` out, bypassing `PlannerChain` and `RuleTablePlanner`) so `T4` can record LLM-proposed plans across all five target faults as well as `FaultType.UNKNOWN`.

**Dependency rules (`make arch`):**
- `verifier` must never import `planners`, `matcher`, or `explain`.
- `planners` must never import `verifier`, `collector`, or `detector`.
- `LLMFlagProvider` lives in `planners/llm_flags.py`; `CompositeFlagProvider` (combining `DetectorFlags.during_incident()` and `LLMFlagProvider.llm_running()`) is wired in `main.py` only.
- Unit tests use fake HTTP/Ollama/cloud transports and `FakeClock`; zero real network calls in unit tests.

---

## 4. Component design

### 4.1 Resource gate & `llm_running` flag
- `LLMSettings` (`config/settings.py`) defines named resource-gate thresholds with stated reasons, explicitly labelled **Mac placeholders until `V3`**:
  - `min_free_ram_mb: int = 6144` — headroom for `7B` Q4 weights + KV cache without host swapping (**Mac placeholder until `V3`**).
  - `min_free_disk_mb: int = 8192` — headroom for Ollama model blobs plus OS/log space (**Mac placeholder until `V3`**).
- `ResourceGate` checks available RAM and free disk space against `LLMSettings` via injectable probes; if insufficient (or unreadable), it skips local inference and logs `ReasonCode.RESOURCES_INSUFFICIENT`.
- `LLMFlagProvider` uses a `threading.Event` (`set()` before model load/inference, `clear()` in a `finally` block after `keep_alive=0` unload). `CompositeFlagProvider` combines it with `DetectorFlags.during_incident()` in `main.py` only.

### 4.2 Runbook RAG (`20`–`30` entries)
- Runbook entries stored as structured markdown/JSON (`20`–`30` entries covering the five faults and safe recovery boundaries). **Review rule:** no runbook entry may recommend an action outside the five `Operation` enum values (developer review gate at `C1`).
- Embedded via pinned `nomic-embed-text` through Ollama, vectors stored in SQLite, top-$k$ retrieved via `numpy` cosine similarity.

### 4.3 Transport safety, untrusted output, & recording (`evaluation/recorded_plans/*.jsonl`)
- **Ollama transport safety:** Base URL validated as loopback (`localhost`, `127.0.0.1`, or `::1`) at settings/client construction; explicit connect and read timeouts; maximum HTTP response size cap; pinned model tag in `LLMSettings` (`qwen2.5:7b` / `nomic-embed-text`) and resolved `model_digest` recorded on every entry.
- **Structured-only prompt:** Built exclusively from structured fields (`fault_type`, numeric metric summaries, and `policy.yaml` `scope_roots` names) plus top-$k$ RAG snippets and closed `Operation` enum values. **No raw logs or file contents** are ever included in the prompt.
- **Untrusted LLM output rules:** Ollama `format` enforces JSON schema, then the recorder:
  1. Validates with Pydantic and rejects any operation outside the closed `Operation` enum.
  2. Checks the proposed `target` against `policy.yaml` `scope_roots` for that operation (rejecting out-of-scope targets).
  3. Stamps `source=PlanSource.LLM` and `fault_type` itself from the caller's input (never trusting LLM-supplied `source` or `fault_type`).
- **JSONL recording & line size:** Each recorded line is written to `evaluation/recorded_plans/*.jsonl` with: `plan` (`FixPlan`), `origin="recorded"`, `model_name` (pinned tag), `model_digest`, `backend` (`"local"` or `"cloud"`), `prompt`, `evidence`, `timestamp`, and `platform="macos"` (per `VM_FREE_TRACK.md` §11).
  - `ReplayEntry` (`planners/replay.py`) ignores extra fields by default (verified by test in `test_replay_planner.py`).
  - Pre-write size check verifies each serialized JSONL line is under `MAX_REPLAY_LINE_BYTES` (`16_384` bytes); if a line would exceed the cap, the full prompt is spilled to a sidecar (`<stem>.prompts.jsonl`) and replaced with `prompt_ref` so `ReplayPlanner.from_jsonl` never fails.

### 4.4 Optional cloud adapter (off by default, deferred last)
- Disabled by default in `LLMSettings` (`cloud_enabled: bool = False`) and deferred to the last optional implementation task (`Task E`).
- Sends **only the structured allowlist** (`fault_type`, numeric metrics, `scope_roots` names) — never pattern-redacted free text, raw logs, or file contents.

---

## 5. Module layout

```text
backend/src/mendro/
  models/enums.py            # + ReasonCode.RESOURCES_INSUFFICIENT (at T4 gate)
  config/settings.py         # + LLMSettings
  planners/
    __init__.py
    llm_flags.py             # LLMFlagProvider / CompositeFlagProvider
    resource_gate.py         # ResourceGate
    rag.py                   # SQLite + numpy cosine runbook RAG
    llm_recorder.py          # Ollama client, constrained JSON, JSONL recorder
    cloud_adapter.py         # Optional redacted cloud fallback (off by default)
evaluation/recorded_plans/   # Recorded JSONL plans (Mac-generated in T4)
```

---

## 6. Environment & Ollama install commands (for developer approval)

Python dependencies (`httpx`, `numpy`, `pydantic`, `sqlite3`) are already installed in `.venv`. Ollama is not installed yet. Exact commands awaiting developer approval before `T4` live recording:

```bash
brew install ollama
ollama pull qwen2.5:7b
ollama pull nomic-embed-text
```

*(Alternative `3`–`4B` fallback if needed later in `V3`: `ollama pull qwen2.5:3b`.)*

---

## 7. Test strategy, acceptance, and risks

- **Tests first**: fake Ollama/cloud HTTP transports, fake RAM/disk probes for `ResourceGate`, `FakeClock`, and in-memory/tmp SQLite for RAG vectors.
- **Acceptance**: `make check` passes; live Mac smoke records valid `FixPlan` entries to `evaluation/recorded_plans/` with prompt, model name, local/cloud, and timestamp; never executes anything; developer reviews a sample.
- **Cut order if time runs short (Decision `0020` §9)**: cut optional cloud adapter first, then RAG breadth.

---

## 8. Decisions (T4)

| # | Decision | What and why |
|---|---|---|
| D1 | Ollama on `localhost` with `format` JSON schema | Constrained decoding forces valid `FixPlan` JSON shape; re-validated by Pydantic (`ENGINEERING.md` §3.1). |
| D2 | `20`–`30` runbook entries in SQLite + `numpy` | Small corpus needs no vector database (`ENGINEERING.md` §3.1). |
| D3 | On-demand load/unload + `llm_running` flag | Prevents memory pressure and keeps detector retraining/check 2 isolated from LLM load (`finally` guarantees reset). |
| D4 | `ReasonCode.RESOURCES_INSUFFICIENT` | Resource gate skips local model when RAM/disk is too low rather than destabilising the host. |
| D5 | Optional cloud adapter off by default (structured allowlist) | Preserves offline-first core; deferred to last optional task, sends only structured allowlist (`fault_type`, numeric metrics, `scope_roots`), never pattern-redacted free text. |
| D6 | Record Mac origin, pinned tag & digest, bounded line size | `T4` plans are generated on macOS with pinned tag + `model_digest`, labelled `origin="recorded"`, and kept under `MAX_REPLAY_LINE_BYTES` (sidecar `prompt_ref` fallback). |
| D7 | Untrusted output & direct recorder mode | Recorder stamps `source=LLM` and `fault_type`, checks `Operation` and `scope_roots`, and supports direct mode (bypassing chain) to record across all five faults. |

---

## 9. Review gate (`"review a sample"`)

At the end of `T4`, the developer reviews:
1. A sample of recorded JSONL entries in `evaluation/recorded_plans/` (prompt, evidence, model name, local/cloud, timestamp, valid `FixPlan`).
2. `ResourceGate` behaviour (`ReasonCode.RESOURCES_INSUFFICIENT`).
3. Cloud adapter redaction and default-off config.
4. `make check` output on `phase-T4-llm-recorder`.
