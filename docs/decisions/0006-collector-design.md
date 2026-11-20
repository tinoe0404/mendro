# Decision 0006: Collector Architecture and Metric Definitions

## Context
Phase T1 implements the system metric collector for Mendro. The collector samples host telemetry (CPU, RAM, disk usage, disk growth rate, and network throughput) on a recurring schedule, stores structured metric samples in SQLite, and optionally exports them using OpenTelemetry. Downstream components (the Isolation Forest detector in T2, matcher in T3, and verifier in T6) rely on these numbers being accurate, honest, and unpolluted by Mendro's own monitoring activity.

Section 15 of `docs/COLLECTOR_DESIGN.md` outlines ten architectural and operational decisions for the collector.

---

## Decisions

### 1. Sampling Interval (5 seconds)
- **Decision:** The collector samples every 5 seconds by default (`interval_s = 5`).
- **Why:** Balances timely anomaly detection (a 60-second runaway growth window collects 12 points) with low system overhead on SME machines. Aligns with the 3–5 second cadence specified in the project proposal.
- **Alternatives considered:** 1 second (excessive CPU overhead and SQLite write volume on low-spec systems); 10 seconds or slower (delays incident detection and limits regression window resolution).

### 2. Disk Growth Window and Calculation (60 seconds, Least-Squares Slope)
- **Decision:** `DiskGrowthTracker` computes growth rate over a 60-second rolling window (`growth_window_s = 60`) using a least-squares linear regression slope, scaled to percentage points per minute (%/min). Fewer than 3 sample points returns `0.0`.
- **Why:** Simple differences (last minus first) are heavily vulnerable to single-sample jitter or rounding noise. Least-squares linear regression provides robust slope estimation over noisy disk usage data.
- **Alternatives considered:** Two-point delta (too noisy); exponential moving average (lacks clear physical unit interpretation of %/min needed for policy thresholds).

### 3. Own-Process Exclusion Scope (Agent Process Tree Only; Ollama Excluded by Flag)
- **Decision:** `OwnProcessSet` subtracts CPU and RAM consumed by the Mendro agent process and all its recursive child processes, plus any processes explicitly listed in `own_process_names` (default empty). Ollama is **not** subtracted from raw metrics.
- **Why:** Ollama's resource usage during inference is explicitly tracked via the `llm_running` flag. The detector (T2) and verifier (T6) already filter out samples where `llm_running=True` when evaluating real application faults. Subtracting Ollama CPU/RAM from raw system metrics while simultaneously filtering on `llm_running` would double-handle the load and misrepresent actual system state.
- **Alternatives considered:** Subtracting Ollama as an own process (masks real resource saturation and risks hiding genuine machine distress caused by model execution).

### 4. Incident and LLM Flags Injection (`FlagProvider` Protocol, `NullFlags` Default)
- **Decision:** The collector does not inspect processes or incidents directly to determine `during_incident` or `llm_running`. Instead, it queries an injected `FlagProvider` protocol. In T1, a `NullFlags` stub (always returning `False`) is used.
- **Why:** Preserves the dependency inversion rule. The collector must not import or depend on the detector, planner, or incident manager.
- **Alternatives considered:** Collector inspecting system process lists for `ollama` (violates layer boundaries and creates tight coupling).

### 5. Monitored Disk Path and Database Location Isolation
- **Decision:** `disk_path` defaults to `/` on macOS and the 2 GB loopback sandbox mount (`/sandbox`) in the Linux VM. The SQLite database path (`db_path`, default `.local/mendro.db`) must reside outside the monitored `disk_path`. Settings validation warns if the database file is placed under `disk_path`.
- **Why:** Prevents the collector's own write operations (storing samples) from artificially inflating the monitored disk usage or growth rate.
- **Alternatives considered:** Allowing SQLite database on the monitored volume (causes measurement feedback loop during disk exhaustion tests).

### 6. Minimal Pinned Dependencies
- **Decision:** Phase T1 requires only `opentelemetry-api` (already pinned at `1.45.2`) and `opentelemetry-sdk==1.45.2`. All other requirements (`psutil`, `APScheduler`, `pydantic`, `pytest`, `hypothesis`) are already installed.
- **Why:** Satisfies the proposal requirement for OpenTelemetry formatting without bringing in unnecessary network exporters, gRPC runtimes, or heavy telemetry stacks.
- **Alternatives considered:** Full OpenTelemetry distro or OTLP exporter packages (unnecessary, violates the rule prohibiting network calls from agent core).

### 7. Failure Handling on Sensor Reads (Store Nothing, Count Failure)
- **Decision:** If a system reading fails (raising `ReadError`), the collector stores **no sample** for that tick, logs the error, and increments a read failure counter in `CollectorService.stats()`. Three consecutive read failures logs a single warning.
- **Why:** Mendro never fabricates data. A missing sample represents an honest temporal gap; interpolating or repeating previous values creates false evidence for the verifier.
- **Alternatives considered:** Imputing last-known values (risks false anomaly detection or false verification approval).

### 8. Nullable `anomaly_score` Column in SQLite Table
- **Decision:** The `metric_sample` SQLite table includes an `anomaly_score REAL` column that is `NULLABLE` and left unpopulated in T1.
- **Why:** Avoids a breaking database schema migration between T1 (collector) and T2 (detector), allowing T2 to update or write anomaly scores into the existing table schema.
- **Alternatives considered:** Omitting the column until T2 (requires an `ALTER TABLE` migration immediately in the next phase).

### 9. Network Own-Traffic Unsubtracted
- **Decision:** `RateCalculator` computes system-wide network throughput (kbps) across all non-loopback network interfaces. Mendro's own network usage is not subtracted, but loopback (`127.0.0.1`) is excluded.
- **Why:** `psutil` does not provide per-process network I/O counters on Linux or macOS without kernel-level tracing (e.g. eBPF) or root permissions, violating the unprivileged user rule. Loopback exclusion prevents local web dashboard traffic from inflating network throughput.
- **Alternatives considered:** Kernel modules or eBPF (requires root/sudo, violates AGENTS.md guardrails).

### 10. Record Decision Sequence
- **Decision:** This decision is recorded as Decision 0006. The upcoming API reconciliation decision (between frontend OpenAPI schema and backend FastAPI routes) is designated Decision 0007.
- **Why:** Maintains chronological continuity and prevents numbering collisions across tracks.

### 11. Warm-Up Owned by Collector (`Collector.warm_up()`)
- **Decision:** Priming hardware counters and seeding rate baselines is owned by `Collector.warm_up()`, and executed lazily on the first tick of `CollectorService`.
- **Why:** Keeps priming and delta math encapsulated within the domain collector rather than leaking rate calculator baselines into the scheduling service. Lazy invocation ensures the service loop starts without pre-tick priming failures crashing initialization.
- **Alternatives considered:** Service discarding the first N ticks (leaks rate math into scheduler); synchronous priming in `__init__` (fails if sensors momentarily unavailable at creation time).

### 12. ExportError and Centralized Failure Isolation Boundary
- **Decision:** `ExportError` in `ports.py` is the only exception raised by exporters. `CollectorService._guarded()` serves as the single exception boundary catching `Exception` (never `BaseException`) for collect, store, export, and prune steps.
- **Why:** Guarantees failure isolation (e.g. store failure does not stop export, export failure does not block store or update `last_success_at`) while preventing repeated try/except boilerplate.
- **Alternatives considered:** Separate exception handling in each method (duplicates error counters and logging rules).

### 13. Segregated Retention Pruning Protocol (`SamplePruner`)
- **Decision:** Introduced `@runtime_checkable class SamplePruner(Protocol)` with `prune(older_than: float) -> int` in `collector.ports`.
- **Why:** Follows the Interface Segregation Principle: `CollectorService` only needs pruning capability from storage, not the full querying repository interface.
- **Alternatives considered:** Making `CollectorService` depend directly on `SqliteSampleRepository` (violates architecture boundary forbidding collector from importing storage).

### 14. Dedicated Retention Pruning Cadence (`prune_interval_s`)
- **Decision:** Added `prune_interval_s: float = 3600.0` (1 hour) and `@property retention_s -> float` to `CollectorSettings`.
- **Why:** Decouples high-frequency telemetry collection (every 5s) from heavy retention deletion queries on SQLite, running deletions once at service start and hourly thereafter.
- **Alternatives considered:** Running `DELETE FROM metric_sample` on every tick (unnecessary SQLite WAL churn and I/O lock contention).

### 15. Composition Root Lifetime Management via `ExitStack`
- **Decision:** `build_collector_service(settings, stack, clock=None, flags=None)` in `backend/src/mendro/main.py` wires concrete implementations and registers cleanups on a passed `contextlib.ExitStack`.
- **Why:** Ensures all stateful resources (`SqliteSampleRepository` connection lock, `OtelSampleExporter` in-memory meter provider) are closed deterministically when the application context exits, without global singletons.
- **Alternatives considered:** Service owning resource instantiation directly (violates dependency inversion and imports concrete storage/otel into collector).

### 16. Smoke CLI Purely Read-Only (No `--store` Flag)
- **Decision:** The smoke CLI (`python -m mendro.collector`) writes formatted telemetry rows exclusively to stdout and contains no `--store` or database persistence options.
- **Why:** Adheres strictly to the read-only core principle: running a diagnostic smoke test on a live system must leave zero disk artifacts, temp databases, or schema traces behind.
- **Alternatives considered:** Adding a `--store` flag to write temporary SQLite files (unnecessary complexity, risks leaving abandoned database files in production or sandbox environments).

---

## Consequences
- The collector architecture remains strictly read-only, deterministic, and modular.
- Zero network calls are made by the core collector.
- OpenTelemetry integration is fully self-contained using an in-memory SDK reader.
- `SqliteSampleRepository` structurally implements `SampleStore` and `SamplePruner` so `collector` never imports `storage`.
