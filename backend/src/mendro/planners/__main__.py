"""Manual trigger CLI for T3 rule-table planning against a FakeEvidence JSON scenario."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from mendro.config.loader import load_policy
from mendro.evidence.fake import FakeEvidence
from mendro.models.enums import FaultType
from mendro.planners.rule_table import RuleTablePlanner


def main(argv: list[str] | None = None) -> int:
    """Run RuleTablePlanner on a fault type and JSON scenario file."""
    parser = argparse.ArgumentParser(description="Run Mendro T3 rule-table planner")
    parser.add_argument("--fault", required=True, choices=[f.value for f in FaultType])
    parser.add_argument("--scenario", required=True, type=Path)
    parser.add_argument("--policy", type=Path, default=None)
    args = parser.parse_args(argv)

    scenario: dict[str, Any] = json.loads(args.scenario.read_text())
    policy = load_policy(args.policy)
    planner = RuleTablePlanner(policy=policy)
    plan = planner.plan(FaultType(args.fault), FakeEvidence(scenario))
    print(plan.model_dump_json(indent=2) if plan is not None else "null")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
