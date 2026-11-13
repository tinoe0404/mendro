# Decision 0002: Location of Core Interfaces to Avoid Circular Imports

## Context
In Mendro's architecture, layers have strict directional dependencies:
- The `Verifier` interface needs `FixPlan` and `Decision` from models.
- The `Planner` interface needs `FixPlan`, `FaultType`, and `EvidenceSource`.
- The `EvidenceSource` interface produces `Sample` and is consumed by `Verifier` and `Planner`.
- The `import-linter` contracts require that `models` has no internal imports from other Mendro packages, and that `verifier` never imports `planners` or `matcher`.

If `EvidenceSource` lived solely in `evidence/`, `Planner` (or `models`) would need to import from `evidence/`. If `Planner` lived in `planners/` and `Verifier` lived in `verifier/`, any cross-referencing types would introduce circular dependencies or violate the dependency rule.

## Decision
All core abstract interface classes (`EvidenceSource`, `Planner`, `Verifier`) are defined in `backend/src/mendro/models/interfaces.py`.
- `EvidenceSource` is re-exported from `backend/src/mendro/evidence/__init__.py` for natural module ergonomics.
- `models/interfaces.py` imports only pure types from `mendro.models.core` and `mendro.models.enums`.

## Consequences
- **Independence**: `models/` remains completely self-contained with zero outward dependencies on `config`, `evidence`, `verifier`, or `planners`.
- **Zero Circular Imports**: Any layer can import `EvidenceSource`, `Planner`, or `Verifier` without creating cyclic dependencies.
- **Contract Compliance**: All `import-linter` boundary contracts pass cleanly.

