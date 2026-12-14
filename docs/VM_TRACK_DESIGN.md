# Mendro VM Track Design (V0, V1, V2)

Commit as `docs/VM_TRACK_DESIGN.md`. It covers everything between "T2 is done" and "Objective 1 is done": the virtual machine (V0), the test application and fault scripts (V1), and live collection and detection (V2). `ENGINEERING.md` and `VM_FREE_TRACK.md` stay the source for principles and phase order, `COLLECTOR_DESIGN.md` and `DETECTOR_DESIGN.md` for the code already built. `V1_TESTBED_DESIGN.md` is the source for how V1 is carried out (working model, VM runbook, prompt plan). If the two files disagree about how V1 is carried out, that file wins. If they disagree about what a fault must do, this file wins. If a decision here changes, edit this file first, then the code, and record the reason in `docs/decisions/`.

---

## 0. Where the project stands (read this first in a new chat)

### 0.1 What is built and tagged

| Piece | Tag | State |
|---|---|---|
| T0 foundation: frozen models, enums, `Clock`, interfaces in `models/interfaces.py`, `policy.yaml` loader, `FakeEvidence` | `T0-done` | Done |
| Track F dashboard (Next.js, local and remote views, mock data) | `frontend-v1` | Done, not wired to a backend |
| T1 collector: psutil reader, own-process exclusion, rates, SQLite storage, OpenTelemetry adapter, `CollectorService`, smoke CLI | `T1-done` | Done |
| T2 detector: Isolation Forest, thresholds, incident tracker, retraining, `DetectorService`, `FanOutExporter`, `DetectionStep`, `build_pipeline`, detection report | `T2-done` | Done on synthetic data. The `main` merge commit is `4ba70c7`. |

At the T2 merge: 741 tests passing, 98 percent coverage, 13 `import-linter` contracts kept, `mypy --strict` clean on `models/`, `verifier/`, `collector/`, `storage/` and `detector/`.

### 0.2 What the T2 gate approved (synthetic data, Mac, not final)

- Percentiles 99.0 and 99.9, persistence 3 of 5, `clear_samples` 5, training exclusion margin 1800 s, minimum 1000 clean samples, 24 h rolling window, hourly retraining. Recorded in `docs/decisions/0008-detector-design.md` (D1 to D18) and `0009-detector-thresholds.md`.
- Gate result: `disk_temp_files`, `disk_logs` and `config_error` were detected in 5 of 5 seeds. False READY events in the retrain-aware replay: 0.063 per hour mean and 0.089 per hour worst seed (limit 0.1). Noise opens: about 12.7 per hour (report only).
- Findings that shape this track: `memory_leak` was detected in only 1 of 5 seeds (RAM moves one feature among five). `service_down` was invisible. `config_error` is credited to the fixed limit in 4 of 5 seeds by tie-break, but the saturation table shows the model also sees it (41.7 percent of fault samples above the lower threshold against 1.2 percent in the control). The `disk_*` faults are caught by the model long before the fixed limit would fire (median 955 s to READY against 3505 s for the limit alone).
- Flag semantics (D18): `during_incident` means "a confirmed incident is in progress" (set from `READY_FOR_PLANNING` until `CLEARED`), not "an incident is open". Without this the retrainer starved after about a day.

### 0.3 Other facts a new chat needs

- The code is the source of truth. My earlier prompts used guessed names. Real names: `score_to_level` (the only score-to-level mapping), `score_sample`, `score_samples`, `Scorer` protocol, `ModelBundle`, `fit_bundle`, `StepGuard` in `mendro/support`.
- Decision numbers: 0006 collector, 0008 detector design, 0009 detector thresholds. **0007 is reserved** for the API reconciliation (frontend types versus the backend, settings store, demo mode, local PIN login, relay scope, cold-start state). It is not needed until V6. **0010 is the V1 working model** (no coding agent in the VM), **0011 is the shop app core**, and **0012 is the V2 criteria**. The next free number after that is 0013.
- Three catch-all `except Exception` sites exist by design (`StepGuard`, the OpenTelemetry adapter boundary, and `FanOutExporter` if it kept its own). No bare `except` anywhere.
- Open items outside this track: the supervisor (Mr Nzou) has not yet confirmed the five target faults; the cloud relay and WhatsApp accounts are not started.
- Windows and macOS targets are out of scope. The prototype is Linux only.

### 0.4 How we work (conventions the new chat must keep)

- **Working model (decision 0010):** no coding agent is installed in the VM. The agent runs on the Mac, writes all code, scripts, unit files and docs, and runs only pure unit tests there. The developer pulls the branch in the VM, runs the real and destructive steps, and pastes the output back. Any number from a VM run goes into `PROGRESS.md` labelled "from VM run, pasted by developer". The agent never invents VM numbers.
- I write a design file, then send prompts **one at a time**. After each prompt the developer pastes the agent's summary back, and I review it against the prompt's checks before sending the next one.
- Each prompt is a code block the developer pastes to the coding agent. It always has: goal, files, tests first, a **STANDARDS** block, **RULES**, **DONE WHEN** with real command output, and "Stop when done". Prompts that need approval gates say so.
- The developer decides gates: thresholds, mutation list, success criteria, installs, and anything outside the repo. The agent never chooses them.
- Never invent numbers. Every figure in `PROGRESS.md` comes from output that was actually run. Never weaken a test.
- On the Mac, plain `make` can stop on the Xcode licence prompt. Use `DEVELOPER_DIR=/Library/Developer/CommandLineTools make ...` there. **Inside the Ubuntu VM plain `make` works.**
- Do not put `#` comments after shell commands in messages (zsh passes them to git as arguments). One command per block.
- Branch per phase (`phase-V1-testbed`, `phase-V2-live`), merge with `--no-ff` only after the developer signs off and `make check` passes on `main`, then tag (`V1-done`, `V2-done`).

---

## 1. Purpose and scope of this track

Objective 1 is "collect and detect". The Mac work proved the code on fakes and synthetic data. This track proves it on a real machine with real faults.

**It does:** build the virtual machine, build a real shop application with real defects, make five faults that leave a measurable mark on the machine, run the agent on it, and measure whether the detector flags the faults and stays quiet when nothing is wrong.

**It does not:** build the planner, verifier, executor, dashboard API or alerts. The agent here only collects, detects and logs. No fix is applied by Mendro in this track.

**Objective 1 is done when V2 passes** (section 7.8), and not before. The manual testing the developer plans happens after that.

## 2. Engineering standards (every prompt in this track)

The ten standards are the project's own: DRY, KISS and YAGNI, SOLID, separation of concerns, clean architecture, low coupling and high cohesion, security by design, design patterns only where they remove real duplication, unit and integration testing, and refactoring in small behaviour-preserving steps. Every prompt repeats the standing block below, and each phase closes with an audit against all ten (the format used for T1 and T2: findings classified FIX NOW or LEAVE, only FIX NOW changed).

```
STANDARDS (apply while writing, report any deviation)
- No duplicated logic: reuse existing helpers (fakes, fixtures, builders, constants, validators)
  before writing new ones.
- Smallest design that satisfies this prompt. No unused options, layers or settings.
- One class, one job. Pure logic separate from I/O. Depend on protocols, not concrete adapters.
- Dependencies point inward, `make arch` passes, no new forbidden imports.
- Read-only toward the machine unless the prompt says otherwise, no network, no shell strings
  (argument lists only), no pickle, no bare except, inputs validated at the boundary.
- A design pattern only if it removes real duplication or coupling.
- Tests check behaviour, share fixtures and builders, and are never weakened.
```

**Extra rules for the testbed (destructive code):**
- Every command that deletes, fills, truncates or edits files runs only inside the sandbox mount, and refuses to run if the target path is not under it (paths come from one settings object, not literals). The targets `make sandbox`, `make reset`, `make signature-check` and `make fault-*` also refuse to start unless `/sandbox` exists and is a mount point, so on the Mac they fail with a clear message. The Mac agent never runs them.
- Fault scripts never touch `/etc`, `/usr`, `/var/lib/postgresql` or any path in the policy's protected list, except `systemctl stop` of the units named below.
- The testbed code does not import `mendro`. The only coupling is the label-file JSON schema (section 6.6), checked by a contract test on each side.
- `sudo` is never used by the agent. The only privileged commands are the ones in the sudoers file the developer installs (section 5.3).

## 3. What the T2 findings demand of V1 and V2

| Finding | Requirement |
|---|---|
| A metrics-only detector sees only what changes the metrics | Every fault must have a **measurable signature**, checked by `make signature-check` before any detection test (section 6.7). A fault that fails the check is fixed in V1, never excused in V2. |
| `memory_leak` was weak on synthetic data | The real leak must raise system RAM by at least 15 points within the fault window, and the detector result is reported honestly. If it is still below 4 of 5 episodes, that is a **feature-design finding** (for example a RAM trend feature) and goes to the developer. It is not tuned away inside V2. |
| `service_down` was invisible on synthetic data | The shop app's behaviour when its database is down must change CPU measurably (a retry loop that burns CPU and writes logs), verified by the signature check. |
| Network loopback is excluded from `net_kbps` | The load generator runs inside the VM, so its traffic is loopback and invisible. `net_kbps` will be about zero except for SSH sessions (section 10, risk R3). Report it, do not hide it. |
| False READY must stay near 0.1 per hour | The soak run measures the real rate (section 7.5). The earlier plan said "expect zero READY in a soak run". That is wrong statistically: at 0.063 per hour a 12 h run has about a 47 percent chance of zero events. The criterion is a rate, not zero. |
| Retrain starvation was the worst bug found | The heartbeat log (section 7.3) reports retrains succeeded and starved, and the soak fails if any retrain starves after the first success. |

## 4. V0: the virtual machine (done)

V0 is complete. The original setup steps are in `ENGINEERING.md` section 8. Current state:

| Item | State |
|---|---|
| VM | `mendro-vm` in UTM, QEMU backend, Ubuntu Server 24.04.5 arm64, 4 CPUs, 12 GB RAM, 40 GB disk, NAT, no shared folders |
| Snapshots | `clean-os` (restore proven by deleting a directory and restoring) and `repo-ready` (repository at `T2-done`, `make check` passes: 741 passed, 98 percent coverage) |
| Access | SSH from the Mac: `ssh mendro@192.168.64.2`. A GitHub deploy key with write access was created inside the VM |
| Installed | git, make, Python 3.12.3, build-essential, PostgreSQL 16.15 (service active), stress-ng 0.17.06. Node is not needed |
| Coding agent | **Not installed in the VM** (decision 0010). The VM holds only the repository deploy key |
| Known quirks | Hostname is `mendrovn` (an optional rename to `mendro-vm` should be done before V1, followed by a fresh snapshot). `make check` takes about 6 minutes in the VM |
| Time source | `timedatectl` sync stays on, because sample timestamps and label files rely on it |

Rules for the VM:

- Snapshot before every phase run. Work moves Mac, then GitHub, then VM. The VM only pulls.
- Copy results out of the VM before any snapshot restore, because a restore rewinds the guest.
- The VM network adapter stays on while pulling and installing. It is switched off only for the offline checks in V2 and for the demo.
- The developer runs only the commands in each phase's VM steps. The only privileged commands are the sandbox mount and the sudoers file in section 5.3.

## 5. Environment layout

### 5.1 Users, paths and services

| Item | Value |
|---|---|
| Agent and testbed user | `mendro` (unprivileged) |
| Sandbox | A 2 GB ext4 image file at `/home/mendro/sandbox.img`, loop-mounted at `/sandbox`, owned by `mendro`, in `/etc/fstab` with `nofail` so it survives a reboot |
| App directories (match `policy.yaml`) | `/sandbox/app/tmp`, `/sandbox/app/logs`, `/sandbox/app/config` |
| Config file | `/sandbox/app/config/settings.yaml`, with `settings.yaml.bak` and `settings.yaml.bak.sha256` as the previous version (the policy protects `*.bak`) |
| PostgreSQL | Ubuntu's PostgreSQL 16 service `postgresql.service`, data in its default location. It is **not** on the sandbox, so a full sandbox never kills the database, and the "delete the database files" demo targets `/var/lib/postgresql`, which the policy protects. `/sandbox/db` stays an unused protected placeholder. |
| App service | `shopapp.service` (systemd, runs as `mendro`, `MemoryMax` set so a leak cannot take the VM down) |
| Agent database | `/var/lib/mendro/mendro.db`, **outside** the sandbox, so Mendro's own writes never move the monitored disk reading |
| Label files | `/var/lib/mendro-testbed/labels/` (outside the sandbox, never deleted by `make reset`) |
| Collector `disk_path` | `/sandbox` in the VM, so the disk faults move the figure the collector reads |

### 5.2 Why the sandbox is the monitored disk
`disk_pct` is read from one filesystem. Pointing it at the 2 GB sandbox means the two disk faults can be fast, repeatable and safe, and the real system disk is never at risk.

### 5.3 Privileges
There is no coding agent in the VM, so the agent has no privileges there. One sudoers file, written as text by the Mac agent, reviewed and installed by the developer with `sudo visudo -f /etc/sudoers.d/mendro-testbed`, allows user `mendro` only: `systemctl start|stop|restart|is-active` for `shopapp.service`, `postgresql.service`, `shopload.service` and `mendro-agent.service`. Mounting the sandbox is done once by the developer with the commands `make sandbox` prints. Nothing else needs root.

### 5.4 Time
The guest clock stays synchronised. Snapshot restores rewind the guest and can jump the clock. The detector's gap rule resets counters on any gap above 30 s, so this is safe, but **results and labels must be copied out of the VM before a snapshot restore**. This track uses `make reset` between episodes, and uses snapshot restore only to recover from a mistake.

## 6. V1: the test application and the five faults

### 6.1 The shop application (`testbed/shopapp/`)
FastAPI and PostgreSQL 16. Tables: `products`, `sales`, `sale_items`. Endpoints: product create, read, update, delete; create and list sales; `GET /health`; `GET /export` (writes a CSV to `/sandbox/app/tmp`); `GET /report/{key}` (cached); a local-only admin endpoint to switch faults on and off. It reads `/sandbox/app/config/settings.yaml` and reloads it every few seconds without a restart, so an edit (and a rollback) takes effect at once. Dependencies live in `testbed/requirements.txt`, are pinned, and are installed in the VM only after the developer approves the exact command.

The defects are in the code on purpose (the lecturer's suggestion in the proposal, section 3.2): an export that never removes its files, a cache with no bound, and a retry loop. They are inert until the load generator or a fault script uses them.

### 6.2 The load generator (`testbed/load/`)
A seeded, steady, realistic mix of reads, writes and occasional exports, with a slow cycle in the request rate and short bursts, running as `shopload.service` inside the VM. The same generator drives the learning period, the soak run and the episodes, so the baseline the detector learns is the baseline it is tested against. The rate is configurable. It must keep CPU in a plausible band (about 15 to 40 percent) so that a CPU change from a fault is visible.

### 6.3 The five faults (proposed numbers, confirmed by `make signature-check`)

| Fault | How it is made real | Fix it must allow later (V5) | Realistic mode | Accelerated mode | Minimum signature |
|---|---|---|---|---|---|
| `disk_temp_files` | The load generator calls `/export` at a set rate. The defect: files are never removed. | `clear_temp` | about 0.6 disk points per minute | about 1.5 points per minute (kept below the 2 per minute growth limit so the model is tested, not the limit) | disk growth at least 0.5 points per minute for 5 minutes, and disk reaches 90 percent |
| `disk_logs` | Admin switch turns on a verbose logging mode that writes to `/sandbox/app/logs`. | `rotate_logs` | about 0.12 points per minute | about 0.5 points per minute | disk growth at least 0.2 points per minute for 5 minutes |
| `memory_leak` | The load generator calls `/report/{key}` with unique keys. The defect: an unbounded cache. | `restart_application` | about 0.25 RAM points per minute | about +20 points in 15 minutes | system RAM up at least 10 points (revised from 15 for 1.5 GB fill ceiling), and the leak is capped by `MemoryMax` |
| `service_down` | `systemctl stop postgresql.service`. The app's database-down behaviour is a retry loop with a short fixed delay and a log line per failure. | `restart_service` | n/a | n/a | the CPU level changes by at least 10 points for at least 60 s (either direction, measured against the pre-fault baseline) |
| `config_error` | The script copies `settings.yaml` to `.bak` with its SHA-256, then edits one value (for example a background interval set to 0 with several workers) so that background workers spin. | `rollback_config` | n/a | n/a | CPU up at least 10 points OR context switches down at least 5x versus pre-onset mean |

These are **proposals**. The supervisor's confirmation of the five faults is still open, and the numbers can change after `make signature-check`. Accelerated rates for the disk faults stay below the 2 points per minute growth limit on purpose, so a detection is credited to the model when the model finds it.

### 6.4 Sandbox scripts
`make sandbox` prints the exact commands to create and mount the 2 GB file (the developer runs them once). A ballast file brings the sandbox to a baseline of about 50 percent so `disk_pct` is not near zero. `make reset` is one command that restores a clean state without touching the agent's database or the labels: stop faults and the load generator, empty `/sandbox/app/tmp` and `/sandbox/app/logs`, restore `settings.yaml` from its known-good copy, restart `postgresql.service` and `shopapp.service`, restart the load generator, and verify that disk, RAM and CPU are back in the baseline band before returning. It refuses to run if any path is outside the sandbox or if `/sandbox` is not a mount point.

### 6.5 Fault scripts (`testbed/faults/`)
`python -m testbed.faults <fault> start --mode realistic|accelerated [--max-duration SECONDS]` and `... stop`. Each start writes a label file (6.6) immediately, and `stop` or the end of `--max-duration` completes it. Starting a fault while another is active, or without a clean baseline, is refused. Every script is reversible by `make reset`. They never run as root and never write outside the sandbox.

### 6.6 The label file (the contract with the comparison tool)
JSON in `/var/lib/mendro-testbed/labels/<run_id>.json`:

| Field | Meaning |
|---|---|
| `schema_version` | integer, starts at 1 |
| `run_id` | unique string |
| `fault_type` | one of the five `FaultType` values |
| `mode` | `realistic` or `accelerated` |
| `onset_ts`, `end_ts` | POSIX seconds from the guest clock. The window is half-open, `[onset_ts, end_ts)`, like `FaultLabel` in the detector. `end_ts` is null while the fault is still running. |
| `params` | the rate and any numeric settings used |

The schema is described in `docs/fault_label_schema.md`. The testbed validates what it writes, and the mendro side loads it with a Pydantic model. A contract test on each side reads the same example file. **Neither side imports the other.**

### 6.7 Signature check (`make signature-check`)
Before any detection test, run each fault in accelerated mode against a plain collector smoke (no detector) and print the measured effect against the "minimum signature" column: mean and maximum deltas of CPU, RAM, disk and disk growth against the 10 minutes before onset. The command fails with a clear message if a fault does not meet its minimum. The result goes into `PROGRESS.md` as measured numbers. This is how V1 proves that V2 is a fair test.

### 6.8 V1 acceptance
- `make sandbox` prints correct commands and the sandbox is mounted (`findmnt /sandbox` shows an ext4 loop mount).
- `make reset` restores a clean state after every fault, and its baseline check passes.
- Each fault script starts, writes a valid label, produces its effect and stops. `make fault-temp` fills the sandbox above 90 percent and `make reset` clears it.
- `make signature-check` passes for all five faults, with measured numbers in `PROGRESS.md` labelled as VM output.
- The manual fix for each fault was run once by hand and works (this proves each fault is reversible by the five planned actions).
- Testbed tests pass on the Mac and in the VM. `make check` still passes for the `mendro` code in the VM.
- Path-refusal tests prove destructive code refuses to run outside the sandbox.
- Snapshot `testbed-ready` exists. The standards audit is in `PROGRESS.md`. The developer signs off, then merge with `--no-ff` and tag `V1-done`.

## 7. V2: live collection and detection

### 7.1 Linux metric verification (`make verify-metrics`)
Run the real collector in the VM and print each reading next to the standard tool for the same moment: CPU against `top` and `mpstat`, RAM against `free`, disk against `df` on `/sandbox`, network against `/proc/net/dev` or `ip -s link`. Proposed tolerances: CPU within 5 points (instantaneous against a 5 s sample), RAM within 1 point, disk within 1 point. Also repeat the own-process check on Linux: a busy child process of the agent inflates the system CPU but not the stored `cpu_pct`. This replaces the macOS-only evidence from T1. Write the numbers into `PROGRESS.md`, and fix the collector only if a reading is wrong.

### 7.2 What V2 adds that does not exist yet
1. **A minimal runner**, `python -m mendro.run`. Nothing starts the pipeline today, because `build_pipeline` deliberately starts nothing.
2. **A read path** to get scores and levels out of the database, and a **live-check tool** that compares fault labels with what the detector stored.

### 7.3 The runner (`mendro/run.py`)
- Flags: `--db-path`, `--disk-path`, `--interval-s`, `--policy`, `--log-level`. Defaults come from `CollectorSettings` and `DetectorSettings`, with no literals repeated.
- Builds the pipeline with `build_pipeline` on an `ExitStack`, starts `DetectorService` first (its first check runs synchronously, so a restarted agent leaves cold start at once if the database already has enough data) and then `CollectorService`. Stops in reverse order on SIGINT or SIGTERM, with a clean exit code.
- Logs incident events (already done by `DetectionStep`) and one **heartbeat line every 60 s**: samples stored, mode (cold start or model), incident open and confirmed, collector failures, detector retrains succeeded, insufficient data and starved, last trained time. The soak analysis reads these lines.
- Runs as `mendro-agent.service` (a unit file in `testbed/systemd/`), unprivileged, restart on failure.
- No HTTP server, no dashboard, no alerts. Those are V6.
- It is the composition root's sibling: `mendro/run.py` may import everything `main.py` imports, and nothing else new. `make arch` must keep passing.

### 7.4 The read path and the live-check tool
- **Storage:** one read-only method on `SqliteSampleRepository` returning, for a time range, each sample with its stored score and level (a small frozen type; storage must not import the detector). The API in V6 needs this anyway.
- **Pure logic (in `detector/`, no I/O):** rebuild the incident events by replaying the stored levels through `IncidentTracker.from_settings` (a deterministic function of level and timestamp, so no events table is needed), recompute which side decided each detection by applying `FixedLimits` to the stored sample values (so MODEL against LIMIT is known), and score each label. Reuse the existing metric functions in `report.py` where they fit, instead of writing new ones.
- **Fault episode result:** the first `OPENED` and `READY_FOR_PLANNING` inside `[onset_ts, end_ts)`, the time to each, the deciding source, whether an incident was already open or any READY occurred in the 10 minutes before onset (**a dirty baseline, the episode is rejected and rerun**), and whether the incident cleared after the fault ended.
- **Soak result:** hours covered, opens per hour, READY per hour, first retrain time, retrains starved, any gaps in the data.
- CLI: `python -m mendro.livecheck --db ... --labels ...` prints the tables and writes a CSV. The composition lives outside `detector/` (the detector cannot import storage). It only reads a database file and label files, so it can run on the Mac against copies taken out of the VM.

### 7.5 The protocol (one continuous run)

| Step | What | Duration |
|---|---|---|
| 1 | `make reset`, start the load generator, start `mendro-agent.service`. No SSH sessions or downloads during the run. | |
| 2 | **Learning period.** Cold start ends after about 1000 clean samples. The first model is rough. | at least 6 h, the longer the better |
| 3 | **Soak.** No fault. Nobody connects over SSH and nothing is downloaded during the soak (risk R3). | at least 18 h after the learning period, 24 h preferred |
| 4 | **Episodes.** For each of the five faults: confirm a clean baseline, start the fault (accelerated mode, label written), run it for a fixed duration or until READY plus 10 minutes, stop it, `make reset`, cool down 15 minutes. | 5 episodes per fault, in a shuffled order |
| 5 | Run the live-check tool, save the CSV, copy the labels and the database out of the VM (`scp`) to the Mac. | |

Total wall-clock time is about 2 days including the soak. Plan the schedule around it. The Mac agent analyses the results afterwards, once the developer has copied the database, labels and heartbeat log to the Mac.

### 7.6 Tuning policy
The developer decides. Thresholds and persistence are **not** changed to make V2 pass. If the soak false-READY rate or the detection rates miss the criteria, the agent reports the real numbers and stops. The options are then: accept and document, change the percentiles or persistence (a recorded decision), or change the features (for example a RAM trend feature) as a separate small phase with its own audit. Any change goes through the report in `mendro.detector` and the V2 tools again.

### 7.7 V2 acceptance (Objective 1)
Proposed criteria. The developer confirms or changes them before the soak starts, and writes them in `docs/decisions/0012-v2-criteria.md`:

| Criterion | Proposed |
|---|---|
| Linux metrics | `make verify-metrics` within the tolerances in 7.1, and the own-process exclusion demonstrated on Linux |
| Stability | The agent runs for the whole soak with zero unhandled exceptions, `collect_failures` zero or explained, and **no retrain starvation after the first successful retrain** |
| Soak false alarms | At most 2 READY events in the 18 h after the learning period (about 0.11 per hour), with the observed rate and the noise-open rate both reported |
| Detection | Each of the five faults produces READY inside its label window in **at least 4 of 5** episodes, with the first source (MODEL or LIMIT) and time to READY reported per episode |
| Honesty | Any fault below 4 of 5 is reported with its measured signature. It is not hidden, and it is not tuned away inside V2. |
| Offline | The collector and detector keep running with the VM network adapter off (checked for at least 30 minutes, then switched back on). |

### 7.8 Objective 1 manual test (by the developer, after V2 passes)
A short checklist, like `frontend-qa.md`: start from `testbed-ready`, run the agent, watch the heartbeat log, trigger each fault by hand with `make fault-*`, confirm the event lines (OPENED, READY, CLEARED), run `make reset`, repeat with the network adapter off, and check that nothing is left running. The agent writes it into `docs/objective1-manual-test.md` during the V2 close-out.

## 8. Prompt plan (sent one at a time, each with the standing block)

### V1 (Mac agent writes, developer runs the VM steps, branch `phase-V1-testbed`)

Every prompt goes to the Mac agent. Anything that touches the VM is listed as a VM step that the developer runs and pastes back. The eight prompts, their Mac and VM halves and their done-when criteria are defined once, in `V1_TESTBED_DESIGN.md` section 5, and are not repeated here so the two files cannot drift apart:

V1-1 Plan and gate, V1-2 Skeleton and app core, V1-3 The defects, V1-4 Load generator and services, V1-5 Sandbox and reset, V1-6 Fault scripts and labels, V1-7 Signature check, V1-8 Close-out.

### V2 (branch `phase-V2-live`)

Same working model as V1: the Mac agent writes the code, the developer runs the VM steps and copies the results out.

| # | Prompt | Output |
|---|---|---|
| V2-1 | Plan and gate | State check, plan, `0012-v2-criteria.md` draft for the developer to confirm, no code |
| V2-2 | Linux metric verification | `make verify-metrics`, own-process demo. The developer runs it in the VM and pastes the numbers back to be recorded |
| V2-3 | The runner | `mendro.run`, heartbeat, systemd unit, tests |
| V2-4 | Read path and live-check logic | repository read method, pure replay and scoring, tests |
| V2-5 | Live-check CLI and episode driver | CLI and CSV, `testbed/episodes.py` (shuffled order, clean-baseline rule, cooldown), tests |
| V2-6 | Learning period and soak | developer starts it in the VM, then copies the database, labels and heartbeat log to the Mac, and the agent analyses them there |
| V2-7 | Episodes and analysis | 5 episodes per fault, per-episode table, detection rates, honest reading, no tuning |
| V2-8 | Close-out | audit, manual-test checklist, criteria result, sign-off, merge and `V2-done` |

## 9. Decisions that need approval at the start of this track

| # | Decision | Recommended |
|---|---|---|
| V-D1 | Load generator runs inside the VM (works offline) and `net_kbps` is therefore near zero | Yes. Report it in the results. |
| V-D2 | PostgreSQL data stays in its default location, not on the sandbox | Yes |
| V-D3 | Agent database and labels live outside the sandbox | Yes |
| V-D4 | Accelerated disk-fault rates stay below the 2 points per minute growth limit | Yes |
| V-D5 | Minimum signatures in 6.3 and the signature check as a gate for V2 | Yes, numbers adjustable after measuring |
| V-D6 | Between episodes use `make reset`, not snapshot restore | Yes |
| V-D7 | Detection is reconstructed from stored levels (no events table) | Yes |
| V-D8 | Soak at least 18 h after at least 6 h of learning, at most 2 READY, rate reported | Yes, developer confirms before the soak |
| V-D9 | Detection criterion: at least 4 of 5 episodes per fault | Yes, developer confirms |
| V-D10 | A fault that fails its signature check is fixed in V1, and a weak detection result is a finding, not a tuning job | Yes |
| V-D11 | New dependencies are only the testbed's own (pinned) and VM packages (`postgresql`, `stress-ng`), each approved with its exact command | Yes |
| V-D12 | No coding agent in the VM. The Mac agent writes code, the developer runs VM steps and pastes results back (decision 0010) | Yes |

## 10. Risks and honest limits

- **R1: time.** Objective 3 must start on 1 January 2027 (updated from 11 January 2027 via Decision 0020; the earlier "about 7 weeks" and "by about 4 January" budget figures are superseded—18 days remain from 2026-12-14, and V3 moved after T7). Rough historical budget: V0 to V2 (including the 2-day run) by about 7 December. If V2 slips, shorten the soak to 12 h and use 3 episodes per fault. Cut polish, never the verifier or the evaluation.
- **R2: weak signatures.** If `memory_leak` or `service_down` stays weak with a strong signature, it is a detector design finding for the developer. The cheap options are a RAM trend feature or a longer persistence only for that signal, as a recorded decision.
- **R3: network noise.** SSH sessions and package downloads inside the VM are non-loopback and appear in `net_kbps`. Keep both off during the soak, and report the network feature honestly.
- **R4: the VM is not a shop till.** Results describe a Linux VM running a test app built to fail, not every SME computer. State this in the report.
- **R5: snapshot and clock.** A restore rewinds the guest. Copy results out first, and use `make reset` between episodes.
- **R6: contamination.** A retrain between OPEN and READY can learn a little of the early fault. The 1800 s margin only protects the lead-in before READY. V2 measures the effect.
- **R7: the supervisor has not confirmed the five faults.** If the list changes, V1-3 and V1-6 change.
- **R8: split working model.** The Mac agent cannot test Linux-only code or see VM output. Expect a fix round after the first pull of each phase, keep VM-touching code thin behind interfaces with fakes, and never accept a VM number the agent did not see pasted in.

## 11. Carried forward

- **V3 and Objective 2:** the matcher needs per-fault evidence (folder growth, process memory slope, service state), and V1 must keep those facts available to a real `EvidenceSource`.
- **T3:** the planner trigger consumes `READY_FOR_PLANNING`. Incident ids and records are built later (the tracker's `seq` is per run).
- **T4:** a real `llm_running` provider and a combiner with `DetectorFlags`. Decision D13 means LLM-run samples do not drive the tracker.
- **V4 and V5:** the real `EvidenceSource` and the executor reuse the sandbox, the five faults and `make reset`. The manual fix commands tested in V1 become the executor's `do`, `check` and `undo`.
- **V6 and Decision 0007:** the API needs score and level reads (the read method from 7.4), a cold-start state in the dashboard, and the settings page limits map to the fixed limits and not to the model percentiles.
- **V7:** automate the episode loop with snapshot restore and result export, at least 10 episodes per fault and configuration.
