from pathlib import Path
from typing import Any

import yaml

from mendro.models.core import ActionSpec, Policy
from mendro.models.enums import FaultType, Operation, Risk

DEFAULT_POLICY_PATH = Path(__file__).parent / "policy.yaml"


def load_policy(path: Path | str | None = None) -> Policy:
    policy_path = Path(path) if path is not None else DEFAULT_POLICY_PATH
    if not policy_path.exists():
        raise FileNotFoundError(f"Policy file not found: {policy_path}")

    raw_data: Any = yaml.safe_load(policy_path.read_text())
    if not isinstance(raw_data, dict):
        raise ValueError(f"Invalid policy format: expected mapping, got {type(raw_data).__name__}")

    raw_actions = raw_data.get("actions", {})
    if not isinstance(raw_actions, dict):
        action_type = type(raw_actions).__name__
        raise ValueError(f"Invalid 'actions' in policy: expected mapping, got {action_type}")

    actions: dict[Operation, ActionSpec] = {}
    for op_name, spec_dict in raw_actions.items():
        if not isinstance(spec_dict, dict):
            raise ValueError(f"Invalid action spec for {op_name}: expected mapping")

        try:
            op = Operation(op_name)
        except ValueError as exc:
            raise ValueError(f"Unknown operation in policy: {op_name}") from exc

        allowed_faults = [FaultType(f) for f in spec_dict.get("allowed_faults", [])]
        raw_base_risk = spec_dict.get("base_risk")
        if not isinstance(raw_base_risk, str):
            raise ValueError(f"Invalid or missing base_risk in action {op_name}")
        base_risk = Risk(raw_base_risk)

        action_spec = ActionSpec(
            operation=op,
            allowed_faults=allowed_faults,
            base_risk=base_risk,
            scope_roots=list(spec_dict.get("scope_roots", [])),
            recovery_step=str(spec_dict.get("recovery_step", "")),
            recovery_precondition=str(spec_dict.get("recovery_precondition", "")),
        )
        actions[op] = action_spec

    raw_thresholds = raw_data.get("thresholds", {})
    if not isinstance(raw_thresholds, dict):
        raise ValueError("Invalid 'thresholds' in policy: expected mapping")
    thresholds = {str(k): float(v) for k, v in raw_thresholds.items()}

    protected_targets = [str(t) for t in raw_data.get("protected_targets", [])]

    return Policy(
        version=int(raw_data.get("version", 1)),
        sandbox_root=raw_data.get("sandbox_root"),
        protected_targets=protected_targets,
        actions=actions,
        thresholds=thresholds,
    )
