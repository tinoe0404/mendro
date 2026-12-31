"""Tests for the single-source plain-language wording loader (Phase T8-1)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from mendro.explain.reason_codes import (
    OUTCOME_KEYS,
    REVERSIBLE_OPERATIONS,
    WORDING_PATH,
    WordingError,
    get_fault_sentence,
    get_operation_name,
    get_outcome_wording,
    get_reason_wording,
    get_undo_sentence,
    load_wording,
)
from mendro.models.enums import FaultType, Operation, ReasonCode

_SNAKE_CASE_RE = re.compile(r"\b[a-z]+_[a-z]+\b")
_ALL_CAPS_CODE_RE = re.compile(r"\b[A-Z]{2,}(?:_[A-Z0-9]+)*\b")
_BLOCK_OR_DEFER_PREFIX = "Mendro did not run this fix because"
_EXPECTED_REVERSIBLE = frozenset(
    {
        Operation.CLEAR_TEMP,
        Operation.ROTATE_LOGS,
        Operation.ROLLBACK_CONFIG,
    }
)


def test_wording_file_exists_and_loads() -> None:
    assert WORDING_PATH.is_file()
    table = load_wording()
    assert set(table.reason_codes.keys()) == set(ReasonCode)
    assert set(table.outcomes.keys()) == set(OUTCOME_KEYS)
    assert set(table.undo_sentences.keys()) == _EXPECTED_REVERSIBLE


def test_all_reason_codes_have_non_empty_owner_and_technical() -> None:
    assert len(ReasonCode) == 18
    for code in ReasonCode:
        entry = get_reason_wording(code)
        assert entry.owner.strip()
        assert entry.technical.strip()


def test_block_or_defer_reason_sentences_use_shared_prefix() -> None:
    exempt = {ReasonCode.OK, ReasonCode.RESOURCES_INSUFFICIENT}
    for code in ReasonCode:
        if code in exempt:
            continue
        owner = get_reason_wording(code).owner
        assert owner.startswith(_BLOCK_OR_DEFER_PREFIX), f"{code}: {owner!r}"


def test_approval_tampered_does_not_claim_signature() -> None:
    entry = get_reason_wording(ReasonCode.APPROVAL_TAMPERED)
    assert "signature" not in entry.owner.lower()
    assert "signature" not in entry.technical.lower()
    assert "plan" in entry.owner.lower()
    assert "safety rules" in entry.owner.lower()
    assert "plan hash" in entry.technical.lower()
    assert "policy version" in entry.technical.lower()


def test_all_outcomes_present_and_only_undo_failed_is_urgent() -> None:
    expected = {
        "APPROVE",
        "BLOCK",
        "DEFER",
        "no_plan",
        "not_run",
        "fixed",
        "fix_failed",
        "rolled_back",
        "undo_failed",
    }
    assert set(OUTCOME_KEYS) == expected
    for key in expected:
        entry = get_outcome_wording(key)
        assert entry.owner.strip()
        assert entry.urgent is (key == "undo_failed")


def test_fix_failed_asks_owner_to_check_computer() -> None:
    text = get_outcome_wording("fix_failed").owner
    assert "did not clear" in text.lower()
    assert "check this computer" in text.lower()


def test_rolled_back_has_check_computer_follow_up() -> None:
    entry = get_outcome_wording("rolled_back")
    assert entry.owner == "The fix did not solve the problem."
    assert entry.follow_up == "Please check this computer."


def test_not_run_states_nothing_was_run() -> None:
    text = get_outcome_wording("not_run").owner
    assert "did not run" in text.lower()


def test_undo_sentences_cover_only_three_reversible_actions() -> None:
    assert REVERSIBLE_OPERATIONS == _EXPECTED_REVERSIBLE
    assert get_undo_sentence(Operation.CLEAR_TEMP) == (
        "Mendro put the temporary files back from quarantine."
    )
    assert get_undo_sentence(Operation.ROTATE_LOGS) == (
        "Mendro put the previous log file back from the archive."
    )
    assert get_undo_sentence(Operation.ROLLBACK_CONFIG) == (
        "Mendro put the previous settings file back."
    )
    with pytest.raises(KeyError):
        get_undo_sentence(Operation.RESTART_APPLICATION)
    with pytest.raises(KeyError):
        get_undo_sentence(Operation.RESTART_SERVICE)


def test_no_owner_text_leaks_snake_case_or_raw_enum_names() -> None:
    table = load_wording()
    raw_enum_values = {code.value for code in ReasonCode}
    owner_texts = [
        *(entry.owner for entry in table.reason_codes.values()),
        *(entry.owner for entry in table.outcomes.values()),
        *table.undo_sentences.values(),
    ]
    for text in owner_texts:
        assert not _SNAKE_CASE_RE.search(text), f"snake_case leaked in {text!r}"
        caps = _ALL_CAPS_CODE_RE.findall(text)
        assert not caps, f"UPPER_CASE token {caps!r} leaked in {text!r}"
        for raw in raw_enum_values:
            assert raw not in text, f"raw enum {raw!r} leaked in {text!r}"


def test_load_wording_rejects_missing_reason_code(tmp_path: Path) -> None:
    raw = json.loads(WORDING_PATH.read_text(encoding="utf-8"))
    del raw["reason_codes"]["OK"]
    bad = tmp_path / "wording.json"
    bad.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(WordingError, match="reason_codes"):
        load_wording(bad)


def test_load_wording_rejects_restart_in_undo_sentences(tmp_path: Path) -> None:
    raw = json.loads(WORDING_PATH.read_text(encoding="utf-8"))
    raw["undo_sentences"]["restart_service"] = "nope"
    bad = tmp_path / "wording.json"
    bad.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(WordingError, match="undo_sentences"):
        load_wording(bad)


def test_load_wording_rejects_missing_outcome(tmp_path: Path) -> None:
    raw = json.loads(WORDING_PATH.read_text(encoding="utf-8"))
    del raw["outcomes"]["not_run"]
    bad = tmp_path / "wording.json"
    bad.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(WordingError, match="outcomes"):
        load_wording(bad)


def test_fault_sentences_and_operation_names_loaded_from_wording_json() -> None:
    expected_faults = {
        FaultType.DISK_TEMP_FILES: "Temporary files were filling up the disk.",
        FaultType.DISK_LOGS: "Log files were filling up the disk.",
        FaultType.MEMORY_LEAK: "The application was using more and more memory.",
        FaultType.SERVICE_DOWN: "A service the shop system needs had stopped.",
        FaultType.CONFIG_ERROR: "A wrong setting stopped something from working properly.",
        FaultType.UNKNOWN: (
            "Mendro noticed unusual behaviour on the computer but could not tell why."
        ),
    }
    for ft, sentence in expected_faults.items():
        assert get_fault_sentence(ft) == sentence

    for op in Operation:
        assert get_operation_name(op).strip()
