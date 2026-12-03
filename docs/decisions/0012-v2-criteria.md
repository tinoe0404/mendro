# Decision 0012: V2 Acceptance Criteria (Objective 1)

> **Status: confirmed by developer, 2026-12-03.**
>
> **Frozen:** These criteria are frozen and cannot change after the soak starts without a new decision record and a rerun.

## Context
Phase V2 validates the collector and anomaly detector (frozen T1/T2 settings from Decisions 0008 and 0009) against live Linux telemetry and the five V1 testbed faults in `mendro-vm`. Per `docs/V2_LIVE_DESIGN.md` §4, thresholds, percentiles, persistence, windows, and features are **not** tuned inside V2; any miss is recorded honestly as a finding.

## Confirmed Criteria

| Criterion | Confirmed Requirement |
|---|---|
| **Linux metrics** | Already met (V2-2): `make verify-metrics` within tolerances (`cpu_pct` within `5` points of `mpstat`, `ram_pct` within `1` point of `free`, `disk_pct` within `1` point of `df` on `/sandbox`, `net_kbps` reported), and own-process exclusion demonstrated on Linux. |
| **Stability** | Agent runs through the whole soak and episodes with `0` unhandled exceptions, `collect_failures` `0` or explained, and **no retrain starvation after the first successful retrain**. |
| **Soak false alarms** | At most `2` `READY` events in the `18 h` (`24 h` preferred) soak after the learning period (`>= 6 h`, `>= 1000` clean samples). Both the observed `READY` rate and the noise-open rate are reported. |
| **Detection** | Each of the five faults produces `READY_FOR_PLANNING` inside its half-open label window `[onset_ts, end_ts)` in **at least `4` of `5`** valid episodes, with the first deciding source (`MODEL` or `LIMIT`) and time to `READY` reported per episode. |
| **Clearing** | After each fault ends and `make reset` runs, the incident clears. Episodes where it does not are reported. |
| **Honesty** | Any fault below `4` of `5` is reported with its measured signature from V1 (`docs/decisions/0017-v1-signature-results.md`). It is not hidden and not tuned away. |
| **Offline** | Collector and detector keep running with the VM network adapter switched off for at least `30` minutes (heartbeat lines keep arriving, samples keep growing). |

## Statistical Caution (Poisson)
- "At most `2` `READY` in `18 h`" is a **count**, not a rate.
- If the true false-`READY` rate equals the T2 synthetic rates (Decision 0009), the Poisson probability of observing `> 2` events in `18 h` is:
  - about `11%` at `0.063` per hour (synthetic mean), and
  - about `22%` at `0.089` per hour (synthetic worst seed).
- Therefore, exceeding `2` events in `18 h` is weak evidence of a bad detector. If it happens, report the observed rate with the exact number of hours and decide using `docs/V2_LIVE_DESIGN.md` §4. **Do not extend the soak until it passes.**

## Valid-Episode Rule
- An episode counts as **valid** only if:
  1. The baseline was clean: no incident was already open, and no `READY` occurred in the `10` minutes (`600 s`) before `onset_ts`.
  2. The detector was in `model` mode at `onset_ts` (not `cold_start`).
- Rejected episodes are rerun until `5` valid episodes exist per fault, up to a limit of `8` attempts per fault. If `5` valid episodes cannot be obtained within `8` attempts, report the actual count.

## Episode Safety Abort
- The episode driver (`testbed/episodes.py`) must use the same safety abort as the V1 signature check: if sandbox disk usage rises above `85%` or system RAM rises above `60%`, abort that episode immediately, undo the fault, and run `make reset`.
- **Source of abort thresholds**: Phase V1-7 signature check (`PROGRESS.md` line `1176`, `testbed/signature/runner.py` lines `18`–`19`: `SAFETY_DISK_PCT = 85.0`, `SAFETY_RAM_PCT = 60.0`).
- **Scoring of aborted episodes**:
  - An episode aborted **after** the first `READY_FOR_PLANNING` inside its window `[onset_ts, end_ts)` counts as **valid** and **detected**.
  - An episode aborted **before** `READY_FOR_PLANNING` counts as **valid** and **missed** (it is not rejected and not rerun).
  - An abort caused by a dirty or cold-start baseline is **not** an abort; it is a **rejected** episode.
- The abort is recorded in the label file's `params` (as a numeric `int` or `float`, per `docs/fault_label_schema.md`) so `livecheck` can tell an abort from a normal stop.

## Known weak faults
- **Decision 0016 (`docs/decisions/0016-fault-knobs.md`)**: revised the `config_error` minimum signature from `30` to `15` points (`CPU up at least 15 points (single-core ceiling under the GIL; measured +5 with the current tick)`).
- **Decision 0017 (`docs/decisions/0017-v1-signature-results.md`)**:
  - `memory_leak`: final minimum `System RAM up >= 10 points vs pre-onset mean`; measured `RAM +10.75 points, max 14.8%` (`Pre 110 s, run 530 s`). This passed narrowly (`+10.75` against `10.0`) with `CacheFiller` capped at `1.5 GB` (`MAX_FILL_KB = 1_500_000`), and whether the detector sees it depends on `ram_pct` being one of the five collector features.
  - `config_error`: final minimum `CPU up >= 10 points OR cs down >= 5x vs pre-onset mean`; measured `cs ratio 23.7x down; CPU delta +3.3 points (cpu_pct alone >= 10 points: NO)` (`Pre 110 s, run 40 s`). Context switches (`cs`) is **not** one of the five detector features.
  - `service_down` (quoted verbatim from Decision 0017):
    `| service_down | **PASS** | Max |cpu_delta| 23.4 points for 90 s | |CPU delta| >= 10 points for >= 60 s (either direction) | Pre 110 s, run 90 s |`
- **Detection pass rule**: A fault recorded in `0017` as not visible in the detector's five features may miss the 4-of-5 criterion. This is reported as a finding and does not fail Objective 1. This carve-out was decided before the soak and applies only to faults already named in `0017` as not visible: `config_error` (`docs/decisions/0017-v1-signature-results.md` line `27`: `"1. **config_error is not visible in cpu_pct alone**:"` and line `28`: `"Busy CPU rose only +3.3 points (cpu_pct >= 10 points: NO). The fault was detected only via context switches (cs down 23.7x), which the Mendro detector does not currently use as a feature."`; `0017` names only `config_error`). Every other fault must still meet `4` of `5`.
