# Mendro agent instructions

Read docs/ENGINEERING.md and docs/VM_FREE_TRACK.md at the start of every session, then PROGRESS.md.

## Rules
- Work on one phase at a time. Do not start a phase until the developer has signed off the previous one.
- Objectives are built in order. Objective N+1 does not start until Objective N is done, including its VM validation.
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

## Objective 1 Status (Decision 0019, Option A)
- V2 live run complete (`V2-run-complete`, not `V2-done`): Decision `0012` criteria were **not** met (`17.18 h` soak had `3` `READY`; detection failed for `disk_temp_files` `1/4`, `disk_logs` `1/2`, `memory_leak` `0/3`, `service_down` `0/4`; `config_error` `0/1` `FINDING`).
- Parked items carried forward: retrain contamination decision (`0008` D18), `memory_leak` and `config_error` features, V2 disk fault rates below `0017`, and the `17.18 h` soak.

## Schedule guard
Objective 3 (Verify) must start by 11 January 2027. If earlier objectives run late, cut polish there, never the verifier or the evaluation.
