"""Tests for systemd units, sudoers configuration, and VM runbook."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


class TestSystemdUnits:
    def test_shopapp_service(self) -> None:
        unit_file = REPO_ROOT / "testbed" / "systemd" / "shopapp.service"
        assert unit_file.exists()
        content = unit_file.read_text(encoding="utf-8")

        # Parsing lines
        assert "[Install]" not in content, (
            "shopapp.service must not have [Install] section"
        )
        assert "User=mendro" in content
        assert "Group=mendro" in content
        assert "NoNewPrivileges=true" in content
        assert "PrivateTmp=true" in content
        assert "ProtectSystem=strict" in content
        assert "ProtectHome=read-only" in content
        assert "ReadWritePaths=/sandbox" in content
        assert "ProtectKernelTunables=true" in content
        assert "ProtectControlGroups=true" in content
        assert "RestrictSUIDSGID=true" in content
        assert "Restart=on-failure" in content
        assert "RestartSec=" in content
        assert "After=postgresql.service" in content
        assert "MemoryMax=" in content
        assert "1G" in content or "1024M" in content
        assert "0.0.0.0" not in content
        assert "User=root" not in content
        assert "--host 127.0.0.1" in content
        assert "--port 8000" in content

    def test_shopload_service(self) -> None:
        unit_file = REPO_ROOT / "testbed" / "systemd" / "shopload.service"
        assert unit_file.exists()
        content = unit_file.read_text(encoding="utf-8")

        assert "[Install]" not in content, (
            "shopload.service must not have [Install] section"
        )
        assert "User=mendro" in content
        assert "Group=mendro" in content
        assert "NoNewPrivileges=true" in content
        assert "PrivateTmp=true" in content
        assert "ProtectSystem=strict" in content
        assert "ProtectHome=read-only" in content
        assert "ProtectKernelTunables=true" in content
        assert "ProtectControlGroups=true" in content
        assert "RestrictSUIDSGID=true" in content
        assert "Requires=shopapp.service" in content
        assert "After=shopapp.service" in content
        assert "0.0.0.0" not in content
        assert "User=root" not in content
        assert "--base-url http://127.0.0.1:8000" in content
        assert "--seed 1" in content
        assert "--duration-s" in content
        # Ensure finite duration
        match = re.search(r"--duration-s\s+(\d+)", content)
        assert match is not None
        assert int(match.group(1)) > 0
        # Check calibration proposal comment
        assert "calibration" in content.lower() or "measured" in content.lower()

    def test_mendro_agent_service(self) -> None:
        unit_file = REPO_ROOT / "testbed" / "systemd" / "mendro-agent.service"
        assert unit_file.exists()
        content = unit_file.read_text(encoding="utf-8")

        assert "[Install]" not in content, (
            "mendro-agent.service must not have [Install] section"
        )
        assert "NOT READY: do not install or start before V2-3" in content
        assert "User=mendro" in content
        assert "Restart=on-failure" in content


class TestSudoersConfiguration:
    def test_sudoers_rules(self) -> None:
        sudoers_file = REPO_ROOT / "testbed" / "sudoers" / "mendro-testbed"
        assert sudoers_file.exists()
        content = sudoers_file.read_text(encoding="utf-8")

        assert "visudo -f" in content
        assert "visudo -cf" in content

        # Filter out comments and blank lines
        rule_lines = [
            line.strip()
            for line in content.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]

        # Must have exactly 16 rules: 4 verbs * 4 services
        assert len(rule_lines) == 16, (
            f"Expected exactly 16 rules, found {len(rule_lines)}"
        )

        verbs = {"start", "stop", "restart", "is-active"}
        services = {
            "shopapp.service",
            "postgresql.service",
            "shopload.service",
            "mendro-agent.service",
        }

        found_pairs: set[tuple[str, str]] = set()

        for line in rule_lines:
            # Rule format: mendro ALL=(ALL) NOPASSWD: /usr/bin/systemctl <verb> <service>
            assert not any(wild in line for wild in ["*", "?", "[", "]"]), (
                f"Wildcard in rule: {line}"
            )
            assert "ALL as a command" not in line
            # Ensure command is strictly /usr/bin/systemctl
            parts = line.split()
            assert parts[0] == "mendro"
            assert "NOPASSWD:" in line
            cmd_index = parts.index("/usr/bin/systemctl")
            verb = parts[cmd_index + 1]
            svc = parts[cmd_index + 2]
            assert verb in verbs, f"Unauthorized verb: {verb}"
            assert svc in services, f"Unauthorized service: {svc}"
            # Ensure no trailing args or options
            assert len(parts) == cmd_index + 3
            found_pairs.add((verb, svc))

        expected_pairs = {(v, s) for v in verbs for s in services}
        assert found_pairs == expected_pairs


class TestRunbook:
    def test_runbook_safety_and_completeness(self) -> None:
        runbook_file = REPO_ROOT / "docs" / "runbooks" / "v1-4b-vm-steps.md"
        assert runbook_file.exists()
        content = runbook_file.read_text(encoding="utf-8")

        assert "systemctl enable" not in content, (
            "Runbook must never enable services on boot"
        )

        # Check code blocks: no trailing comments on command lines, and no command installs mendro-agent.service
        code_blocks = re.findall(r"```(?:bash|sh)?\n(.*?)```", content, re.DOTALL)
        for block in code_blocks:
            for line in block.strip().splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                assert "mendro-agent" not in stripped, (
                    f"Runbook command must not reference mendro-agent: {line}"
                )
                if not stripped.startswith("#"):
                    assert not re.search(r"\s+#", stripped), (
                        f"Trailing comment on command line: {line}"
                    )
