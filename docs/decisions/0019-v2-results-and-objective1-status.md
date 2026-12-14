# Decision 0019: V2 Live Results and Objective 1 Status

> **Status: Option A selected by developer, 2026-12-14.**
> **Date:** 2026-12-14 (**18 days** remaining before `2027-01-01`).

## Context
Phase V2 evaluated the frozen T1 collector and T2 Isolation Forest detector (`200` trees, seed `42`, percentiles `99.0` and `99.9`, persistence `3` of `5`, `clear_samples=5`, `1800 s` exclusion margin, `24 h` rolling window, hourly retraining) against live Linux telemetry and 25 fault episodes (`5` blocks × `5` faults) in `mendro-vm` (`evaluation/v2_run/`).

- **Timeline (UTC)**: Run start `2026-12-07 07:14:12.7`; `mode=model` at `08:40:12.7` (`86.0 min`); `SOAK_START=1796649280` (`13:14:40` Dec 7); pre-episode soak `13:14:40` Dec 7 to `06:25:40.1` Dec 8 (`17.18 h`, `0.82 h` short of `18 h`, with a `53.86 min` Mac sleep gap `04:33:22.6`–`05:27:14.2 UTC`); 25 episodes `2026-12-08 06:25:40.1` to `2026-12-09 01:00:41.9`; full DB span `46.91 h`; offline check `2026-12-09 07:22:54`–`07:54:54` (`33` heartbeats, `PROGRESS.md` VM output).
- **VM commits**: Git commit hashes at learning start and episode start are **missing** from `evaluation/v2_run/`. Commit `0cba952` was made at `2026-12-08 06:11:43 UTC` (`14 min` before episodes started).
- **Pre-episode soak `READY` events**: `3` `READY_FOR_PLANNING` events (`06:00:37.7`, `06:03:17.7`, `06:12:22.7 UTC`, all `source=model`), `33–45 min` after sleep recovery; developer VM activity `06:01–06:25 UTC` is **missing** (not recorded).

## Decision 0012 Criteria Table (Live Result)

| Criterion | Requirement (`0012`) | Live Measured Result (`evaluation/v2_run/`, `PROGRESS.md`) | Verdict |
|---|---|---|---|
| **Linux metrics** | Within `V2-2` tolerances + own-process exclusion | Met in `V2-2` (`PROGRESS.md`) | **MANUAL** (verified in `V2-2`) |
| **Stability** | `0` unhandled exceptions, `collect_failures=0`, no retrain starvation after first success | `0` unhandled exceptions, `collect_failures=0`, `retrain_ok=43`, `retrain_starved_after_first=0` | **PASS** |
| **Soak false alarms** | `<= 2` `READY` in `18 h` soak; report `READY` and noise-open rates | `17.18 h` pre-episode soak: `3` `READY` (`0.1746/h`), `251` opens (`14.6077/h`), `1` gap (`53.86 min`) | **FAIL** |
| **Detection (`disk_temp_files`)** | `>= 4/5` valid episodes (`5` valid target, max `8` attempts) | `4/5` valid, `1` detected (`1686.9 s`, `MODEL`) | **FAIL** |
| **Detection (`disk_logs`)** | `>= 4/5` valid episodes (`5` valid target, max `8` attempts) | `2/5` valid, `1` detected (`2317.7 s`, `MODEL`; `1` rejected detected) | **FAIL** |
| **Detection (`memory_leak`)** | `>= 4/5` valid episodes (`5` valid target, max `8` attempts) | `3/5` valid, `0` detected | **FAIL** |
| **Detection (`service_down`)** | `>= 4/5` valid episodes (`5` valid target, max `8` attempts) | `4/5` valid, `0` detected (`1` rejected detected at `12.6 s`, `MODEL`) | **FAIL** |
| **Detection (`config_error`)** | `0012` carve-out (`0017`: `cs` not in 5 features) | `1/5` valid, `0` detected | **FINDING** |
| **Clearing** | Incident clears after fault ends and `make reset` | `24/25` cleared (`config_error-1796749794` never opened) | **PASS** |
| **Offline** | Collector & detector run `>= 30 min` with adapter off | `33` heartbeats (`07:22:54`–`07:54:54 UTC` Dec 9), `samples 587->971` (`PROGRESS.md`) | **MANUAL** (**PASS**) |

**Objective 1 (`0012`) is NOT met** on the live run: soak false alarms failed (`3 > 2` in `17.18 h`), four faults failed detection, and the `5`-valid-episodes-per-fault requirement was not completed (`14/25` valid; rejected episodes were not rerun).

## Post-Hoc Diagnostic (Offline, Frozen Model)
> **POST-HOC DIAGNOSTIC, not the live result.** (`evaluation/v2_posthoc_diagnostic.py`, trained on `4324` clean learning samples `ts < 1796649280.0`, `frozen_lower=0.113418`, `frozen_upper=0.219934`, no retraining).

| Metric / Fault | Live Result | Post-Hoc Frozen Model |
|---|---|---|
| Pre-episode soak (`17.18 h`) | `3` `READY` (`0.1746/h`), `251` opens (`14.61/h`) | `2` `READY` (`0.1164/h`), `491` opens (`28.58/h`) |
| `disk_temp_files` | `4/5` valid, `1` det (`1` any) | `1/5` valid, `0` det (`1` any) |
| `disk_logs` | `2/5` valid, `1` det (`2` any) | `1/5` valid, `0` det (`0` any) |
| `memory_leak` | `3/5` valid, `0` det (`0` any) | `0/5` valid, `0` det (`0` any) |
| `service_down` | `4/5` valid, `0` det (`1` any) | `1/5` valid, `0` det (`1` any) |
| `config_error` | `1/5` valid, `0` det (`0` any) | `1/5` valid, `0` det (`0` any) |

## Key Findings
1. **Retrain contamination (`0008` D18) vs feature/threshold limits**: Under `0008` D18, `during_incident` is set only from `READY_FOR_PLANNING` to `CLEARED`, so unconfirmed faults remained in the `24 h` rolling window. However, the post-hoc frozen-model diagnostic detected **0 additional episodes** (`disk_logs` dropped from `2` to `0` any-det) and doubled noise opens (`28.58/h` vs `14.61/h`), dirtying `21/25` baselines. This shows the current 5-feature `99.9th`-percentile model itself struggles on these fault shapes, not retrain contamination alone.
2. **V2 disk fault rates below V1 `0017` signatures**: `disk_temp_files` (`export_rows=300`) averaged `0.37–0.39 pts/min` net (`max_growth` `0.47–0.54`, max disk `69.1%`, never reached `90%`) vs `1.63 pts/min` in `0017`. `disk_logs` averaged `0.45–0.50 pts/min` net (`max_growth` `0.72–0.82`) vs `2.06 pts/min` in `0017`.
3. **`memory_leak` & `config_error` features**: `memory_leak` reached `+15` RAM points (`0/3` valid det) and `config_error` moved `cs` not `cpu_pct` (`0/1` valid det), confirming `T2`/`0017` feature-visibility limits.
4. **`17.18 h` soak**: Short of `18 h` by `0.82 h`, with a `53.86 min` Mac sleep gap and `3` `READY` events `33–45 min` after recovery.
5. **`0cba952` rule change**: Changed `validate_episode` and `_has_continuous_clean_hold` at `06:11:43 UTC` Dec 8 (`14 min` before episodes) to match `0012` line 31. Under the previous rule, valid counts were `2/5, 0/5, 3/5, 2/5, 1/5` (`0` det); under `0cba952`, `4/5, 2/5, 3/5, 4/5, 1/5` (`2` det).

## Options (Developer to Choose)

With **18 days** remaining from `2026-12-14` to `2027-01-01` (Objective 3 start deadline):

- **Option A — Accept live result, document findings, tag `V2-run-complete`, carry findings forward**:
  - **Cost**: `0` additional VM hours, `0–1` day (finish close-out steps 6–8 today/tomorrow).
  - **Schedule**: Leaves **17–18 days** for Objective 2 (`T3`, `T4`, `V3`) before `2027-01-01`.
  - **Effect on dissertation**: Honest empirical evaluation of an unsupervised 5-feature Isolation Forest on real Linux faults; motivates parked detector improvements (or rule-based/process-level matcher in T3) without delaying the core verifier contribution (Objective 3).

- **Option B — Limited VM rerun of failed parts (repeat `18 h` soak, frozen-model episodes, or rerunning rejected episodes)**:
  - **Cost**: `2–4` days elapsed (`24–48 h` VM time for soak + episodes + analysis), plus a new decision record.
  - **Schedule**: Leaves **14–16 days** for Objective 2 before `2027-01-01`.
  - **Effect on dissertation**: Note that the post-hoc diagnostic already showed a frozen learning-period model gets `0` extra detections and `28.58/h` noise opens, so a VM rerun without detector/fault-rate changes is unlikely to pass `0012`.

- **Option C — Detector change (retrain exclusion for unconfirmed incidents, RAM-trend/process-level feature for `memory_leak`, context-switch feature for `config_error`) + rerun**:
  - **Cost**: `5–8` days (`2–3` days design, tests, `T2` audit, decision record + `2–3` days VM run).
  - **Schedule**: Leaves **10–13 days** for Objective 2 before `2027-01-01` (high risk of slipping Objective 3 past `1 Jan`, especially over Christmas week).
  - **Effect on dissertation**: **Invalidates earlier V2 numbers for the changed part** (requires re-running affected soak and episodes), though it could raise detection rates if features/thresholds are redesigned.

- **Combination (e.g., Option A now + Option C later, or Option A + `T3` matcher compensating)**:
  - **Cost / Schedule**: Option A now preserves the `1 Jan 2027` Objective 3 deadline (`17–18 days` for Objective 2); any detector redesign can be scheduled only if time permits or documented as a known limitation / future work in the evaluation chapter.

## Decision
**Option A selected by developer (`2026-12-14`).** Accept the live V2 result as measured, document all findings, tag `V2-run-complete` (not `V2-done`), and carry the parked detector/testbed findings into Objective 2 and later phases. `18` days remain before `2027-01-01`.
