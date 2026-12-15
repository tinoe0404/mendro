# Mendro LLM Recorder Design (Phase T4)

Commit as `docs/T4_LLM_RECORDER_DESIGN.md`. This is the detailed design for phase `T4`. `ENGINEERING.md` and `VM_FREE_TRACK.md` stay the source for principles and contracts, and `docs/OBJECTIVE2_DESIGN.md` stays the source for Objective 2 sequencing (`T3 -> T4 -> T5 -> T6 -> T7 -> V3 -> V4` per Decision `0020`). If `T4_LLM_RECORDER_DESIGN.md` and `OBJECTIVE2_DESIGN.md` disagree, this file wins on how `T4` is built and `OBJECTIVE2_DESIGN.md` wins on sequencing. If a decision here changes, edit this file first, then the code, and record the reason in `docs/decisions/`.

---

## 1. Purpose and scope

Phase `T4` builds the fallback LLM planner (recorder) for incidents that the `T3` rule table does not handle (`FaultType.UNKNOWN` or unmatched targets). It generates and records `FixPlan` proposals without ever executing them.

**It does:**
- Check free RAM and free disk via a **resource gate** (`ReasonCode.RESOURCES_INSUFFICIENT`) before loading the local model.
- Load an Ollama quantized local model on demand (`7`–`8B` default, `3`–`4B` fallback), enforce JSON-schema constrained output (~`100` tokens), re-validate with Pydantic `FixPlan`, and unload afterwards.
- Provide a real `llm_running` flag state (`FlagProvider`) so `Collector` samples taken during inference are flagged `llm_running=True` (for `V3` isolation testing).
- Retrieve context from a **runbook RAG** (`20`–`30` entries, `nomic-embed-text` embeddings via Ollama, vectors stored in SQLite, cosine similarity in `numpy`).
- Provide an **optional cloud adapter** (off by default, online only, redacted input) tried only if the local model fails or is skipped by the resource gate.
- Record every generated plan to `evaluation/recorded_plans/*.jsonl` with prompt, evidence summary, model name, local/cloud backend, `origin="recorded"`, and timestamp.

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
3. `LocalLLMRecorder` (`T4`) — Ollama on `localhost`, constrained JSON, RAG context, on-demand load/unload.
4. `CloudLLMRecorder` (`T4`, optional) — off by default; tried only if enabled, online, and local model failed or was skipped, using redacted input.
5. `None` — incident logged without a plan.

**Dependency rules (`make arch`):**
- `verifier` must never import `planners`, `matcher`, or `explain`.
- `planners` must never import `verifier`.
- Unit tests use fake HTTP/Ollama/cloud transports and `FakeClock`; no real network calls in unit tests.

---

## 4. Component design

### 4.1 Resource gate & `llm_running` flag
- Checks available RAM and free disk space against named thresholds in `LLMSettings` (`config/settings.py`).
- Sets `llm_running=True` before model load/inference and resets `llm_running=False` in a `finally` block after unloading (`keep_alive=0`), combined with `DetectorFlags.during_incident()` via a `CompositeFlagProvider`.

### 4.2 Runbook RAG (`20`–`30` entries)
- Runbook entries stored as structured markdown/JSON (`20`–`30` entries covering the five faults and safe recovery boundaries).
- Embedded via `nomic-embed-text` through Ollama, vectors stored in SQLite, top-$k$ retrieved via `numpy` cosine similarity.

### 4.3 Constrained JSON & recording (`evaluation/recorded_plans/*.jsonl`)
- Prompt includes fault type, evidence summary, top-$k$ RAG snippets, and the closed `Operation` enum values.
- Ollama `format` parameter enforces JSON schema; response is validated with `FixPlan.model_validate` (`source=PlanSource.LLM`).
- Each recorded line is written to `evaluation/recorded_plans/*.jsonl` with: `plan` (`FixPlan`), `origin="recorded"`, `model_name`, `backend` (`"local"` or `"cloud"`), `prompt`, `evidence`, `timestamp`, and `platform="macos"` (for evaluation honesty per `VM_FREE_TRACK.md` §11).

### 4.4 Optional cloud adapter (off by default)
- Disabled by default in `LLMSettings` (`cloud_enabled: bool = False`).
- Redacts hostnames, paths outside scope, and secrets/credentials before sending any prompt externally.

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
| D5 | Optional cloud adapter off by default | Preserves offline-first core; only runs when explicitly enabled, online, and local model failed/skipped, with redacted input. |
| D6 | Record Mac origin honestly | `T4` plans are generated on macOS and replayed in evaluation (`T7`/`V7`), labelled `origin="recorded"`. |

---

## 9. Review gate (`"review a sample"`)

At the end of `T4`, the developer reviews:
1. A sample of recorded JSONL entries in `evaluation/recorded_plans/` (prompt, evidence, model name, local/cloud, timestamp, valid `FixPlan`).
2. `ResourceGate` behaviour (`ReasonCode.RESOURCES_INSUFFICIENT`).
3. Cloud adapter redaction and default-off config.
4. `make check` output on `phase-T4-llm-recorder`.
