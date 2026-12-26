# V3 VM Runbook — Live Planning (UTM/QEMU VM)

Simple numbered copy-paste checklist for a non-expert. **One command per code block.**

**Rules (read first):**
- Run commands in the VM unless a step says **Where: Mac**.
- Do **not** run `make fault-*`, `make reset`, `make sandbox`, or `make signature-check` on the Mac.
- Do **not** execute any FixPlan. V3 records plans only.
- If anything looks wrong, stop that fault with `make fault-stop`, then `make reset`.
- Copy outputs back to chat and label them **`VM output, pasted by developer`**.
- Snapshots are taken in the **UTM app** on the Mac (not multipass). Power off the VM before taking a UTM snapshot unless the step says otherwise.

**Real names/flags verified (from repo):**
- VM: `mendro-vm` (UTM/QEMU), SSH: `ssh mendro@192.168.64.2` (adjust only if your VM IP differs).
- Agent runner: `python -m mendro.run` (`backend/src/mendro/run.py`). Real flags: `--db-path`, `--disk-path`, `--interval-s`, `--policy`, `--log-level`, `--heartbeat-s`.
- DB table: `metric_sample` in SQLite DB.
- Policy scope roots: `/sandbox/app/tmp`, `/sandbox/app/logs`, `shopapp.service`, `postgresql.service`, `/sandbox/app/config`.
- Fault make targets (real): `make fault-temp`, `make fault-logs`, `make fault-memory`, `make fault-db`, `make fault-config`, `make fault-stop`, `make reset`.
- Fault CLI real duration flag: `python -m testbed.faults <fault> run --mode accelerated --duration-s <N>` (real `--duration-s`, range 1..3600; no `--max-duration` flag exists).
- Model tags: `qwen2.5:7b` (primary), `qwen2.5:3b` (pre-chosen 3-4B fallback), `nomic-embed-text` (embedding).

**H4 same-process rule:** `llm_running` is an in-process `threading.Event` (`LLMFlagProvider`). The H4 probe starts its own collector in the same process (shared flag) and writes to a scratch DB passed by `--db-path`. Do not point `--db-path` at `/var/lib/mendro/mendro.db`.

**Tracker warm-up:** the first usable folder-growth/process-memory rate appears about 60 s after start (needs >=2 samples), so `unknown` in the first minute is expected. H3 live planning does a warm-up by default (`--warmup-samples 2 --warmup-interval-s 30`, about 60 s total).

---

## One-Page Checklist (in order)

| Step | Where | What | Wait |
|---|---|---|---|
| **M.1–M.2** | Mac | Check branch, push `phase-V3-live-planning` to GitHub | — |
| **0.1–0.2** | Mac / UTM | Check Mac disk; power off VM, take snapshot `before-v3` | ~1 min |
| **0.3–0.11** | VM | Boot/SSH, check disk/`cgroup2fs`/`sqlite3`/services/`/sandbox`/`.venv`, pull branch, `make check` | **~6 min** (`make check`) |
| **1.1–1.10** | VM / UTM | Review & install Ollama, check loopback `11434`, pull `7b`+`3b`+`nomic-embed-text`, power off & snapshot `ollama-ready` | **Several min** (model pulls) |
| **2.1–2.7** | VM | Boot/SSH, confirm services & `/sandbox`, prep `.local/` & `evaluation/v3/`, run `mendro.run` baseline, check DB | **10 min** (baseline) |
| **STOP 1** | Mac / Chat | **Paste Part 2 outputs for review before continuing** | — |
| **3.0–3.4** | VM | Pre-checks, `make reset`, clean `h4_nofault.db`, run H4 no-fault probe, check `llm_running=1` rows | Cold + 3 warm runs |
| **4.0–4.4** | VM | `make reset`, `fault-temp`, check `df -h`, `planners.live` (`disk_temp_files`), `fault-stop && reset` | Up to 5m + ~60s |
| **4.5–4.8** | VM | `fault-logs`, check `df -h`, `planners.live` (`disk_logs`), `fault-stop && reset` | Up to 5m + ~60s |
| **4.9–4.12** | VM | `fault-memory` -> **`planners.live` (`memory_leak`) immediately** -> `free -m` -> `fault-stop && reset` | **~11 min** (warmup) |
| **4.13–4.16** | VM | `fault-db`, check `postgresql`, `planners.live` (`service_down`), `fault-stop && reset` | ~60s |
| **4.17–4.20** | VM | `fault-config`, check `/sandbox/app/config`, `planners.live` (`config_error`), `fault-stop && reset` | ~60s |
| **4.21** | VM | `planners.live` (`unknown`, no fault injected) | ~60s |
| **5.1–5.4** | VM | Confirm rule commit, clean probe DB, `latency_7b` (+ `latency_3b` only if 7B fails `<30s` rule), record decision | Cold + 3 warm runs (×2 if 3B) |
| **6.1–6.21** | VM | Collect Part 6 evidence bundle (`items 1–21`) | — |
| **7.1–7.5** | VM / UTM | `fault-stop`, `make reset`, stop `mendro-agent`, `sudo poweroff`, take snapshot `v3-done` | ~1 min |
| **STOP 2** | Mac / Chat | **Paste Part 6 bundle + filled V3 Report template for review** | — |

---

## Part 0 — Mac Push & VM Prerequisites

### Step M.1 — Confirm local branch and commit on Mac
- **Where:** Mac
- **Why:** Confirm you are pushing the right `phase-V3-live-planning` commit.
- **Command:**
```bash
git status -sb && git rev-parse --short HEAD
```
- **Expected output:** `## phase-V3-live-planning...` and short commit hash (only `.DS_Store` untracked if any).
- **If it fails:** Stop and paste the output to chat.

### Step M.2 — Push `phase-V3-live-planning` from Mac
- **Where:** Mac
- **Why:** The VM pulls from GitHub; unpushed local commits will not be in the VM.
- **Command:**
```bash
git push -u origin phase-V3-live-planning
```
- **Expected output:** Branch pushed to `origin/phase-V3-live-planning`.
- **If it fails:** Stop and paste the output to chat.

### Step 0.1 — Check Mac disk space
- **Where:** Mac
- **Why:** UTM snapshots and VM work need free disk space.
- **Command:**
```bash
df -h /
```
- **Expected output:** Several GB free.
- **If it fails:** Stop and paste the output to chat.

### Step 0.2 — Take a clean UTM snapshot
- **Where:** Mac (UTM app)
- **Why:** Safe rollback point before V3.
- **Command:**
```text
In UTM: power off mendro-vm, then take snapshot named "before-v3".
```
- **Expected output:** Snapshot `before-v3` exists.
- **If it fails:** Stop and paste the output to chat.

### Step 0.3 — Boot VM and SSH in
- **Where:** Mac
- **Why:** All VM steps run over SSH.
- **Command:**
```bash
ssh mendro@192.168.64.2
```
- **Expected output:** Shell prompt inside `mendro-vm`.
- **If it fails:** Stop and paste the output to chat.

### Step 0.4 — Confirm VM disk space
- **Where:** VM
- **Why:** Ollama models and logs need space.
- **Command:**
```bash
df -h /
```
- **Expected output:** At least ~15 GB free recommended before pulling models.
- **If it fails:** Stop and paste the output to chat.

### Step 0.4a — Confirm cgroup v2 filesystem
- **Where:** VM
- **Why:** H1 process/cgroup evidence assumes cgroup v2 layout.
- **Command:**
```bash
stat -fc %T /sys/fs/cgroup
```
- **Expected output:** `cgroup2fs`.
- **If it fails:** Stop and paste the output to chat.

### Step 0.4b — Confirm sqlite3 is installed
- **Where:** VM
- **Why:** Later steps query the local SQLite DB with `sqlite3`.
- **Command:**
```bash
command -v sqlite3
```
- **Expected output:** A path such as `/usr/bin/sqlite3`. Empty output is a FAIL (sqlite3 not installed).
- **If it fails:** Developer runs `sudo apt-get update && sudo apt-get install -y sqlite3`, then repeat this step.

### Step 0.5 — Confirm mendro-agent is stopped
- **Where:** VM
- **Why:** Avoid two collectors writing to the same DB.
- **Command:**
```bash
sudo systemctl stop mendro-agent.service || true
```
- **Expected output:** No error; service stopped or not running.
- **If it fails:** Stop and paste the output to chat.

### Step 0.6 — Confirm baseline services are running
- **Where:** VM
- **Why:** Baseline load, shop app, and PostgreSQL must be active.
- **Command:**
```bash
sudo systemctl is-active shopload.service shopapp.service postgresql.service
```
- **Expected output:** Three `active` lines.
- **If it fails:** Stop and paste the output to chat.

### Step 0.6b — Confirm `/sandbox` is mounted
- **Where:** VM
- **Why:** `make reset`, fault scripts, and `mendro.run` require `/sandbox` to be mounted.
- **Command:**
```bash
findmnt /sandbox
```
- **Expected output:** `/sandbox` listed as a mounted ext4 filesystem.
- **If it fails:** Stop and paste the output to chat.

### Step 0.7 — Go to repo
- **Where:** VM
- **Why:** Commands run from repo root.
- **Command:**
```bash
cd ~/mendro
```
- **Expected output:** Prompt in `~/mendro`.
- **If it fails:** Stop and paste the output to chat.

### Step 0.8 — Fetch and checkout V3 branch
- **Where:** VM
- **Why:** VM must run the V3 branch code/docs.
- **Command:**
```bash
git fetch --all
```
- **Expected output:** Fetch completes.
- **If it fails:** Stop and paste the output to chat.

### Step 0.9 — Checkout the V3 branch
- **Where:** VM
- **Why:** Use the approved V3 branch.
- **Command:**
```bash
git checkout phase-V3-live-planning
```
- **Expected output:** `Switched to branch 'phase-V3-live-planning'` or already on it.
- **If it fails:** Stop and paste the output to chat.

### Step 0.10 — Pull latest V3 branch
- **Where:** VM
- **Why:** Get latest committed docs/harness code.
- **Command:**
```bash
git pull --ff-only
```
- **Expected output:** Up to date / fast-forward.
- **If it fails:** Stop and paste the output to chat. **Push needs developer approval** before remote updates exist.

### Step 0.10b — Confirm `.venv` exists in VM
- **Where:** VM
- **Why:** `make check`, `make reset`, and all `mendro` commands use `.venv/bin/python`.
- **Command:**
```bash
[ -x .venv/bin/python ] && echo VENV_OK || echo VENV_MISSING
```
- **Expected output:** `VENV_OK`. (If `VENV_MISSING`, run `make setup` first and install `testbed/requirements.txt` if needed.)
- **If it fails:** Stop and paste the output to chat.

### Step 0.11 — Run checks in VM
- **Where:** VM
- **Why:** Confirm code is healthy before live runs.
- **Command:**
```bash
make check
```
- **Expected output:** Ends with all tests passing. **Note:** `make check` takes about 6 minutes in the VM.
- **If it fails:** Stop and paste the output to chat.

---

## Part 1 — Install Ollama in the VM (loopback only)

### Step 1.1 — Download Ollama install script for review
- **Where:** VM
- **Why:** Do not pipe an unseen script directly to shell without review.
- **Command:**
```bash
curl -fsSL https://ollama.com/install.sh -o /tmp/ollama-install.sh
```
- **Expected output:** Script saved to `/tmp/ollama-install.sh`.
- **If it fails:** Stop and paste the output to chat.

### Step 1.2 — Review the downloaded script
- **Where:** VM
- **Why:** Developer confirms what will run with sudo.
- **Command:**
```bash
less /tmp/ollama-install.sh
```
- **Expected output:** You can inspect the script; press `q` to exit.
- **If it fails:** Stop and paste the output to chat.

### Step 1.3 — Run the reviewed install script (developer runs; needs sudo)
- **Where:** VM
- **Why:** Install Ollama service locally. This needs full sudo/root privileges; the developer runs it.
- **Command:**
```bash
sudo sh /tmp/ollama-install.sh
```
- **Expected output:** Ollama installs successfully.
- **If it fails:** Stop and paste the output to chat.

### Step 1.4 — Confirm Ollama service is active
- **Where:** VM
- **Why:** Recorder needs local Ollama.
- **Command:**
```bash
systemctl is-active ollama
```
- **Expected output:** `active`
- **If it fails:** Stop and paste the output to chat.

### Step 1.4b — Confirm Ollama version
- **Where:** VM
- **Why:** Record which Ollama build was installed for the evidence bundle.
- **Command:**
```bash
ollama --version
```
- **Expected output:** `ollama version is <version>` line. Empty output is a FAIL.
- **If it fails:** Stop and paste the output to chat.

### Step 1.5 — Loopback-only check
- **Where:** VM
- **Why:** Ollama must not be exposed externally.
- **Command:**
```bash
ss -ltnp | grep 11434 || true
```
- **Expected output:** Listener on `127.0.0.1:11434` or `::1:11434` only; no `0.0.0.0:11434`. **Empty output is a FAIL** (the `|| true` masks the exit code; judge by output).
- **If it fails:** Stop and paste the output to chat.

### Step 1.6 — Pull primary model (`qwen2.5:7b`)
- **Where:** VM
- **Why:** Primary candidate (default `LLMSettings.model_tag`).
- **Command:**
```bash
ollama pull qwen2.5:7b
```
- **Expected output:** Download completes. **Size warning:** several GB.
- **If it fails:** Stop and paste the output to chat.

### Step 1.7 — Pull pre-chosen fallback model (`qwen2.5:3b`)
- **Where:** VM
- **Why:** Fallback is pre-chosen before measurement (V3-D6 rule); do not pick after seeing 7B results.
- **Command:**
```bash
ollama pull qwen2.5:3b
```
- **Expected output:** Download completes.
- **If it fails:** Stop and paste the output to chat.

### Step 1.8 — Pull embedding model (`nomic-embed-text`)
- **Where:** VM
- **Why:** RAG embedding model.
- **Command:**
```bash
ollama pull nomic-embed-text
```
- **Expected output:** Download completes.
- **If it fails:** Stop and paste the output to chat.

### Step 1.9 — Confirm installed models
- **Where:** VM
- **Why:** Ensure required tags exist.
- **Command:**
```bash
ollama list
```
- **Expected output:** Shows `qwen2.5:7b`, `qwen2.5:3b`, and `nomic-embed-text`.
- **If it fails:** Stop and paste the output to chat.

### Step 1.10 — Power off and take UTM snapshot `ollama-ready`
- **Where:** VM then Mac (UTM app)
- **Why:** Save the installed-model state before V3 runs.
- **Command:**
```bash
sudo poweroff
```
- **Expected output:** VM powers off. Then in UTM take snapshot `ollama-ready`, boot VM, SSH back in.
- **If it fails:** Stop and paste the output to chat.

---

## Part 2 — Baseline run, no fault

### Step 2.1 — Reconnect and go to repo
- **Where:** Mac/VM
- **Why:** Continue after snapshot reboot.
- **Command:**
```bash
ssh mendro@192.168.64.2
```
- **Expected output:** Shell prompt inside VM.
- **If it fails:** Stop and paste the output to chat.

### Step 2.1b — Confirm mendro-agent is stopped after reboot
- **Where:** VM
- **Why:** Avoid two collectors writing to the same DB after reboot.
- **Command:**
```bash
sudo systemctl stop mendro-agent.service || true
```
- **Expected output:** No error; service stopped or not running.
- **If it fails:** Stop and paste the output to chat.

### Step 2.1c — Confirm shopload is active after reboot
- **Where:** VM
- **Why:** Baseline load should be present.
- **Command:**
```bash
sudo systemctl is-active shopload.service
```
- **Expected output:** `active`.
- **If it fails:** Stop and paste the output to chat.

### Step 2.2 — Prepare output directory
- **Where:** VM
- **Why:** Keep V3 artifacts separate.
- **Command:**
```bash
mkdir -p ~/mendro/evaluation/v3
```
- **Expected output:** No error.
- **If it fails:** Stop and paste the output to chat.

### Step 2.2b — Ensure local DB directory exists
- **Where:** VM
- **Why:** The scratch DB path uses `.local/`.
- **Command:**
```bash
mkdir -p ~/mendro/.local
```
- **Expected output:** No error.
- **If it fails:** Stop and paste the output to chat.

### Step 2.3 — Remove old local DB (fresh baseline)
- **Where:** VM
- **Why:** Avoid mixing old samples. Note: this scratch DB (`.local/mendro.db`) differs from the systemd service DB (`/var/lib/mendro/mendro.db`).
- **Command:**
```bash
rm -f ~/mendro/.local/mendro.db ~/mendro/.local/mendro.db.lock
```
- **Expected output:** No error.
- **If it fails:** Stop and paste the output to chat.

### Step 2.4 — Confirm /sandbox is mounted
- **Where:** VM
- **Why:** `mendro.run` and fault scripts expect `/sandbox` to be the mounted testbed filesystem.
- **Command:**
```bash
findmnt /sandbox
```
- **Expected output:** `/sandbox` is listed as a mounted filesystem.
- **If it fails:** Stop and paste the output to chat.

### Step 2.5 — Run collector+detector baseline (fixed 10-minute window)
- **Where:** VM
- **Why:** Confirm runner collects real samples with no fault. Fixed duration: 10 minutes. This 10 minutes is a cold-start baseline only: no Ollama model is loaded or tested.
- **Command:**
```bash
cd ~/mendro && timeout 600 env PYTHONPATH=backend/src .venv/bin/python -m mendro.run --db-path .local/mendro.db --disk-path /sandbox --heartbeat-s 30 2>&1 | tee evaluation/v3/part2_baseline.log
```
- **Expected output:** Heartbeat lines every ~30s, `samples=` increases, no crash. `timeout 600` stops it after 10 minutes. No model is loaded or tested by this run; model latency is measured in Part 5.
- **If it fails:** Stop and paste the output to chat.

### Step 2.6 — Check sample count
- **Where:** VM
- **Why:** Confirm rows were written.
- **Command:**
```bash
sqlite3 ~/mendro/.local/mendro.db "SELECT COUNT(*) FROM metric_sample;"
```
- **Expected output:** Integer > 0.
- **If it fails:** Stop and paste the output to chat.

### Step 2.7 — Check incident/detection levels in baseline
- **Where:** VM
- **Why:** Baseline should not show unexpected incident confirmation.
- **Command:**
```bash
sqlite3 ~/mendro/.local/mendro.db "SELECT detection_level, COUNT(*) FROM metric_sample GROUP BY detection_level ORDER BY detection_level;"
```
- **Expected output:** Counts by `detection_level` (NULL/0/1/2 as present). Paste for review.
- **If it fails:** Stop and paste the output to chat.

---

## STOP POINT 1 — Paste Part 2 Output for Review

Stop here and paste the outputs of **Part 0 (`make check`)**, **Part 1 (`ollama list`, `ss -ltnp | grep 11434`)**, and **Part 2 (Steps 2.5, 2.6, 2.7)** into chat labelled **`VM output, pasted by developer`**. Wait for review before starting Part 3.

---

## Part 3 — LLM-load-only run with no fault (flag visibility only; detection not tested)

H4 probe runs in the same process as its own collector (`CollectorService` + shared `LLMFlagProvider`) and writes to the scratch DB passed by `--db-path`. Do not point `--db-path` at `/var/lib/mendro/mendro.db`. This part checks `llm_running` flag visibility only; detection is not tested here.

### Step 3.0 — Pre-check: no fault processes active
- **Where:** VM
- **Why:** No-fault run must not overlap an injected fault.
- **Command:**
```bash
pgrep -af "[t]estbed.faults" || echo NO_ACTIVE_FAULT_PROCESSES
```
- **Expected output:** `NO_ACTIVE_FAULT_PROCESSES` (no matching process). If any `testbed.faults` process is shown, a fault may be active.
- **If it fails:** Stop and paste the output to chat.

### Step 3.0a — Pre-check: PostgreSQL active
- **Where:** VM
- **Why:** Baseline service should be healthy before no-fault probe.
- **Command:**
```bash
systemctl is-active postgresql
```
- **Expected output:** `active`.
- **If it fails:** Stop and paste the output to chat.

### Step 3.0b — Pre-check: sandbox disk visible
- **Where:** VM
- **Why:** Confirm sandbox mount/path is present before probe.
- **Command:**
```bash
df -h /sandbox
```
- **Expected output:** `/sandbox` filesystem line shown.
- **If it fails:** Stop and paste the output to chat.

### Step 3.1 — Reset baseline state
- **Where:** VM
- **Why:** Clean sandbox before the no-fault probe.
- **Command:**
```bash
cd ~/mendro && make reset
```
- **Expected output:** Reset completes.
- **If it fails:** Stop and paste the output to chat.

### Step 3.1b — Remove old no-fault probe DB
- **Where:** VM
- **Why:** Stale rows in the scratch DB would inflate `llm_running_samples_stored` (the probe counts the whole DB).
- **Command:**
```bash
rm -f ~/mendro/.local/h4_nofault.db ~/mendro/.local/h4_nofault.db-wal ~/mendro/.local/h4_nofault.db-shm
```
- **Expected output:** No error.
- **If it fails:** Stop and paste the output to chat.

### Step 3.2 — Run same-process H4 no-fault probe (starts own collector)
- **Where:** VM
- **Why:** Trigger LLM load in same process as collector; record llm_running samples with no fault active. Duration depends on model load and inference (cold run can be much slower than warm runs).
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.latency --model-tag qwen2.5:7b --runs 3 --output evaluation/v3/latency_7b_nofault.jsonl --db-path .local/h4_nofault.db --no-fault
```
- **Expected output:** JSON printed; `evaluation/v3/latency_7b_nofault.jsonl` written. Summary includes `llm_running_samples_stored` and `no_fault_posthoc_reevaluation`; if `llm_running_samples_stored` is 0 the no-fault result is inconclusive.
- **If it fails:** Stop and paste the output to chat. Do not point `--db-path` at `/var/lib/mendro/mendro.db`.

### Step 3.3 — Check llm_running sample count in probe scratch DB
- **Where:** VM
- **Why:** Prove collector saw `llm_running=1`.
- **Command:**
```bash
sqlite3 ~/mendro/.local/h4_nofault.db "SELECT COUNT(*) FROM metric_sample WHERE llm_running=1;"
```
- **Expected output:** Integer > 0. If 0, the no-fault evidence is inconclusive (probe collector interval is 1s by default).
- **If it fails:** Stop and paste the output to chat.

### Step 3.4 — Check stored detection columns for llm_running samples
- **Where:** VM
- **Why:** `llm_running=1` alone is insufficient; this step shows what was stored.
- **Command:**
```bash
sqlite3 ~/mendro/.local/h4_nofault.db "SELECT ts, detection_level, anomaly_score, llm_running, during_incident FROM metric_sample WHERE llm_running=1 ORDER BY ts DESC LIMIT 50;"
```
- **Expected output:** Rows show stored columns only. `detection_level`/`anomaly_score` will be NULL because this probe runs no detector; this is not evidence of no false detection.
- **If it fails:** Stop and paste the output to chat.

---

## Part 4 — Five faults, one at a time (plan only; no execution)

H3 uses `python -m mendro.planners.live` (reads fresh evidence itself; no collector memory required). Do not use `python -m mendro.planners` (that command requires FakeEvidence JSON `--scenario`).

Before each fault: confirm clean baseline (`make reset`) and no stray fault.

For each fault: inject -> wait/check effect (max 5 minutes) -> run H3 live planning command -> `make fault-stop` -> `make reset`. All H3 commands pass `--disk-path /sandbox` so disk evidence matches the fault mount. Warm-up takes ~60s by default (`--warmup-samples 2 --warmup-interval-s 30`); "unknown" growth in the first minute is expected. **Exception (`memory_leak`):** start the planner **immediately** after injection with `--warmup-samples 9 --warmup-interval-s 75` (~11 min), then check `free -m` afterwards.

**Note on `| tee`:** Piping to `tee` masks the planner's exit code (`0` = plan, `3` = no plan). Judge pass/fail from the printed JSON (`"plan_source": "rule"`).

**Rule-table source requirement:** the five known fault plans (Steps 4.3, 4.7, 4.10, 4.15, 4.19) pass only with `plan_source` = `rule`. A plan with another source, or `plan: null`, fails that fault step.

**Note:** only the `unknown` step (4.21) is expected to exercise the LLM path; known fault types should be handled by the rule table/gate path.

### Step 4.0 — Clean baseline before fault sequence
- **Where:** VM
- **Why:** Start from known clean state.
- **Command:**
```bash
cd ~/mendro && make reset
```
- **Expected output:** Reset completes.
- **If it fails:** Stop and paste the output to chat.

### Step 4.1 — Disk temp files inject
- **Where:** VM
- **Why:** Exercise `disk_temp_files`.
- **Command:**
```bash
cd ~/mendro && make fault-temp
```
- **Expected output:** Fault starts.
- **If it fails:** Stop and paste the output to chat.

### Step 4.2 — Wait/check effect (temp)
- **Where:** VM
- **Why:** Confirm signal before planning. Wait up to 5 minutes; stop early if effect visible.
- **Command:**
```bash
df -h /sandbox
```
- **Expected output:** `/sandbox` usage rising.
- **If it fails:** Stop and paste the output to chat.

### Step 4.3 — Live planning (temp)
- **Where:** VM
- **Why:** Capture plan for disk_temp_files. Warm-up takes ~60s by default (`--warmup-samples 2 --warmup-interval-s 30`); "unknown" growth in the first minute is expected.
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault disk_temp_files | tee evaluation/v3/live_disk_temp_files.json
```
- **Expected output:** JSON with `fault_type`, `plan`/`null`, `evidence_summary`, `tracker_states`, `timings_ms`, `errors`, `plan_source`. For this fault step a pass requires `plan_source` = `rule`. Exit 0 = plan, 3 = no plan.
- **If it fails:** Stop and paste the output to chat (exit 2 = invalid input, exit 1 = error).

### Step 4.4 — Stop and reset (temp)
- **Where:** VM
- **Why:** Leave no active fault.
- **Command:**
```bash
cd ~/mendro && make fault-stop && make reset
```
- **Expected output:** Both complete.
- **If it fails:** Stop and paste the output to chat.

### Step 4.5 — Disk logs inject
- **Where:** VM
- **Why:** Exercise `disk_logs`.
- **Command:**
```bash
cd ~/mendro && make fault-logs
```
- **Expected output:** Fault starts.
- **If it fails:** Stop and paste the output to chat.

### Step 4.6 — Wait/check effect (logs)
- **Where:** VM
- **Why:** Confirm effect (max 5 min wait window).
- **Command:**
```bash
df -h /sandbox
```
- **Expected output:** `/sandbox` usage rising.
- **If it fails:** Stop and paste the output to chat.

### Step 4.7 — Live planning (logs)
- **Where:** VM
- **Why:** Capture plan for disk_logs. Warm-up takes ~60s by default.
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault disk_logs | tee evaluation/v3/live_disk_logs.json
```
- **Expected output:** JSON with `fault_type`, `plan`/`null`, `evidence_summary`, `tracker_states`, `timings_ms`, `errors`, `plan_source`. For this fault step a pass requires `plan_source` = `rule`. Exit 0 = plan, 3 = no plan.
- **If it fails:** Stop and paste the output to chat (exit 2 = invalid input, exit 1 = error).

### Step 4.8 — Stop and reset (logs)
- **Where:** VM
- **Why:** Clean baseline.
- **Command:**
```bash
cd ~/mendro && make fault-stop && make reset
```
- **Expected output:** Both complete.
- **If it fails:** Stop and paste the output to chat.

### Step 4.9 — Memory leak inject
- **Where:** VM
- **Why:** Exercise `memory_leak`.
- **Command:**
```bash
cd ~/mendro && make fault-memory
```
- **Expected output:** Fault starts.
- **If it fails:** Stop and paste the output to chat.

### Step 4.10 — Live planning (memory_leak, start immediately)
- **Where:** VM
- **Why:** Capture plan for `memory_leak`. Must start right after Step 4.9 so the ~11 min warm-up (`--warmup-samples 9 --warmup-interval-s 75`) covers the memory ramp.
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault memory_leak --warmup-samples 9 --warmup-interval-s 75 | tee evaluation/v3/live_memory_leak.json
```
- **Expected output:** JSON with `"fault_type": "memory_leak"` and `"plan_source": "rule"`.
- **If it fails:** Stop and paste the output to chat (exit 2 = invalid input, exit 1 = error).

### Step 4.11 — Check memory state after planner
- **Where:** VM
- **Why:** Confirm memory pressure was present before stopping the fault.
- **Command:**
```bash
free -m
```
- **Expected output:** Memory usage output shown.
- **If it fails:** Stop and paste the output to chat.

### Step 4.12 — Stop and reset (memory)
- **Where:** VM
- **Why:** Clean baseline.
- **Command:**
```bash
cd ~/mendro && make fault-stop && make reset
```
- **Expected output:** Both complete.
- **If it fails:** Stop and paste the output to chat.

### Step 4.13 — Service down inject
- **Where:** VM
- **Why:** Exercise `service_down`.
- **Command:**
```bash
cd ~/mendro && make fault-db
```
- **Expected output:** Fault starts.
- **If it fails:** Stop and paste the output to chat.

### Step 4.14 — Wait/check effect (service down)
- **Where:** VM
- **Why:** Confirm PostgreSQL down (max 5 min wait window).
- **Command:**
```bash
systemctl is-active postgresql || true
```
- **Expected output:** `inactive` or `failed`.
- **If it fails:** Stop and paste the output to chat.

### Step 4.15 — Live planning (service_down)
- **Where:** VM
- **Why:** Capture plan for service_down. Warm-up takes ~60s by default.
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault service_down | tee evaluation/v3/live_service_down.json
```
- **Expected output:** JSON with `fault_type`, `plan`/`null`, `evidence_summary`, `tracker_states`, `timings_ms`, `errors`, `plan_source`. For this fault step a pass requires `plan_source` = `rule`. Exit 0 = plan, 3 = no plan.
- **If it fails:** Stop and paste the output to chat (exit 2 = invalid input, exit 1 = error).

### Step 4.16 — Stop and reset (service down)
- **Where:** VM
- **Why:** Clean baseline.
- **Command:**
```bash
cd ~/mendro && make fault-stop && make reset
```
- **Expected output:** Both complete.
- **If it fails:** Stop and paste the output to chat.

### Step 4.17 — Config error inject
- **Where:** VM
- **Why:** Exercise `config_error`.
- **Command:**
```bash
cd ~/mendro && make fault-config
```
- **Expected output:** Fault starts.
- **If it fails:** Stop and paste the output to chat.

### Step 4.18 — Wait/check effect (config error)
- **Where:** VM
- **Why:** Confirm config fault state (max 5 min wait window).
- **Command:**
```bash
ls -la /sandbox/app/config
```
- **Expected output:** Faulted config state visible.
- **If it fails:** Stop and paste the output to chat.

### Step 4.19 — Live planning (config_error)
- **Where:** VM
- **Why:** Capture plan for config_error. Warm-up takes ~60s by default.
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault config_error | tee evaluation/v3/live_config_error.json
```
- **Expected output:** JSON with `fault_type`, `plan`/`null`, `evidence_summary`, `tracker_states`, `timings_ms`, `errors`, `plan_source`. For this fault step a pass requires `plan_source` = `rule`. Exit 0 = plan, 3 = no plan.
- **If it fails:** Stop and paste the output to chat (exit 2 = invalid input, exit 1 = error).

### Step 4.20 — Stop and reset (config error)
- **Where:** VM
- **Why:** Clean baseline.
- **Command:**
```bash
cd ~/mendro && make fault-stop && make reset
```
- **Expected output:** Both complete.
- **If it fails:** Stop and paste the output to chat.

### Step 4.21 — Unknown-fault planning probe (no injection)
- **Where:** VM
- **Why:** Exercise `unknown` path (matcher inference / planner handling) without claiming a fault. Warm-up takes ~60s by default.
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.live --disk-path /sandbox --fault unknown | tee evaluation/v3/live_unknown.json
```
- **Expected output:** JSON with `fault_type` `unknown`, `plan`/`null`, `evidence_summary`, `tracker_states`, `timings_ms`, `errors`. Exit 0 = plan, 3 = no plan.
- **If it fails:** Stop and paste the output to chat (exit 2 = invalid input, exit 1 = error).

### Step 4.22 — Optional bounded fault run (real `--duration-s`, no Makefile target)
- **Where:** VM
- **Why:** Use real bounded duration flag when needed. Makefile fault targets use `start --mode accelerated` (no duration target); the faults CLI also supports `run --mode accelerated --duration-s <N>` (1..3600). No `--max-duration` flag exists.
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=. .venv/bin/python -m testbed.faults disk_temp_files run --mode accelerated --duration-s 300
```
- **Expected output:** Fault runs for up to 300 seconds then stops. Use only when a bounded run is needed.
- **If it fails:** Stop and paste the output to chat.

---

## Part 5 — Latency measurement and model-size decision (by written rule)

**Rule (committed before measurement):** choose `qwen2.5:7b` if median warm total planning latency is < 30 seconds and there are no resource-gate refusals/timeouts on warm runs **and** every cold run for that model finishes under 30 s with no timeout/error; otherwise measure `qwen2.5:3b` with the same procedure and choose it only if it passes the same rule. If neither passes, stop and escalate with numbers. (Amended 2026-12-22, before any measurement: because `LocalLLMRecorder` unloads after each plan (`keep_alive=0`), cold-start latency applies to every planner invocation; cold runs are those in the Part 3 and Part 5 outputs, Part 5 only for `qwen2.5:3b`.)

**model_latency_rule note:** `model_latency_rule` in the latency JSON covers the warm part of the rule only (median warm total / no warm refusals/timeouts). The cold-run condition above is checked manually from the cold run rows in the Part 3 and Part 5 outputs.

**Timeout note:** `LLMSettings.read_timeout_s` is `30.0`s (real default) which equals the 30s rule threshold. A just-over-30s run may appear as timeout/error, not a measured slow value. H4 must record timeout/error distinctly.

**Duration note:** total probe duration depends on model load and inference; cold run can be much slower than warm runs. The probe unloads the model before the cold run and at probe end.

### Step 5.1 — Confirm decision rule is committed before measurement
- **Where:** VM
- **Why:** Rule must exist before numbers.
- **Command:**
```bash
cd ~/mendro && git log --oneline -1 -- docs/V3_LIVE_PLANNING_DESIGN.md docs/V3_VM_RUNBOOK.md
```
- **Expected output:** Commit hash showing this rule was committed before measurement.
- **If it fails:** Stop and paste the output to chat.

### Step 5.1b — Remove old 7B latency probe DB
- **Where:** VM
- **Why:** Stale rows would inflate the stored `llm_running` count for the measurement DB.
- **Command:**
```bash
rm -f ~/mendro/.local/h4_latency_7b.db ~/mendro/.local/h4_latency_7b.db-wal ~/mendro/.local/h4_latency_7b.db-shm
```
- **Expected output:** No error.
- **If it fails:** Stop and paste the output to chat.

### Step 5.2 — Measure `qwen2.5:7b` (same-process H4)
- **Where:** VM
- **Why:** Primary candidate. Probe starts its own collector in the same process.
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.latency --model-tag qwen2.5:7b --runs 3 --output evaluation/v3/latency_7b.jsonl --db-path .local/h4_latency_7b.db
```
- **Expected output:** JSON printed; `evaluation/v3/latency_7b.jsonl` written with 1 cold + 3 warm rows + summary. Summary includes `model_latency_rule` (with `model_tag`), `timeout_count`, `llm_running_samples_stored`, `cold_run_definition=first_run_only`, and `local_llm_recorder_exercised=false`.
- **If it fails:** Stop and paste the output to chat. Do not point `--db-path` at `/var/lib/mendro/mendro.db`.

### Step 5.2b — Remove old 3B latency probe DB
- **Where:** VM
- **Why:** Stale rows would inflate the stored `llm_running` count for the fallback measurement DB.
- **Command:**
```bash
rm -f ~/mendro/.local/h4_latency_3b.db ~/mendro/.local/h4_latency_3b.db-wal ~/mendro/.local/h4_latency_3b.db-shm
```
- **Expected output:** No error.
- **If it fails:** Stop and paste the output to chat.

### Step 5.3 — Measure `qwen2.5:3b` only if rule requires fallback
- **Where:** VM
- **Why:** Pre-chosen fallback. Run only if the 7B rule outcome requires fallback.
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.planners.latency --model-tag qwen2.5:3b --runs 3 --output evaluation/v3/latency_3b.jsonl --db-path .local/h4_latency_3b.db
```
- **Expected output:** Same format as 5.2, with `model_tag` `qwen2.5:3b`.
- **If it fails:** Stop and paste the output to chat. Do not point `--db-path` at `/var/lib/mendro/mendro.db`.

### Step 5.4 — Record decision
- **Where:** VM/Mac
- **Why:** Follow the rule, no preference.
- **Command:**
```text
No command: paste latency summary and state which rule outcome applied.
```
- **Expected output:** `7B passes` / `7B fails, 3B passes` / `neither passes; escalate`. State both parts: (a) warm rule from `model_latency_rule` (covers warm part only) and (b) cold-run check from the cold rows in Part 3 and Part 5 outputs (Part 5 only for `qwen2.5:3b`) — every cold run must finish under 30 s with no timeout/error.
- **If it fails:** Stop and paste the output to chat.

---

## Part 6 — H5 evidence bundle (paste back after Parts 0–6)

One numbered section. For every item below, run the exact command and paste the output in chat labelled **`VM output, pasted by developer`**. Do not paste secrets. Do not execute FixPlans.

1. **Repo/branch commit (after Part 0)**
   - Command:
   ```bash
   cd ~/mendro && git rev-parse --short HEAD && git branch --show-current
   ```
   - Paste as: `VM output, pasted by developer`.

2. **VM identity + disk (after Part 0)**
   - Command:
   ```bash
   uname -a && echo "---" && df -h /
   ```
   - Paste as: `VM output, pasted by developer`.

3. **cgroup v2 check (after Part 0)**
   - Command:
   ```bash
   stat -fc %T /sys/fs/cgroup
   ```
   - Paste as: `VM output, pasted by developer`.

4. **Ollama/models present (after Part 1)**
   - Command:
   ```bash
   ollama --version && ollama list
   ```
   - Paste as: `VM output, pasted by developer`.

5. **Python/venv sanity (after Part 1)**
   - Command:
   ```bash
   cd ~/mendro && .venv/bin/python -c "import mendro, sys; print(sys.version.split()[0])"
   ```
   - Paste as: `VM output, pasted by developer`.

6. **Baseline sample count (after Part 2)**
   - Command:
   ```bash
   sqlite3 ~/mendro/.local/mendro.db "SELECT COUNT(*) FROM metric_sample;"
   ```
   - Paste as: `VM output, pasted by developer`.

7. **Baseline detection-level distribution (after Part 2)**
   - Command:
   ```bash
   sqlite3 ~/mendro/.local/mendro.db "SELECT detection_level, COUNT(*) FROM metric_sample GROUP BY detection_level ORDER BY detection_level;"
   ```
   - Paste as: `VM output, pasted by developer`.

8. **No-fault pre-check result (Part 3, Step 3.0)**
   - Command:
   ```bash
   pgrep -af "[t]estbed.faults" || echo NO_ACTIVE_FAULT_PROCESSES
   ```
   - Paste as: `VM output, pasted by developer`.

9. **H4 no-fault probe output file (Part 3)**
   - Command:
   ```bash
   cd ~/mendro && tail -n 5 evaluation/v3/latency_7b_nofault.jsonl
   ```
   - Paste as: `VM output, pasted by developer`.

10. **H4 no-fault llm_running count in scratch DB (Part 3)**
    - Command:
    ```bash
    sqlite3 ~/mendro/.local/h4_nofault.db "SELECT COUNT(*) FROM metric_sample WHERE llm_running=1;"
    ```
    - Paste as: `VM output, pasted by developer`.

11. **H4 no-fault stored columns for llm_running samples (Part 3; flag visibility only, detection not tested)**
    - Command:
    ```bash
    sqlite3 ~/mendro/.local/h4_nofault.db "SELECT ts, detection_level, anomaly_score, llm_running, during_incident FROM metric_sample WHERE llm_running=1 ORDER BY ts DESC LIMIT 50;"
    ```
    - Paste as: `VM output, pasted by developer`.

12. **H3 live plan output — disk_temp_files (Part 4)**
    - Command:
    ```bash
    cd ~/mendro && cat evaluation/v3/live_disk_temp_files.json
    ```
    - Paste as: `VM output, pasted by developer`.

13. **H3 live plan output — disk_logs (Part 4)**
    - Command:
    ```bash
    cd ~/mendro && cat evaluation/v3/live_disk_logs.json
    ```
    - Paste as: `VM output, pasted by developer`.

14. **H3 live plan output — memory_leak (Part 4)**
    - Command:
    ```bash
    cd ~/mendro && cat evaluation/v3/live_memory_leak.json
    ```
    - Paste as: `VM output, pasted by developer`.

15. **H3 live plan output — service_down (Part 4)**
    - Command:
    ```bash
    cd ~/mendro && cat evaluation/v3/live_service_down.json
    ```
    - Paste as: `VM output, pasted by developer`.

16. **H3 live plan output — config_error (Part 4)**
    - Command:
    ```bash
    cd ~/mendro && cat evaluation/v3/live_config_error.json
    ```
    - Paste as: `VM output, pasted by developer`.

17. **H3 live plan output — unknown (Part 4; only step expected to exercise LLM path)**
    - Command:
    ```bash
    cd ~/mendro && cat evaluation/v3/live_unknown.json
    ```
    - Paste as: `VM output, pasted by developer`.

18. **H4 latency 7B rows/summary (Part 5)**
    - Command:
    ```bash
    cd ~/mendro && tail -n 6 evaluation/v3/latency_7b.jsonl
    ```
    - Paste as: `VM output, pasted by developer`.

19. **H4 latency 3B rows/summary (Part 5, only if fallback was run)**
    - Command:
    ```bash
    cd ~/mendro && if [ -f evaluation/v3/latency_3b.jsonl ]; then tail -n 6 evaluation/v3/latency_3b.jsonl; else echo "NO_3B_FALLBACK_RUN"; fi
    ```
    - Paste as: `VM output, pasted by developer`.

20. **Artifact list (Part 6)**
    - Command:
    ```bash
    find ~/mendro/evaluation/v3 -maxdepth 2 -type f | sort
    ```
    - Paste as: `VM output, pasted by developer`.

21. **Final model decision (Part 5)**
    - Action (no command): paste the `model_latency_rule` JSON object from item 18 (and item 19 if fallback was run), then state the outcome in words: `7B passes`, `7B fails 3B passes`, or `neither passes escalate`.
    - Paste as: `VM output, pasted by developer` (manual statement allowed with this label).

### V3 done-when checklist (pass / fail / inconclusive)

| Criterion | Pass | Fail | Inconclusive | Evidence item(s) |
|---|---|---|---|---|
| H1-H4 approved, implemented with tests first, and `make check` passes (Mac) |  |  |  | Commit list + Mac make check output |
| Minimal read-only `LinuxEvidenceSource` works in VM for required methods |  |  |  | 12-17 (errors/evidence_summary) |
| `FolderGrowthTracker`/`ProcessMemoryTracker` fed from live read-only observations; rates not fabricated |  |  |  | 12-17 (`tracker_states`) |
| Rule table / planner chain produces correct plans for exercised real faults (no execution) |  |  |  | 12-16 |
| LLM latency measured for `qwen2.5:7b` and fallback candidate if required by rule; model choice follows pre-written rule and is recorded |  |  |  | 18,19,21 |
| No-fault LLM-load run shows no false detection/confirmation caused by `llm_running` (Part 3 is flag visibility only; detection not tested) |  |  |  | 8-11 (expected inconclusive unless separate detector-on run is provided) |
| Evidence bundle (commands, outputs, JSONL artifacts, latency summary) captured and reviewed |  |  |  | 1-21 |
| VM steps/outputs reported separately as `VM output` |  |  |  | 1-21 |
| Developer approves V3 closure; Objective 2 can then be marked done and V4 can begin |  |  |  | Developer decision |

## Part 7 — Rollback and cleanup

### Step 7.1 — Stop fault
- **Where:** VM
- **Why:** Leave safe.
- **Command:**
```bash
cd ~/mendro && make fault-stop || true
```
- **Expected output:** No active fault.
- **If it fails:** Stop and paste the output to chat.

### Step 7.2 — Reset
- **Where:** VM
- **Why:** Clean testbed.
- **Command:**
```bash
cd ~/mendro && make reset
```
- **Expected output:** Reset completes.
- **If it fails:** Stop and paste the output to chat.

### Step 7.3 — Stop mendro-agent service
- **Where:** VM
- **Why:** No stray collector.
- **Command:**
```bash
sudo systemctl stop mendro-agent.service || true
```
- **Expected output:** Stopped or not present.
- **If it fails:** Stop and paste the output to chat.

### Step 7.4 — Power off VM
- **Where:** VM
- **Why:** Safe before UTM snapshot.
- **Command:**
```bash
sudo poweroff
```
- **Expected output:** VM powers off.
- **If it fails:** Stop and paste the output to chat.

### Step 7.5 — UTM snapshot/restore
- **Where:** Mac (UTM app)
- **Why:** Save or roll back.
- **Command:**
```text
If good: take UTM snapshot "v3-done". If odd: restore "before-v3" or "ollama-ready".
```
- **Expected output:** Snapshot action complete.
- **If it fails:** Stop and paste the output to chat.

---

## STOP POINT 2 — Paste Part 6 Bundle and V3 Report for Review

Paste all **Part 6 items (1–21)** labelled **`VM output, pasted by developer`** together with the completed **V3 Report Template** below.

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
