# Decision 0008: Detector Architecture, Retraining, and Incident State Machine

## Context
Phase T2 implements the metric anomaly detector for Mendro. The detector turns the stream of `Sample` instances produced by the collector (Phase T1) into an anomaly score and drives a small incident state machine. Downstream components (the rule-based and LLM planners in T3/T4, the verifier in T6, and the operator dashboard in Track F) rely on the detector opening incidents promptly on genuine anomalies, avoiding false alarms during normal operations, and never learning faults as normal behaviour.

Section 15 of `docs/DETECTOR_DESIGN.md` defines twelve core design decisions for the detector. In addition, five technical conflict resolutions between the design and the existing T1 codebase were audited during Prompt D1 and approved by the developer.

---

## Decisions

### D1. Threshold Percentiles (99.0% Lower, 99.9% Upper)
- **Decision:** Derive two anomaly score thresholds from the training dataset using numpy linear interpolation:
  - `lower_threshold = percentile(train_scores, 99.0)` (starts incident monitoring / opens incident)
  - `upper_threshold = percentile(train_scores, 99.9)` (feeds persistence toward planning readiness)
  The thresholds are computed in-sample on the training scores of the fitted forest and validated on a separate held-out normal run. Strict invariant `upper > lower` is enforced.
- **Why:** In-sample scores closely approximate out-of-sample scores for an ensemble of 200 trees sub-sampled at 256 points over several thousand samples. The separate held-out check in `make detector-report` makes any calibration optimism visible before threshold sign-off.
- **Alternatives considered:** Fixed static threshold values (cannot adapt to individual machine hardware differences); parametric distribution fitting (assumes normality or specific distribution shapes violated by bursty workloads).

### D2. Fixed Limits as a Hard Floor (`level = max(model_level, limit_level)`)
- **Decision:** The fixed thresholds loaded from `policy.yaml` (`cpu_pct: 90`, `ram_pct: 90`, `disk_pct: 90`, `disk_growth_pct_per_min: 2`) remain active at all times as a hard floor. The sample level is evaluated as `max(model_level, limit_level)`. If a fixed limit is breached, `source` is marked as `LIMIT` (with `LIMIT` winning ties).
- **Why:** Guarantees safety against slow drift. An Isolation Forest trained on a slowly creeping resource leak could gradually learn an almost full disk or RAM saturation as "normal". The hard floor ensures critical resource exhaustion can never be masked by model drift.
- **Alternatives considered:** Disabling fixed limits after training (vulnerable to model blindness on slow drifts); using fixed limits only in cold start (risks uncontained saturation if training data was slightly contaminated).

### D3. Incident Close Rule (5 Consecutive Normal Samples Hysteresis)
- **Decision:** An open incident transitions to `CLEARED` and returns to `IDLE` only after receiving `clear_samples = 5` consecutive samples evaluated as `NORMAL`. Any non-normal sample immediately resets the clear counter.
- **Why:** Provides essential hysteresis. Prevents incident flapping/chatter when noisy metrics oscillate closely around the lower threshold boundary.
- **Alternatives considered:** Closing immediately on the first normal sample (severe flapping on noisy boundaries); closing on a sliding-window average (delays recovery recognition and complicates state reconstruction).

### D4. Temporal Gap Rule (Gap > 30s Resets Counters, Preserves State)
- **Decision:** If the delta between consecutive sample timestamps exceeds `max_gap_s = 30.0` (6 times the default 5s collection interval), the `PersistenceWindow` and the incident clear counter are reset. The incident state (`OPEN` or `IDLE`) and `seq` counter are preserved. Samples spanning a gap are never treated as consecutive.
- **Why:** Clock jumps, system sleep, or temporary collector stalls mean the continuity of metric dynamics is broken. Resetting counters prevents stale readings before the gap from falsely contributing to persistence or closure after the gap.
- **Alternatives considered:** Closing the incident on any gap (drops tracking of ongoing faults during system sleep or stalls); ignoring gaps (evaluates non-consecutive readings as continuous, violating temporal assumptions).

### D5. Training Exclusion Margin Before Incident Runs (300 Seconds)
- **Decision:** When selecting samples for model retraining, `select_training_samples` discards:
  1. All samples with `during_incident == True` or `llm_running == True`;
  2. All unflagged samples falling within `exclusion_margin_s = 300.0` (5 minutes) prior to the start timestamp of any `during_incident` run.
- **Why:** The early onset phase of a fault (e.g. slow leak or disk fill) often exhibits subtle changes that look "normal" to the detector before an incident threshold is officially tripped. Excluding a 300s safety margin before every incident prevents fault onset data from polluting the baseline model.
- **Alternatives considered:** Filtering only flagged samples (contaminates the training set with the insidious ramp-up phase of recurring faults); larger 1-hour margin (discards excessive clean training data on small datasets).

### D6. Cold Start Length and Retraining Cadence
- **Decision:** The detector requires at least `min_train_samples = 1000` usable (unflagged, non-margin) samples before fitting the initial model bundle (~83 minutes of continuous 5s sampling). Retraining uses a rolling 24-hour window (`train_window_s = 86400`). An APScheduler job checks every `retrain_check_interval_s = 300` and triggers retraining if no model exists or if the active model age exceeds `retrain_interval_s = 3600`.
- **Why:** 1000 samples provides sufficient statistical support to reliably calibrate a 99.9th percentile upper threshold (at least 1 expected sample in the tail). A 24-hour window captures diurnal workload cycles.
- **Alternatives considered:** 100 samples (insufficient tail support for 99.9th percentile estimation); retraining on every sample tick (prohibitive CPU overhead on SME host).

### D7. Cold Start Output (`score = None`, Fixed Limits Only) and Scorer Protocol
- **Decision:**
  - During cold start (when fewer than 1000 clean samples exist or model fitting fails), `Detection` output sets `score = None`, `mode = COLD_START`, and derives `DetectionLevel` strictly from fixed policy limits. The `IncidentTracker` and persistence window operate normally.
  - The `Detector` depends on the `Scorer` protocol (`score_sample`, `score_to_level`, `thresholds`, `trained_at`) rather than a concrete `ModelBundle`. If an active scorer raises `ModelError`, the detector degrades gracefully to `mode = COLD_START`, `score = None`, evaluates level strictly from fixed limits, and increments `scoring_failures`.
- **Why:** Avoids emitting meaningless or fabricated anomaly scores before sufficient baseline data is collected or during evaluation faults. Safety is maintained via the hard policy floor. Decoupling scoring via a protocol enables zero-cost test doubles and offline batch scorers.
- **Alternatives considered:** Emitting dummy scores like `0.0` (misleading; masks cold-start state from consumers); blocking collection until trained (delays agent startup and leaves host unmonitored); coupling `Detector` directly to `ModelBundle` (prevents lightweight test mocking and alternate scorer implementations).

### D8. Storage Migration 2, `write_detection`, and `FanOutExporter` Wiring
- **Decision:**
  - Storage Migration 2 adds a nullable `detection_level INTEGER` column to `metric_sample`. The `anomaly_score REAL` column already exists from Migration 1.
  - `SqliteSampleRepository.write_detection(timestamp, score, level)` updates the corresponding row by timestamp.
  - `FanOutExporter` in `collector/fanout.py` wraps multiple `SampleExporter` instances (`OtelSampleExporter` and `DetectionStep`), invoking each sequentially and aggregating failures into a single `ExportError`.
- **Why:** Preserves layer boundaries and fault isolation. The level at observation time must be persisted because retrained models yield shifting threshold boundaries, making retrospective level reconstruction from raw score impossible. `FanOutExporter` allows telemetry and detection to receive samples without coupling `CollectorService` to detection logic.
- **Alternatives considered:** Creating a separate table for detections (requires joins for historical queries); having collector call detector directly (breaks collector independence).

### D9. Zero Model File Persistence (No Pickle/Joblib)
- **Decision:** Trained model bundles are held strictly in memory in a frozen `ModelBundle` reference. No model files (`.pkl`, `.joblib`) are written to or loaded from disk. On agent restart, the detector starts in cold start and retrains from SQLite.
- **Why:** Eliminates arbitrary code execution vulnerabilities associated with pickle deserialization. SQLite is the sole source of truth; retraining 1000–17000 rows takes ~1–2 seconds and guarantees model hygiene.
- **Alternatives considered:** Serializing models with pickle/joblib (creates security risks and stale model files); ONNX export (adds heavy dependencies for zero operational benefit).

### D10. Flag Provider Separation (`DetectorFlags` and `during_incident`)
- **Decision:** `DetectorFlags` satisfies the collector's `FlagProvider` protocol structurally. It exposes `during_incident()` by querying `IncidentTracker.is_open`. `llm_running()` returns `False` until Phase T4 introduces a real LLM runner.
- **Why:** Maintains architectural independence. The collector reads flags at collection time to record whether an incident was active before the new sample was evaluated, preventing feedback loops.
- **Alternatives considered:** Importing collector ports into detector (forbidden by import-linter contracts); combining LLM and detector into a monolithic service (tight coupling).

### D11. Developer Approval Gate for Thresholds and Report Criteria
- **Decision:** Final acceptance of threshold percentiles and report pass criteria (detection rates, false alarm limits) is gated on developer review of the output from `make detector-report` across multiple random seeds.
- **Why:** Engineering principles dictate that safety thresholds must be justified by repeatable, observed empirical performance on synthetic fault shapes, not theoretical optimism.
- **Alternatives considered:** Hard-coding arbitrary pass criteria without developer verification (risks brittle or unsafe thresholds in production).

### D12. Zero New Dependencies
- **Decision:** Phase T2 introduces zero new package installations. All required libraries (`numpy`, `scikit-learn`, `pandas`, `matplotlib`, `APScheduler`) are already pinned in `backend/requirements.txt` and verified in the virtual environment.
- **Why:** Keeps the runtime lean, predictable, and compliant with VM-free track constraints.
- **Alternatives considered:** Adding specialized anomaly detection libraries like PyOD (heavy, redundant with scikit-learn).

### D13. LLM Running Bypasses Incident Tracker
- **Decision:** When `sample.llm_running` is `True`, the sample is scored and returned in `Detection` for historical/observability records, but does not drive the incident tracker (`level=NORMAL`, `source=NONE`, `events=()`, and `incident_open` unchanged). The incident tracker is bypassed entirely (its persistence window, clear counter, and previous timestamp are untouched).
- **Why:** Local LLM inference during remediation or planning generates substantial CPU and memory load that would otherwise trigger false anomaly detections or reset incident clearing counters.
- **Approval:** Approved by Prompt D6 (to be confirmed at the T2 gate).
- **API Name Map & Real Signatures:**
  - `level_for_score -> score_to_level(score, lower, upper) -> DetectionLevel`
  - `score(sample) -> score_sample(sample) -> float`
  - `score_many(...) -> score_samples(samples) -> np.ndarray`
  - `thresholds_from_scores -> calculate_thresholds(scores, lower_pct, upper_pct) -> tuple[float, float]`
  - `ModelBundle.thresholds -> Thresholds(lower, upper)`

### D14. Shared StepGuard and Retraining Orchestration (Prompt D7)
- **Decision:**
  - `StepGuard` and `MISFIRE_GRACE_FRACTION` extracted to pure leaf package `mendro.support.guard` (standard library only, never catches `BaseException`, logs `WARNING` at consecutive failure threshold with exception type and message, `INFO` on recovery). Reused across `CollectorService` and `DetectorService`.
  - Single exclusion point in memory: `select_training_samples` executes an $O(N)$ two-pointer sweep excluding `during_incident`, `llm_running`, and `[run_start - margin_s, run_start)` lead-in margins with an inclusive boundary.
  - `Retrainer` queries `training_window(..., exclude_flagged=False)` and returns `None` when clean samples are insufficient (< `min_train_samples`), treating insufficient data as normal state rather than error. Degenerate fitting errors from `fit_bundle` wrap as `ModelError`.
  - `DetectorService` runs an initial synchronous `check()` upon `start()` so restarted agents leave cold start immediately if sufficient historical data exists, then schedules periodic background checks via APScheduler.
- **Why:** Reuses battle-tested fault isolation logic across background services (DRY), preserves incident onset markers in stored samples for exact margin calculations, avoids spurious error logs during normal cold start, and accelerates agent readiness upon reboot.
- **Approval:** Implemented and verified in Prompt D7; subject to final review at T2 gate.

### D15. Pipeline Composition, Fan-Out, and Detection Step (Prompt D8)
- **Decision:**
  - Storage Migration 2 introduces nullable `detection_level INTEGER CHECK (detection_level IN (0, 1, 2))` with constant `COL_DETECTION_LEVEL` and derived `LATEST_VERSION = len(MIGRATIONS)`.
  - `SqliteSampleRepository.write_detection(timestamp, score, level)` updates row with bound parameters; raises `StorageError("no sample at that timestamp")` if missing. Level accepted as plain `int` (0..2), structurally satisfying `ScoreSink` without importing detector. Score read APIs deferred to V6.
  - `FanOutExporter` in `collector/fanout.py` wraps ordered `SampleExporter` sequence. Executes all child exporters even when earlier ones fail, using a documented catch-all for `Exception` (never `BaseException`) recorded for D10 audit, raising a chained `ExportError` summarizing all failures.
  - `DetectionStep` in `detector/step.py` structurally satisfies `SampleExporter`. Calls `detector.observe(sample)` first to update state, logs emitted events at INFO, then calls `sink.write_detection(...)`. Sink failures propagate without unwinding detector state.
  - `build_pipeline` in `main.py` wires repository, fixed limits, cold-start detector, `DetectorFlags`, optional `OtelSampleExporter`, `DetectionStep`, `FanOutExporter`, `Collector`, `CollectorService`, `Retrainer`, and `DetectorService` into a `Pipeline` dataclass. Start order: `DetectorService` first, `CollectorService` second; stop in reverse.
- **Why:** Connects collection, detection, and persistence safely without coupling layers or creating import cycles. Guarantees failure isolation between telemetry and detection, preserves historical levels, and ensures immediate model availability upon restart.
- **Approval:** Implemented and verified in Prompt D8; subject to final review at T2 gate.

### D16. Synthetic Detection Report CLI and Matplotlib Isolation (Prompt D9)
- **Decision:**
  - `detector/report.py` provides pure domain computation, comparing multi-seed fault runs against paired control runs (same seed, no fault) to measure attributable detections, time to open/ready, saturation, and in-sample vs held-out false alarm rates.
  - `detector/report_output.py` formats text reports with fixed-width tables and exports long-format machine-readable CSV (`report.csv`).
  - `detector/report_figures.py` generates diagnostic figures using `matplotlib.figure.Figure` directly (no `pyplot`, thread-safe, no display server).
  - `detector/__main__.py` exposes a single entry point (`python -m mendro.detector`, no subcommands) with optional acceptance criteria evaluation flags.
  - Added `Matplotlib isolation` contract in `pyproject.toml` ensuring `matplotlib` is imported strictly by `report_figures.py`.
- **Why:** Delivers empirical evidence for the T2 threshold gate without leaking plotting libraries into core detector logic or agent services.
- **Alternatives considered:** Running report as a subcommand like `python -m mendro detector report` (unnecessary complexity; the detector daemon has only one CLI entry point, this diagnostic report); relying on `matplotlib.pyplot` global state (causes thread hazards, display server coupling, and leaks across tests); raw detection counting without control run (masks noise bursts in the base series as false detections).
- **Approval:** Implemented and verified in Prompt D9.


### D17. Removal of `sample_to_level` Duplicate (D10 Cleanup)
- **What:** Deleted the module-level function `sample_to_level` and the `ModelBundle.sample_to_level` method from `model.py`. Removed the resulting unused imports of `FixedLimits` and `DetectionSource` from `model.py`.
- **Why:** `sample_to_level` duplicated the level/source evaluation logic already implemented inline in `Detector.observe` (lines 119-126 of `detector.py`): `level = max(model_level, limit_level)` with LIMIT winning ties. It had zero production callers (only test code used it) and created wrong coupling: `model.py` imported `limits.py` (`FixedLimits`) and `types.py` (`DetectionSource`), which are detector-layer concerns that the model module should not depend on. All test cases were already covered by `test_detector.py`'s parametrized level/source table (`TestDetectorLevelsAndSources.test_level_and_source_mapping`).
- **Impact:** `model.py` no longer imports `limits.py` or `types.DetectionSource`. `score_to_level`, `score_sample`, and `score_samples` are unchanged.


### D18. Retrain Starvation Fix & Retrain-Aware Replay (Prompt D10c)
- **What:**
  1. `during_incident` semantics narrowed from "incident open" to "confirmed incident": `Detector.incident_confirmed` (`True` from `READY_FOR_PLANNING` until `CLEARED`), read by `DetectorFlags.during_incident()`. The sample gathered after `READY_FOR_PLANNING` is the first flagged sample.
  2. Widened default `exclusion_margin_s` from 300.0s to 1800.0s to prevent pre-incident degradation from leaking into training windows.
  3. Starvation visibility: added `starved` counter to `DetectorStats`. In `DetectorService.check`, when an active model exists and `retrain()` returns None due to insufficient clean samples, `starved` increments and logs ONE WARNING via `ThresholdAlert`, suppressing repeated warnings during ongoing starvation, and logging ONE INFO on recovery.
  4. Added retrain-aware replay engine in `mendro.detector.report_replay` emulating live periodic retraining every hour over multi-day workloads with sample exclusion.
  5. Updated evaluation report to include Section 5 "Retrain-aware replay" and evaluate false alarm acceptance criteria against replay figures when replay is enabled.
- **Why:** In diagnostic testing (D10b), hourly retraining with the initial margin (300s) and flagging at `OPENED` starved the retrainer after ~30 hours (144 of 168 retrains returned None) because noise opens (about 14/h) flagged 50–83% of samples. This froze thresholds and caused false READY events to rise from 2.6/day to 8–88/day. Flagging only confirmed incidents (`READY_FOR_PLANNING`) eliminates starvation on transient noise opens, while the wider 1800s margin ensures confirmed incident runs are thoroughly isolated from training.
- **Approval:** Approved by developer in Prompt D10c.

---

## Approved Technical Conflict Resolutions (Prompt D1)

During Prompt D1, five technical conflicts between `docs/DETECTOR_DESIGN.md` and the existing codebase were audited and formally resolved with developer approval:

1. **Lead-In Margin Exclusion in `select_training_samples`:**
   - *Conflict:* `SqliteSampleRepository.training_window(since, exclude_flagged=True)` drops flagged rows in SQL, destroying the timestamp markers needed to identify when incident runs began and calculate the 300s pre-incident exclusion window.
   - *Resolution:* `Retrainer` calls `training_window(since, exclude_flagged=False)`. Pure function `select_training_samples(samples, margin_s)` serves as the single point of exclusion in memory, removing both flagged samples and unflagged samples within `margin_s` prior to any incident onset.
2. **Collector Service Exporter Fan-Out:**
   - *Conflict:* `CollectorService` accepts a single `SampleExporter`.
   - *Resolution:* Implement `FanOutExporter` in `backend/src/mendro/collector/fanout.py` conforming to `SampleExporter`. It sequentially invokes child exporters (`OtelSampleExporter`, `DetectionStep`), accumulating errors and raising a combined `ExportError` if any child fails.
3. **Evaluation Output Directory:**
   - *Conflict:* `evaluation/out/` was uncreated and unignored in `.gitignore`.
   - *Resolution:* Added `evaluation/out/` to `.gitignore` in a dedicated commit.
4. **Internal Detection Types:**
   - *Conflict:* `Detection` and `DetectionLevel` enums did not exist.
   - *Resolution:* Define `DetectionLevel`, `DetectionMode`, `DetectionSource`, `EventType`, `IncidentEvent`, and `Detection` in `backend/src/mendro/detector/types.py` as detector-internal types, preserving `models/` independence.
5. **Frontend Cold-Start Type Seam:**
   - *Conflict:* Frontend `ScoredSample.anomaly_score: number` and `Overview.thresholds: { lower, upper }` in `frontend/src/lib/types.ts` are non-nullable. During cold start, the detector produces `score = None` and no fitted thresholds.
   - *Resolution:* Identified as a known API seam documented for Decision 0007 (API reconciliation). The frontend remains untouched during T2.

---

## Developer Sign-off and Gate Status
- **Status:** Approved by developer on 2026-11-21.
- **Approval Scope:** The T2 implementation plan (Prompts D2 through D10) and decisions D1 through D12 are approved as recommended.
- **Gate Note:** Decision D11 (report pass criteria) and the final operational percentiles remain subject to confirmation at the T2 gate following review of empirical results from `make detector-report`.

