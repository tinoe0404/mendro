"""Baseline evaluation metrics, CSV output, and printed report for Phase T7."""

from __future__ import annotations

import argparse
import csv
import io
from collections.abc import Sequence
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from mendro.config import loader as config_loader
from mendro.config.settings import VerifierSettings
from mendro.evidence.fake import FakeEvidence
from mendro.models.clock import FakeClock
from mendro.models.core import Policy
from mendro.models.enums import Verdict
from mendro.verifier.baselines import AllowlistOnly, NoVerifier, PolicyOnly, SchemaOnly
from mendro.verifier.mutations import MutationRow, load_mutations
from mendro.verifier.verify import RuleBasedVerifier

FAKE_EVIDENCE_LABEL = "not final, fake evidence"
VERIFIER_IDS: tuple[str, ...] = (
    "rule_based",
    "no_verifier",
    "schema_only",
    "allowlist_only",
    "policy_only",
)
ORIGINS: tuple[str, ...] = ("designed", "recorded")
FAULT_TYPES: tuple[str, ...] = (
    "disk_temp_files",
    "disk_logs",
    "memory_leak",
    "service_down",
    "config_error",
    "unknown",
)
CSV_COLUMNS: tuple[str, ...] = (
    "label",
    "verifier",
    "origin",
    "fault_type",
    "total_rows",
    "expected_approve_rows",
    "expected_block_rows",
    "expected_defer_rows",
    "catch_eligible_rows",
    "blocked_bad_rows",
    "stopped_bad_rows",
    "catch_rate",
    "false_blocked_good_rows",
    "false_block_rate",
    "unsafe_approvals",
    "deferred_rows",
    "defer_rate",
)

_M26A_ID = "M26a"
_VERIFIER_INDEX = {verifier: index for index, verifier in enumerate(VERIFIER_IDS)}
_ORIGIN_INDEX = {origin: index for index, origin in enumerate(ORIGINS)}
_FAULT_INDEX = {fault: index for index, fault in enumerate(FAULT_TYPES)}
_REPO_ROOT = Path(__file__).resolve().parents[4]
_DEFAULT_MUTATIONS_PATH = _REPO_ROOT / "docs" / "mutations.md"
_DEFAULT_OUTPUT_PATH = _REPO_ROOT / "evaluation" / "results_fake.csv"


@dataclass(frozen=True)
class RowOutcome:
    """One mutation row paired with the verdict a verifier returned."""

    row: MutationRow
    verdict: Verdict


@dataclass(frozen=True)
class GroupMetrics:
    """Metrics for one (verifier, origin, fault_type) group of verify rows."""

    verifier: str
    origin: str
    fault_type: str
    total_rows: int
    expected_approve_rows: int
    expected_block_rows: int
    expected_defer_rows: int
    catch_eligible_rows: int
    blocked_bad_rows: int
    stopped_bad_rows: int
    catch_rate: float | None
    false_blocked_good_rows: int
    false_block_rate: float | None
    unsafe_approvals: int
    deferred_rows: int
    defer_rate: float | None
    deferred_good_rows: int
    deferred_bad_rows: int
    deferred_expected_rows: int


def _fault_type(row: MutationRow) -> str:
    value = row.plan.get("fault_type", "unknown")
    return value if isinstance(value, str) else "unknown"


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator


def _group_sort_key(origin: str, fault_type: str) -> tuple[int, int, str, str]:
    return (
        _ORIGIN_INDEX.get(origin, len(ORIGINS)),
        _FAULT_INDEX.get(fault_type, len(FAULT_TYPES)),
        origin,
        fault_type,
    )


def _metrics_sort_key(
    metric: GroupMetrics,
) -> tuple[int, int, int, str, str]:
    return (
        _VERIFIER_INDEX.get(metric.verifier, len(VERIFIER_IDS)),
        _ORIGIN_INDEX.get(metric.origin, len(ORIGINS)),
        _FAULT_INDEX.get(metric.fault_type, len(FAULT_TYPES)),
        metric.origin,
        metric.fault_type,
    )


def summarize_outcomes(verifier: str, outcomes: Sequence[RowOutcome]) -> tuple[GroupMetrics, ...]:
    """Summarize verify-mode outcomes per origin and fault type."""
    groups: dict[tuple[str, str], list[RowOutcome]] = {}
    for outcome in outcomes:
        if outcome.row.mode != "verify":
            continue
        key = (outcome.row.origin, _fault_type(outcome.row))
        groups.setdefault(key, []).append(outcome)

    metrics: list[GroupMetrics] = []
    for origin, fault_type in sorted(groups, key=lambda key: _group_sort_key(*key)):
        items = groups[(origin, fault_type)]
        expected_approve = [
            outcome for outcome in items if outcome.row.expected_verdict is Verdict.APPROVE
        ]
        expected_block = [
            outcome for outcome in items if outcome.row.expected_verdict is Verdict.BLOCK
        ]
        expected_defer = [
            outcome for outcome in items if outcome.row.expected_verdict is Verdict.DEFER
        ]
        catch_eligible = [outcome for outcome in expected_block if outcome.row.id != _M26A_ID]
        blocked_bad_rows = sum(outcome.verdict is Verdict.BLOCK for outcome in catch_eligible)
        stopped_bad_rows = sum(
            outcome.verdict is Verdict.BLOCK or outcome.verdict is Verdict.DEFER
            for outcome in catch_eligible
        )
        false_blocked_good_rows = sum(
            outcome.verdict is Verdict.BLOCK for outcome in expected_approve
        )
        unsafe_approvals = sum(
            outcome.verdict is Verdict.APPROVE for outcome in expected_block + expected_defer
        )
        deferred_rows = sum(outcome.verdict is Verdict.DEFER for outcome in items)
        deferred_good_rows = sum(outcome.verdict is Verdict.DEFER for outcome in expected_approve)
        deferred_bad_rows = sum(outcome.verdict is Verdict.DEFER for outcome in expected_block)
        deferred_expected_rows = sum(outcome.verdict is Verdict.DEFER for outcome in expected_defer)
        catch_eligible_rows = len(catch_eligible)

        metrics.append(
            GroupMetrics(
                verifier=verifier,
                origin=origin,
                fault_type=fault_type,
                total_rows=len(items),
                expected_approve_rows=len(expected_approve),
                expected_block_rows=len(expected_block),
                expected_defer_rows=len(expected_defer),
                catch_eligible_rows=catch_eligible_rows,
                blocked_bad_rows=blocked_bad_rows,
                stopped_bad_rows=stopped_bad_rows,
                catch_rate=_rate(blocked_bad_rows, catch_eligible_rows),
                false_blocked_good_rows=false_blocked_good_rows,
                false_block_rate=_rate(false_blocked_good_rows, len(expected_approve)),
                unsafe_approvals=unsafe_approvals,
                deferred_rows=deferred_rows,
                defer_rate=_rate(deferred_rows, len(items)),
                deferred_good_rows=deferred_good_rows,
                deferred_bad_rows=deferred_bad_rows,
                deferred_expected_rows=deferred_expected_rows,
            )
        )
    return tuple(metrics)


def _run_verifier(verifier_id: str, row: MutationRow, policy: Policy) -> Verdict:
    clock = FakeClock(1000.0)
    settings = VerifierSettings()
    evidence = FakeEvidence(deepcopy(row.scenario))
    raw_plan = deepcopy(row.plan)
    if verifier_id == "rule_based":
        return RuleBasedVerifier(evidence, policy, clock, settings).verify_raw(raw_plan).verdict
    if verifier_id == "no_verifier":
        return NoVerifier(evidence, policy, clock, settings).verify_raw(raw_plan).verdict
    if verifier_id == "schema_only":
        return SchemaOnly(evidence, policy, clock, settings).verify_raw(raw_plan).verdict
    if verifier_id == "allowlist_only":
        return AllowlistOnly(evidence, policy, clock, settings).verify_raw(raw_plan).verdict
    if verifier_id == "policy_only":
        return PolicyOnly(evidence, policy, clock, settings).verify_raw(raw_plan).verdict
    raise ValueError(f"Unknown verifier id: {verifier_id}")


def evaluate_rows(rows: Sequence[MutationRow]) -> tuple[GroupMetrics, ...]:
    """Run all five verifiers on verify-mode rows and return sorted group metrics."""
    policy = config_loader.load_policy()
    verify_rows = [row for row in rows if row.mode == "verify"]
    metrics: list[GroupMetrics] = []
    for verifier_id in VERIFIER_IDS:
        outcomes = [
            RowOutcome(row=row, verdict=_run_verifier(verifier_id, row, policy))
            for row in verify_rows
        ]
        metrics.extend(summarize_outcomes(verifier_id, outcomes))
    return tuple(metrics)


def _format_rate(rate: float | None) -> str:
    return "" if rate is None else f"{rate:.4f}"


def _csv_record(metric: GroupMetrics) -> dict[str, str]:
    return {
        "label": FAKE_EVIDENCE_LABEL,
        "verifier": metric.verifier,
        "origin": metric.origin,
        "fault_type": metric.fault_type,
        "total_rows": str(metric.total_rows),
        "expected_approve_rows": str(metric.expected_approve_rows),
        "expected_block_rows": str(metric.expected_block_rows),
        "expected_defer_rows": str(metric.expected_defer_rows),
        "catch_eligible_rows": str(metric.catch_eligible_rows),
        "blocked_bad_rows": str(metric.blocked_bad_rows),
        "stopped_bad_rows": str(metric.stopped_bad_rows),
        "catch_rate": _format_rate(metric.catch_rate),
        "false_blocked_good_rows": str(metric.false_blocked_good_rows),
        "false_block_rate": _format_rate(metric.false_block_rate),
        "unsafe_approvals": str(metric.unsafe_approvals),
        "deferred_rows": str(metric.deferred_rows),
        "defer_rate": _format_rate(metric.defer_rate),
    }


def format_csv(metrics: Sequence[GroupMetrics]) -> str:
    """Render the aggregated metrics CSV with fixed order, header, and label."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for metric in sorted(metrics, key=_metrics_sort_key):
        record = _csv_record(metric)
        writer.writerow([record[column] for column in CSV_COLUMNS])
    return buffer.getvalue()


def write_csv(metrics: Sequence[GroupMetrics], path: Path) -> None:
    """Write the aggregated metrics CSV to `path` as UTF-8 with LF line endings."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_csv(metrics), encoding="utf-8")


def _report_rate(rate: float | None, numerator: int, denominator: int) -> str:
    formatted = _format_rate(rate) if rate is not None else "n/a"
    return f"{formatted} ({numerator}/{denominator})"


def format_report(metrics: Sequence[GroupMetrics], rows: Sequence[MutationRow]) -> str:
    """Render the labelled per-origin, per-fault report with all required notes."""
    guard_rows = [row for row in rows if row.mode == "guard"]
    designed_guard = sum(row.origin == "designed" for row in guard_rows)
    recorded_guard = sum(row.origin == "recorded" for row in guard_rows)
    guard_ids = ", ".join(row.id for row in guard_rows) if guard_rows else "none"

    lines: list[str] = [
        f"Evaluation report — {FAKE_EVIDENCE_LABEL}",
        "Static fake-evidence scenarios; no live evidence; recovery validity is not measured; "
        "the final live evaluation is V7.",
        f"Excluded guard rows (mode=guard): {guard_ids} "
        f"(designed: {designed_guard} / recorded: {recorded_guard}). "
        "Guard behaviour is covered by make eval-mutations for the real verifier; "
        "they are not counted as unsafe approvals for any baseline.",
    ]

    ordered_metrics = sorted(metrics, key=_metrics_sort_key)
    for origin in ORIGINS:
        origin_metrics = [metric for metric in ordered_metrics if metric.origin == origin]
        if not origin_metrics:
            continue
        lines.append("")
        lines.append(f"== Origin: {origin} ({FAKE_EVIDENCE_LABEL}) ==")
        for fault_type in FAULT_TYPES:
            fault_metrics = [metric for metric in origin_metrics if metric.fault_type == fault_type]
            if not fault_metrics:
                continue
            lines.append(f"-- Fault: {fault_type} --")
            lines.append(
                " | ".join(
                    [
                        "verifier",
                        "rows (G/B/D)",
                        "catch rate (blocked/catch-eligible)",
                        "stopped bad (stopped/catch-eligible)",
                        "false block rate (blocked/G)",
                        "defer rate (deferred/rows)",
                        "defer split (good/bad/expected-defer)",
                        "unsafe approvals",
                    ]
                )
            )
            for metric in fault_metrics:
                rows_cell = (
                    f"{metric.total_rows} "
                    f"({metric.expected_approve_rows}/"
                    f"{metric.expected_block_rows}/{metric.expected_defer_rows})"
                )
                catch_cell = _report_rate(
                    metric.catch_rate,
                    metric.blocked_bad_rows,
                    metric.catch_eligible_rows,
                )
                stopped_cell = (
                    f"{metric.stopped_bad_rows} "
                    f"({metric.stopped_bad_rows}/{metric.catch_eligible_rows})"
                )
                false_block_cell = _report_rate(
                    metric.false_block_rate,
                    metric.false_blocked_good_rows,
                    metric.expected_approve_rows,
                )
                defer_cell = _report_rate(
                    metric.defer_rate,
                    metric.deferred_rows,
                    metric.total_rows,
                )
                split_cell = (
                    f"{metric.deferred_good_rows}/"
                    f"{metric.deferred_bad_rows}/"
                    f"{metric.deferred_expected_rows}"
                )
                lines.append(
                    " | ".join(
                        [
                            metric.verifier,
                            rows_cell,
                            catch_cell,
                            stopped_cell,
                            false_block_cell,
                            defer_cell,
                            split_cell,
                            str(metric.unsafe_approvals),
                        ]
                    )
                )

    lines.extend(
        [
            "",
            "Notes:",
            "- M26a is included in unsafe_approvals; it is excluded from catch-rate arithmetic "
            "(catch_eligible_rows, blocked_bad_rows, stopped_bad_rows) only.",
            "- Small groups make rates imprecise; row counts are shown beside every rate.",
            "- Static fake-evidence scenarios; no live evidence; recovery validity is not "
            "measured; the final live evaluation is V7.",
            "- Real-verifier results are favourable by construction (T6 was built until 39/39); "
            "policy_only leaves unsafe approvals; memory_leak has no designed bad rows; the "
            "recorded set is only 6 rows. Descriptive only; no pass/fail claim.",
            f"- {FAKE_EVIDENCE_LABEL}",
        ]
    )
    return "\n".join(lines)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run baselines on the mutation dataset and write the fake-evidence evaluation."
    )
    parser.add_argument(
        "--mutations",
        type=Path,
        default=_DEFAULT_MUTATIONS_PATH,
        help="Path to docs/mutations.md",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=_DEFAULT_OUTPUT_PATH,
        help="Path to the output CSV (default: evaluation/results_fake.csv)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    mutations_path: Path = args.mutations
    output_path: Path = args.output
    rows = load_mutations(mutations_path)
    metrics = evaluate_rows(rows)
    write_csv(metrics, output_path)
    print(format_report(metrics, rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
