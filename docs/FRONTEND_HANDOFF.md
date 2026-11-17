# Frontend Handoff Specification

This document provides complete instructions and API contracts for the backend developer wiring real local agent daemons and remote cloud relays into the Mendro frontend dashboard.

---

## 1. Architecture & What Exists

The frontend is a unified Next.js 14 App Router application providing two statically exportable views:

1. **Local View (`out/local`)**: Installed directly on client machines (e.g., pharmacy tills, clinic workstations). Connects directly to the local Mendro daemon on `127.0.0.1`.
2. **Remote View (`out/remote`)**: Multi-tenant fleet management view connecting to the Mendro central cloud relay. Supports two role personas:
   - **Owner**: Manages machines belonging exclusively to their organisation (e.g. Ndlovu Pharmacy).
   - **Admin**: Service provider operator viewing customer fleet status and aggregate incident metrics for billing, with no access to machine internals or raw incident logs.

### Page Inventory

| Route | View | Persona / Role | Description |
| :--- | :---: | :---: | :--- |
| `/` | Local | Owner | System health gauges (CPU, RAM, Disk), status banner, live stepper, anomaly chart, recent events |
| `/incidents` | Local | Owner | Full searchable incident history with filter tabs (Fixed, Held, Undone, Cleared, In progress) |
| `/incident?id=...` | Local | Owner | Incident detail, verifier panel, step breakdown, audit trail, notification history |
| `/alerts` | Local | Owner | Notification outbox (email, SMS, audio) with offline queue simulation |
| `/settings` | Local | Owner | Threshold limits, notification recipients, audio chime toggles, policy inspection |
| `/demo` | Local | Owner / Dev | Interactive scenario injector (S1–S7) with presenter step-by-step walkthrough |
| `/login` | Both | All | Session sign-in gate (PIN for local, email/password for remote) |
| `/` | Remote | Owner | Fleet overview of owner's computers with status pills and quick actions |
| `/machine?id=...` | Remote | Owner | Remote machine status, last seen, silence detection, recent incident summaries |
| `/counts` | Remote | Owner | 12-week incident analytics by machine and problem type, CSV export |
| `/admin` | Remote | Admin | Customer organisation fleet overview and machine counts |
| `/admin/customer?id=...` | Remote | Admin | Customer detail: machine health and weekly incident count breakdown |
| `/admin/counts` | Remote | Admin | Fleet-wide aggregate incident metrics filtered by customer, CSV export |
| `/404.html` | Both | All | Calm, plain-language not-found page |
| `/error` | Both | All | Global error boundary with retry handler and safe home link |

### The 12 `DataSource` Methods

All data fetching is abstracted behind the `DataSource` interface in `src/data/source.ts`:

1. `getOverview(): Promise<OverviewData>`: Current machine health, telemetry sample, open incident ID, thresholds.
2. `getIncidents(): Promise<Incident[]>`: All incident records for history and filtering.
3. `getIncident(id: string): Promise<Incident | null>`: Detailed incident record including plans, decisions, audit logs.
4. `getSettings(): Promise<Settings>`: Operating thresholds, notification recipients, chime preferences.
5. `updateSettings(patch: Partial<Settings>): Promise<Settings>`: Persist threshold or recipient adjustments.
6. `getNotifications(): Promise<Notification[]>`: Alert outbox records and delivery status.
7. `injectScenario(id: ScenarioId): Promise<void>`: Demo fault injection trigger.
8. `stepScenario(): Promise<void>`: Step forward in manual demonstration flow.
9. `resetScenario(): Promise<void>`: Clear injected faults and restore baseline state.
10. `listMachines(): Promise<MachineStatus[]>`: Fleet inventory (scoped by role/customer).
11. `getMachine(id: string): Promise<{ machine: MachineStatus; recent: RemoteIncidentSummary[] } | null>`: Machine status and recent summaries.
12. `getIncidentCounts(customerId?: string): Promise<IncidentCount[]>`: 12-week aggregated counts.

### The `Auth` Interface

Defined in `src/auth/types.ts`:
```typescript
export interface Auth {
  signIn(credentials: SignInCredentials | string): Promise<
    | { ok: true; account: Account }
    | { ok: false; reason: 'wrong' | 'locked'; retryInSeconds?: number }
  >;
  signOut(): void;
  isSignedIn(): boolean;
  getAccount(): Account | null;
}
```

---

## 2. Environment Variables

| Variable | Values | Default | Purpose |
| :--- | :---: | :---: | :--- |
| `NEXT_PUBLIC_MENDRO_VIEW` | `local` \| `remote` | `local` | Selects local single-machine view vs remote fleet view |
| `NEXT_PUBLIC_DATA_SOURCE` | `mock` \| `live` | `mock` | Selects in-memory mock vs live HTTP client source |
| `NEXT_PUBLIC_REQUIRE_LOGIN` | `true` \| `false` | `false` | Enables authentication gate (sign-in required) |
| `NEXT_PUBLIC_MOCK_ROLE` | `owner` \| `admin` | `owner` | Default signed-in role during development when login is off |

> [!IMPORTANT]
> **Live builds (V6):** When `NEXT_PUBLIC_DATA_SOURCE=live`, the build script must default `NEXT_PUBLIC_REQUIRE_LOGIN` to `true` so the login gate is on by default in production. This is to be implemented in V6 (Owner-facing).

---

## 3. How to Build & Serve

```bash
# Install dependencies
npm --prefix frontend ci

# Run development servers
make frontend-dev               # Local view on http://localhost:3000
make frontend-dev-remote        # Remote view (Owner) on http://localhost:3001
make frontend-dev-remote-admin  # Remote view (Admin) on http://localhost:3001

# Run test suites and linting
make frontend-check             # Lint, TypeScript, Vitest (70 suites, 591 tests), Static analysis, Design audit

# Production static export
make frontend-build             # Builds out/local and out/remote, runs check-static and bundle-report
make frontend-smoke             # Runs smoke test verifying HTML shells, assets, titles, and headers
```

---

## 4. API Specification for Backend Implementers

### Table A: Local Agent HTTP API (Local View)

Target URL: `http://127.0.0.1:8765` (configurable via `NEXT_PUBLIC_LOCAL_AGENT_URL`).

| Method | Path | Request Body | Response Type (`src/lib/types.ts`) | Poll Interval | Notes / Error Codes |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/overview` | _None_ | `OverviewData` | 2s | Returns 200 with current telemetry and health. Status 500 on sensor failure. |
| `GET` | `/api/v1/incidents` | _None_ | `Incident[]` | 5s | Returns 200 with all incidents. Filtered client-side. |
| `GET` | `/api/v1/incidents/:id`| _None_ | `Incident` | 1s | Returns 200, or 404 `{"error": "not_found"}` if ID does not exist. |
| `GET` | `/api/v1/settings` | _None_ | `Settings` | 10s | Returns 200 with thresholds and audio configuration. |
| `PATCH`| `/api/v1/settings` | `Partial<Settings>` | `Settings` | On save | Validated against limits. Returns 400 `{"error": "validation_failed"}` on invalid threshold. |
| `GET` | `/api/v1/alerts` | _None_ | `Notification[]` | 3s | Returns 200 with notification queue status. |
| `POST` | `/api/v1/demo/inject` | `{"scenario": ScenarioId}` | `{"ok": true}` | Manual | Returns 403 `{"error": "demo_mode_disabled"}` if demo_mode is false. |
| `POST` | `/api/v1/demo/step` | _None_ | `{"ok": true}` | Manual | Advances synthetic scenario clock by one stage. |
| `POST` | `/api/v1/demo/reset` | _None_ | `{"ok": true}` | Manual | Restores machine state to clean baseline. |

### Table B: Central Relay HTTP API (Remote View)

Target URL: `https://relay.mendro.co.zw` (configurable via `NEXT_PUBLIC_RELAY_URL`).  
Header required on all requests: `Authorization: Bearer <session_token>`.

| Method | Path | Request Body | Response Type (`src/lib/types.ts`) | Poll Interval | Scoping & RBAC Rules |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/auth/login` | `{email, password}` | `{ok: true, account: Account, token: string}` | On submit | Returns 401 `{ok: false, reason: "wrong"}` or 429 `{ok: false, reason: "locked", retryInSeconds: 60}`. |
| `GET` | `/api/v1/machines` | _None_ | `MachineStatus[]` | 5s | **Owner**: Returns only machines where `customer_id == account.customer_id`.<br>**Admin**: Returns all fleet machines. |
| `GET` | `/api/v1/machines/:id`| _None_ | `{machine: MachineStatus, recent: RemoteIncidentSummary[]}` | 5s | **Owner**: Returns 404 if machine belongs to another customer.<br>**Admin**: Returns machine with `recent: []` (admins never receive incident summaries). |
| `GET` | `/api/v1/counts` | Query: `?customer_id=...` (optional) | `IncidentCount[]` | 30s | **Owner**: Scoped strictly to owner's `customer_id`.<br>**Admin**: Returns all customer rows or filtered by query param. |

---

## 5. Mirrored Type Contracts & Verification

The TypeScript types in `frontend/src/lib/types.ts` mirror the Python models in `backend/src/mendro/models/`:

- `Operation` (`enums.py` ↔ `types.ts`)
- `FaultType` (`enums.py` ↔ `types.ts`)
- `Verdict` (`enums.py` ↔ `types.ts`)
- `CheckStatus` (`enums.py` ↔ `types.ts` — Note: frontend includes `NOT_RUN` for UI checks)
- `Risk` (`enums.py` ↔ `types.ts`)
- `PlanSource` (`enums.py` ↔ `types.ts`)
- `ReasonCode` (`enums.py` ↔ `types.ts`)
- `FixPlan` (`core.py` ↔ `types.ts`)
- `CheckResult` (`core.py` ↔ `types.ts`)
- `Decision` (`core.py` ↔ `types.ts`)
- `Policy` (`core.py` ↔ `policy.yaml` ↔ `settings.ts`)

**Contract Tests**:
- `frontend/tests/contract.test.ts`: Reads `backend/src/mendro/models/enums.py` directly and asserts that every TypeScript enum item exactly matches Python definitions.
- `frontend/tests/policy-contract.test.ts`: Reads `backend/src/mendro/config/policy.yaml` directly and asserts that all 5 action specs, protected targets, and thresholds match the frontend defaults.

---

## 6. Backend Developer Notes Collected Across Tasks 3–14

1. **Client-Side Incident Filtering (`/incidents`)**: The frontend fetches the incident list and handles search and outcome grouping client-side. The backend should return the complete incident list rather than requiring pagination parameters, enabling immediate tab counts without round trips.
2. **Notification `incident_id` Field**: The frontend currently correlates alerts to incidents by matching timestamps and message contents. In a future backend iteration, add `incident_id: string | null` directly to the `Notification` payload.
3. **Relay-Enforced Scoping**: Role enforcement in `RoleGuard.tsx` is for UI navigation only. The relay **must** strictly enforce data scoping in SQL queries:
   - An owner querying another customer's `machine_id` must receive HTTP 404.
   - An admin querying `/machines/:id` must receive `recent: []`.
4. **Lock-Out Resilience**: The authentication rate-limiter triggers 60-second lockouts after 5 consecutive failures. The relay must track failed attempts by IP/account and return `429 Too Many Requests` with a `Retry-After` header.
5. **Threshold Limits**: Valid threshold limits:
   - CPU: 50% – 99%
   - RAM: 50% – 99%
   - Disk: 50% – 99%
   The backend should reject values outside these ranges with HTTP 400.

---

## 7. Known Gaps & Next Steps for Backend Integration

1. **`LiveAuth` Implementation (`src/auth/LiveAuth.ts`)**:
   - Currently a stub.
   - Replace with HTTP POST to `/api/v1/auth/login`.
   - Store bearer token securely (HttpOnly cookie recommended for web, or secure storage for desktop app).
2. **Live Data Sources (`src/data/LocalAgentSource.ts` and `src/data/RelaySource.ts`)**:
   - Implement `DataSource` using standard `fetch` with SWR mutation triggers.
   - Set `NEXT_PUBLIC_DATA_SOURCE=live` in production.
3. **Push & SMS Gateway**:
   - Real alert delivery requires wiring the local daemon to Twilio/Africa's Talking for SMS and SMTP for email.
4. **WebSocket / SSE Telemetry**:
   - Optional future optimization: replace 2s polling on `/api/v1/overview` with Server-Sent Events (SSE). The SWR hooks support fallback to SSE subscriptions seamlessly.
