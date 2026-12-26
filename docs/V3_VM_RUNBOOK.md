# V3 VM Runbook — Live Planning (UTM/QEMU VM)

Copy-paste checklist for running V3 alone. **One command per block.**

**Rules (read first):**
- Run commands in the VM unless **Where** says **Mac** or **UTM**.
- Never run `make fault-*`, `make reset`, `make sandbox`, or `make signature-check` on the Mac.
- Do **not** execute any FixPlan. V3 records plans only.
- If anything looks wrong, run `make fault-stop` then `make reset`.
- Paste outputs to chat labelled **`VM output, pasted by developer`**.
- Take UTM snapshots in the **UTM app** on the Mac with the VM powered off.
- Where a command is piped to `tee`, judge the result by the printed output, not the exit code (`tee` hides the inner exit code).

**H4 same-process rule:** `llm_running` is an in-process flag. The H4 probe starts its own collector in the same process and writes to a scratch DB (`--db-path`). Never point `--db-path` at `/var/lib/mendro/mendro.db`.

---

## One-Page Checklist (in order)

| Step | Where | What | Wait |
|---|---|---|---|
| **0.1–0.2** | Mac | Check branch and push `phase-V3-live-planning` to GitHub | — |
| **0.3–0.4** | Mac / UTM | Check Mac disk; power off VM, take snapshot `before-v3` | ~1 min |
| **0.5–0.17** | VM | SSH in, check disk/`cgroup2fs`/`sqlite3`/services/`/sandbox`/`.venv`, pull branch, `make check` | **~6 min** (`make check`) |
| **1.1–1.11** | VM / UTM | Review & install Ollama, check loopback `11434`, pull `7b`+`3b`+`nomic-embed-text`, power off & snapshot `ollama-ready` | **Several min** (model pulls) |
| **2.1–2.9** | VM | Boot/SSH, confirm services & `/sandbox`, prep `.local/` & `evaluation/v3/`, run `mendro.run` baseline, check DB | **10 min** (baseline) |
| **STOP 1** | Mac / Chat | **Paste Part 0 (`make check`), Part 1, and Part 2 outputs for review** | — |
| **3.1–3.8** | VM | Pre-checks, `make reset`, clean `h4_nofault.db`, run H4 no-fault probe, check `llm_running=1` rows | Cold + 3 warm runs |
| **4.0–4.4** | VM | `make reset`, `fault-temp`, check `df -h`, `planners.live` (`disk_temp_files`), `fault-stop && reset` | Up to 5m + ~60s |
| **4.5–4.8** | VM | `fault-logs`, check `df -h`, `planners.live` (`disk_logs`), `fault-stop && reset` | Up to 5m + ~60s |
| **4.9–4.12** | VM | `fault-memory` -> **`planners.live` (`memory_leak`) immediately** -> `free -m` -> `fault-stop && reset` | **~11 min** (warmup) |
| **4.13–4.16** | VM | `fault-db`, check `postgresql`, `planners.live` (`service_down`), `fault-stop && reset` | ~60s |
| **4.17–4.20** | VM | `fault-config`, check `/sandbox/app/config`, `planners.live` (`config_error`), `fault-stop && reset` | ~60s |
| **4.21** | VM | `planners.live` (`unknown`, no fault injected) | ~60s |
| **5.1–5.6** | VM | Confirm rule commit, clean probe DB, `latency_7b` (+ `latency_3b` only if 7B fails `<30s` rule), record decision | Cold + 3 warm runs (×2 if 3B) |
| **6.1–6.21** | VM | Collect Part 6 evidence bundle (`items 1–21`) | — |
| **7.1–7.5** | VM / UTM | `fault-stop`, `make reset`, stop `mendro-agent`, `sudo poweroff`, take snapshot `v3-done` | ~1 min |
| **STOP 2** | Mac / Chat | **Paste Part 6 bundle + filled V3 Report template for review** | — |

---

## Part 0 — Mac Push & VM Prerequisites

### Step 0.1: Confirm local branch and commit
**Where:** Mac (terminal)
**Why:** Confirm you are on `phase-V3-live-planning` before pushing.

```bash
git status -sb && git rev-parse --short HEAD
```

**Expected:** Shows `## phase-V3-live-planning` and a short commit hash (only `.DS_Store` untracked if any).
**If it fails:** Stop and paste the output.
**Next:** Step 0.2.

---

### Step 0.2: Push the V3 branch to GitHub
**Where:** Mac (terminal)
**Why:** The VM pulls from GitHub; unpushed commits will not be in the VM.
**Before you start:** Step 0.1 passed.

```bash
git push -u origin phase-V3-live-planning
```

**Expected:** Branch pushed to `origin/phase-V3-live-planning`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.3.

---

### Step 0.3: Check Mac disk space
**Where:** Mac (terminal)
**Why:** UTM snapshots need free disk space on the Mac.

```bash
df -h /
```

**Expected:** Several GB free.
**If it fails:** Stop and paste the output.
**Next:** Step 0.4.

---

### Step 0.4: Take a clean UTM snapshot
**Where:** Mac (UTM app)
**Why:** Safe rollback point before V3.

```text
In UTM: power off mendro-vm, then take a snapshot named "before-v3".
```

**Expected:** Snapshot `before-v3` exists.
**If it fails:** Stop and tell chat.
**Next:** Step 0.5.

---

### Step 0.5: Boot the VM and SSH in
**Where:** Mac (terminal)
**Why:** All VM steps run over SSH.
**Before you start:** Snapshot `before-v3` is saved and `mendro-vm` is booted.

```bash
ssh mendro@192.168.64.2
```

**Expected:** Shell prompt inside `mendro-vm` (adjust IP if yours differs).
**If it fails:** Stop and paste the output.
**Next:** Step 0.6.

---

### Step 0.6: Check VM disk space
**Where:** VM (SSH terminal)
**Why:** Ollama models and logs need space.

```bash
df -h /
```

**Expected:** At least ~15 GB free before pulling models.
**If it fails:** Stop and paste the output.
**Next:** Step 0.7.

---

### Step 0.7: Confirm cgroup v2 filesystem
**Where:** VM (SSH terminal)
**Why:** H1 process and cgroup evidence assumes cgroup v2.

```bash
stat -fc %T /sys/fs/cgroup
```

**Expected:** `cgroup2fs`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.8.

---

### Step 0.8: Confirm sqlite3 is installed
**Where:** VM (SSH terminal)
**Why:** Later steps query the local SQLite DB with `sqlite3`.

```bash
command -v sqlite3
```

**Expected:** A path such as `/usr/bin/sqlite3`.
**If it fails:** Run `sudo apt-get update && sudo apt-get install -y sqlite3`, then repeat this step.
**Next:** Step 0.9.

---

### Step 0.9: Stop mendro-agent service
**Where:** VM (SSH terminal)
**Why:** Avoid two collectors writing to the same DB.

```bash
sudo systemctl stop mendro-agent.service || true
```

**Expected:** No error; service stopped or not running.
**If it fails:** Stop and paste the output.
**Next:** Step 0.10.

---

### Step 0.10: Confirm baseline services are running
**Where:** VM (SSH terminal)
**Why:** Load generator, shop app, and PostgreSQL must be active.

```bash
sudo systemctl is-active shopload.service shopapp.service postgresql.service
```

**Expected:** Three `active` lines.
**If it fails:** Stop and paste the output.
**Next:** Step 0.11.

---

### Step 0.11: Confirm `/sandbox` is mounted
**Where:** VM (SSH terminal)
**Why:** `make reset`, fault scripts, and `mendro.run` require `/sandbox`.

```bash
findmnt /sandbox
```

**Expected:** `/sandbox` listed as a mounted filesystem.
**If it fails:** Stop and paste the output.
**Next:** Step 0.12.

---

### Step 0.12: Go to repo
**Where:** VM (SSH terminal)
**Why:** Remaining VM commands run from `~/mendro`.

```bash
cd ~/mendro
```

**Expected:** Prompt in `~/mendro`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.13.

---

### Step 0.13: Fetch latest branches
**Where:** VM (SSH terminal)
**Why:** Bring down `phase-V3-live-planning` from GitHub.
**Before you start:** Step 0.2 pushed the branch from the Mac.

```bash
git fetch --all
```

**Expected:** Fetch completes without error.
**If it fails:** Stop and paste the output.
**Next:** Step 0.14.

---

### Step 0.14: Checkout the V3 branch
**Where:** VM (SSH terminal)
**Why:** Switch to `phase-V3-live-planning`.

```bash
git checkout phase-V3-live-planning
```

**Expected:** `Switched to branch 'phase-V3-live-planning'` or already on it.
**If it fails:** Stop and paste the output.
**Next:** Step 0.15.

---

### Step 0.15: Pull latest V3 commits
**Where:** VM (SSH terminal)
**Why:** Get the latest runbook and harness code.

```bash
git pull --ff-only
```

**Expected:** `Already up to date.` or fast-forward update.
**If it fails:** Stop and paste the output.
**Next:** Step 0.16.

---

### Step 0.16: Confirm `.venv` exists
**Where:** VM (SSH terminal)
**Why:** `make check`, `make reset`, and `mendro` commands use `.venv/bin/python`.

```bash
[ -x .venv/bin/python ] && echo VENV_OK || echo VENV_MISSING
```

**Expected:** `VENV_OK`.
**If it fails:** If `VENV_MISSING`, run `make setup` (and install `testbed/requirements.txt` if needed), then repeat this step.
**Next:** Step 0.17.

---

### Step 0.17: Run checks in VM
**Where:** VM (SSH terminal)
**Why:** Confirm code and tests are healthy in the VM before live runs.
**Wait:** About 6 minutes.

```bash
make check
```

**Expected:** All lint, typecheck, arch contracts, and pytest tests pass.
**If it fails:** Stop and paste the output.
**Next:** Part 1, Step 1.1.

---

## Part 1 — Install Ollama in the VM (loopback only)

### Step 1.1: Download Ollama install script
**Where:** VM (SSH terminal)
**Why:** Save the script first so you can inspect it before running `sudo`.

```bash
curl -fsSL https://ollama.com/install.sh -o /tmp/ollama-install.sh
```

**Expected:** Script saved to `/tmp/ollama-install.sh`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.2.

---

### Step 1.2: Review the install script
**Where:** VM (SSH terminal)
**Why:** Confirm what will run with `sudo`.

```bash
less /tmp/ollama-install.sh
```

**Expected:** Script opens; press `q` to exit.
**If it fails:** Stop and paste the output.
**Next:** Step 1.3.

---

### Step 1.3: Install Ollama
**Where:** VM (SSH terminal)
**Why:** Install the local Ollama service (requires `sudo`).

```bash
sudo sh /tmp/ollama-install.sh
```

**Expected:** Ollama installs without error.
**If it fails:** Stop and paste the output.
**Next:** Step 1.4.

---

### Step 1.4: Confirm Ollama service is active
**Where:** VM (SSH terminal)
**Why:** The recorder and latency probe need Ollama running.

```bash
systemctl is-active ollama
```

**Expected:** `active`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.5.

---

### Step 1.5: Confirm Ollama version
**Where:** VM (SSH terminal)
**Why:** Record the installed Ollama version for the evidence bundle.

```bash
ollama --version
```

**Expected:** Prints `ollama version is <version>`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.6.

---

### Step 1.6: Confirm Ollama is loopback-only
**Where:** VM (SSH terminal)
**Why:** Ollama must listen on `127.0.0.1:11434` or `::1:11434` only, never `0.0.0.0`.

```bash
ss -ltnp | grep 11434 || true
```

**Expected:** Listener on `127.0.0.1:11434` or `::1:11434` only. Empty output or `0.0.0.0:11434` is a fail.
**If it fails:** Stop and paste the output.
**Next:** Step 1.7.

---

### Step 1.7: Pull primary model (`qwen2.5:7b`)
**Where:** VM (SSH terminal)
**Why:** Primary LLM candidate.
**Wait:** Several minutes (several GB download).

```bash
ollama pull qwen2.5:7b
```

**Expected:** Download completes.
**If it fails:** Stop and paste the output.
**Next:** Step 1.8.

---

### Step 1.8: Pull pre-chosen fallback model (`qwen2.5:3b`)
**Where:** VM (SSH terminal)
**Why:** Fallback model must be pulled before measuring `7B`.
**Wait:** A few minutes.

```bash
ollama pull qwen2.5:3b
```

**Expected:** Download completes.
**If it fails:** Stop and paste the output.
**Next:** Step 1.9.

---

### Step 1.9: Pull embedding model (`nomic-embed-text`)
**Where:** VM (SSH terminal)
**Why:** Required for RAG embeddings.

```bash
ollama pull nomic-embed-text
```

**Expected:** Download completes.
**If it fails:** Stop and paste the output.
**Next:** Step 1.10.

---

### Step 1.10: Confirm installed models
**Where:** VM (SSH terminal)
**Why:** Verify all three model tags are present.

```bash
ollama list
```

**Expected:** Shows `qwen2.5:7b`, `qwen2.5:3b`, and `nomic-embed-text`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.11.

---

### Step 1.11: Power off and take UTM snapshot `ollama-ready`
**Where:** VM (SSH terminal), then Mac (UTM app)
**Why:** Save clean state with all models pulled before running tests.

```bash
sudo poweroff
```

**Expected:** VM powers off. In UTM, take snapshot `ollama-ready`, then boot the VM.
**If it fails:** Stop and paste the output.
**Next:** Part 2, Step 2.1.

---

## Part 2 — Baseline run, no fault

### Step 2.1: Reconnect over SSH
**Where:** Mac (terminal)
**Why:** Reconnect after the `ollama-ready` snapshot reboot.
**Before you start:** `mendro-vm` is booted.

```bash
ssh mendro@192.168.64.2
```

**Expected:** Shell prompt inside `mendro-vm`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.2.

---

### Step 2.2: Confirm mendro-agent is stopped
**Where:** VM (SSH terminal)
**Why:** Avoid two collectors writing to the same DB after reboot.

```bash
sudo systemctl stop mendro-agent.service || true
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 2.3.

---

### Step 2.3: Confirm baseline services are active
**Where:** VM (SSH terminal)
**Why:** Baseline load, shop app, and PostgreSQL must be running.

```bash
sudo systemctl is-active shopload.service shopapp.service postgresql.service
```

**Expected:** Three `active` lines.
**If it fails:** Stop and paste the output.
**Next:** Step 2.4.

---

### Step 2.4: Create output and DB folders
**Where:** VM (SSH terminal)
**Why:** Ensure `evaluation/v3` and `.local` exist before running.

```bash
mkdir -p ~/mendro/evaluation/v3 ~/mendro/.local
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 2.5.

---

### Step 2.5: Remove old local scratch DB
**Where:** VM (SSH terminal)
**Why:** Start Part 2 with a fresh `.local/mendro.db` (separate from `/var/lib/mendro/mendro.db`).

```bash
rm -f ~/mendro/.local/mendro.db ~/mendro/.local/mendro.db.lock
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 2.6.

---

### Step 2.6: Confirm `/sandbox` is mounted
**Where:** VM (SSH terminal)
**Why:** `mendro.run` monitors `/sandbox`.

```bash
findmnt /sandbox
```

**Expected:** `/sandbox` listed as a mounted filesystem.
**If it fails:** Stop and paste the output.
**Next:** Step 2.7.

---

### Step 2.7: Run 10-minute baseline (no fault, no model)
**Where:** VM (SSH terminal)
**Why:** Collect real baseline samples and confirm no crash.
**Wait:** 10 minutes (`timeout 600` stops it automatically).

```bash
cd ~/mendro && timeout 600 env PYTHONPATH=backend/src .venv/bin/python -m mendro.run --db-path .local/mendro.db --disk-path /sandbox --heartbeat-s 30 2>&1 | tee evaluation/v3/part2_baseline.log
```

**Expected:** Heartbeat lines every ~30s with `samples=` increasing, stopping cleanly after 10 minutes. Judge by the log output (`| tee` hides `timeout`'s exit code).
**If it fails:** Stop and paste the output.
**Next:** Step 2.8.

---

### Step 2.8: Check baseline sample count
**Where:** VM (SSH terminal)
**Why:** Confirm samples were written to SQLite.

```bash
sqlite3 ~/mendro/.local/mendro.db "SELECT COUNT(*) FROM metric_sample;"
```

**Expected:** An integer `> 0`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.9.

---

### Step 2.9: Check baseline detection levels
**Where:** VM (SSH terminal)
**Why:** Confirm whether any unexpected incident confirmation occurred during baseline.

```bash
sqlite3 ~/mendro/.local/mendro.db "SELECT detection_level, COUNT(*) FROM metric_sample GROUP BY detection_level ORDER BY detection_level;"
```

**Expected:** Counts grouped by `detection_level`.
**If it fails:** Stop and paste the output.
**Next:** **STOP POINT 1**.

---

## STOP POINT 1 — Paste Part 2 Output for Review

Stop here and paste the outputs of **Step 0.17 (`make check`)**, **Part 1 (Steps 1.6 and 1.10)**, and **Part 2 (Steps 2.7, 2.8, 2.9)** into chat labelled **`VM output, pasted by developer`**. Wait for review before starting Part 3.

---

## Part 3 — LLM-load-only run with no fault (flag visibility only)

### Step 3.1: Confirm no fault process is active
**Where:** VM (SSH terminal)
**Why:** No-fault probe must run on a clean system.

```bash
pgrep -af "[t]estbed.faults" || echo NO_ACTIVE_FAULT_PROCESSES
```

**Expected:** `NO_ACTIVE_FAULT_PROCESSES`.
**If it fails:** Stop and paste the output.
**Next:** Step 3.2.

---

### Step 3.2: Confirm PostgreSQL is active
**Where:** VM (SSH terminal)
**Why:** Baseline service must be healthy.

```bash
systemctl is-active postgresql
```

**Expected:** `active`.
**If it fails:** Stop and paste the output.
**Next:** Step 3.3.

---

### Step 3.3: Confirm `/sandbox` is visible
**Where:** VM (SSH terminal)
**Why:** Confirm sandbox mount before `make reset`.

```bash
df -h /sandbox
```

**Expected:** `/sandbox` filesystem line shown.
**If it fails:** Stop and paste the output.
**Next:** Step 3.4.

---

### Step 3.4: Reset baseline state
**Where:** VM (SSH terminal)
**Why:** Clean sandbox before the no-fault probe.

```bash
cd ~/mendro && make reset
```

**Expected:** Reset completes without error.
**If it fails:** Stop and paste the output.
**Next:** Step 3.5.

---

### Step 3.5: Remove old no-fault probe DB
**Where:** VM (SSH terminal)
**Why:** Stale rows would inflate `llm_running_samples_stored`.

```bash
rm -f ~/mendro/.local/h4_nofault.db ~/mendro/.local/h4_nofault.db-wal ~/mendro/.local/h4_nofault.db-shm
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 3.6.

---

### Step 3.6: Run same-process H4 no-fault probe
**Where:** VM (SSH terminal)
**Why:** Trigger Ollama in the same process as a collector and record `llm_running=1` samples.
**Wait:** Depends on model load and 3 warm runs.

```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.latency --model-tag qwen2.5:7b --runs 3 --output evaluation/v3/latency_7b_nofault.jsonl --db-path .local/h4_nofault.db --no-fault
```

**Expected:** Prints JSON summary and writes `evaluation/v3/latency_7b_nofault.jsonl` with `llm_running_samples_stored > 0`. (If `0`, the probe is inconclusive.)
**If it fails:** Stop and paste the output.
**Next:** Step 3.7.

---

### Step 3.7: Check `llm_running=1` count in scratch DB
**Where:** VM (SSH terminal)
**Why:** Prove the collector saw `llm_running=1`.

```bash
sqlite3 ~/mendro/.local/h4_nofault.db "SELECT COUNT(*) FROM metric_sample WHERE llm_running=1;"
```

**Expected:** Integer `> 0`.
**If it fails:** Stop and paste the output.
**Next:** Step 3.8.

---

### Step 3.8: Check stored columns for `llm_running=1` samples
**Where:** VM (SSH terminal)
**Why:** Record stored values (`detection_level` will be NULL because this probe runs no detector).

```bash
sqlite3 ~/mendro/.local/h4_nofault.db "SELECT ts, detection_level, anomaly_score, llm_running, during_incident FROM metric_sample WHERE llm_running=1 ORDER BY ts DESC LIMIT 50;"
```

**Expected:** Rows printed with `llm_running=1`.
**If it fails:** Stop and paste the output.
**Next:** Part 4, Step 4.0.

---

## Part 4 — Five faults + `unknown`, one at a time (plan only; no execution)

**Pass/Fail rule for `mendro.planners.live`:**
Because each planner command is piped to `tee`, judge the result by the JSON output, **not** the exit code:
- **Known faults (Steps 4.3, 4.7, 4.10, 4.15, 4.19):** **Pass** only if `"plan_source": "rule"`. If `plan` is `null` or `plan_source` is not `"rule"`, record it as a finding — do **not** change any threshold to make it pass.
- **`unknown` (Step 4.21):** Only step expected to exercise the LLM path.

### Step 4.0: Clean baseline before fault sequence
**Where:** VM (SSH terminal)
**Why:** Start from a clean sandbox.

```bash
cd ~/mendro && make reset
```

**Expected:** Reset completes.
**If it fails:** Stop and paste the output.
**Next:** Step 4.1.

---

### Step 4.1: Inject `disk_temp_files`
**Where:** VM (SSH terminal)
**Why:** Create temp-file disk growth.

```bash
cd ~/mendro && make fault-temp
```

**Expected:** Fault starts with no error.
**If it fails:** Stop and paste the output.
**Next:** Step 4.2.

---

### Step 4.2: Check `/sandbox` usage (temp)
**Where:** VM (SSH terminal)
**Why:** Confirm disk usage is rising (wait up to 5 min if needed; continue once rising).

```bash
df -h /sandbox
```

**Expected:** `/sandbox` usage rising.
**If it fails:** Stop and paste the output.
**Next:** Step 4.3.

---

### Step 4.3: Run live planner (`disk_temp_files`)
**Where:** VM (SSH terminal)
**Why:** Record a plan for `disk_temp_files` without executing it.
**Wait:** ~60 seconds warm-up.

```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault disk_temp_files | tee evaluation/v3/live_disk_temp_files.json
```

**Pass:** JSON shows `"plan_source": "rule"`.
**Fail:** `plan` is `null` or `plan_source` is not `"rule"`. Save output, do not change thresholds, continue to Step 4.4.
**If it crashes:** Paste the error, then run Step 4.4.
**Next:** Step 4.4.

---

### Step 4.4: Stop and reset (`disk_temp_files`)
**Where:** VM (SSH terminal)
**Why:** Stop the fault and restore a clean baseline.

```bash
cd ~/mendro && make fault-stop && make reset
```

**Expected:** Both complete cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 4.5.

---

### Step 4.5: Inject `disk_logs`
**Where:** VM (SSH terminal)
**Why:** Create log-file disk growth.

```bash
cd ~/mendro && make fault-logs
```

**Expected:** Fault starts with no error.
**If it fails:** Stop and paste the output.
**Next:** Step 4.6.

---

### Step 4.6: Check `/sandbox` usage (logs)
**Where:** VM (SSH terminal)
**Why:** Confirm disk usage is rising (wait up to 5 min if needed; continue once rising).

```bash
df -h /sandbox
```

**Expected:** `/sandbox` usage rising.
**If it fails:** Stop and paste the output.
**Next:** Step 4.7.

---

### Step 4.7: Run live planner (`disk_logs`)
**Where:** VM (SSH terminal)
**Why:** Record a plan for `disk_logs` without executing it.
**Wait:** ~60 seconds warm-up.

```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault disk_logs | tee evaluation/v3/live_disk_logs.json
```

**Pass:** JSON shows `"plan_source": "rule"`.
**Fail:** `plan` is `null` or `plan_source` is not `"rule"`. Save output, do not change thresholds, continue to Step 4.8.
**If it crashes:** Paste the error, then run Step 4.8.
**Next:** Step 4.8.

---

### Step 4.8: Stop and reset (`disk_logs`)
**Where:** VM (SSH terminal)
**Why:** Stop the fault and restore a clean baseline.

```bash
cd ~/mendro && make fault-stop && make reset
```

**Expected:** Both complete cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 4.9.

---

### Step 4.9: Inject `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Creates a real `memory_leak` fault for the planner to find.
**Before you start:** Step 4.8 finished and `make reset` passed.

```bash
cd ~/mendro && make fault-memory
```

**Expected:** The fault starts with no error.
**If it fails:** Stop and paste the output. Don't continue.
**Next:** Go straight to Step 4.10.

---

### Step 4.10: Run the planner on `memory_leak`
**Where:** VM (same terminal)
**Why:** Watches memory grow and proposes a plan. Nothing is executed.
**Wait:** About 11 minutes (`--warmup-samples 9 --warmup-interval-s 75`). It may look frozen; leave it running.

```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault memory_leak --warmup-samples 9 --warmup-interval-s 75 | tee evaluation/v3/live_memory_leak.json
```

**Pass:** Output shows `"plan_source": "rule"`.
**Fail:** `plan` is `null` or `plan_source` is not `"rule"`. Save output, don't change any threshold, and continue to Step 4.11.
**If it crashes:** Paste the error, then run Step 4.11.
**Next:** Step 4.11.

---

### Step 4.11: Check memory state after planner
**Where:** VM (SSH terminal)
**Why:** Record memory usage before stopping the fault.

```bash
free -m
```

**Expected:** Memory usage table shown.
**If it fails:** Stop and paste the output.
**Next:** Step 4.12.

---

### Step 4.12: Stop and reset (`memory_leak`)
**Where:** VM (SSH terminal)
**Why:** Stop the fault and restore a clean baseline.

```bash
cd ~/mendro && make fault-stop && make reset
```

**Expected:** Both complete cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 4.13.

---

### Step 4.13: Inject `service_down`
**Where:** VM (SSH terminal)
**Why:** Stop PostgreSQL to simulate `service_down`.

```bash
cd ~/mendro && make fault-db
```

**Expected:** Fault starts with no error.
**If it fails:** Stop and paste the output.
**Next:** Step 4.14.

---

### Step 4.14: Confirm PostgreSQL is stopped
**Where:** VM (SSH terminal)
**Why:** Confirm service-down state before planning.

```bash
systemctl is-active postgresql || true
```

**Expected:** `inactive` or `failed`.
**If it fails:** Stop and paste the output.
**Next:** Step 4.15.

---

### Step 4.15: Run live planner (`service_down`)
**Where:** VM (SSH terminal)
**Why:** Record a plan for `service_down` without executing it.
**Wait:** ~60 seconds warm-up.

```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault service_down | tee evaluation/v3/live_service_down.json
```

**Pass:** JSON shows `"plan_source": "rule"`.
**Fail:** `plan` is `null` or `plan_source` is not `"rule"`. Save output, do not change thresholds, continue to Step 4.16.
**If it crashes:** Paste the error, then run Step 4.16.
**Next:** Step 4.16.

---

### Step 4.16: Stop and reset (`service_down`)
**Where:** VM (SSH terminal)
**Why:** Stop the fault and restore PostgreSQL and baseline.

```bash
cd ~/mendro && make fault-stop && make reset
```

**Expected:** Both complete cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 4.17.

---

### Step 4.17: Inject `config_error`
**Where:** VM (SSH terminal)
**Why:** Create the `config_error` fault state.

```bash
cd ~/mendro && make fault-config
```

**Expected:** Fault starts with no error.
**If it fails:** Stop and paste the output.
**Next:** Step 4.18.

---

### Step 4.18: Confirm faulted config state
**Where:** VM (SSH terminal)
**Why:** Confirm `/sandbox/app/config` shows the faulted files.

```bash
ls -la /sandbox/app/config
```

**Expected:** Config files and backup listed.
**If it fails:** Stop and paste the output.
**Next:** Step 4.19.

---

### Step 4.19: Run live planner (`config_error`)
**Where:** VM (SSH terminal)
**Why:** Record a plan for `config_error` without executing it.
**Wait:** ~60 seconds warm-up.

```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault config_error | tee evaluation/v3/live_config_error.json
```

**Pass:** JSON shows `"plan_source": "rule"`.
**Fail:** `plan` is `null` or `plan_source` is not `"rule"`. Save output, do not change thresholds, continue to Step 4.20.
**If it crashes:** Paste the error, then run Step 4.20.
**Next:** Step 4.20.

---

### Step 4.20: Stop and reset (`config_error`)
**Where:** VM (SSH terminal)
**Why:** Stop the fault and restore a clean baseline.

```bash
cd ~/mendro && make fault-stop && make reset
```

**Expected:** Both complete cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 4.21.

---

### Step 4.21: Run live planner (`unknown`, no fault injected)
**Where:** VM (SSH terminal)
**Why:** Exercise the `unknown` / LLM fallback path on a clean machine without executing anything.
**Wait:** ~60 seconds warm-up + LLM call if gate passes.

```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault unknown | tee evaluation/v3/live_unknown.json
```

**Expected:** JSON written to `evaluation/v3/live_unknown.json` (`plan` or `null`, plus `evidence_summary`, `tracker_states`, `timings_ms`, `errors`).
**If it fails:** Stop and paste the output.
**Next:** Part 5, Step 5.1.

---

### Step 4.22: Optional bounded fault run (reference only)
**Where:** VM (SSH terminal)
**Why:** Only if you ever need a self-stopping fault (`--duration-s` 1..3600). Skip during normal V3 run.

```bash
cd ~/mendro && PYTHONPATH=. .venv/bin/python -m testbed.faults disk_temp_files run --mode accelerated --duration-s 300
```

**Expected:** Fault runs for 300s then stops.
**If it fails:** Stop and paste the output.
**Next:** Part 5, Step 5.1.

---

## Part 5 — Latency measurement and model-size decision

**Pre-committed rule (before measurement):** Choose `qwen2.5:7b` if median warm total latency `< 30 s`, no warm resource-gate refusals/timeouts, **and** every cold run finishes `< 30 s` with no timeout/error. Otherwise measure `qwen2.5:3b` and choose it only if it passes the same rule; if neither passes, escalate with numbers. (`read_timeout_s = 30.0` equals the threshold, so a >30s run may appear as a timeout.)

### Step 5.1: Confirm the decision rule was committed before measurement
**Where:** VM (SSH terminal)
**Why:** Record the commit hash of the pre-committed rule.

```bash
cd ~/mendro && git log --oneline -1 -- docs/V3_LIVE_PLANNING_DESIGN.md docs/V3_VM_RUNBOOK.md
```

**Expected:** Commit hash printed.
**If it fails:** Stop and paste the output.
**Next:** Step 5.2.

---

### Step 5.2: Remove old 7B latency probe DB
**Where:** VM (SSH terminal)
**Why:** Avoid stale `llm_running` rows inflating the count.

```bash
rm -f ~/mendro/.local/h4_latency_7b.db ~/mendro/.local/h4_latency_7b.db-wal ~/mendro/.local/h4_latency_7b.db-shm
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 5.3.

---

### Step 5.3: Measure `qwen2.5:7b` latency
**Where:** VM (SSH terminal)
**Why:** Measure 1 cold + 3 warm runs for `qwen2.5:7b`.
**Wait:** Depends on model load and 4 runs.

```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.latency --model-tag qwen2.5:7b --runs 3 --output evaluation/v3/latency_7b.jsonl --db-path .local/h4_latency_7b.db
```

**Expected:** Prints summary JSON and writes `evaluation/v3/latency_7b.jsonl` (1 cold + 3 warm rows + summary).
**If it fails:** Stop and paste the output.
**Next:** Step 5.4 if 7B fails the warm or cold `< 30 s` rule; otherwise skip to Step 5.6.

---

### Step 5.4: Remove old 3B latency probe DB (only if running 3B fallback)
**Where:** VM (SSH terminal)
**Why:** Avoid stale `llm_running` rows in the 3B scratch DB.

```bash
rm -f ~/mendro/.local/h4_latency_3b.db ~/mendro/.local/h4_latency_3b.db-wal ~/mendro/.local/h4_latency_3b.db-shm
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 5.5.

---

### Step 5.5: Measure `qwen2.5:3b` latency (only if 7B failed the rule)
**Where:** VM (SSH terminal)
**Why:** Test pre-chosen 3B fallback using the same procedure.
**Wait:** Depends on model load and 4 runs.

```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.latency --model-tag qwen2.5:3b --runs 3 --output evaluation/v3/latency_3b.jsonl --db-path .local/h4_latency_3b.db
```

**Expected:** Same JSONL format with `model_tag` `qwen2.5:3b`.
**If it fails:** Stop and paste the output.
**Next:** Step 5.6.

---

### Step 5.6: Note the model-size rule outcome
**Where:** Mac / notes
**Why:** Check both warm (`model_latency_rule`) and cold rows (Part 3 + Part 5 for 7B; Part 5 for 3B) against `< 30 s`.

```text
Record one of: "7B passes" / "7B fails, 3B passes" / "neither passes; escalate".
```

**Expected:** Clear rule outcome ready for the V3 Report Template.
**If it fails:** Paste the latency summaries to chat.
**Next:** Part 6, Step 6.1.

---

## Part 6 — H5 evidence bundle (collect and paste at STOP POINT 2)

Run each command and paste the output labelled **`VM output, pasted by developer`**.

### Step 6.1: Repo commit and branch
**Where:** VM (SSH terminal)
**Why:** Record exact code tested.

```bash
cd ~/mendro && git rev-parse --short HEAD && git branch --show-current
```

**Expected:** Short hash and `phase-V3-live-planning`.
**If it fails:** Paste output.
**Next:** Step 6.2.

---

### Step 6.2: VM identity and disk
**Where:** VM (SSH terminal)
**Why:** Record kernel/arch and free disk.

```bash
uname -a && echo "---" && df -h /
```

**Expected:** `uname` and `df` output.
**If it fails:** Paste output.
**Next:** Step 6.3.

---

### Step 6.3: cgroup v2 check
**Where:** VM (SSH terminal)
**Why:** Confirm cgroup2fs in evidence bundle.

```bash
stat -fc %T /sys/fs/cgroup
```

**Expected:** `cgroup2fs`.
**If it fails:** Paste output.
**Next:** Step 6.4.

---

### Step 6.4: Ollama version and models
**Where:** VM (SSH terminal)
**Why:** Record installed Ollama and pulled models.

```bash
ollama --version && ollama list
```

**Expected:** Version and model list.
**If it fails:** Paste output.
**Next:** Step 6.5.

---

### Step 6.5: Python and venv sanity
**Where:** VM (SSH terminal)
**Why:** Confirm Python version and `mendro` import.

```bash
cd ~/mendro && .venv/bin/python -c "import mendro, sys; print(sys.version.split()[0])"
```

**Expected:** `3.12.x`.
**If it fails:** Paste output.
**Next:** Step 6.6.

---

### Step 6.6: Baseline sample count (Part 2)
**Where:** VM (SSH terminal)
**Why:** Record Part 2 sample count.

```bash
sqlite3 ~/mendro/.local/mendro.db "SELECT COUNT(*) FROM metric_sample;"
```

**Expected:** Integer `> 0`.
**If it fails:** Paste output.
**Next:** Step 6.7.

---

### Step 6.7: Baseline detection-level distribution (Part 2)
**Where:** VM (SSH terminal)
**Why:** Record Part 2 detection levels.

```bash
sqlite3 ~/mendro/.local/mendro.db "SELECT detection_level, COUNT(*) FROM metric_sample GROUP BY detection_level ORDER BY detection_level;"
```

**Expected:** Level counts.
**If it fails:** Paste output.
**Next:** Step 6.8.

---

### Step 6.8: No-fault pre-check (Part 3)
**Where:** VM (SSH terminal)
**Why:** Confirm no fault ran during Part 3.

```bash
pgrep -af "[t]estbed.faults" || echo NO_ACTIVE_FAULT_PROCESSES
```

**Expected:** `NO_ACTIVE_FAULT_PROCESSES`.
**If it fails:** Paste output.
**Next:** Step 6.9.

---

### Step 6.9: H4 no-fault probe output (Part 3)
**Where:** VM (SSH terminal)
**Why:** Capture no-fault probe summary.

```bash
cd ~/mendro && tail -n 5 evaluation/v3/latency_7b_nofault.jsonl
```

**Expected:** Last 5 JSON lines including summary.
**If it fails:** Paste output.
**Next:** Step 6.10.

---

### Step 6.10: H4 no-fault `llm_running=1` count (Part 3)
**Where:** VM (SSH terminal)
**Why:** Confirm `llm_running=1` rows were stored.

```bash
sqlite3 ~/mendro/.local/h4_nofault.db "SELECT COUNT(*) FROM metric_sample WHERE llm_running=1;"
```

**Expected:** Integer `> 0`.
**If it fails:** Paste output.
**Next:** Step 6.11.

---

### Step 6.11: H4 no-fault stored columns (Part 3)
**Where:** VM (SSH terminal)
**Why:** Record stored columns (flag visibility only).

```bash
sqlite3 ~/mendro/.local/h4_nofault.db "SELECT ts, detection_level, anomaly_score, llm_running, during_incident FROM metric_sample WHERE llm_running=1 ORDER BY ts DESC LIMIT 50;"
```

**Expected:** Stored rows.
**If it fails:** Paste output.
**Next:** Step 6.12.

---

### Step 6.12: Live plan output — `disk_temp_files`
**Where:** VM (SSH terminal)
**Why:** Capture Part 4 result.

```bash
cd ~/mendro && cat evaluation/v3/live_disk_temp_files.json
```

**Expected:** JSON output.
**If it fails:** Paste output.
**Next:** Step 6.13.

---

### Step 6.13: Live plan output — `disk_logs`
**Where:** VM (SSH terminal)
**Why:** Capture Part 4 result.

```bash
cd ~/mendro && cat evaluation/v3/live_disk_logs.json
```

**Expected:** JSON output.
**If it fails:** Paste output.
**Next:** Step 6.14.

---

### Step 6.14: Live plan output — `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Capture Part 4 result.

```bash
cd ~/mendro && cat evaluation/v3/live_memory_leak.json
```

**Expected:** JSON output.
**If it fails:** Paste output.
**Next:** Step 6.15.

---

### Step 6.15: Live plan output — `service_down`
**Where:** VM (SSH terminal)
**Why:** Capture Part 4 result.

```bash
cd ~/mendro && cat evaluation/v3/live_service_down.json
```

**Expected:** JSON output.
**If it fails:** Paste output.
**Next:** Step 6.16.

---

### Step 6.16: Live plan output — `config_error`
**Where:** VM (SSH terminal)
**Why:** Capture Part 4 result.

```bash
cd ~/mendro && cat evaluation/v3/live_config_error.json
```

**Expected:** JSON output.
**If it fails:** Paste output.
**Next:** Step 6.17.

---

### Step 6.17: Live plan output — `unknown`
**Where:** VM (SSH terminal)
**Why:** Capture Part 4 `unknown` result.

```bash
cd ~/mendro && cat evaluation/v3/live_unknown.json
```

**Expected:** JSON output.
**If it fails:** Paste output.
**Next:** Step 6.18.

---

### Step 6.18: H4 latency `7B` summary (Part 5)
**Where:** VM (SSH terminal)
**Why:** Capture 7B cold/warm rows and summary.

```bash
cd ~/mendro && tail -n 6 evaluation/v3/latency_7b.jsonl
```

**Expected:** 5+ lines ending with summary JSON.
**If it fails:** Paste output.
**Next:** Step 6.19.

---

### Step 6.19: H4 latency `3B` summary (Part 5, if run)
**Where:** VM (SSH terminal)
**Why:** Capture 3B summary if fallback ran.

```bash
cd ~/mendro && if [ -f evaluation/v3/latency_3b.jsonl ]; then tail -n 6 evaluation/v3/latency_3b.jsonl; else echo "NO_3B_FALLBACK_RUN"; fi
```

**Expected:** 3B summary or `NO_3B_FALLBACK_RUN`.
**If it fails:** Paste output.
**Next:** Step 6.20.

---

### Step 6.20: List V3 artifacts
**Where:** VM (SSH terminal)
**Why:** Confirm all files created under `evaluation/v3`.

```bash
find ~/mendro/evaluation/v3 -maxdepth 2 -type f | sort
```

**Expected:** Sorted list of JSON/JSONL/log files.
**If it fails:** Paste output.
**Next:** Step 6.21.

---

### Step 6.21: State final model decision
**Where:** Mac / notes
**Why:** Record the rule outcome for the report.

```text
Paste model_latency_rule from Step 6.18 (and 6.19 if run) and state:
"7B passes" / "7B fails, 3B passes" / "neither passes; escalate".
```

**Expected:** Decision stated per the pre-committed rule.
**If it fails:** Paste the raw rows to chat.
**Next:** Part 7, Step 7.1.

### V3 done-when checklist (pass / fail / inconclusive)

| Criterion | Pass | Fail | Inconclusive | Evidence item(s) |
|---|---|---|---|---|
| H1-H4 approved, implemented with tests first, and `make check` passes (Mac) |  |  |  | Commit list + Mac `make check` |
| Minimal read-only `LinuxEvidenceSource` works in VM for required methods |  |  |  | 6.12–6.17 |
| `FolderGrowthTracker`/`ProcessMemoryTracker` fed from live observations; no fabricated rates |  |  |  | 6.12–6.17 (`tracker_states`) |
| Rule table produces correct plans for exercised real faults (no execution) |  |  |  | 6.12–6.16 |
| LLM latency measured for `qwen2.5:7b` (and `3B` if required); model choice follows rule |  |  |  | 6.18, 6.19, 6.21 |
| No-fault LLM-load run shows `llm_running` visibility (detection not tested in Part 3) |  |  |  | 6.8–6.11 |
| Evidence bundle captured and reviewed |  |  |  | 6.1–6.21 |
| VM outputs reported separately as `VM output` |  |  |  | 6.1–6.21 |
| Developer approves V3 closure |  |  |  | Developer decision |

---

## Part 7 — Rollback and cleanup

### Step 7.1: Stop any active fault
**Where:** VM (SSH terminal)
**Why:** Ensure no fault is left running.

```bash
cd ~/mendro && make fault-stop || true
```

**Expected:** No active fault.
**If it fails:** Stop and paste the output.
**Next:** Step 7.2.

---

### Step 7.2: Reset testbed
**Where:** VM (SSH terminal)
**Why:** Restore clean `/sandbox` and testbed state.

```bash
cd ~/mendro && make reset
```

**Expected:** Reset completes.
**If it fails:** Stop and paste the output.
**Next:** Step 7.3.

---

### Step 7.3: Confirm `mendro-agent` is stopped
**Where:** VM (SSH terminal)
**Why:** Leave no stray collector running.

```bash
sudo systemctl stop mendro-agent.service || true
```

**Expected:** Stopped or not running.
**If it fails:** Stop and paste the output.
**Next:** Step 7.4.

---

### Step 7.4: Power off VM
**Where:** VM (SSH terminal)
**Why:** VM must be powered off before taking a UTM snapshot.

```bash
sudo poweroff
```

**Expected:** VM powers off.
**If it fails:** Stop and paste the output.
**Next:** Step 7.5.

---

### Step 7.5: Take final UTM snapshot
**Where:** Mac (UTM app)
**Why:** Save clean post-V3 state (or roll back if needed).

```text
If good: take UTM snapshot "v3-done". If odd: restore "before-v3" or "ollama-ready".
```

**Expected:** Snapshot action complete.
**If it fails:** Tell chat.
**Next:** **STOP POINT 2**.

---

## STOP POINT 2 — Paste Part 6 Bundle and V3 Report for Review

Paste all **Part 6 items (6.1–6.21)** labelled **`VM output, pasted by developer`** together with the completed **V3 Report Template** below.

---

## V3 Report Template (fill in and paste back)

```text
# V3 Report (VM output, pasted by developer)

Commit hash (VM):
Branch (VM):

Part results (PASS / FAIL / INCONCLUSIVE):
- Part 0 (Prerequisites & make check):
- Part 1 (Ollama & models):
- Part 2 (Baseline no-fault):
- Part 3 (H4 no-fault llm_running probe):
- Part 4 (Five faults + unknown live planning):
  - disk_temp_files:
  - disk_logs:
  - memory_leak:
  - service_down:
  - config_error:
  - unknown:
- Part 5 (Latency & model-size decision):
- Part 6 (Evidence bundle):
- Part 7 (Cleanup & snapshot):

Key outputs summary:
- Baseline metric_sample count (Part 2):
- llm_running=1 sample count (Part 3):
- Model-size result (7B passes / 7B fails, 3B passes / neither passes):
  - 7B cold / median warm total (s):
  - 3B cold / median warm total (s, if run):

Problems encountered:
-

Anything done differently from the runbook:
-
```
