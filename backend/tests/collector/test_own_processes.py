"""Tests for OwnProcessSet and OwnUsage.

Tests use a fake psutil module (fake_psutil.py) so no real processes are touched.
Live tests (marked @pytest.mark.live) use real psutil and are skipped by default.
"""

from __future__ import annotations

import math
import subprocess
import sys
import time
from collections.abc import Iterator, Sequence

import pytest
from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st

from mendro.collector.own_processes import OwnProcessSet, OwnUsage

from .fake_psutil import (
    AccessDenied,
    FakeProcess,
    FakePsutil,
    NoSuchProcess,
    ZombieProcess,
)

# ---------------------------------------------------------------------------
# OwnUsage validation
# ---------------------------------------------------------------------------


class TestOwnUsageValidation:
    def test_valid_construction(self) -> None:
        u = OwnUsage(
            cpu_core_pct=150.0,
            rss_bytes=1024,
            process_count=2,
            failed_count=0,
        )
        assert u.cpu_core_pct == 150.0
        assert u.rss_bytes == 1024
        assert u.process_count == 2
        assert u.failed_count == 0

    def test_frozen(self) -> None:
        u = OwnUsage(cpu_core_pct=0.0, rss_bytes=0, process_count=0, failed_count=0)
        with pytest.raises(Exception):  # noqa: B017
            u.cpu_core_pct = 1.0  # type: ignore[misc]

    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
    def test_rejects_non_finite_cpu(self, bad: float) -> None:
        with pytest.raises(ValueError):
            OwnUsage(
                cpu_core_pct=bad,
                rss_bytes=0,
                process_count=0,
                failed_count=0,
            )

    def test_rejects_negative_cpu(self) -> None:
        with pytest.raises(ValueError):
            OwnUsage(
                cpu_core_pct=-1.0,
                rss_bytes=0,
                process_count=0,
                failed_count=0,
            )

    def test_rejects_negative_rss(self) -> None:
        with pytest.raises(ValueError):
            OwnUsage(
                cpu_core_pct=0.0,
                rss_bytes=-1,
                process_count=0,
                failed_count=0,
            )

    def test_rejects_negative_process_count(self) -> None:
        with pytest.raises(ValueError):
            OwnUsage(
                cpu_core_pct=0.0,
                rss_bytes=0,
                process_count=-1,
                failed_count=0,
            )

    def test_rejects_negative_failed_count(self) -> None:
        with pytest.raises(ValueError):
            OwnUsage(
                cpu_core_pct=0.0,
                rss_bytes=0,
                process_count=0,
                failed_count=-1,
            )


# ---------------------------------------------------------------------------
# OwnProcessSet constructor validation
# ---------------------------------------------------------------------------


class TestOwnProcessSetConstructor:
    def test_rejects_blank_name(self) -> None:
        root = FakeProcess(pid=1)
        fake = FakePsutil(root=root)
        with pytest.raises(ValueError, match="blank"):
            OwnProcessSet(
                own_process_names=("valid", "  "),
                psutil_module=fake,
                root_pid=1,
            )

    def test_rejects_empty_name(self) -> None:
        root = FakeProcess(pid=1)
        fake = FakePsutil(root=root)
        with pytest.raises(ValueError, match="blank"):
            OwnProcessSet(
                own_process_names=("",),
                psutil_module=fake,
                root_pid=1,
            )

    def test_names_are_stripped(self) -> None:
        root = FakeProcess(pid=1)
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(
            own_process_names=("  Ollama  ",),
            psutil_module=fake,
            root_pid=1,
        )
        # Should not raise; name is stripped internally
        assert ops is not None


# ---------------------------------------------------------------------------
# Root only
# ---------------------------------------------------------------------------


class TestRootOnly:
    def test_root_only_totals(self) -> None:
        root = FakeProcess(pid=1, _cpu_values=[0.0, 10.0, 20.0], _rss=4096)
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        usage = ops.measure()
        assert usage.process_count == 1
        assert usage.failed_count == 0
        assert usage.rss_bytes == 4096
        assert usage.cpu_core_pct == 10.0  # second call after prime

    def test_root_only_no_process_iter(self) -> None:
        """With no own_process_names, process_iter is never called."""
        root = FakeProcess(pid=1, _cpu_values=[0.0, 5.0], _rss=1024)
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        ops.measure()
        assert not fake.process_iter_called


# ---------------------------------------------------------------------------
# Children
# ---------------------------------------------------------------------------


class TestChildren:
    def test_includes_recursive_children(self) -> None:
        grandchild = FakeProcess(
            pid=3,
            _create_time=1000.0,
            _cpu_values=[0.0, 3.0],
            _rss=512,
        )
        child = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0, 7.0],
            _rss=2048,
            _children=[grandchild],
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        usage = ops.measure()
        assert usage.process_count == 3
        assert usage.cpu_core_pct == 10.0 + 7.0 + 3.0
        assert usage.rss_bytes == 4096 + 2048 + 512

    def test_new_child_included_on_next_measure(self) -> None:
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0, 10.0],
            _rss=4096,
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        u1 = ops.measure()
        assert u1.process_count == 1

        # A new child appears
        new_child = FakeProcess(
            pid=2,
            _create_time=2000.0,
            _cpu_values=[0.0, 5.0],
            _rss=1024,
        )
        root._children.append(new_child)

        u2 = ops.measure()
        assert u2.process_count == 2
        # New child contributes 0.0 CPU on first measure (priming), but RSS counts
        assert u2.rss_bytes == 4096 + 1024
        assert u2.cpu_core_pct == 10.0 + 0.0  # child is priming

    def test_exited_child_dropped_silently(self) -> None:
        child = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0, 5.0],
            _rss=1024,
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        u1 = ops.measure()
        assert u1.process_count == 2

        # Child exits: remove from children and make it raise NoSuchProcess
        root._children.clear()
        child._raise_on["cpu_percent"] = NoSuchProcess(pid=2)

        u2 = ops.measure()
        assert u2.process_count == 1
        assert u2.failed_count == 0  # NoSuchProcess is not a failure


# ---------------------------------------------------------------------------
# Name matching
# ---------------------------------------------------------------------------


class TestNameMatching:
    def test_case_insensitive_match(self) -> None:
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
        )
        ollama = FakeProcess(
            pid=99,
            _name="Ollama",
            _create_time=1000.0,
            _cpu_values=[0.0, 25.0],
            _rss=8192,
        )
        fake = FakePsutil(root=root, all_processes=[ollama])
        ops = OwnProcessSet(
            own_process_names=("ollama",),
            psutil_module=fake,
            root_pid=1,
        )

        ops.prime()
        usage = ops.measure()
        assert usage.process_count == 2
        assert usage.cpu_core_pct == 10.0 + 25.0
        assert usage.rss_bytes == 4096 + 8192
        assert fake.process_iter_called

    def test_non_matching_process_excluded(self) -> None:
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
        )
        other = FakeProcess(
            pid=99,
            _name="nginx",
            _create_time=1000.0,
            _cpu_values=[0.0, 50.0],
            _rss=16384,
        )
        fake = FakePsutil(root=root, all_processes=[other])
        ops = OwnProcessSet(
            own_process_names=("ollama",),
            psutil_module=fake,
            root_pid=1,
        )

        ops.prime()
        usage = ops.measure()
        assert usage.process_count == 1
        assert usage.rss_bytes == 4096

    def test_empty_names_skips_process_iter(self) -> None:
        root = FakeProcess(pid=1, _cpu_values=[0.0, 5.0], _rss=1024)
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(
            own_process_names=(),
            psutil_module=fake,
            root_pid=1,
        )

        ops.prime()
        ops.measure()
        assert not fake.process_iter_called

    def test_child_and_name_match_counted_once(self) -> None:
        """A process that is both a child and matches by name is counted once."""
        child = FakeProcess(
            pid=2,
            _name="myworker",
            _create_time=1000.0,
            _cpu_values=[0.0, 7.0],
            _rss=2048,
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root, all_processes=[child])
        ops = OwnProcessSet(
            own_process_names=("myworker",),
            psutil_module=fake,
            root_pid=1,
        )

        ops.prime()
        usage = ops.measure()
        assert usage.process_count == 2  # root + child, not 3
        assert usage.cpu_core_pct == 10.0 + 7.0
        assert usage.rss_bytes == 4096 + 2048


# ---------------------------------------------------------------------------
# Priming behaviour
# ---------------------------------------------------------------------------


class TestPriming:
    def test_prime_establishes_baselines(self) -> None:
        """After prime(), the first measure() already uses real values."""
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 15.0],
            _rss=4096,
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()  # consumes the 0.0 (baseline call)
        usage = ops.measure()  # consumes the 15.0
        assert usage.cpu_core_pct == 15.0

    def test_without_prime_first_measure_gets_priming_zero(self) -> None:
        """Without prime(), the first measure() primes and gets 0.0 CPU."""
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 15.0],
            _rss=4096,
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        u1 = ops.measure()
        assert u1.cpu_core_pct == 0.0  # priming call
        assert u1.rss_bytes == 4096  # RSS still counts

        u2 = ops.measure()
        assert u2.cpu_core_pct == 15.0  # real value


# ---------------------------------------------------------------------------
# PID reuse
# ---------------------------------------------------------------------------


class TestPidReuse:
    def test_different_create_time_treated_as_new_process(self) -> None:
        child_v1 = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0, 5.0],
            _rss=1024,
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0, 10.0, 10.0],
            _rss=4096,
            _children=[child_v1],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        u1 = ops.measure()
        assert u1.cpu_core_pct == 10.0 + 5.0

        # Same PID, different create_time -> new process
        child_v2 = FakeProcess(
            pid=2,
            _create_time=2000.0,
            _cpu_values=[0.0, 20.0],
            _rss=2048,
        )
        root._children = [child_v2]

        u2 = ops.measure()
        assert u2.process_count == 2
        # New process gets priming 0.0 CPU but its RSS counts
        assert u2.cpu_core_pct == 10.0 + 0.0
        assert u2.rss_bytes == 4096 + 2048


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


class TestErrorHandling:
    def test_access_denied_on_cpu_counts_failed(self) -> None:
        child = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0],
            _rss=2048,
            _raise_on={"cpu_percent": AccessDenied(pid=2)},
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        usage = ops.measure()
        assert usage.failed_count == 1
        assert usage.process_count == 1  # only root measured
        assert usage.cpu_core_pct == 10.0
        assert usage.rss_bytes == 4096  # child's RSS skipped

    def test_access_denied_on_memory_info_counts_failed(self) -> None:
        child = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0, 5.0],
            _rss=2048,
            _raise_on={"memory_info": AccessDenied(pid=2)},
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        usage = ops.measure()
        assert usage.failed_count == 1
        assert usage.process_count == 1

    def test_no_such_process_mid_measure_drops_silently(self) -> None:
        child = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0],
            _rss=1024,
            _raise_on={"cpu_percent": NoSuchProcess(pid=2)},
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        root._children.clear()  # child gone from tree
        usage = ops.measure()
        assert usage.failed_count == 0  # NoSuchProcess is not a failure
        assert usage.process_count == 1

    def test_zombie_process_drops_silently(self) -> None:
        child = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0],
            _rss=1024,
            _raise_on={"cpu_percent": ZombieProcess(pid=2)},
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        root._children.clear()
        usage = ops.measure()
        assert usage.failed_count == 0
        assert usage.process_count == 1

    def test_create_time_failure_skips_candidate(self) -> None:
        child = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0, 5.0],
            _rss=1024,
            _raise_on={"create_time": AccessDenied(pid=2)},
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        usage = ops.measure()
        assert usage.failed_count == 1
        assert usage.process_count == 1

    def test_root_unmeasurable_returns_zeros(self) -> None:
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0],
            _rss=4096,
            _raise_on={"cpu_percent": AccessDenied(pid=1)},
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        usage = ops.measure()
        assert usage.cpu_core_pct == 0.0
        assert usage.rss_bytes == 0
        assert usage.failed_count >= 1

    def test_root_nosuchprocess_returns_zeros(self) -> None:
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _raise_on={
                "create_time": NoSuchProcess(pid=1),
            },
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        usage = ops.measure()
        assert usage.cpu_core_pct == 0.0
        assert usage.rss_bytes == 0

    def test_nosuchprocess_during_priming_rss(self) -> None:
        """Process vanishes between cpu_percent prime and memory_info."""
        child = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0, 5.0],
            _rss=1024,
            _raise_on={"memory_info": NoSuchProcess(pid=2)},
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        # Don't prime — both are first seen in measure(), triggers priming path
        usage = ops.measure()
        # child vanishes during priming RSS → dropped, not failed
        # root primes successfully: process_count=1, rss=4096 (priming RSS)
        assert usage.process_count == 1
        assert usage.rss_bytes == 4096
        assert usage.failed_count == 0

    def test_nosuchprocess_during_cached_cpu(self) -> None:
        """Cached process vanishes during cpu_percent read."""
        child = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0, 5.0],
            _rss=1024,
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        # Now make child raise NoSuchProcess on cpu_percent
        child._raise_on["cpu_percent"] = NoSuchProcess(pid=2)

        usage = ops.measure()
        # Child dropped silently (not failed)
        assert usage.process_count == 1
        assert usage.failed_count == 0

    def test_nosuchprocess_during_cached_memory(self) -> None:
        """Cached process vanishes during memory_info read."""
        child = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0, 5.0, 5.0],
            _rss=1024,
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        # Now make child raise NoSuchProcess on memory_info
        child._raise_on["memory_info"] = NoSuchProcess(pid=2)

        usage = ops.measure()
        assert usage.process_count == 1
        assert usage.failed_count == 0

    def test_children_call_error_still_measures_root(self) -> None:
        """If children() raises, the root is still measured."""
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
            _raise_on={"children": AccessDenied(pid=1)},
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        usage = ops.measure()
        assert usage.process_count == 1
        assert usage.cpu_core_pct == 10.0

    def test_root_process_not_accessible(self) -> None:
        """If the root process itself cannot be found, return zeros."""
        root = FakeProcess(pid=1, _create_time=1000.0)
        fake = FakePsutil(root=root)
        # Use a different root_pid that doesn't exist
        ops = OwnProcessSet(psutil_module=fake, root_pid=999)

        usage = ops.measure()
        assert usage.cpu_core_pct == 0.0
        assert usage.rss_bytes == 0
        assert usage.process_count == 0

    def test_name_method_error_skips_process(self) -> None:
        """If name() raises during process_iter scan, skip that process."""
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
        )
        broken = FakeProcess(
            pid=99,
            _create_time=1000.0,
            _raise_on={"name": AccessDenied(pid=99)},
        )
        fake = FakePsutil(root=root, all_processes=[broken])
        ops = OwnProcessSet(
            own_process_names=("ollama",),
            psutil_module=fake,
            root_pid=1,
        )

        ops.prime()
        usage = ops.measure()
        # broken process is skipped during name scan
        assert usage.process_count == 1

    def test_process_iter_error_still_measures_tree(self) -> None:
        """If process_iter itself raises, tree-discovered processes work."""
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0],
            _rss=4096,
        )

        class BrokenIterPsutil(FakePsutil):
            def process_iter(self, attrs: Sequence[str] | None = None) -> Iterator[FakeProcess]:
                raise self.Error("iter failed")

        fake = BrokenIterPsutil(root=root)
        ops = OwnProcessSet(
            own_process_names=("ollama",),
            psutil_module=fake,
            root_pid=1,
        )

        ops.prime()
        usage = ops.measure()
        assert usage.process_count == 1
        assert usage.cpu_core_pct == 10.0


# ---------------------------------------------------------------------------
# Cache hygiene
# ---------------------------------------------------------------------------


class TestCacheHygiene:
    def test_cache_does_not_grow_after_process_disappears(self) -> None:
        child = FakeProcess(
            pid=2,
            _create_time=1000.0,
            _cpu_values=[0.0, 5.0, 5.0],
            _rss=1024,
        )
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, 10.0, 10.0, 10.0, 10.0],
            _rss=4096,
            _children=[child],
        )
        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        ops.measure()
        cache_size_with_child = ops.cache_size

        # Child disappears
        root._children.clear()
        ops.measure()
        ops.measure()
        assert ops.cache_size <= cache_size_with_child
        assert ops.cache_size == 1  # only root


# ---------------------------------------------------------------------------
# Property-based tests
# ---------------------------------------------------------------------------


class TestOwnProcessSetProperties:
    @hyp_settings(derandomize=True, deadline=None)
    @given(
        n_children=st.integers(min_value=0, max_value=10),
        cpu_values=st.lists(
            st.floats(min_value=0.0, max_value=400.0),
            min_size=1,
            max_size=5,
        ),
        rss_values=st.lists(
            st.integers(min_value=0, max_value=2**30),
            min_size=1,
            max_size=11,
        ),
    )
    def test_sums_match_distinct_measurable_processes(
        self,
        n_children: int,
        cpu_values: list[float],
        rss_values: list[int],
    ) -> None:
        # Build a tree: root + n_children
        all_procs: list[FakeProcess] = []
        children: list[FakeProcess] = []
        for i in range(n_children):
            rss = rss_values[i % len(rss_values)]
            cpu = cpu_values[i % len(cpu_values)]
            child = FakeProcess(
                pid=10 + i,
                _create_time=1000.0 + i,
                _cpu_values=[0.0, cpu],
                _rss=rss,
            )
            children.append(child)
            all_procs.append(child)

        root_cpu = cpu_values[0]
        root_rss = rss_values[0]
        root = FakeProcess(
            pid=1,
            _create_time=1000.0,
            _cpu_values=[0.0, root_cpu],
            _rss=root_rss,
            _children=children,
        )
        all_procs.insert(0, root)

        fake = FakePsutil(root=root)
        ops = OwnProcessSet(psutil_module=fake, root_pid=1)

        ops.prime()
        usage = ops.measure()

        expected_cpu = sum(cpu_values[i % len(cpu_values)] for i in range(n_children)) + root_cpu
        expected_rss = sum(rss_values[i % len(rss_values)] for i in range(n_children)) + root_rss

        assert math.isclose(usage.cpu_core_pct, expected_cpu, abs_tol=1e-9)
        assert usage.rss_bytes == expected_rss
        assert usage.process_count + usage.failed_count == 1 + n_children


# ---------------------------------------------------------------------------
# Live tests (opt-in, skipped by default)
# ---------------------------------------------------------------------------


@pytest.mark.live
class TestLive:
    def test_current_process_measurable(self) -> None:
        """Real psutil, current process only: measure returns valid data."""
        import psutil

        ops = OwnProcessSet(psutil_module=psutil)

        ops.prime()
        usage = ops.measure()
        assert usage.process_count >= 1
        assert usage.rss_bytes > 0
        assert usage.cpu_core_pct >= 0.0

    def test_child_discovery(self) -> None:
        """Start a real child process and verify it appears in measure()."""
        import psutil

        ops = OwnProcessSet(psutil_module=psutil)
        ops.prime()
        u_before = ops.measure()

        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
        try:
            # Give the child a moment to start
            time.sleep(0.5)
            u_after = ops.measure()
            assert u_after.process_count >= u_before.process_count + 1
        finally:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)
