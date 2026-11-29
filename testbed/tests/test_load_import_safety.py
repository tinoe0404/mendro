"""Import safety: importing testbed.load modules has no side effects."""

from __future__ import annotations

import signal
import sys
import threading


def test_import_load_no_side_effects() -> None:
    """Importing testbed.load builds no client and installs no signal handlers."""
    # Record pre-import state
    sigint_before = signal.getsignal(signal.SIGINT)
    sigterm_before = signal.getsignal(signal.SIGTERM)
    threads_before = set(threading.enumerate())

    # Remove from sys.modules to get a fresh import
    mods_to_remove = [k for k in sys.modules if k.startswith("testbed.load")]
    saved = {k: sys.modules.pop(k) for k in mods_to_remove}

    try:
        import testbed.load
        import testbed.load.client
        import testbed.load.planner
        import testbed.load.profile
        import testbed.load.runner  # noqa: F401

        # Check no signal handlers changed
        assert signal.getsignal(signal.SIGINT) is sigint_before, (
            "SIGINT handler changed on import"
        )
        assert signal.getsignal(signal.SIGTERM) is sigterm_before, (
            "SIGTERM handler changed on import"
        )

        # Check no new threads started
        threads_after = set(threading.enumerate())
        new_threads = threads_after - threads_before
        assert len(new_threads) == 0, f"New threads started on import: {new_threads}"
    finally:
        # Restore modules
        for k in list(sys.modules):
            if k.startswith("testbed.load"):
                sys.modules.pop(k, None)
        sys.modules.update(saved)


def test_import_main_no_side_effects() -> None:
    """Importing testbed.load.__main__ has no side effects."""
    sigint_before = signal.getsignal(signal.SIGINT)
    sigterm_before = signal.getsignal(signal.SIGTERM)
    threads_before = set(threading.enumerate())

    mods_to_remove = [k for k in sys.modules if k.startswith("testbed.load")]
    saved = {k: sys.modules.pop(k) for k in mods_to_remove}

    try:
        import testbed.load.__main__  # noqa: F401

        assert signal.getsignal(signal.SIGINT) is sigint_before
        assert signal.getsignal(signal.SIGTERM) is sigterm_before

        threads_after = set(threading.enumerate())
        new_threads = threads_after - threads_before
        assert len(new_threads) == 0
    finally:
        for k in list(sys.modules):
            if k.startswith("testbed.load"):
                sys.modules.pop(k, None)
        sys.modules.update(saved)
