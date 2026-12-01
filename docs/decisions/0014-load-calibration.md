# Decision 0014: Load Generator Calibration and Unit Defaults

## Context
Phase V1 builds the shop testbed application and load generator. To evaluate the anomaly detector during the soak and fault episodes in Phase V2, the baseline load generator must keep system CPU steadily within the target 15% to 40% busy band (`us + sy` from vmstat) on the testbed VM without saturating system resources.

In Phase V1-4d and V1-4e, calibration sweeps were executed in the testbed VM. This decision records those measurements and sets the default parameters for `shopload.service`.

## VM Measurements

> VM output, pasted by developer

### 1. Sequential Runner (before Decision 0013)
Ran single-threaded synchronous HTTP requests (120 s runs):
- **Nominal 50 rps**: Achieved ~26 req/s, CPU ~11% busy.
- **Nominal 100 rps**: Achieved ~31 req/s, CPU ~16% busy.
- **Nominal 200 rps**: Achieved ~27 req/s, CPU ~19%–20% busy.

### 2. Concurrent Runner (Decision 0013, 4 workers, `--max-requests-per-step 1000`, 120 s runs, errors 0, clamped 0)
- **Nominal 50 rps**:
  - Achieved: 19.61 req/s
  - Steps: 151
  - Late steps: 118
  - CPU: ~26% busy (`us + sy`)
  - Errors: 0, Clamped steps: 0
- **Nominal 100 rps**:
  - Achieved: 17.68 req/s
  - Steps: 75
  - Late steps: 71
  - CPU: ~30% busy (`us + sy`)
  - Errors: 0, Clamped steps: 0
- **Nominal 150 rps**:
  - Not run; the shop application was already saturated at 100 rps.

## Decision
Configure `shopload.service` with:
```
--base-rps 50 --workers 4 --max-requests-per-step 1000 --duration-s 3600
```
- **Rationale**: Nominal 50 rps with 4 workers generates a steady ~26% CPU utilization (`us + sy`), resting reliably inside the target 15% to 40% band. This leaves sufficient headroom before application saturation (~30% CPU at 100 rps) so fault injection signatures (such as worker spin or retry loops) remain distinguishable.
- **High `late_steps` accepted**: `late_steps` (118 of 151 steps at nominal 50) is high by design because application processing latency limits batch throughput. Under the paced batching design, batches that take longer than `tick_s` skip sleeping and immediately proceed to the next batch without queuing.

## Caveats and Observations
1. **Achieved rate saturation**: Achieved request rate does not follow the nominal rate above 50 rps (achieved 19.61 req/s at 50 rps vs 17.68 req/s at 100 rps due to lock contention and request queuing).
2. **Per-request connection overhead**: The per-request CPU cost is relatively high, likely due to establishing a new PostgreSQL database connection per request. This overhead is noted and accepted for testbed simulation purposes, not fixed.
3. **Export traffic share**: Export request volume is governed by its relative mix weight in `LoadProfile`, not strictly by `export_per_min`.

## Consequences
- `testbed/systemd/shopload.service` uses the calibrated defaults: `--base-rps 50 --workers 4 --max-requests-per-step 1000 --duration-s 3600`.
- Unit tests assert these calibrated parameters and finite execution duration.
- The testbed baseline is ready for sandbox provisioning and reset procedures in Phase V1-5.
