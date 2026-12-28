"""Read-only VM measurement CLI for V4 (Task C / D).

Samples process RAM% and TCP connection counts through `LinuxEvidenceSource`
(the exact same code path the verifier uses). Never runs testbed faults.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from statistics import median
from typing import Any

from mendro.config.loader import DEFAULT_POLICY_PATH, load_policy
from mendro.config.settings import VerifierSettings
from mendro.evidence.linux import LinuxEvidenceSource
from mendro.models.clock import SystemClock
from mendro.models.core import Policy, Sample


def _scope_roots(policy: Policy) -> list[str]:
    roots: list[str] = []
    for spec in policy.actions.values():
        for root in spec.scope_roots:
            if root.startswith("/") and root not in roots:
                roots.append(root)
    return roots


def _default_metrics() -> Sample:
    return Sample(
        timestamp=SystemClock().now(),
        cpu_pct=0.0,
        ram_pct=0.0,
        disk_pct=0.0,
        disk_growth_pct_per_min=0.0,
        net_kbps=0.0,
        during_incident=False,
        llm_running=False,
    )


def _total_ram_bytes() -> int:
    with Path("/proc/meminfo").open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                return kb * 1024
    raise RuntimeError("Cannot read MemTotal from /proc/meminfo")


def _summarize(values: list[float | int]) -> dict[str, float] | None:
    if not values:
        return None
    nums = [float(v) for v in values]
    return {
        "min": min(nums),
        "median": float(median(nums)),
        "max": max(nums),
    }


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m mendro.verifier.measure",
        description="Read-only V4 measurement CLI using LinuxEvidenceSource.",
    )
    parser.add_argument("--unit", default="shopapp.service", type=str)
    parser.add_argument("--samples", default=12, type=int)
    parser.add_argument("--interval-s", default=5.0, type=float)
    parser.add_argument("--disk-path", default="/sandbox", type=str)
    parser.add_argument("--policy", default=str(DEFAULT_POLICY_PATH), type=str)
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    verifier_settings: VerifierSettings | None = None,
    sleeper: Callable[[float], None] = time.sleep,
    total_ram_bytes: int | None = None,
) -> int:
    args = _parse_args(argv)
    if args.samples < 1:
        print("--samples must be >= 1", file=sys.stderr)
        return 2
    if args.interval_s < 0:
        print("--interval-s must be >= 0", file=sys.stderr)
        return 2

    effective = verifier_settings if verifier_settings is not None else VerifierSettings()
    policy = load_policy(Path(args.policy))
    ram_bytes = total_ram_bytes if total_ram_bytes is not None else _total_ram_bytes()
    evidence = LinuxEvidenceSource(
        metrics_provider=_default_metrics,
        total_ram_bytes=ram_bytes,
        scope_roots=_scope_roots(policy),
        space_margin_bytes=effective.space_margin_bytes,
        busy_connection_threshold=effective.busy_connection_threshold,
    )

    samples: list[dict[str, Any]] = []
    ram_vals: list[float | int] = []
    conn_vals: list[float | int] = []
    for idx in range(args.samples):
        if idx > 0 and args.interval_s > 0:
            sleeper(args.interval_s)
        proc = evidence.process_info(args.unit)
        svc = evidence.service_state(args.unit)
        entry: dict[str, Any] = {
            "index": idx + 1,
            "ram_pct": proc.get("ram_pct"),
            "active_state": svc.get("active_state"),
        }
        if isinstance(entry["ram_pct"], (int, float)):
            ram_vals.append(float(entry["ram_pct"]))
        if "connections" in svc:
            entry["connections"] = svc["connections"]
            conn_vals.append(int(svc["connections"]))
        if "busy" in svc:
            entry["busy"] = svc["busy"]
        samples.append(entry)

    payload = {
        "unit": args.unit,
        "disk_path": args.disk_path,
        "samples": samples,
        "summary": {
            "ram_pct": _summarize(ram_vals),
            "connections": _summarize(conn_vals),
        },
    }
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
