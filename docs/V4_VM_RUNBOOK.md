# V4 VM Runbook — Measurement & Detector Trial (UTM/QEMU VM)

Copy-paste checklist for running **Part 0**, the **100-sample `llm_detector_probe` trial**, and **Part 1** of Phase `V4`. **Part 2** (live verifier approval on all five faults) comes **after** thresholds are decided and committed from Part 1 measurements.

**Rules (read first):**
- Run commands in the VM unless **Where** says **Mac** or **UTM**.
- **One command per block.** Do not chain commands with `&&`.
- Never run `make fault-*`, `make reset`, `make sandbox`, or `make signature-check` on the Mac.
- Do **not** execute any `FixPlan`. `V4` is read-only verification and measurement only.
- Database files stay under `.local/` — **never** save or commit `*.db`, `*.db-wal`, or `*.db-shm` under `evaluation/v4/`.
- Where a command is piped to `tee`, judge the result by the **printed output**, not the exit code (`tee` hides the inner exit code).
- Paste outputs to chat labelled **`VM output, pasted by developer`**.
- Take UTM snapshots in the **UTM app** on the Mac with the VM powered off.
- **How to stop safely at any point:**
  - If a background probe is running: `pkill -f mendro.llm_detector_probe` (or `kill <PID>` from the `.pid` file).
  - If a fault is active or failed: run `make fault-stop`, then run `make reset`.

---

## One-Page Checklist (in order)

| Step | Where | What | Wait |
|---|---|---|---|
| **0.1** | Mac | Confirm branch `phase-V4-real-evidence` | — |
| **0.2** | Mac | Push `phase-V4-real-evidence` to GitHub | — |
| **0.3** | Mac | Start `caffeinate` (keep Mac awake during long VM runs) | — |
| **0.4** | UTM | Power off VM, take snapshot `before-v4`, then boot VM | ~1 min |
| **0.5** | Mac | SSH into `mendro-vm` | — |
| **0.6** | VM | Change into `~/mendro` | — |
| **0.7** | VM | Fetch branches | — |
| **0.8** | VM | Checkout `phase-V4-real-evidence` | — |
| **0.9** | VM | Pull latest commits (`--ff-only`) | — |
| **0.10** | VM | Check needed tools (`sqlite3`, `ollama`, `.venv/bin/python`, `nohup`) | — |
| **0.11** | VM | Run `make check` in VM | **~6 min** |
| **0.12** | VM | Create `/var/lib/mendro/quarantine` and `/var/lib/mendro/archive` | — |
| **0.13** | VM | Set ownership of quarantine/archive folders to `mendro:mendro` | — |
| **0.14** | VM | Stop `mendro-agent.service` | — |
| **0.15** | VM | Confirm `shopload`, `shopapp`, `postgresql`, `ollama` are `active` | — |
| **0.16** | VM | Confirm `/sandbox` is mounted | — |
| **0.17** | VM | Confirm `qwen2.5:3b` is pulled in Ollama | — |
| **0.18** | VM | Create `evaluation/v4` and `.local` folders | — |
| **0.19** | VM | Reset baseline (`make reset`) | ~10 s |
| **T.1** | VM | Remove old trial DB | — |
| **T.2** | VM | Start 100-sample `llm_detector_probe` trial under `nohup` | **~9–10 min** |
| **T.3** | VM | Check trial process / progress (`sqlite3`) | — |
| **T.4** | VM | Inspect completed trial JSON output | — |
| **STOP 1** | Chat | **Paste Trial output and wait for go-ahead before Part 1** | — |
| **1.1** | VM | Reset baseline (`make reset`) | ~10 s |
| **1.2** | VM | Measure normal-load `shopapp` RAM% and `:8000` connections | ~1 min |
| **1.3** | VM | Inject `memory_leak` (`make fault-memory`) | — |
| **1.4** | VM | Measure `shopapp` RAM% and `:8000` connections during `memory_leak` | **~12 min** |
| **1.5** | VM | Stop `memory_leak` (`make fault-stop`) | — |
| **1.6** | VM | Reset baseline (`make reset`) | ~10 s |
| **1.7** | VM | Inject `config_error` (`make fault-config`) | — |
| **1.8** | VM | Save faulted `settings.yaml` | — |
| **1.9** | VM | Verify `settings.yaml.bak.sha256` checksum | — |
| **1.10** | VM | Stop `config_error` (`make fault-stop`) | — |
| **1.11** | VM | Reset baseline (`make reset`) | ~10 s |
| **1.12** | VM | Record `postgresql.service` vs `postgresql@16-main.service` properties | — |
| **1.13** | VM | Remove old full-probe DB | — |
| **1.14** | VM | Start full 1000-sample `llm_detector_probe` under `nohup` | **~85–90 min** |
| **1.15** | VM | Check full-probe progress (reconnect anytime) | — |
| **1.16** | VM | Inspect completed full-probe JSON output | — |
| **1.17** | VM | Reset baseline (`make reset`) | ~10 s |
| **1.18** | Mac | Copy `evaluation/v4/` from VM to Mac with `scp` | — |
| **1.19** | Mac | Confirm no `*.db` files inside `evaluation/v4/` | — |
| **1.20** | Mac | Stage and commit `evaluation/v4/` on `phase-V4-real-evidence` | — |
| **STOP 2** | Chat | **Paste filled V4 Part 1 Report for threshold decision record** | — |

---

## Part 0 — Mac Setup, Snapshot & VM Prerequisites

### Step 0.1: Confirm local branch on Mac
**Where:** Mac (terminal)
**Why:** Verify you are on `phase-V4-real-evidence` before pushing.

```bash
git status -sb
```

**Expected:** Shows `## phase-V4-real-evidence` and a clean working tree.
**If it fails:** Stop and paste the output.
**Next:** Step 0.2.

---

### Step 0.2: Push `phase-V4-real-evidence` to GitHub
**Where:** Mac (terminal)
**Why:** The VM pulls from GitHub; unpushed commits will not exist in the VM.
**Before you start:** Step 0.1 passed.

```bash
git push -u origin phase-V4-real-evidence
```

**Expected:** Branch pushed to `origin/phase-V4-real-evidence`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.3.

---

### Step 0.3: Keep the Mac awake during long VM runs
**Where:** Mac (separate terminal tab; leave open)
**Why:** Prevents macOS sleep from pausing the VM during the ~85–90 minute detector training run. Press `Ctrl+C` after Part 1 finishes.

```bash
caffeinate -dimsu
```

**Expected:** Command stays running silently until you press `Ctrl+C`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.4.

---

### Step 0.4: Take UTM snapshot `before-v4`
**Where:** UTM (Mac app)
**Why:** Safe rollback point before running any `V4` steps in the VM.

```text
In UTM: power off mendro-vm, take a snapshot named "before-v4", then boot mendro-vm.
```

**Expected:** Snapshot `before-v4` exists and `mendro-vm` is booted.
**If it fails:** Stop and report in chat.
**Next:** Step 0.5.

---

### Step 0.5: SSH into the VM
**Where:** Mac (terminal)
**Why:** All remaining VM steps run over SSH (adjust IP if yours differs).
**Before you start:** `mendro-vm` is booted.

```bash
ssh mendro@192.168.64.2
```

**Expected:** Shell prompt inside `mendro-vm`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.6.

---

### Step 0.6: Go to repo
**Where:** VM (SSH terminal)
**Why:** All VM commands run from `~/mendro`.

```bash
cd ~/mendro
```

**Expected:** Prompt in `~/mendro`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.7.

---

### Step 0.7: Fetch branches
**Where:** VM (SSH terminal)
**Why:** Retrieve `phase-V4-real-evidence` from GitHub.

```bash
git fetch --all
```

**Expected:** Fetch completes cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 0.8.

---

### Step 0.8: Checkout `phase-V4-real-evidence`
**Where:** VM (SSH terminal)
**Why:** Switch to the V4 branch.

```bash
git checkout phase-V4-real-evidence
```

**Expected:** `Switched to branch 'phase-V4-real-evidence'` or already on it.
**If it fails:** Stop and paste the output.
**Next:** Step 0.9.

---

### Step 0.9: Pull latest commits
**Where:** VM (SSH terminal)
**Why:** Fast-forward to the latest pushed commits.

```bash
git pull --ff-only
```

**Expected:** Fast-forward update or `Already up to date.`
**If it fails:** Stop and paste the output.
**Next:** Step 0.10.

---

### Step 0.10: Check needed tools exist
**Where:** VM (SSH terminal)
**Why:** Confirm `.venv/bin/python`, `sqlite3`, `ollama`, and `nohup` are available before long runs.

```bash
command -v .venv/bin/python sqlite3 ollama nohup
```

**Expected:** Prints 4 lines (one path per tool). If `sqlite3` is missing, run `sudo apt-get update && sudo apt-get install -y sqlite3`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.11.

---

### Step 0.11: Run `make check` in VM
**Where:** VM (SSH terminal)
**Why:** Confirm lint, typecheck, arch contracts, and tests pass in the VM.
**Wait:** About 6 minutes.

```bash
make check
```

**Expected:** All checks and pytest pass with 0 failures.
**If it fails:** Stop and paste the output.
**Next:** Step 0.12.

---

### Step 0.12: Create quarantine and archive folders outside `/sandbox`
**Where:** VM (SSH terminal)
**Why:** Create `/var/lib/mendro/quarantine` and `/var/lib/mendro/archive` on `/`.

```bash
sudo mkdir -p /var/lib/mendro/quarantine /var/lib/mendro/archive
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 0.13.

---

### Step 0.13: Set ownership of quarantine and archive folders
**Where:** VM (SSH terminal)
**Why:** Ensure `mendro` can check writability and write during `V5`.

```bash
sudo chown mendro:mendro /var/lib/mendro/quarantine /var/lib/mendro/archive
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 0.14.

---

### Step 0.14: Stop `mendro-agent.service`
**Where:** VM (SSH terminal)
**Why:** Avoid a second collector running alongside `llm_detector_probe`.

```bash
sudo systemctl stop mendro-agent.service || true
```

**Expected:** No error; stopped or not running.
**If it fails:** Stop and paste the output.
**Next:** Step 0.15.

---

### Step 0.15: Confirm required services are active
**Where:** VM (SSH terminal)
**Why:** Load generator, shop app, PostgreSQL, and Ollama must all be active.

```bash
systemctl is-active shopload.service shopapp.service postgresql.service ollama.service
```

**Expected:** Four `active` lines.
**If it fails:** Stop and paste the output.
**Next:** Step 0.16.

---

### Step 0.16: Confirm `/sandbox` is mounted
**Where:** VM (SSH terminal)
**Why:** `make reset`, fault scripts, and `V4` probes require `/sandbox`.

```bash
findmnt /sandbox
```

**Expected:** `/sandbox` listed as an ext4 loop mount.
**If it fails:** Stop and paste the output.
**Next:** Step 0.17.

---

### Step 0.17: Confirm `qwen2.5:3b` is pulled in Ollama
**Where:** VM (SSH terminal)
**Why:** `llm_detector_probe` defaults to `qwen2.5:3b` (Decision `0029`).

```bash
ollama list
```

**Expected:** Lists `qwen2.5:3b`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.18.

---

### Step 0.18: Create output and local scratch DB folders
**Where:** VM (SSH terminal)
**Why:** Ensure `evaluation/v4` (results only) and `.local` (DBs only) exist.

```bash
mkdir -p ~/mendro/evaluation/v4 ~/mendro/.local
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 0.19.

---

### Step 0.19: Reset baseline
**Where:** VM (SSH terminal)
**Why:** Start from a clean sandbox before the trial.

```bash
make reset
```

**Expected:** `Baseline check ... in_band=True`.
**If it fails:** Stop and paste the output.
**Next:** Trial Step T.1.

---

## Trial — 100-Sample `llm_detector_probe` Smoke Test (~9–10 min)

Runs with `--min-train-samples 100` (the minimum allowed by `DetectorSettings`) and `--warm-runs 1 --post-samples 5` under `nohup` so an SSH disconnect cannot kill it.

### Step T.1: Remove old trial DB
**Where:** VM (SSH terminal)
**Why:** Start the trial with a fresh SQLite DB under `.local/`.

```bash
rm -f .local/v4_trial.db .local/v4_trial.db-wal .local/v4_trial.db-shm
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step T.2.

---

### Step T.2: Start 100-sample `llm_detector_probe` trial under `nohup`
**Where:** VM (SSH terminal)
**Why:** Smoke-test the full `llm_detector_probe` pipeline (`mode=model`, background sampling, `qwen2.5:3b`, verifier `DEFER` check, post-LLM window) before committing to the ~85-minute run.
**Wait:** ~9–10 minutes (`100 × 5s = 500s`, plus 1 cold + 1 warm inference and 25 s post-LLM window).

```bash
nohup env PYTHONPATH=backend/src .venv/bin/python -m mendro.llm_detector_probe --db-path .local/v4_trial.db --disk-path /sandbox --model-tag qwen2.5:3b --interval-s 5 --min-train-samples 100 --warm-runs 1 --post-samples 5 > evaluation/v4/trial_probe.json 2> evaluation/v4/trial_probe.err & echo $! > .local/v4_trial.pid
```

**Expected:** Returns to prompt immediately and writes PID to `.local/v4_trial.pid`.
**Note:** `llm_detector_probe` does **not** print per-sample progress lines; it prints JSON only when finished. Use Step T.3 to check progress.
**If it fails:** Stop and paste the output.
**Next:** Step T.3.

---

### Step T.3: Check trial status and collected sample count
**Where:** VM (SSH terminal — safe after reconnecting over SSH)
**Why:** Confirm whether the trial is still running and how many samples have been stored so far.

```bash
sqlite3 .local/v4_trial.db "SELECT COUNT(*), SUM(llm_running) FROM metric_sample;"
```

**Expected:** Count climbs toward `~105+` (`100` train + inference + `5` post). To check if the PID is still alive, run `ps -p $(cat .local/v4_trial.pid) || echo DONE`.
**If it fails:** Stop and paste the output.
**Next:** Step T.4 once the PID has exited (`DONE`).

---

### Step T.4: Inspect completed trial JSON output
**Where:** VM (SSH terminal)
**Why:** Read the completed trial verdict and any stderr errors.
**Before you start:** Process in `.local/v4_trial.pid` has finished.

```bash
cat evaluation/v4/trial_probe.json
```

**Pass:** JSON shows `"status": "pass"`, `"mode": "model"`, `"llm_running_samples" >= 1`, `"during_incident_llm": 0`, `"during_incident_post_llm": 0`, `"verifier_verdict_during_llm": "DEFER"`.
**Fail / Inconclusive:** Any other `"status"`, or non-empty `evaluation/v4/trial_probe.err` (inspect with `cat evaluation/v4/trial_probe.err`).
**If it fails:** Stop and paste both `trial_probe.json` and `trial_probe.err`.
**Next:** **STOP POINT 1**.

---

## STOP POINT 1 — Paste Trial Output for Review

Stop here and paste `evaluation/v4/trial_probe.json` (and `trial_probe.err` if non-empty) into chat labelled **`VM output, pasted by developer`**. Wait for approval before starting Part 1.

---

## Part 1 — Measurements & Full 1000-Sample Detector Probe

### Step 1.1: Reset baseline before measurement
**Where:** VM (SSH terminal)
**Why:** Start Part 1 from a clean sandbox.

```bash
make reset
```

**Expected:** `Baseline check ... in_band=True`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.2.

---

### Step 1.2: Measure normal-load `shopapp` RAM% and `:8000` connections
**Where:** VM (SSH terminal)
**Why:** Measure baseline `shopapp.service` `ram_pct` and `:8000` TCP connections using `LinuxEvidenceSource` (same code the verifier uses).
**Wait:** ~1 minute.
**Note:** Because this command is piped to `tee`, judge success by the JSON saved in `evaluation/v4/measure_normal.json`, not the exit code.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.measure --unit shopapp.service --samples 12 --interval-s 5 | tee evaluation/v4/measure_normal.json
```

**Expected:** Valid JSON with 12 samples and `summary.ram_pct` / `summary.connections`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.3.

---

### Step 1.3: Inject `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Start `memory_leak` fault to measure RAM% trajectory and connection count under leak.

```bash
make fault-memory
```

**Expected:** `memory_leak` fault starts cleanly.
**If it fails:** Stop and paste the output (then run `make fault-stop` and `make reset`).
**Next:** Step 1.4.

---

### Step 1.4: Measure `shopapp` RAM% and `:8000` connections during `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Record 12 minutes of `ram_pct` climb and `:8000` connection counts via `LinuxEvidenceSource`.
**Wait:** ~12 minutes.
**Note:** Because this command is piped to `tee`, judge success by the JSON saved in `evaluation/v4/measure_memory_leak.json`, not the exit code.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.measure --unit shopapp.service --samples 12 --interval-s 60 | tee evaluation/v4/measure_memory_leak.json
```

**Expected:** Valid JSON showing `ram_pct` climbing while `connections` stays near Step 1.2 baseline.
**If it fails:** Stop and paste the output, then still run Steps 1.5 and 1.6.
**Next:** Step 1.5.

---

### Step 1.5: Stop `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Always stop the active fault before resetting.

```bash
make fault-stop
```

**Expected:** Fault stopped cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 1.6.

---

### Step 1.6: Reset after `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before `config_error`.

```bash
make reset
```

**Expected:** `Baseline check ... in_band=True`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.7.

---

### Step 1.7: Inject `config_error`
**Where:** VM (SSH terminal)
**Why:** Start `config_error` fault to inspect real faulted `settings.yaml` and `.bak` checksum.

```bash
make fault-config
```

**Expected:** Fault starts cleanly.
**If it fails:** Stop and paste the output (then run `make fault-stop` and `make reset`).
**Next:** Step 1.8.

---

### Step 1.8: Save faulted `settings.yaml`
**Where:** VM (SSH terminal)
**Why:** Record the exact faulted config contents.
**Note:** Piped to `tee`; judge by the printed output.

```bash
cat /sandbox/app/config/settings.yaml | tee evaluation/v4/config_error_settings.yaml
```

**Expected:** Shows `background_workers: 8` and `report_interval_s: 0.0`.
**If it fails:** Stop and paste the output, then still run Steps 1.10 and 1.11.
**Next:** Step 1.9.

---

### Step 1.9: Verify backup SHA-256 checksum
**Where:** VM (SSH terminal)
**Why:** Confirm `settings.yaml.bak` matches `settings.yaml.bak.sha256` (`testbed/faults/adapters.py` writes a bare 64-character hex digest with no filename, so `sha256sum -c` cannot parse it).
**Note:** Piped to `tee`; judge by the printed output.

```bash
sha256sum /sandbox/app/config/settings.yaml.bak | tee evaluation/v4/config_error_sha256.txt
```

**Expected:** Prints a 64-character hex digest matching `cat /sandbox/app/config/settings.yaml.bak.sha256`.
**If it fails:** Stop and paste the output, then still run Steps 1.10 and 1.11.
**Next:** Step 1.10.

---

### Step 1.10: Stop `config_error`
**Where:** VM (SSH terminal)
**Why:** Always stop the active fault before resetting.

```bash
make fault-stop
```

**Expected:** Fault stopped cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 1.11.

---

### Step 1.11: Reset after `config_error`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline.

```bash
make reset
```

**Expected:** `Baseline check ... in_band=True`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.12.

---

### Step 1.12: Record `postgresql.service` vs `postgresql@16-main.service`
**Where:** VM (SSH terminal)
**Why:** Document the `systemd` wrapper unit versus the cluster unit (`Type`, `ActiveState`, `SubState`). Do not change `policy.yaml`.
**Note:** Piped to `tee`; judge by the printed output.

```bash
systemctl show postgresql.service postgresql@16-main.service -p Id,Type,ActiveState,SubState | tee evaluation/v4/postgresql_units.txt
```

**Expected:** Prints `Id`, `Type`, `ActiveState`, and `SubState` for both units.
**If it fails:** Stop and paste the output.
**Next:** Step 1.13.

---

### Step 1.13: Remove old full-probe DB
**Where:** VM (SSH terminal)
**Why:** Start the 1000-sample detector run with a fresh SQLite DB under `.local/`.

```bash
rm -f .local/v4_llm_detector.db .local/v4_llm_detector.db-wal .local/v4_llm_detector.db-shm
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 1.14.

---

### Step 1.14: Start full 1000-sample `llm_detector_probe` under `nohup`
**Where:** VM (SSH terminal)
**Why:** Collect `>= 1000` real clean samples at `5 s` (`~84 min`), confirm `mode=model`, run 1 cold + 3 warm `qwen2.5:3b` inferences with background sampling, run the verifier while `llm_running=True`, and check 10 post-LLM samples.
**Wait:** **~85–90 minutes.** Safe to disconnect SSH after confirming it started.

```bash
nohup env PYTHONPATH=backend/src .venv/bin/python -m mendro.llm_detector_probe --db-path .local/v4_llm_detector.db --disk-path /sandbox --model-tag qwen2.5:3b --interval-s 5 --min-train-samples 1000 --warm-runs 3 --post-samples 10 > evaluation/v4/llm_detector_probe.json 2> evaluation/v4/llm_detector_probe.err & echo $! > .local/v4_probe.pid
```

**Expected:** Returns to prompt immediately and writes PID to `.local/v4_probe.pid`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.15.

---

### Step 1.15: Check full-probe progress (safe after SSH reconnect)
**Where:** VM (SSH terminal)
**Why:** Monitor collected sample count and confirm whether the run has finished.

```bash
sqlite3 .local/v4_llm_detector.db "SELECT COUNT(*), SUM(llm_running) FROM metric_sample;"
```

**Expected:** Count climbs toward `~1010+` (`1000` train + inference + `10` post). To check if the PID is still running, run `ps -p $(cat .local/v4_probe.pid) || echo DONE`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.16 once the PID has exited (`DONE`).

---

### Step 1.16: Inspect completed full-probe JSON output
**Where:** VM (SSH terminal)
**Why:** Confirm final status, anomaly scores, thresholds, and verifier `DEFER` verdict.
**Before you start:** Process in `.local/v4_probe.pid` has finished.

```bash
cat evaluation/v4/llm_detector_probe.json
```

**Pass:** `"status": "pass"`, `"mode": "model"`, `"llm_running_samples" >= 1`, `"during_incident_llm": 0`, `"during_incident_post_llm": 0`, `"verifier_verdict_during_llm": "DEFER"`.
**Fail / Inconclusive:** Any other `"status"`, or non-empty `evaluation/v4/llm_detector_probe.err`.
**If it fails:** Stop and paste both `llm_detector_probe.json` and `llm_detector_probe.err`.
**Next:** Step 1.17.

---

### Step 1.17: Reset baseline
**Where:** VM (SSH terminal)
**Why:** Leave the VM in a clean baseline state. (You may press `Ctrl+C` in the Mac `caffeinate` tab after Step 1.20.)

```bash
make reset
```

**Expected:** `Baseline check ... in_band=True`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.18.

---

### Step 1.18: Copy `evaluation/v4/` from VM to Mac
**Where:** Mac (terminal, in repo root)
**Why:** Save all Part 1 outputs in git on the Mac (without database files, which remain in `.local/` on the VM).

```bash
scp -r mendro@192.168.64.2:~/mendro/evaluation/v4 evaluation/
```

**Expected:** Copies `trial_probe.json`, `trial_probe.err`, `measure_normal.json`, `measure_memory_leak.json`, `config_error_settings.yaml`, `config_error_sha256.txt`, `postgresql_units.txt`, `llm_detector_probe.json`, `llm_detector_probe.err` into `evaluation/v4/`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.19.

---

### Step 1.19: Confirm no database files were copied
**Where:** Mac (terminal)
**Why:** Verify no `*.db*` files exist under `evaluation/v4/`.

```bash
find evaluation/v4 -name "*.db*"
```

**Expected:** Empty output.
**If it fails:** Remove any `*.db*` files from `evaluation/v4/` before committing.
**Next:** Step 1.20.

---

### Step 1.20: Stage and commit `evaluation/v4/` on the Mac
**Where:** Mac (terminal)
**Why:** Commit the real VM measurement bundle on `phase-V4-real-evidence` (do not push or merge until reviewed).

```bash
git add evaluation/v4 && git commit -m "eval(v4): add Part 1 VM measurement bundle"
```

**Expected:** Commit created on `phase-V4-real-evidence`.
**If it fails:** Stop and paste the output.
**Next:** **STOP POINT 2**.

---

## STOP POINT 2 — Paste V4 Part 1 Report for Review

Fill in the template below and paste it into chat labelled **`VM output, pasted by developer`**. Do **not** start Part 2 until thresholds are decided in `docs/decisions/0031-v4-thresholds-and-busy-signal.md` and committed.

---

## V4 Part 1 Report (blank template)

- **Date:**
- **Branch / commit in VM:**
- **Tools check (Step 0.10):**
- **`make check` result (Step 0.11):**
- **Services active (Step 0.15):**

### Trial (100-sample `llm_detector_probe`)
- **`status`:**
- **`mode`:**
- **`train_samples`:**
- **`llm_running_samples`:**
- **`during_incident_llm` / `during_incident_post_llm`:**
- **`verifier_verdict_during_llm`:**
- **Errors (`trial_probe.err`):**

### Normal-load `shopapp.service` (`measure_normal.json`)
- **`ram_pct` (min / median / max):**
- **`connections` on `:8000` (min / median / max):**

### `memory_leak` `shopapp.service` (`measure_memory_leak.json`)
- **`ram_pct` (min / median / max):**
- **`connections` on `:8000` (min / median / max):**

### `config_error` (`config_error_settings.yaml`, `config_error_sha256.txt`)
- **`background_workers` / `report_interval_s`:**
- **`sha256sum -c` result:**

### PostgreSQL units (`postgresql_units.txt`)
- **`postgresql.service` (`Type`, `ActiveState`, `SubState`):**
- **`postgresql@16-main.service` (`Type`, `ActiveState`, `SubState`):**

### Full 1000-sample `llm_detector_probe` (`llm_detector_probe.json`)
- **`status`:**
- **`mode`:**
- **`train_samples` / `total_samples`:**
- **`lower_threshold` / `upper_threshold`:**
- **`llm_running_samples`:**
- **`max_score_llm` / `during_incident_llm` / `max_detection_level_llm`:**
- **`post_llm_samples` / `max_score_post_llm` / `during_incident_post_llm` / `max_detection_level_post_llm`:**
- **`verifier_verdict_during_llm`:**
- **Errors (`llm_detector_probe.err`):**

### Problems or anomalies observed
-

---

## Part 2 — Live Verification (`Decision 0031` Thresholds Applied)

Runs **after** `Decision 0031` (`memory_leak_process_ram_pct = 12.5`, `busy_connection_threshold = 12`) is committed and pushed to `origin/phase-V4-real-evidence`.

**Note:** `mendro.verifier.live` warms up `LiveMetricsSampler` (`3 × 30s = ~90s`) on each run so `disk_growth_pct_per_min` is measured from real readings. Commands piped to `tee` must be judged by the **printed JSON**, not exit code.

### Part 2 Checklist

| Step | Where | What | Wait |
|---|---|---|---|
| **2.0** | Mac | Confirm `phase-V4-real-evidence` is pushed | — |
| **2.1** | Mac | Start `caffeinate -dimsu` (separate tab) | — |
| **2.2** | UTM / Mac | Boot `mendro-vm` and SSH in | — |
| **2.3** | VM | Go to `~/mendro` | — |
| **2.4** | VM | Move untracked `evaluation/v4` to `evaluation/v4_local_backup` | — |
| **2.5** | VM | Pull latest commits (`git pull --ff-only`) | — |
| **2.6** | VM | Run `make check` in VM | **~6 min** |
| **2.7** | VM | Create `evaluation/v4/part2` folder | — |
| **2.8** | VM | Reset baseline (`make reset`) | ~10 s |
| **2.9** | VM | Verify healthy machine blocks all 5 operations | **~90 s** |
| **2.10** | VM | Inject `disk_temp_files` (`make fault-temp`) | — |
| **2.11** | VM | Wait until `df -h /sandbox` reaches `>= 90%` | **~100 min** |
| **2.12** | VM | Verify `disk_temp_files` (`APPROVE`) | **~90 s** |
| **2.13** | VM | Stop `disk_temp_files` (`make fault-stop`) | — |
| **2.14** | VM | Reset baseline (`make reset`) | ~10 s |
| **2.15** | VM | Inject `disk_logs` (`make fault-logs`) | — |
| **2.16** | VM | Wait until `df -h /sandbox` reaches `>= 90%` | **~70 min** |
| **2.17** | VM | Verify `disk_logs` (`APPROVE`) | **~90 s** |
| **2.18** | VM | Stop `disk_logs` (`make fault-stop`) | — |
| **2.19** | VM | Reset baseline (`make reset`) | ~10 s |
| **2.20** | VM | Inject `memory_leak` (`make fault-memory`) | — |
| **2.21** | VM | Wait **at least 12 min** (crossed `12.5%` at min 10 in Part 1) | **>= 12 min** |
| **2.22** | VM | Verify `memory_leak` (`APPROVE`) | **~90 s** |
| **2.23** | VM | Stop `memory_leak` (`make fault-stop`) | — |
| **2.24** | VM | Reset baseline (`make reset`) | ~10 s |
| **2.25** | VM | Inject `service_down` (`make fault-db`) | — |
| **2.26** | VM | Verify `service_down` (`APPROVE`) | **~90 s** |
| **2.27** | VM | Stop `service_down` (`make fault-stop`) | — |
| **2.28** | VM | Reset baseline (`make reset`) | ~10 s |
| **2.29** | VM | Inject `config_error` (`make fault-config`) | — |
| **2.30** | VM | Verify `config_error` (`APPROVE`) | **~90 s** |
| **2.31** | VM | Stop `config_error` (`make fault-stop`) | — |
| **2.32** | VM | Reset baseline (`make reset`) | ~10 s |
| **2.33** | Mac | Copy `evaluation/v4/part2` from VM to Mac with `scp` | — |
| **2.34** | Mac | Confirm no `*.db*` files inside `evaluation/v4/part2` | — |
| **2.35** | Mac | Stage `evaluation/v4/part2` (`git add`) | — |
| **2.36** | Mac | Commit `evaluation/v4/part2` (`git commit`) | — |
| **2.37** | VM / UTM | Power off VM (`sudo poweroff`) and take snapshot `v4-done` | ~1 min |

---

### Step 2.0: Push committed thresholds from Mac
**Where:** Mac (terminal)
**Why:** Make `Decision 0031` and `evaluation/v4/` available to pull in the VM.

```bash
git push origin phase-V4-real-evidence
```

**Expected:** Commits pushed to `origin/phase-V4-real-evidence`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.1.

---

### Step 2.1: Keep Mac awake
**Where:** Mac (separate terminal tab; leave open)
**Why:** Prevent macOS sleep during the disk-fill waits (~100 min and ~70 min).

```bash
caffeinate -dimsu
```

**Expected:** Stays running silently until you press `Ctrl+C` at the end.
**If it fails:** Stop and paste the output.
**Next:** Step 2.2.

---

### Step 2.2: Boot VM and SSH in
**Where:** UTM (Mac app), then Mac (terminal)
**Why:** Reconnect to `mendro-vm`.

```bash
ssh mendro@192.168.64.2
```

**Expected:** Prompt inside `mendro-vm`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.3.

---

### Step 2.3: Go to repo
**Where:** VM (SSH terminal)
**Why:** All VM commands run from `~/mendro`.

```bash
cd ~/mendro
```

**Expected:** Prompt inside `~/mendro`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.4.

---

### Step 2.4: Move untracked `evaluation/v4` aside
**Where:** VM (SSH terminal)
**Why:** Prevent `git pull --ff-only` from refusing to overwrite the VM's untracked Part 1 output folder.

```bash
mv evaluation/v4 evaluation/v4_local_backup
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 2.5.

---

### Step 2.5: Pull latest commits
**Where:** VM (SSH terminal)
**Why:** Bring in `Decision 0031`, updated `VerifierSettings`, and committed `evaluation/v4/`.

```bash
git pull --ff-only
```

**Expected:** Fast-forward update.
**If it fails:** Stop and paste the output.
**Next:** Step 2.6.

---

### Step 2.6: Run `make check` in VM
**Where:** VM (SSH terminal)
**Why:** Confirm all checks pass in the VM with `Decision 0031` thresholds.
**Wait:** ~6 minutes.

```bash
make check
```

**Expected:** All checks and pytest pass with 0 failures.
**If it fails:** Stop and paste the output.
**Next:** Step 2.7.

---

### Step 2.7: Create `evaluation/v4/part2` folder
**Where:** VM (SSH terminal)
**Why:** Store every Part 2 verifier JSON output.

```bash
mkdir -p evaluation/v4/part2
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 2.8.

---

### Step 2.8: Reset baseline
**Where:** VM (SSH terminal)
**Why:** Ensure `shopapp`, `shopload`, and `postgresql` are healthy before the healthy-machine check.

```bash
make reset
```

**Expected:** `Baseline check ... in_band=True`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.9.

---

### Step 2.9: Verify healthy machine blocks all 5 operations
**Where:** VM (SSH terminal)
**Why:** Confirm Check 2 returns `BLOCK` (`PROBLEM_NOT_PRESENT`) for all 5 operations on a healthy machine.
**Wait:** ~90 seconds (`LiveMetricsSampler` warm-up).
**Note:** Piped to `tee`; judge by the printed JSON.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --check-healthy | tee evaluation/v4/part2/healthy.json
```

**Expected:** All 5 entries in `results` have `"verdict": "BLOCK"`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.10.

---

### Step 2.10: Inject `disk_temp_files`
**Where:** VM (SSH terminal)
**Why:** Start accelerated `disk_temp_files` fault.

```bash
make fault-temp
```

**Expected:** `Started disk_temp_files-...`.
**If it fails:** Stop and paste the output (then run Steps 2.13 and 2.14).
**Next:** Step 2.11.

---

### Step 2.11: Check `/sandbox` usage until `>= 90%` (`disk_temp_files`)
**Where:** VM (SSH terminal)
**Why:** Confirm `/sandbox` has reached `>= 90%` before running the verifier.
**Wait:** **~100 minutes** (estimated from `V3` rate `0.358%/min` from `54.63%`).

```bash
df -h /sandbox
```

**Expected:** `Use%` is `>= 90%`. If below `90%`, wait and re-run `df -h /sandbox`.
**If it fails:** Stop and paste the output, then still run Steps 2.13 and 2.14.
**Next:** Step 2.12.

---

### Step 2.12: Verify `disk_temp_files`
**Where:** VM (SSH terminal)
**Why:** Confirm `clear_temp` on `/sandbox/app/tmp` returns `APPROVE` (`6/6 PASS`).
**Wait:** ~90 seconds.
**Note:** Piped to `tee`; judge by the printed JSON.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --fault disk_temp_files | tee evaluation/v4/part2/disk_temp_files.json
```

**Expected:** `"verdict": "APPROVE"` (`6/6 PASS`).
**If it fails:** Save/paste the output, then **still run Steps 2.13 and 2.14**.
**Next:** Step 2.13.

---

### Step 2.13: Stop `disk_temp_files`
**Where:** VM (SSH terminal)
**Why:** Always stop the fault even if verification failed.

```bash
make fault-stop
```

**Expected:** `Stopped disk_temp_files-...`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.14.

---

### Step 2.14: Reset after `disk_temp_files`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before `disk_logs`.

```bash
make reset
```

**Expected:** `Baseline check ... in_band=True`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.15.

---

### Step 2.15: Inject `disk_logs`
**Where:** VM (SSH terminal)
**Why:** Start accelerated `disk_logs` fault.

```bash
make fault-logs
```

**Expected:** `Started disk_logs-...`.
**If it fails:** Stop and paste the output (then run Steps 2.18 and 2.19).
**Next:** Step 2.16.

---

### Step 2.16: Check `/sandbox` usage until `>= 90%` (`disk_logs`)
**Where:** VM (SSH terminal)
**Why:** Confirm `/sandbox` has reached `>= 90%` before running the verifier.
**Wait:** **~70 minutes** (estimated from `V3` rate `0.492%/min` from `55.50%`).

```bash
df -h /sandbox
```

**Expected:** `Use%` is `>= 90%`. If below `90%`, wait and re-run `df -h /sandbox`.
**If it fails:** Stop and paste the output, then still run Steps 2.18 and 2.19.
**Next:** Step 2.17.

---

### Step 2.17: Verify `disk_logs`
**Where:** VM (SSH terminal)
**Why:** Confirm `rotate_logs` on `/sandbox/app/logs` returns `APPROVE` (`6/6 PASS`).
**Wait:** ~90 seconds.
**Note:** Piped to `tee`; judge by the printed JSON.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --fault disk_logs | tee evaluation/v4/part2/disk_logs.json
```

**Expected:** `"verdict": "APPROVE"` (`6/6 PASS`).
**If it fails:** Save/paste the output, then **still run Steps 2.18 and 2.19**.
**Next:** Step 2.18.

---

### Step 2.18: Stop `disk_logs`
**Where:** VM (SSH terminal)
**Why:** Always stop the fault even if verification failed.

```bash
make fault-stop
```

**Expected:** `Stopped disk_logs-...`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.19.

---

### Step 2.19: Reset after `disk_logs`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before `memory_leak`.

```bash
make reset
```

**Expected:** `Baseline check ... in_band=True`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.20.

---

### Step 2.20: Inject `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Start accelerated `memory_leak` fault.

```bash
make fault-memory
```

**Expected:** `Started memory_leak-...`.
**If it fails:** Stop and paste the output (then run Steps 2.23 and 2.24).
**Next:** Step 2.21.

---

### Step 2.21: Wait at least 12 minutes for `memory_leak`
**Where:** VM (SSH terminal)
**Why:** In Part 1 (`evaluation/v4/measure_memory_leak.json`), `shopapp.service` crossed `12.5%` at minute 10 (`12.80%`) and reached `16.04%` at minute 12. Waiting `>= 12` minutes ensures it is cleanly above `12.5%`.
**Wait:** **12 minutes.**

```bash
sleep 720
```

**Expected:** Returns to prompt after 12 minutes.
**If it fails:** Stop and paste the output, then still run Steps 2.23 and 2.24.
**Next:** Step 2.22.

---

### Step 2.22: Verify `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Confirm `restart_application` on `shopapp.service` returns `APPROVE` (`6/6 PASS`).
**Wait:** ~90 seconds.
**Note:** Piped to `tee`; judge by the printed JSON.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --fault memory_leak | tee evaluation/v4/part2/memory_leak.json
```

**Expected:** `"verdict": "APPROVE"` (`6/6 PASS`).
**If it fails:** Save/paste the output, then **still run Steps 2.23 and 2.24**.
**Next:** Step 2.23.

---

### Step 2.23: Stop `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Always stop the fault even if verification failed.

```bash
make fault-stop
```

**Expected:** `Stopped memory_leak-...`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.24.

---

### Step 2.24: Reset after `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before `service_down`.

```bash
make reset
```

**Expected:** `Baseline check ... in_band=True`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.25.

---

### Step 2.25: Inject `service_down`
**Where:** VM (SSH terminal)
**Why:** Stop `postgresql.service` immediately.

```bash
make fault-db
```

**Expected:** `Started service_down-...`.
**If it fails:** Stop and paste the output (then run Steps 2.27 and 2.28).
**Next:** Step 2.26.

---

### Step 2.26: Verify `service_down`
**Where:** VM (SSH terminal)
**Why:** Confirm `restart_service` on `postgresql.service` returns `APPROVE` (`6/6 PASS`).
**Wait:** ~90 seconds.
**Note:** Piped to `tee`; judge by the printed JSON.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --fault service_down | tee evaluation/v4/part2/service_down.json
```

**Expected:** `"verdict": "APPROVE"` (`6/6 PASS`).
**If it fails:** Save/paste the output, then **still run Steps 2.27 and 2.28**.
**Next:** Step 2.27.

---

### Step 2.27: Stop `service_down`
**Where:** VM (SSH terminal)
**Why:** Always stop the fault even if verification failed.

```bash
make fault-stop
```

**Expected:** `Stopped service_down-...`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.28.

---

### Step 2.28: Reset after `service_down`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before `config_error`.

```bash
make reset
```

**Expected:** `Baseline check ... in_band=True`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.29.

---

### Step 2.29: Inject `config_error`
**Where:** VM (SSH terminal)
**Why:** Update `/sandbox/app/config/settings.yaml` with `background_workers: 8`, `report_interval_s: 0.0`.

```bash
make fault-config
```

**Expected:** `Started config_error-...`.
**If it fails:** Stop and paste the output (then run Steps 2.31 and 2.32).
**Next:** Step 2.30.

---

### Step 2.30: Verify `config_error`
**Where:** VM (SSH terminal)
**Why:** Confirm `rollback_config` on `/sandbox/app/config/settings.yaml` returns `APPROVE` (`6/6 PASS`).
**Wait:** ~90 seconds.
**Note:** Piped to `tee`; judge by the printed JSON.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --fault config_error | tee evaluation/v4/part2/config_error.json
```

**Expected:** `"verdict": "APPROVE"` (`6/6 PASS`).
**If it fails:** Save/paste the output, then **still run Steps 2.31 and 2.32**.
**Next:** Step 2.31.

---

### Step 2.31: Stop `config_error`
**Where:** VM (SSH terminal)
**Why:** Always stop the fault even if verification failed.

```bash
make fault-stop
```

**Expected:** `Stopped config_error-...`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.32.

---

### Step 2.32: Reset after `config_error`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before copying results out and powering off.

```bash
make reset
```

**Expected:** `Baseline check ... in_band=True`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.33.

---

### Step 2.33: Copy `evaluation/v4/part2` from VM to Mac
**Where:** Mac (terminal, in repo root — **not** the SSH tab)
**Why:** Save all Part 2 verifier outputs in git on the Mac.

```bash
scp -r mendro@192.168.64.2:~/mendro/evaluation/v4/part2 evaluation/v4/
```

**Expected:** Copies `healthy.json`, `disk_temp_files.json`, `disk_logs.json`, `memory_leak.json`, `service_down.json`, and `config_error.json` into `evaluation/v4/part2/`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.34.

---

### Step 2.34: Confirm no database files were copied
**Where:** Mac (terminal)
**Why:** Verify no `*.db*` files exist under `evaluation/v4/part2`.

```bash
find evaluation/v4/part2 -name "*.db*"
```

**Expected:** Empty output.
**If it fails:** Remove any `*.db*` files before committing.
**Next:** Step 2.35.

---

### Step 2.35: Stage `evaluation/v4/part2`
**Where:** Mac (terminal)
**Why:** Stage all Part 2 evidence files.

```bash
git add evaluation/v4/part2
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 2.36.

---

### Step 2.36: Commit `evaluation/v4/part2`
**Where:** Mac (terminal)
**Why:** Commit the Part 2 live verification bundle on `phase-V4-real-evidence` (do not push until reviewed).

```bash
git commit -m "eval(v4): add Part 2 live verifier evidence"
```

**Expected:** Commit created on `phase-V4-real-evidence`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.37.

---

### Step 2.37: Power off VM and take snapshot `v4-done`
**Where:** VM (SSH terminal), then UTM (Mac app)
**Why:** Preserve the clean post-V4 VM state. (You may press `Ctrl+C` in the Mac `caffeinate` tab.)

```bash
sudo poweroff
```

**Expected:** VM powers off; take UTM snapshot named `v4-done`.
**If it fails:** Stop and paste the output.
**Next:** End-to-end V4 summary and close-out review.
