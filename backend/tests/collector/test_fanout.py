"""Tests for FanOutExporter."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import settings as h_settings
from hypothesis import strategies as st

from mendro.collector.fakes import make_sample
from mendro.collector.fanout import FanOutExporter
from mendro.collector.ports import ExportError, SampleExporter
from mendro.models.core import Sample


class ScriptedExporter:
    """Test exporter that records calls and can be scripted to fail."""

    def __init__(self, name: str, fail_exc: Exception | BaseException | None = None) -> None:
        self.name = name
        self.fail_exc = fail_exc
        self.exported: list[Sample] = []

    def export(self, sample: Sample) -> None:
        self.exported.append(sample)
        if self.fail_exc is not None:
            raise self.fail_exc


class TestFanOutExporter:
    def test_implements_sample_exporter_protocol(self) -> None:
        child = ScriptedExporter("child1")
        exporter = FanOutExporter([child])
        assert isinstance(exporter, SampleExporter)
        assert exporter.exporters == (child,)

    def test_empty_sequence_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="exporters sequence cannot be empty"):
            FanOutExporter([])

    def test_calls_children_in_order_with_same_sample(self) -> None:
        child1 = ScriptedExporter("child1")
        child2 = ScriptedExporter("child2")
        child3 = ScriptedExporter("child3")
        fanout = FanOutExporter([child1, child2, child3])

        sample = make_sample(timestamp=123.45)
        fanout.export(sample)

        assert child1.exported == [sample]
        assert child2.exported == [sample]
        assert child3.exported == [sample]

    def test_one_failing_child_runs_all_and_raises_export_error(self) -> None:
        child1 = ScriptedExporter("child1", fail_exc=RuntimeError("connection dropped"))
        child2 = ScriptedExporter("child2")
        child3 = ScriptedExporter("child3")
        fanout = FanOutExporter([child1, child2, child3])

        sample = make_sample(timestamp=100.0)
        with pytest.raises(ExportError) as exc_info:
            fanout.export(sample)

        # Child 2 and Child 3 still ran
        assert child1.exported == [sample]
        assert child2.exported == [sample]
        assert child3.exported == [sample]

        # ExportError details
        err = exc_info.value
        assert "ScriptedExporter: RuntimeError: connection dropped" in str(err)
        assert err.__cause__ is child1.fail_exc

    def test_multiple_failing_children_names_all_in_message(self) -> None:
        err1 = ValueError("invalid payload")
        err2 = OSError("disk full")
        child1 = ScriptedExporter("child1", fail_exc=err1)
        child2 = ScriptedExporter("child2", fail_exc=err2)
        child3 = ScriptedExporter("child3")
        fanout = FanOutExporter([child1, child2, child3])

        sample = make_sample(timestamp=100.0)
        with pytest.raises(ExportError) as exc_info:
            fanout.export(sample)

        assert child1.exported == [sample]
        assert child2.exported == [sample]
        assert child3.exported == [sample]

        err = exc_info.value
        assert "ScriptedExporter: ValueError: invalid payload" in str(err)
        assert "ScriptedExporter: OSError: disk full" in str(err)
        assert err.__cause__ is err1

    def test_all_children_succeed_returns_none(self) -> None:
        child1 = ScriptedExporter("child1")
        child2 = ScriptedExporter("child2")
        fanout = FanOutExporter([child1, child2])

        sample = make_sample(timestamp=100.0)
        fanout.export(sample)
        assert child1.exported == [sample]
        assert child2.exported == [sample]

    def test_keyboard_interrupt_propagates_and_aborts_later_children(self) -> None:
        child1 = ScriptedExporter("child1", fail_exc=KeyboardInterrupt())
        child2 = ScriptedExporter("child2")
        fanout = FanOutExporter([child1, child2])

        sample = make_sample(timestamp=100.0)
        with pytest.raises(KeyboardInterrupt):
            fanout.export(sample)

        assert child1.exported == [sample]
        assert child2.exported == []  # child2 did NOT run

    def test_system_exit_propagates_and_aborts_later_children(self) -> None:
        child1 = ScriptedExporter("child1", fail_exc=SystemExit(1))
        child2 = ScriptedExporter("child2")
        fanout = FanOutExporter([child1, child2])

        sample = make_sample(timestamp=100.0)
        with pytest.raises(SystemExit):
            fanout.export(sample)

        assert child1.exported == [sample]
        assert child2.exported == []  # child2 did NOT run

    @h_settings(derandomize=True, deadline=None)
    @given(
        failure_pattern=st.lists(st.booleans(), min_size=1, max_size=8),
    )
    def test_property_any_failure_pattern_calls_every_child_exactly_once(
        self, failure_pattern: list[bool]
    ) -> None:
        children: list[ScriptedExporter] = []
        for i, should_fail in enumerate(failure_pattern):
            exc = RuntimeError(f"fail_{i}") if should_fail else None
            children.append(ScriptedExporter(f"child_{i}", fail_exc=exc))

        fanout = FanOutExporter(children)
        sample = make_sample(timestamp=100.0)

        any_failed = any(failure_pattern)
        if any_failed:
            with pytest.raises(ExportError) as exc_info:
                fanout.export(sample)

            # Every child was still called
            for child in children:
                assert len(child.exported) == 1
                assert child.exported[0] == sample

            # Message names every failing child
            for i, should_fail in enumerate(failure_pattern):
                if should_fail:
                    assert f"fail_{i}" in str(exc_info.value)
        else:
            fanout.export(sample)
            for child in children:
                assert len(child.exported) == 1
                assert child.exported[0] == sample
