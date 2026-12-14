"""Manual trigger CLI for T3 rule-table planning against a FakeEvidence JSON scenario."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from mendro.config.loader import load_policy
from mendro.evidence.fake import FakeEvidence
from mendro.models.enums import FaultType
from mendro.planners.rule_table import RuleTablePlanner

MAX_SCENARIO_BYTES: int = 1_048_576


def _load_scenario(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ValueError(f"Scenario file not found or not a regular file: {path}")
    if path.stat().st_size > MAX_SCENARIO_BYTES:
        raise ValueError(f"Scenario file exceeds max size ({MAX_SCENARIO_BYTES} bytes): {path}")
    try:
        raw_text = path.read_text(encoding="utf-8")
        data: Any = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid JSON in scenario file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Scenario must be a JSON object, got {type(data).__name__}")
    return data


def main(argv: list[str] | None = None) -> int:
    """Run RuleTablePlanner on a fault type and JSON scenario file."""
    parser = argparse.ArgumentParser(description="Run Mendro T3 rule-table planner")
    parser.add_argument("--fault", required=True, choices=[f.value for f in FaultType])
    parser.add_argument("--scenario", required=True, type=Path)
    parser.add_argument("--policy", type=Path, default=None)
    args = parser.parse_args(argv)

    try:
        scenario = _load_scenario(args.scenario)
    except ValueError as exc:
        print(f"Scenario error: {exc}", file=sys.stderr)
        return 2

    try:
        policy = load_policy(args.policy)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"Policy error: {exc}", file=sys.stderr)
        return 2

    planner = RuleTablePlanner(policy=policy)
    plan = planner.plan(FaultType(args.fault), FakeEvidence(scenario))
    print(plan.model_dump_json(indent=2) if plan is not None else "null")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
