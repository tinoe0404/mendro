"""Tests for LoadPlanner determinism, sine cycle, bursts, mix, and caps."""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

import pytest

from testbed.load.planner import (
    KIND_EXPORT,
    KIND_READ,
    KIND_REPORT,
    KIND_SALE,
    KIND_WRITE,
    LoadPlanner,
)
from testbed.tests.conftest import build_load_profile as _build_profile


class TestPlannerDeterminism:
    """Same seed → identical plans; different seed → different plans."""

    def test_same_seed_identical_plans_over_1000_steps(self) -> None:
        profile = _build_profile(seed=123)
        p1 = LoadPlanner(profile)
        p2 = LoadPlanner(profile)

        for step in range(1000):
            t = float(step)
            r1 = p1.plan(t, 1.0)
            r2 = p2.plan(t, 1.0)
            assert len(r1.requests) == len(r2.requests), f"Step {step}: count differs"
            for a, b in zip(r1.requests, r2.requests):
                assert a.method == b.method, f"Step {step}: method differs"
                assert a.path == b.path, f"Step {step}: path differs"
                assert a.kind == b.kind, f"Step {step}: kind differs"

    def test_different_seed_differs(self) -> None:
        p1 = LoadPlanner(_build_profile(seed=1))
        p2 = LoadPlanner(_build_profile(seed=2))

        plans1 = [p1.plan(float(i), 1.0) for i in range(100)]
        plans2 = [p2.plan(float(i), 1.0) for i in range(100)]

        # At least one step should differ in count or content
        any_different = False
        for r1, r2 in zip(plans1, plans2):
            if len(r1.requests) != len(r2.requests):
                any_different = True
                break
            for a, b in zip(r1.requests, r2.requests):
                if a.kind != b.kind or a.path != b.path:
                    any_different = True
                    break
            if any_different:
                break
        assert any_different, "Different seeds should produce different plans"


class TestPlannerSineCycle:
    """Rate follows the sine cycle at crest and trough."""

    def test_rate_follows_sine_cycle(self) -> None:
        """At the crest (t = period/4) rate is highest, at trough (t = 3*period/4) lowest."""
        period = 100.0
        base_rps = 10.0
        amplitude = 0.5
        profile = _build_profile(
            base_rps=base_rps,
            cycle_period_s=period,
            cycle_amplitude=amplitude,
            burst_probability_per_min=0.0,
            max_requests_per_step=1000,
        )

        # Run many steps at different phases and collect counts
        dt = 1.0
        n_cycles = 10
        total_steps = int(period * n_cycles)
        planner = LoadPlanner(profile)

        # Collect counts in phase bins (crest quarter and trough quarter)
        crest_counts: list[int] = []
        trough_counts: list[int] = []

        for step in range(total_steps):
            t = float(step)
            result = planner.plan(t, dt)
            # Phase within cycle
            phase = (t % period) / period
            if 0.15 <= phase <= 0.35:  # around the crest (peak at 0.25)
                crest_counts.append(len(result.requests))
            elif 0.65 <= phase <= 0.85:  # around the trough (valley at 0.75)
                trough_counts.append(len(result.requests))

        avg_crest = sum(crest_counts) / len(crest_counts) if crest_counts else 0
        avg_trough = sum(trough_counts) / len(trough_counts) if trough_counts else 0

        # Expected: crest ≈ base_rps * (1 + amplitude) = 15
        #           trough ≈ base_rps * (1 - amplitude) = 5
        # With tolerances (rounding + stochastic burst avoidance)
        expected_crest = base_rps * (1.0 + amplitude)

        # Tolerance: 40% of expected (generous, since round() introduces variance)
        assert avg_crest > expected_crest * 0.5, (
            f"Crest average {avg_crest:.1f} should be near {expected_crest:.1f}"
        )
        assert avg_trough < expected_crest, (
            f"Trough average {avg_trough:.1f} should be below crest {expected_crest:.1f}"
        )
        assert avg_crest > avg_trough, (
            f"Crest avg {avg_crest:.1f} should exceed trough avg {avg_trough:.1f}"
        )


class TestPlannerBursts:
    """Bursts raise the count and end after burst_duration_s."""

    def test_bursts_raise_count(self) -> None:
        """With high burst probability, some steps should have elevated counts."""
        profile = _build_profile(
            base_rps=5.0,
            burst_probability_per_min=60.0,  # very high: ~1 per second
            burst_multiplier=5.0,
            burst_duration_s=3.0,
            cycle_amplitude=0.0,  # flat rate for clarity
            max_requests_per_step=1000,
        )
        planner = LoadPlanner(profile)

        counts = [len(planner.plan(float(i), 1.0).requests) for i in range(100)]
        normal_rate = 5  # base_rps * dt

        # At least some steps should have elevated counts
        elevated = [c for c in counts if c > normal_rate + 2]
        assert len(elevated) > 0, "Bursts should produce elevated request counts"

    def test_bursts_end_after_duration(self) -> None:
        """After burst_duration_s, the count drops back to normal rate."""
        profile = _build_profile(
            base_rps=5.0,
            burst_probability_per_min=15.0,  # moderate: bursts happen and also end
            burst_multiplier=5.0,
            burst_duration_s=2.0,
            cycle_amplitude=0.0,
            max_requests_per_step=1000,
        )
        planner = LoadPlanner(profile)

        counts = [len(planner.plan(float(i), 1.0).requests) for i in range(60)]
        normal_rate = 5
        burst_rate = 25

        assert burst_rate in counts, (
            f"Expected at least one burst step ({burst_rate}): {counts}"
        )
        first_burst = counts.index(burst_rate)
        after_first_burst = counts[first_burst + 2 :]
        assert normal_rate in after_first_burst, (
            f"Expected counts to return to {normal_rate} after burst_duration_s=2.0: {after_first_burst}"
        )


class TestPlannerMix:
    """Mix proportions over many steps match the weights within tolerance."""

    def test_mix_proportions(self) -> None:
        profile = _build_profile(
            weight_read=50,
            weight_write=20,
            weight_sale=15,
            weight_export=10,
            weight_report=5,
            base_rps=20.0,
            cycle_amplitude=0.0,
            burst_probability_per_min=0.0,
            max_requests_per_step=1000,
        )
        planner = LoadPlanner(profile)

        kind_counts: Counter[str] = Counter()
        for step in range(500):
            result = planner.plan(float(step), 1.0)
            for req in result.requests:
                kind_counts[req.kind] += 1

        total = sum(kind_counts.values())
        assert total > 0

        fractions = {k: kind_counts[k] / total for k in kind_counts}

        # Expected fractions: read=0.5, write=0.2, sale=0.15, export=0.1, report=0.05
        # Tolerance: 5 percentage points (generous for stochastic)
        tolerance = 0.05
        assert abs(fractions.get(KIND_READ, 0) - 0.50) < tolerance, (
            f"Read fraction {fractions.get(KIND_READ, 0):.3f} not near 0.50"
        )
        assert abs(fractions.get(KIND_WRITE, 0) - 0.20) < tolerance, (
            f"Write fraction {fractions.get(KIND_WRITE, 0):.3f} not near 0.20"
        )
        assert abs(fractions.get(KIND_SALE, 0) - 0.15) < tolerance, (
            f"Sale fraction {fractions.get(KIND_SALE, 0):.3f} not near 0.15"
        )
        assert abs(fractions.get(KIND_EXPORT, 0) - 0.10) < tolerance, (
            f"Export fraction {fractions.get(KIND_EXPORT, 0):.3f} not near 0.10"
        )
        assert abs(fractions.get(KIND_REPORT, 0) - 0.05) < tolerance, (
            f"Report fraction {fractions.get(KIND_REPORT, 0):.3f} not near 0.05"
        )


class TestPlannerReportKeys:
    """Unique report keys never repeat and are identical across same-seed runs."""

    def test_unique_keys_never_repeat(self) -> None:
        profile = _build_profile(
            weight_report=100,  # all reports
            weight_read=0,
            weight_write=0,
            weight_sale=0,
            weight_export=0,
            report_unique_fraction=1.0,  # all unique
            base_rps=10.0,
            cycle_amplitude=0.0,
            burst_probability_per_min=0.0,
        )
        planner = LoadPlanner(profile)
        keys: list[str] = []
        for step in range(200):
            result = planner.plan(float(step), 1.0)
            for req in result.requests:
                # Extract key from path /report/{key}
                key = req.path.split("/report/", 1)[1]
                keys.append(key)

        unique = set(keys)
        assert len(unique) == len(keys), "Unique report keys must never repeat"

    def test_unique_keys_identical_across_same_seed(self) -> None:
        profile = _build_profile(
            weight_report=100,
            weight_read=0,
            weight_write=0,
            weight_sale=0,
            weight_export=0,
            report_unique_fraction=1.0,
            base_rps=5.0,
            cycle_amplitude=0.0,
            burst_probability_per_min=0.0,
            seed=99,
        )

        def collect_keys() -> list[str]:
            planner = LoadPlanner(profile)
            keys = []
            for step in range(100):
                result = planner.plan(float(step), 1.0)
                for req in result.requests:
                    keys.append(req.path)
            return keys

        keys1 = collect_keys()
        keys2 = collect_keys()
        assert keys1 == keys2, "Same seed must produce identical report key sequences"


class TestPlannerCap:
    """Per-step cap clamps and reports clamped True."""

    def test_cap_clamps_requests(self) -> None:
        profile = _build_profile(
            base_rps=100.0,  # high rate
            max_requests_per_step=5,
            cycle_amplitude=0.0,
            burst_probability_per_min=0.0,
        )
        planner = LoadPlanner(profile)
        result = planner.plan(0.0, 1.0)
        assert len(result.requests) <= 5
        assert result.clamped is True

    def test_no_clamp_when_under_cap(self) -> None:
        profile = _build_profile(
            base_rps=3.0,
            max_requests_per_step=1000,
            cycle_amplitude=0.0,
            burst_probability_per_min=0.0,
        )
        planner = LoadPlanner(profile)
        result = planner.plan(0.0, 1.0)
        assert result.clamped is False


class TestPlannerNoGlobalRandom:
    """The planner must not use the global random module."""

    def test_no_global_random_usage_ast(self) -> None:
        """AST scan: planner.py never calls random.random(), random.choice(), etc. at module level."""
        planner_path = Path(__file__).resolve().parent.parent / "load" / "planner.py"
        source = planner_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(planner_path))

        violations: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                # Check for random.random(), random.choice(), etc. (module-level calls)
                if (
                    isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "random"
                    and func.attr
                    in (
                        "random",
                        "choice",
                        "randint",
                        "uniform",
                        "gauss",
                        "sample",
                        "shuffle",
                        "seed",
                    )
                ):
                    violations.append(
                        f"Line {node.lineno}: random.{func.attr}() used directly"
                    )

        assert not violations, (
            "Planner must use self._rng, not global random:\n" + "\n".join(violations)
        )

    def test_monkeypatch_global_random_raises(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """If global random.random is called, it raises."""
        import random as random_module

        def _bomb() -> float:
            raise RuntimeError("Global random.random() called!")

        monkeypatch.setattr(random_module, "random", _bomb)

        profile = _build_profile(seed=42)
        planner = LoadPlanner(profile)
        # This should NOT raise, because planner uses self._rng
        for i in range(100):
            planner.plan(float(i), 1.0)
