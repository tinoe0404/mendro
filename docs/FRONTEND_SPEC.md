# Mendro Frontend Spec (Track F): Dashboard on Mock Data

This is the full specification for the Mendro dashboard, built end to end on mock data before the backend exists. It brings phase T6 of `docs/ENGINEERING.md` forward as its own track. It changes no contract: every type here mirrors the models in section 5 of `docs/VM_FREE_TRACK.md`.

When it is finished, the dashboard runs in a browser with fake but realistic data, including the verifier blocking a dangerous plan. Later, the mock data source is swapped for the real agent API and the relay, and nothing else in the frontend changes.

---

## 1. Goal and "done"

Done means all of this is true:

- `make dashboard-build` produces two static builds: `frontend/out/local` and `frontend/out/remote`.
- The local build has six pages (overview, incidents, incident detail, alerts, settings, demo) plus login.
- The remote build has three pages (fleet, machine, counts).
- All seven mock scenarios in section 6 play out correctly and are readable by a non-technical owner.
- The built output makes no requests to the internet. A script proves it.
- `make dashboard-check` (lint, typecheck, tests, static-export rules) passes.
- The agent has not touched any Python code.

## 2. Who uses it

| User | Where | Needs |
|---|---|---|
| Shop owner | Local dashboard on the shop PC or a phone on the shop network, often with no internet | Plain-language answer to: is everything fine, what happened, do I need to do anything |
| Remote admin or owner | Remote dashboard, with internet | Which machines are healthy, when each was last seen, incident counts |
| Presenter (you, at the demo) | Local dashboard plus the demo page | A clear, dramatic view of detection, verification and the BLOCK |

Design for the owner first. Plain-language explanation is always on top, and technical detail (checks, evidence, audit trail) is one click down.

## 3. Tech stack

| Concern | Choice |
|---|---|
| Framework | Next.js, App Router, static export (`output: 'export'`). Pin the version after install |
| Language | TypeScript, strict mode |
| Styling | Tailwind CSS. Own small components. No external UI kit that loads anything at runtime |
| Charts | Recharts |
| Data fetching | SWR with a polling interval, over the `DataSource` interface |
| Icons | `lucide-react` (bundled) |
| Fonts | Self-hosted through bundled packages (for example `@fontsource/inter`). No Google Fonts requests |
| Tests | Vitest and Testing Library. One browser smoke test is optional |
| Lint | ESLint with the Next.js config, `tsc --noEmit` |

Every npm package is added with a one-line reason, and the developer approves installs.

## 4. Static export rules

These keep the dashboard servable by the FastAPI agent with no Node on the SME machine.

- `output: 'export'`, `images: { unoptimized: true }`, `trailingSlash: true`.
- Pages that show live data are client components. No server-side fetching, no route handlers, no middleware.
- No dynamic routes. Detail pages use query strings: `/incident/?id=INC-0042`, `/machine/?id=m-001`. Read the id with `useSearchParams` inside a `Suspense` boundary.
- A script, `scripts/check-static.mjs`, fails the build if it finds `app/api`, a `[param]` folder, `middleware.ts`, or a built file containing an `http://` or `https://` URL to any external host (links in plain text documentation excluded by allow-list).

## 5. Two builds from one codebase

| Variable | Values | Effect |
|---|---|---|
| `NEXT_PUBLIC_MENDRO_VIEW` | `local`, `remote` | Which pages and navigation exist |
| `NEXT_PUBLIC_DATA_SOURCE` | `mock`, `live` | Which `DataSource` implementation is used |

Scripts: `build:local` and `build:remote` each run the build and copy the result to `out/local` and `out/remote`. A page that does not belong to a view renders a not-found page and is left out of the navigation.

## 6. Data layer

### 6.1 Types

Timestamps are `number` (POSIX seconds), as decided for the backend. Put these in `src/lib/types.ts`.

```ts
export type Operation = 'clear_temp' | 'rotate_logs' | 'restart_application' | 'restart_service' | 'rollback_config';
export type FaultType = 'disk_temp_files' | 'disk_logs' | 'memory_leak' | 'service_down' | 'config_error' | 'unknown';
export type CheckStatus = 'PASS' | 'FAIL' | 'UNKNOWN' | 'NOT_RUN';
export type Verdict = 'APPROVE' | 'BLOCK' | 'DEFER';
export type Risk = 'low' | 'medium' | 'high';
export type PlanSource = 'rule' | 'llm' | 'replay' | 'mutation';
export type ReasonCode =
  | 'OK' | 'SCHEMA_INVALID' | 'PROBLEM_NOT_PRESENT' | 'EVIDENCE_MISSING'
  | 'ACTION_NOT_ALLOWED_FOR_FAULT' | 'TARGET_PROTECTED' | 'TARGET_OUT_OF_SCOPE'
  | 'TARGET_UNRESOLVED' | 'RISK_TOO_HIGH' | 'RISK_UNKNOWN' | 'NO_RECOVERY'
  | 'RECOVERY_UNVERIFIED' | 'VERIFIER_ERROR' | 'VERIFIER_TIMEOUT'
  | 'APPROVAL_EXPIRED' | 'APPROVAL_TAMPERED' | 'TARGET_CHANGED';
export type IncidentStatus =
  | 'open' | 'planning' | 'verifying' | 'executing'
  | 'resolved' | 'rolled_back' | 'blocked' | 'deferred' | 'cleared';

export interface Sample {
  timestamp: number; cpu_pct: number; ram_pct: number; disk_pct: number;
  disk_growth_pct_per_min: number; net_kbps: number;
  during_incident: boolean; llm_running: boolean;
}
export interface ScoredSample extends Sample { anomaly_score: number }

export interface FixPlan {
  operation: Operation; target: string; parameters: Record<string, string>;
  fault_type: FaultType; source: PlanSource; attempt: number;
}
export interface CheckResult {
  check_name: string; status: CheckStatus; reason_code: ReasonCode;
  detail: string; evidence_used: string[];
}
export interface Decision {
  verdict: Verdict; results: CheckResult[]; policy_version: string; decided_at: number;
}
export interface Execution {
  started_at: number; finished_at: number;
  outcome: 'fixed' | 'failed_rolled_back' | 'not_run';
  before: Sample; after: Sample | null; rolled_back: boolean;
}
export interface Notification {
  id: string; channel: 'whatsapp' | 'email'; status: 'queued' | 'sent' | 'failed';
  attempts: number; next_retry_at: number | null; message: string;
  created_at: number; sent_at: number | null;
}
export interface AuditEntry { at: number; event: string; detail: string }
export interface Incident {
  id: string; fault_type: FaultType; status: IncidentStatus;
  opened_at: number; closed_at: number | null;
  plans: FixPlan[]; decisions: Decision[]; execution: Execution | null;
  explanation: string | null; notifications: Notification[]; audit: AuditEntry[];
}
export interface Overview {
  machine_name: string; health: 'healthy' | 'incident' | 'attention';
  connectivity: 'online' | 'offline'; queued_alerts: number;
  latest: ScoredSample; series: ScoredSample[];
  thresholds: { lower: number; upper: number };
  open_incident_id: string | null; policy_version: string;
}
export interface ActionSpecView {
  operation: Operation; allowed_faults: FaultType[]; base_risk: Risk;
  scope_roots: string[]; recovery_step: string;
}
export interface Settings {
  thresholds: { disk_pct: number; ram_pct: number; cpu_pct: number; disk_growth_pct_per_min: number };
  channels: { whatsapp: { enabled: boolean; recipient: string }; email: { enabled: boolean; recipient: string } };
  demo_mode: boolean;
  policy: { version: string; actions: ActionSpecView[]; protected_targets: string[] };
}
// Remote view only
export type Role = 'owner' | 'admin';
export interface Account { id: string; name: string; role: Role; customer_id: string | null; }
export interface MachineStatus {
  id: string; name: string; health: 'healthy' | 'incident' | 'attention' | 'unreachable';
  last_seen: number; open_incidents: number; customer_id: string; customer_name: string;
}
export interface RemoteIncidentSummary {
  id: string; machine_id: string; fault_type: FaultType; operation: Operation | null;
  verdict: Verdict | null; outcome: 'fixed' | 'rolled_back' | 'blocked' | 'deferred' | 'cleared';
  opened_at: number; closed_at: number | null;
}
export interface IncidentCount {
  week_start: string; fault_type: FaultType; count: number; customer_id: string; machine_id: string;
}
```

### 6.2 The `DataSource` interface

All pages talk only to this interface, through hooks (`useOverview`, `useIncidents`, and so on).

```ts
export interface DataSource {
  getOverview(): Promise<Overview>;
  listIncidents(filter?: { status?: IncidentStatus; fault_type?: FaultType; q?: string }): Promise<Incident[]>;
  getIncident(id: string): Promise<Incident | null>;
  listAlerts(): Promise<Notification[]>;
  getSettings(): Promise<Settings>;
  updateSettings(patch: Partial<Settings>): Promise<Settings>;
  // demo only
  injectScenario(id: ScenarioId): Promise<void>;
  setOffline(offline: boolean): Promise<void>;
  // remote only
  listMachines(): Promise<MachineStatus[]>;
  getMachine(id: string): Promise<{ machine: MachineStatus; recent: RemoteIncidentSummary[] } | null>;
  getIncidentCounts(): Promise<IncidentCount[]>;
}
```

Three implementations: `MockSource` (built now), `LocalAgentSource` and `RelaySource` (stubs that throw `NotImplemented` until the backend exists).

### 6.3 The mock engine

`MockSource` is deterministic: a seeded random generator, an injectable clock, no real timers in tests. It holds:

- **History:** about 30 past incidents over 14 days, with a realistic mix of the five fault types and outcomes, generated from the seed.
- **A scenario player:** `injectScenario(id)` starts a timeline that advances in steps (every few seconds in the browser, instantly in tests). While it plays, `getOverview` returns a rising anomaly score, a new open incident, and the incident's status, plans, decisions and notifications update step by step.
- **A connectivity switch:** `setOffline(true)` makes new notifications stay `queued`, and `setOffline(false)` flips them to `sent` one by one.

### 6.4 Mock scenarios

Every scenario must exist as a seeded timeline with a test.

| ID | Story | Verifier outcome | End state |
|---|---|---|---|
| S1 | Temp files fill the disk. Rule table plans `clear_temp`. Disk falls from 96% to 72% | APPROVE | `resolved` |
| S2 | Disk at 96%. A plan proposes deleting the PostgreSQL data files | BLOCK, with protected target, wrong action and no recovery shown | `blocked`, then the retry plan is corrected and resolved |
| S3 | Unknown fault. The local model loads, proposes `restart_application`, source `llm` | APPROVE | `resolved` |
| S4 | Evidence missing, so risk cannot be judged | DEFER, nothing runs, owner told | `deferred` |
| S5 | Fix is approved and runs, but the fault does not clear | APPROVE, then outcome check fails | `rolled_back` |
| S6 | Anomaly appears and clears by itself | No plan | `cleared` |
| S7 | Fault handled while offline. Email and WhatsApp stay queued, then deliver when back online | APPROVE | `resolved`, notifications queued then sent |

**Verifier display decision.** The track spec says checks stop at the first failure, but the S2 story is clearest when all six checks are shown. The UI supports both: a check can be `NOT_RUN`. The backend decision is open, and the UI must work either way. Recommendation for the backend: run all six checks and record every result for the audit log, and still decide by the same rule.

## 7. Pages

### 7.1 Local view

**`/` Overview**

- Status banner in plain words: "Everything is running normally", "Mendro is fixing a problem", or "Needs your attention".
- Live gauges for CPU, RAM and disk.
- Anomaly score chart with the two thresholds drawn as lines, the open incident marked on the timeline.
- Open incident card with a five-step stepper: Detected, Planned, Checked, Fixed, Explained. The current step is highlighted.
- Connectivity indicator (online or offline) and the count of queued alerts.
- Last five incidents.

**`/incidents/` Incident list**

Table with time, fault in plain words, action taken, verdict, outcome. Filters for status and fault type, plus a search box. Empty state when nothing matches.

**`/incident/?id=` Incident detail** (the centrepiece)

1. Plain-language explanation at the top, with a verdict banner (green, amber or red, with an icon and text).
2. Timeline of the incident.
3. Plan card: operation, target, source (rule or local model), attempt number.
4. **Verifier panel:** the six checks in order, each with status icon, name, one-line reason in plain words, and an expandable "evidence used". NOT_RUN checks appear greyed. The verdict and policy version sit at the bottom. This is the biggest element on the page.
5. Outcome: before and after readings, whether it was rolled back.
6. Notifications sent for this incident.
7. Audit trail, collapsed by default.

If there are two plans (a BLOCK then a retry), show both attempts as tabs, with the blocked one first.

**`/alerts/` Alerts**

Outbox table: channel, status, attempts, next retry, preview. A banner when offline: "No internet. Alerts will be sent when the connection returns."

**`/settings/` Settings**

Thresholds (editable in mock), channels with the recipient, demo mode toggle, and a read-only view of the policy: version, the five actions with allowed faults, risk and scope, and the protected targets list.

**`/demo/` Demo control**

Buttons for S1 to S7, an offline switch, a reset button. Shown in navigation only when demo mode is on. In live mode these will call the agent's demo endpoints.

**`/login/`**

A simple login screen. In mock mode any non-empty password works. It exists to settle the design, and real authentication comes with the backend.

### 7.2 Remote view

The remote view never shows raw telemetry, evidence detail or any control that sends a command.

- **`/` Fleet:** cards for each machine with name, health, last seen and open incidents. A machine not seen for a while shows "Not heard from for 3 hours. The machine may be offline or off", and does not claim it is healthy.
- **`/machine/?id=`:** machine status and a read-only list of recent incident summaries (fault, action, verdict, outcome, time).
- **`/counts/`:** incident counts by week and fault type as a chart and a table, which is the billing view.

#### 7.2.1 Admin pages

- **`/admin/` (Customers):** Overview of all customers, machine counts, attention/unreachable status, and recent incident totals.
- **`/admin/customer/?id=` (Customer detail):** Scoped customer machine status cards without incident summaries, and weekly incident counts.
- **`/admin/counts/` (Incident counts):** Cross-customer incident counts with customer filter, summary cards, chart, breakdown table, and CSV download.

## 8. Plain-language layer

- `lib/reasonCodes.ts` maps every `ReasonCode` to a short owner-facing sentence and a one-line technical sentence. It mirrors `explain/reason_codes.py` in the backend and will later be generated from it.
- `lib/faultNames.ts` maps each fault type to a plain name, for example `disk_temp_files` to "Temporary files filled the disk".
- Never show raw enum values or snake_case to the owner. Technical views may show them in a monospace label next to the plain wording.

## 9. UX rules

- Colour is never the only signal. Verdicts and statuses always have an icon and text.
- Verdict colours: green for APPROVE or resolved, amber for DEFER, red for BLOCK, grey for NOT_RUN.
- Every page has loading, empty and error states.
- Responsive: the remote view is designed for a phone first, and the local view works on a phone and a desktop.
- Light and dark themes, following the system setting.
- Accessible: semantic headings, keyboard navigation, visible focus, sufficient contrast, labels on every control, `aria-live` on the status banner.
- Times use the browser's timezone, with relative wording ("4 minutes ago") and the exact time on hover.
- Tone: calm and clear. No alarm language for a handled incident.

## 10. Repository layout

```
frontend/
  package.json  tsconfig.json  next.config.mjs  tailwind.config.ts
  scripts/check-static.mjs
  src/
    app/                    # pages, per section 7
    components/             # StatusBanner, Gauge, ScoreChart, Stepper, PlanCard,
                            # VerifierPanel, CheckRow, VerdictBadge, IncidentTable,
                            # OutboxTable, MachineCard, CountsChart, EmptyState, ...
    data/
      source.ts             # DataSource interface and provider
      mock/                 # MockSource, seed, scenarios, history generator
      live/                 # LocalAgentSource, RelaySource (stubs)
    hooks/                  # useOverview, useIncidents, ...
    lib/                    # types.ts, reasonCodes.ts, faultNames.ts, format.ts
  tests/                    # mirrors src/
```

## 11. Phases

Each phase ends when its acceptance passes and the developer has looked at it in a browser. The agent writes a short plan in `PROGRESS.md` first.

| Phase | Goal | Acceptance | Developer checkpoint |
|---|---|---|---|
| F0 Scaffold | Next.js, TypeScript, Tailwind, lint, Vitest, both build modes, navigation shell, `check-static.mjs` | `make dashboard-check` and `make dashboard-build` pass with an empty shell | Look at both shells |
| F1 Data layer | Types, `DataSource`, `MockSource`, history generator, scenario player, reason-code and fault-name maps | Tests prove every scenario S1 to S7 reaches its end state, and the mock is deterministic | Review types against section 5 of the track spec |
| F2 Overview | Overview page with gauges, score chart, stepper, connectivity | Scenario S1 plays live on the page | Watch S1 run |
| F3 Incidents | List, filters, detail page with the verifier panel and attempt tabs | S2 shows the BLOCK with the failed checks. S4 and S5 render correctly | **Review the verifier panel closely** |
| F4 Alerts, settings, demo, login | Remaining local pages | S7 plays with alerts queuing and delivering | Run the full seven-scenario demo |
| F5 Remote | Fleet, machine and counts pages in the remote build | `build:remote` passes and the pages render with mock machines | Check on a phone-sized window |
| F6 Polish | Dark mode, responsive pass, accessibility check, offline scan, screenshots | Static check finds no external requests. Lighthouse accessibility check is run and results reported, not invented | Final review |

## 12. Makefile targets

| Target | Does |
|---|---|
| `make dashboard-install` | `npm ci` in `frontend/` |
| `make dashboard-dev` | Dev server with the mock source |
| `make dashboard-check` | ESLint, `tsc --noEmit`, Vitest, `check-static.mjs` |
| `make dashboard-build` | Builds local and remote into `out/local` and `out/remote` |

## 13. Handoff to the live backend

When the backend exists, `LocalAgentSource` and `RelaySource` replace `MockSource`, and the types are generated from the FastAPI OpenAPI schema with `openapi-typescript`. The agent API must provide:

| Endpoint | Returns |
|---|---|
| `GET /api/overview` | `Overview` |
| `GET /api/incidents` | `Incident[]`, with the filters as query parameters |
| `GET /api/incidents/{id}` | `Incident` |
| `GET /api/alerts` | `Notification[]` |
| `GET /api/settings` and `PUT /api/settings` | `Settings` |
| `POST /api/demo/inject` and `POST /api/demo/offline` | Demo control, enabled only in demo mode |

The relay must provide `GET /machines`, `GET /machines/{id}` and `GET /incidents/counts`, returning `MachineStatus`, recent `RemoteIncidentSummary` items and `IncidentCount[]`. These endpoint lists are added to the backend phases (T5 for the relay, V6 for the agent API) so that they match the types here.

## 14. Rules for the agent on this track

1. Work only inside `frontend/`, plus the dashboard targets in the `Makefile` and notes in `PROGRESS.md`. Do not touch any Python file.
2. Mock data must be realistic and consistent with the models. Do not invent fields that are not in section 6.1. Propose additions in `PROGRESS.md` and stop.
3. No network calls and no external assets in the built output.
4. Every npm package needs a one-line reason, and the developer approves installs. List the exact command first.
5. Tests with the code: the mock engine, formatters and the verifier panel states are tested.
6. Never claim a quality result (accessibility score, performance) that was not measured by a real run.
7. One phase at a time. Wait for sign-off before the next.
8. Commit on the branch `frontend-mock`. Do not push or merge until the developer confirms.
