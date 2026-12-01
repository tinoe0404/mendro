"""Thread-safe in-memory store for shop testbed fault flags."""

from __future__ import annotations

import threading


class FaultFlags:
    """Thread-safe in-memory store for testbed fault flags.

    Flags default to False and reset on application restart.
    """

    KNOWN_FLAGS: frozenset[str] = frozenset(
        {
            "export_leak",
            "unbounded_cache",
            "verbose_logging",
            "db_retry_loop",
        }
    )

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._flags: dict[str, bool] = {name: False for name in self.KNOWN_FLAGS}

    def get(self, name: str) -> bool:
        """Get the current state of a flag. Raises KeyError if unknown."""
        with self._lock:
            if name not in self.KNOWN_FLAGS:
                raise KeyError(f"Unknown fault flag '{name}'")
            return self._flags[name]

    def set(self, name: str, enabled: bool) -> None:
        """Set the state of a flag. Raises KeyError if unknown."""
        with self._lock:
            if name not in self.KNOWN_FLAGS:
                raise KeyError(f"Unknown fault flag '{name}'")
            self._flags[name] = bool(enabled)

    def all_flags(self) -> dict[str, bool]:
        """Return a copy of all flags and their states."""
        with self._lock:
            return dict(self._flags)

    def reset(self) -> None:
        """Reset all flags to False."""
        with self._lock:
            for name in self.KNOWN_FLAGS:
                self._flags[name] = False
