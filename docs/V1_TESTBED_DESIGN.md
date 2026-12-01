# Mendro V1 Testbed Design (shop app, faults, reset, signature check)

Commit as `docs/V1_TESTBED_DESIGN.md`. It covers phase V1 only: the test application, the load generator, the five faults, the sandbox, `make reset` and `make signature-check`. `VM_TRACK_DESIGN.md` stays the source for the V0 to V2 overview, the label-file contract and the V2 protocol. `ENGINEERING.md` stays the source for principles. If this file and `VM_TRACK_DESIGN.md` disagree about *how V1 is carried out*, this file wins. If they disagree about *what a fault must do*, `VM_TRACK_DESIGN.md` wins. Record any change in `docs/decisions/`.

---

## 1. Where we are

| Item | State |
|---|---|
| V0 | Done. VM `mendro-vm` (Ubuntu 24.04.5 arm64, QEMU, 4 CPUs, 12 GB RAM, 40 GB disk, NAT, no shared folders) |
| Snapshots | `clean-os` (restore proven) and `repo-ready` (repo cloned at `T2-done`, `make check` passes: 741 passed, 98 percent coverage) |
| VM access | SSH from the Mac Terminal: `ssh mendro@192.168.64.2`. GitHub deploy key with write access works (`Hi tinoe0404/mendro!`) |
| Installed in VM | git, make, Python 3.12.3, build-essential, PostgreSQL 16.15 (service active), stress-ng 0.17.06 |
| Known quirks | Hostname is `mendrovn`. `make check` takes about 6 minutes in the VM |
| Still open | Supervisor (Mr Nzou) has not confirmed the five target faults. Hostname rename is optional |

## 2. Working model (the decision for V1)

**No coding agent is installed in the VM.**

| Where | Who | Does what |
|---|---|---|
| Mac | Coding agent | Writes all V1 code, scripts, unit files, docs and tests. Runs only pure unit tests in pytest temporary folders. Commits and pushes branch `phase-V1-testbed` |
| GitHub | | Carries the work between Mac and VM |
| VM | You (the developer) | `git pull`, runs the real and destructive steps by pasting exact commands, copies the output back into `PROGRESS.md` or the chat |

Why this model:

- The VM holds no agent credentials. It has only the repo deploy key.
- Destructive work is confined to a machine that can be restored in seconds (`repo-ready`).
- Nothing the agent writes runs on the Mac except tests that use fakes and temporary folders.

Costs of this model, accepted on purpose:

- The Mac agent cannot see VM output. Numbers in `PROGRESS.md` that come from the VM are pasted in by you, and the agent must label them "from VM run, pasted by developer".
- The first pull of each phase may need a round of fixes for Linux-only problems. That is expected and is the purpose of running in the VM.

## 3. Rules

**Mac agent (Track A rules still apply):**

1. Work only inside the repository. No `sudo`, no system installs, no real services, no mounting.
2. Never run a fault script, `make reset`, `make sandbox` or `make signature-check` on the Mac. Those targets must refuse to start unless the sandbox root exists and is a mount point. On the Mac it does not, so they fail with a clear message.
3. Every command that deletes, fills, truncates or edits files checks that the resolved target is under the sandbox root. Paths come from one settings object, never literals in scripts.
4. The testbed never imports `mendro`. The only coupling is the label-file JSON schema (`docs/fault_label_schema.md`), checked by a contract test on each side.
5. New Python dependencies go in `testbed/requirements.txt`, pinned, one-line reason each. The developer approves the exact install command before it is run anywhere.
6. Never invent numbers. VM measurements come from real runs only.

**You in the VM:**

1. Snapshot before every phase run. Restore if anything goes wrong.
2. Run only the commands printed in the phase prompt's "VM steps" block.
3. Keep the network adapter on while pulling and installing. Switch it off only for the offline checks in V2.
4. Copy results out (to the Mac or into git) before any snapshot restore, because a restore rewinds the guest.

## 4. What V1 builds

### 4.1 Layout in the repo

```
testbed/
  requirements.txt            # pinned, testbed-only
  settings.py                 # one settings object: sandbox root, paths, rates
  shopapp/                    # FastAPI shop app + PostgreSQL layer
  load/                       # seeded load generator
  faults/                     # one module per fault + label writer
  systemd/                    # unit file text: shopapp, shopload, mendro-agent
  sudoers/                    # sudoers text for the developer to install
  scripts/                    # sandbox, reset, signature-check, helpers
  tests/                      # unit tests (fakes) and VM-marked integration tests
docs/
  V1_TESTBED_DESIGN.md        # this file
  fault_label_schema.md
  decisions/0010-v1-working-model.md
```

### 4.2 Environment in the VM

| Item | Value |
|---|---|
| Sandbox | 2 GB ext4 image file at `/home/mendro/sandbox.img`, loop-mounted at `/sandbox`, owned by `mendro`, in `/etc/fstab` with `nofail` |
| App directories | `/sandbox/app/tmp`, `/sandbox/app/logs`, `/sandbox/app/config` (match `policy.yaml`) |
| Config file | `/sandbox/app/config/settings.yaml`, previous version `settings.yaml.bak` plus `settings.yaml.bak.sha256` |
| Ballast | A fixed file in `/sandbox/ballast/` that brings the sandbox to about 50 percent used |
| PostgreSQL | Ubuntu service `postgresql.service`, data in its default location (not on the sandbox) |
| App service | `shopapp.service`, user `mendro`, `MemoryMax` set |
| Load service | `shopload.service` |
| Agent service | `mendro-agent.service` (unit text written in V1, started in V2) |
| Agent database | `/var/lib/mendro/mendro.db` (outside the sandbox) |
| Labels | `/var/lib/mendro-testbed/labels/` (outside the sandbox, never deleted by reset) |
| Collector `disk_path` | `/sandbox` |

### 4.3 The shop app

FastAPI and PostgreSQL 16. Tables `products`, `sales`, `sale_items`. Endpoints: product create, read, update, delete; create and list sales; `GET /health`; `GET /export` (writes a CSV to `/sandbox/app/tmp`); `GET /report/{key}` (cached); a local-only admin endpoint to switch faults on and off. It reads `/sandbox/app/config/settings.yaml` and reloads it every few seconds without a restart.

The defects are in the code on purpose and are inert until used: an export that never removes its files, an unbounded cache, a retry loop when the database is down, and config-driven background workers.

### 4.4 The load generator

Seeded, steady, realistic mix of reads, writes and occasional exports, with a slow cycle in the request rate and short bursts. Runs as `shopload.service` inside the VM. The same generator drives learning, soak and episodes. Target: CPU in a plausible band (about 15 to 40 percent), so that a CPU change from a fault is visible. Rate is configurable.

### 4.5 The five faults (proposed, confirmed by `make signature-check`)

| Fault | How it is made real | Fix it must allow later | Accelerated mode | Minimum signature |
|---|---|---|---|---|
| `disk_temp_files` | Load generator calls `/export` at a set rate. Files are never removed | `clear_temp` | about 1.5 disk points per minute (below the 2 per minute growth limit) | growth at least 0.5 points per minute for 5 minutes, and disk reaches 90 percent |
| `disk_logs` | Admin switch turns on verbose logging into `/sandbox/app/logs` | `rotate_logs` | about 0.5 points per minute | growth at least 0.2 points per minute for 5 minutes |
| `memory_leak` | Load generator calls `/report/{key}` with unique keys. Unbounded cache | `restart_application` | about +20 RAM points in 15 minutes | system RAM up at least 10 points (revised from 15 for 1.5 GB fill ceiling), leak capped by `MemoryMax` |
| `service_down` | `systemctl stop postgresql.service`. App retries in a loop with a short delay and a log line per failure | `restart_service` | n/a | CPU level changes by at least 10 points for at least 60 s (either direction) |
| `config_error` | Copy `settings.yaml` to `.bak` with its SHA-256, then edit one value so background workers spin | `rollback_config` | n/a | CPU up at least 10 points OR context switches down at least 5x versus pre-onset mean |

These are proposals. A fault that fails its minimum signature is fixed in V1, never excused in V2. Faults must also leave the evidence a later matcher needs (folder growth, process memory slope, service state).

### 4.6 Label file (contract with the V2 comparison tool)

JSON in `/var/lib/mendro-testbed/labels/<run_id>.json`: `schema_version` (1), `run_id`, `fault_type`, `mode`, `onset_ts`, `end_ts` (null while running), `params`. Timestamps are POSIX seconds from the guest clock. The window is half-open, `[onset_ts, end_ts)`. Neither side imports the other. Full description in `docs/fault_label_schema.md`.

### 4.7 Make targets added in V1

| Target | Does | Runs where |
|---|---|---|
| `make sandbox` | Prints the exact commands to create and mount the sandbox. Does not run them | VM |
| `make reset` | Stops faults and load, empties `tmp` and `logs`, restores `settings.yaml`, restarts PostgreSQL and the app, restarts load, then checks disk, RAM and CPU are back in the baseline band. Refuses if any path is outside the sandbox | VM only |
| `make fault-temp`, `fault-logs`, `fault-memory`, `fault-db`, `fault-config` | Starts one fault (accelerated) and writes its label | VM only |
| `make signature-check` | Runs each fault in accelerated mode, prints mean and maximum deltas against the 10 minutes before onset, fails if the minimum is not met | VM only |
| `make testbed-test` | Unit tests with fakes | Mac and VM |

## 5. Prompt plan

Each prompt is a code block pasted to the Mac agent. Each has: goal, files, tests first, the standing STANDARDS block from `VM_TRACK_DESIGN.md` section 2, RULES, DONE WHEN with real command output, and "Stop when done". After each phase, the **VM steps** are run by you and the output pasted back.

| # | Mac agent builds | VM steps (you run) | Done when |
|---|---|---|---|
| V1-1 Plan and gate | Commits both design docs under `docs/`, writes the V1 plan in `PROGRESS.md`, drafts `docs/decisions/0010-v1-working-model.md`, lists installs for approval. No code | `git pull`. Check `python3 --version`, `systemctl is-active postgresql`, `df -h /`. Optionally rename hostname | Plan approved, decision recorded |
| V1-2 Skeleton and app core | `testbed/` package, settings object, database layer behind an interface (fake for tests), CRUD, `/health`, config reload, tests | `git pull`, create testbed venv, install `testbed/requirements.txt` after you approve the command, `make testbed-test` | Unit tests pass on Mac and VM |
| V1-3 The defects | Leaking export, unbounded cache, verbose logging switch, database-down retry loop, config-driven workers, tests | `git pull`, `make testbed-test` | Tests pass on Mac and VM |
| V1-4 Load generator and services | Seeded load, unit file text for three services, sudoers text, tests | `git pull`, review and install unit files and the sudoers file (section 6), start the app and load, check `/health` | App answers, load runs, CPU in band |
| V1-5 Sandbox and reset | `make sandbox` (prints commands), ballast script, `make reset` with baseline check, path-refusal tests | Run the printed sandbox commands once, `make reset` twice | `make reset` returns the machine to baseline; path-refusal tests pass |
| V1-6 Fault scripts and labels | Five fault scripts, label writer, `docs/fault_label_schema.md`, contract tests, `make fault-*` | `make fault-temp`, then `make reset`, repeat for each fault | Each fault starts, writes a label, shows its effect, and `make reset` clears it |
| V1-7 Signature check | `make signature-check` and its report format | `make signature-check`, paste the full output | All five faults meet minimums, numbers recorded in `PROGRESS.md` |
| V1-8 Close-out | Standards audit, manual fix commands per fault, `PROGRESS.md` update | Hand-run each fix command once, take snapshot `testbed-ready` | Acceptance in section 7 passes |

Rules for the sequence:

- Snapshot before each VM step (`repo-ready` first, then each phase tag if useful).
- One phase at a time. Wait for sign-off before the next.
- Branch `phase-V1-testbed`. Merge to `main` with `--no-ff` only after sign-off and a passing `make check` on the VM, then tag `V1-done`.

## 6. VM runbook (exact commands you run)

**Every session**

```
ssh mendro@192.168.64.2
```

```
cd ~/mendro
```

```
git fetch --all
```

```
git checkout phase-V1-testbed
```

```
git pull
```

**Create the sandbox (once, in V1-5; the agent prints the final version)**

```
fallocate -l 2G /home/mendro/sandbox.img
```

```
mkfs.ext4 -q /home/mendro/sandbox.img
```

```
sudo mkdir -p /sandbox
```

```
echo '/home/mendro/sandbox.img /sandbox ext4 loop,defaults,nofail 0 0' | sudo tee -a /etc/fstab
```

```
sudo mount /sandbox
```

```
sudo chown mendro:mendro /sandbox
```

```
mkdir -p /sandbox/app/tmp /sandbox/app/logs /sandbox/app/config /sandbox/ballast
```

Verify with `findmnt /sandbox` (must show an `ext4` loop mount) and `df -h /sandbox`.

**Sudoers (once, in V1-4)**

The agent shows the exact file text first. You review it, then install with `visudo`:

```
sudo visudo -f /etc/sudoers.d/mendro-testbed
```

It may allow user `mendro` only `systemctl start|stop|restart|is-active` for `shopapp.service`, `postgresql.service`, `shopload.service` and `mendro-agent.service`. Nothing else.

**Before every phase run**

1. Shut the VM down cleanly and take a snapshot in UTM.
2. After the run, copy results out (paste into chat or `PROGRESS.md`) before any restore.

**If something breaks**

Run `sudo poweroff`, restore `repo-ready` or the last phase snapshot in UTM, start the VM, and tell the agent exactly what failed.

## 7. V1 acceptance

- `make sandbox` prints correct commands and the sandbox is mounted (`findmnt /sandbox` shows ext4 loop).
- `make reset` restores a clean state after every fault, and its baseline check passes.
- Each fault script starts, writes a valid label, produces its effect and stops. `make fault-temp` fills the sandbox above 90 percent and `make reset` clears it.
- `make signature-check` passes for all five faults, with measured numbers in `PROGRESS.md` labelled as VM output.
- The manual fix for each fault was run once by hand and works (this shows each fault is reversible by the five planned actions).
- Testbed tests pass on Mac and VM. `make check` still passes for the `mendro` code on the VM.
- Path-refusal tests prove destructive code refuses to run outside the sandbox.
- Snapshot `testbed-ready` exists. Standards audit is in `PROGRESS.md`. You sign off, then merge and tag `V1-done`.

## 8. Risks

| Risk | Handling |
|---|---|
| Mac agent writes Linux-only code it cannot test | Keep VM-touching code thin behind interfaces with fakes. Expect a fix round after each first pull |
| Output copied by hand is wrong or incomplete | Ask the agent to print results in a fixed, pasteable format. Never accept a number the agent did not see |
| Fault script runs on the Mac by mistake | Targets refuse unless `/sandbox` is a mount point. Path-refusal tests |
| Weak signature (`memory_leak`, `service_down`) | Fix in V1 first. If still weak, it is a detector finding for the developer, not something to tune away |
| VM state drifts from the repo | Snapshot before each phase, commit small, pull often |
| Time | Seven weeks remain before Objective 3 must start on 11 January 2027. If V1 slips, cut polish, never the signature check |
| Supervisor has not confirmed the five faults | If the list changes, V1-3 and V1-6 change. Ask Mr Nzou now |

## 9. Open items before V1-1

- [ ] Message Mr Nzou to confirm the five target faults.
- [ ] Decide whether to rename the hostname to `mendro-vm` (do it before V1, then take a fresh snapshot, otherwise a restore brings `mendrovn` back).
- [ ] Copy `VM_TRACK_DESIGN.md` and this file into `docs/` in the repo.
- [x] Decision numbering: `VM_TRACK_DESIGN.md` uses 0010 for both the V1 plan and the V2 criteria. Use **0010 for the V1 working model**, **0011 for the shop app core**, and **0012 for the V2 criteria**, and fix the V2 reference.
- [ ] Choose the Mac coding agent and confirm it follows `AGENTS.md`.
