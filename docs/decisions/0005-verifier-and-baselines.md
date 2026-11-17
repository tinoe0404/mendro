# Decision 0005: Verifier Behaviour, Evidence Rules and Baselines

## Context
Several design decisions about the verifier, evidence handling, planner order and baselines were refined during the docs-reorder task. This record captures them together.

## Decisions

### 1. Record all checks
All six verifier checks always run and every result is recorded in the Decision, even after a FAIL. The decision rule does not change (any FAIL → BLOCK, no FAIL but any UNKNOWN → DEFER, all PASS → APPROVE), but the results list always has six entries. This lets the dashboard show every check, the evaluation count every failure type, and the audit log capture the full picture.

The mutation list table (`docs/mutations.md`) uses a "Failing checks" column (not "Deciding check") listing every check expected to fail for that row. Good plans (M01–M05) have an empty column.

### 2. Evidence rules
- **Check 2 and `llm_running`:** Check 2 ("Problem is real") uses only samples where `llm_running` is `false`. This prevents false confirmation when the language model's own resource use raises the readings.
- **Memory leak uses app memory:** For `memory_leak` faults, check 2 reads the application's own memory from `EvidenceSource.process_info(name)`, not the system-wide RAM.
- **Pending contract:** `EvidenceSource.process_info(name: str) -> dict[str, Any]` to be added in T6.

### 3. Planner order and resource gate
The planner tries sources in this order:
1. Rule table (deterministic, always tried first).
2. Local model (only if the resource gate passes: RAM and disk above minimum thresholds).
3. Cloud adapter (only if explicitly enabled, online, and the local model failed or was skipped). Input is redacted.
4. No plan (incident logged without a plan).

**Pending contract:** `ReasonCode.RESOURCES_INSUFFICIENT` to be added in T4.

### 4. PolicyOnly baseline
`PolicyOnly` runs only checks 1, 3 and 4 (well-formed, action fits the fault, target allowed) and approves if all three pass, ignoring live evidence entirely. It represents what a static policy file can catch without reading the machine.

### 5. Four baselines
The evaluation uses four baselines: `NoVerifier`, `SchemaOnly`, `AllowlistOnly` and `PolicyOnly`. All implement the `Verifier` interface.

### 6. Honest-limits wording
The first evaluation on fake evidence (T7) measures what the policy can catch on static scenarios. The final evaluation (V7) measures it on live evidence gathered from real faults, which is the number that matters. Both are reported.

## Which phase applies each
| Decision | Phase |
|---|---|
| Record all checks | T6 (Verifier implementation) |
| `llm_running` filter in check 2 | T6 |
| `EvidenceSource.process_info` | T6 (contract addition) |
| Resource gate | T4 (LLM recorder) |
| `ReasonCode.RESOURCES_INSUFFICIENT` | T4 (contract addition) |
| `PolicyOnly` baseline | T7 (Baselines) |
| Honest-limits wording | T7 and V7 reports |

## Consequences
- The verifier is slightly more expensive per call (runs all six checks even after a failure) but provides complete diagnostic data.
- The resource gate prevents the local model from destabilising the machine it is trying to fix.
- `PolicyOnly` gives a meaningful comparison point: it shows what static rules alone can achieve, making the case for live evidence.
