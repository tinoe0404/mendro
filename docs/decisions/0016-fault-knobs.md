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
2. **Export knob (`export_rows`, `EXPORT_ROW_PAD_BYTES`)**:
   - Add `export_rows: int = 100` (lenient, no range validation) to `AppConfig`. `/export` writes `export_rows` data rows per call, each padded to `EXPORT_ROW_PAD_BYTES = 1024` (~1 KB per row; healthy mode still unlinks the temp file so baseline is unchanged).
   - `DiskTempFilesFault` writes `export_rows: 200` (proposal): target ~1.5 disk points/min of a 2 GB disk is ~30–50 MB/min; at ~1 KB/row, 200 rows yields ~200 KB per `/export` call (actual export call rate per second under `shopload` is to be measured in V1-7, so `export_rows: 200` is the starting proposal).
3. **Config error workload and signature**:
   - Increase `Worker.tick()` fixed workload via `TICK_WORK_ITERATIONS = 10_000` (10x previous `1000`) so a spinning worker thread can saturate one CPU core.
   - Revise the `config_error` minimum signature in `docs/V1_TESTBED_DESIGN.md` and `docs/VM_TRACK_DESIGN.md` from "CPU up at least 30 points" to "CPU up at least 15 points (single-core ceiling under the GIL; measured +5 with the current tick)", because Python threads in a single `shopapp` process are bounded by the GIL to ~1 core (~25% of a 4-CPU VM) above the ~26% baseline.

## Caveats
- All knob values (`cache_fill_kb_per_s: 2048`, `export_rows: 200`, `EXPORT_ROW_PAD_BYTES = 1024`, `TICK_WORK_ITERATIONS = 10_000`) and the revised `config_error` signature are proposals until measured by `make signature-check` in Phase V1-7.

## V1-6d VM Follow-up Fixes

> VM output, pasted by developer

Three implementation gaps were observed in the VM after V1-6c:
1. `memory_leak`: `cache_fill_kb_per_s: 2048` reached the app (`config_version: 2`), but RSS grew only ~270 KB/s because `CacheFiller` reused one shared `"X" * 1024` string object for every entry. Fixed by allocating a distinct 1 KB `bytes` object per entry.
2. `disk_temp_files`: `export_rows: 400` gave ~0.3 disk points/min because unpadded rows were ~25 bytes each. Fixed by padding each data row to `EXPORT_ROW_PAD_BYTES = 1024` (~1 KB/row) and setting the starting proposal to `export_rows: 200` (to be measured in V1-7).
3. `config_error`: `background_workers: 8`, `report_interval_s: 0` raised CPU by nothing because `WorkerPool.start()` created threads once with startup count/interval and `apply_config()` only updated fields. Fixed by having workers read the current interval on every loop iteration and having `apply_config()` dynamically start/stop worker threads with per-worker stop events.
