# Frontend Bundle Report

This document records the production bundle sizes and First Load JavaScript for both the **Local** and **Remote** builds of the Mendro frontend dashboard.

Generated automatically by `scripts/bundle-report.mjs` following `make frontend-build`.

---

## 1. Executive Summary

- **Local Build Shared JS**: 87.7 kB
- **Remote Build Shared JS**: 87.7 kB
- **Heaviest Route**: `/` (local) at **233 kB** First Load JS.
- **Budget Compliance**: All routes are well within reasonable static dashboard constraints (< 300 kB First Load JS).

---

## 2. Top Three Heaviest Routes

The three heaviest routes by First Load JavaScript are:

1. **`/`** (local view) — **233 kB** first load JS (route chunk: 113 kB)
2. **`/`** (remote view) — **233 kB** first load JS (route chunk: 15.3 kB)
3. **`/admin/customer`** (remote view) — **226 kB** first load JS (route chunk: 4.18 kB)

> **Note on size drivers**: The overview route (`/`) and admin routes include data visualization components (Recharts / SVG charting primitives) and interactive timeline elements.

---

## 3. Route Bundle Breakdown

### Local Build (`out/local`)

| Route | Route Size | First Load JS | Notes |
| :--- | :---: | :---: | :--- |
| `/` | 113 kB | 233 kB | System overview & gauges |
| `/_not-found` | 139 B | 87.8 kB | Calm 404 page |
| `/alerts` | 4.75 kB | 124 kB | Notification outbox |
| `/demo` | 5.19 kB | 121 kB | Scenario injector & stage stepper |
| `/incident` | 13.4 kB | 130 kB | Detail, verifier panel & audit log |
| `/incidents` | 5.47 kB | 125 kB | Filterable history & pagination |
| `/login` | 6.51 kB | 106 kB | Authentication form |
| `/settings` | 6.4 kB | 114 kB | Policy limits & audio settings |

### Remote Build (`out/remote`)

| Route | Route Size | First Load JS | Notes |
| :--- | :---: | :---: | :--- |
| `/` | 15.3 kB | 233 kB | Fleet machines overview |
| `/_not-found` | 139 B | 87.8 kB | Calm 404 page |
| `/admin` | 2.89 kB | 123 kB | Customer fleet overview |
| `/admin/counts` | 3.64 kB | 225 kB | Aggregate incident counts |
| `/admin/customer` | 4.18 kB | 226 kB | Customer detail & machines |
| `/counts` | 5.2 kB | 223 kB | Owner incident counts & trends |
| `/login` | 5.32 kB | 105 kB | Authentication form |
| `/machine` | 5.56 kB | 122 kB | Machine detail & status |

---

## 4. Shared Chunk Analysis

Next.js extracts common dependencies into shared bundles loaded across all routes:
- **Core React & Framework runtime**: ~53 kB
- **Common UI & Icons (Lucide, Tokens)**: ~32 kB
- **Shared App Shell**: ~2 kB
- **Total Shared Baseline**: ~87.7 kB

Because all pages share this baseline, subsequent client transitions do not re-download these shared libraries.
