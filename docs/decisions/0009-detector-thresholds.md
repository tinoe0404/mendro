# 0009. Detector Safety Thresholds and Gate Result

- **Status:** Pending Developer Sign-off
- **Date:** 2026-11-23
- **Deciders:** Developer (project owner)
- **Context:** Phase T2 (Anomaly Detector) threshold approval gate (Prompt D10, Part E).

---

## 1. Context and Problem Statement

Before concluding Phase T2 and advancing to Phase T3 (Plan: Matcher), the anomaly detector's thresholds and acceptance criteria must be evaluated against reproducible evaluation runs on synthetic normal and injected fault workloads.

This decision record documents the developer-approved operating thresholds, persistence parameters, acceptance criteria, empirical gate observations across a 5-seed evaluation run (with 5-seed retrain-aware replay), per-fault attribution, and honest technical limitations of the detector as built.

---

## 2. Chosen Parameters

The developer evaluated the empirical results from Prompts D9, D10b, and D10c, and approved the following baseline configuration parameters (unchanged from design defaults):

| Parameter | Value | Rationale |
|---|---|---|
| `lower_percentile` | **99.0%** | Calibrated on clean normal training scores; establishes `DetectionLevel.LOWER` baseline for incident onset tracking. |
| `upper_percentile` | **99.9%** | Calibrated on clean normal training scores; establishes `DetectionLevel.UPPER` threshold for escalation. |
| `persistence_m` | **3** | M-of-N persistence numerator: 3 samples at or above `UPPER` within the last 5 samples trigger `READY_FOR_PLANNING`. |
| `persistence_n` | **5** | M-of-N persistence denominator: 5-sample sliding window (25 seconds at 5s sampling interval). |
| `clear_samples` | **5** | Consecutive normal samples required to clear an open incident (25 seconds of healthy operation). |
| `exclusion_margin_s` | **1800.0s** | Lead-in exclusion window before confirmed incidents (`incident_confirmed`), preventing incident contamination during retraining (Decision D18). |

---

## 3. Acceptance Criteria and Gate Results

The gate evaluation was executed on macOS via:
```bash
python -m mendro.detector \
  --replay-seeds 5 \
  --min-detection-rate 1.0 \
  --required-faults disk_temp_files,disk_logs,config_error \
  --max-false-ready-per-hour 0.1
```
Execution wall-clock time: **274.42s** (4m 34.42s). Exit code: **0 (PASS)**.

### Criteria vs Observed Values

| Criterion | Limit | Evaluated Source | Observed Value | Verdict |
|---|---|---|---|---|
| `min_detection_rate` | $\ge 1.000$ (100%) | Attributable detections (`model_plus_limits` mode) | **1.000** (3 of 3 required faults) | **PASS** |
| `required_faults` | `disk_temp_files,disk_logs,config_error` | Attributable detections | **1.000** on all 3 faults | **PASS** |
| `max_false_ready_per_hour` | $\le 0.100$ / h | Retrain-aware replay, worst seed | **0.089** / h (Seed 1) | **PASS** |
| `max_false_open_per_hour` | `none` (report only) | Retrain-aware replay, worst seed | **12.893** / h (Seed 2) | **REPORT ONLY** |

*Replay Mean false READY rate across all 5 seeds:* **0.063 / h** (approx. 1 false READY every 15.9 hours; worst seed 0.089 / h = 1 every 11.2 hours).

---

## 4. Per-Fault Attribution (Model vs Limit)

The detector operates in `model_plus_limits` mode, combining statistical isolation forest scoring with deterministic safety floors (`FixedLimits`). Detections are categorized by the primary deciding source:

| Fault Shape | Attributable Rate | Raw Rate | Sources (Model / Limit / None) | Measured Behavior & Attribution |
|---|---|---|---|---|
| `disk_temp_files` | **1.000** (5/5) | 1.000 | 5 / 0 / 0 | Attributable in 5 of 5 seeds to Model (median time to open: 70.0s, ready: 955.0s). In the saturation table, 15.1% of fault-window samples exceed lower threshold vs 0.8% in control, and 3.3% exceed upper vs 0.1% in control (limits-only mode detects at 3495.0s/3505.0s). *(Possible cause, not measured: rapid disk growth triggers anomaly scores before limits fire).* |
| `disk_logs` | **1.000** (5/5) | 1.000 | 5 / 0 / 0 | Attributable in 5 of 5 seeds to Model (median time to open: 30.0s, ready: 925.0s). In the saturation table, 17.5% of fault-window samples exceed lower threshold vs 1.8% in control, and 3.6% exceed upper vs 0.0% in control. Limits-only mode detects 0 of 5 seeds (n/a). *(Possible cause, not measured: steady disk growth triggers anomaly scores while disk percentage remains below the 90% floor).* |
| `config_error` | **1.000** (5/5) | 1.000 | 1 / 4 / 0 | Synthetic generator adds about 45 CPU points and changes nothing else. LIMIT gets credit in 4 of 5 seeds because ties go to LIMIT in the source rule (`level = max(model_level, limit_level)`). The saturation table shows the model also clearly sees the fault: 41.7% of fault-window samples are above the lower threshold against 1.2% in control, and 5.5% above upper vs 0.1% in control (median time to open: 0.0s, ready: 1035.0s). |
| `memory_leak` | **0.200** (1/5) | 0.200 | 1 / 0 / 4 | Attributable to Model in 1 of 5 seeds (median time to open: 515.0s, ready: 2590.0s); undetected in the other 4 within the 3000-sample test window. Limits-only mode detects 0 of 5 seeds. In the saturation table, 3.9% of fault-window samples are above lower against 1.9% in control, and 0.5% above upper vs 0.1% in control (Fault Med 0.0129 vs Ctrl Med -0.0292). *(Possible cause, not measured: gradual RAM ramp produces weak anomaly scores that rarely cross upper threshold within the test window).* |
| `service_down` | **0.000** (0/5) | 0.000 | 0 / 0 / 5 | Undetected in all 5 seeds (time to ready: n/a). In the saturation table, fault and control distributions are indistinguishable: 2.3% of fault-window samples are above lower against 2.3% in control, 0.0% above upper vs 0.3% in control (Fault Med 0.0437 vs Ctrl Med -0.0430). *(Possible cause, not measured: drop in CPU and network looks statistically similar to healthy idle states).* |

### Finding: Model Contribution and Fixed Limits Attribution
- For `config_error`, the synthetic generator adds about 45 CPU points and changes nothing else. The fixed safety limit receives primary attribution in 4 of 5 seeds due to the tie-breaking rule (ties go to LIMIT). However, the model also strongly sees the fault (41.7% of fault samples above lower threshold vs 1.2% in control, and 5.5% above upper vs 0.1% in control).
- For `memory_leak`, detection is weak (1 of 5 seeds confirmed; 3.9% of samples above lower threshold vs 1.9% in control). The model does not reliably escalate gradual memory ramps before the fixed limit floor.
- For `service_down`, the fault is invisible to both model and limits under the current synthetic generator.
- The signatures for `service_down` and `config_error` are recognized placeholders until Phase V1.
Per developer gate instruction, these are recorded as empirical findings and work continues.

---

## 5. Honest Technical Limits of the Detector

The following boundaries and limitations are explicitly acknowledged:

1. **Synthetic data:** All evaluation numbers are derived from mathematical generators (`SyntheticConfig`), not real hardware or production operating systems.
2. **Placeholder signatures:** `service_down` and `config_error` signatures are placeholders; genuine fault dynamics will be calibrated against real process and system behaviors in Phase V1.
3. **No real faults until V2:** Real system faults on production Linux environments are evaluated in Phase V2.
4. **Memory leak contamination risk:** Because `memory_leak` was confirmed in only 1 of 5 seeds, in the other 4 seeds the gradual memory escalation remains unflagged as an incident. Consequently, periodic retraining will absorb the elevated RAM usage into its rolling baseline normal until the fixed hard floor (90% RAM) trips.
5. **Margin coverage scope:** The `1800s` exclusion margin strictly protects the lead-in period prior to `READY_FOR_PLANNING` (i.e. `incident_confirmed`). Samples during transient noise opens that do not escalate to READY are not excluded and do not create exclusion margins.
6. **Static report vs Replay false-alarm rates:** The static report (Section 3: 0.110 mean, 0.185 max false READY/h) evaluates one single frozen model over 7 simulated days without adaptation, overstating the false-alarm rate. In contrast, the retrain-aware replay (Section 5: 0.063 mean, 0.089 worst seed false READY/h) adapts to baseline drift and reflects the actual live agent architecture.
7. **Per-feature attribution is unmeasured:** The report shows scores and detections, not which feature drove a detection, so per-feature explanations are hypotheses until V2.

---

## 6. Decision Status

**Pending Developer Sign-off.** The mechanical evaluation and acceptance criteria have passed all specified limits. Final approval and progression to Phase T3 await developer sign-off.
