"""Contract test on the testbed side for docs/heartbeat_format.md."""

from __future__ import annotations

import re
from pathlib import Path

EXPECTED_FIELDS = (
    "ts",
    "samples",
    "mode",
    "incident",
    "collect_failures",
    "retrain_ok",
    "retrain_insufficient",
    "retrain_starved",
    "last_trained",
)


def test_heartbeat_format_example_matches_contract() -> None:
    """Verify docs/heartbeat_format.md example line has all 9 fields in order."""
    repo_root = Path(__file__).resolve().parent.parent.parent
    doc = (repo_root / "docs" / "heartbeat_format.md").read_text(encoding="utf-8")

    # Extract example line from ## 3. Example Line
    section = doc.split("## 3. Example Line")[1].split("## 4.")[0]
    match = re.search(r"```\n([^\n]+)\n```", section)
    assert match is not None, (
        "Missing example heartbeat line in docs/heartbeat_format.md"
    )
    line = match.group(1).strip()

    tokens = line.split(" ")
    assert len(tokens) == len(EXPECTED_FIELDS)
    parsed: dict[str, str] = {}
    for token, expected_key in zip(tokens, EXPECTED_FIELDS, strict=True):
        key, val = token.split("=", 1)
        assert key == expected_key
        parsed[key] = val

    assert parsed["mode"] in {"cold_start", "model"}
    assert parsed["incident"] in {"none", "open", "confirmed"}
    assert int(parsed["samples"]) >= 0
