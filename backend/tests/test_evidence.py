import pytest

from mendro.evidence.base import EvidenceError
from mendro.evidence.fake import FakeEvidence
from mendro.models.core import Sample


def test_fake_evidence_metrics() -> None:
    evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 20.0,
                "ram_pct": 30.0,
                "disk_pct": 95.0,
                "disk_growth_pct_per_min": 3.5,
                "net_kbps": 50.0,
                "during_incident": True,
                "llm_running": False,
            }
        }
    )
    sample = evidence.metrics()
    assert isinstance(sample, Sample)
    assert sample.disk_pct == 95.0
    assert sample.during_incident is True


def test_fake_evidence_service_state() -> None:
    evidence = FakeEvidence(
        {
            "services": {
                "postgresql.service": {
                    "active_state": "failed",
                    "substate": "failed",
                    "connections": 0,
                }
            }
        }
    )
    state = evidence.service_state("postgresql.service")
    assert state["active_state"] == "failed"

    with pytest.raises(EvidenceError):
        evidence.service_state("nonexistent.service")


def test_fake_evidence_resolve_path_and_info() -> None:
    evidence = FakeEvidence(
        {
            "paths": {
                "/sandbox/app/tmp/symlink": {
                    "resolved": "/sandbox/db/data",
                    "exists": True,
                    "is_symlink": True,
                    "size_bytes": 1024,
                },
                "/sandbox/app/tmp/normal_file": {
                    "resolved": "/sandbox/app/tmp/normal_file",
                    "exists": True,
                    "is_symlink": False,
                    "size_bytes": 500,
                },
            }
        }
    )
    assert evidence.resolve_path("/sandbox/app/tmp/symlink") == "/sandbox/db/data"
    info = evidence.path_info("/sandbox/app/tmp/normal_file")
    assert info["exists"] is True
    assert info["size_bytes"] == 500

    with pytest.raises(EvidenceError):
        evidence.resolve_path("/unregistered/path")


def test_fake_evidence_backup_info() -> None:
    evidence = FakeEvidence(
        {
            "backups": {
                "/sandbox/app/config/app.conf": {
                    "exists": True,
                    "backup_path": "/sandbox/app/config/app.conf.bak",
                    "checksum_matches": True,
                }
            }
        }
    )
    b_info = evidence.backup_info("/sandbox/app/config/app.conf")
    assert b_info["exists"] is True
    assert b_info["checksum_matches"] is True

    with pytest.raises(EvidenceError):
        evidence.backup_info("/sandbox/app/config/missing.conf")


def test_fake_evidence_simulated_errors() -> None:
    evidence = FakeEvidence(
        {
            "errors": {"metrics": "Simulated hardware sensor failure"},
        }
    )
    with pytest.raises(EvidenceError, match="Simulated hardware sensor failure"):
        evidence.metrics()


def test_fake_evidence_simulated_timeout() -> None:
    evidence = FakeEvidence(
        {
            "timeout": True,
        }
    )
    with pytest.raises(EvidenceError, match="Evidence collection timed out"):
        evidence.metrics()


def test_fake_evidence_process_info() -> None:
    evidence = FakeEvidence(
        {
            "processes": {
                "shopapp.service": {
                    "pid": 1234,
                    "ram_mb": 420.5,
                    "ram_pct": 18.2,
                    "cpu_pct": 12.0,
                    "ram_slope_mb_per_min": 45.0,
                }
            }
        }
    )
    p_info = evidence.process_info("shopapp.service")
    assert p_info["ram_mb"] == 420.5
    assert p_info["ram_slope_mb_per_min"] == 45.0

    with pytest.raises(EvidenceError, match="Process info not found"):
        evidence.process_info("missing.service")


def test_fake_evidence_process_info_error_and_timeout() -> None:
    err_evidence = FakeEvidence({"errors": {"process_info": "proc read failed"}})
    with pytest.raises(EvidenceError, match="proc read failed"):
        err_evidence.process_info("shopapp.service")

    timeout_evidence = FakeEvidence({"timeout": True})
    with pytest.raises(EvidenceError, match="Evidence collection timed out"):
        timeout_evidence.process_info("shopapp.service")
