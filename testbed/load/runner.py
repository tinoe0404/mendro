"""Load runner: orchestrates planner, client, clock and sleeper."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from testbed.load.client import HttpClient
from testbed.load.planner import (
    KIND_SALE,
    KIND_WRITE,
    LoadPlanner,
    RequestSpec,
)

_SETUP_PRODUCTS = [
    {"name": "Widget A", "price_cents": 1000, "stock": 500},
    {"name": "Widget B", "price_cents": 2000, "stock": 500},
    {"name": "Widget C", "price_cents": 500, "stock": 500},
]


class Clock(Protocol):
    """Minimal clock protocol."""

    def time(self) -> float: ...


class Sleeper(Protocol):
    """Minimal sleeper protocol."""

    def sleep(self, seconds: float) -> None: ...


@dataclass(frozen=True)
class RequestLog:
    """Record of a single sent request."""

    method: str
    path: str
    json_body: dict[str, object] | None
    kind: str
    status: int


@dataclass(frozen=True)
class RunSummary:
    """Summary of a completed load run."""

    steps: int
    sent_by_kind: dict[str, int]
    errors: int
    expected_rejections: int
    clamped_steps: int
    request_log: list[RequestLog] = field(default_factory=list)


def compute_error_rate(summary: RunSummary) -> float:
    """Return errors / total_sent, or 0.0 when nothing was sent."""
    total = sum(summary.sent_by_kind.values())
    if total == 0:
        return 0.0
    return summary.errors / total


def format_summary(summary: RunSummary) -> str:
    """Format a RunSummary as stable key: value lines for pasting."""
    total_sent = sum(summary.sent_by_kind.values())
    error_rate = compute_error_rate(summary)
    success_count = total_sent - summary.errors - summary.expected_rejections

    lines: list[str] = []
    lines.append(f"steps: {summary.steps}")
    lines.append(f"total_sent: {total_sent}")
    lines.append("sent_by_kind:")
    for kind in sorted(summary.sent_by_kind):
        lines.append(f"  {kind}: {summary.sent_by_kind[kind]}")
    lines.append(f"success_count: {success_count}")
    lines.append(f"errors: {summary.errors}")
    lines.append(f"expected_rejections: {summary.expected_rejections}")
    lines.append(f"clamped_steps: {summary.clamped_steps}")
    lines.append(f"error_rate: {error_rate:.2%}")
    return "\n".join(lines)


class LoadRunner:
    """Orchestrates plan → bind → send → count → sleep."""

    def __init__(
        self,
        planner: LoadPlanner,
        client: HttpClient,
        clock: Clock,
        sleeper: Sleeper,
        tick_s: float = 1.0,
    ) -> None:
        self._planner = planner
        self._client = client
        self._clock = clock
        self._sleeper = sleeper
        self._tick_s = tick_s
        self._product_ids: list[int] = []
        self._stopped = False
        self._restock_ids: list[int] = []

    def setup(self) -> list[int]:
        """Create a small fixed set of products and remember their IDs from responses."""
        ids: list[int] = []
        for product in _SETUP_PRODUCTS:
            resp = self._client.request("POST", "/products", json=product)
            if (
                resp.ok
                and isinstance(resp.json_data, dict)
                and isinstance(resp.json_data.get("id"), int)
            ):
                ids.append(resp.json_data["id"])
        self._product_ids = ids
        return list(self._product_ids)

    def stop(self) -> None:
        """Signal the runner to stop at the next step boundary."""
        self._stopped = True

    def run(
        self,
        max_steps: int | None = None,
        max_duration_s: float | None = None,
    ) -> RunSummary:
        """Run the load generator.

        At least one of max_steps or max_duration_s must be provided.
        """
        if max_steps is None and max_duration_s is None:
            raise ValueError(
                "At least one of max_steps or max_duration_s must be provided"
            )

        sent_by_kind: dict[str, int] = {}
        errors = 0
        expected_rejections = 0
        clamped_steps = 0
        step = 0
        request_log: list[RequestLog] = []
        start_t = self._clock.time()

        while not self._stopped:
            # Check step limit
            if max_steps is not None and step >= max_steps:
                break

            # Check duration limit
            t = self._clock.time()
            if max_duration_s is not None and (t - start_t) >= max_duration_s:
                break

            # Restock any products that had insufficient stock
            for pid in self._restock_ids:
                self._client.request(
                    "PUT",
                    f"/products/{pid}",
                    json={"name": f"Widget {pid}", "price_cents": 1000, "stock": 500},
                )
            self._restock_ids.clear()

            # Plan
            plan = self._planner.plan(t, self._tick_s)
            if plan.clamped:
                clamped_steps += 1

            # Bind product IDs and send
            for spec in plan.requests:
                bound = self._bind_product_id(spec)
                resp = self._client.request(
                    bound.method, bound.path, json=bound.json_body
                )

                log_entry = RequestLog(
                    method=bound.method,
                    path=bound.path,
                    json_body=bound.json_body,
                    kind=bound.kind,
                    status=resp.status,
                )
                request_log.append(log_entry)

                sent_by_kind[bound.kind] = sent_by_kind.get(bound.kind, 0) + 1

                # Handle responses
                if bound.kind == KIND_SALE and resp.status in (409, 422):
                    expected_rejections += 1
                    # Extract product_id to restock next step
                    if bound.json_body is not None:
                        items = bound.json_body.get("items", [])
                        if isinstance(items, list) and items:
                            first = items[0]
                            if isinstance(first, dict):
                                pid_val = first.get("product_id")
                                if (
                                    isinstance(pid_val, int)
                                    and pid_val not in self._restock_ids
                                ):
                                    self._restock_ids.append(pid_val)
                elif resp.status >= 500 or resp.status == 0:
                    errors += 1

            step += 1
            self._sleeper.sleep(self._tick_s)

        return RunSummary(
            steps=step,
            sent_by_kind=sent_by_kind,
            errors=errors,
            expected_rejections=expected_rejections,
            clamped_steps=clamped_steps,
            request_log=request_log,
        )

    def _bind_product_id(self, spec: RequestSpec) -> RequestSpec:
        """Replace placeholder product_id=0 with a real product ID."""
        if not self._product_ids:
            return spec

        if spec.kind == KIND_WRITE:
            pid = self._planner.rng.choice(self._product_ids)
            return RequestSpec(
                method=spec.method,
                path=f"/products/{pid}",
                json_body=spec.json_body,
                kind=spec.kind,
            )
        elif spec.kind == KIND_SALE:
            pid = self._planner.rng.choice(self._product_ids)
            return RequestSpec(
                method=spec.method,
                path=spec.path,
                json_body={"items": [{"product_id": pid, "quantity": 1}]},
                kind=spec.kind,
            )
        return spec
