# Decision 0017: V1 Signature Check Results and Findings

## Context
Phase V1-7 (`make signature-check`) ran each of the five faults once in accelerated mode in `mendro-vm`, measuring effects against a pre-onset baseline and verifying return to the baseline band via `make reset`.

## VM Signature Results

> VM output, pasted by developer (accelerated mode, one run each)

| Fault | Status | Measured | Confirmed Minimum (Proposal) | Windows |
|---|---|---|---|---|
| `disk_temp_files` | **PASS** | Growth `1.63` points/min, max disk `62.3%` | Disk growth `>= 0.5` points/min for `300 s` OR disk `>= 90%` | Pre `590 s`, run `330 s` |
| `disk_logs` | **PASS** | Growth `2.06` points/min, max disk `64.7%` | Disk growth `>= 0.2` points/min for `300 s` | Pre `110 s`, run `330 s` |
| `memory_leak` | **PASS** | RAM `+10.75` points, max `14.8%` | System RAM up `>= 10` points vs pre-onset mean | Pre `110 s`, run `530 s` |
| `service_down` | **PASS** | Max `|cpu_delta|` `23.4` points for `90 s` | `|CPU delta| >= 10` points for `>= 60 s` (either direction) | Pre `110 s`, run `90 s` |
| `config_error` | **PASS** (via `cs`) | `cs` ratio `23.7x` down; CPU delta `+3.3` points (`cpu_pct` alone `>= 10` points: **NO**) | CPU up `>= 10` points OR `cs` down `>= 5x` vs pre-onset mean | Pre `110 s`, run `40 s` |

- **Post-run baseline**: `cpu 22.27%`, `ram 3.97%`, `disk 53.20%` — **in band**.

## Limitations
- **Single run per fault**: One accelerated run per fault confirms effect existence, not variance across repeated episodes.
- **Shortened pre-onset window**: Faults 2–5 reused the `110 s` (`120 s` nominal) post-reset settle window rather than a full `600 s` pre-onset window.
- **Accelerated mode only**: Realistic-mode rates were not measured in V1-7.
- **Synthetic test application**: Results characterize `shopapp` built to fail inside a 4-CPU, 12 GB Linux VM, not arbitrary production workloads.

## Findings
1. **`config_error` is not visible in `cpu_pct` alone**:
   - Busy CPU rose only `+3.3` points (`cpu_pct >= 10` points: **NO**). The fault was detected only via context switches (`cs` down `23.7x`), which the Mendro detector does not currently use as a feature.
   - **Expectation for V2**: `config_error` is expected to be missed by the detector in V2. Record and report this honestly as a finding; do **not** tune it away.
2. **`memory_leak` passed narrowly**:
   - RAM rose `+10.75` points against the `10.0`-point minimum, with `CacheFiller` capped at `1.5 GB` (`MAX_FILL_KB = 1_500_000`).
   - Whether the detector flags `memory_leak` in V2 depends on `ram_pct` being one of the five collector features.
