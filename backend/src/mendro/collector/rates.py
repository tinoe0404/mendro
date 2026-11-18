"""Pure rate calculators for disk growth and network throughput."""

import math
from collections import deque

# Named conversion constants to avoid magic numbers
BITS_PER_BYTE: int = 8
BITS_PER_KILOBIT: int = 1000
SECONDS_PER_MINUTE: float = 60.0


class DiskGrowthTracker:
    """Computes disk usage growth rate over a sliding temporal window using least-squares slope.

    Points older than the configured window are evicted. The rate is returned in percentage
    points per minute (%/min) and is signed (falling disk usage returns a negative rate).
    """

    def __init__(self, window_s: float, min_points: int = 3) -> None:
        """Initialize the disk growth tracker.

        Args:
            window_s: Sliding time window in seconds over which growth is measured. Must be > 0.
            min_points: Minimum number of samples required to compute a slope. Must be >= 3.

        Raises:
            ValueError: If window_s is not a positive finite number or min_points < 3.
        """
        if not math.isfinite(window_s) or window_s <= 0.0:
            raise ValueError("window_s must be a positive finite number")
        if min_points < 3:
            raise ValueError("min_points must be at least 3")

        self._window_s: float = float(window_s)
        self._min_points: int = int(min_points)
        self._points: deque[tuple[float, float]] = deque()

    @property
    def point_count(self) -> int:
        """Return the current number of valid samples stored in the active window."""
        return len(self._points)

    def reset(self) -> None:
        """Clear all stored points and reset tracker to its initial state."""
        self._points.clear()

    def update(self, timestamp: float, disk_pct: float) -> float:
        """Record a disk usage sample and compute the rolling growth rate.

        Args:
            timestamp: POSIX timestamp of the sample in seconds. Must be finite.
            disk_pct: Current disk usage percentage. Must be finite.

        Returns:
            float: Signed disk growth rate in percentage points per minute (%/min).
                Returns 0.0 if fewer than min_points exist or if time variance is zero.

        Raises:
            ValueError: If timestamp or disk_pct is not a finite number (state unchanged).
        """
        if not math.isfinite(timestamp) or not math.isfinite(disk_pct):
            raise ValueError("timestamp and disk_pct must be finite numbers")

        # Detect clock discontinuity (backwards or duplicate timestamp)
        if self._points and timestamp <= self._points[-1][0]:
            self.reset()
            self._points.append((timestamp, disk_pct))
            return 0.0

        self._points.append((timestamp, disk_pct))

        # Evict samples that have aged out of the sliding window
        cutoff = timestamp - self._window_s
        while self._points and self._points[0][0] < cutoff:
            self._points.popleft()

        # Insufficient data points to compute a meaningful slope
        if len(self._points) < self._min_points:
            return 0.0

        # Center timestamps and values on their means for numerical stability
        n = len(self._points)
        mean_t = sum(pt[0] for pt in self._points) / n
        mean_y = sum(pt[1] for pt in self._points) / n

        covariance = sum((pt[0] - mean_t) * (pt[1] - mean_y) for pt in self._points)
        variance_t = sum((pt[0] - mean_t) ** 2 for pt in self._points)

        if variance_t == 0.0:
            return 0.0

        slope_per_second = covariance / variance_t
        slope_per_minute = slope_per_second * SECONDS_PER_MINUTE

        if not math.isfinite(slope_per_minute):
            return 0.0

        return slope_per_minute


class RateCalculator:
    """Calculates network throughput in kilobits per second (kbps) from cumulative byte counters."""

    def __init__(self) -> None:
        """Initialize RateCalculator with no prior baseline."""
        self._last_ts: float | None = None
        self._last_bytes: int | None = None

    def reset(self) -> None:
        """Clear the baseline, requiring the next update to re-baseline."""
        self._last_ts = None
        self._last_bytes = None

    def update(self, timestamp: float, total_bytes: int) -> float:
        """Record cumulative bytes and compute network throughput over elapsed time.

        Args:
            timestamp: Current POSIX timestamp in seconds. Must be finite.
            total_bytes: Cumulative total bytes transferred. Must be non-negative.

        Returns:
            float: Network throughput in kilobits per second (kbps). Always finite and >= 0.0.

        Raises:
            ValueError: If timestamp is non-finite or total_bytes is negative (state unchanged).
        """
        if not math.isfinite(timestamp):
            raise ValueError("timestamp must be a finite number")
        if total_bytes < 0:
            raise ValueError("total_bytes must be non-negative")

        # Establish baseline on first reading or after reset
        if self._last_ts is None or self._last_bytes is None:
            self._last_ts = timestamp
            self._last_bytes = total_bytes
            return 0.0

        delta_seconds = timestamp - self._last_ts
        delta_bytes = total_bytes - self._last_bytes

        # Re-baseline on clock anomaly or hardware counter reset (e.g. NIC restart)
        if delta_seconds <= 0.0 or delta_bytes < 0:
            self._last_ts = timestamp
            self._last_bytes = total_bytes
            return 0.0

        # Note: Long gaps (e.g., host sleep or process suspension) are deliberately
        # averaged over the entire elapsed duration. An honest low rate over the gap
        # is truthful and safe, avoiding spurious artificial spikes upon wakeup.
        rate_kbps = (delta_bytes * BITS_PER_BYTE / BITS_PER_KILOBIT) / delta_seconds

        self._last_ts = timestamp
        self._last_bytes = total_bytes

        if not math.isfinite(rate_kbps) or rate_kbps < 0.0:
            return 0.0

        return rate_kbps
