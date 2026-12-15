# Decision 0025: T4 LLM Recorder Contracts, Security Rules, and Recorded-Line Sizing

> **Status: Proposed for T4 approval, 2026-12-15.**
> **References:** [docs/T4_LLM_RECORDER_DESIGN.md](../T4_LLM_RECORDER_DESIGN.md), [docs/ENGINEERING.md](../ENGINEERING.md), [docs/VM_FREE_TRACK.md](../VM_FREE_TRACK.md), [docs/OBJECTIVE2_DESIGN.md](../OBJECTIVE2_DESIGN.md).

## Context
Phase `T4` introduces the fallback LLM recorder (`planners/`), an optional `ReasonCode` addition, a live `llm_running` flag for `Collector` samples, and JSONL plan recording for later replay in `T7`/`V7`. Before writing code, six design and contract details require an explicit record:
1. Adding `ReasonCode.RESOURCES_INSUFFICIENT` to `backend/src/mendro/models/enums.py` and keeping the frontend enum contract (`frontend/tests/contract.test.ts`) in sync.
2. Providing `llm_running` state to `Collector` without violating `import-linter` (`planners` must never import `collector` or `detector`).
3. Supporting a direct recorder mode to generate evaluation plans across all five faults even though `PlannerChain` normally routes known faults to `RuleTablePlanner`.
4. Treating LLM output as untrusted and restricting prompts (and any optional cloud payload) to a strict structured allowlist.
5. Validating Ollama transport boundaries (loopback URL, timeouts, response size cap, pinned model tag, recorded model digest) and naming `LLMSettings` resource-gate thresholds as Mac placeholders until `V3`.
6. Ensuring recorded JSONL lines remain compatible with `ReplayPlanner.from_jsonl` (`MAX_REPLAY_LINE_BYTES = 16_384`).

## Decisions

1. **`ReasonCode.RESOURCES_INSUFFICIENT` & minimal frontend mirror:**
   - Add `RESOURCES_INSUFFICIENT = "RESOURCES_INSUFFICIENT"` to `ReasonCode` in `backend/src/mendro/models/enums.py` (as documented pending in `ENGINEERING.md` §5 and `VM_FREE_TRACK.md` §5).
   - Because `frontend/tests/contract.test.ts` asserts `ReasonCode` count (`17`) and exact parity with `REASON_CODES` in `frontend/src/lib/types.ts`, and `frontend/src/lib/reasonCodes.ts` types `REASON_CODE_DESCRIPTIONS` as `Record<ReasonCode, ReasonCodeDescription>`, a minimal three-file frontend mirror update is proposed for developer approval (`types.ts`, `reasonCodes.ts`, `contract.test.ts` count `17 -> 18`). No frontend files are edited without explicit approval.

2. **`llm_running` flag provider (`LLMFlagProvider` / `CompositeFlagProvider`):**
   - Implement `LLMFlagProvider` in `planners/llm_flags.py` backed by a `threading.Event` (set `True` before model load/inference, cleared in a `finally` block after unload).
   - Implement `CompositeFlagProvider` (wired only in `main.py`) combining `DetectorFlags.during_incident()` and `LLMFlagProvider.llm_running()` behind the existing `FlagProvider` protocol (`collector/ports.py`). `planners/` never imports `collector` or `detector`, preserving all `make arch` contracts.

3. **Direct recorder mode:**
   - `LocalLLMRecorder` supports direct invocation (`fault_type` + `evidence` in -> `FixPlan` out, bypassing `PlannerChain` and `RuleTablePlanner`) so `T4` can build the `evaluation/recorded_plans/*.jsonl` dataset across all five fault types as well as `FaultType.UNKNOWN`.

4. **Untrusted LLM output rules:**
   - The recorder always stamps `source=PlanSource.LLM` and `fault_type` itself from the caller's input (never trusting LLM-supplied `source` or `fault_type`).
   - Operations outside the closed `Operation` enum are rejected.
   - Proposed targets are checked against `policy.yaml` `scope_roots` for the chosen operation; out-of-scope proposals are rejected.

5. **Structured-only prompt & cloud allowlist rule:**
   - Prompts are built exclusively from structured fields: `fault_type`, numeric metric summaries, and `scope_roots` names. Raw logs and arbitrary file contents are never included.
   - The optional cloud adapter (deferred to the last optional task, off by default) sends **only this structured allowlist**, rather than relying on pattern-based redaction of free text.

6. **Ollama transport safety, pinned model tag, and resource-gate placeholders:**
   - Ollama base URL is validated as loopback (`localhost`, `127.0.0.1`, or `::1`), with explicit connect/read timeouts and a maximum HTTP response size cap. Unit tests make zero real network calls.
   - Pin the Ollama model tag in `LLMSettings` (e.g., `qwen2.5:7b` and `nomic-embed-text`) and record the resolved `model_digest` in each JSONL entry.
   - Resource-gate thresholds in `LLMSettings` (`min_free_ram_mb`, `min_free_disk_mb`) are named with stated reasons and explicitly labelled **Mac placeholders until `V3`** (where VM sizing is measured).

7. **Recorded-line size handling (`MAX_REPLAY_LINE_BYTES`):**
   - `ReplayEntry` (`planners/replay.py`) ignores extra JSONL fields by default (Pydantic `extra="ignore"`), verified by a dedicated unit test in `test_replay_planner.py`.
   - `ReplayPlanner.from_jsonl` enforces `MAX_REPLAY_LINE_BYTES = 16_384`. Structured allowlist prompts + evidence summaries are ~1–2 KiB, well under `16_384` bytes. The recorder enforces a pre-write byte-length check against `MAX_REPLAY_LINE_BYTES` and, if a line would exceed it, spills the `prompt` text to a sidecar file (e.g., `<stem>.prompts.jsonl`) referenced by `prompt_ref` so `ReplayPlanner.from_jsonl` never fails on line size.

## Consequences
- `T4` implementation proceeds in split, single-concern tasks (`A`, `B`, `C1`, `C2`, `D1`, `D2`, `D3`, optional `E`, `F`) on `phase-T4-llm-recorder`.
- Frontend mirror update waits for explicit developer approval because Track F (`frontend-v1`) is otherwise frozen.
