# Mendro Frontend (Track F / Dashboard)

Production-ready, statically exportable Next.js 14 dashboard for the Mendro autonomous self-healing Linux agent.

Key characteristics:
- **Zero runtime Node.js dependency**: Produces static HTML/JS/CSS assets ready to be served by any static web server (Nginx, Caddy, Python `http.server`, or embedded Go/Rust binaries).
- **Strictly isolated builds**:
  - **Local View (`out/local`)**: Single-machine shop-owner interface with telemetry, incident verifier inspection, alerts, audio feedback, settings, and interactive demonstration mode.
  - **Remote View (`out/remote`)**: Multi-tenant fleet management for computer owners and provider administrators (billing metrics, fleet health, customer breakdown).
- **Zero external network requests**: All fonts (Inter Variable) and assets are bundled locally. Strict architectural checks ensure zero external tracking, fonts, or CDNs.
- **Calm, accessible UI**: Built to the `docs/FRONTEND_DESIGN.md` specification. Complies with WCAG 2.1 AA standards (zero serious or critical axe-core violations).

---

## 1. Quick Start

### Installation
From the repository root:
```bash
make frontend-install
```
Or inside `frontend/`:
```bash
npm ci
```

### Running Development Servers
```bash
# 1. Local View (Shop Owner on localhost:3000)
make frontend-dev

# 2. Remote View - Owner Persona (Ndlovu Pharmacy on localhost:3001)
make frontend-dev-remote

# 3. Remote View - Provider Admin Persona (Fleet Operator on localhost:3001)
make frontend-dev-remote-admin
```

### Running Tests & Quality Gates
```bash
# Run all frontend verification gates:
# Lint + TypeScript noEmit + Vitest (70 suites, 591 tests) + check-static + check-design
make frontend-check
```

### Building Production Static Exports
```bash
# Build both out/local and out/remote, run static analysis and bundle report:
make frontend-build

# Run end-to-end smoke tests verifying HTTP 200, HTML shells, h1 count, and asset existence:
make frontend-smoke

# Generate or update bundle size report:
node scripts/bundle-report.mjs
```

### Serving Static Exports Locally
```bash
# Serve local build:
npx serve out/local -p 3000

# Serve remote build:
npx serve out/remote -p 3001
```

---

## 2. Environment Variables

| Variable | Values | Default | Purpose |
| :--- | :---: | :---: | :--- |
| `NEXT_PUBLIC_MENDRO_VIEW` | `local` \| `remote` | `local` | Determines build mode and active navigation shell |
| `NEXT_PUBLIC_DATA_SOURCE` | `mock` \| `live` | `mock` | Toggles in-memory simulated clock/driver vs live agent backend |
| `NEXT_PUBLIC_REQUIRE_LOGIN` | `true` \| `false` | `false` | Enables authentication gate (sign-in required before viewing routes) |
| `NEXT_PUBLIC_MOCK_ROLE` | `owner` \| `admin` | `owner` | Role persona assigned in development when login is bypassed |

---

## 3. Project Structure

```
frontend/
├── public/                 # Static assets (favicon.svg, chimes)
├── scripts/
│   ├── build.mjs           # View-isolated build runner with stashing logic
│   ├── check-static.mjs    # Static asset, import boundary, and view leakage checker
│   ├── check-design.mjs    # Design token, color literal, and typography linter
│   ├── smoke.mjs           # Zero-dependency HTTP static server and HTML smoke tester
│   └── bundle-report.mjs   # Next.js build stats parser generating BUNDLE.md
├── src/
│   ├── app/                # Next.js App Router routes & layouts
│   │   ├── (local routes: incidents, incident, alerts, settings, demo)
│   │   ├── (remote routes: machine, counts, admin)
│   │   ├── layout.tsx      # Root layout (lang="en", theme tokens, favicon)
│   │   ├── not-found.tsx   # Calm 404 page
│   │   └── error.tsx       # Calm error boundary
│   ├── auth/               # Auth interfaces, MockAuth, and LiveAuth stub
│   ├── components/         # Shared UI primitives, shell, and domain modules
│   │   ├── alerts/         # Notification cards and offline banner
│   │   ├── incident/       # Verifier panel, timeline, outcome card, plan card
│   │   ├── overview/       # Health gauges, status banner, anomaly chart
│   │   ├── remote/         # Machine cards, customer tables, RoleGuard
│   │   ├── shell/          # AppShell, Navigation, Header, ClientProviders
│   │   └── ui/             # Design token components (Button, Card, Switch, Tabs, etc.)
│   ├── data/               # DataSource interface, MockSource, Provider
│   ├── hooks/              # SWR data fetching and scenario hooks
│   ├── lib/                # Pure domain logic (formatting, filtering, names, audio)
│   └── styles/             # tokens.css design tokens
├── tests/                  # 70 Vitest suites with 591 unit, contract, and a11y tests
└── BUNDLE.md               # First Load JS breakdown per route
```

---

## 4. Demonstration Scenarios (S1 – S7)

The local view includes an interactive demo engine accessible at `/demo` (when `demo_mode: true`):

- **S1 (Disk Cleanup — Happy Path)**: Disk fills with old log and temp files (>90%). Verifier inspects safety rules, approves plan, deletes safe targets, and recovers health to 100%.
- **S2 (Postgres Connection Limit — Safe Retry)**: First restart plan is stopped by the verifier because a client till is actively connected. Mendro waits and executes second plan (graceful connection drain), resolving cleanly.
- **S3 (Permission Recovery — Direct Action)**: World-writable config file detected. Mendro applies chmod 0640 with immediate safety approval.
- **S4 (Package Lock — Safety Stop)**: Broken lock file in production. Verifier detects potential package breakage and halts execution: *"Fix held. Nothing was run."*
- **S5 (Service Crash Loop — Rollback)**: Worker service crashes. Mendro restarts it, detects persistent crash loop, and rolls back configuration to previous working state (*"Fix undone"*).
- **S6 (Nginx Port Conflict — Cleared)**: Stale daemon holding port 80. External admin frees port before planner runs; Mendro marks incident *Cleared*.
- **S7 (Network Cut — Offline Queueing)**: Network severed during incident. Local daemon queues SMS and email alerts locally, displays countdown timer, and flushes queue upon reconnection.

---

## 5. Additional Documentation

- **[Backend Handoff Guide](file:///Users/tinochan06/mendro/docs/FRONTEND_HANDOFF.md)**: Detailed API tables (Local Agent & Remote Relay), mirrored Python type contracts, scoping rules, and live source wiring instructions.
- **[Manual QA Protocol](file:///Users/tinochan06/mendro/docs/frontend-qa.md)**: Step-by-step browser testing checklist across light/dark themes, 320px viewport, 200% zoom, screen readers, and 14 screenshot specifications.
- **[Frontend Design System](file:///Users/tinochan06/mendro/docs/FRONTEND_DESIGN.md)**: Palette tokens, typography, component styling, and UX principles.
- **[Bundle Size Report](file:///Users/tinochan06/mendro/frontend/BUNDLE.md)**: Production bundle breakdown and route weights.
