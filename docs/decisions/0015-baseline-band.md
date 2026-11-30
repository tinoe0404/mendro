# Decision 0015: Baseline Band from VM Measurement

## Context
During Phase V1-5, `make reset` verifies that CPU, RAM, and sandbox disk utilization return to a healthy baseline band with `shopload.service` running. The initial `BaselineBand` defaults were proposals from Decision 0014 (`cpu_pct`: 20–32%, `ram_pct`: 5–60%, `disk_pct`: 40–60%).

## VM Measurements

> VM output, pasted by developer

Two consecutive `make reset` runs in `mendro-vm` with `shopapp.service`, `shopload.service`, and `postgresql.service` running, after seeding `settings.yaml.good` and running `make ballast` (target 50%, `df -h /sandbox` reported 54%):

| Metric | Run 1 | Run 2 | Notes |
|---|---|---|---|
| `cpu_pct` | 27.83% | 23.00% | Within 20.0%–32.0% band |
| `ram_pct` | 4.00% | 4.00% | Below the initial 5.0% proposed lower bound (12 GB guest RAM) |
| `disk_pct` | 53.20% | 53.20% | Ballast target 50%; ext4 filesystem overhead explains 54% on `df` |

## Decision
Set `BaselineBand` defaults in `testbed/scripts/baseline.py` to:
- `cpu_pct`: `20.0%`–`32.0%` (confirmed by VM measurement)
- `ram_pct`: `1.0%`–`60.0%` (corrected from `5.0%`–`60.0%` based on VM measurement)
- `disk_pct`: `40.0%`–`60.0%` (confirmed by VM measurement)

## Caveats
- Two readings are few; this baseline band will be re-checked during Phase V1-7 (`make signature-check`).
