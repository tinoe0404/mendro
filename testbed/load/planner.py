"""Load planner: pure deterministic request planning, no I/O."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from testbed.load.profile import LoadProfile

# Request kinds
KIND_READ = "read"
KIND_WRITE = "write"
KIND_SALE = "sale"
KIND_EXPORT = "export"
KIND_REPORT = "report"

_HOT_REPORT_KEYS = tuple(f"hot-report-{i}" for i in range(20))


@dataclass(frozen=True)
class RequestSpec:
    """A single planned HTTP request."""

    method: str
    path: str
    json_body: dict[str, object] | None
    kind: str


@dataclass(frozen=True)
class PlanResult:
    """Result of planning one time step."""

    requests: list[RequestSpec]
    clamped: bool


class LoadPlanner:
    """Pure-logic load planner driven by a seeded RNG.

    No I/O, no clock reads. All randomness comes from one
    ``random.Random(profile.seed)`` instance owned by this planner.
    """

    def __init__(self, profile: LoadProfile) -> None:
        self._profile = profile
        self._rng = random.Random(profile.seed)
        self._burst_active = False
        self._burst_end_t: float = 0.0
        self._unique_counter = 0

        # Precompute cumulative weights for mix selection
        weights = [
            profile.weight_read,
            profile.weight_write,
            profile.weight_sale,
            profile.weight_export,
            profile.weight_report,
        ]
        self._kinds = [KIND_READ, KIND_WRITE, KIND_SALE, KIND_EXPORT, KIND_REPORT]
        total = sum(weights)
        self._cum_weights: list[float] = []
        cumulative = 0.0
        for w in weights:
            cumulative += w / total
            self._cum_weights.append(cumulative)

    @property
    def rng(self) -> random.Random:
        """Expose the seeded RNG for runner to use deterministically."""
        return self._rng

    def _pick_kind(self) -> str:
        """Pick a request kind using the weighted mix."""
        r = self._rng.random()
        for i, threshold in enumerate(self._cum_weights):
            if r < threshold:
                return self._kinds[i]
            # Guard against float rounding on last bucket
        return self._kinds[-1]

    def _rate_at(self, t_s: float) -> float:
        """Instantaneous request rate at time t_s (before burst)."""
        p = self._profile
        sine = math.sin(2.0 * math.pi * t_s / p.cycle_period_s)
        return p.base_rps * (1.0 + p.cycle_amplitude * sine)

    def _report_key(self) -> str:
        """Generate a report key: unique or hot, based on profile fraction."""
        if self._rng.random() < self._profile.report_unique_fraction:
            self._unique_counter += 1
            return f"unique-report-{self._unique_counter}"
        return self._rng.choice(_HOT_REPORT_KEYS)

    def _make_request(self, kind: str) -> RequestSpec:
        """Create a RequestSpec for a given kind (product IDs bound later by runner)."""
        if kind == KIND_READ:
            return RequestSpec(
                method="GET", path="/products", json_body=None, kind=KIND_READ
            )
        elif kind == KIND_WRITE:
            # Placeholder product_id=0; runner binds real IDs
            return RequestSpec(
                method="PUT",
                path="/products/0",
                json_body={"name": "Updated", "price_cents": 999, "stock": 100},
                kind=KIND_WRITE,
            )
        elif kind == KIND_SALE:
            return RequestSpec(
                method="POST",
                path="/sales",
                json_body={"items": [{"product_id": 0, "quantity": 1}]},
                kind=KIND_SALE,
            )
        elif kind == KIND_EXPORT:
            return RequestSpec(
                method="GET", path="/export", json_body=None, kind=KIND_EXPORT
            )
        elif kind == KIND_REPORT:
            key = self._report_key()
            return RequestSpec(
                method="GET",
                path=f"/report/{key}",
                json_body=None,
                kind=KIND_REPORT,
            )
        else:
            raise ValueError(f"Unknown request kind: {kind}")

    def plan(self, t_s: float, dt_s: float) -> PlanResult:
        """Plan requests for one time step [t_s, t_s + dt_s).

        Returns a PlanResult with the list of RequestSpecs and whether
        the per-step cap was applied.
        """
        p = self._profile

        # Check burst state
        if self._burst_active and t_s >= self._burst_end_t:
            self._burst_active = False

        # Maybe start a new burst
        if not self._burst_active and p.burst_probability_per_min > 0:
            prob_per_step = 1.0 - math.exp(-p.burst_probability_per_min * dt_s / 60.0)
            if self._rng.random() < prob_per_step:
                self._burst_active = True
                self._burst_end_t = t_s + p.burst_duration_s

        rate = self._rate_at(t_s)
        if self._burst_active:
            rate *= p.burst_multiplier

        count = max(0, round(rate * dt_s))

        clamped = count > p.max_requests_per_step
        if clamped:
            count = p.max_requests_per_step

        requests: list[RequestSpec] = []
        for _ in range(count):
            kind = self._pick_kind()
            requests.append(self._make_request(kind))

        return PlanResult(requests=requests, clamped=clamped)
