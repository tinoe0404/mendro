import json
from pathlib import Path

import pytest

from mendro.planners.__main__ import MAX_SCENARIO_BYTES, main


def test_planners_cli_outputs_plan_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    scenario = tmp_path / "scenario.json"
    scenario.write_text(
        json.dumps({"services": {"postgresql.service": {"active_state": "failed"}}}),
        encoding="utf-8",
    )

    rc = main(["--fault", "service_down", "--scenario", str(scenario)])
    assert rc == 0
    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert parsed["operation"] == "restart_service"
    assert parsed["target"] == "postgresql.service"
    assert parsed["source"] == "rule"


def test_planners_cli_outputs_null_when_unmatched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    scenario = tmp_path / "empty.json"
    scenario.write_text("{}", encoding="utf-8")

    rc = main(["--fault", "unknown", "--scenario", str(scenario)])
    assert rc == 0
    assert capsys.readouterr().out.strip() == "null"


def test_planners_cli_rejects_missing_and_invalid_inputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Missing file
    rc_missing = main(["--fault", "service_down", "--scenario", str(tmp_path / "nope.json")])
    assert rc_missing == 2
    assert "not found" in capsys.readouterr().err

    # Malformed JSON
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{bad", encoding="utf-8")
    assert main(["--fault", "service_down", "--scenario", str(bad_json)]) == 2
    assert "Invalid JSON" in capsys.readouterr().err

    # Non-dict JSON
    list_json = tmp_path / "list.json"
    list_json.write_text("[1, 2]", encoding="utf-8")
    assert main(["--fault", "service_down", "--scenario", str(list_json)]) == 2
    assert "JSON object" in capsys.readouterr().err

    # Oversized scenario file
    big_json = tmp_path / "big.json"
    big_json.write_bytes(b"{}" + b" " * MAX_SCENARIO_BYTES)
    assert main(["--fault", "service_down", "--scenario", str(big_json)]) == 2
    assert "max size" in capsys.readouterr().err

    # Missing policy file
    ok_json = tmp_path / "ok.json"
    ok_json.write_text("{}", encoding="utf-8")
    rc_pol = main(
        [
            "--fault",
            "service_down",
            "--scenario",
            str(ok_json),
            "--policy",
            str(tmp_path / "missing_policy.yaml"),
        ]
    )
    assert rc_pol == 2
    assert "Policy error" in capsys.readouterr().err
