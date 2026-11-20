# Mendro Collector Design (Phase T1)

Commit as `docs/COLLECTOR_DESIGN.md`. This is the detailed design for phase T1. `ENGINEERING.md` and `VM_FREE_TRACK.md` stay the source for principles and phase order. If a decision here changes, edit this file first, then the code, and record the reason in `docs/decisions/`.

---

## 1. Purpose and non-goals

The collector turns the machine's raw counters into one frozen `Sample` every few seconds, stores it, and optionally exports it in OpenTelemetry form. It is the first link in the chain: every later layer (detector, matcher, verifier evidence for metrics) depends on its numbers being right.

**It does:** sample, exclude Mendro's own load, compute rates, stamp time from the injected clock, store, export.
**It does not:** score anomalies, decide incidents, decide whether the LLM is running, change anything on the machine, or make network calls. Read-only.

## 2. Design principles specific to the collector

| Principle | Consequence |
|---|---|
| Read-only | Only psutil reads. No writes outside the Mendro SQLite file. |
| Never fabricate | If a read fails, no sample is stored for that tick. A gap is honest, a made-up number is not. |
| Injected everything | Clock, reader, flags, store and exporter are passed in. Tests never touch real psutil, real time or a real database file. |
| Ports and adapters | `RawReader`, `FlagProvider`, `SampleStore`, `SampleExporter` are small protocols. psutil, SQLite and OpenTelemetry are adapters behind them. |
| Core stays clean | No OpenTelemetry type, no psutil type and no sqlite3 type appears in a signature outside its adapter. |
| Flags are injected | The collector does not know about incidents or the LLM. It asks a `FlagProvider`. |
| Failure isolation | Export failure never stops storage. Storage failure never stops sampling. One bad tick never kills the loop. |

## 3. Data flow

```
 APScheduler tick (every interval_s)
        |
        v
 CollectorService.tick()  --- catches and counts all errors
        |
        v
 Collector.collect()
   |-- RawReader.read()            -> RawReading   (psutil adapter, own processes excluded)
   |-- Clock.now()                 -> timestamp    (POSIX float seconds, Decision 0001)
   |-- RateCalculator              -> net_kbps     (counter delta over clock dt)
   |-- DiskGrowthTracker           -> disk_growth_pct_per_min (slope over rolling window)
   |-- FlagProvider                -> during_incident, llm_running
   v
 Sample (frozen)
        |
        +--> SampleStore.add(sample)      (SQLite, WAL)
        +--> SampleExporter.export(sample) (OpenTelemetry adapter, optional)
```

## 4. Module layout

```
backend/src/mendro/
  collector/
    __init__.py
    ports.py          # RawReading, RawReader, FlagProvider, SampleStore, SampleExporter (protocols)
    rates.py          # RateCalculator (network), DiskGrowthTracker
    own_processes.py  # OwnProcessSet
    reader.py         # PsutilReader (adapter)
    collector.py      # Collector (assembly)
    otel.py           # OtelSampleExporter (adapter)
    service.py        # CollectorService (APScheduler wiring, tick, retention job)
    fakes.py          # FakeReader, FakeFlags, InMemorySampleStore, RecordingExporter
    __main__.py       # smoke CLI: python -m mendro.collector
  storage/
    schema.py         # migrations keyed by PRAGMA user_version
    sample_repository.py  # SqliteSampleRepository (implements SampleStore)
  config/settings.py  # CollectorSettings added
```

Dependency rule: `collector` imports `models` only (plus `config.settings`). `storage` imports `models` only. `SqliteSampleRepository` satisfies the `SampleStore` protocol structurally, so `collector` never imports `storage`. `main.py` wires them. Add an `import-linter` contract: `collector` must not import `verifier`, `planners`, `matcher`, `explain`, `api`, `notify`, `executor`, or `storage`.

## 5. Contracts

### 5.1 `RawReading` (frozen, collector-internal)

| Field | Meaning |
|---|---|
| `cpu_pct` | System CPU use minus own processes, 0 to 100 |
| `ram_pct` | System memory use minus own processes' resident memory, 0 to 100 |
| `disk_pct` | Used share of the monitored path's filesystem, 0 to 100 |
| `net_bytes_total` | Cumulative sent plus received bytes on non-loopback interfaces |

`RawReading` has no timestamp. Time comes from the `Clock` in `Collector`, so rates are deterministic in tests.

### 5.2 Protocols

```python
class RawReader(Protocol):
    def prime(self) -> None: ...          # first psutil cpu call returns a meaningless 0.0, so prime once
    def read(self) -> RawReading: ...     # raises ReadError on failure

class FlagProvider(Protocol):
    def during_incident(self) -> bool: ...
    def llm_running(self) -> bool: ...

class SampleStore(Protocol):
    def add(self, sample: Sample) -> None: ...

class SampleExporter(Protocol):
    def export(self, sample: Sample) -> None: ...
```

`NullFlags` (both false) is the default until the detector and planner exist. `ReadError` is a collector exception, never a psutil one.

### 5.3 `Sample`

Unchanged from T0: `timestamp`, `cpu_pct`, `ram_pct`, `disk_pct`, `disk_growth_pct_per_min`, `net_kbps`, `during_incident`, `llm_running`. Percentages are clamped to 0 to 100 and any NaN or infinity raises `ReadError` rather than being stored.

## 6. Metric definitions (the part that must be exactly right)

### 6.1 CPU
`system_core_pct = psutil.cpu_percent(interval=None)` (0 to 100 across all cores). Total busy core-percent is `system_core_pct * ncpu`. Subtract the sum of own processes' `cpu_percent(interval=None)` (each 0 to `100*ncpu`), clamp at 0, divide by `ncpu`. Both measurements cover the same interval because both are non-blocking deltas since the previous tick.

### 6.2 RAM
`used = total - available` from `virtual_memory()`. Subtract the sum of own processes' RSS, clamp at 0, divide by `total`. Do not use psutil's `percent` field directly after subtraction, because the subtraction needs bytes.

### 6.3 Disk
`used / (used + free)` of `psutil.disk_usage(disk_path)` (the user-oriented figure, same as psutil's `percent`). `disk_path` comes from settings: `/` on the Mac, the 2 GB sandbox mount in the VM. The SQLite file must live outside the monitored path, otherwise Mendro's own writes appear in the disk reading. Settings validation warns if the DB path is under `disk_path`.

### 6.4 Disk growth rate
`DiskGrowthTracker` keeps a deque of `(timestamp, disk_pct)` within `growth_window_s` (default 60). The rate is the least-squares slope in percentage points per minute. Fewer than 3 points gives 0.0. The value is signed (a clear-up gives a negative number); the detector decides how to use it. A least-squares slope is used instead of last-minus-first because one noisy reading would otherwise swing the figure.

### 6.5 Network
`RateCalculator` turns the cumulative byte counter into kilobits per second: `delta_bytes * 8 / 1000 / delta_seconds`, where `delta_seconds` comes from the clock. A negative delta (counter reset, interface change) or a zero or negative `delta_seconds` gives 0.0 for that tick. Loopback is excluded so Mendro's dashboard traffic on localhost is not counted.

### 6.6 Own-process exclusion
`OwnProcessSet` defines "own" as the **agent process and all its recursive children**, plus any process whose name is in `own_process_names` (default empty). It caches `psutil.Process` objects keyed by `(pid, create_time)` so that `cpu_percent(interval=None)` has a baseline, refreshes the child list each tick, and ignores `NoSuchProcess` and `AccessDenied` for individual processes.

**Decision (needs approval): Ollama is not in the default own set.** Its load is handled by the `llm_running` flag, which the detector and verifier already use to exclude those samples. Subtracting Ollama as well would hide the real machine state and double-handle the same effect. If you prefer to subtract it, add `ollama` to `own_process_names`.

**Known limit:** psutil has no per-process network counters, so Mendro's own network traffic cannot be subtracted. Loopback exclusion covers the dashboard. Outbound alerts and relay calls are small, and the limit is stated in the report.

## 7. Time, priming and gaps

- Timestamps come only from the injected `Clock` (float POSIX seconds, Decision 0001).
- `Collector.warm_up()` primes the reader and seeds the rate calculators with one baseline read (whose data is discarded). After warm-up, the first real `collect()` returns a valid sample with network rate = 0.0 (first delta) and growth = 0.0 (fewer than 3 points). Warm-up is lazy: the first tick (or first few, if the read errors) warms up and returns None, and the second tick returns the first real Sample. This makes `tick()` idempotent from a fresh state and means a service that fails to prime on start can keep retrying on every tick instead of dying.
- Gaps (failed ticks, a suspended machine) are visible as timestamp jumps. T2 must tolerate gaps when it builds windows. This is recorded as a note for T2.

## 8. Storage

SQLite via stdlib `sqlite3`, behind `SampleStore` and a richer `SqliteSampleRepository`.

```sql
CREATE TABLE metric_sample (
  id                       INTEGER PRIMARY KEY AUTOINCREMENT,
  ts                       REAL    NOT NULL,
  cpu_pct                  REAL    NOT NULL,
  ram_pct                  REAL    NOT NULL,
  disk_pct                 REAL    NOT NULL,
  disk_growth_pct_per_min  REAL    NOT NULL,
  net_kbps                 REAL    NOT NULL,
  during_incident          INTEGER NOT NULL CHECK (during_incident IN (0,1)),
  llm_running              INTEGER NOT NULL CHECK (llm_running IN (0,1)),
  anomaly_score            REAL             -- nullable, filled in by T2
);
CREATE INDEX idx_metric_sample_ts ON metric_sample(ts);
```

- `PRAGMA user_version` drives migrations. Version 1 creates the table. `anomaly_score` exists now so T2 needs no breaking change.
- `PRAGMA journal_mode=WAL`, `synchronous=NORMAL`. Parameterised queries only. One connection guarded by a lock (`check_same_thread=False`) because APScheduler runs jobs on worker threads.
- Methods: `add`, `add_many`, `latest(n)`, `range(start, end)`, `training_window(since, exclude_flagged=True)` (excludes `during_incident` and `llm_running`), `count`, `prune(older_than)`.
- Method semantics:
  - `latest(n)`: returns the `n` newest samples in chronological order (`n >= 1`).
  - `range(start, end)`: half-open interval `ts >= start AND ts < end` in chronological order (`start <= end`).
  - `training_window(since, exclude_flagged=True)`: returns samples with `ts >= since` in chronological order; when `exclude_flagged=True`, omits rows where `during_incident=1 OR llm_running=1`.
  - `prune(older_than)`: deletes all rows where `ts < older_than`, returning the count of deleted rows. Boundary rows with `ts == older_than` are retained.
- Retention: `retention_days` (default 14), pruned by a periodic job. At 5 s that is about 17,000 rows a day, so size is not a concern.
- This is the `METRIC_SAMPLE` entity from the Chapter 4 ERD, kept wide on purpose (controlled denormalisation, Table 4.3).

## 9. OpenTelemetry adapter

`OtelSampleExporter` implements `SampleExporter` and is the only module that imports `opentelemetry`. It records each `Sample` through five synchronous gauge instruments using an isolated `MeterProvider` with a single in-memory metric reader (`InMemoryMetricReader`). No global OpenTelemetry state is read, set or mutated, so instances remain isolated. No network exporter exists, keeping the "no network from the core" rule intact.

The five gauge metrics, their units and mapping:
- `system.cpu.utilization` (unit `"1"`): `cpu_pct / 100.0`
- `system.memory.utilization` (unit `"1"`): `ram_pct / 100.0`
- `system.filesystem.utilization` (unit `"1"`): `disk_pct / 100.0`
- `mendro.disk.growth` (unit `"%/min"`): `disk_growth_pct_per_min` (signed)
- `mendro.network.throughput` (unit `"kbit/s"`): `net_kbps`

Operational flags (`during_incident`, `llm_running`) are deliberately not exported (YAGNI). The Sample `timestamp` is not passed to OpenTelemetry (the SDK stamps its own recording time).

Any error from OpenTelemetry raises `ExportError`. The adapter performs no logging and keeps no failure counters: `CollectorService` guards the export step and counts failures. It can be disabled by setting `otel_enabled=false`.

The proposal promises "in OpenTelemetry format", so this adapter is required, but it must stay thin and optional.

## 10. Service wiring

`CollectorService` owns an APScheduler `BackgroundScheduler` job (`max_instances=1`, `coalesce=True`, `misfire_grace_time` equal to half the interval) and a second job for retention pruning.

- `tick()` is a plain method that executes collect, store, and export. Each step is wrapped in a single `_guarded` exception helper catching `Exception` only (never `BaseException`, so `KeyboardInterrupt` propagates). Tests call `tick()` directly without needing a scheduler.
- Failure isolation: a store failure never prevents export; an export failure never affects store or `last_success_at`; a read failure leaves calculators uncorrupted.
- Logging: each step failure is counted. When consecutive failures hit `CONSECUTIVE_FAILURE_WARNING` (= 3), ONE warning is logged (`<step> has failed 3 consecutive times`); subsequent consecutive failures log nothing. When the step recovers, ONE info message is logged. Store, export, and prune follow the same rule.
- Retention pruning: driven by the `SamplePruner` protocol. `prune_once()` deletes samples older than `(clock.now() - settings.retention_s)`. When `pruner` is provided, `start()` executes `prune_once()` synchronously before scheduling, then schedules periodic pruning every `settings.prune_interval_s`.
- Lifecycle: `start()` is single-use and raises `RuntimeError` if called twice or after `stop()`. `stop(wait=True)` shuts down the scheduler idempotently. Context manager (`__enter__`/`__exit__`) calls `start()` and `stop()`.
- Thread-safe monitoring: `stats()` returns an immutable `CollectorStats` Pydantic snapshot protected by a mutex lock: ticks, stored, collect_failures, store_failures, export_failures, prune_failures, pruned_rows, consecutive_collect_failures, and last_success_at.
- Composition root: `build_collector_service(settings, stack, clock=None, flags=None)` in `backend/src/mendro/main.py` is the single factory where all concrete classes (`OwnProcessSet`, `PsutilReader`, `Collector`, `SqliteSampleRepository`, and optional `OtelSampleExporter`) meet. It wires dependencies, logs `config_warnings` at WARNING level, registers resource cleanups with `contextlib.ExitStack`, and returns the service un-started.

## 11. Settings (`CollectorSettings`)

| Setting | Default | Note |
|---|---|---|
| `interval_s` | 5 | Within the 3 to 5 s the proposal states |
| `growth_window_s` | 60 | 12 points at 5 s |
| `disk_path` | `/` | VM sets the sandbox mount |
| `db_path` | `.local/mendro.db` | Must not be under `disk_path` when monitoring the sandbox |
| `retention_days` | 14 | |
| `prune_interval_s` | 3600 | 1 hour between retention prunes |
| `own_process_names` | `[]` | See 6.6 |
| `otel_enabled` | `true` | |

Values are validated (interval greater than 0, window at least 3 intervals, retention at least 1). No magic numbers in code (ENGINEERING section 11).

## 12. Platform notes

- Built and smoke-tested on macOS. Re-verified on Linux in V2 (the phase table already says so).
- macOS APFS containers share free space across volumes, so disk percentages on the Mac are indicative only. They are not used for any evaluation result.
- `available` memory has slightly different meaning on macOS and Linux. The formula is the same, and V2 checks that Linux numbers match `free -m`.

## 13. Test plan

| Level | What |
|---|---|
| Unit | `DiskGrowthTracker` (ramp, flat, decline, window eviction, under 3 points), `RateCalculator` (normal, reset, zero dt), `Collector` with `FakeReader` + `FakeClock` + `FakeFlags` |
| Property (hypothesis) | Growth slope of a linear ramp equals the ramp rate. Clamped outputs are always in 0 to 100. Network rate never negative. |
| Adapter | `OwnProcessSet` and `PsutilReader` with a fake psutil module (monkeypatched): `AccessDenied`, `NoSuchProcess`, subtraction going below zero, child processes appearing and disappearing |
| Storage | `tmp_path` and `:memory:` databases: round trip, migration, `training_window` exclusion, prune, concurrent `add` from threads |
| Service | `tick()` with failing reader, failing store, failing exporter: each failure counted, loop continues, other steps still run |
| Architecture | `import-linter` contract for the collector |
| Live (opt-in) | One `@pytest.mark.live` test and the smoke CLI read real psutil, read-only. Skipped by default. |

Coverage target: at least 90% on `collector/` and `storage/sample_repository.py`. `mypy --strict` on `collector/`.

## 14. Acceptance (from the phase table)

1. [x] `make check` passes (lint, typecheck, arch, tests).
2. [x] `make collector-smoke` prints N real samples on the Mac, read-only, and writes nothing except an optional temp DB under `.local/`.
3. [x] Own-process exclusion is demonstrated: a test busy loop in a child process inflates CPU in the raw system figure but not in the stored sample.
4. [x] `PROGRESS.md` updated, work committed on `phase-T1-collector`, tagged `T1-done` only after the developer signs off.

## 15. Decisions that need approval at the T1 gate

| # | Decision | Recommended |
|---|---|---|
| 1 | Sampling interval | 5 s |
| 2 | Growth window and method | 60 s, least-squares slope |
| 3 | Own processes | Agent tree only. Ollama handled by `llm_running`. |
| 4 | Flags | Injected via `FlagProvider`, `NullFlags` by default |
| 5 | Disk path | `/` on the Mac, sandbox mount in the VM, DB kept outside it |
| 6 | New dependencies | `opentelemetry-api`, `opentelemetry-sdk` (pinned). Nothing else. |
| 7 | Failed read | Store nothing, count the failure |
| 8 | `anomaly_score` column | Added now, nullable, used by T2 |
| 9 | Network own-traffic | Documented limit, not subtracted |
| 10 | Record as Decision 0006 | Yes (the API reconciliation becomes 0007) |

## 16. Notes carried forward

- **T2:** must tolerate timestamp gaps, and must read `training_window()` rather than raw rows.
- **V2:** re-verify CPU, RAM, disk and network against `top`, `free` and `df` on Linux, with the sandbox as `disk_path`.
- **V6:** `main.py` supplies real `FlagProvider` objects from the incident manager and LLM planner.

## 17. As built (deviations from original design)

| Change | Prompt | Description | Reason |
|---|---|---|---|
| Warm-up in Collector | Prompt 6 | `Collector.warm_up()` owns priming and baseline seeding; service does not discard ticks. | Encapsulates priming artefacts inside collector, making collection and rates deterministic. |
| Nullable `anomaly_score` column | Prompt 7 | `anomaly_score REAL` included in migration 1 but unpopulated. | Avoids breaking schema changes when T2 arrives. |
| Dedicated `ExportError` | Prompt 8 | Added `ExportError` to `ports.py`; metrics defined in module table `METRIC_SPECS`. | Clean adapter boundary; prevents leaky third-party OTel exceptions into core. |
| Lazy warm-up in service | Prompt 9 | First tick warms up (returns `None`); subsequent ticks collect normally. | Idempotent service restart and clean tick loop without pre-start failures crashing daemon. |
| `SamplePruner` protocol | Prompt 9 | Defined `SamplePruner` protocol in `ports.py`; `SqliteSampleRepository` implements it. | Interface segregation: collector service does not depend on full repository interface for retention. |
| `ExitStack` in `main.py` | Prompt 9 | `build_collector_service` accepts `ExitStack` to manage resource lifetimes. | Explicit, deterministic cleanup of SQLite connections and OTel providers. |
| Smoke CLI strictly read-only | Prompt 10 | `python -m mendro.collector` prints to stdout and touches zero files or databases. | Ensures smoke test cannot pollute disk or create unwanted artifacts. |
