# Decision 0029: V3 Live Planning Results, Model-Size Choice, and Objective 2 Closure

> **Status: Approved by developer, 2026-12-26.**
> **References:** [docs/V3_LIVE_PLANNING_DESIGN.md](../V3_LIVE_PLANNING_DESIGN.md), [docs/V3_VM_RUNBOOK.md](../V3_VM_RUNBOOK.md), [docs/ROADMAP.md](../ROADMAP.md), [docs/decisions/0020-objective3-start-date.md](0020-objective3-start-date.md).

## Context

Phase `V3` validated Objective 2 (Plan) on live VM telemetry in `mendro-vm` (`mendrovn`, Linux `6.8.0-155-generic` `aarch64`, UTM/QEMU 4 vCPU, 12 GB RAM, 37 GB `/` after LVM extend, Ollama `0.40.26` CPU-only on `127.0.0.1:11434`) on branch `phase-V3-live-planning` (`901768d`), without executing any fix plan.

## Live VM Results (`VM output, pasted by developer`)

| Part | Result | Key Evidence |
|---|---|---|
| **Part 0** Prerequisites & `make check` | **PASS** | `1287 passed, 8 deselected`, `96%` coverage in VM; `cgroup2fs`, `sqlite3`, `/sandbox`, `.venv`, and baseline services verified. |
| **Part 1** Ollama & models | **PASS** | Ollama `0.40.26` bound to `127.0.0.1:11434` only; `qwen2.5:7b`, `qwen2.5:3b`, `nomic-embed-text:latest` pulled; snapshot `ollama-ready` taken. |
| **Part 2** Baseline (no fault) | **PASS** | 10-minute `mendro.run` baseline recorded `118` `metric_sample` rows, `collect_failures=0`, `incident=none`, `detection_level=0` on all `118` rows. |
| **Part 3** H4 no-fault `llm_running` probe | **PASS (visibility)** | `71` `llm_running=1` samples stored (`during_incident=0`); `qwen2.5:7b` cold run timed out at `30.03 s`, warm runs `12.05 s`, `14.07 s`, `16.66 s`. *(Flag visibility only; detector-on check remains open for `V4`/`V7`.)* |
| **Part 4** Five faults + `unknown` live planning | **4/5 rule PASS; 1 finding** | `disk_logs` -> `rotate_logs` (`rule`), `memory_leak` -> `restart_application` (`rule`, `+11.29%` process RAM rise, `16.40%` process RAM), `service_down` -> `restart_service` (`rule`), `config_error` -> `rollback_config` (`rule`, `27.8%` CPU). `disk_temp_files` returned `plan: null` (`disk_growth_pct_per_min = 0.358%/min < 0.5%/min`, despite `/sandbox/app/tmp` growing at `7.37 MB/min`; fallback `7B` timed out at `30.03 s`). `unknown` exercised the LLM path (`plan: null`, `7B` timed out at `30.04 s`). |
| **Part 5** Latency & model-size decision | **7B fails, 3B passes** | `qwen2.5:7b`: warm median `18.89 s` (`20.17 s`, `17.82 s`, `18.89 s`), **cold run timed out at `30.03 s`**. `qwen2.5:3b`: **cold `24.20 s` (`accepted=true`)**, warm median `9.03 s` (`12.35 s`, `9.03 s`, `5.11 s`), `0` gate refusals, `0` timeouts (`49` `llm_running=1` samples stored). |
| **Part 6 & 7** Evidence bundle & cleanup | **PASS** | `10` artifact files in `evaluation/v3/`; `make reset` clean; VM powered off; UTM snapshot `v3-done` saved. |

## Decisions

1. **Default local model (`qwen2.5:3b`).** Under the pre-committed `V3` latency rule (`median warm < 30 s` and every cold run `< 30 s` with no timeout/error or gate refusal), `qwen2.5:7b` failed on cold start (`30.03 s` timeout in Part 3 and Part 5) and `qwen2.5:3b` passed (`24.20 s` cold, `9.03 s` warm median). `qwen2.5:3b` is confirmed as the VM default model.
2. **Accept `disk_temp_files` missed rule plan as a V3 finding.** `MatcherSettings.disk_temp_growth_pct_per_min` (`0.5%/min`) is **not** changed to make `V3` pass. The `0.358%/min` vs `7.37 MB/min` folder-growth gap is recorded as a finding and Objective 2 (`V3`) is closed so Objective 3 (`V4`) can begin.
3. **Carry-forward items for `V4` / `V5` / `V7`:**
   - **Detector-on `llm_running` check:** Part 3 proved `llm_running=1` flag visibility only; `V4`/`V7` must run the real detector with `llm_running` samples and confirm no false detection.
   - **Check 2 placeholders (`Decision 0028`, first `V4` item):** Live Part 4 runs showed `shopapp.service` `ram_pct = 16.40%` under `memory_leak` (vs `80.0%` placeholder) and `cpu_pct = 27.8%` under `config_error` (vs `90.0%` placeholder), so Check 2 would likely block live `memory_leak` and `config_error` plans today. `V4` must measure and replace both via a new decision record as its first item.
   - **No LLM plan produced by `planners.live` (`qwen2.5:3b` untested on that path):** Neither `disk_temp_files` nor `unknown` produced an LLM plan in `planners.live` (both hit `7B` `30.0 s` timeouts); `qwen2.5:3b` was measured in `planners.latency` only and has not been tested in `planners.live`.
   - **Rule passes do not show diagnosis:** The four rule passes (`disk_logs`, `memory_leak`, `service_down`, `config_error`) used a hand-given `--fault` flag and do not test fault-type diagnosis from `unknown`.
   - **`disk_temp_files` testbed finding:** `disk_temp_files` grew below its own minimum signature (`0.358%/min < 0.5%/min` matcher threshold).
   - **`LLMSettings` resource-gate thresholds:** `min_free_ram_mb = 6144` and `min_free_disk_mb = 8192` are still Mac placeholders.
   - **`memory_leak` bad rows:** `memory_leak` recorded bad plans remain tracked in [docs/ROADMAP.md](../ROADMAP.md).
   - **VM environment notes:** `/` was extended from `18.5 GiB` to `36.95 GiB` (LVM) and `sqlite3` was installed in the VM during `V3` Part 0.

## Addendum — 2026-12-27: Cold `qwen2.5:3b` `planners.live` Run and Inferred `V4` Findings

1. **Cold `qwen2.5:3b` `planners.live` (`evaluation/v3/live_unknown_3b_cold.json`, one run, `VM output, pasted by developer`):**
   - `planners.live --disk-path /sandbox --fault unknown --model-tag qwen2.5:3b` ran after unloading `qwen2.5:3b` (`keep_alive=0`), with **RAG off** (`rag_enabled=false`).
   - Result: `plan_source = "llm"`, `model_name = "qwen2.5:3b"`, `plan_ms = 20926.901` (~`20927 ms`, under `30000 ms`), `errors = []` (no timeout).
   - It proposed `restart_application` on `shopapp.service` on a **healthy baseline** (`cpu_pct = 26.8%`, `ram_pct = 4.61%`, `disk_pct = 53.31%`, `process_ram_rise_pct = -0.29%`).
   - LLM plans with `fault_type = unknown` fail Verifier **Check 3** (`ACTION_NOT_ALLOWED_FOR_FAULT`, since `unknown` is in no operation's `allowed_faults`), so they are **advisory only** and cannot pass verification.
   - `model_digest` was `null` in the live output.
2. **Inferred `V4` finding (inferred from V3 readings, not from a verifier run):**
   - Under current `policy.yaml` / `VerifierSettings` Check 2 thresholds, `disk_logs` and `disk_temp_files` would be **BLOCK**ed at about `55%` disk (`disk_pct = 55.50%` / `54.63%`, `disk_growth_pct_per_min = 0.49%` / `0.36%` vs `>= 90%` or `>= 2%/min`), `memory_leak` (`shopapp.service` `ram_pct = 16.40%` vs `80.0%` placeholder) and `config_error` (`cpu_pct = 27.8%` vs `90.0%` placeholder) would be **BLOCK**ed, and `service_down` would **DEFER** (absent `busy` signal in `service_state`).
   - Notably, `config_error` CPU (`27.8%`) was close to the healthy baseline CPU (`26.8%`).
