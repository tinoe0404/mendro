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

**BLOCKED commands:** V3 live-planning and latency-measurement CLI commands do not exist yet. Steps needing them are marked **BLOCKED (H1-H4)**. Do not invent commands.

**H4 same-process rule:** `llm_running` is an in-process `threading.Event` (`LLMFlagProvider`). Any H4/LLM-load probe must run in the same process as the collector, or `llm_running=1` will not appear in collected samples.

**Tracker warm-up:** the first usable folder-growth/process-memory rate appears about 60 s after start (needs >=2 samples), so `unknown` in the first minute is expected.

---

## Part 0 — Prerequisites (snapshot, code, checks)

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

### Step 0.5 — Confirm mendro-agent is stopped
- **Where:** VM
- **Why:** Avoid two collectors writing to the same DB.
- **Command:**
```bash
sudo systemctl stop mendro-agent.service || true
```
- **Expected output:** No error; service stopped or not running.
- **If it fails:** Stop and paste the output to chat.

### Step 0.6 — Confirm shopload is running
- **Where:** VM
- **Why:** Baseline load should be present for realistic planning signals.
- **Command:**
```bash
sudo systemctl is-active shopload.service
```
- **Expected output:** `active`.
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

### Step 1.5 — Loopback-only check
- **Where:** VM
- **Why:** Ollama must not be exposed externally.
- **Command:**
```bash
ss -ltnp | grep 11434 || true
```
- **Expected output:** Listener on `127.0.0.1:11434` or `::1:11434` only; no `0.0.0.0:11434`.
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
- **Why:** Confirm runner collects real samples with no fault. Fixed duration: 10 minutes.
- **Command:**
```bash
cd ~/mendro && timeout 600 env PYTHONPATH=backend/src .venv/bin/python -m mendro.run --db-path .local/mendro.db --disk-path /sandbox --heartbeat-s 30 2>&1 | tee evaluation/v3/part2_baseline.log
```
- **Expected output:** Heartbeat lines every ~30s, `samples=` increases, no crash. `timeout 600` stops it after 10 minutes.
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

## Part 3 — LLM-load-only run with no fault (must show no false incident)

**BLOCKED (H4):** `llm_running` is an in-process Event. The probe must run in the same process as the collector. No approved same-process H4 probe command exists yet. Do not run a separate Ollama client and expect `llm_running=1` in `metric_sample`.

### Step 3.1 — Start collector in tmux (session 1)
- **Where:** VM (SSH session 1 / tmux)
- **Why:** Keep collector running while probe runs in same-process harness.
- **Command:**
```bash
tmux new-session -d -s v3 'cd ~/mendro && env PYTHONPATH=backend/src .venv/bin/python -m mendro.run --db-path .local/mendro.db --disk-path /sandbox --heartbeat-s 30 2>&1 | tee evaluation/v3/part3_agent.log'
```
- **Expected output:** tmux session `v3` starts.
- **If it fails:** Stop and paste the output to chat.

### Step 3.2 — Confirm collector is running
- **Where:** VM
- **Why:** Ensure baseline collector is active before probe.
- **Command:**
```bash
tmux ls
```
- **Expected output:** `v3` session listed.
- **If it fails:** Stop and paste the output to chat.

### Step 3.3 — Run same-process LLM-load probe (no fault)
- **Where:** VM
- **Why:** Trigger LLM load in same process as collector.
- **Command:**
```text
BLOCKED (H4): run the approved H4 same-process probe command. Command does not exist yet.
```
- **Expected output:** H4 probe completes and records llm_running samples.
- **If it fails:** Stop and paste the output to chat.

### Step 3.4 — Check llm_running sample count during probe window
- **Where:** VM
- **Why:** Prove collector saw `llm_running=1`.
- **Command:**
```bash
sqlite3 ~/mendro/.local/mendro.db "SELECT COUNT(*) FROM metric_sample WHERE llm_running=1;"
```
- **Expected output:** Integer > 0 after an approved probe run.
- **If it fails:** Stop and paste the output to chat.

### Step 3.5 — Check detection/incident evidence for llm_running samples
- **Where:** VM
- **Why:** `llm_running=1` alone is insufficient; must show no false detection/confirmation.
- **Command:**
```bash
sqlite3 ~/mendro/.local/mendro.db "SELECT ts, detection_level, anomaly_score, llm_running, during_incident FROM metric_sample WHERE llm_running=1 ORDER BY ts DESC LIMIT 50;"
```
- **Expected output:** Rows show `llm_running=1` samples; review `detection_level`/`during_incident` for false incident confirmation. Paste output.
- **If it fails:** Stop and paste the output to chat.

### Step 3.6 — Stop the tmux collector
- **Where:** VM
- **Why:** End Part 3 cleanly.
- **Command:**
```bash
tmux kill-session -t v3
```
- **Expected output:** Session ends.
- **If it fails:** Stop and paste the output to chat.

---

## Part 4 — Five faults, one at a time (plan only; no execution)

**BLOCKED (H1, H2, H3):** no live planning command exists. Do not use `python -m mendro.planners` for live faults (it requires FakeEvidence JSON `--scenario`). Each fault uses the real make target; planning command is blocked until H3.

Before each fault: confirm clean baseline (`make reset`) and no stray fault.

For each fault: inject -> wait/check effect (max 5 minutes) -> run approved H3 planning command -> copy output -> `make fault-stop` -> `make reset`.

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

### Step 4.3 — Live planning (temp) — BLOCKED
- **Where:** VM
- **Why:** Capture plan for disk_temp_files.
- **Command:**
```text
BLOCKED (H3): run approved live planning command for fault_type=disk_temp_files. Command does not exist yet.
```
- **Expected output:** Plan/no-plan JSON recorded under evaluation/v3/.
- **If it fails:** Stop and paste the output to chat.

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

### Step 4.7 — Live planning (logs) — BLOCKED
- **Where:** VM
- **Why:** Capture plan for disk_logs.
- **Command:**
```text
BLOCKED (H3): run approved live planning command for fault_type=disk_logs. Command does not exist yet.
```
- **Expected output:** Plan/no-plan JSON recorded.
- **If it fails:** Stop and paste the output to chat.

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

### Step 4.10 — Wait/check effect (memory)
- **Where:** VM
- **Why:** Confirm memory pressure (max 5 min wait window).
- **Command:**
```bash
free -m
```
- **Expected output:** Memory usage changes.
- **If it fails:** Stop and paste the output to chat.

### Step 4.11 — Live planning (memory_leak) — BLOCKED
- **Where:** VM
- **Why:** Capture plan for memory_leak.
- **Command:**
```text
BLOCKED (H3): run approved live planning command for fault_type=memory_leak. Command does not exist yet.
```
- **Expected output:** Plan/no-plan JSON recorded.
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

### Step 4.15 — Live planning (service_down) — BLOCKED
- **Where:** VM
- **Why:** Capture plan for service_down.
- **Command:**
```text
BLOCKED (H3): run approved live planning command for fault_type=service_down. Command does not exist yet.
```
- **Expected output:** Plan/no-plan JSON recorded.
- **If it fails:** Stop and paste the output to chat.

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

### Step 4.19 — Live planning (config_error) — BLOCKED
- **Where:** VM
- **Why:** Capture plan for config_error.
- **Command:**
```text
BLOCKED (H3): run approved live planning command for fault_type=config_error. Command does not exist yet.
```
- **Expected output:** Plan/no-plan JSON recorded.
- **If it fails:** Stop and paste the output to chat.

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
- **Why:** Exercise `unknown` path (matcher inference / planner handling) without claiming a fault.
- **Command:**
```text
BLOCKED (H3): run approved live planning command for fault_type=unknown. Command does not exist yet.
```
- **Expected output:** Plan/no-plan output recorded; no execution.
- **If it fails:** Stop and paste the output to chat.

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

**Rule (committed before measurement):** choose `qwen2.5:7b` if median warm total planning latency is < 30 seconds and there are no resource-gate refusals/timeouts on warm runs; otherwise measure `qwen2.5:3b` with the same procedure and choose it only if it passes the same rule. If neither passes, stop and escalate with numbers.

**Timeout note:** `LLMSettings.read_timeout_s` is `30.0`s (real default) which equals the 30s rule threshold. A just-over-30s run may appear as timeout/error, not a measured slow value. H4 must record timeout/error distinctly.

### Step 5.1 — Confirm decision rule is committed before measurement
- **Where:** VM
- **Why:** Rule must exist before numbers.
- **Command:**
```bash
cd ~/mendro && git log --oneline -1 -- docs/V3_LIVE_PLANNING_DESIGN.md docs/V3_VM_RUNBOOK.md
```
- **Expected output:** Commit hash showing this rule was committed before measurement.
- **If it fails:** Stop and paste the output to chat.

### Step 5.2 — Measure `qwen2.5:7b` (same-process H4)
- **Where:** VM
- **Why:** Primary candidate.
- **Command:**
```text
BLOCKED (H4): run approved same-process latency measurement for model_tag=qwen2.5:7b. Command does not exist yet.
```
- **Expected output:** JSONL/CSV with cold+warm rows.
- **If it fails:** Stop and paste the output to chat.

### Step 5.3 — Measure `qwen2.5:3b` only if rule requires fallback
- **Where:** VM
- **Why:** Pre-chosen fallback.
- **Command:**
```text
BLOCKED (H4): run approved same-process latency measurement for model_tag=qwen2.5:3b. Command does not exist yet.
```
- **Expected output:** Same format as 5.2.
- **If it fails:** Stop and paste the output to chat.

### Step 5.4 — Record decision
- **Where:** VM/Mac
- **Why:** Follow the rule, no preference.
- **Command:**
```text
No command: paste latency summary and state which rule outcome applied.
```
- **Expected output:** `7B passes` / `7B fails, 3B passes` / `neither passes; escalate`.
- **If it fails:** Stop and paste the output to chat.

---

## Part 6 — Evidence bundle (labelled `VM output`)

### Step 6.1 — Sample count
- **Where:** VM
- **Why:** Show data volume.
- **Command:**
```bash
sqlite3 ~/mendro/.local/mendro.db "SELECT COUNT(*) FROM metric_sample;"
```
- **Expected output:** Integer.
- **If it fails:** Stop and paste the output to chat.

### Step 6.2 — llm_running count
- **Where:** VM
- **Why:** Show LLM activity was observed.
- **Command:**
```bash
sqlite3 ~/mendro/.local/mendro.db "SELECT COUNT(*) FROM metric_sample WHERE llm_running=1;"
```
- **Expected output:** Integer.
- **If it fails:** Stop and paste the output to chat.

### Step 6.3 — llm_running detection/incident rows
- **Where:** VM
- **Why:** Evidence for no false detection during LLM load.
- **Command:**
```bash
sqlite3 ~/mendro/.local/mendro.db "SELECT ts, detection_level, anomaly_score, llm_running, during_incident FROM metric_sample WHERE llm_running=1 ORDER BY ts DESC LIMIT 50;"
```
- **Expected output:** Rows for review.
- **If it fails:** Stop and paste the output to chat.

### Step 6.4 — List artifacts
- **Where:** VM
- **Why:** Confirm files exist.
- **Command:**
```bash
find ~/mendro/evaluation/v3 -maxdepth 2 -type f | sort
```
- **Expected output:** Artifact file list.
- **If it fails:** Stop and paste the output to chat.

### Step 6.5 — Paste bundle
- **Where:** VM/Mac
- **Why:** One complete evidence package.
- **Command:**
```text
Paste: git rev-parse --short HEAD, outputs of 6.1-6.4, relevant evaluation/v3/*.log tails, H3 plan JSON, H4 latency rows. Label all "VM output, pasted by developer".
```
- **Expected output:** Complete bundle in chat.
- **If it fails:** Stop and paste the output to chat.

---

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
