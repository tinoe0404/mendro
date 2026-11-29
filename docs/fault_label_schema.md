# Fault Label Schema (Contract v1)

This document defines the JSON label file contract shared between the testbed (`testbed/faults/`) and the Mendro V2 comparison tool (`mendro`).

**Neither package imports the other.** Both sides validate against this specification and test against the shared contract example at `docs/examples/fault_label_example.json`.

---

## 1. File Location and Lifecycle

- **Directory**: `/var/lib/mendro-testbed/labels/` (outside `/sandbox`; never deleted by `make reset`).
- **Filename**: `<run_id>.json`.
- **Creation (`start`)**: Written atomically when a fault starts, with `end_ts: null`. Refuses if `<run_id>.json` already exists.
- **Completion (`complete`)**: Updated atomically once when the fault stops, setting `end_ts` to a POSIX timestamp strictly greater than `onset_ts`. Refuses if already completed or if not found.
- **Immutability / No Deletion**: Labels are **never deleted** and **never rewritten** except for the single `end_ts` completion transition.

---

## 2. Time Semantics

- All timestamps (`onset_ts`, `end_ts`) are **POSIX seconds** (finite floats) from the **guest clock**.
- The fault window is a **half-open interval**: `[onset_ts, end_ts)`.
- While a fault is still running, `end_ts` is `null`.

---

## 3. Fields

| Field | Type | Required | Constraints |
|---|---|---|---|
| `schema_version` | `int` | Yes | Must be `1`. |
| `run_id` | `str` | Yes | Matches `^[A-Za-z0-9_-]{1,64}$` (no dots, slashes, or spaces). |
| `fault_type` | `str` | Yes | One of the five allowed `FaultType` values (see §4). |
| `mode` | `str` | Yes | `"realistic"` or `"accelerated"`. |
| `onset_ts` | `float` | Yes | Finite POSIX seconds (`not nan`, `not inf`). |
| `end_ts` | `float \| null` | Yes | `null` while running; when set, finite POSIX seconds with `end_ts > onset_ts`. |
| `params` | `dict[str, int \| float]` | Yes | Numeric parameters used for the run; values must be finite `int` or `float` (`bool` rejected). |

Unknown fields are rejected (`extra="forbid"`).

---

## 4. Allowed `fault_type` Values

| Value | Description |
|---|---|
| `disk_temp_files` | Uncleaned CSV exports filling `/sandbox/app/tmp` |
| `disk_logs` | Verbose logging filling `/sandbox/app/logs` |
| `memory_leak` | Unbounded report cache growth |
| `service_down` | Database service stopped, app retry loop active |
| `config_error` | Faulty `settings.yaml` causing worker spin |

---

## 5. Allowed `mode` Values

- `realistic`: Realistic, slower fault progression.
- `accelerated`: Accelerated fault progression for signature verification and episode testing.

---

## 6. Contract Testing Approach

- `docs/examples/fault_label_example.json` contains one valid completed label matching this schema.
- The testbed suite (`testbed/tests/test_labels.py`) validates the example with `FaultLabel` and checks that its field names and `fault_type` values match this document.
- In V2, the `mendro` side will implement its own independent Pydantic model and validate the exact same `docs/examples/fault_label_example.json` file without importing `testbed`.
