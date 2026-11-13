"""Approval record and execution guard."""

from mendro.models.core import Approval


def execute_guard(approval: Approval) -> bool:
    """Pre-execution guard for approvals (stub for T0, implemented in T2).

    Fails closed: refuses execution until fully implemented in Phase T2.
    """
    raise NotImplementedError("execute_guard is not implemented until Phase T2")
