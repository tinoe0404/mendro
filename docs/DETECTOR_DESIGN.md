# Mendro Detector Design (Phase T2)

Commit as `docs/DETECTOR_DESIGN.md`. This is the detailed design for phase T2. `ENGINEERING.md`, `VM_FREE_TRACK.md` and `COLLECTOR_DESIGN.md` stay the source for principles, phase order and the collector contracts. If a decision here changes, edit this file first, then the code, and record the reason in `docs/decisions/`.

---

## 1. Purpose and non-goals

The detector turns the stream of `Sample`s into two things: an **anomaly score** for every sample, and a small **incident state machine** that says when something unusual has started, when it is serious enough to plan a fix, and when it has cleared.

**It does:** extract features, train an Isolation Forest on the machine's own normal behaviour, derive two thresholds, score each sample, apply persistence, apply fixed safety limits, retrain on a schedule, and keep the incident state.

**It does not:** decide what the fault is (T3 matcher), plan a fix (T3, T4), verify anything (T6), write incident records or explanations (later phases), or set `llm_running` (T4). It never changes the machine. It makes no network calls.

## 2. Engineering standards (apply to every T2 prompt and every line of T2 code)

These are the ten standards agreed for this project. Every T2 prompt repeats the "standing block" in section 2.2, and the close-out prompt audits the code against all ten.

### 2.1 The ten standards and what they mean in the detector

| # | Standard | In the detector this means |
|---|---|---|
| 1 | **DRY** | One feature list, one score-to-level function, one validation helper, one set of test builders. No copy-pasted thresholds or fixtures. |
| 2 | **KISS / YAGNI** | Five features, one model type, two thresholds. No model registry, no pickling, no plugin system, no setting that nothing reads. |
| 3 | **SOLID** | One reason to change per class (features, model, thresholds, persistence, tracker, retraining are separate). Depend on small protocols (`TrainingSource`, `ScoreSink`), not on the repository. |
| 4 | **Separation of concerns** | Pure maths and state machines apart from I/O and scheduling. scikit-learn only in `model.py`. APScheduler only in `service.py`. |
| 5 | **Clean architecture** | Dependencies point inward to `models`. `make arch` enforces it. The detector never imports the collector, storage, planners, verifier, matcher, explain, api, notify, executor or evidence. |
| 6 | **Low coupling, high cohesion** | Small public surface per module. The tracker knows nothing about sklearn. The model knows nothing about incidents. |
| 7 | **Security by design** | Read-only, no pickle (a model file is never loaded from disk), no shell, no bare `except` (one documented catch-all in the service), inputs validated at the boundary, no secrets. |
| 8 | **Design patterns** | Only where one removes real duplication or coupling (immutable `ModelBundle` swapped atomically, a small state machine, ports and adapters). None for show. |
| 9 | **Unit and integration testing** | Behaviour, not implementation. Exact-value tests, property tests, failure tests, one integration test per seam. Shared builders. Tests are never weakened. |
| 10 | **Refactoring** | Behaviour-preserving, small steps, tests green after each. Every few prompts a short audit and cleanup, and a full audit at close-out. |

### 2.2 Standing block (copied into every T2 prompt)

```
STANDARDS (apply while writing, report any deviation)
- No duplicated logic: reuse existing helpers (fakes, fixtures, builders, constants, validators)
  before writing new ones.
- Smallest design that satisfies this prompt. No unused options, layers or settings.
- One class, one job. Pure logic separate from I/O. Depend on protocols, not concrete adapters.
- Dependencies point inward, `make arch` passes, no new forbidden imports.
- Read-only toward the machine, no network, no shell strings, no pickle, no bare except,
  inputs validated at the boundary.
- A design pattern only if it removes real duplication or coupling.
- Tests check behaviour, share fixtures and builders, and are never weakened.
```

### 2.3 Prompt rules (same as T1)

Tests first. Do not change the `Sample` model, any contract, `policy.yaml` or a frozen decision without written approval. No new dependency or install without the exact command shown first and my approval. Never invent results: every number in `PROGRESS.md` comes from output that was actually run and pasted. Commit on `phase-T2-detector`, one concern per commit, do not merge and do not tag. Each prompt ends with: `make check` real output, coverage for the new files, `PROGRESS.md` updated, and a short summary.

## 3. Design principles specific to the detector

| Principle | Consequence |
|---|---|
| Learn only normal | Training uses `training_window(exclude_flagged=True)` plus a safety margin before incident runs, so a fault is not learned as normal. |
| Fail safe | If a model cannot be trained or validated, the old model stays, or the detector stays in cold start on fixed limits. It never runs on a broken model. |
| Two independent signals | The model score and the fixed policy limits both feed the level. A model that has drifted cannot hide a full disk. |
| Deterministic | Fixed seed, injectable clock, decisions based on sample timestamps only, synthetic data from a seeded generator. |
| Immutable state swaps | A model and its thresholds live in one frozen `ModelBundle`, replaced as a whole. A tick never sees a model paired with the wrong thresholds. |
| Honest numbers | Thresholds are approved by the developer from real report output, not hard-coded from theory. |

## 4. Data flow

```
 CollectorService tick -> store.add(sample) -> exporter.export(sample)
                                                   |
                                  FanOutExporter (OpenTelemetry, DetectionStep)
                                                   |
                                                   v
 DetectionStep.export(sample)
   |-- Detector.observe(sample)
   |     |-- features(sample)                     (features.py)
   |     |-- ModelBundle? -> score, level         (model.py, thresholds.py)
   |     |      cold start -> fixed limits only
   |     |-- FixedLimits.breached(sample)         (limits.py) -> hard floor
   |     |-- IncidentTracker.update(level, ts)    (tracker.py, persistence.py)
   |     v
   |   Detection(score, level, source, mode, events)
   |-- ScoreSink.write(ts, score, level)          (repository, migration 2)
   v
 events: OPENED, READY_FOR_PLANNING, CLEARED  -> later phases (T3 planner trigger, executor, dashboard)

 DetectorService (APScheduler)
   job "detector-retrain" every retrain_check_interval_s:
     Retrainer.retrain() -> ModelBundle | None -> Detector.swap_bundle()

 DetectorFlags (FlagProvider) -> Collector reads during_incident from the tracker state
```

The flag for sample N reflects the incident state **before** sample N is processed (the collector reads flags while collecting). That is correct: the flag means "an incident was already open when this was measured".

## 5. Module layout and dependency rules

```
backend/src/mendro/
  detector/
    __init__.py
    types.py          # DetectionLevel, DetectionMode, DetectionSource, EventType, Detection, IncidentEvent
    ports.py          # TrainingSource, ScoreSink (protocols)
    features.py       # FEATURE_NAMES, to_features(sample), to_matrix(samples)
    limits.py         # FixedLimits, level from fixed limits
    thresholds.py     # thresholds_from_scores, validation
    model.py          # ModelBundle, fit_bundle, score_sample (the ONLY module importing sklearn)
    persistence.py    # PersistenceWindow(m, n)
    tracker.py        # IncidentTracker state machine
    detector.py       # Detector (orchestration)
    flags.py          # DetectorFlags (implements collector FlagProvider structurally)
    retrain.py        # select_training_samples, Retrainer
    service.py        # DetectorService (APScheduler retrain job)
    synthetic.py      # seeded normal load and five fault shapes
    report.py         # detection report (metrics, CSV, optional figure)
    __main__.py       # python -m mendro.detector report
  collector/fanout.py # FanOutExporter (new file only; the rest of collector/ stays as signed off)
  storage/schema.py   # migration 2: detection_level column
  storage/sample_repository.py  # write_detection(ts, score, level), training_window already exists
  config/settings.py  # DetectorSettings
```

Dependency rule: `detector` imports `models` and `config.settings` only (plus numpy, scikit-learn and APScheduler, each confined to one module). It satisfies the collector's `FlagProvider` structurally, so it never imports `collector`. `main.py` is the only place that knows both.

`import-linter` contracts to add:
- `mendro.detector` must not import `collector`, `storage`, `verifier`, `planners`, `matcher`, `explain`, `api`, `notify`, `executor`, `evidence`.
- `sklearn` may be imported only by `mendro.detector.model`.
- `apscheduler` may be imported only by `mendro.collector.service` and `mendro.detector.service`.
- No mendro module may import `pickle`, `joblib` or `shelve` (no model files).

## 6. Contracts

### 6.1 Types (`detector/types.py`, all frozen)

| Type | Values or fields |
|---|---|
| `DetectionLevel` | `NORMAL`, `LOWER`, `UPPER` (ordered: UPPER > LOWER > NORMAL) |
| `DetectionMode` | `COLD_START`, `MODEL` |
| `DetectionSource` | `NONE`, `MODEL`, `LIMIT` (what produced the level) |
| `EventType` | `OPENED`, `READY_FOR_PLANNING`, `CLEARED` |
| `IncidentEvent` | `type`, `seq` (incident counter in this run), `timestamp` |
| `Detection` | `timestamp`, `score: float | None`, `level`, `source`, `mode`, `events: tuple[IncidentEvent, ...]`, `incident_open: bool` |

`score` is `None` in cold start. These enums stay inside `detector/`. If another layer needs them, they move to `models/` with written approval.

### 6.2 Ports (`detector/ports.py`)

```python
class ModelError(Exception):
    """Raised when an anomaly scorer cannot produce a finite score."""

class Scorer(Protocol):
    def score_sample(self, sample: Sample) -> float: ...
    @property
    def thresholds(self) -> Thresholds: ...
    @property
    def trained_at(self) -> float: ...

class TrainingSource(Protocol):
    def training_window(self, since: float, exclude_flagged: bool = True) -> list[Sample]: ...

class ScoreSink(Protocol):
    def write_detection(self, timestamp: float, score: float | None, level: DetectionLevel) -> None: ...
```

`SqliteSampleRepository` already provides `training_window`. The Retrainer calls it with `exclude_flagged=False`, while `exclude_flagged=True` stays available for other callers. `write_detection` is added in migration 2 work (prompt D8). Detector code never imports storage.

## 7. Detection logic

### 7.1 Features
Exactly the five from `ENGINEERING.md`: `cpu_pct`, `ram_pct`, `disk_pct`, `disk_growth_pct_per_min`, `net_kbps`. One constant tuple `FEATURE_NAMES` and one function `to_features(sample)`; `to_matrix` stacks them. Trees are invariant to monotone scaling, so no scaling step exists. A non-finite feature raises `ValueError` (the collector already guarantees finite values, so this is a boundary guard only).

### 7.2 Model
scikit-learn `IsolationForest(n_estimators=200, random_state=seed, n_jobs=1, contamination="auto")`. `n_jobs=1` keeps training deterministic and gentle on a small machine. The score is `-decision_function(x)`, so **higher means more unusual**. `fit_bundle(samples, settings)` returns a frozen `ModelBundle` (forest, `lower`, `upper`, `trained_at`, `n_samples`). The forest object is opaque: no scikit-learn type appears in any public signature outside `model.py`.

### 7.3 Thresholds
`lower = percentile(train_scores, 99.0)`, `upper = percentile(train_scores, 99.9)` (numpy linear interpolation), computed from the scores of the training set itself, as `ENGINEERING.md` specifies. With 200 trees each built on 256 sub-sampled points, in-sample scores are close to out-of-sample scores for a training set of a few thousand rows, and the detector report measures the true false-alarm rate on a separate normal run, so any optimism is visible. A bundle is rejected unless both thresholds are finite and `upper > lower` strictly.

### 7.4 Level from one sample
`level = max(model_level, limit_level)`:
- `model_level`: `UPPER` if `score > upper`, `LOWER` if `score > lower`, else `NORMAL`. Strict greater-than.
- `limit_level`: `UPPER` if any fixed limit is breached (`cpu_pct`, `ram_pct`, `disk_pct` at or above their limits, or `disk_growth_pct_per_min` at or above its limit), else `NORMAL`.
- `source` records which side decided (`LIMIT` wins ties).

The fixed limits come from the `thresholds` section of `policy.yaml` (90 / 90 / 90 / 2). They stay active after cold start as a **hard floor**, so a model that has slowly learned a nearly full disk as normal still cannot hide it. This is approved decision D2.

**As built (D6).**
- Real API names: `score_to_level(score, lower, upper)`, `score_sample(bundle, sample)`, `score_samples(bundle, samples)`, `calculate_thresholds(scores, lower_pct, upper_pct)`.
- `Scorer` protocol defined around `ModelBundle` API (`score_sample(sample) -> float`, `@property thresholds -> Thresholds(lower, upper)`, `@property trained_at -> float`).
- `Detector.observe(sample)` reads scorer reference under `threading.RLock` and performs scoring outside the lock so inference latency does not block bundle swaps or state queries.
- Degraded scoring: if `scorer.score_sample` raises `ModelError` (and only `ModelError`), the sample is handled in cold-start mode (`score=None`, `model_level=NORMAL`, `mode=COLD_START`), `scoring_failures` is incremented, and fixed limits still apply. Non-`ModelError` exceptions propagate.
- Rule D13: if `sample.llm_running` is True, the sample is scored for observability records but does not drive the tracker (`level=NORMAL`, `source=NONE`, `events=()`, `incident_open` unchanged). The incident tracker is bypassed.
- Read-only properties (thread-safe): `incident_open`, `mode`, `thresholds`, `trained_at`, `scoring_failures`.
- `DetectorFlags(detector)` satisfies collector's `FlagProvider` protocol structurally without importing `mendro.collector`: `during_incident()` returns `detector.incident_open`, `llm_running()` returns `False`.

### 7.5 Cold start
Until a valid `ModelBundle` exists (fewer than `min_train_samples` usable samples, or the first fit failed), `mode = COLD_START`, `score = None`, and the level comes from the fixed limits only. Persistence and the incident state machine behave exactly the same. Cold start also applies to a restarted agent until it has retrained from the database. Models are never saved to disk (D9).

## 8. Incident state machine (`tracker.py`, `persistence.py`)

States: `IDLE` and `OPEN`. Events: `OPENED`, `READY_FOR_PLANNING` (at most once per incident), `CLEARED`.

| Situation | Rule |
|---|---|
| Open | In `IDLE`, a sample with level `LOWER` or `UPPER` opens an incident, emits `OPENED`, and increments `seq`. |
| Persistence | While `OPEN`, a `PersistenceWindow(m=3, n=5)` records, for each sample since opening (including the opening sample), whether its level was `UPPER`. When at least 3 of the last 5 are `UPPER`, emit `READY_FOR_PLANNING` once. With fewer than 5 samples the window uses the samples it has, so the earliest possible ready is the third sample. |
| Close | While `OPEN`, `clear_samples` (default 5) consecutive `NORMAL` samples emit `CLEARED` and return to `IDLE`. A non-normal sample resets the clear counter. This hysteresis stops an incident flapping around the lower threshold. |
| Gaps | If the time since the previous sample exceeds `max_gap_s` (default 6 times the collector interval), the persistence window and the clear counter reset. The incident state itself is kept. Samples on either side of a gap are never counted as consecutive. |
| After ready | The incident stays `OPEN` until it clears. Fixing it is the executor's concern (later); the detector only reports what the machine looks like. |
| Flag | `incident_open` is exposed to `DetectorFlags.during_incident()`. |

Decisions use sample timestamps only, never the wall clock, so the tracker is deterministic.

**Noise warning (tuning at the gate).** With a 99th percentile lower threshold, about 1 in 100 normal samples is above it, so incidents may open often on a healthy machine (they clear by themselves, like scenario S6 in the dashboard). Planning is protected by the stricter upper threshold and persistence. The report prints both rates (false opens per hour, false ready per hour). If the open rate is unacceptable, the gate may raise the lower percentile or add an `open_consecutive` setting. That setting is **not built** unless the report shows it is needed (YAGNI).

**As built (D5).** A backwards or repeated timestamp is treated like a gap; every sample since opening (including NORMAL ones) goes into the persistence window; events can only share an update as described (OPENED and READY can come from the same update only when m == 1; CLEARED and READY never come from the same update).

## 9. Retraining (`retrain.py`, `service.py`)

- The `Retrainer` calls `training_window(since, exclude_flagged=False)`. `select_training_samples(samples, margin_s)` is the SINGLE place that excludes, in memory: (a) samples with `during_incident` or `llm_running` set, and (b) unflagged samples within `exclusion_margin_s` (default 300 s) before the start of any `during_incident` run. Reason: exclusion inside SQL hides where an incident started, so the margin could not be applied. This stops the quiet start of a fault, which looked normal before the incident opened, from being learned as normal. A slow fault whose onset is longer than the margin can still leak a little. That limit is stated in the report, and the hard floor in 7.4 covers the worst case.
- `Retrainer.retrain() -> ModelBundle | None`: reads `training_window(now - train_window_s)`, applies the selection, requires at least `min_train_samples`, fits, validates, and returns the new bundle or `None`. It never raises for "not enough data".
- `DetectorService`: one APScheduler job every `retrain_check_interval_s` (default 300 s). It retrains when there is no bundle (leaving cold start as soon as there is enough data) or when the bundle is older than `retrain_interval_s` (default 3600 s). The new bundle replaces the old one in a single reference swap under a lock. A failed retrain keeps the old bundle and is counted. Single-use start/stop, `max_instances=1`, `coalesce=True`, the same pattern as `CollectorService`. Its one guarded step is the second documented catch-all in the project, with a comment saying why.
- Retraining runs in the agent's own process, so the collector's own-process exclusion already removes its CPU and memory from the readings.

**As built (D7).**
- `select_training_samples(samples, margin_s)` is the single exclusion point in memory. It applies two rules in linear time ($O(N)$ via a two-pointer sweep): (a) drops all samples with `during_incident=True` or `llm_running=True`, and (b) drops all unflagged samples whose timestamp lies in `[run_start - margin_s, run_start)` for any `during_incident` run, where the lead-in boundary is inclusive at `run_start - margin_s`. Samples with `llm_running=True` create no margin and are not part of an incident run.
- `Retrainer(source, settings, clock)`: queries `source.training_window(now - train_window_s, exclude_flagged=False)`, filters clean samples via `select_training_samples`, returns `None` when clean samples are fewer than `min_train_samples` (insufficient data is not an error), and fits `ModelBundle` via `fit_bundle`. Constant/degenerate datasets raise `ModelError` (wrapping `fit_bundle`'s `ValueError`), while `source` exceptions propagate unchanged.
- `DetectorService(detector, retrainer, clock, settings, scheduler)`: manages scheduled periodic retraining checks. Runs one `check()` synchronously at `start()` so restarted agents leave cold start immediately if enough data exists. Swaps new bundles into `Detector` atomically under lock. Counters (`checks`, `retrain_successes`, `insufficient_data`, `retrain_failures`, `scoring_failures`, `last_trained_at`) are exposed in frozen `DetectorStats`.
- Shared `StepGuard` in `mendro.support.guard`: extracted from `collector.service`, standard library only, catches `Exception` (never `BaseException`), logs `WARNING` at the consecutive failure threshold (default 3) with exception type and message without traceback, and `INFO` on recovery. Enforced by import-linter contract that `mendro.support` imports no other mendro module.


## 10. Persistence and wiring

- **Migration 2** (in `storage/schema.py`) adds a nullable `detection_level INTEGER` to `metric_sample` (0 normal, 1 lower, 2 upper). The `anomaly_score` column already exists from migration 1, so no change is needed there. This corrects the earlier carry-forward note that said migration 2 owns the score column. The level is stored because thresholds change after each retrain, so the level at the time cannot be recomputed later from the score.
- `SqliteSampleRepository.write_detection(timestamp, score, level)` updates the row by timestamp. It is the only new storage method.
- `FanOutExporter` (new file `collector/fanout.py`): implements `SampleExporter`, calls each child exporter independently, and raises one `ExportError` after all have run if any failed, so one failing consumer cannot starve another and the service still counts the failure. Order: OpenTelemetry then detection.
- `DetectionStep` (in `detector/`): implements `SampleExporter` structurally, calls `Detector.observe`, then `ScoreSink.write_detection`.
- `main.py` gets `build_detector(...)` using the same `ExitStack` pattern as the collector factory. It builds `FixedLimits` from the loaded policy and wires `DetectorFlags` into the collector.
- `llm_running` stays `False` until T4 provides a real provider. A small combiner for two flag sources is a T4 concern.

**As built (D7).**
- Retraining pipeline and service operate purely against `TrainingSource` protocol without touching storage (`InMemoryTrainingSource` test double records queries; `SqliteSampleRepository` will satisfy in D8).
- `DetectorService` is permitted APScheduler access via import-linter contract in `pyproject.toml`, mirroring `CollectorService`. Full wiring into `main.py` and pipeline exporter fan-out deferred to D8 as planned.

**As built (D8).**
- **Migration 2 and `LATEST_VERSION`:** `storage/schema.py` defines `COL_DETECTION_LEVEL = "detection_level"`, `LATEST_VERSION = len(MIGRATIONS)`, and migration 2 adding nullable `detection_level INTEGER CHECK (detection_level IN (0, 1, 2))`. Idempotent migration with transactional `PRAGMA user_version` updates; databases newer than `LATEST_VERSION` raise `StorageError` and remain untouched.
- **`write_detection` semantics:** `SqliteSampleRepository.write_detection(timestamp, score, level)` updates `anomaly_score` and `detection_level` by timestamp under lock with bound parameters. Rejects non-finite values and bools; raises `StorageError("no sample at that timestamp")` if 0 rows matched. Plain `int` parameter structurally satisfies `ScoreSink` protocol without importing detector. Score read methods are explicitly omitted until V6.
- **`FanOutExporter`:** `collector/fanout.py` wraps an ordered sequence of `SampleExporter` instances. Executes all children even if earlier ones fail. Uses a documented catch-all for `Exception` (never `BaseException`) for failure isolation, raising a chained `ExportError` summarizing all failures.
- **`DetectionStep`:** `detector/step.py` implements `SampleExporter` structurally. Invokes `detector.observe(sample)` first to advance incident tracking, logs emitted lifecycle events at INFO, then invokes `sink.write_detection(...)`. Sink errors propagate without unwinding detector state.
- **`build_pipeline` and Service Start Order:** `main.py` wires repository, fixed limits, cold-start detector, `DetectorFlags`, optional `OtelSampleExporter`, `DetectionStep`, `FanOutExporter`, `Collector`, `CollectorService`, `Retrainer`, and `DetectorService` in a single factory returning a frozen `Pipeline` dataclass. Intended lifecycle: start `DetectorService` first (synchronous check exits cold start immediately if DB contains historical data), then start `CollectorService`; stop in reverse order. Neither scheduler is started at import or build time.

## 11. Settings (`DetectorSettings`)

| Setting | Default | Note |
|---|---|---|
| `n_estimators` | 200 | From the plan |
| `seed` | 42 | Fixed for determinism |
| `lower_percentile` | 99.0 | Starting value, approved at the gate |
| `upper_percentile` | 99.9 | Starting value, approved at the gate |
| `persistence_m` / `persistence_n` | 3 / 5 | From the plan |
| `clear_samples` | 5 | Hysteresis (D3) |
| `max_gap_s` | 30.0 | 6 times the 5 s interval |
| `min_train_samples` | 1000 | About 83 minutes at 5 s, enough for a 99.9th percentile (D6) |
| `train_window_s` | 86400 | Rolling 24 hours |
| `exclusion_margin_s` | 300 | See section 9 (D5) |
| `retrain_check_interval_s` | 300 | How often the job looks |
| `retrain_interval_s` | 3600 | Maximum model age |

Validation: percentiles in (0, 100) and `lower_percentile < upper_percentile`; `persistence_m <= persistence_n`; `max_gap_s` greater than the sample interval; `min_train_samples >= 100`. Fixed limits are not a setting here: they come from the policy file.

## 12. Synthetic data and the detection report

### 12.1 Generator (`synthetic.py`)
Seeded numpy generator, no global state. **Normal load:** CPU around 15 to 35 percent with noise and occasional short bursts, RAM 40 to 55 percent drifting slowly, disk rising very slowly with noise, network bursty (log-normal). **Five fault shapes** (from `VM_FREE_TRACK.md`): a fast disk ramp (temp files), a slower disk ramp (logs), a steady RAM climb (memory leak), a service-down signature, a config-error signature. Each shape has a labelled onset and end time, like the label files the VM fault scripts will write.

**Honest limit.** The last two shapes are guesses until V1 builds the real test app. A metrics-only detector can only flag a fault that changes metrics. V1 must therefore give every fault script a measurable signature (for example the wrong setting makes the app spin or log heavily; stopping PostgreSQL makes the app fail in a loop). This is carried forward as a V1 requirement.

**As built (D3).** Normal load constants: `CPU_MEAN=25`, `CPU_DAILY_AMPLITUDE=8`, `CPU_AR_PHI=0.9`, `CPU_AR_NOISE_SD=3.0` (stationary AR(1) with `innov_sd ≈ 1.308`), `CPU_BURST_PROB=0.004` (length 3–10, height 20–35); `RAM_MEAN=48`, `RAM_STEP_SD=0.15`, `RAM_REVERSION_SPEED=0.001`; `DISK_START=55`, `DISK_DRIFT_PER_MIN=0.0005`, `DISK_NOISE_SD=0.02`; `NET_MEDIAN=150`, `NET_SIGMA=0.9`, `NET_SPIKE_PROB=0.002` (5×–10×). Fault rates: `DISK_TEMP_FILES_RATE=0.6 %/min`, `DISK_LOGS_RATE=0.12 %/min`, `MEMORY_LEAK_RATE=0.25 %/min`, `SERVICE_DOWN_CPU_MULT=0.15`, `SERVICE_DOWN_NET_MULT=0.1`, `CONFIG_ERROR_CPU_ADD=45`. Caps: `RAM_CAP=99`, `DISK_CAP=99`. Labels use a half-open `[onset_ts, end_ts)` window. Seven independent child RNG streams via `SeedSequence.spawn(7)` ensure prefix stability. Growth rate uses trailing difference over `growth_window_s` (the real collector uses least-squares; V2 validates). Generation of 120,960 samples (7 sim-days at 5 s) takes ~0.7 s.

### 12.2 Report (`make detector-report`)
Runs with a fixed seed set (default 5 seeds) so ranges, not single numbers, are shown. Outputs a printed table, `evaluation/out/detector/report.csv`, and one figure per fault shape (score, both thresholds, incident window). `evaluation/out/` is gitignored.

| Measure | Definition |
|---|---|
| Detection rate | Share of injected faults that reach `READY_FOR_PLANNING`, per fault shape |
| Time to open / time to ready | Seconds from fault onset to `OPENED` and to `READY_FOR_PLANNING` |
| False opens per hour | `OPENED` events per simulated hour on a long normal run |
| False ready per hour | `READY_FOR_PLANNING` events per simulated hour on the same run |
| Held-out check | Thresholds fitted on one normal run, false alarms counted on a different normal run |
| Source split | Share of detections decided by the model versus the fixed limit |

Pass criteria are **proposed** and the developer sets them at the gate: every shape reaches ready in every seed, and false ready per hour is below a stated figure. The report prints numbers only from real runs.

**As built (D9).**
- **Architecture and Modules:**
  - `detector/report.py`: Pure domain logic and computation. Implements `ReportConfig`, `SeedRun`, `Summary`, `run_report`, and `evaluate_criteria`. Evaluates both `model_plus_limits` and `limits_only` modes, and compares every fault run against a paired exact `CONTROL` run (same seed with no fault injected) to attribute detections.
  - `detector/report_output.py`: Output generation. Implements `format_text` for human-readable terminal rendering with fixed-width tables, and `write_csv` (`build_csv_rows`) for machine-readable long-format CSV export.
  - `detector/report_figures.py`: Publication-quality diagnostics. Implements `write_figures`, rendering two-subplot stacked figures using `matplotlib.figure.Figure` directly (thread-safe, no global `pyplot` state).
  - `detector/__main__.py`: CLI entry point (`python -m mendro.detector`). The detector has a single CLI entry point (no subcommands) because the detector is an embedded component whose only operational CLI need is evaluation and threshold acceptance.
- **CLI Options:**
  - Core: `--seeds` (default: 5), `--train-samples` (default: 17280), `--normal-samples` (default: 120960), `--fault-samples` (default: 3000), `--fault-onset-index` (default: 1000), `--fault-duration-samples` (default: 1000), `--base-seed` (default: 1234).
  - Output: `--out-dir` (default: `evaluation/out/detector`), `--no-figures` (skip PNG generation).
  - Acceptance Criteria: `--min-detection-rate`, `--max-time-to-ready-s`, `--max-time-to-open-s`, `--max-false-ready-per-hour`, `--max-false-open-per-hour`, `--required-faults`. Returns exit code 0 on pass, 1 on criteria failure or `ModelError`, 2 on argparse error, 130 on SIGINT.
- **Makefile Targets:**
  - `make detector-report`: Runs full evaluation (5 seeds, 17280 train, 120960 normal, exports CSV and 5 figures).
  - `make detector-report-quick`: Fast version for pre-commit (2 seeds, 3000 train, 20000 normal, `--no-figures`).
- **Architectural Isolation:**
  - Matplotlib is isolated via an `import-linter` contract (`Matplotlib isolation`) ensuring `matplotlib` is imported ONLY by `mendro.detector.report_figures`.
- **Name Map:**
  - Real names used throughout: `score_to_level`, `score_sample`, `score_samples`.

## 13. Test plan

| Level | What |
|---|---|
| Unit | Features (order, finite guard). Percentile thresholds and the `upper > lower` rule. Level from score and from limits, `max` and tie rule. Persistence window (3 of 5, fewer than 5 samples, reset). Tracker transitions (open, ready once, clear with hysteresis, reopen gets a new `seq`, gap resets counters not state). Margin selection in `select_training_samples` covers both (a) flagged samples and (b) lead-in margin within `margin_s` before an incident run, keeping unrelated clean rows. |
| Property (hypothesis, `derandomize=True`, `deadline=None`) | The tracker emits `READY` at most once per incident and never without a prior `OPENED`. `CLEARED` only after at least `clear_samples` normal samples. Levels never go below the fixed-limit level. Persistence never reports ready with fewer than `m` upper samples. Selection never returns a flagged sample. |
| Model | A forest trained on synthetic normal data scores injected faults higher than the held-out normal median. Same seed and data give identical scores. A constant-feature dataset or too few samples is rejected. A bundle swap is atomic (a reader thread never sees a mismatched pair). |
| Service | Retrain job with a recording scheduler: adds one job with the exact flags, leaves cold start when data is enough, keeps the old bundle on a failed retrain, counts failures, single-use start/stop, stop is idempotent. One real-scheduler test bounded with an Event. |
| Integration | Synthetic stream through `Detector` into `InMemory` sinks reproduces the report's events. `FanOutExporter` runs every child and raises one `ExportError`. Collector plus detector wired through `main.py` factories with fakes. |
| Storage | Migration 2 applies cleanly on a version 1 database, `write_detection` updates the right row, a missing timestamp raises `StorageError`. |
| Architecture | The four new `import-linter` contracts. |
| Live (opt-in) | Real collector with `DetectorFlags` for a short run, read-only, no faults injected: no crash, `during_incident` is consistent with the tracker. |

Coverage target: at least 90 percent on `detector/`. `mypy --strict` on `detector/`.

## 14. Acceptance

- [x] 1. `make check` passes (lint, mypy strict including `detector/` and `support/`, arch with 13 contracts, all 733 tests, 98% coverage).
- [x] 2. `make detector-report` runs on synthetic data and prints the evaluation table from real run (54.2s wall-clock time).
- [ ] 3. **Developer approves the thresholds** (percentiles and the report pass criteria) after reading that output. Pending developer sign-off at T2 gate (Gate input incomplete: FILL).
- [x] 4. Standards audit of the T2 code against section 2.1 is in `PROGRESS.md`, with every FIX NOW item fixed.
- [x] 5. `PROGRESS.md` updated, work on `phase-T2-detector`, tagged `T2-done` only after the developer signs off.

Objective 1 is **not** complete at T2. It completes at V2, when the detector flags the five real faults on the VM with no false alarms in a soak run.

## 15. Decisions that need approval at the T2 gate

| # | Decision | Recommended |
|---|---|---|
| D1 | Threshold percentiles | 99.0 and 99.9, calibrated on the training scores, checked on a held-out run |
| D2 | Fixed limits stay as a hard floor after cold start | Yes (`level = max(model, limit)`) |
| D3 | Close rule | 5 consecutive normal samples |
| D4 | Gap rule | Gap over 30 s resets persistence and clear counters, keeps the incident |
| D5 | Training exclusion margin before incident runs | 300 s |
| D6 | Cold start length and retraining | 1000 samples minimum, 24 h rolling window, check every 300 s, maximum model age 3600 s |
| D7 | Cold start output | `score = None`, level from fixed limits only |
| D8 | Wiring | `FanOutExporter` plus `DetectionStep`, migration 2 adds `detection_level`, `write_detection` |
| D9 | Model persistence | None. No pickle. Retrain from the database after a restart. |
| D10 | Flags | `DetectorFlags` supplies `during_incident`. `llm_running` stays `False` until T4. |
| D11 | Report pass criteria | Developer sets them after seeing real output |
| D12 | New dependencies | None. numpy, scikit-learn, pandas, matplotlib and APScheduler are already in `requirements.txt`. |
| D13 | LLM running bypasses tracker | Yes: scored for record, level NORMAL, source NONE, events (), tracker untouched |

## 16. Risks and honest limits

- **Metric-blind faults.** If a fault leaves no mark on CPU, RAM, disk or network, this detector cannot see it. V1 must give each fault a measurable signature (section 12.1).
- **Slow-fault contamination.** A fault that starts slower than the exclusion margin can be partly learned as normal. The hard floor and the held-out report limit the damage. State it in the final report.
- **Open noise.** The lower threshold alone will open some incidents on a healthy machine. Planning is protected by the upper threshold and persistence. The report quantifies both rates.
- **Synthetic is not real.** T2 results describe synthetic data only. V2 measures the real machine, and that is the number that matters.
- **Cold start blindness.** Until about 83 minutes of normal data exist, only the fixed limits protect the machine.
- **Restart.** The incident state is lost on restart, and the model is retrained from the database.

## 17. Notes carried forward

- **V1:** every fault script must produce a measurable metric signature, and must write a label file with fault type, onset and end time.
- **V2:** retrain on real load, re-tune the percentiles if the real false-alarm rate demands it, run a soak with no fault (expect no `READY_FOR_PLANNING`), and flag 5 of 5 real faults.
- **V6 and the frontend:** `Overview.thresholds` and `ScoredSample.anomaly_score` do not exist in cold start. The agent API needs a `mode` field and the dashboard needs a cold-start state ("Mendro is learning this machine"). Raise this in Decision 0007 (API reconciliation). V6 also needs score and level read methods on `SqliteSampleRepository` to serve historical scored samples to the API.
- **T4:** supply a real `llm_running` provider and combine it with `DetectorFlags`.
- **T3:** the planner trigger consumes `READY_FOR_PLANNING` events. Incident records and explanations are built later.
- **Frontend settings page:** its 50 to 99 percent threshold inputs map to the fixed limits (the hard floor), not to the model percentiles. Record that in Decision 0007.

## 18. Prompt plan for T2 (sent one at a time)

| # | Prompt | Output |
|---|---|---|
| D1 | Plan and gate | Design committed, `PROGRESS.md` plan, decision record (next free number; 0007 stays reserved for the API reconciliation), state check, no code |
| D2 | Contracts | `DetectorSettings`, `types.py`, `ports.py`, `features.py`, `limits.py`, import-linter contracts |
| D3 | Synthetic data | Seeded generator for normal load and five fault shapes with labels |
| D4 | Model and thresholds | `thresholds.py`, `ModelBundle`, `fit_bundle`, scoring, level function |
| D5 | Persistence and tracker | `PersistenceWindow`, `IncidentTracker` and its property tests |
| D6 | Detector | `Detector` (cold start, hard floor, gaps), `DetectorFlags` |
| D7 | Retraining | `select_training_samples`, `Retrainer`, `DetectorService` |
| D8 | Storage and wiring | Migration 2, `write_detection`, `FanOutExporter`, `DetectionStep`, `main.py` factory |
| D9 | Report | `report.py`, `make detector-report`, CSV and figures, live test |
| D10 | Close-out | Standards audit, unused-code review, design "as built" note, threshold approval gate, sign-off request |

## 19. As-built deviations from initial design (Prompts D1 to D9)

- **Name Map (D4, D6):** The codebase settled on explicit, unambiguous function names:
  - `score_to_level(score, lower, upper)` (replaces `level_for_score`)
  - `score_sample(bundle, sample)` (replaces `score(sample)`)
  - `score_samples(bundle, samples)` (replaces `score_many`)
- **Decision D13 — LLM running bypasses tracker (D6):** When `sample.llm_running` is True, `Detector.observe` scores the sample for the historical record, but returns `level = NORMAL`, `source = NONE`, empty `events = ()`, and leaves `IncidentTracker` completely untouched to prevent agent-induced metrics from triggering incidents.
- **Attributable Detection Definition (D6c, D9):** D6c diagnostic revealed that multiple faults hit READY at index 1495 due to a shared base series noise burst rather than the fault itself. To provide honest evaluation, Prompt D9 introduced paired `CONTROL` runs (identical seed without fault injection). An episode is counted as detected only if `ready_raw` occurs inside `[onset, end)` AND no `READY` occurred in the control run within the same window (`attributable = ready_raw and not control_ready_in_window`).
- **`Scorer` Protocol & Degraded Scoring (D6):** `Detector` accepts any implementation of `Scorer` protocol (`score_sample`, `score_to_level`, `thresholds`, `trained_at`), rather than coupling directly to `ModelBundle`. If scoring raises `ModelError`, the detector degrades gracefully to `mode = COLD_START`, `score = None`, evaluates levels strictly via fixed limits, and increments `scoring_failures`.
- **Shared `StepGuard` Extraction (D7):** Common try/except Exception lifecycle failure counting, threshold warning, and recovery logging extracted into `mendro.support.guard.StepGuard` and shared between `CollectorService` and `DetectorService`.
- **`FanOutExporter` & `DetectionStep` Composition (D8):** `CollectorService` takes a composite `FanOutExporter` running OTel telemetry and `DetectionStep`. `DetectionStep` observes samples through the detector, logs emitted events, and persists level and score to SQLite via `write_detection`.
- **Storage Migration 2 (D8):** Migration 2 adds nullable `detection_level INTEGER CHECK (detection_level IN (0, 1, 2))` to `metric_sample`. `LATEST_VERSION` derived dynamically from `len(MIGRATIONS)`.
- **Single CLI Entry Point (D9):** `python -m mendro.detector` serves as the sole CLI entry point (no subcommands), because the detector is an internal daemon component whose only CLI function is diagnostic evaluation and threshold acceptance.
- **Matplotlib Isolation Contract (D9):** Architectural import-linter contract forbidding `matplotlib` imports outside `mendro.detector.report_figures`.
- **Decision D18 — Retrain Starvation Fix & Retrain-Aware Replay (D10c):** Flag confirmed incidents only (`incident_confirmed`, True from `READY_FOR_PLANNING` until `CLEARED`), widen default exclusion margin to 1800.0s, monitor starvation in `DetectorStats.starved` with threshold alerting, and evaluate false alarm acceptance criteria under retrain-aware replay in `mendro.detector.report_replay`.
