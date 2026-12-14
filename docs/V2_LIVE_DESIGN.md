# Mendro V2 Live Design (live collection, runner, live check, soak, episodes)

Commit as `docs/V2_LIVE_DESIGN.md`. It covers phase V2 only: verifying the collector on Linux, the runner, the read path and live-check tool, the learning period, the soak and the fault episodes. `VM_TRACK_DESIGN.md` stays the source for the V0 to V2 overview, the label-file contract and the findings from T2. `V1_TESTBED_DESIGN.md` stays the source for the testbed. `ENGINEERING.md` stays the source for principles. If this file and `VM_TRACK_DESIGN.md` disagree about *how V2 is carried out*, this file wins. If they disagree about *what a fault must do or what V2 must prove*, `VM_TRACK_DESIGN.md` wins, unless a decision record says otherwise. Record any change in `docs/decisions/`.

---

## 0. Where we are

| Item | State |
|---|---|
| T0, T1, T2 | Done and tagged (`T0-done`, `T1-done`, `T2-done`). Detector approved on synthetic data only |
| Track F dashboard | Done, tagged `frontend-v1`, not wired to a backend |
| V0 | Done. VM `mendro-vm`, snapshots `clean-os` and `repo-ready` |
| V1 | Done. Testbed built, `make signature-check` passed, snapshot `testbed-ready`, tagged `V1-done` (confirm in `PROGRESS.md`) |
| V2 | This file. Objective 1 is done when V2 passes |
| Still open | None for the five target faults (supervisor confirmation is done). |

Items marked **[from V1]** below must be filled from the real V1 `PROGRESS.md` before V2-1 is approved. Nothing in this file may quote a V1 number that was not measured.

### 0.1 What V1 hands to V2

- A VM with `/sandbox` mounted (2 GB loop file), the shop app, the load generator, and three unit files (`shopapp`, `shopload`, `mendro-agent`).
- `make reset` (clean baseline with a baseline-band check), `make fault-*` (accelerated, label written) and `make signature-check`.
- Label files in `/var/lib/mendro-testbed/labels/`, schema in `docs/fault_label_schema.md`.
- Measured signatures per fault (source: `docs/decisions/0017-v1-signature-results.md`): baseline CPU band (`20.0%`–`32.0%`), RAM band (`1.0%`–`60.0%`), disk baseline (`40.0%`–`60.0%`), and the delta each fault produced in V1-7.
- Manual fix commands for each fault, hand-tested once.

### 0.2 What V2 is allowed to assume from T2

Decision records 0008 and 0009 hold the approved detector settings: percentiles 99.0 and 99.9, persistence 3 of 5, `clear_samples` 5, exclusion margin 1800 s, minimum 1000 clean samples, 24 h rolling window, hourly retraining. Synthetic results: `disk_*` detected 5 of 5, `memory_leak` 1 of 5, `service_down` invisible, false READY 0.063 per hour mean and 0.089 per hour worst seed. `config_error` was 5 of 5 on synthetic data, but the real VM signature is +3.3 points in `cpu_pct` (`docs/decisions/0017-v1-signature-results.md`), so a miss is expected and is reported as a finding, not tuned away. These are the numbers V2 tests against real data. They are not targets to be matched by tuning.

## 1. Working model

The V1 working model carries over unchanged (decision 0010). **No coding agent is installed in the VM.**

| Where | Who | Does what |
|---|---|---|
| Mac | Coding agent | Writes all V2 code, units, scripts, docs and tests. Runs only unit tests with fakes and temporary folders. Commits and pushes branch `phase-V2-live` |
| GitHub | | Carries work between Mac and VM |
| VM | You | `git pull`, runs the real steps by pasting exact commands, copies results out |

Consequences specific to V2:

- The runner, live-check and metric-verification code are tested on the Mac with fakes, and for the first time against real Linux readings when you run them in the VM. Expect one fix round after the first pull.
- The 2-day run is **unattended**. Because no coding agent lives in the VM, the old risk R3 (coding-agent network noise in `net_kbps`) mostly disappears. The remaining noise source is your own SSH session, so rule 4 in section 3 applies.
- Analysis happens on the Mac. You `scp` the database and labels out of the VM, and the Mac agent analyses the copies. It never reads the live VM.

## 2. What V2 builds

### 2.1 Layout

```
backend/src/mendro/
  run.py                      # the runner (composition root sibling of main.py)
  livecheck.py                # CLI: compose storage + detector replay + labels
  tools/verify_metrics.py     # Linux reading vs standard tools (VM only)
  detector/replay.py          # pure: replay levels, score episodes and soak (no I/O)
  collector/labels.py         # Pydantic loader for the label-file schema (mendro side)
  storage/                    # + one read-only method (section 2.4)
testbed/
  episodes.py                 # unattended episode driver (never imports mendro)
  systemd/mendro-agent.service  # written in V1, finalised here
docs/
  V2_LIVE_DESIGN.md           # this file
  heartbeat_format.md         # contract: runner heartbeat line
  objective1-manual-test.md   # written in the V2 close-out
  decisions/0012-v2-criteria.md
```

The loader for label files lives on the mendro side. The testbed writes labels and never imports mendro. A contract test on each side reads the same example file (already the V1 pattern).

### 2.2 Linux metric verification (`make verify-metrics`, VM only)

Run the real collector in the VM and print each reading next to the standard tool for the same moment:

| Reading | Compared with | Proposed tolerance |
|---|---|---|
| `cpu_pct` | `mpstat` (and `top` as a second view) | within 5 points (instantaneous against a sampled window) |
| `ram_pct` | `free` | within 1 point |
| `disk_pct` | `df` on `/sandbox` | within 1 point |
| `net_kbps` | `/proc/net/dev` or `ip -s link` | reported, not gated (loopback excluded, expect about zero) |

Standard tools are called with argument lists only, read-only, no shell strings. The tool takes several paired readings under three conditions: idle, under the load generator, and with `stress-ng` running for CPU.

**Own-process check on Linux:** the agent starts a busy child process. System CPU rises, stored `cpu_pct` must not. This replaces the macOS-only evidence from T1.

Fix the collector only if a reading is wrong. Write the paired numbers into `PROGRESS.md` labelled "from VM run, pasted by developer".

### 2.3 The runner (`python -m mendro.run`)

Nothing starts the pipeline today, because `build_pipeline` deliberately starts nothing.

- **Flags:** `--db-path`, `--disk-path`, `--interval-s`, `--policy`, `--log-level`. Defaults come from `CollectorSettings` and `DetectorSettings`. No literals repeated.
- **Start order:** build the pipeline with `build_pipeline` on an `ExitStack`, start `DetectorService` first (its first check runs synchronously, so a restarted agent leaves cold start at once if the database already holds enough data), then `CollectorService`.
- **Stop order:** reverse, on SIGINT or SIGTERM, clean exit code.
- **Heartbeat:** one key=value line every 60 s, format fixed in `docs/heartbeat_format.md`:

| Field | Meaning |
|---|---|
| `ts` | POSIX seconds |
| `samples` | samples stored since start |
| `mode` | `cold_start` or `model` |
| `incident` | `none`, `open` or `confirmed` |
| `collect_failures` | collector failures since start |
| `retrain_ok`, `retrain_insufficient`, `retrain_starved` | counts since start |
| `last_trained` | POSIX seconds of the last successful retrain, or `none` |

- **Service:** `mendro-agent.service`, unprivileged user `mendro`, restart on failure, database at `/var/lib/mendro/mendro.db` (outside the sandbox).
- **Not in V2:** no HTTP server, no dashboard, no alerts, no planner. Those are later phases.
- **Architecture:** `run.py` may import everything `main.py` imports and nothing else new. `make arch` must keep passing.

The heartbeat format is a contract because the episode driver reads one field from it (section 2.5). A contract test on each side reads the same example line.

### 2.4 Read path and live-check logic

**Storage.** One read-only method on `SqliteSampleRepository` returns, for a time range, each sample with its stored score and level, as a small frozen type. Storage must not import the detector. The V6 API needs this method anyway.

**Pure logic in `detector/replay.py` (no I/O):**

1. Rebuild incident events by replaying stored levels through `IncidentTracker.from_settings`. This is a deterministic function of level and timestamp, so no events table is needed (decision V-D7).
2. Recompute which side decided each detection by applying `FixedLimits` to the stored sample values, so MODEL against LIMIT is known per episode.
3. Score each label and the soak. Reuse the metric functions in `report.py` where they fit.

**Episode result**, per label, over the half-open window `[onset_ts, end_ts)`:

| Field | Meaning |
|---|---|
| first `OPENED` and `READY_FOR_PLANNING` | inside the window, with time from onset |
| deciding source | MODEL or LIMIT |
| dirty baseline | an incident was already open, or any READY occurred, in the 10 minutes before onset. The episode is **rejected and rerun** |
| cleared | the incident cleared after the fault ended, with the time taken |
| mode at onset | cold start or model. An episode in cold start is rejected |

**Soak result:** hours covered, opens per hour, READY per hour, first retrain time, retrains starved, gaps in the data.

**CLI:** `python -m mendro.livecheck --db ... --labels ...` prints the tables and writes a CSV. The composition lives in `mendro/livecheck.py`, outside `detector/`, because the detector cannot import storage.

### 2.5 The episode driver (`testbed/episodes.py`)

Automates the unattended episode phase so that 25 episodes do not need you awake.

- **Order:** 5 blocks, each block runs the five faults once in an order shuffled with a fixed seed. This spreads faults across the whole period instead of grouping them.
- **Per episode:** wait for a clean baseline, start the fault in accelerated mode (label written), run until READY plus 10 minutes or the per-fault cap, stop the fault, `make reset`, cool down 15 minutes.
- **Clean baseline rule:** the driver reads the latest heartbeat line (`incident=none`, `mode=model`) and requires the baseline band check from `make reset` to pass. It waits up to a limit, then skips the episode and records `skipped_dirty`. This is the only coupling to the runner, through the heartbeat contract. The driver never imports mendro.
- **READY detection in the driver:** none. The driver only reads the heartbeat `incident` field. Scoring is done afterwards by live-check. If the driver stops early on "READY plus 10 minutes", it uses `incident=confirmed` from the heartbeat, and live-check remains the authority.
- **Per-fault caps (proposed, set from V1 numbers [from V1]):** `disk_temp_files` 40 min, `disk_logs` 45 min, `memory_leak` 30 min, `service_down` 15 min, `config_error` 15 min.
- **Resumable:** writes a manifest (`/var/lib/mendro-testbed/episodes/manifest.json`) after each episode. A restart skips completed episodes. Skipped and rejected episodes are rerun at the end with `--only fault:n`.
- **Safety:** same path-refusal rules as V1. It refuses to run unless `/sandbox` is a mount point.

### 2.6 Make targets added in V2

| Target | Does | Runs where |
|---|---|---|
| `make verify-metrics` | Section 2.2 | VM only |
| `make agent-run` | Runs `mendro.run` in the foreground with VM paths (for short checks) | VM |
| `make livecheck` | Runs live-check on the VM database and labels, writes the CSV | Mac and VM |
| `make episodes` | Runs the episode driver (all five blocks) | VM only |
| `make v2-test` | Unit tests for the new code, with fakes | Mac and VM |

## 3. Rules

**Mac agent:** the Track A rules and the V1 rules apply. In addition:

1. `run.py` and `livecheck.py` are tested with fakes and temporary folders. A short read-only live smoke of the runner on the Mac, with `--db-path` in a temporary folder, is allowed. It must not touch `/sandbox`.
2. Tuning is forbidden. No threshold, percentile, persistence, window or feature changes inside V2 (section 4).
3. Numbers in `PROGRESS.md` from the VM are pasted by you and labelled "from VM run, pasted by developer". The agent never states a VM number it did not see.
4. Analysis runs on copies in `evaluation/v2_run/` (database and labels, git-ignored). Never on the live VM.

**You in the VM:**

1. Snapshot before every VM step. Copy results out before any restore.
2. **During the soak and episodes: no SSH session, no installs, no pulls.** Your SSH traffic shows up in `net_kbps` and a pull starts disk and CPU activity. Start the run, disconnect, come back at the end.
3. Keep the network adapter on while pulling and installing. Switch it off only for the offline check (section 5, step 6).
4. Time sync stays on. A snapshot restore rewinds the clock, so never restore mid-run unless you accept discarding the run.

## 4. Tuning policy

The developer decides. Thresholds and persistence are **not** changed to make V2 pass. If the soak false-READY rate or the detection rates miss the criteria, the agent reports the real numbers and stops. The options then are:

1. Accept and document the result.
2. Change percentiles or persistence, as a recorded decision, then rerun the affected tests.
3. Change the features (for example a RAM trend feature for `memory_leak`) as a separate small phase with its own design, audit and decision record.

A change of type 2 or 3 invalidates earlier V2 numbers for that part, and the affected soak or episodes are rerun.

**Pre-decided expectation for `memory_leak`.** It scored 1 of 5 on synthetic data. If it is again below 4 of 5 on real data with a signature that passed V1 (RAM up at least 10 points; V1-7 revised, measured +10.75 in `docs/decisions/0017-v1-signature-results.md`), that is a **feature-design finding** and goes to you. It is not hidden and not tuned away inside V2. The same holds for `service_down`.

## 5. The protocol (one continuous run)

| Step | What | Duration |
|---|---|---|
| 1 | Snapshot. `git pull` the V2 branch. `make verify-metrics`, fix collector only if needed. Install the updated `mendro-agent.service`. `make reset`. Start `shopload.service` and `mendro-agent.service`. Disconnect SSH | short |
| 2 | **Learning period.** Cold start ends after about 1000 clean samples (the real time depends on the sampling interval in `CollectorSettings`). The first model is rough. Check from the heartbeat that `mode=model` and a first retrain has happened | at least 6 h |
| 3 | **Soak.** No fault. Nobody connects | at least 18 h after the learning period, 24 h preferred |
| 4 | **Episodes.** `make episodes`: 5 blocks of 5 faults, accelerated mode, shuffled within each block, clean-baseline rule, 15 min cooldown | about 20 h, depends on the caps |
| 5 | Stop the agent. Run `make livecheck`. `scp` the database, labels, manifest and heartbeat log to the Mac | short |
| 6 | **Offline check.** Switch the VM network adapter off in UTM. The agent and detector keep running for at least 30 minutes (heartbeat lines keep arriving, samples keep growing). Switch back on | about 40 min |

Rough total about 46 hours (6 + 18 + 20 + under 1), plus setup and analysis. Plan the calendar around it. Steps 2 to 4 are one uninterrupted run. If the run breaks, record why, and decide whether to restart the soak or use the shortened plan in section 8 (R1).

## 6. V2 acceptance (Objective 1)

Proposed criteria. You confirm or change them **before the soak starts** and write them in `docs/decisions/0012-v2-criteria.md`. (**0010 is the V1 working model, 0011 is the shop app core, and 0012 is the V2 criteria**).

| Criterion | Proposed |
|---|---|
| Linux metrics | `make verify-metrics` within the section 2.2 tolerances, and own-process exclusion demonstrated on Linux |
| Stability | The agent runs through the whole soak and episodes with zero unhandled exceptions, `collect_failures` zero or explained, and **no retrain starvation after the first successful retrain** |
| Soak false alarms | At most 2 READY events in the 18 h after the learning period. The observed READY rate and the noise-open rate are both reported |
| Detection | Each of the five faults produces READY inside its label window in **at least 4 of 5** valid episodes, with the first source (MODEL or LIMIT) and time to READY per episode |
| Clearing | After each fault ends and `make reset` runs, the incident clears. Episodes where it does not are reported |
| Honesty | A fault below 4 of 5 is reported with its measured signature from V1. It is not hidden and not tuned away |
| Offline | The collector and detector keep running with the adapter off for at least 30 minutes |

**A statistical caution to write into the decision record.** "At most 2 READY in 18 h" is a count, not a rate. If the real false-READY rate equals the synthetic one, the chance of exceeding 2 events in 18 h is about 11 percent at 0.063 per hour and about 22 percent at 0.089 per hour (Poisson). So a miss here is weak evidence of a bad detector. If it happens, report the observed rate with the number of hours, and decide using section 4. Do not extend the soak until it passes.

**Valid episodes.** An episode counts only if the baseline was clean (no incident open, no READY in the 10 minutes before onset) and the detector was in model mode. Rejected episodes are rerun until 5 valid ones exist per fault, up to a limit of 8 attempts per fault. If 5 valid ones cannot be obtained, report the count.

## 7. Prompt plan

Each prompt is a code block pasted to the Mac agent. Each has goal, files, tests first, the standing STANDARDS block from `VM_TRACK_DESIGN.md` section 2, RULES, DONE WHEN with real command output, and "Stop when done". The **VM steps** are run by you and the output is pasted back. Branch `phase-V2-live`.

| # | Mac agent builds | VM steps (you run) | Done when |
|---|---|---|---|
| V2-1 Plan and gate | Commits this file, writes the V2 plan in `PROGRESS.md`, drafts `0012-v2-criteria.md`, drafts `heartbeat_format.md`. No code | `git pull`, snapshot `testbed-ready` check, confirm the V1 numbers in section 0.1 | Plan approved, criteria drafted |
| V2-2 Linux metric verification | `tools/verify_metrics.py`, `make verify-metrics`, own-process demo, tests with fakes | `git pull`, `make verify-metrics`, paste the paired numbers | Tolerances met on Linux, numbers recorded |
| V2-3 The runner | `mendro/run.py`, heartbeat, finalised `mendro-agent.service`, contract test for the heartbeat line, tests | `git pull`, `make agent-run` for 10 minutes under load, then install the service and check `systemctl status` and the heartbeat log | Runner starts, stops cleanly, heartbeat matches the contract |
| V2-4 Read path and live-check logic | Repository read method, `detector/replay.py`, label loader, contract test with the V1 example label, tests | `git pull`, `make v2-test` | Tests pass on Mac and VM |
| V2-5 Live-check CLI and episode driver | `mendro/livecheck.py`, CSV writer, `testbed/episodes.py`, manifest, resume, tests | `git pull`, run `make livecheck` on a short manual episode (`make fault-temp`, then `make reset`), then a one-episode dry run of the driver | Short episode scored correctly, driver completes one episode and resumes after a kill |
| V2-6 Learning period and soak | Nothing new unless the dry runs found a fault. A written run sheet with exact commands and a timestamped checklist | Confirm `0012-v2-criteria.md`, snapshot, start the run (section 5, steps 1 to 3), disconnect | Soak finished, heartbeat log saved |
| V2-7 Episodes and analysis | Analysis scripts only if livecheck lacks something | `make episodes` (continues the same run), step 5, `scp` results to the Mac. The Mac agent analyses the copies | Per-episode table, detection rates, honest reading, no tuning |
| V2-8 Close-out | Standards audit (all ten, FIX NOW or LEAVE), `docs/objective1-manual-test.md`, criteria result, `PROGRESS.md` | Offline check (step 6), then the manual test from your checklist, snapshot `v2-done` | You sign off, merge `--no-ff`, tag `V2-done` |

Rules for the sequence:

- One phase at a time, wait for sign-off before the next.
- Snapshot before each VM step.
- Merge to `main` only after sign-off and a passing `make check` on `main`.

## 8. Decisions that need approval at the start

| # | Decision | Recommended |
|---|---|---|
| V2-D1 | The episode driver reads one field of the heartbeat line (contract, tested on both sides) and never imports mendro | Yes |
| V2-D2 | Episodes run in blocks of five with a seeded shuffle inside each block | Yes |
| V2-D3 | Valid-episode rule and the 8-attempt cap (section 6) | Yes |
| V2-D4 | Criteria in section 6, with the Poisson caution written into 0012 | Yes, you confirm before the soak |
| V2-D5 | No tuning inside V2. Weak results are findings (section 4) | Yes |
| V2-D6 | Offline check after the episodes, adapter switched off from UTM | Yes |
| V2-D7 | Decision numbering: 0010 V1 working model, 0011 shop app core, 0012 V2 criteria | Yes |
| V2-D8 | `verify_metrics` and `livecheck` live inside `mendro` (they need the real collector and storage). The testbed stays free of mendro imports | Yes |

## 9. Risks

| Risk | Handling |
|---|---|
| **R1: time.** Objective 3 must start by 11 January 2027. V2 plus its 2-day run should finish by about 7 December if started this week | If V2 slips, shorten to 6 h learning, 12 h soak and 3 episodes per fault, and say so in the results. Cut polish, never the verifier or the evaluation |
| **R2: weak signatures on `memory_leak` or `service_down`** | Section 4. Finding for the developer, not a tuning job |
| **R3: network noise** | Nobody on SSH during the run. Report `net_kbps` honestly (near zero, loopback excluded) |
| **R4: the VM is not a shop till** | State in the report that results describe a Linux VM running a test app built to fail |
| **R5: snapshot and clock** | Copy results out first. Use `make reset` between episodes, never a restore |
| **R6: contamination** | A retrain between OPEN and READY can learn a little of the early fault. The 1800 s margin only protects the lead-in before READY. V2 measures the effect and reports it |
| **R7: a mid-run failure** | A power or UTM crash loses the clock continuity. The manifest and heartbeat log show where it stopped. Decide restart or resume per section 5 |
| **R8: dirty baselines from your own actions** | Rule 2 in section 3. The valid-episode rule rejects contaminated episodes |
| **R9: the 4-of-5 criterion on 5 episodes is coarse** | One miss is allowed, two is a finding. Report counts, not percentages |
| **R10: supervisor has not confirmed the five faults** | Ask Mr Nzou now. If the list changes, rerun the changed fault's episodes |

## 10. Carried forward

- **T3 and V3 (Objective 2):** the planner trigger consumes `READY_FOR_PLANNING`. The matcher needs per-fault evidence (folder growth, process memory slope, service state). The V2 database and labels become test material for the matcher.
- **T4:** a real `llm_running` provider and a combiner with `DetectorFlags`. Decision D13 means LLM-run samples do not drive the tracker.
- **V4 and V5:** the real `EvidenceSource` and the executor reuse the sandbox, the five faults, `make reset` and the manual fix commands tested in V1.
- **V6 and decision 0007:** the API reuses the read method from section 2.4, needs a cold-start state in the dashboard, and the settings page limits map to the fixed limits, not to the model percentiles.
- **V7:** automate the episode loop with snapshot restore and result export, at least 10 episodes per fault and configuration. The V2 episode driver is the starting point.

## 11. Open items before V2-1

- [ ] Fill section 0.1 from the real V1 `PROGRESS.md` (baseline bands, signature numbers, per-fault caps).
- [ ] Confirm `V1-done` is merged and tagged, and the `testbed-ready` snapshot exists.
- [x] Supervisor confirmation of the five target faults is done.
- [x] Decision numbering: 0010 is V1 working model, 0011 is shop app core, 0012 is V2 criteria.
- [ ] Block out about 2 days with no SSH, installs or pulls on the VM for the run.
