from pathlib import Path

import pytest
from pydantic import ValidationError

from mendro.config.loader import load_policy
from mendro.models.enums import FaultType, Operation, Risk


def test_load_default_policy() -> None:
    policy = load_policy()
    assert policy.version == 1
    assert policy.sandbox_root == "/sandbox"
    assert "/etc/**" in policy.protected_targets
    assert "/sandbox/db/**" in policy.protected_targets
    assert "/var/lib/postgresql/**" in policy.protected_targets

    assert len(policy.actions) == 5

    clear_temp = policy.actions[Operation.CLEAR_TEMP]
    assert clear_temp.operation == Operation.CLEAR_TEMP
    assert clear_temp.allowed_faults == [FaultType.DISK_TEMP_FILES]
    assert clear_temp.base_risk == Risk.LOW
    assert clear_temp.scope_roots == ["/sandbox/app/tmp"]
    assert clear_temp.recovery_step == "restore_from_quarantine"
    assert clear_temp.recovery_precondition == "quarantine_writable"

    rotate_logs = policy.actions[Operation.ROTATE_LOGS]
    assert rotate_logs.operation == Operation.ROTATE_LOGS
    assert rotate_logs.allowed_faults == [FaultType.DISK_LOGS]
    assert rotate_logs.base_risk == Risk.LOW
    assert rotate_logs.scope_roots == ["/sandbox/app/logs"]

    restart_app = policy.actions[Operation.RESTART_APPLICATION]
    assert restart_app.allowed_faults == [FaultType.MEMORY_LEAK]
    assert restart_app.base_risk == Risk.MEDIUM
    assert restart_app.scope_roots == ["shopapp.service"]

    restart_svc = policy.actions[Operation.RESTART_SERVICE]
    assert restart_svc.allowed_faults == [FaultType.SERVICE_DOWN]
    assert restart_svc.base_risk == Risk.MEDIUM
    assert restart_svc.scope_roots == ["postgresql.service"]

    rollback = policy.actions[Operation.ROLLBACK_CONFIG]
    assert rollback.allowed_faults == [FaultType.CONFIG_ERROR]
    assert rollback.base_risk == Risk.LOW
    assert rollback.scope_roots == ["/sandbox/app/config"]
    assert rollback.recovery_precondition == "previous_version_checksum_ok"

    assert policy.thresholds["disk_pct"] == 90.0
    assert policy.thresholds["ram_pct"] == 90.0
    assert policy.thresholds["cpu_pct"] == 90.0
    assert policy.thresholds["disk_growth_pct_per_min"] == 2.0


def test_load_policy_custom_path_and_override_sandbox(tmp_path: Path) -> None:
    custom_yaml = tmp_path / "custom_policy.yaml"
    custom_yaml.write_text(
        """
version: 2
sandbox_root: /tmp/test_sandbox
protected_targets:
  - /tmp/test_sandbox/db/**
actions:
  clear_temp:
    allowed_faults: [disk_temp_files]
    base_risk: low
    scope_roots: [/tmp/test_sandbox/app/tmp]
    recovery_step: restore_from_quarantine
    recovery_precondition: quarantine_writable
thresholds:
  disk_pct: 85
"""
    )
    policy = load_policy(custom_yaml)
    assert policy.version == 2
    assert policy.sandbox_root == "/tmp/test_sandbox"
    assert Operation.CLEAR_TEMP in policy.actions
    assert policy.thresholds["disk_pct"] == 85.0


def test_invalid_policy_raises(tmp_path: Path) -> None:
    bad_yaml = tmp_path / "bad.yaml"
    bad_yaml.write_text(
        """
version: 1
actions:
  invalid_action_name:
    allowed_faults: [nonexistent_fault]
"""
    )
    with pytest.raises((ValidationError, ValueError, KeyError)):
        load_policy(bad_yaml)

