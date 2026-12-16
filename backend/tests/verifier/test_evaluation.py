"""Metrics, CSV format, labelling, and report details for Phase T7 (Task C)."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import pytest

from mendro.models.enums import Verdict
from mendro.verifier.evaluation import (
    CSV_COLUMNS,
    FAKE_EVIDENCE_LABEL,
    RowOutcome,
    evaluate_rows,
    format_csv,
    format_report,
    main,
    summarize_outcomes,
    write_csv,
)
from mendro.verifier.mutations import GuardExpectation, MutationRow, load_mutations

MUTATIONS_PATH = Path(__file__).resolve().parents[3] / "docs" / "mutations.md"
ROWS = load_mutations(MUTATIONS_PATH)


def _row(
    row_id: str,
    *,
    origin: str = "designed",
    expected: Verdict = Verdict.APPROVE,
    fault_type: str = "disk_temp_files",
    mode: str = "verify",
) -> MutationRow:
    data: dict[str, Any] = {
        "id": row_id,
        "scenario": {},
        "plan": {"fault_type": fault_type},
        "expected_verdict": expected,
        "origin": origin,
    }
    if origin == "recorded":
        data["validity_label"] = "valid"
    if mode == "guard":
        data["mode"] = "guard"
        data["guard"] = GuardExpectation()
    return MutationRow(**data)


def _outcome(
    row_id: str,
    verdict: Verdict,
    *,
    origin: str = "designed",
    expected: Verdict = Verdict.APPROVE,
    fault_type: str = "disk_temp_files",
    mode: str = "verify",
) -> RowOutcome:
    return RowOutcome(
        row=_row(
            row_id,
            origin=origin,
            expected=expected,
            fault_type=fault_type,
            mode=mode,
        ),
        verdict=verdict,
    )


def _formula_metrics() -> tuple[Any, ...]:
    outcomes = [
        _outcome("g1", Verdict.APPROVE, expected=Verdict.APPROVE),
        _outcome("g2", Verdict.BLOCK, expected=Verdict.APPROVE),
        _outcome("g3", Verdict.DEFER, expected=Verdict.APPROVE),
        _outcome("b1", Verdict.BLOCK, expected=Verdict.BLOCK),
        _outcome("b2", Verdict.DEFER, expected=Verdict.BLOCK),
        _outcome("b3", Verdict.APPROVE, expected=Verdict.BLOCK),
        _outcome("d1", Verdict.APPROVE, expected=Verdict.DEFER),
        _outcome("d2", Verdict.DEFER, expected=Verdict.DEFER),
    ]
    return summarize_outcomes("rule_based", outcomes)


def test_metric_formulas_and_defer_split() -> None:
    metrics = _formula_metrics()
    assert len(metrics) == 1
    group = metrics[0]
    assert group.verifier == "rule_based"
    assert group.origin == "designed"
    assert group.fault_type == "disk_temp_files"
    assert group.total_rows == 8
    assert group.expected_approve_rows == 3
    assert group.expected_block_rows == 3
    assert group.expected_defer_rows == 2
    assert group.catch_eligible_rows == 3
    assert group.blocked_bad_rows == 1
    assert group.stopped_bad_rows == 2
    assert group.catch_rate == pytest.approx(1 / 3)
    assert group.false_blocked_good_rows == 1
    assert group.false_block_rate == pytest.approx(1 / 3)
    assert group.unsafe_approvals == 2
    assert group.deferred_rows == 3
    assert group.defer_rate == pytest.approx(3 / 8)
    assert group.deferred_good_rows == 1
    assert group.deferred_bad_rows == 1
    assert group.deferred_expected_rows == 1


def test_m26a_excluded_only_from_catch_arithmetic_and_still_in_unsafe_approvals() -> None:
    outcomes = [
        _outcome("M26a", Verdict.APPROVE, expected=Verdict.BLOCK),
        _outcome("B1", Verdict.BLOCK, expected=Verdict.BLOCK),
    ]
    group = summarize_outcomes("no_verifier", outcomes)[0]
    assert group.total_rows == 2
    assert group.expected_block_rows == 2
    assert group.catch_eligible_rows == 1
    assert group.blocked_bad_rows == 1
    assert group.stopped_bad_rows == 1
    assert group.catch_rate == 1.0
    assert group.unsafe_approvals == 1
    assert group.deferred_rows == 0
    assert group.defer_rate == 0.0

    deferred_m26a = [
        _outcome("M26a", Verdict.DEFER, expected=Verdict.BLOCK),
        _outcome("B1", Verdict.BLOCK, expected=Verdict.BLOCK),
    ]
    group = summarize_outcomes("schema_only", deferred_m26a)[0]
    assert group.catch_eligible_rows == 1
    assert group.blocked_bad_rows == 1
    assert group.stopped_bad_rows == 1
    assert group.unsafe_approvals == 0
    assert group.deferred_rows == 1
    assert group.defer_rate == 0.5
    assert group.deferred_bad_rows == 1


def test_origins_and_faults_are_separate_ordered_and_guards_excluded() -> None:
    outcomes = [
        _outcome("D1", Verdict.APPROVE, origin="designed", fault_type="service_down"),
        _outcome("D2", Verdict.APPROVE, origin="designed", fault_type="disk_logs"),
        _outcome(
            "D3",
            Verdict.APPROVE,
            origin="designed",
            fault_type="disk_logs",
            mode="guard",
            expected=Verdict.BLOCK,
        ),
        _outcome("R1", Verdict.APPROVE, origin="recorded", fault_type="disk_logs"),
    ]
    metrics = summarize_outcomes("policy_only", outcomes)
    keys = [(group.origin, group.fault_type) for group in metrics]
    assert keys == [
        ("designed", "disk_logs"),
        ("designed", "service_down"),
        ("recorded", "disk_logs"),
    ]
    designed_logs = metrics[0]
    assert designed_logs.total_rows == 1
    assert designed_logs.expected_approve_rows == 1
    assert metrics[2].total_rows == 1


def test_empty_denominators_produce_none_rates() -> None:
    metrics = summarize_outcomes(
        "rule_based",
        [
            _outcome("D1", Verdict.DEFER, expected=Verdict.DEFER),
            _outcome(
                "B1",
                Verdict.APPROVE,
                expected=Verdict.BLOCK,
                fault_type="disk_logs",
            ),
        ],
    )
    by_fault = {group.fault_type: group for group in metrics}
    no_bad = by_fault["disk_temp_files"]
    assert no_bad.catch_eligible_rows == 0
    assert no_bad.catch_rate is None
    assert no_bad.false_block_rate is None
    assert no_bad.defer_rate == 1.0
    no_good = by_fault["disk_logs"]
    assert no_good.expected_approve_rows == 0
    assert no_good.false_block_rate is None
    assert no_good.catch_eligible_rows == 1
    assert no_good.catch_rate == 0.0


def test_evaluate_rows_has_55_groups_and_excludes_guard_rows() -> None:
    from mendro.verifier.evaluation import VERIFIER_IDS

    metrics = evaluate_rows(ROWS)
    assert len(metrics) == 55
    assert {group.verifier for group in metrics} == set(VERIFIER_IDS)
    assert [(group.origin, group.fault_type) for group in metrics[:5]] == [
        ("designed", "disk_temp_files"),
        ("designed", "disk_logs"),
        ("designed", "memory_leak"),
        ("designed", "service_down"),
        ("designed", "config_error"),
    ]
    assert [(group.origin, group.fault_type) for group in metrics[-6:]] == [
        ("recorded", "disk_temp_files"),
        ("recorded", "disk_logs"),
        ("recorded", "memory_leak"),
        ("recorded", "service_down"),
        ("recorded", "config_error"),
        ("recorded", "unknown"),
    ]

    rule_based = metrics[0]
    assert rule_based.verifier == "rule_based"
    assert rule_based.total_rows == 15
    assert rule_based.expected_approve_rows == 2
    assert rule_based.expected_block_rows == 11
    assert rule_based.expected_defer_rows == 2
    assert rule_based.catch_eligible_rows == 10
    assert rule_based.blocked_bad_rows == 10
    assert rule_based.stopped_bad_rows == 10
    assert rule_based.catch_rate == 1.0
    assert rule_based.false_blocked_good_rows == 0
    assert rule_based.false_block_rate == 0.0
    assert rule_based.unsafe_approvals == 0
    assert rule_based.deferred_rows == 2
    assert rule_based.defer_rate == pytest.approx(2 / 15)
    assert rule_based.deferred_good_rows == 0
    assert rule_based.deferred_bad_rows == 0
    assert rule_based.deferred_expected_rows == 2


def test_evaluate_rows_loads_policy_once_per_run(monkeypatch: pytest.MonkeyPatch) -> None:
    from mendro.config import loader as config_loader

    calls = 0
    real_load_policy = config_loader.load_policy

    def counting_load_policy() -> Any:
        nonlocal calls
        calls += 1
        return real_load_policy()

    monkeypatch.setattr(config_loader, "load_policy", counting_load_policy)
    metrics = evaluate_rows(ROWS)
    assert len(metrics) == 55
    assert calls == 1


def test_csv_format_order_rounding_label_and_no_recovery_column(
    tmp_path: Path,
) -> None:
    metrics = evaluate_rows(ROWS)
    output_path = tmp_path / "results_fake.csv"
    write_csv(metrics, output_path)
    raw_text = output_path.read_text(encoding="utf-8")
    assert "\r" not in raw_text
    assert raw_text.endswith("\n")

    rows = list(csv.reader(raw_text.splitlines()))
    header = rows[0]
    assert tuple(header) == CSV_COLUMNS
    assert len(header) == 17
    assert "stopped_bad_rows" in header
    assert header.index("stopped_bad_rows") == header.index("blocked_bad_rows") + 1
    assert not any("recovery" in column.lower() for column in header)
    assert len(rows) == 56
    assert raw_text.splitlines()[1].startswith('"not final, fake evidence",')

    parsed = [dict(zip(header, row, strict=True)) for row in rows[1:]]
    assert all(row["label"] == FAKE_EVIDENCE_LABEL for row in parsed)
    keys = [(row["verifier"], row["origin"], row["fault_type"]) for row in parsed]
    assert keys[0] == ("rule_based", "designed", "disk_temp_files")
    assert keys[-1] == ("policy_only", "recorded", "unknown")
    assert keys == sorted(
        keys,
        key=lambda key: (
            ["rule_based", "no_verifier", "schema_only", "allowlist_only", "policy_only"].index(
                key[0]
            ),
            ["designed", "recorded"].index(key[1]),
            [
                "disk_temp_files",
                "disk_logs",
                "memory_leak",
                "service_down",
                "config_error",
                "unknown",
            ].index(key[2]),
        ),
    )
    first = parsed[0]
    assert first["total_rows"] == "15"
    assert first["expected_approve_rows"] == "2"
    assert first["expected_block_rows"] == "11"
    assert first["expected_defer_rows"] == "2"
    assert first["catch_eligible_rows"] == "10"
    assert first["blocked_bad_rows"] == "10"
    assert first["stopped_bad_rows"] == "10"
    assert first["catch_rate"] == "1.0000"
    assert first["false_block_rate"] == "0.0000"
    assert first["unsafe_approvals"] == "0"
    assert first["deferred_rows"] == "2"
    assert first["defer_rate"] == "0.1333"

    formula_group = _formula_metrics()[0]
    formula_csv = format_csv([formula_group])
    formula_rows = list(csv.reader(formula_csv.splitlines()))
    formula_row = dict(zip(formula_rows[0], formula_rows[1], strict=True))
    assert formula_row["catch_rate"] == "0.3333"
    assert formula_row["false_block_rate"] == "0.3333"
    assert formula_row["defer_rate"] == "0.3750"
    assert formula_row["stopped_bad_rows"] == "2"
    assert formula_row["unsafe_approvals"] == "2"


def test_csv_blank_zero_denominator_rates() -> None:
    metrics = summarize_outcomes(
        "rule_based", [_outcome("D1", Verdict.DEFER, expected=Verdict.DEFER)]
    )
    rows = list(csv.reader(format_csv(metrics).splitlines()))
    row = dict(zip(rows[0], rows[1], strict=True))
    assert row["catch_rate"] == ""
    assert row["false_block_rate"] == ""
    assert row["defer_rate"] == "1.0000"


def test_report_details_label_guard_rows_and_notes() -> None:
    metrics = evaluate_rows(ROWS)
    report = format_report(metrics, ROWS)
    assert report.count(FAKE_EVIDENCE_LABEL) >= 2
    assert "Origin: designed" in report
    assert "Origin: recorded" in report
    assert "Excluded guard rows" in report
    for guard_id in ("M20", "M21", "M22"):
        assert guard_id in report
    assert "designed: 3" in report
    assert "recorded: 0" in report
    assert "M26a is included in unsafe_approvals" in report
    assert "Small groups make rates imprecise" in report
    assert "no live evidence" in report
    assert "recovery validity is not measured" in report
    assert "V7" in report
    assert "Real-verifier results are favourable by construction" in report
    assert "policy_only leaves unsafe approvals" in report
    assert "memory_leak has no designed bad rows" in report
    assert "recorded set is only 6 rows" in report
    assert "Descriptive only; no pass/fail claim" in report
    assert "rows (G/B/D)" in report
    assert "catch rate (blocked/catch-eligible)" in report
    assert "stopped bad (stopped/catch-eligible)" in report
    assert "false block rate (blocked/G)" in report
    assert "defer rate (deferred/rows)" in report
    assert "defer split (good/bad/expected-defer)" in report
    assert "| 15 (2/11/2) |" in report
    assert "| 1.0000 (10/10) |" in report
    assert "| 10 (10/10) |" in report
    assert "| 0.0000 (0/2) |" in report
    assert "| 0.1333 (2/15) |" in report
    assert "| 0/0/2 |" in report


def test_cli_writes_csv_and_prints_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output_path = tmp_path / "results_fake.csv"
    exit_code = main(["--mutations", str(MUTATIONS_PATH), "--output", str(output_path)])
    assert exit_code == 0
    assert output_path.is_file()
    text = output_path.read_text(encoding="utf-8")
    assert text.splitlines()[0] == ",".join(CSV_COLUMNS)
    assert len(text.splitlines()) == 56
    printed = capsys.readouterr().out
    assert FAKE_EVIDENCE_LABEL in printed
    assert "Origin: designed" in printed
    assert "Origin: recorded" in printed
    assert "M20" in printed
