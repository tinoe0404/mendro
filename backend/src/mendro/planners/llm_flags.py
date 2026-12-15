"""Thread-safe LLM running flag provider backed by threading.Event."""

from __future__ import annotations

import contextlib
import threading
from collections.abc import Iterator


class LLMFlagProvider:
    """Tracks whether local LLM inference is active using a threading.Event.

    Implements the structural FlagProvider protocol without importing
    collector or detector modules.
    """

    def __init__(self, event: threading.Event | None = None) -> None:
        self._event = event if event is not None else threading.Event()

    def during_incident(self) -> bool:
        """Return False: LLMFlagProvider does not track incident state."""
        return False

    def llm_running(self) -> bool:
        """Return True while local LLM inference is active."""
        return self._event.is_set()

    def set_running(self, running: bool) -> None:
        """Explicitly set or clear the llm_running flag."""
        if running:
            self._event.set()
        else:
            self._event.clear()

    @contextlib.contextmanager
    def active(self) -> Iterator[None]:
        """Set llm_running=True on entry and guarantee reset on exit."""
        self._event.set()
        try:
            yield
        finally:
            self._event.clear()
