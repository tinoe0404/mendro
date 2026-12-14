# Mendro agent instructions

Read docs/ENGINEERING.md and docs/VM_FREE_TRACK.md at the start of every session, then PROGRESS.md.

## Rules
- Work on one phase at a time. Do not start a phase until the developer has signed off the previous one.
- Objectives are built in order. Objective N+1 does not start until Objective N is closed, including its VM validation, unless a recorded decision explicitly overrides the order (see 0019 for Objective 1 closure and 0020 for T5–T7 before V3).
- Write a short plan in PROGRESS.md before coding each phase. Wait for approval of the plan at T1, T5 and T6. Wait for approval of the thresholds (T2), the mutation list (T5) and the success criteria (before V7).
- Tests first for the verifier. Write the failing test, then the code.
- Do not change contracts, policy.yaml, docs/mutations.md or success criteria without written approval.
- Work only inside this repository. No sudo, no system installs, no mounting, no real services.
- Any code that deletes or moves files must refuse unless a sandbox root is configured. Test only in temporary folders.
- Never run testbed targets (`make sandbox`, `make reset`, `make fault-*`, `make signature-check`) on the Mac. They refuse unless `/sandbox` is a mount point. VM steps are run by the developer, and VM numbers are pasted in and labelled as such.
- The verifier must never import planners, matcher or explain. make arch must pass.
- No network calls from the agent core. Secrets only in .env, never committed.
- Never invent results. Evaluation numbers come from runs that can be repeated.
- If a spec is unclear or a test cannot pass, stop and ask. Do not weaken the test.
- Keep it simple. Build only what the current phase needs.
- Commit after each working change. At the end of a session, update PROGRESS.md with what passed, what failed and what is next.
- Track F (the dashboard, old T6) is finished and tagged `frontend-v1`. Do not reopen it.
- Work on short-lived branches named `phase-X-topic`. Merge to main only when the phase's done-when criterion passes. Tag each finished phase.

## Objective Status
- **Objective 1**: CLOSED under Decision 0019, tag `V2-run-complete`; `0012` criteria not met; findings parked (retrain exclusion `0008` D18, `memory_leak` and `config_error` features, disk fault rates).
- **Objective 2**: in progress (per Decision `0020`, `V3` moves after `T7`: `T3 -> T4 -> T5 -> T6 -> T7 -> V3 -> V4`).

## Schedule guard
Objective 3 (Verify) must start by 1 January 2027. If earlier objectives run late, cut polish there, never the verifier or the evaluation.
