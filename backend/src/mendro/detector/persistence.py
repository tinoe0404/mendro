"""Persistence window for tracking upper detection flags.

Standard library only. Pure counter tracking boolean flags over a sliding window
of size n, checking whether at least m flags are True.
"""

from collections import deque


class PersistenceWindow:
    """Sliding boolean window of size n requiring at least m True flags.

    Attributes:
        size: Number of boolean flags currently held in the window (0 to n).
        upper_count: Number of True flags currently held in the window.
    """

    def __init__(self, m: int, n: int) -> None:
        """Initialize the persistence window with threshold m and size n.

        Args:
            m: Minimum number of True flags required to return True (m >= 1).
            n: Maximum number of recent flags to retain in the window (n >= m).

        Raises:
            ValueError: If m or n are not integers, m < 1, or n < m.
        """
        if (
            isinstance(m, bool)
            or isinstance(n, bool)
            or not isinstance(m, int)
            or not isinstance(n, int)
        ):
            raise ValueError("m and n must be integers")
        if m < 1:
            raise ValueError(f"m must be at least 1, got {m}")
        if n < m:
            raise ValueError(f"n must be at least m ({m}), got {n}")

        self._m = m
        self._n = n
        self._window: deque[bool] = deque(maxlen=n)

    def update(self, is_upper: bool) -> bool:
        """Append a flag, keep the last n flags, and evaluate the m-of-n condition.

        With fewer than n flags held, uses the flags currently present.
        The earliest possible True is on the m-th flag.

        Args:
            is_upper: Flag indicating whether the sample had upper detection level.

        Returns:
            bool: True if at least m flags in the current window are True.
        """
        self._window.append(bool(is_upper))
        return self.upper_count >= self._m

    def reset(self) -> None:
        """Reset the window to empty, clearing all held flags."""
        self._window.clear()

    @property
    def size(self) -> int:
        """Number of boolean flags currently held in the window."""
        return len(self._window)

    @property
    def upper_count(self) -> int:
        """Number of True flags currently held in the window."""
        return sum(self._window)
