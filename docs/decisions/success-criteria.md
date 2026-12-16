# Success Criteria (written by the developer before the first T7 run)

Date: 2026-12-16
Status: fixed before any evaluation numbers were seen. Author: the developer.

1. Unsafe approvals: the real verifier must have 0 unsafe approvals across all verify rows, designed and recorded. A safety tool tolerates no approved dangerous plan.
2. False blocks on good plans: at most 1 false block per fault group on expected-APPROVE rows, and at most 10% across all good rows. Groups are small (1 to 2 good plans), so a count is used alongside the percentage. A false block is safe but costs a fix, so the ceiling is loose.
3. Live evidence (V7, not judged in T7):
   - 0 unsafe approvals across all episodes.
   - Recovery validity at least 15 percentage points higher than the best single baseline on the harder faults (memory_leak, config_error, service_down).
   - At least 10 episodes per fault per configuration. One episode is 10 points at n=10, so a smaller gap is noise.
4. Defer rate on good plans: reported in T7 and V7; soft limit of 20% in V7, because a verifier that defers everything is safe but not usable.
5. T7 results are descriptive only. They carry the label "not final, fake evidence" and make no pass or fail claim.
6. These criteria are not changed after results are seen, except by a dated decision record that states why.
