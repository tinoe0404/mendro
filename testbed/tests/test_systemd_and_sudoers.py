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
        mem_match = re.search(r"^MemoryMax=(\d+)([GMK])$", content, re.MULTILINE)
        assert mem_match is not None, (
            "MemoryMax must specify a numeric size with unit (G/M/K)"
        )
        val, unit = int(mem_match.group(1)), mem_match.group(2)
        size_gb = (
            val if unit == "G" else (val / 1024 if unit == "M" else val / (1024 * 1024))
        )
        assert size_gb >= 2.0, (
            f"MemoryMax must be at least 2G, got {mem_match.group(0)}"
        )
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
        assert "--base-rps 50" in content
        assert "--workers 4" in content
        assert "--max-requests-per-step 1000" in content
        assert "--duration-s" in content
        # Ensure finite duration
        match = re.search(r"--duration-s\s+(\d+)", content)
        assert match is not None
        assert int(match.group(1)) >= 172800
        # Check calibration reference to decision 0014
        assert "decision 0014" in content.lower()
        assert "calibrated" in content.lower()

    def test_mendro_agent_service(self) -> None:
        unit_file = REPO_ROOT / "testbed" / "systemd" / "mendro-agent.service"
        assert unit_file.exists()
        content = unit_file.read_text(encoding="utf-8")

        assert "[Install]" not in content, (
            "mendro-agent.service must not have [Install] section"
        )
        assert "NOT READY" not in content
        assert "User=mendro" in content
        assert "Restart=on-failure" in content
        assert "ReadWritePaths=/var/lib/mendro" in content
        assert "Environment=PYTHONPATH=/home/mendro/mendro/backend/src" in content
        assert "-m mendro.run" in content
        assert "--db-path /var/lib/mendro/mendro.db" in content
        assert "--disk-path /sandbox" in content
        unit_section = content.split("[Service]")[0]
        assert "RequiresMountsFor=/sandbox" in unit_section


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
            # Rule format: mendro ALL=(root) NOPASSWD: /usr/bin/systemctl <verb> <service>
            assert not any(wild in line for wild in ["*", "?", "[", "]"]), (
                f"Wildcard in rule: {line}"
            )
            assert "ALL as a command" not in line
            # Ensure run-as is strictly (root), never (ALL)
            assert "ALL=(root)" in line, f"Rule must run as (root), got: {line}"
            assert "(ALL)" not in line, f"Rule must not use (ALL), got: {line}"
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
        assert "visudo -f" not in content, (
            "Runbook must not use visudo -f; use install -m 0440 + visudo -cf"
        )
        assert "sudo visudo -cf testbed/sudoers/mendro-testbed" in content
        assert (
            "sudo install -m 0440 -o root -g root testbed/sudoers/mendro-testbed /etc/sudoers.d/mendro-testbed"
            in content
        )
        assert "sudo visudo -cf /etc/sudoers.d/mendro-testbed" in content
        assert "sudo -n /usr/bin/systemctl is-active shopapp.service" in content
        assert "sudo -n /usr/bin/systemctl is-active ssh" in content
        assert "sudo systemctl start shopload.service" in content
        assert "vmstat 5 60" in content

        # Check code blocks: no trailing comments on command lines, no mendro-agent, no top -b
        code_blocks = re.findall(r"```(?:bash|sh)?\n(.*?)```", content, re.DOTALL)
        for block in code_blocks:
            for line in block.strip().splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                assert "mendro-agent" not in stripped, (
                    f"Runbook command must not reference mendro-agent: {line}"
                )
                assert "top -b" not in stripped, (
                    f"Runbook must use vmstat instead of top -b: {line}"
                )
                if not stripped.startswith("#"):
                    assert not re.search(r"\s+#", stripped), (
                        f"Trailing comment on command line: {line}"
                    )
