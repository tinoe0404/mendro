# Mendro Frontend (Track F / Dashboard)

Next.js static export dashboard with view-isolated static outputs:
- **Local view** (`out/local`): shop-owner single-machine dashboard (`/`, `/incidents`, `/incident`, `/alerts`, `/settings`, `/demo`, `/login`).
- **Remote view** (`out/remote`): remote fleet management dashboard (`/`, `/machine`, `/counts`).

Zero runtime dependencies on Node.js on SME machines. Zero external network requests (fonts self-hosted, no runtime external CDNs).

---

## Prerequisites

- Node.js `>=20`
- npm `>=10`

---

## Running Development Server

From repository root:
```bash
# Run local view (default)
make frontend-dev
```

Or from `frontend/`:
```bash
# Run local view
NEXT_PUBLIC_MENDRO_VIEW=local npm run dev

# Run remote view
NEXT_PUBLIC_MENDRO_VIEW=remote npm run dev
```
Open `http://localhost:3000` in your browser.

---

## Running Checks

Run static analysis, type checking, unit tests, and zero-external-request validation:
```bash
# From repository root
make frontend-check

# Or from frontend/
npm run lint && npx tsc --noEmit && npm run test && node scripts/check-static.mjs
```

---

## Building Static Exports

Build both local and remote static exports without view leakage:
```bash
# From repository root
make frontend-build

# Or from frontend/
npm run build
```
This produces:
- `frontend/out/local/`: complete static export for local deployment.
- `frontend/out/remote/`: complete static export for remote cloud relay deployment.

---

## Viewing Built Static Exports

View the static exports locally using any simple HTTP server:
```bash
# View local dashboard
python3 -m http.server -d frontend/out/local 3000

# View remote fleet dashboard
python3 -m http.server -d frontend/out/remote 3001
```
