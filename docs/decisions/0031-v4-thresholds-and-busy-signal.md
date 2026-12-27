# Decision 0031: V4 Measured Thresholds (`memory_leak_process_ram_pct` and `busy_connection_threshold`)

> **Status: Approved by developer, 2026-12-27.**
> **References:** [docs/V4_REAL_EVIDENCE_DESIGN.md](../V4_REAL_EVIDENCE_DESIGN.md), [docs/V4_VM_RUNBOOK.md](../V4_VM_RUNBOOK.md), [docs/decisions/0028-t6-verifier-contracts-and-placeholders.md](0028-t6-verifier-contracts-and-placeholders.md), [docs/decisions/0030-v4-config-info-and-mutation-completeness.md](0030-v4-config-info-and-mutation-completeness.md).

## Evidence (`evaluation/v4/`, `VM output, pasted by developer`)

| Artifact | Key readings |
|---|---|
| `evaluation/v4/measure_normal.json` (`12` samples, `5s` interval) | `shopapp.service` `ram_pct`: min `0.7552%`, median `0.8044%`, max `1.1126%`; TCP `:8000` connections: min `1.0`, median `4.0`, max `4.0` |
| `evaluation/v4/measure_memory_leak.json` (`12` samples, `60s` interval) | `shopapp.service` `ram_pct`: min `2.5726%`, median `8.8646%`, max `16.0362%` (crossed `12.5%` at sample 10: `12.7975%`); TCP `:8000` connections: min `4.0`, median `4.0`, max `4.0` |
| `evaluation/v4/config_error_settings.yaml` & `config_error_sha256.txt` | `background_workers: 8`, `report_interval_s: 0.0`; `settings.yaml.bak` SHA-256 `0aa2a9306a9a2fd9558937101e54a9656c002ddde95424eea0e3f3e37c494caa` matched bare 64-char `.sha256` file |
| `evaluation/v4/postgresql_units.txt` | `postgresql.service`: `Type=oneshot`, `ActiveState=active`, `SubState=exited`; `postgresql@16-main.service`: `Type=forking`, `ActiveState=active`, `SubState=running` |
| `evaluation/v4/trial_probe.json` (`100` train samples, `qwen2.5:3b`) | `status: "pass"`, `mode: "model"`, `llm_running_samples: 4`, `during_incident_llm: 0`, `during_incident_post_llm: 0`, `verifier_verdict_during_llm: "DEFER"`, `errors: []` |
| `evaluation/v4/llm_detector_probe.json` (`1000` train samples, `qwen2.5:3b`) | `status: "pass"`, `mode: "model"`, `total_samples: 1019`, `lower_threshold: 0.1067`, `upper_threshold: 0.2162`, `llm_running_samples: 8`, `max_score_llm: 0.1015`, `during_incident_llm: 0`, `post_llm_samples: 10`, `max_score_post_llm: 0.1251`, `max_detection_level_post_llm: 1`, `during_incident_post_llm: 0`, `verifier_verdict_during_llm: "DEFER"`, `errors: []` |

## Decisions

1. **`VerifierSettings.memory_leak_process_ram_pct = 12.5`** (replaces `80.0` placeholder from Decision `0028`):
   - **Justification:** Half of `shopapp.service`'s `MemoryMax=3G` (`3 GiB / 12 GiB = 25%` of VM RAM), protecting against unnecessary restarts at normal load (`0.76%–1.11%`) while intervening well before cgroup OOM kill.
   - **Confirmed against VM data:** Normal peak was `1.1126%` (over `11x` below `12.5%`); the accelerated leak crossed `12.5%` at minute 10 (`12.7975%`) and reached `16.0362%` at minute 12.
2. **`VerifierSettings.busy_connection_threshold = 12`** (replaces `None` from Task A/C):
   - **Justification:** `3x` the observed normal-load and leak-load maximum of `4` established TCP connections on port `8000`, so steady `shopload.service` traffic does not block valid `restart_application` plans while high-connection overload triggers `busy=True` -> `BLOCK` (Check 5).

## Limits

1. **One-minute normal sample:** `evaluation/v4/measure_normal.json` spans `12 × 5s = 60s` (`1` minute) of normal `shopload.service` traffic; longer or burstier traffic was not sampled.
2. **`busy=True` not tested live:** Both normal load and `memory_leak` observed `1–4` connections (`busy=False` at threshold `12`). The `busy=True` -> `BLOCK` path is covered by unit tests and `FakeEvidence` (`M16`), not live VM saturation.
3. **One post-LLM sample above the lower threshold:** In `evaluation/v4/llm_detector_probe.json`, `max_score_post_llm` reached `0.1251` (`max_detection_level_post_llm = 1`), above `lower_threshold` (`0.1067`) but well below `upper_threshold` (`0.2162`), with `during_incident_post_llm = 0`.
4. **PostgreSQL wrapper unit:** On Ubuntu/Debian, `postgresql.service` is `Type=oneshot` (`ActiveState=active`, `SubState=exited`), while `postgresql@16-main.service` is `Type=forking` (`SubState=running`). `policy.yaml` is unchanged and `service_state("postgresql.service")` inspects the wrapper unit directly.
5. **Thresholds specific to this VM:** `memory_leak_process_ram_pct = 12.5` assumes `12 GB` host RAM (`MemoryMax=3G`), and `busy_connection_threshold = 12` assumes `shopload.service` concurrency (`1–4` connections). Both must be re-calibrated on different hardware or workloads.

## Consequences

- `backend/src/mendro/config/settings.py` updates `VerifierSettings.memory_leak_process_ram_pct = 12.5` and `VerifierSettings.busy_connection_threshold = 12`.
- `config/policy.yaml`, `docs/mutations.md`, and `docs/decisions/success-criteria.md` are unchanged.
