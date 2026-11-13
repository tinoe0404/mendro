# Mendro

Mendro is a self-healing system designed for small business computers. Its core contribution is an independent, rule-based verifier that inspects every proposed fix and returns `APPROVE`, `BLOCK`, or `DEFER` before any action is executed.

## Development Tracks
- **Track A (Current)**: VM-free track running pure logic, deterministic checks, and fakes on macOS. No real system modifications or service manipulations.
- **Track B (Future)**: Evaluation in an isolated Ubuntu VM with snapshotting and injected faults.

## Safety & Boundaries
- All actions are strictly bounded to the repository workspace.
- No real system services or disk modifications occur in Track A.
- Destructive actions refuse execution unless a dedicated sandbox root is explicitly configured.

## Quick Start
```bash
make setup
make check
```

