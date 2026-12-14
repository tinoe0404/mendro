# Decision 0020: Objective 3 Start Date (1 January 2027) and T5–T7 Build Order

> **Status: Confirmed by developer, 2026-12-14.**
> **Branch:** `main` (Decision `0019` already merged at `e2f4bc8` and tagged `V2-run-complete`).

## 1. Context
- Today is **14 December 2026**.
- Objective 1 closed as `V2-run-complete` under Decision `0019` (`docs/decisions/0019-v2-results-and-objective1-status.md`, Option A) — **not** `V2-done`.
- Parked Objective 1 items carried forward from `0019`:
  1. Retrain contamination (`0008` D18) vs feature/threshold limits
  2. `memory_leak` & `config_error` features
  3. V2 disk fault rates below V1 `0017` signatures
  4. `17.18 h` soak (plus `0cba952` rule change)
- The Objective 3 start date is **1 January 2027** (replacing `11 January 2027`), leaving **18 days** from today (`2026-12-14`), with Christmas week (`2026-12-21` to `2026-12-27`) inside.
- Objective 2 (`T3`, `T4`, `V3`) is not done.

## 2. Decision
- **YES**: `T5` to `T7` (Mac-side Objective 3 verifier phases) may start while the Objective 1 follow-ups remain parked, because the verifier imports only `models`, `evidence`, `config`, and `storage` (enforced by `import-linter`) and `T5` to `T7` run against `FakeEvidence` on the Mac.
- This lifts, **for `T5` to `T7` only**, the rule in `0004-build-order.md` that Objective N+1 does not start until Objective N is done including VM validation.

## 3. Order
`T3` -> `T4` -> `T5` -> `T6` -> `T7` -> `V3` -> `V4`.
`V3` moves after `T7`.

## 4. T5 Gate and Ordering
- `T5` may start when `T3` is done.
- Designed mutation rows are written first; rows with origin `recorded` are added after `T4`.
- The developer approves `docs/mutations.md` before any check is written (existing gate, unchanged).

## 5. What Does NOT Start
- `V4`, `V7`, and any change to the detector, thresholds, percentiles, persistence, features, testbed fault knobs, or `docs/decisions/0012-v2-criteria.md`.

## 6. Honesty Conditions
- `T7` results are labelled **"not final, fake evidence"**.
- Every report carries the Objective 1 findings as limitations of the whole pipeline.
- No claim is made that the system detects all five faults.

## 7. Decide-Before-V7 Item
- **Open decision**: How an episode triggers planning (the detector, a manual trigger, or a detector change).
- **Owner**: Developer.
- **Deadline**: Before the `V7` plan is written. Not decided here.

## 8. Deadline Definition
- **"Objective 3 started"** means the first commit of the `T5` plan in `PROGRESS.md` and the draft of `docs/mutations.md`, on or before **1 January 2027**.

## 9. Cut Order If Time Runs Short (Unchanged)
Optional cloud adapter, RAG breadth, relay and remote dashboard, WhatsApp, settings page and polish. **Never** cut the verifier, the evaluation, or the offline demo.

## 10. Schedule Table
Today is **2026-12-14** (**18 days** left before `2027-01-01`).

Real durations of earlier phases from git tags (`git for-each-ref refs/tags/`):
- `T0-done`: `2026-11-13` (start tag `missing`)
- `frontend-v1` (Track F): `2026-11-17` (`4` days after `T0-done`)
- `T1-done`: `2026-11-20` (`3` days after `frontend-v1`)
- `T2-done`: `2026-11-23` (`3` days after `T1-done`)
- `V1-done`: `2026-12-01` (`8` days after `T2-done`)
- `V2-done`: `missing` (`V2-run-complete` tagged `2026-12-14`, `13` days after `V1-done`)

| Phase | Scope | Estimated Duration | Basis (Real Tag Durations) |
|---|---|---|---|
| `T3` | Matcher & rule table (Mac) | `3` days *(estimate)* | `T1` (`3` d), `T2` (`3` d) |
| `T4` | LLM recorder (Mac) | `3–4` days *(estimate)* | `T1`/`T2` (`3` d), `Track F` (`4` d) |
| `T5` | Mutation list (Mac) | `1–3` days *(estimate)* | Docs/test gate, `<= T1`/`T2` (`3` d) |
| `T6` | Verifier (Mac) | `3` days *(estimate)* | `T1` (`3` d), `T2` (`3` d) |
| `T7` | Baselines on fake evidence (Mac) | `3` days *(estimate)* | `T1` (`3` d), `T2` (`3` d) |
| `V3` | Live planning (VM) | `8–13` days *(estimate)* | `V1` (`8` d), `V2-run-complete` (`13` d) |
| `V4` | Verifier on real evidence (VM) | `8–13` days *(estimate)* | `V1` (`8` d), `V2-run-complete` (`13` d) |

## 11. Consequences
- Moving `V3` after `T7` allows `T3` + `T4` + `T5` start (`7–10` days estimated) to fit within the **18 days** before `1 January 2027` (even with Christmas week inside).
- `docs/decisions/0004-build-order.md` is updated with one line at the end: `Order superseded for T5 to T7 by 0020.`
- Note: the submitted proposal and Chapter 1 still show `11/01/2027` and are not edited.
