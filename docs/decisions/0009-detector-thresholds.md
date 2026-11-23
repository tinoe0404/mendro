# 0009. Detector Safety Thresholds and Gate Result

- **Status:** Pending Developer Sign-off (Gate input incomplete)
- **Date:** 2026-11-23
- **Deciders:** Tino Chan (Developer)
- **Context:** Phase T2 (Anomaly Detector) threshold approval gate.

---

## 1. Context and Problem Statement

Before advancing from Phase T2 to Phase T3 (Plan: Matcher), the developer must review the empirical detection results from `make detector-report` across multiple random seeds on synthetic normal and injected workloads, and approve the operating thresholds (percentiles, persistence window, and acceptance criteria).

The objective is to establish calibrated detection thresholds that catch genuine system degradation while maintaining a low false-alarm profile during healthy operation.

---

## 2. Gate Input Status

The developer gate input in Prompt D10 currently contains placeholder `FILL` values:
- `lower_percentile`: FILL (default: 99.0)
- `upper_percentile`: FILL (default: 99.9)
- `persistence_m / persistence_n`: FILL (default: 3 / 5)
- `criteria (min_detection_rate, required_faults, max_false_ready_per_hour, max_false_open_per_hour)`: FILL
- `if the model adds nothing beyond the fixed limits for some faults`: FILL
- `D13 (llm_running samples do not drive the tracker)`: FILL
- `D1 to D13 status`: FILL

Per engineering rules, the agent does not invent, infer, or choose values for any `FILL` field. Part E is withheld pending complete developer input.

---

## 3. Empirical Evidence Summary (5-Seed Evaluation)

The baseline 5-seed report run on synthetic data (`17,280` training samples, `120,960` normal test samples, `3,000` samples per fault episode) produced the following observations under default settings:

| Fault Shape | Attributable Detection Rate | Deciding Source (Model / Limit / None) | Mean Time to Open | Mean Time to Ready |
|---|---|---|---|---|
| `disk_temp_files` | 1.000 (5 / 5) | 5 / 0 / 0 (Model) | 70.0s | 955.0s |
| `disk_logs` | 1.000 (5 / 5) | 5 / 0 / 0 (Model) | 30.0s | 925.0s |
| `config_error` | 1.000 (5 / 5) | 1 / 4 / 0 (Limit backstop) | 0.0s | 1035.0s |
| `memory_leak` | 0.200 (1 / 5) | 1 / 0 / 4 (Model) | 515.0s | 2590.0s |
| `service_down` | 0.000 (0 / 5) | 0 / 0 / 5 (Missed) | 20.0s | n/a |

### False Alarm Observations (Held-out 168-hour Normal Run)
- `Opens/h`: 13.970 mean
- `Ready/h`: 0.110 mean (approx. 1 false ready event every 9.1 hours)
- In-sample vs Held-out tails: In-sample lower/upper = 1.0% / 0.1%; Held-out lower/upper = 3.4% / 0.5%.

---

## 4. Next Step

Upon developer review of the D9 evaluation and completion of the GATE INPUT block, Part E will run with the specified criteria flags and record the final pass/fail gate decision here.
