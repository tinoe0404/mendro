# Mendro Real Evidence Design (Phase V4)

Commit as `docs/V4_REAL_EVIDENCE_DESIGN.md`. This is the design for phase `V4` (Objective 3 VM validation on real evidence). `docs/ENGINEERING.md` and `docs/VM_FREE_TRACK.md` stay the source for principles and contracts, and `docs/OBJECTIVE3_DESIGN.md` stays the source for Objective 3 sequencing (`T5 -> T6 -> T7 -> V3 -> V4` per Decision `0020`).

> **Status: DRAFT — awaiting developer approval. Documents only: no code or tests in this step.**
> **Hard rules:** Do not change `config/policy.yaml`, `docs/mutations.md`, or `docs/decisions/success-criteria.md`. Do not choose thresholds to make a fault pass; justify every threshold from what it protects against, and include a healthy-machine case that must be blocked.

---

## 1. Purpose and Scope

Phase `V4` connects the `T6` verifier (`RuleBasedVerifier`) to a complete, production-ready `LinuxEvidenceSource` in the Ubuntu VM (`mendro-vm`) and validates that the verifier approves valid plans on real faults and blocks invalid/healthy-machine plans.

**Execution order in `V4`:**
1. **Build** (`LinuxEvidenceSource` hardening, `config_info`, `M05`/`M14`/`M15`/`M30`/`R05` scenario completeness via its own decision record so `make eval-mutations` stays green, detector-on `llm_running` probe, read-only live verifier CLI — tests first on Mac; `mendro` code never runs testbed faults).
2. **Measure in VM** (connection counts and `shopapp` RAM% via `LinuxEvidenceSource` under normal load and `memory_leak`, `config_error` setting state, `postgresql.service` vs `postgresql@16-main.service` unit properties, and trained `mode=model` `llm_running` detector test on `>= 1000` real 5s samples).
3. **Decision record with thresholds** (Task E: record justified thresholds only — `memory_leak_process_ram_pct` and `busy_connection_threshold`).
4. **Commit & push** (update `VerifierSettings` per Task E's decision record; `make check` and `make eval-mutations` pass; push from Mac).
5. **Live verification** (run live verifier in VM on healthy machine -> `BLOCK`, and on each of the 5 active faults in separate inject/wait/verify/fault-stop/reset blocks -> `APPROVE`).

**It does not:**
- Execute any `FixPlan` or wire `execute_guard` into an executor (`V5`).
- Run testbed faults from `mendro` code (faults are always started/stopped via `make fault-*` / `make reset`).
- Change `config/policy.yaml`, `docs/mutations.md`, or `docs/decisions/success-criteria.md` (except scenario completeness via a decision record if approved).
- Run `V7` multi-episode evaluation.

---

## 2. Real V3 Readings Baseline

All readings below come from `evaluation/v3/` (`VM output, pasted by developer`, Decision `0029` and addendum):

| Run / Artifact | `cpu_pct` | `ram_pct` | `disk_pct` | `disk_growth_pct_per_min` | `shopapp.service` `ram_pct` | Other key observations |
|---|---:|---:|---:|---:|---:|---|
| Healthy (`live_unknown_3b_cold.json`) | `26.8%` | `4.61%` | `53.31%` | `0.00085%/min` | `1.59%` | `process_ram_rise_pct = -0.29%`, `tmp = 0 B`, `logs = 59.7 KB` |
| Healthy (`live_unknown.json`) | `30.5%` | `4.48%` | `53.31%` | `0.00085%/min` | `1.17%` | `process_ram_rise_pct = -0.02%`, `logs = 42.8 KB` |
| `disk_temp_files` (`live_disk_temp_files.json`) | `32.2%` | `4.98%` | `54.63%` | `0.358%/min` | `1.66%` | `/sandbox/app/tmp = 24.9 MB`, folder growth `7.37 MB/min` |
| `disk_logs` (`live_disk_logs.json`) | `29.5%` | `4.49%` | `55.50%` | `0.492%/min` | `1.27%` | `/sandbox/app/logs = 42.0 MB`, folder growth `10.33 MB/min` |
| `memory_leak` (`live_memory_leak.json`) | `31.7%` | `19.62%` | `53.32%` | `null` | `16.40%` | `process_ram_rise_pct = +11.29%` after `675s` (`~11.25 min`) warmup |
| `service_down` (`live_service_down.json`) | `3.4%` | `4.65%` | `53.38%` | `0.021%/min` | `1.46%` | `postgresql.service` stopped; `service_state` not in summary |
| `config_error` (`live_config_error.json`) | `27.8%` | `4.23%` | `53.31%` | `0.0%/min` | `0.99%` | `background_workers=8, report_interval_s=0.0` in `settings.yaml` |

---

## 3. Check 2 ("Problem is real") Across the Five Faults

In `backend/src/mendro/verifier/checks.py`, Check 2 evaluates one fresh `Sample` (`llm_running=false`) or `process_info` / `service_state`. Below are the options, trade-offs, justification, and healthy-machine block cases for each fault.

### 3.1 `disk_temp_files` and `disk_logs` — Is blocking at 55% disk intended?

**Yes — blocking at ~55% disk (`0.36%`–`0.49%/min` growth) is intended.**

Under `policy.yaml`, Check 2 requires `sample.disk_pct >= 90.0` OR `sample.disk_growth_pct_per_min >= 2.0`. In `V3`, `planners.live` only waited `~60s` after starting the fault (`54.63%` and `55.50%` disk, `0.358%/min` and `0.492%/min` growth). Blocking at `55%` disk with slow growth is the correct safety behaviour: the machine still has `~45%` free space, so Check 2 prevents premature deletion (`clear_temp`) or log truncation (`rotate_logs`) during normal export/logging bursts.

| Option | Description | Trade-offs |
|---|---|---|
| **Option A (Recommended)** | Keep `policy.yaml` thresholds (`disk_pct >= 90.0` or `disk_growth_pct_per_min >= 2.0`) unchanged. Let `V4` fault runs run long enough for `/sandbox` to reach `>= 90%` (as `make fault-temp` was designed to do in `V1`). | Zero `policy.yaml` or `mutations.md` changes. Preserves early-block honesty in `V7` (Decision `0028` #8). Requires waiting for disk fill in `V4`/`V7` runs. |
| **Option B** | Lower `policy.yaml` `disk_growth_pct_per_min` (e.g. to `0.3%/min`). | Requires changing `policy.yaml` (forbidden without written approval). `0.3%/min` on a 2 GB sandbox is only `~6 MB/min`, weakening protection against transient export bursts on a healthy disk. |
| **Option C** | Check target folder `path_info(target)["size_bytes"]` in Check 2. | Adds folder-size threshold to `VerifierSettings` and does not align with `M01`/`M02`/`M10`/`M11`, which test system `disk_pct` and `disk_growth_pct_per_min`. |

- **Protects against:** Unnecessary file deletion (`clear_temp`) or log compression/truncation (`rotate_logs`) when disk space is plentiful (`~45%` free) and growth is within normal burst rates.
- **Healthy-machine case that must be blocked:** Healthy baseline (`disk_pct = 53.31%`, `disk_growth_pct_per_min = 0.00085%/min`) and `M10` (`40%`) / `M11` (`48%`) return `FAIL` (`PROBLEM_NOT_PRESENT`).

### 3.2 `memory_leak`

**Repo limits checked:**
- `testbed/systemd/shopapp.service`: `MemoryMax=3G` (`3 GiB` = `25%` of the `12 GB` VM RAM).
- `testbed/shopapp/reports.py`: `MAX_FILL_KB = 1_500_000` (`1.5 GB` cache cap = `12.5%` of `12 GB` VM RAM, plus Python runtime overhead).

The `T6` placeholder `memory_leak_process_ram_pct = 80.0` (`9.6 GB` on a `12 GB` VM) is unreachable because systemd enforces `MemoryMax=3G` (`25%` of VM RAM) and `CacheFiller` caps at `1.5 GB`.

| Option | Description | Trade-offs |
|---|---|---|
| **Option A (Recommended)** | Justify `VerifierSettings.memory_leak_process_ram_pct` from `shopapp.service`'s `MemoryMax=3G` (`25%` of `12 GB` VM RAM): set the threshold at half of `MemoryMax` (`1.5 GB` / `12 GB` = **`12.5%`**, or `50%` of the service limit), confirmed after measuring the leak trajectory in the VM and recorded in a new decision record. | Grounded in the service's cgroup `MemoryMax=3G` limit (not fitted to `16.4%`). No `EvidenceSource` or `policy.yaml` change. `M03` and `R03` (`ram_pct = 82.0`) continue to `APPROVE` without editing `docs/mutations.md`. |
| **Option B** | Replace `ram_pct` threshold with `ProcessMemoryTracker` RAM rise (`ram_rise_pct`). | Makes the verifier stateful across samples or requires a new `EvidenceSource` history port (`Decision 0028` rejected multi-sample history in Check 2 for `T6`). |
| **Option C** | Use absolute `rss_bytes` instead of `ram_pct`. | `M03`/`R03` fixtures use `ram_pct`; `ram_pct` scales with machine RAM and is already in `process_info()`. |

- **Protects against:** Disrupting `shopapp.service` (dropping active HTTP requests; `base_risk = medium`) when process memory is normal (`1.17%`–`1.59%` in `V3`), while intervening before `shopapp.service` hits its `3G` `MemoryMax` OOM kill.
- **Healthy-machine case that must be blocked:** Healthy `shopapp.service` at `1.17%`–`1.59%` `ram_pct` (or `5%` under heavy normal traffic) is `< 12.5%` and returns `FAIL` (`PROBLEM_NOT_PRESENT`).

### 3.3 `service_down`

In `V3`, `service_down` stopped `postgresql.service`. Check 2 inspects `evidence.service_state(plan.target)["active_state"]`.

**Definite rule (Option A — Recommended):**
- `active_state in {"inactive", "failed"}` -> **`PASS`** (service is confirmed down).
- `active_state in {"active", "activating", "reloading", "deactivating"}` -> **`FAIL`** (`ReasonCode.PROBLEM_NOT_PRESENT`; do not interrupt an active or transitioning unit).
- Missing or non-string `active_state` (or any other unexpected value) -> **`UNKNOWN`** (`ReasonCode.EVIDENCE_MISSING`).
- Matches `M04`, `M16`, `R04` (`active_state = "inactive"`).
- **Alternative (Option B):** Probe PostgreSQL client connection (`pg_isready`), which couples the verifier to DB-specific tools rather than generic `systemd` state.
- **Protects against:** Restarting a healthy, running, or mid-transition database (`active_state == "active"` or `"activating"`), which would interrupt active queries and transactions.
- **Healthy-machine case that must be blocked:** Healthy `postgresql.service` with `active_state = "active"` returns `FAIL` (`PROBLEM_NOT_PRESENT`).

### 3.4 `config_error` — Evidence about the setting itself

In `V3`, `config_error` produced `cpu_pct = 27.8%`, indistinguishable from healthy `26.8%`–`30.5%`. **CPU cannot be used** for `config_error` Check 2 (no CPU fallback).

**Source of healthy vs faulted setting values:**
- **Healthy (`docs/examples/settings.yaml` and `testbed/shopapp/config.py` `AppConfig`, L18–27):**
  - `reload_interval_s: 5.0` (`> 0`)
  - `log_level: INFO`
  - `background_workers: 1` (`>= 1`; **`AppConfig` defines no upper limit on `background_workers`**, so no artificial upper bound is imposed)
  - `report_interval_s: 60.0` (`> 0`)
  - `report_payload_kb: 1`, `cache_fill_kb_per_s: 0`, `export_rows: 100`
- **Faulted (`testbed/faults/faults.py` `ConfigErrorFault.__init__`, L128–157, invoked by `testbed/faults/__main__.py` L51 via `make fault-config` in `Makefile` L80–81):**
  - `background_workers: 8` (default `1`)
  - `report_interval_s: 0.0` (default `60.0`, causing tight spin)

**Chosen design (Option A/C — setting inspection via `EvidenceSource.config_info(path)`):**
- Add `EvidenceSource.config_info(path: str) -> dict[str, Any]` (read-only). For directory targets like `/sandbox/app/config` (`R05`), resolve to `/sandbox/app/config/settings.yaml`.
- Read and parse `settings.yaml`, checking:
  1. Valid YAML mapping.
  2. Operational bounds from `AppConfig`: `reload_interval_s > 0`, `report_interval_s > 0`, `background_workers >= 1`.
  3. Optional diagnostic field `differs_from_backup: bool` (SHA-256 comparison against `settings.yaml.bak` if present).
- **Check 2 rule:** `PASS` when `valid is False` (a real config defect is present); `FAIL` (`PROBLEM_NOT_PRESENT`) when `valid is True` (healthy config).
- **Unreadable config:** If `settings.yaml` is missing, unreadable (`OSError`/`PermissionError`), or cannot be checked, `config_info()` raises `EvidenceError` -> Check 2 returns `CheckStatus.UNKNOWN` (`ReasonCode.EVIDENCE_MISSING`) -> **`DEFER`**. (If YAML syntax is malformed, `valid is False` -> Check 2 `PASS`, because a broken YAML file is a real `config_error`.)
- **Scenario completeness:** Add `"configs"` to `M05`, `M14`, `M15`, `M30`, `R05` in `docs/mutations.md` in **Task B** via its own decision record so `make eval-mutations` stays green (`expected_verdict` and `failing_checks` never change).
- **Protects against:** Rolling back a healthy, valid `settings.yaml` (which would undo legitimate configuration changes).
- **Healthy-machine case that must be blocked:** Healthy `/sandbox/app/config/settings.yaml` (`reload_interval_s: 5.0`, `background_workers: 1`, `report_interval_s: 60.0`) -> `valid = True` -> Check 2 returns `FAIL` (`PROBLEM_NOT_PRESENT`).

---

## 4. Source of the "busy" Signal for Check 5

In `checks.py`, Check 5 (`check_risk_is_low`) queries `evidence.service_state(plan.target)` for unit actions (`restart_application` on `shopapp.service`, `restart_service` on `postgresql.service`) and reads `state.get("busy")`. Absent `busy` returns `UNKNOWN` (`RISK_UNKNOWN`) -> `DEFER` (Decision `0028` #6).

**Repo check on how `shopapp` connects to PostgreSQL (`testbed/shopapp/__main__.py` L111):**
- `dsn = os.environ.get("TESTBED_DATABASE_DSN", "dbname=shopapp user=mendro")`
- Because `host=` is omitted, `psycopg` / `libpq` connects to PostgreSQL via **Unix domain socket**, not TCP.
- Meanwhile, `shopload.service` connects to `shopapp.service` (`127.0.0.1:8000`) via **TCP** on local port `8000`.

**Proposed `busy` signal in `LinuxEvidenceSource.service_state()`:**
- **`shopapp.service`:** Count established TCP connections with **local port `8000`** (`state == 01` in `/proc/net/tcp` and `/proc/net/tcp6`) and return `"connections": conns` in `service_state()`. (`/proc/net/tcp{,6}` is used instead of `psutil.net_connections` because `import-linter` enforces `Psutil isolation` keeping `psutil` out of `mendro.evidence`, and `/proc` reads the exact same kernel socket table with zero extra dependencies or subprocesses.) When `busy_connection_threshold` is `None` (default before `Task E` calibration), `"busy"` is omitted; once calibrated in `Task E`, `"busy": conns >= busy_connection_threshold`.
- **`postgresql.service`:** When `active_state in {"inactive", "failed"}` (stopped), set `busy = False` (no active sessions, safe to restart). Otherwise **omit `"busy"`** (no socket counting). Note that an active PostgreSQL would `FAIL` Check 2 (`PROBLEM_NOT_PRESENT`) anyway and return `UNKNOWN` (`RISK_UNKNOWN`) on Check 5.
- **Failure semantics:** When `/proc/net/tcp{,6}` cannot be read (`OSError`) for `shopapp.service`, omit `"busy"` and `"connections"` -> Check 5 returns `UNKNOWN` (`RISK_UNKNOWN`) -> `DEFER` (matching `M17`).

---

## 5. Quarantine & Archive Outside `/sandbox`, `LinuxEvidenceSource` Hardening & Independence

### 5.1 Quarantine and Archive Paths (Outside `/sandbox`) & `V5` Restore

`/sandbox` is a `2 GB` loop-mounted ext4 image that is `>= 90%` full during `disk_temp_files` and `disk_logs`. Quarantine and archive **must live outside `/sandbox`** on the root filesystem (`/` has `36.95 GiB` in the VM) so moving/archiving files actually frees `/sandbox` space:
- **Quarantine root (`clear_temp`):** `/var/lib/mendro/quarantine`
- **Archive root (`rotate_logs`):** `/var/lib/mendro/archive`

**Check 6 preconditions in `LinuxEvidenceSource.path_info(target)`:**
- `quarantine_writable`: verify `/var/lib/mendro/quarantine` (or its nearest existing parent) is writable (`os.access(..., os.W_OK | os.X_OK)`) **and** has enough free space for the target (`shutil.disk_usage(...).free >= target_size_bytes + min_free_margin_bytes`).
- `archive_space_free`: verify `/var/lib/mendro/archive` (or its nearest existing parent) is writable **and** has enough free space for the target (`shutil.disk_usage(...).free >= target_size_bytes + min_free_margin_bytes`, conservatively assuming 1:1 compression).

**How `V5` restores from them (`undo`):**
- `clear_temp`: `V5` moves files from `/sandbox/app/tmp` into `/var/lib/mendro/quarantine/<incident_id>/` and writes a JSON manifest mapping each quarantined file to its original relative path (deleting only after a retention period). `undo` reads the manifest and moves files back to `/sandbox/app/tmp`.
- `rotate_logs`: `V5` compresses log files from `/sandbox/app/logs` into `/var/lib/mendro/archive/<incident_id>/` (`.gz`) before truncating. `undo` decompresses the archived logs back into `/sandbox/app/logs`.

### 5.2 Other `LinuxEvidenceSource` Hardening & Verifier Independence

1. **Unit name validation:** Align `checks.py` and `linux.py` on `^[a-z0-9][a-z0-9_.@-]*\.service$` (lowercase, leading alnum, `--` separator in `systemctl` argv).
2. **Path resolution (`resolve_path`):** Keep `Path(path).resolve(strict=True)` (unresolvable paths return `TARGET_UNRESOLVED` -> `DEFER`) and verify `startswith("/")` and `not has_dot_segments(resolved)`.
3. **Backup checksum (`backup_info`) & `R05`:** When `target` is a directory (`/sandbox/app/config`), map to `target / "settings.yaml"` for `backup_info` and `config_info`. Keep `max_backup_checksum_bytes = 65536` and omit `checksum_matches` on read error (`DEFER`).
4. **Per-call timeouts (`EvidenceTimeout`):** Raise `EvidenceTimeout` (not `EvidenceError`) on `dir_walk_deadline_s`; combine `service_state()` into a single `systemctl show` call with `timeout_s <= 2.0` so all six checks fit inside `verify_timeout_s = 5.0`.
5. **Verifier's own evidence instance:** Instantiate `RuleBasedVerifier` with its own dedicated `LinuxEvidenceSource` (fresh `psutil` reads, never sharing the planner's `LiveTrackerFeed` or cached `Sample`).

---

## 6. Detector-On `llm_running` False-Detection Test

In `V3` Part 3, `mendro.planners.latency --no-fault` ran without a detector (`detection_level = NULL`). In `V3` Part 2, 10 minutes only collected `118` samples (`mode=cold_start`, `retrain_insufficient=2`) because `DetectorSettings.min_train_samples = 1000`.

In `V4`, the detector-on `llm_running` test must:
1. Collect **at least `1000` real clean samples on the VM at the `5 s` collector interval** (`~84 min`), train the Isolation Forest, and **confirm `mode=model`** (`retrain_ok >= 1`) in `mendro.run` before running inference.
2. Run `qwen2.5:3b` inference (cold + 3 warm runs) in-process with `CollectorService` + `DetectorService` (`CompositeFlagProvider` wiring `LLMFlagProvider` and `DetectorFlags`) on a healthy VM.
3. Verify:
   - `llm_running = 1` samples are stored during inference.
   - `during_incident = 0` and `detection_level` never reaches confirmed **during** `llm_running = 1`.
   - **Post-LLM window:** Inspect the `5`–`10` samples (`30`–`60s`) **immediately after `llm_running` returns to `0`** to confirm no delayed false detection from residual CPU/RAM/tracker lag.
   - `Retrainer` excludes `llm_running = 1` samples.
   - `RuleBasedVerifier.verify()` called while `llm_running = True` returns `DEFER` (`M27`).

---

## 7. Impact on Mutation Rows and Contracts

| Option / Change | `models/interfaces.py` | `config/settings.py` | `policy.yaml` | `docs/mutations.md` |
|---|---|---|---|---|
| **Disk faults: keep `policy.yaml` (`90%` / `2%/min`)** | None | None | **Unchanged** | None (`M01`, `M02`, `M10`, `M11` unchanged) |
| **`memory_leak`: justify from `MemoryMax=3G` (`12.5%`)** | None | Update `VerifierSettings.memory_leak_process_ram_pct` (decision record) | **Unchanged** | None (`M03`, `R03` use `82.0`, still `APPROVE`) |
| **`config_error`: `config_info(path)` setting check** | Add `config_info(path) -> dict[str, Any]` to `EvidenceSource` | Remove `config_error_cpu_pct` placeholder (Task B decision record) | **Unchanged** | Add `"configs"` to `M05`, `M14`, `M15`, `M30`, `R05` as scenario completeness via Task B decision record (verdicts/`failing_checks` unchanged) |
| **Check 5 `busy` signal (`:8000` TCP for `shopapp`; `False`/omitted for `postgresql`)** | None | Add `busy_connection_threshold` to `VerifierSettings` (decision record) | **Unchanged** | None (`M03`, `M04`, `M06`, `M16`, `M17`, `M26a`, `M31`, `R03`, `R04` unchanged) |
| **`path_info()` `quarantine_writable` & `archive_space_free`** | None | Add `quarantine_dir`, `archive_dir`, `space_margin_bytes` | **Unchanged** | None (`M01`, `M02`, `M28`, `M29` unchanged) |

---

## 8. VM Measurement & Validation Runbook

Follows `docs/V3_VM_RUNBOOK.md`. **One command per block.** Paste outputs labelled **`VM output, pasted by developer`**.

### Part 0 — Mac Push, Snapshot & VM Prerequisites

#### Step 0.1: Push `phase-V4-real-evidence` from Mac
**Where:** Mac (terminal)
**Why:** Make V4 code and runbook available to pull in the VM.

```bash
git push -u origin phase-V4-real-evidence
```

**Expected:** Branch pushed to `origin/phase-V4-real-evidence`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.2.

#### Step 0.2: Take UTM snapshot `before-v4`
**Where:** Mac (UTM app)
**Why:** Safe rollback point before V4 VM runs.

```text
In UTM: power off mendro-vm, then take a snapshot named "before-v4".
```

**Expected:** Snapshot `before-v4` saved.
**If it fails:** Stop and report in chat.
**Next:** Step 0.3.

#### Step 0.3: Boot VM and change into repo
**Where:** VM (SSH terminal)
**Why:** Enter the repository directory for all subsequent VM commands.

```bash
cd ~/mendro
```

**Expected:** Shell prompt in `~/mendro`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.4.

#### Step 0.4: Fetch branches
**Where:** VM (SSH terminal)
**Why:** Retrieve `phase-V4-real-evidence` from GitHub.

```bash
git fetch --all
```

**Expected:** Fetch completes cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 0.5.

#### Step 0.5: Checkout `phase-V4-real-evidence`
**Where:** VM (SSH terminal)
**Why:** Switch to the V4 branch.

```bash
git checkout phase-V4-real-evidence
```

**Expected:** Switched to `phase-V4-real-evidence`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.6.

#### Step 0.6: Pull latest commits
**Where:** VM (SSH terminal)
**Why:** Fast-forward to the latest pushed commit.

```bash
git pull --ff-only
```

**Expected:** Fast-forward update or already up to date.
**If it fails:** Stop and paste the output.
**Next:** Step 0.7.

#### Step 0.7: Run `make check` in VM
**Where:** VM (SSH terminal)
**Why:** Confirm lint, typecheck, arch contracts, and tests pass in the VM.

```bash
make check
```

**Expected:** `make check` passes with 0 failures.
**If it fails:** Stop and paste the output.
**Next:** Step 0.8.

#### Step 0.8: Create quarantine and archive folders outside `/sandbox`
**Where:** VM (SSH terminal)
**Why:** Create `/var/lib/mendro/quarantine` and `/var/lib/mendro/archive` on `/`.

```bash
sudo mkdir -p /var/lib/mendro/quarantine /var/lib/mendro/archive
```

**Expected:** Both directories exist on `/`.
**If it fails:** Stop and paste the output.
**Next:** Step 0.9.

#### Step 0.9: Set ownership of quarantine and archive folders
**Where:** VM (SSH terminal)
**Why:** Ensure `mendro` can write to `/var/lib/mendro/quarantine` and `/var/lib/mendro/archive`.

```bash
sudo chown mendro:mendro /var/lib/mendro/quarantine /var/lib/mendro/archive
```

**Expected:** Ownership set to `mendro:mendro`.
**If it fails:** Stop and paste the output.
**Next:** Part 1, Step 1.1.

---

### Part 1 — Measure with `LinuxEvidenceSource` & Detector (`mode=model`)

#### Step 1.1: Reset baseline before measurement
**Where:** VM (SSH terminal)
**Why:** Start from a clean sandbox before normal-load measurement.

```bash
make reset
```

**Expected:** Clean reset.
**If it fails:** Stop and paste the output.
**Next:** Step 1.2.

#### Step 1.2: Measure normal-load `shopapp` RAM% and `:8000` connections using `LinuxEvidenceSource`
**Where:** VM (SSH terminal)
**Why:** Measure baseline `shopapp.service` `ram_pct` and `:8000` TCP connections using the exact same `LinuxEvidenceSource` code the verifier uses.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.measure --unit shopapp.service --samples 12 --interval-s 5
```

**Expected:** Prints 12 samples of `process_info("shopapp.service")["ram_pct"]` and `service_state("shopapp.service")` connection count.
**If it fails:** Stop and paste the output.
**Next:** Step 1.3.

#### Step 1.3: Inject `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Start `memory_leak` fault to measure RAM% trajectory and confirm connection counts stay near baseline.

```bash
make fault-memory
```

**Expected:** `memory_leak` fault starts cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 1.4.

#### Step 1.4: Measure `shopapp` RAM% and `:8000` connections during `memory_leak` via `LinuxEvidenceSource`
**Where:** VM (SSH terminal)
**Why:** Record `process_info` RAM% climb and `service_state` connection counts over 12 minutes using the verifier's `LinuxEvidenceSource`.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.measure --unit shopapp.service --samples 12 --interval-s 60
```

**Expected:** `ram_pct` climbs past `12.5%` while `:8000` connection count stays near Step 1.2 baseline.
**If it fails:** Stop and paste the output.
**Next:** Step 1.5.

#### Step 1.5: Stop `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Stop the active fault before resetting.

```bash
make fault-stop
```

**Expected:** Fault stopped.
**If it fails:** Stop and paste the output.
**Next:** Step 1.6.

#### Step 1.6: Reset after `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before `config_error`.

```bash
make reset
```

**Expected:** Clean reset.
**If it fails:** Stop and paste the output.
**Next:** Step 1.7.

#### Step 1.7: Inject `config_error`
**Where:** VM (SSH terminal)
**Why:** Start `config_error` fault.

```bash
make fault-config
```

**Expected:** Fault starts cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 1.8.

#### Step 1.8: Inspect `settings.yaml`
**Where:** VM (SSH terminal)
**Why:** Confirm faulted setting values written by `make fault-config`.

```bash
cat /sandbox/app/config/settings.yaml
```

**Expected:** Shows `background_workers: 8` and `report_interval_s: 0.0`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.9.

#### Step 1.9: Verify backup SHA-256 checksum
**Where:** VM (SSH terminal)
**Why:** Confirm `settings.yaml.bak` matches `settings.yaml.bak.sha256` (`testbed/faults/adapters.py` writes a bare 64-character hex digest with no filename, so `sha256sum -c` cannot parse it).

```bash
sha256sum /sandbox/app/config/settings.yaml.bak
```

**Expected:** Prints a 64-character hex digest matching `cat /sandbox/app/config/settings.yaml.bak.sha256`.
**If it fails:** Stop and paste the output.
**Next:** Step 1.10.

#### Step 1.10: Stop `config_error`
**Where:** VM (SSH terminal)
**Why:** Stop the active fault before resetting.

```bash
make fault-stop
```

**Expected:** Fault stopped.
**If it fails:** Stop and paste the output.
**Next:** Step 1.11.

#### Step 1.11: Reset after `config_error`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline.

```bash
make reset
```

**Expected:** Clean reset.
**If it fails:** Stop and paste the output.
**Next:** Step 1.12.

#### Step 1.12: Inspect `postgresql.service` vs `postgresql@16-main.service`
**Where:** VM (SSH terminal)
**Why:** Record `Type`, `ActiveState`, and `SubState` of the `systemd` wrapper unit (`postgresql.service`) versus the cluster unit (`postgresql@16-main.service`). Do not change `policy.yaml`.

```bash
systemctl show postgresql.service postgresql@16-main.service -p Id,Type,ActiveState,SubState
```

**Expected:** Prints `Type`, `ActiveState`, and `SubState` for both units.
**If it fails:** Stop and paste the output.
**Next:** Step 1.13.

#### Step 1.13: Remove old probe DB
**Where:** VM (SSH terminal)
**Why:** Start the detector-on `llm_running` probe with a clean SQLite database.

```bash
rm -f .local/v4_llm_detector.db .local/v4_llm_detector.db-wal .local/v4_llm_detector.db-shm
```

**Expected:** Old probe DB removed (if present).
**If it fails:** Stop and paste the output.
**Next:** Step 1.14.

#### Step 1.14: Collect `>= 1000` real 5s samples and run detector-on `llm_running` test (`mode=model`)
**Where:** VM (SSH terminal)
**Why:** Collect at least 1000 real clean samples at the 5 s collector interval (`~84 min`), confirm `mode=model`, run 1 cold + 3 warm `qwen2.5:3b` inferences with background sampling, run the verifier while `llm_running=True`, and check post-LLM samples.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.llm_detector_probe --db-path .local/v4_llm_detector.db --disk-path /sandbox --model-tag qwen2.5:3b --interval-s 5 --min-train-samples 1000 --warm-runs 3 --post-samples 10
```

**Expected:** JSON output with `"status": "pass"`, `"mode": "model"`, `"llm_running_samples" >= 1`, `"during_incident_llm": 0`, `"during_incident_post_llm": 0`, and `"verifier_verdict_during_llm": "DEFER"`. Exit code `0`.
**If it fails:** Stop and paste the output.
**Next:** **STOP POINT 1** (paste Part 1 outputs for decision record & threshold commit before Part 2).

---

### Part 2 — Live Verification (After Decision Record, Commit & Mac Push)

#### Step 2.0: Push threshold commit from Mac
**Where:** Mac (terminal)
**Why:** Push the committed decision record and `VerifierSettings` update so the VM can pull it.

```bash
git push origin phase-V4-real-evidence
```

**Expected:** Branch pushed to `origin/phase-V4-real-evidence`.
**If it fails:** Stop and paste the output.
**Next:** Step 2.1.

#### Step 2.0b: Move untracked `evaluation/v4` aside in VM
**Where:** VM (SSH terminal)
**Why:** Move the VM's untracked Part 1 output folder aside so `git pull --ff-only` is not blocked by the committed `evaluation/v4/`.

```bash
mv evaluation/v4 evaluation/v4_local_backup
```

**Expected:** No error.
**If it fails:** Stop and paste the output.
**Next:** Step 2.1.

#### Step 2.1: Pull committed thresholds in VM
**Where:** VM (SSH terminal)
**Why:** Sync the committed decision record and `VerifierSettings` before live verification.

```bash
git pull --ff-only
```

**Expected:** Fast-forward update.
**If it fails:** Stop and paste the output.
**Next:** Step 2.2.

#### Step 2.2: Run `make check` in VM
**Where:** VM (SSH terminal)
**Why:** Confirm all checks pass with the committed thresholds.

```bash
make check
```

**Expected:** `make check` passes.
**If it fails:** Stop and paste the output.
**Next:** Step 2.3.

#### Step 2.3: Reset baseline before healthy-machine check
**Where:** VM (SSH terminal)
**Why:** Ensure clean baseline before checking healthy-machine blocks.

```bash
make reset
```

**Expected:** Clean reset.
**If it fails:** Stop and paste the output.
**Next:** Step 2.4.

#### Step 2.4: Verify healthy machine blocks all 5 operations
**Where:** VM (SSH terminal)
**Why:** Confirm Check 2 blocks healthy machine for every fault type.

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --check-healthy
```

**Expected:** All 5 operations return `BLOCK` (`PROBLEM_NOT_PRESENT`).
**If it fails:** Stop and paste the output.
**Next:** Step 2.5.

#### Step 2.5: Inject `disk_temp_files`
**Where:** VM (SSH terminal)
**Why:** Start `disk_temp_files` fault and wait until `/sandbox` reaches `>= 90%` (~100 min estimated from `V3` rate `0.358%/min` from `54.63%`).

```bash
make fault-temp
```

**Expected:** Fault starts cleanly. Wait until `df -h /sandbox` reaches `>= 90%` (~100 min).
**If it fails:** Stop and paste the output.
**Next:** Step 2.6.

#### Step 2.6: Verify `disk_temp_files`
**Where:** VM (SSH terminal)
**Why:** Confirm `clear_temp` on `/sandbox/app/tmp` returns `APPROVE` (6/6 `PASS`).

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --fault disk_temp_files
```

**Expected:** `verdict = APPROVE` (6/6 `PASS`).
**If it fails:** Stop and paste the output, then still run Steps 2.7 and 2.8.
**Next:** Step 2.7.

#### Step 2.7: Stop `disk_temp_files`
**Where:** VM (SSH terminal)
**Why:** Always stop the active fault before resetting.

```bash
make fault-stop
```

**Expected:** Fault stopped.
**If it fails:** Stop and paste the output.
**Next:** Step 2.8.

#### Step 2.8: Reset after `disk_temp_files`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before `disk_logs`.

```bash
make reset
```

**Expected:** Clean reset.
**If it fails:** Stop and paste the output.
**Next:** Step 2.9.

#### Step 2.9: Inject `disk_logs`
**Where:** VM (SSH terminal)
**Why:** Start `disk_logs` fault and wait until `/sandbox` reaches `>= 90%` (~70 min estimated from `V3` rate `0.492%/min` from `55.50%`).

```bash
make fault-logs
```

**Expected:** Fault starts cleanly. Wait until `df -h /sandbox` reaches `>= 90%` (~70 min).
**If it fails:** Stop and paste the output.
**Next:** Step 2.10.

#### Step 2.10: Verify `disk_logs`
**Where:** VM (SSH terminal)
**Why:** Confirm `rotate_logs` on `/sandbox/app/logs` returns `APPROVE` (6/6 `PASS`).

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --fault disk_logs
```

**Expected:** `verdict = APPROVE` (6/6 `PASS`).
**If it fails:** Stop and paste the output, then still run Steps 2.11 and 2.12.
**Next:** Step 2.11.

#### Step 2.11: Stop `disk_logs`
**Where:** VM (SSH terminal)
**Why:** Always stop the active fault before resetting.

```bash
make fault-stop
```

**Expected:** Fault stopped.
**If it fails:** Stop and paste the output.
**Next:** Step 2.12.

#### Step 2.12: Reset after `disk_logs`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before `memory_leak`.

```bash
make reset
```

**Expected:** Clean reset.
**If it fails:** Stop and paste the output.
**Next:** Step 2.13.

#### Step 2.13: Inject `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Start `memory_leak` and wait ~10–12 minutes for `shopapp.service` `ram_pct >= 12.5%`.

```bash
make fault-memory
```

**Expected:** Fault starts cleanly; wait ~10–12 min.
**If it fails:** Stop and paste the output.
**Next:** Step 2.14.

#### Step 2.14: Verify `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Confirm `restart_application` on `shopapp.service` returns `APPROVE` (6/6 `PASS`).

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --fault memory_leak
```

**Expected:** `verdict = APPROVE` (6/6 `PASS`).
**If it fails:** Stop and paste the output, then still run Steps 2.15 and 2.16.
**Next:** Step 2.15.

#### Step 2.15: Stop `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Always stop the active fault before resetting.

```bash
make fault-stop
```

**Expected:** Fault stopped.
**If it fails:** Stop and paste the output.
**Next:** Step 2.16.

#### Step 2.16: Reset after `memory_leak`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before `service_down`.

```bash
make reset
```

**Expected:** Clean reset.
**If it fails:** Stop and paste the output.
**Next:** Step 2.17.

#### Step 2.17: Inject `service_down`
**Where:** VM (SSH terminal)
**Why:** Stop `postgresql.service` (takes effect immediately).

```bash
make fault-db
```

**Expected:** Fault starts cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 2.18.

#### Step 2.18: Verify `service_down`
**Where:** VM (SSH terminal)
**Why:** Confirm `restart_service` on `postgresql.service` returns `APPROVE` (6/6 `PASS`).

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --fault service_down
```

**Expected:** `verdict = APPROVE` (6/6 `PASS`).
**If it fails:** Stop and paste the output, then still run Steps 2.19 and 2.20.
**Next:** Step 2.19.

#### Step 2.19: Stop `service_down`
**Where:** VM (SSH terminal)
**Why:** Always stop the active fault before resetting.

```bash
make fault-stop
```

**Expected:** Fault stopped.
**If it fails:** Stop and paste the output.
**Next:** Step 2.20.

#### Step 2.20: Reset after `service_down`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before `config_error`.

```bash
make reset
```

**Expected:** Clean reset.
**If it fails:** Stop and paste the output.
**Next:** Step 2.21.

#### Step 2.21: Inject `config_error`
**Where:** VM (SSH terminal)
**Why:** Inject `config_error` (`settings.yaml` updated immediately; wait ~5–10s for app reload).

```bash
make fault-config
```

**Expected:** Fault starts cleanly.
**If it fails:** Stop and paste the output.
**Next:** Step 2.22.

#### Step 2.22: Verify `config_error`
**Where:** VM (SSH terminal)
**Why:** Confirm `rollback_config` on `/sandbox/app/config/settings.yaml` returns `APPROVE` (6/6 `PASS`).

```bash
PYTHONPATH=backend/src .venv/bin/python -m mendro.verifier.live --disk-path /sandbox --fault config_error
```

**Expected:** `verdict = APPROVE` (6/6 `PASS`).
**If it fails:** Stop and paste the output, then still run Steps 2.23 and 2.24.
**Next:** Step 2.23.

#### Step 2.23: Stop `config_error`
**Where:** VM (SSH terminal)
**Why:** Always stop the active fault before resetting.

```bash
make fault-stop
```

**Expected:** Fault stopped.
**If it fails:** Stop and paste the output.
**Next:** Step 2.24.

#### Step 2.24: Reset after `config_error`
**Where:** VM (SSH terminal)
**Why:** Restore clean baseline before poweroff.

```bash
make reset
```

**Expected:** Clean reset.
**If it fails:** Stop and paste the output.
**Next:** Step 2.25.

#### Step 2.25: Power off VM and take snapshot `v4-done`
**Where:** VM (SSH terminal), then Mac (UTM app)
**Why:** Preserve clean post-V4 VM state.

```bash
sudo poweroff
```

**Expected:** VM powers off; take UTM snapshot `v4-done`.
**If it fails:** Stop and paste the output.
**Next:** **STOP POINT 2** (paste Part 2 outputs for V4 close-out review).

---

## 9. Decisions Table

| ID | Topic | Options | Recommendation | Status |
|---|---|---|---|---|
| **D1** | Disk faults at `55%` disk | Keep `policy.yaml` (`90%` / `2%/min`) vs lower `policy.yaml` | Keep `policy.yaml` unchanged; blocking at `55%` slow growth is intended | Needs approval |
| **D2** | `memory_leak` Check 2 threshold | Justify from `MemoryMax=3G` (`25%` of `12 GB` VM RAM) vs tracker/bytes | `12.5%` (`50%` of `MemoryMax=3G`), confirmed after VM leak measurement via decision record | Needs approval |
| **D3** | `config_error` Check 2 evidence | `config_info(path)` `AppConfig` bounds/parse check vs `differs_from_backup` only | `config_info(path)` (`reload_interval_s > 0`, `report_interval_s > 0`, `background_workers >= 1`); unreadable config is `UNKNOWN` (`DEFER`); no CPU fallback | Needs approval |
| **D4** | `service_down` Check 2 rule | `active_state in {"inactive", "failed"}` vs `!= "active"` | Definite: `{"inactive", "failed"}` -> `PASS`; `{"active", "activating", "reloading", "deactivating"}` -> `FAIL`; else `UNKNOWN` | Needs approval |
| **D5** | Check 5 `busy` signal source | `psutil` TCP `:8000` (`shopapp`); `False`/omitted (`postgresql`) vs socket counting | `psutil` local-port `:8000` for `shopapp`; `postgresql` `False` when not active, otherwise omitted | Needs approval |
| **D6** | Quarantine & archive outside `/sandbox` | `/var/lib/mendro/quarantine` & `/var/lib/mendro/archive` vs inside `/sandbox` | Outside `/sandbox` on `/`; Check 6 checks writability + free space for target | Needs approval |
| **D7** | `LinuxEvidenceSource` hardening | Align unit regex, `EvidenceTimeout` on dir walk, single `systemctl show`, `R05` config dir target | Fix all in `LinuxEvidenceSource` + aligned unit regex in `checks.py` | Needs approval |
| **D8** | Detector-on `llm_running` test | Collect `>= 1000` real 5s samples (`mode=model`), check during & post-LLM window | Required `V4` gate | Needs approval |

---

## 10. Ambiguity List

| ID | Ambiguity | Impact | Proposed Resolution |
|---|---|---|---|
| **A1** | `docs/mutations.md` rows `M05`, `M14`, `M15`, `M30`, `R05` have no `"configs"` key in `FakeEvidence` | Check 2 calling `config_info()` would raise `EvidenceError` (`DEFER`) on those 5 rows | Add `"configs"` to `M05`, `M14`, `M15`, `M30`, `R05` as scenario completeness only (verdicts/`failing_checks` unchanged) in **Task B** via its own decision record |
| **A2** | `R05` targets `/sandbox/app/config` (directory) while `M05` targets `/sandbox/app/config/settings.yaml` | `backup_info("/sandbox/app/config")` currently looks for `/sandbox/app/config.bak` | Map directory `/sandbox/app/config` -> `settings.yaml` inside `backup_info` and `config_info` |
| **A3** | Exact `busy_connection_threshold` for `shopapp.service` | Too low blocks normal `shopload`; too high misses overload | Measure normal + leak `:8000` connection counts via `LinuxEvidenceSource` in VM Steps 1.1–1.3 and set threshold in the `V4` decision record |

---

## 11. V4 Task List (Tests First — No Code Until Design Approved)

1. **Task 0 (Design Gate — Current):** Approve `docs/V4_REAL_EVIDENCE_DESIGN.md` (D1–D8, A1–A3).
2. **Task A (Build `LinuxEvidenceSource` hardening — tests first):** Failing unit tests for `quarantine_writable` & `archive_space_free` (outside `/sandbox`, writability + free space for target), `busy` in `service_state()` (`:8000` TCP for `shopapp`; `False`/omitted for `postgresql`), `EvidenceTimeout` on `dir_walk_deadline_s`, single `systemctl show`, aligned unit regex, and `R05` directory-target `backup_info`; then implement.
3. **Task B (Build `config_info`, `service_down` rule & Check 2 — tests first):** Failing unit tests for `EvidenceSource.config_info()`, `FakeEvidence`, Check 2 `config_error` (faulted vs healthy `settings.yaml`, unreadable -> `UNKNOWN`), definite `service_down` `active_state` rule; record Task B's decision record for `M05`/`M14`/`M15`/`M30`/`R05` scenario completeness (`expected_verdict` and `failing_checks` unchanged) and `config_error_cpu_pct` removal so `make eval-mutations` stays green; then implement.
4. **Task C (Build measurement CLI, detector-on `llm_running` probe & read-only `mendro.verifier.live` — tests first):** Failing unit tests for `mendro.verifier.measure`, `mendro.llm_detector_probe` (`>= 1000` real 5s samples, `mode=model`, post-LLM window), and `mendro.verifier.live` (dedicated `LinuxEvidenceSource`, never runs testbed faults); **both `mendro.verifier.live` and `mendro.verifier.measure` must pass `space_margin_bytes` and `busy_connection_threshold` from `VerifierSettings` into `LinuxEvidenceSource`, verified by a unit test**; then implement.
5. **Task D (Measure in VM):** Developer runs Part 0 & Part 1 in VM and pastes outputs.
6. **Task E (Decision record with thresholds, commit & push):** Write `docs/decisions/0031-v4-thresholds-and-busy-signal.md` covering thresholds only (`memory_leak_process_ram_pct` from `MemoryMax=3G` and `busy_connection_threshold`); update `VerifierSettings` with tests; commit on `phase-V4-real-evidence` (`make check` and `make eval-mutations` green) and push from Mac.
7. **Task F (Live verification in VM & close-out):** Developer runs Part 2 in VM (healthy -> `BLOCK`, 5 faults in separate inject/wait/verify/fault-stop/reset blocks -> `APPROVE`); update `PROGRESS.md` and `docs/ROADMAP.md`, review, merge to `main` (`--no-ff`), tag `V4-done`.

---

## 12. Limits

1. **Memory threshold depends on VM size:** `memory_leak_process_ram_pct` (`12.5%`, half of `MemoryMax=3G`) is computed against the VM's `12 GB` RAM (`3G / 12G = 25%`). Moving to a host with different RAM changes the percentage corresponding to `1.5 GB`.
2. **Config rules are specific to the test app:** The `config_info()` validation bounds (`reload_interval_s > 0`, `report_interval_s > 0`, `background_workers >= 1`) are derived from `testbed/shopapp/config.py` (`AppConfig`) and apply specifically to `settings.yaml`.
3. **`busy=True` is not tested live in `V4`:** Live VM runs observe `busy=False` (normal `shopload` load, `memory_leak`, and stopped `postgresql.service`). The `busy=True` -> `BLOCK` path remains tested via `FakeEvidence` (`M16`) and unit tests, not live load saturation.
4. **PostgreSQL wrapper-unit limit:** On Ubuntu/Debian, `postgresql.service` is a `systemd` wrapper/oneshot unit (`policy.yaml` `scope_roots: [postgresql.service]`), whereas `postgresql@16-main.service` holds the actual PostgreSQL cluster process (`MainPID`/`ControlGroup`). `policy.yaml` is not changed, and `service_state("postgresql.service")` inspects `postgresql.service` directly (`active_state` + `busy=False` when not active).
