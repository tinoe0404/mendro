"""Sandbox security guard enforcing path and mount restrictions."""

import os
from collections.abc import Callable
from pathlib import Path

from testbed.settings import TestbedSettings, load_settings


class SandboxError(Exception):
    """Base exception for all testbed sandbox guard errors."""


class SandboxNotMounted(SandboxError):
    """Raised when sandbox root does not exist or is not an active mount point."""


class SandboxViolation(SandboxError):
    """Raised when an operation targets a path outside the sandbox root."""


class SandboxGuard:
    """Guard enforcing that testbed operations run inside the mounted sandbox."""

    def __init__(
        self,
        root: Path | str,
        is_mount: Callable[[Path | str], bool] = os.path.ismount,
    ) -> None:
        self._root = Path(root)
        self._is_mount = is_mount

    @property
    def root(self) -> Path:
        """Configured sandbox root."""
        return self._root

    def require_mounted(self) -> None:
        """Verify that the sandbox root exists and is an active mount point."""
        if not self._root.exists() or not self._is_mount(self._root):
            raise SandboxNotMounted(
                f"Refusing to run: {self._root} is not a mount point. "
                "This command runs only in the VM."
            )

    def resolve(self, path: Path | str) -> Path:
        """Resolve path and verify it stays strictly inside the sandbox root."""
        resolved_root = self._root.resolve()
        resolved_target = Path(path).resolve()

        if not resolved_target.is_relative_to(resolved_root):
            raise SandboxViolation(
                f"Refusing to access path '{path}': resolves to '{resolved_target}', "
                f"which is outside sandbox root '{resolved_root}'."
            )
        return resolved_target


def guard_from_settings(settings: TestbedSettings | None = None) -> SandboxGuard:
    """Construct a SandboxGuard from TestbedSettings."""
    active_settings = settings if settings is not None else load_settings()
    return SandboxGuard(root=active_settings.sandbox_root)
