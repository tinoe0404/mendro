"""Confirmed Decision 0012 acceptance criteria constants for V2 livecheck."""

from __future__ import annotations

__all__ = [
    "CARVE_OUT_FAULTS",
    "EPISODE_MAX_ATTEMPTS",
    "EPISODE_MIN_DETECTED",
    "EPISODE_TARGET_VALID",
    "LEARNING_MIN_HOURS",
    "LEARNING_MIN_SAMPLES",
    "SOAK_MAX_READY_18H",
    "SOAK_WINDOW_HOURS",
]

SOAK_MAX_READY_18H: int = 2
SOAK_WINDOW_HOURS: float = 18.0
LEARNING_MIN_HOURS: float = 6.0
LEARNING_MIN_SAMPLES: int = 1000
EPISODE_MIN_DETECTED: int = 4
EPISODE_TARGET_VALID: int = 5
EPISODE_MAX_ATTEMPTS: int = 8
CARVE_OUT_FAULTS: tuple[str, ...] = ("config_error",)
