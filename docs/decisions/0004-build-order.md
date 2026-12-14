# Decision 0004: Objective-Based Build Order

## Context
The original build plan listed eight T-phases (T0–T7) on the Mac and nine V-phases (V0–V8) in the VM, numbered sequentially but without explicit grouping. The dashboard (T6) was delivered early as Track F. The remaining phases needed reordering to reflect the actual dependency chain and to enforce per-objective validation before moving on.

## Decision
Phases are grouped into four objectives plus a closing block:

1. **Collect and detect** (T1 Collector, T2 Detector, V0–V2). Build the data pipeline first so everything downstream has real inputs.
2. **Plan** (T3 Matcher/rule table, T4 LLM recorder, V3). Planners need a working collector and detector.
3. **Verify** (T5 Mutation list, T6 Verifier, T7 Baselines, V4). The verifier is the core contribution and must not be rushed.
4. **Execute, explain, alert** (T8 Explain/notify, V5 Executor, V6 Owner-facing). These depend on verified plans.
5. **Closing** (V7 Evaluation, V8 Hardening). Needs everything above.

Objective N+1 does not start until Objective N is done, including its VM validation.

**Schedule guard:** Objective 3 must start by 11 January 2027. If earlier objectives run late, cut polish there, never the verifier or the evaluation.

T0 is done. The dashboard (old T6) was delivered early as Track F and is complete, tagged `frontend-v1`.

## Alternatives considered
- **Verifier first** (old order: T1 Mutation list, T2 Verifier, T3 Baselines, then detector and planners). This was the original plan. It works for building the verifier on fake evidence but means the collector and detector are built after the verifier, delaying end-to-end integration. The new order builds the data pipeline first so the verifier can be tested on real data sooner.
- **Flat sequential** (no grouping). Harder to enforce validation gates and to reason about dependencies.

## Consequences
- Each objective has a clear done-when that includes VM validation.
- The schedule guard protects the verifier and evaluation from being squeezed by upstream delays.
- Phase numbers (T1–T8, V0–V8) are renumbered from the old plan. All documents and references use the new numbering.

Order superseded for T5 to T7 by 0020.
