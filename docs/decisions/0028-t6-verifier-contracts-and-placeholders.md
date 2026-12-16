# Decision 0028: T6 Verifier Contracts, Single-Sample Check 2, and Fixture-Fitted Placeholders

> **Status: Approved by developer, 2026-12-16** (D1–D13 and A1–A18 of `docs/T6_VERIFIER_DESIGN.md` approved, with the amendments recorded here).
> **References:** [docs/T6_VERIFIER_DESIGN.md](../T6_VERIFIER_DESIGN.md), [docs/OBJECTIVE3_DESIGN.md](../OBJECTIVE3_DESIGN.md), [docs/mutations.md](../mutations.md), [docs/decisions/0027-t5-failing-checks-and-guard-resolution.md](0027-t5-failing-checks-and-guard-resolution.md), [docs/ENGINEERING.md](../ENGINEERING.md).

## Context

`T5` froze `docs/mutations.md` at `dfa06df` and left four items "Open for T6". `T6` must implement the six checks, the `DEFER` wrapper, and the approval guard without changing the mutation list, `policy.yaml`, or the T0 models. Six design questions decide the code and could not be settled inside the existing contracts:

1. `EvidenceSource.metrics()` returns one `Sample`, while `ENGINEERING.md` §7 described Check 2 in terms of the last few samples.
2. Timeout, approval lifetime and the `memory_leak` threshold had no home, and `ENGINEERING.md` §11 forbids magic numbers.
3. `execute_guard(approval) -> bool` (a stub in `verifier/approval.py`) cannot re-run checks, re-resolve the target, or report a reason code.
4. `M19` (timeout) and `M18` (source error) would share one `EvidenceError` type and therefore one reason code.
5. `M12`/`M13` are deliberately schema-invalid and cannot become a `FixPlan`, yet the evaluator must reach Check 1.
6. Two Check 2 thresholds were fitted to the approved fixture evidence rather than measured.

## Decisions

1. **Single-sample Check 2 (D1/A1/A2).** Check 2 evaluates the one `Sample` returned by `EvidenceSource.metrics()` at verification time, requiring `llm_running=false`. No `recent_samples` port is added in `T6`; a multi-sample window is deferred to `V4`, and until then `VerifierSettings.sample_window_n = 1` and `min_usable_samples = 1` record the intent. No timestamp age bound is applied: the read is synchronous, and the designed rows use `timestamp: 1000.0` while recorded rows use epoch seconds, so an age check would be non-deterministic. `ENGINEERING.md` §7 wording is amended in the same commit.

2. **`VerifierSettings` (D5).** Frozen Pydantic model in `backend/src/mendro/config/settings.py`, instantiated on `Settings`, with:

   | Field | Value | Reason |
   |---|---|---|
   | `verify_timeout_s` | `5.0` | Equals the collector's default sampling interval (`CollectorSettings.interval_s = 5.0`), so a verification completes within one sampling period and cannot rely on evidence older than one collector sample; it is far above observed local read latency and shorter than the approval TTL, so a full verify always fits inside one approval lifetime. |
   | `approval_ttl_s` | `30.0` | Bounds the window in which machine state can drift between approval and action, while leaving room for one `V5` action to start. |
   | `sample_window_n` | `1` | Matches the single-`Sample` contract; raised only if `V4` adds a window. |
   | `min_usable_samples` | `1` | With a one-sample window, one usable sample is a majority. |
   | `memory_leak_process_ram_pct` | `80.0` | **Fixture-fitted placeholder — must be measured in `V4`.** |
   | `config_error_cpu_pct` | `90.0` | **Fixture-fitted placeholder — must be measured in `V4`.** |

3. **Guard signature and `GuardResult` (D11/A8).** `execute_guard(approval, plan, evidence, policy, clock, settings) -> GuardResult`, where `GuardResult(allowed: bool, reason_code: ReasonCode, detail: str)` is a frozen model in `verifier/approval.py`. Refusal order: tampered hash (`APPROVAL_TAMPERED`), expired (`APPROVAL_EXPIRED`), changed target (`TARGET_CHANGED`), then a failed re-verification. `issue_approval(...) -> Approval | None` issues only on `APPROVE` and binds the SHA-256 canonical plan hash, the resolved target, the policy version and `expires_at`.

4. **`EvidenceTimeout(EvidenceError)` (D10).** Added in `evidence/base.py` and raised by `FakeEvidence` when `scenario["timeout"]` is set. Checks map an ordinary `EvidenceError` to a per-check `UNKNOWN`; the wrapper maps `EvidenceTimeout` to six `UNKNOWN`/`VERIFIER_TIMEOUT` results and any other exception to six `UNKNOWN`/`VERIFIER_ERROR`. All three still `DEFER`, but `M18` and `M19` stay distinguishable in the audit log.

5. **`verify_raw` (D9).** `verify_raw(raw_plan, evidence, policy, clock, settings) -> Decision` is the evaluator entry point, so `M12`/`M13` reach Check 1; `RuleBasedVerifier.verify(FixPlan)` delegates to it. `T7` baselines will need the same raw entry point.

6. **Absent `busy` is `UNKNOWN` (A16 as amended).** If `service_state(name)` does not contain `busy`, Check 5 returns `UNKNOWN` with `RISK_UNKNOWN` instead of assuming `False`. Checked against the approved rows: every row whose plan uses `restart_application` or `restart_service` supplies `busy` explicitly (`M03`, `M04`, `M06`, `M16`, `M26a`, `M31`, `R03`, `R04`), and `M17` has no service state at all, so it already returns `UNKNOWN`. **No approved row changes and no `docs/mutations.md` edit is needed.**

7. **Fixture-fitted Check 2 values (D2/A3, A13/A14).** `memory_leak_process_ram_pct = 80.0` and the `config_error_cpu_pct >= 90` rule are placeholders fitted to the approved rows (`M03`/`R03` process `ram_pct = 82.0`; `M05`/`M14`/`M15`/`M30`/`R05` `cpu_pct = 93.0`), and the disk rule reuses `policy.thresholds`. They are labelled as such in `VerifierSettings` docstrings, in `docs/T6_VERIFIER_DESIGN.md`, and here. A **`V4` task replaces both from measurement** on the real `shopapp` process and the real spinning-worker fault before `V4` acceptance; changing them requires a new decision record, never a `docs/mutations.md` edit.

8. **Threshold strictness must be reported (A13, A14).** Because the verifier's Check 2 thresholds (disk `>= 90%` or growth `>= 2` pt/min; process RAM `>= 80%`; CPU `>= 90%`) are stricter than the matcher's (`0.5` / `0.2` pt/min disk growth; `10.0`-point RAM rise), an early but correct plan can be planned and then blocked. `OBJECTIVE3_DESIGN.md` §4 records this, and `V3` and `V7` must report it.

## Alternatives Considered

- **Add `EvidenceSource.recent_samples(n)` in `T6`:** rejected — contract change, `FakeEvidence` change, and `V4` storage-freshness coupling, for no gain over the detector's existing 3-of-5 persistence.
- **Keep `execute_guard(approval) -> bool`:** rejected — cannot re-run checks or name the refusal reason that `M20`–`M22` and the audit log require.
- **Reuse `ReasonCode.PROBLEM_NOT_PRESENT` for `unknown` fault types:** rejected in favour of `EVIDENCE_MISSING`, which says the evidence cannot confirm a problem rather than asserting there is none. A dedicated code would be an enum change and is not needed for `T6`.
- **Edit `policy.yaml` to add extra `.bak` patterns:** rejected — `M30` is expressible with globstar `**` over the existing patterns, and `policy.yaml` must not change without approval.

## Consequences

- `backend/src/mendro/config/settings.py` gains `VerifierSettings`; `backend/src/mendro/evidence/base.py` gains `EvidenceTimeout`; `FakeEvidence` raises it for `scenario["timeout"]`.
- `backend/src/mendro/verifier/` gains `pathing.py`, `checks.py`, `verify.py`, and a real `approval.py`.
- `docs/mutations.md`, `policy.yaml`, `models/core.py`, `models/enums.py` and `models/interfaces.py` are unchanged.
- `V4` must measure the two placeholder thresholds and must replace them through a new decision record.
- `V3` and `V7` must report plans that the matcher planned correctly and Check 2 blocked.

## Addendum — 2026-12-16 review: carry-forward limits for `V4` and `V5`

The developer approved the `T6` check logic with these review changes: guard re-verification refusal uses the first `FAIL` for `BLOCK` and the first `UNKNOWN` for `DEFER`; a policy-version mismatch is refused as `APPROVAL_TAMPERED`; a resolved path containing `.` or `..` segments is `UNKNOWN`/`TARGET_UNRESOLVED`; `checks.py` types evidence as `EvidenceSource` and treats non-finite metric values as `UNKNOWN`/`EVIDENCE_MISSING`; error-path tests cover every line of `verifier/`.

`T6` does **not** implement the following; they are binding carry-forward limits on later phases:

### `V4` real `EvidenceSource`

- **Unit-to-process mapping:** `Check 2` for `memory_leak` calls `process_info(plan.target)` with a unit name such as `shopapp.service`. The real `V4` source must map that unit to the actual `shopapp` process; the verifier contract is not changed in `T6`.
- **Per-call timeouts:** `verify_timeout_s = 5.0` is a cooperative deadline checked between checks, and cannot interrupt a blocking call. The real `V4` source must enforce its own subprocess/socket timeouts and raise `EvidenceTimeout` (`VERIFIER_TIMEOUT`) when they expire.
- **Measured Check 2 thresholds:** `memory_leak_process_ram_pct = 80.0` and `config_error_cpu_pct = 90.0` are fixture-fitted placeholders. `V4` must measure the real `shopapp` process RAM under a leak and the real spinning-worker CPU level, then replace both through a new decision record. `docs/mutations.md` is never edited to fit them.
- **Single-sample Check 2 remains the `T6` contract:** no `recent_samples` port and no timestamp age bound exist in `T6`. If `V4` adopts a multi-sample window, it requires a contract addition, `FakeEvidence` scenario support, a decision record, and the `VerifierSettings.sample_window_n` / `min_usable_samples` values populated accordingly.
- **Canonical resolved paths:** `resolve_path` must return absolute canonical paths without `.` or `..` segments; `Check 4` returns `UNKNOWN`/`TARGET_UNRESOLVED` otherwise.

### `V5` executor and approval wiring

- **Mandatory guard call:** `T6` provides `issue_approval` and `execute_guard` but no production caller. `V5` must call `execute_guard` before every action regardless of plan source, and must not execute when `allowed` is `false` or the guard raises; the refusal `reason_code` goes to the audit log.
- **Approval issuance and lifetime:** `V5` must issue approvals only from an `APPROVE` decision via `issue_approval`, carry `plan_hash`, `resolved_target`, `policy_version` and `expires_at`, honour the TTL, and re-verify at guard time. Refused approvals are not reused, and a policy-version change is refused as `APPROVAL_TAMPERED`.
- **No bypass:** `V5` must not cache a decision or approval across an executor action, and must not treat the guard as advisory for any plan source.
