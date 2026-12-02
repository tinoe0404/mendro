# Decision 0012 (Draft): V2 Acceptance Criteria (Objective 1)

> **Status: DRAFT — proposed, developer to confirm before the soak starts.**

## Context
Phase V2 validates the collector and anomaly detector (frozen T1/T2 settings from Decisions 0008 and 0009) against live Linux telemetry and the five V1 testbed faults in `mendro-vm`. Per `docs/V2_LIVE_DESIGN.md` §4, thresholds, percentiles, persistence, windows, and features are **not** tuned inside V2; any miss is recorded honestly as a finding.

## Proposed Criteria (all values: proposed, developer to confirm)

| Criterion | Proposed Requirement (`proposed, developer to confirm`) |
|---|---|
| **Linux metrics** | `make verify-metrics` within proposed tolerances (`cpu_pct` within `5` points of `mpstat`/`top`; `ram_pct` within `1` point of `free`; `disk_pct` within `1` point of `df` on `/sandbox`; `net_kbps` reported, not gated), and own-process exclusion demonstrated on Linux. |
| **Stability** | Agent runs through the whole soak and episodes with `0` unhandled exceptions, `collect_failures` `0` or explained, and **no retrain starvation after the first successful retrain**. |
| **Soak false alarms** | At most `2` `READY` events in the `18 h` (`24 h` preferred) soak after the learning period (`>= 6 h`, `>= 1000` clean samples). Both the observed `READY` rate and the noise-open rate are reported. |
| **Detection** | Each of the five faults produces `READY_FOR_PLANNING` inside its half-open label window `[onset_ts, end_ts)` in **at least `4` of `5`** valid episodes, with the first deciding source (`MODEL` or `LIMIT`) and time to `READY` reported per episode. |
| **Clearing** | After each fault ends and `make reset` runs, the incident clears. Episodes where it does not are reported. |
| **Honesty** | Any fault below `4` of `5` is reported with its measured signature from V1. It is not hidden and not tuned away. |
| **Offline** | Collector and detector keep running with the VM network adapter switched off for at least `30` minutes (heartbeat lines keep arriving, samples keep growing). |

## Statistical Caution (Poisson)
- "At most `2` `READY` in `18 h`" (`proposed, developer to confirm`) is a **count**, not a rate.
- If the true false-`READY` rate equals the T2 synthetic rates (Decision 0009), the Poisson probability of observing `> 2` events in `18 h` is:
  - about `11%` at `0.063` per hour (synthetic mean), and
  - about `22%` at `0.089` per hour (synthetic worst seed).
- Therefore, exceeding `2` events in `18 h` is weak evidence of a bad detector. If it happens, report the observed rate with the exact number of hours and decide using `docs/V2_LIVE_DESIGN.md` §4. **Do not extend the soak until it passes.**

## Valid-Episode Rule (`proposed, developer to confirm`)
- An episode counts as **valid** only if:
  1. The baseline was clean: no incident was already open, and no `READY` occurred in the `10` minutes (`600 s`) before `onset_ts`.
  2. The detector was in `model` mode at `onset_ts` (not `cold_start`).
- Rejected episodes are rerun until `5` valid episodes exist per fault, up to a limit of `8` attempts per fault (`proposed, developer to confirm`). If `5` valid episodes cannot be obtained within `8` attempts, report the actual count.

## Episode Safety Abort (`proposed, developer to confirm`)
- The episode driver (`testbed/episodes.py`) must use the same safety abort as the V1 signature check: if sandbox disk usage rises above `85%` or system RAM rises above `60%`, abort that episode immediately, undo the fault, and run `make reset`.
