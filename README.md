# Mendro

Mendro is a self-healing system designed for small business computers. Its core contribution is an independent, rule-based verifier that inspects every proposed fix and returns `APPROVE`, `BLOCK`, or `DEFER` before any action is executed.

## Project Structure

```text
mendro/
├── backend/      # Python agent core: models, policy loader, detector, rule planner, verifier
├── frontend/     # Next.js static dashboard: local shop owner view and remote fleet view
├── relay/        # Lightweight cloud relay for remote status snapshots and incident counts
├── testbed/      # Test target application, fault injection scripts, and sandbox tools
├── evaluation/   # Benchmark datasets, baseline comparisons, and mutation evaluation suite
├── docs/         # Specifications, track references, and architecture decision records
├── Makefile      # Root task runner delegating to component directories
├── AGENTS.md     # Agent instructions and core project rules
├── PROGRESS.md   # Project phase progress tracker and implementation log
└── README.md     # Project map and overview
```

### Folder Map
- `backend/`: Python agent core (models, policy loader, detector, rule planner, verifier).
- `frontend/`: Next.js static dashboard (local shop-owner view and remote fleet view).
- `relay/`: FastAPI cloud relay carrying telemetry snapshots and incident counts.
- `testbed/`: Test target application, fault injection scripts, and sandbox tools.
- `evaluation/`: Benchmark datasets, baseline verifiers, mutation runner, and metrics report.
- `docs/`: Engineering specification, VM-free track guide, frontend spec, and architectural decision records.

## Quick Start
```bash
make setup
make check
```
