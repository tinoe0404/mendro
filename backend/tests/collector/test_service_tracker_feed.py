from __future__ import annotations

import logging

import pytest

from mendro.collector.collector import Collector
from mendro.collector.fakes import FakeFlags, FakeReader, InMemorySampleStore, make_reading
from mendro.collector.service import CollectorService
from mendro.config.settings import CollectorSettings
from mendro.models.clock import FakeClock


class RecordingFeed:
    def __init__(self) -> None:
        self.calls = 0
        self.fail_next = False

    def sample_once(self) -> None:
        self.calls += 1
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("boom")


def _settings() -> CollectorSettings:
    return CollectorSettings(
        interval_s=5.0,
        growth_window_s=60.0,
        retention_days=14,
        prune_interval_s=3600.0,
    )


def _service(
    *, feed: RecordingFeed | None = None
) -> tuple[CollectorService, FakeClock, RecordingFeed | None]:
    clock = FakeClock(1000.0)
    reader = FakeReader([make_reading() for _ in range(20)])
    collector = Collector.from_settings(_settings(), reader, clock, FakeFlags())
    store = InMemorySampleStore()
    svc = CollectorService(
        collector=collector,
        store=store,
        clock=clock,
        settings=_settings(),
        tracker_feed=feed,
    )
    return svc, clock, feed


def test_tracker_feed_called_on_collector_cadence() -> None:
    feed = RecordingFeed()
    svc, clock, _ = _service(feed=feed)

    assert svc.tick() is None  # warm-up
    assert feed.calls == 0

    clock.advance(5.0)
    assert svc.tick() is not None
    assert feed.calls == 1

    clock.advance(5.0)
    assert svc.tick() is not None
    assert feed.calls == 2


def test_tracker_feed_failure_does_not_crash_collector_loop(
    caplog: pytest.LogCaptureFixture,
) -> None:
    feed = RecordingFeed()
    svc, clock, _ = _service(feed=feed)
    svc.tick()  # warm-up

    feed.fail_next = True
    clock.advance(5.0)
    with caplog.at_level(logging.WARNING):
        sample = svc.tick()  # must not raise
    assert sample is not None
    assert feed.calls == 1

    clock.advance(5.0)
    sample2 = svc.tick()
    assert sample2 is not None
    assert feed.calls == 2
