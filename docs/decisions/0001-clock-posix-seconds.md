# Decision 0001: Use Float POSIX Seconds and Injectable Clock Interface

## Context
Multiple models in Mendro track time:
- `Sample.timestamp` (reading collection time)
- `Decision.decided_at` (verification decision timestamp)
- `Approval.expires_at` (expiry cutoff for fix execution)

In Python, timestamps can be represented as `datetime.datetime` objects or numeric POSIX seconds (`float`).

## Decision
All model timestamps are strictly typed as `float` representing POSIX seconds since epoch (`time.time()`). No union types (`float | datetime`) are used.

An injectable `Clock` interface (`now() -> float`) is provided in `backend/src/mendro/models/clock.py` with a default `SystemClock` and a deterministic `FakeClock` for tests and fakes.

## Consequences
- **Determinism**: Tests can advance time incrementally without dealing with timezone offsets or clock skew.
- **Serialization**: JSON serialization and hashing of timestamps in `FixPlan`, `Decision`, and `Approval` is straightforward and canonical.
- **Simplicity**: No external dependencies or time formatting ambiguity in core verification checks.

