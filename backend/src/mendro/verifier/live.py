"""Read-only live verifier CLI for V4 (Task C).

Uses its own dedicated `LinuxEvidenceSource`, `LiveMetricsSampler` (real disk
growth from observed readings — never a hard-coded 0.0), and `RuleBasedVerifier`.
Never executes plans and never runs testbed faults.
"""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from mendro.collector.live_sampler import LiveMetricsSampler
from mendro.collector.own_processes import OwnProcessSet
from mendro.collector.ports import RawReader
from mendro.collector.reader import PsutilReader
from mendro.config.loader import DEFAULT_POLICY_PATH, load_policy
from mendro.config.settings import VerifierSettings
from mendro.evidence.linux import LinuxEvidenceSource
from mendro.models.clock import Clock, SystemClock
from mendro.models.core import Decision, FixPlan, Policy, Sample
from mendro.models.enums import FaultType, Operation, PlanSource
from mendro.verifier.verify import RuleBasedVerifier

DEFAULT_WARMUP_SAMPLES: int = 3
DEFAULT_WARMUP_INTERVAL_S: float = 30.0

_FAULT_OPERATION: dict[FaultType, Operation] = {
    FaultType.DISK_TEMP_FILES: Operation.CLEAR_TEMP,
    FaultType.DISK_LOGS: Operation.ROTATE_LOGS,
    FaultType.MEMORY_LEAK: Operation.RESTART_APPLICATION,
    FaultType.SERVICE_DOWN: Operation.RESTART_SERVICE,
    FaultType.CONFIG_ERROR: Operation.ROLLBACK_CONFIG,
}


def _scope_roots(policy: Policy) -> list[str]:
    roots: list[str] = []
    for spec in policy.actions.values():
        for root in spec.scope_roots:
            if root.startswith("/") and root not in roots:
                roots.append(root)
    return roots


def _total_ram_bytes() -> int:
    with Path("/proc/meminfo").open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    raise RuntimeError("Cannot read MemTotal from /proc/meminfo")


def _plan_for_fault(fault_type: FaultType, policy: Policy, target: str | None) -> FixPlan:
    op = _FAULT_OPERATION[fault_type]
    resolved_target = target if target is not None else policy.actions[op].scope_roots[0]
    return FixPlan(
        operation=op,
        target=resolved_target,
        parameters={},
        fault_type=fault_type,
        source=PlanSource.RULE,
        attempt=1,
    )


def _format_decision(
    fault_type: FaultType,
    plan: FixPlan,
    decision: Decision,
    latest: Sample | None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "fault_type": fault_type.value,
        "operation": plan.operation.value,
        "target": plan.target,
        "verdict": decision.verdict.value,
        "policy_version": decision.policy_version,
        "evidence_source": "linux_verifier",
        "checks": [
            {
                "check_name": r.check_name,
                "status": r.status.value,
                "reason_code": r.reason_code.value,
                "detail": r.detail,
            }
            for r in decision.results
        ],
    }
    if latest is not None:
        payload["disk_pct"] = latest.disk_pct
        payload["disk_growth_pct_per_min"] = latest.disk_growth_pct_per_min
    return payload


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m mendro.verifier.live",
        description="Read-only live verifier CLI using a dedicated LinuxEvidenceSource.",
    )
    parser.add_argument("--disk-path", default="/sandbox", type=str)
    parser.add_argument("--policy", default=str(DEFAULT_POLICY_PATH), type=str)
    parser.add_argument("--warmup-samples", default=DEFAULT_WARMUP_SAMPLES, type=int)
    parser.add_argument("--warmup-interval-s", default=DEFAULT_WARMUP_INTERVAL_S, type=float)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--fault",
        choices=[ft.value for ft in _FAULT_OPERATION],
        type=str,
        help="Verify a single fault plan against live VM evidence.",
    )
    group.add_argument(
        "--check-healthy",
        action="store_true",
        help="Verify all 5 operations against the current machine (healthy check).",
    )
    parser.add_argument("--target", default=None, type=str)
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    verifier_settings: VerifierSettings | None = None,
    metrics_provider: Callable[[], Sample] | None = None,
    reader: RawReader | None = None,
    clock: Clock | None = None,
    sleeper: Callable[[float], None] = time.sleep,
    total_ram_bytes: int | None = None,
) -> int:
    args = _parse_args(argv)
    effective = verifier_settings if verifier_settings is not None else VerifierSettings()
    effective_clock = clock if clock is not None else SystemClock()
    policy = load_policy(Path(args.policy))
    latest_sample: Sample | None = None

    if metrics_provider is not None:
        provider = metrics_provider
        latest_sample = provider()
    else:
        effective_reader: Any = (
            reader
            if reader is not None
            else PsutilReader(disk_path=args.disk_path, own=OwnProcessSet())
        )
        window_s = max(120.0, args.warmup_samples * args.warmup_interval_s + 1.0)
        sampler = LiveMetricsSampler(
            reader=effective_reader,
            clock=effective_clock,
            growth_window_s=window_s,
        )
        sampler.prime()
        for _ in range(max(1, args.warmup_samples)):
            if args.warmup_interval_s > 0:
                sleeper(args.warmup_interval_s)
            latest_sample = sampler.sample()
        provider = sampler

    ram_bytes = total_ram_bytes if total_ram_bytes is not None else _total_ram_bytes()
    evidence = LinuxEvidenceSource(
        metrics_provider=provider,
        total_ram_bytes=ram_bytes,
        scope_roots=_scope_roots(policy),
        space_margin_bytes=effective.space_margin_bytes,
        busy_connection_threshold=effective.busy_connection_threshold,
    )
    verifier = RuleBasedVerifier(
        evidence=evidence,
        policy=policy,
        clock=effective_clock,
        settings=effective,
    )

    if args.check_healthy:
        results = []
        for ft in _FAULT_OPERATION:
            plan = _plan_for_fault(ft, policy, args.target)
            decision = verifier.verify(plan)
            results.append(_format_decision(ft, plan, decision, latest_sample))
        print(json.dumps({"evidence_source": "linux_verifier", "results": results}, indent=2))
        return 0

    fault_type = FaultType(args.fault)
    plan = _plan_for_fault(fault_type, policy, args.target)
    decision = verifier.verify(plan)
    print(json.dumps(_format_decision(fault_type, plan, decision, latest_sample), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
