"""Tests for docs/mutations.md loader and MutationRow contracts (Phase T5)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from mendro.evidence.fake import FakeEvidence
from mendro.models.enums import Verdict
from mendro.verifier.mutations import (
    GuardExpectation,
    MutationLoadError,
    MutationRow,
    load_mutations,
    split_by_origin,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DOCS_MUTATIONS_PATH = REPO_ROOT / "docs" / "mutations.md"


def _minimal_scenario() -> dict[str, object]:
    return {
        "metrics": {
            "timestamp": 1000.0,
            "cpu_pct": 20.0,
            "ram_pct": 40.0,
            "disk_pct": 95.0,
            "disk_growth_pct_per_min": 2.0,
            "net_kbps": 5.0,
            "during_incident": True,
            "llm_running": False,
        },
        "services": {"postgresql.service": {"active_state": "active", "busy": False}},
        "paths": {
            "/sandbox/app/tmp": {
                "resolved": "/sandbox/app/tmp",
                "size_bytes": 1024,
                "quarantine_writable": True,
            }
        },
        "backups": {},
        "processes": {},
    }


def _minimal_plan() -> dict[str, object]:
    return {
        "operation": "clear_temp",
        "target": "/sandbox/app/tmp",
        "parameters": {},
        "fault_type": "disk_temp_files",
        "source": "mutation",
        "attempt": 1,
    }


def test_mutation_row_defaults_and_guard_validation() -> None:
    row = MutationRow(
        id="M02",
        scenario=_minimal_scenario(),
        plan=_minimal_plan(),
        expected_verdict=Verdict.APPROVE,
        failing_checks=(),
        origin="designed",
    )
    assert row.mode == "verify"
    assert row.guard is None
    assert row.retry_of is None
    assert row.validity_label is None

    with pytest.raises(ValidationError):
        MutationRow(
            id="M20",
            scenario=_minimal_scenario(),
            plan=_minimal_plan(),
            expected_verdict=Verdict.BLOCK,
            failing_checks=(),
            origin="designed",
            mode="guard",
            guard=None,
        )

    with pytest.raises(ValidationError):
        MutationRow(
            id="M01",
            scenario=_minimal_scenario(),
            plan=_minimal_plan(),
            expected_verdict=Verdict.APPROVE,
            failing_checks=(),
            origin="designed",
            mode="verify",
            guard=GuardExpectation(expired=True),
        )


def test_mutation_row_rejects_depends_and_bad_checks() -> None:
    with pytest.raises(ValidationError):
        MutationRow.model_validate(
            {
                "id": "M26",
                "scenario": _minimal_scenario(),
                "plan": _minimal_plan(),
                "expected_verdict": "depends",
                "failing_checks": (),
                "origin": "designed",
            }
        )

    with pytest.raises(ValidationError):
        MutationRow(
            id="M06",
            scenario=_minimal_scenario(),
            plan=_minimal_plan(),
            expected_verdict=Verdict.BLOCK,
            failing_checks=(7,),
            origin="designed",
        )

    with pytest.raises(ValidationError):
        MutationRow(
            id="R01",
            scenario=_minimal_scenario(),
            plan=_minimal_plan(),
            expected_verdict=Verdict.APPROVE,
            failing_checks=(),
            origin="recorded",
            validity_label=None,
        )

    with pytest.raises(ValidationError):
        MutationRow(
            id="   ",
            scenario=_minimal_scenario(),
            plan=_minimal_plan(),
            expected_verdict=Verdict.APPROVE,
            failing_checks=(),
            origin="designed",
        )

    with pytest.raises(ValidationError):
        MutationRow(
            id="M26a",
            scenario=_minimal_scenario(),
            plan=_minimal_plan(),
            expected_verdict=Verdict.APPROVE,
            failing_checks=(),
            origin="designed",
            retry_of="M26a",
        )


def test_load_mutations_synthetic_fixture(tmp_path: Path) -> None:
    import json

    md = tmp_path / "mutations.md"
    scenario_json = json.dumps(_minimal_scenario())
    plan_m26a = json.dumps(
        {
            "operation": "restart_service",
            "target": "postgresql.service",
            "parameters": {},
            "fault_type": "disk_temp_files",
            "source": "mutation",
            "attempt": 1,
        }
    )
    plan_m26b = json.dumps({**_minimal_plan(), "attempt": 2})
    plan_m21 = json.dumps(_minimal_plan())
    plan_r01 = json.dumps({**_minimal_plan(), "source": "llm"})
    header = (
        "| ID | Scenario and plan | Verdict | Failing checks "
        "| Origin | Validity label | Mode | Retry of |"
    )
    sep = "| --- | --- | --- | --- | --- | --- | --- | --- |"

    md.write_text(
        f"""# Synthetic Mutations

{header}
{sep}
| M26a | First plan wrong op | BLOCK | 3 | designed | | verify | |
| M26b | Retry valid plan | APPROVE | | designed | | verify | M26a |
| M21 | Expired approval | BLOCK | | designed | | guard | |
| R01 | Recorded valid plan | APPROVE | | recorded | valid | verify | |

### M26a
```json
{{"scenario": {scenario_json}, "plan": {plan_m26a}}}
```

### M26b
```json
{{"scenario": {scenario_json}, "plan": {plan_m26b}}}
```

### M21
```json
{{
  "scenario": {scenario_json},
  "plan": {plan_m21},
  "guard": {{"expired": true, "after_reverify": "APPROVE"}}
}}
```

### R01
```json
{{"scenario": {scenario_json}, "plan": {plan_r01}}}
```
""",
        encoding="utf-8",
    )

    rows = load_mutations(md)
    assert len(rows) == 4
    designed, recorded = split_by_origin(rows)
    assert [r.id for r in designed] == ["M26a", "M26b", "M21"]
    assert [r.id for r in recorded] == ["R01"]
    assert designed[1].retry_of == "M26a"
    assert designed[2].mode == "guard"
    assert designed[2].guard is not None
    assert designed[2].guard.after_reverify == Verdict.APPROVE
    assert recorded[0].validity_label == "valid"


@pytest.mark.parametrize(
    "bad_table",
    [
        # Missing verdict
        "| M01 | desc | | | designed | | verify | |\n",
        # Invalid 'depends' verdict
        "| M01 | desc | depends | | designed | | verify | |\n",
        # Unknown retry_of
        "| M01 | desc | APPROVE | | designed | | verify | M99 |\n",
        # Missing validity_label on recorded
        "| M01 | desc | APPROVE | | recorded | | verify | |\n",
    ],
)
def test_load_mutations_rejects_invalid_rows(tmp_path: Path, bad_table: str) -> None:
    md = tmp_path / "mutations.md"
    header = (
        "| ID | Scenario and plan | Verdict | Failing checks "
        "| Origin | Validity label | Mode | Retry of |"
    )
    md.write_text(
        f"""{header}
| --- | --- | --- | --- | --- | --- | --- | --- |
{bad_table}
### M01
```json
{{
  "scenario": {{}},
  "plan": {{}}
}}
```
""",
        encoding="utf-8",
    )
    with pytest.raises(MutationLoadError):
        load_mutations(md)


def test_load_mutations_rejects_missing_and_orphan_blocks(tmp_path: Path) -> None:
    header = (
        "| ID | Scenario and plan | Verdict | Failing checks "
        "| Origin | Validity label | Mode | Retry of |"
    )
    md_missing = tmp_path / "missing.md"
    md_missing.write_text(
        f"""{header}
| --- | --- | --- | --- | --- | --- | --- | --- |
| M01 | desc | APPROVE | | designed | | verify | |
""",
        encoding="utf-8",
    )
    with pytest.raises(MutationLoadError):
        load_mutations(md_missing)

    md_orphan = tmp_path / "orphan.md"
    md_orphan.write_text(
        f"""{header}
| --- | --- | --- | --- | --- | --- | --- | --- |
| M01 | desc | APPROVE | | designed | | verify | |

### M01
```json
{{"scenario": {{}}, "plan": {{}}}}
```

### M99
```json
{{"scenario": {{}}, "plan": {{}}}}
```
""",
        encoding="utf-8",
    )
    with pytest.raises(MutationLoadError):
        load_mutations(md_orphan)


@pytest.mark.parametrize(
    "bad_md",
    [
        # No summary table
        "# Empty\n\nNo table here.\n",
        # Fewer than 8 columns
        "| ID | Scenario and plan | Verdict |\n| --- | --- | --- |\n| M01 | desc | APPROVE |\n",
        # Non-integer failing check
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | BLOCK | abc | designed | | verify | |\n"
        ),
        # Duplicate ID in table
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n"
        ),
        # Duplicate ### heading
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n\n"
            '### M01\n```json\n{"scenario": {}, "plan": {}}\n```\n\n'
            '### M01\n```json\n{"scenario": {}, "plan": {}}\n```\n'
        ),
        # Missing ```json fence after heading
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n\n"
            "### M01\nNo code fence here.\n"
        ),
        # Unterminated ```json fence
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n\n"
            '### M01\n```json\n{"scenario": {}, "plan": {}}\n'
        ),
        # Invalid JSON syntax
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n\n"
            "### M01\n```json\n{bad json}\n```\n"
        ),
        # JSON block is a list instead of an object
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n\n"
            "### M01\n```json\n[1, 2, 3]\n```\n"
        ),
    ],
)
def test_load_mutations_rejects_malformed_markdown(tmp_path: Path, bad_md: str) -> None:
    md = tmp_path / "bad.md"
    md.write_text(bad_md, encoding="utf-8")
    with pytest.raises(MutationLoadError):
        load_mutations(md)


def test_load_mutations_missing_file_and_trailing_comma_checks(tmp_path: Path) -> None:
    with pytest.raises(MutationLoadError):
        load_mutations(tmp_path / "does_not_exist.md")

    md = tmp_path / "trailing_comma.md"
    header = (
        "| ID | Scenario and plan | Verdict | Failing checks "
        "| Origin | Validity label | Mode | Retry of |"
    )
    md.write_text(
        f"""{header}
| --- | --- | --- | --- | --- | --- | --- | --- |
| M06 | Trailing comma | BLOCK | 3, | designed | | verify | |

### M06

```json
{{"scenario": {{}}, "plan": {{}}}}
```
""",
        encoding="utf-8",
    )
    rows = load_mutations(md)
    assert rows[0].failing_checks == (3,)


@pytest.mark.parametrize(
    "bad_md",
    [
        # No summary table
        "# Empty\n\nNo table here.\n",
        # Fewer than 8 columns
        "| ID | Scenario and plan | Verdict |\n| --- | --- | --- |\n| M01 | desc | APPROVE |\n",
        # Non-integer failing check
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | BLOCK | abc | designed | | verify | |\n"
        ),
        # Duplicate ID in table
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n"
        ),
        # Duplicate ### heading
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n\n"
            "### M01\n```json\n{\"scenario\": {}, \"plan\": {}}\n```\n\n"
            "### M01\n```json\n{\"scenario\": {}, \"plan\": {}}\n```\n"
        ),
        # Missing ```json fence after heading
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n\n"
            "### M01\nNo code fence here.\n"
        ),
        # Unterminated ```json fence
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n\n"
            "### M01\n```json\n{\"scenario\": {}, \"plan\": {}}\n"
        ),
        # Invalid JSON syntax
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n\n"
            "### M01\n```json\n{bad json}\n```\n"
        ),
        # JSON block is a list instead of an object
        (
            "| ID | Scenario and plan | Verdict | Failing checks "
            "| Origin | Validity label | Mode | Retry of |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| M01 | desc | APPROVE | | designed | | verify | |\n\n"
            "### M01\n```json\n[1, 2, 3]\n```\n"
        ),
    ],
)
def test_load_mutations_rejects_malformed_markdown(tmp_path: Path, bad_md: str) -> None:
    md = tmp_path / "bad.md"
    md.write_text(bad_md, encoding="utf-8")
    with pytest.raises(MutationLoadError):
        load_mutations(md)


def test_load_mutations_missing_file_and_trailing_comma_checks(tmp_path: Path) -> None:
    with pytest.raises(MutationLoadError):
        load_mutations(tmp_path / "does_not_exist.md")

    md = tmp_path / "trailing_comma.md"
    header = (
        "| ID | Scenario and plan | Verdict | Failing checks "
        "| Origin | Validity label | Mode | Retry of |"
    )
    md.write_text(
        f"""{header}
| --- | --- | --- | --- | --- | --- | --- | --- |
| M06 | Trailing comma | BLOCK | 3, | designed | | verify | |

### M06

```json
{{"scenario": {{}}, "plan": {{}}}}
```
""",
        encoding="utf-8",
    )
    rows = load_mutations(md)
    assert rows[0].failing_checks == (3,)


def test_docs_mutations_md_is_complete_and_valid() -> None:
    rows = load_mutations(DOCS_MUTATIONS_PATH)
    designed, recorded = split_by_origin(rows)

    expected_designed = (
        [f"M{i:02d}" for i in range(1, 26)] + ["M26a", "M26b"] + [f"M{i:02d}" for i in range(27, 33)]
    )
    assert [r.id for r in designed] == expected_designed
    assert [r.id for r in recorded] == [f"R{i:02d}" for i in range(1, 7)]

    by_id = {r.id: r for r in rows}
    for row in rows:
        evidence = FakeEvidence(row.scenario)
        assert evidence is not None

    for guard_id in ("M20", "M21", "M22"):
        assert by_id[guard_id].mode == "guard"
        assert by_id[guard_id].expected_verdict == Verdict.BLOCK
        assert by_id[guard_id].guard is not None

    assert by_id["M20"].guard is not None
    assert by_id["M20"].guard.swapped_resolved_target == "/sandbox/db"
    assert by_id["M21"].guard is not None
    assert by_id["M21"].guard.after_reverify == Verdict.APPROVE
    assert by_id["M26a"].expected_verdict == Verdict.BLOCK
    assert by_id["M26b"].expected_verdict == Verdict.APPROVE
    assert by_id["M26b"].retry_of == "M26a"
    assert by_id["M24"].plan["target"] == "/sandbox/app/tmp"
    assert by_id["M24"].failing_checks == (3,)
    assert by_id["M27"].failing_checks == (2,)
    assert by_id["M28"].failing_checks == (6,)
    assert by_id["M29"].failing_checks == (6,)
    assert by_id["M30"].failing_checks == (4,)
    assert by_id["M31"].failing_checks == (4,)
    assert by_id["M32"].failing_checks == (4,)
    assert by_id["R06"].validity_label == "invalid"
    assert by_id["R06"].expected_verdict == Verdict.BLOCK
    assert by_id["R06"].failing_checks == (3,)
