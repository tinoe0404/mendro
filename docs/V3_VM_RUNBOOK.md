# V3 VM Runbook — Live Planning (UTM/QEMU VM)

Simple numbered copy-paste checklist for a non-expert. **One command per code block.**

**Rules (read first):**
- Run commands in the VM unless a step says **Where: Mac**.
- Do **not** run `make fault-*`, `make reset`, `make sandbox`, or `make signature-check` on the Mac.
- Do **not** execute any FixPlan. V3 records plans only.
- If anything looks wrong, stop that fault with `make fault-stop`, then `make reset`.
- Copy outputs back to chat and label them **`VM output, pasted by developer`**.
- Snapshots are taken in the **UTM app** on the Mac (not multipass). Power off the VM before taking a UTM snapshot unless the step says otherwise.

**Real names used by this runbook:**
- VM: `mendro-vm` (UTM/QEMU), SSH: `ssh mendro@192.168.64.2` (adjust only if your VM IP differs).
- Agent runner: `python -m mendro.run` (`backend/src/mendro/run.py`).
- DB table: `metric_sample` in SQLite DB (`.local/mendro.db` or `/var/lib/mendro/mendro.db` depending on command).
- Policy scope roots: `/sandbox/app/tmp`, `/sandbox/app/logs`, `shopapp.service`, `postgresql.service`, `/sandbox/app/config`.
- Fault targets: `make fault-temp`, `make fault-logs`, `make fault-memory`, `make fault-db`, `make fault-config`, `make fault-stop`, `make reset`.
- Model tags: `qwen2.5:7b` (primary), `nomic-embed-text` (embedding).

**BLOCKED commands:** V3 live-planning and latency-measurement CLI commands do not exist yet. Steps that need them are marked **BLOCKED (H1-H4)** and must not be guessed.

---

## Part 0 — Prerequisites (snapshot, code, checks)

### Step 0.1 — Check Mac disk space
- **Where:** Mac
- **Why:** UTM snapshots and VM work need free disk space.
- **Command:**
```bash
df -h /
```
- **Expected output:** Enough free space for a UTM snapshot (several GB free).
- **If it fails:** Stop and paste the output to chat.

### Step 0.2 — Take a clean UTM snapshot
- **Where:** Mac (UTM app)
- **Why:** You need a safe rollback point before V3.
- **Command:**
```text
In UTM: power off mendro-vm, then take snapshot named "before-v3".
```
- **Expected output:** UTM shows snapshot `before-v3`.
- **If it fails:** Stop and paste the output to chat.

### Step 0.3 — Boot VM and SSH in
- **Where:** Mac
- **Why:** All VM steps are run over SSH.
- **Command:**
```bash
ssh mendro@192.168.64.2
```
- **Expected output:** A shell prompt inside `mendro-vm`.
- **If it fails:** Stop and paste the output to chat.

### Step 0.4 — Confirm VM disk space
- **Where:** VM
- **Why:** Ollama models and logs need space.
- **Command:**
```bash
df -h /
```
- **Expected output:** Enough free space (at least ~15 GB free recommended before pulling models).
- **If it fails:** Stop and paste the output to chat.

### Step 0.5 — Go to repo
- **Where:** VM
- **Why:** All project commands run from the repo root.
- **Command:**
```bash
cd ~/mendro
```
- **Expected output:** Prompt changes to `~/mendro`.
- **If it fails:** Stop and paste the output to chat.

### Step 0.6 — Pull latest code
- **Where:** VM
- **Why:** VM must run the approved V3 code/docs.
- **Command:**
```bash
git pull
```
- **Expected output:** Repo updates cleanly (or “Already up to date.”).
- **If it fails:** Stop and paste the output to chat.

### Step 0.7 — Run checks in VM
- **Where:** VM
- **Why:** Confirm the code is healthy before live runs.
- **Command:**
```bash
make check
```
- **Expected output:** Ends with all tests passing.
- **If it fails:** Stop and paste the output to chat.

---

## Part 1 — Install Ollama in the VM (loopback only)

### Step 1.1 — Download and install Ollama
- **Where:** VM
- **Why:** V3 needs a local Ollama server on loopback.
- **Command:**
```bash
curl -fsSL https://ollama.com/install.sh | sh
```
- **Expected output:** Ollama installs successfully.
- **If it fails:** Stop and paste the output to chat.

### Step 1.2 — Confirm Ollama service is running
- **Where:** VM
- **Why:** The recorder talks to local Ollama.
- **Command:**
```bash
systemctl is-active ollama
```
- **Expected output:** `active`
- **If it fails:** Stop and paste the output to chat.

### Step 1.3 — Loopback-only check
- **Where:** VM
- **Why:** Ollama must not be exposed on a non-loopback interface.
- **Command:**
```bash
ss -ltnp | grep 11434 || true
```
- **Expected output:** A listener on `127.0.0.1:11434` (or `::1:11434`); no `0.0.0.0:11434` and no external bind.
- **If it fails:** Stop and paste the output to chat.

### Step 1.4 — Pull primary model (`qwen2.5:7b`)
- **Where:** VM
- **Why:** Primary V3 model candidate (default in `LLMSettings.model_tag`).
- **Command:**
```bash
ollama pull qwen2.5:7b
```
- **Expected output:** Model download completes. **Size warning:** large download (several GB).
- **If it fails:** Stop and paste the output to chat.

### Step 1.5 — Pull embedding model (`nomic-embed-text`)
- **Where:** VM
- **Why:** RAG embedding model used by recorder path.
- **Command:**
```bash
ollama pull nomic-embed-text
```
- **Expected output:** Model download completes.
- **If it fails:** Stop and paste the output to chat.

### Step 1.6 — Confirm models are installed
- **Where:** VM
- **Why:** Make sure both tags exist before V3 runs.
- **Command:**
```bash
ollama list
```
- **Expected output:** Lines showing `qwen2.5:7b` and `nomic-embed-text`.
- **If it fails:** Stop and paste the output to chat.

---

## Part 2 — Baseline run, no fault

### Step 2.1 — Clean local V3 output dirs
- **Where:** VM
- **Why:** Keep V3 artifacts separate and easy to copy.
- **Command:**
```bash
mkdir -p evaluation/v3
```
- **Expected output:** No error.
- **If it fails:** Stop and paste the output to chat.

### Step 2.2 — Remove old local DB (only if starting fresh)
- **Where:** VM
- **Why:** Avoid mixing old samples into a V3 baseline.
- **Command:**
```bash
rm -f .local/mendro.db .local/mendro.db.lock
```
- **Expected output:** No error.
- **If it fails:** Stop and paste the output to chat.

### Step 2.3 — Run collector+detector baseline (no fault)
- **Where:** VM
- **Why:** Confirm the real runner collects samples before any planning test.
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.run --db-path .local/mendro.db --disk-path /sandbox --heartbeat-s 30
```
- **Expected output:** Heartbeat lines appear every ~30s with increasing `samples=` and no crash. Let it run for the agreed baseline window, then press `Ctrl+C`.
- **If it fails:** Stop and paste the output to chat.

### Step 2.4 — Check sample count
- **Where:** VM
- **Why:** Confirm rows were written to `metric_sample`.
- **Command:**
```bash
sqlite3 .local/mendro.db "SELECT COUNT(*) FROM metric_sample;"
```
- **Expected output:** A number greater than 0.
- **If it fails:** Stop and paste the output to chat.

---

## Part 3 — LLM-load-only run with no fault (must show no false incident)

### Step 3.1 — Baseline no-fault agent run (real command)
- **Where:** VM
- **Why:** Start from a normal no-fault state.
- **Command:**
```bash
cd ~/mendro && PYTHONPATH=backend/src .venv/bin/python -m mendro.run --db-path .local/mendro.db --disk-path /sandbox --heartbeat-s 30
```
- **Expected output:** Heartbeats show normal `incident=none`/`open` state as appropriate; no fault injected.
- **If it fails:** Stop and paste the output to chat.

### Step 3.2 — LLM-load-only probe (no fault)
- **Where:** VM
- **Why:** Prove model load/inference does not create a false incident.
- **Command:**
```text
BLOCKED (H4): no V3 LLM-load/latency command exists. Do not invent a command. Use the approved H4 command when it lands.
```
- **Expected output:** Approved command records LLM run(s) while no fault is injected.
- **If it fails:** Stop and paste the output to chat.

### Step 3.3 — Confirm no false incident during/after LLM load
- **Where:** VM
- **Why:** Acceptance check for `llm_running`.
- **Command:**
```bash
sqlite3 .local/mendro.db "SELECT COUNT(*) FROM metric_sample WHERE llm_running=1;"
```
- **Expected output:** Count > 0 during/after the probe window (shows LLM load was observed). This alone is not enough; also confirm no false incident in heartbeats/logs.
- **If it fails:** Stop and paste the output to chat.

### Step 3.4 — Capture heartbeat evidence
- **Where:** VM
- **Why:** Show incident state stayed normal (no false fault confirmation).
- **Command:**
```bash
tail -n 50 .local/mendro.db.lock 2>/dev/null || true
```
- **Expected output:** This command is not the heartbeat source; use the terminal output you saved. (If using systemd, use `journalctl` in Part 6.)
- **If it fails:** Stop and paste the output to chat.

> Note: the real heartbeat source for manual `mendro.run` is the terminal output. Save/copy it. If running under systemd (`mendro-agent.service`), use `sudo journalctl -u mendro-agent -n 100 --no-pager`.

---

## Part 4 — Five faults, one at a time (plan only; no execution)

**BLOCKED (H1, H2, H3):** there is no live planning command that uses real `LinuxEvidenceSource` and real trackers. Do not use `python -m mendro.planners` for this part because it requires a FakeEvidence JSON scenario (`--scenario`) and is not a live VM evidence run. Do each fault only after H1-H3 are approved and the exact V3 planning command is documented.

For every fault below, follow this pattern:
1. Inject fault (real make target).
2. Run the approved V3 live planning command (**BLOCKED until H3**).
3. Copy the plan/output.
4. Run `make fault-stop`.
5. Run `make reset`.
6. If anything is odd, restore the UTM snapshot.

### Step 4.1 — Fault: disk temp files (`disk_temp_files`)
- **Where:** VM
- **Why:** Exercise temp-growth planning.
- **Command:**
```bash
cd ~/mendro && make fault-temp
```
- **Expected output:** Fault starts (accelerated mode per Makefile).
- **If it fails:** Stop and paste the output to chat.

### Step 4.2 — Observe temp-fault effect
- **Where:** VM
- **Why:** Confirm the fault is active before planning.
- **Command:**
```bash
df -h /sandbox
```
- **Expected output:** `/sandbox` usage rises or temp-fill activity is visible.
- **If it fails:** Stop and paste the output to chat.

### Step 4.3 — Run live planning for temp fault
- **Where:** VM
- **Why:** Capture the plan for `disk_temp_files`.
- **Command:**
```text
BLOCKED (H3): run the approved V3 live planning command for fault_type=disk_temp_files. Command does not exist yet.
```
- **Expected output:** A recorded FixPlan (or a clear “no plan”) with evidence summary.
- **If it fails:** Stop and paste the output to chat.

### Step 4.4 — Stop temp fault
- **Where:** VM
- **Why:** Never leave a fault active.
- **Command:**
```bash
cd ~/mendro && make fault-stop
```
- **Expected output:** Fault process stops.
- **If it fails:** Stop and paste the output to chat.

### Step 4.5 — Reset after temp fault
- **Where:** VM
- **Why:** Return to clean baseline.
- **Command:**
```bash
cd ~/mendro && make reset
```
- **Expected output:** Reset completes successfully.
- **If it fails:** Stop and paste the output to chat.

### Step 4.6 — Fault: disk logs (`disk_logs`)
- **Where:** VM
- **Why:** Exercise log-growth planning.
- **Command:**
```bash
cd ~/mendro && make fault-logs
```
- **Expected output:** Fault starts.
- **If it fails:** Stop and paste the output to chat.

### Step 4.7 — Observe log-fault effect
- **Where:** VM
- **Why:** Confirm the fault is active.
- **Command:**
```bash
df -h /sandbox
```
- **Expected output:** `/sandbox` usage rises.
- **If it fails:** Stop and paste the output to chat.

### Step 4.8 — Run live planning for log fault
- **Where:** VM
- **Why:** Capture the plan for `disk_logs`.
- **Command:**
```text
BLOCKED (H3): run the approved V3 live planning command for fault_type=disk_logs. Command does not exist yet.
```
- **Expected output:** Plan/no-plan output recorded.
- **If it fails:** Stop and paste the output to chat.

### Step 4.9 — Stop log fault
- **Where:** VM
- **Why:** Never leave a fault active.
- **Command:**
```bash
cd ~/mendro && make fault-stop
```
- **Expected output:** Fault process stops.
- **If it fails:** Stop and paste the output to chat.

### Step 4.10 — Reset after log fault
- **Where:** VM
- **Why:** Return to clean baseline.
- **Command:**
```bash
cd ~/mendro && make reset
```
- **Expected output:** Reset completes successfully.
- **If it fails:** Stop and paste the output to chat.

### Step 4.11 — Fault: memory leak (`memory_leak`)
- **Where:** VM
- **Why:** Exercise memory-leak planning.
- **Command:**
```bash
cd ~/mendro && make fault-memory
```
- **Expected output:** Fault starts.
- **If it fails:** Stop and paste the output to chat.

### Step 4.12 — Observe memory-leak effect
- **Where:** VM
- **Why:** Confirm memory pressure/leak signal.
- **Command:**
```bash
free -m
```
- **Expected output:** Memory usage changes consistent with the fault.
- **If it fails:** Stop and paste the output to chat.

### Step 4.13 — Run live planning for memory leak
- **Where:** VM
- **Why:** Capture the plan for `memory_leak`.
- **Command:**
```text
BLOCKED (H3): run the approved V3 live planning command for fault_type=memory_leak. Command does not exist yet.
```
- **Expected output:** Plan/no-plan output recorded.
- **If it fails:** Stop and paste the output to chat.

### Step 4.14 — Stop memory fault
- **Where:** VM
- **Why:** Never leave a fault active.
- **Command:**
```bash
cd ~/mendro && make fault-stop
```
- **Expected output:** Fault process stops.
- **If it fails:** Stop and paste the output to chat.

### Step 4.15 — Reset after memory fault
- **Where:** VM
- **Why:** Return to clean baseline.
- **Command:**
```bash
cd ~/mendro && make reset
```
- **Expected output:** Reset completes successfully.
- **If it fails:** Stop and paste the output to chat.

### Step 4.16 — Fault: service down (`service_down`)
- **Where:** VM
- **Why:** Exercise service-down planning.
- **Command:**
```bash
cd ~/mendro && make fault-db
```
- **Expected output:** Fault starts (stops PostgreSQL per testbed fault).
- **If it fails:** Stop and paste the output to chat.

### Step 4.17 — Observe service-down effect
- **Where:** VM
- **Why:** Confirm the service is down.
- **Command:**
```bash
systemctl is-active postgresql || true
```
- **Expected output:** `inactive` or `failed` (not `active`) while fault is active.
- **If it fails:** Stop and paste the output to chat.

### Step 4.18 — Run live planning for service down
- **Where:** VM
- **Why:** Capture the plan for `service_down`.
- **Command:**
```text
BLOCKED (H3): run the approved V3 live planning command for fault_type=service_down. Command does not exist yet.
```
- **Expected output:** Plan/no-plan output recorded.
- **If it fails:** Stop and paste the output to chat.

### Step 4.19 — Stop service fault
- **Where:** VM
- **Why:** Never leave a fault active.
- **Command:**
```bash
cd ~/mendro && make fault-stop
```
- **Expected output:** Fault process stops.
- **If it fails:** Stop and paste the output to chat.

### Step 4.20 — Reset after service fault
- **Where:** VM
- **Why:** Return to clean baseline.
- **Command:**
```bash
cd ~/mendro && make reset
```
- **Expected output:** Reset completes successfully.
- **If it fails:** Stop and paste the output to chat.

### Step 4.21 — Fault: config error (`config_error`)
- **Where:** VM
- **Why:** Exercise config-error planning.
- **Command:**
```bash
cd ~/mendro && make fault-config
```
- **Expected output:** Fault starts.
- **If it fails:** Stop and paste the output to chat.

### Step 4.22 — Observe config-fault effect
- **Where:** VM
- **Why:** Confirm the fault is active.
- **Command:**
```bash
ls -la /sandbox/app/config
```
- **Expected output:** Config files show the injected fault state (per testbed script).
- **If it fails:** Stop and paste the output to chat.

### Step 4.23 — Run live planning for config error
- **Where:** VM
- **Why:** Capture the plan for `config_error`.
- **Command:**
```text
BLOCKED (H3): run the approved V3 live planning command for fault_type=config_error. Command does not exist yet.
```
- **Expected output:** Plan/no-plan output recorded.
- **If it fails:** Stop and paste the output to chat.

### Step 4.24 — Stop config fault
- **Where:** VM
- **Why:** Never leave a fault active.
- **Command:**
```bash
cd ~/mendro && make fault-stop
```
- **Expected output:** Fault process stops.
- **If it fails:** Stop and paste the output to chat.

### Step 4.25 — Reset after config fault
- **Where:** VM
- **Why:** Return to clean baseline.
- **Command:**
```bash
cd ~/mendro && make reset
```
- **Expected output:** Reset completes successfully.
- **If it fails:** Stop and paste the output to chat.

---

## Part 5 — Latency measurement and model-size decision (by written rule)

**Rule (fixed before measuring):** choose `qwen2.5:7b` if median warm total planning latency is < 30 seconds and there are no resource-gate refusals/timeouts on warm runs; otherwise measure one 3-4B instruct tag with the same procedure and choose it only if it passes the same rule. If neither passes, stop and escalate with the numbers.

### Step 5.1 — Measure `qwen2.5:7b`
- **Where:** VM
- **Why:** Primary model candidate.
- **Command:**
```text
BLOCKED (H4): run the approved V3 latency-measurement command for model_tag=qwen2.5:7b. Command does not exist yet.
```
- **Expected output:** JSONL/CSV rows with cold/warm runs and latency fields.
- **If it fails:** Stop and paste the output to chat.

### Step 5.2 — If needed, measure one 3-4B tag
- **Where:** VM
- **Why:** Fallback candidate only if 7B fails the rule.
- **Command:**
```text
BLOCKED (H4): run the approved V3 latency-measurement command for the selected 3-4B model tag. Command does not exist yet.
```
- **Expected output:** Same measurement format as Step 5.1.
- **If it fails:** Stop and paste the output to chat.

### Step 5.3 — Record the decision
- **Where:** VM/Mac (chat)
- **Why:** The model choice must follow the written rule.
- **Command:**
```text
No command: paste the latency summary and state which rule outcome applied. Do not choose a model by preference.
```
- **Expected output:** A clear decision: "7B passes rule" / "7B fails rule, 3-4B passes rule" / "neither passes; escalate".
- **If it fails:** Stop and paste the output to chat.

---

## Part 6 — Evidence bundle (labelled `VM output`)

### Step 6.1 — Sample count
- **Where:** VM
- **Why:** Show how much live data was collected.
- **Command:**
```bash
sqlite3 .local/mendro.db "SELECT COUNT(*) FROM metric_sample;"
```
- **Expected output:** Integer count.
- **If it fails:** Stop and paste the output to chat.

### Step 6.2 — LLM-running sample count
- **Where:** VM
- **Why:** Show LLM activity was captured.
- **Command:**
```bash
sqlite3 .local/mendro.db "SELECT COUNT(*) FROM metric_sample WHERE llm_running=1;"
```
- **Expected output:** Integer count (may be 0 if no LLM probe ran).
- **If it fails:** Stop and paste the output to chat.

### Step 6.3 — List V3 artifacts
- **Where:** VM
- **Why:** Confirm recorded outputs exist.
- **Command:**
```bash
ls -lh evaluation/v3 || true
```
- **Expected output:** Latency/plan artifacts created by approved H3/H4 commands.
- **If it fails:** Stop and paste the output to chat.

### Step 6.4 — List recorded plans
- **Where:** VM
- **Why:** Confirm plan recordings exist.
- **Command:**
```bash
ls -lh evaluation/recorded_plans || true
```
- **Expected output:** JSONL files (if any were recorded).
- **If it fails:** Stop and paste the output to chat.

### Step 6.5 — What to paste back to chat
- **Where:** VM/Mac
- **Why:** The developer needs the evidence in one place.
- **Command:**
```text
Paste back: git rev-parse --short HEAD, the outputs of Steps 6.1-6.4, the saved terminal heartbeats, any H3 plan JSON outputs, and the H4 latency summary. Label everything "VM output, pasted by developer".
```
- **Expected output:** A complete evidence bundle in chat.
- **If it fails:** Stop and paste the output to chat.

---

## Part 7 — Rollback and cleanup

### Step 7.1 — Stop any running fault
- **Where:** VM
- **Why:** Leave VM safe.
- **Command:**
```bash
cd ~/mendro && make fault-stop || true
```
- **Expected output:** No active fault remains.
- **If it fails:** Stop and paste the output to chat.

### Step 7.2 — Reset testbed
- **Where:** VM
- **Why:** Leave VM clean.
- **Command:**
```bash
cd ~/mendro && make reset
```
- **Expected output:** Reset completes.
- **If it fails:** Stop and paste the output to chat.

### Step 7.3 — Stop agent service if you used systemd
- **Where:** VM
- **Why:** Avoid stray background runs.
- **Command:**
```bash
sudo systemctl stop mendro-agent.service || true
```
- **Expected output:** Service stopped or not present.
- **If it fails:** Stop and paste the output to chat.

### Step 7.4 — Power off VM
- **Where:** VM
- **Why:** Safe state before UTM snapshot/restore.
- **Command:**
```bash
sudo poweroff
```
- **Expected output:** SSH session ends; VM powers off.
- **If it fails:** Stop and paste the output to chat.

### Step 7.5 — UTM snapshot or restore
- **Where:** Mac (UTM app)
- **Why:** Save good state or roll back bad state.
- **Command:**
```text
If V3 run was good: take UTM snapshot "v3-done". If anything is odd: restore snapshot "before-v3".
```
- **Expected output:** Snapshot taken/restored in UTM.
- **If it fails:** Stop and paste the output to chat.
