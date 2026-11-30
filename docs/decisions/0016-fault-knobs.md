# Decision 0016: Accelerated Fault Knobs and Revised `config_error` Signature

## Context
During Phase V1-6b VM testing, the five faults were exercised against `shopapp.service` and `shopload.service` in `mendro-vm` to check whether their accelerated effects meet the minimum signatures planned for V1-7 (`make signature-check`).

## VM Measurements

> VM output, pasted by developer

- `disk_temp_files`: about 0.4 disk points/min with `export_leak` on (target 1.5 points/min).
- `disk_logs`: about 1.7 disk points/min, 106 MB in about 3 min (passes; faster than the 0.5 points/min target).
- `memory_leak`: app RSS grew about 5.5 MB in about 3 min (~30 KB/s); target about 2 MB/s.
- `service_down`: CPU fell from about 26% to 2% busy (`db_ok: false`); passes (direction is down).
- `config_error`: `background_workers: 8`, `report_interval_s: 0` gave about +5 points CPU (one core ceiling under the Python GIL).

## Decision
1. **Memory leak knob (`cache_fill_kb_per_s`)**:
   - Add `cache_fill_kb_per_s: int = 0` (lenient, no range validation) to `AppConfig`.
   - When `unbounded_cache` is on and `cache_fill_kb_per_s > 0`, `CacheFiller` (called from the hot-reload path using the injected `Clock`) adds `cache_fill_kb_per_s` unique 1 KB entries per second to `ReportCache`, capped by `MAX_FILL_KB = 1_500_000` (recording `clamped = True` if hit).
   - `MemoryLeakFault` writes `cache_fill_kb_per_s: 2048` (proposal, ~2 MB/s) to `settings.yaml` after saving a SHA-256 `.bak`, instead of editing `report_payload_kb`.
2. **Export knob (`export_rows`)**:
   - Add `export_rows: int = 100` (lenient, no range validation) to `AppConfig`. `/export` writes `export_rows` data rows per call (healthy mode still unlinks the temp file).
   - `DiskTempFilesFault` writes `export_rows: 400` (proposal: 4x default, scaling ~0.4 points/min to ~1.6 points/min, near the 1.5 points/min target).
3. **Config error workload and signature**:
   - Increase `Worker.tick()` fixed workload via `TICK_WORK_ITERATIONS = 10_000` (10x previous `1000`) so a spinning worker thread can saturate one CPU core.
   - Revise the `config_error` minimum signature in `docs/V1_TESTBED_DESIGN.md` and `docs/VM_TRACK_DESIGN.md` from "CPU up at least 30 points" to "CPU up at least 15 points (single-core ceiling under the GIL; measured +5 with the current tick)", because Python threads in a single `shopapp` process are bounded by the GIL to ~1 core (~25% of a 4-CPU VM) above the ~26% baseline.

## Caveats
- All knob values (`cache_fill_kb_per_s: 2048`, `export_rows: 400`, `TICK_WORK_ITERATIONS = 10_000`) and the revised `config_error` signature are proposals until measured by `make signature-check` in Phase V1-7.
