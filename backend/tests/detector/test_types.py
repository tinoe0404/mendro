"""Tests for detector types in backend/src/mendro/detector/types.py."""

import pytest
from pydantic import ValidationError

from mendro.detector.types import (
    Detection,
    DetectionLevel,
    DetectionMode,
    DetectionSource,
    EventType,
    IncidentEvent,
)


class TestDetectionLevel:
    def test_integer_values(self) -> None:
        assert int(DetectionLevel.NORMAL) == 0
        assert int(DetectionLevel.LOWER) == 1
        assert int(DetectionLevel.UPPER) == 2

    def test_ordering(self) -> None:
        assert DetectionLevel.NORMAL < DetectionLevel.LOWER < DetectionLevel.UPPER
        assert DetectionLevel.UPPER > DetectionLevel.LOWER > DetectionLevel.NORMAL
        assert DetectionLevel.NORMAL <= DetectionLevel.NORMAL
        assert DetectionLevel.UPPER >= DetectionLevel.UPPER

    def test_max_levels(self) -> None:
        assert max(DetectionLevel.NORMAL, DetectionLevel.NORMAL) == DetectionLevel.NORMAL
        assert max(DetectionLevel.NORMAL, DetectionLevel.LOWER) == DetectionLevel.LOWER
        assert max(DetectionLevel.NORMAL, DetectionLevel.UPPER) == DetectionLevel.UPPER
        assert max(DetectionLevel.LOWER, DetectionLevel.UPPER) == DetectionLevel.UPPER
        assert max(DetectionLevel.UPPER, DetectionLevel.LOWER) == DetectionLevel.UPPER


class TestEnums:
    def test_detection_modes(self) -> None:
        assert DetectionMode.COLD_START.value == "cold_start"
        assert DetectionMode.MODEL.value == "model"
        assert str(DetectionMode.COLD_START) == "cold_start"

    def test_detection_sources(self) -> None:
        assert DetectionSource.NONE.value == "none"
        assert DetectionSource.MODEL.value == "model"
        assert DetectionSource.LIMIT.value == "limit"
        assert str(DetectionSource.NONE) == "none"

    def test_event_types(self) -> None:
        assert EventType.OPENED.value == "opened"
        assert EventType.READY_FOR_PLANNING.value == "ready_for_planning"
        assert EventType.CLEARED.value == "cleared"
        assert str(EventType.OPENED) == "opened"


class TestIncidentEvent:
    def test_valid_incident_event(self) -> None:
        event = IncidentEvent(
            type=EventType.OPENED,
            seq=1,
            timestamp=100.0,
        )
        assert event.type == EventType.OPENED
        assert event.seq == 1
        assert event.timestamp == 100.0

    def test_is_frozen(self) -> None:
        event = IncidentEvent(type=EventType.OPENED, seq=1, timestamp=100.0)
        with pytest.raises(ValidationError):
            event.seq = 2  # type: ignore[misc]

    @pytest.mark.parametrize("bad_seq", [0, -1, -10])
    def test_rejects_seq_less_than_one(self, bad_seq: int) -> None:
        with pytest.raises(ValidationError, match="seq must be at least 1"):
            IncidentEvent(type=EventType.OPENED, seq=bad_seq, timestamp=100.0)

    @pytest.mark.parametrize("bad_ts", [float("nan"), float("inf"), float("-inf")])
    def test_rejects_non_finite_timestamp(self, bad_ts: float) -> None:
        with pytest.raises(ValidationError, match="timestamp must be a finite number"):
            IncidentEvent(type=EventType.OPENED, seq=1, timestamp=bad_ts)


class TestDetection:
    def test_valid_cold_start_detection(self) -> None:
        d = Detection(
            timestamp=100.0,
            score=None,
            level=DetectionLevel.NORMAL,
            source=DetectionSource.NONE,
            mode=DetectionMode.COLD_START,
            events=(),
            incident_open=False,
        )
        assert d.timestamp == 100.0
        assert d.score is None
        assert d.level == DetectionLevel.NORMAL
        assert d.source == DetectionSource.NONE
        assert d.mode == DetectionMode.COLD_START
        assert d.events == ()
        assert d.incident_open is False

    def test_valid_model_detection(self) -> None:
        event = IncidentEvent(type=EventType.OPENED, seq=1, timestamp=105.0)
        d = Detection(
            timestamp=105.0,
            score=0.75,
            level=DetectionLevel.LOWER,
            source=DetectionSource.MODEL,
            mode=DetectionMode.MODEL,
            events=(event,),
            incident_open=True,
        )
        assert d.score == 0.75
        assert d.level == DetectionLevel.LOWER
        assert d.source == DetectionSource.MODEL
        assert d.mode == DetectionMode.MODEL
        assert len(d.events) == 1

    def test_valid_limit_detection(self) -> None:
        d = Detection(
            timestamp=110.0,
            score=0.45,
            level=DetectionLevel.UPPER,
            source=DetectionSource.LIMIT,
            mode=DetectionMode.MODEL,
            events=(),
            incident_open=True,
        )
        assert d.level == DetectionLevel.UPPER
        assert d.source == DetectionSource.LIMIT

    def test_is_frozen(self) -> None:
        d = Detection(
            timestamp=100.0,
            score=None,
            level=DetectionLevel.NORMAL,
            source=DetectionSource.NONE,
            mode=DetectionMode.COLD_START,
            events=(),
            incident_open=False,
        )
        with pytest.raises(ValidationError):
            d.incident_open = True  # type: ignore[misc]

    @pytest.mark.parametrize("bad_ts", [float("nan"), float("inf"), float("-inf")])
    def test_rejects_non_finite_timestamp(self, bad_ts: float) -> None:
        with pytest.raises(ValidationError, match="timestamp must be a finite number"):
            Detection(
                timestamp=bad_ts,
                score=None,
                level=DetectionLevel.NORMAL,
                source=DetectionSource.NONE,
                mode=DetectionMode.COLD_START,
                events=(),
                incident_open=False,
            )

    @pytest.mark.parametrize("bad_score", [float("nan"), float("inf"), float("-inf")])
    def test_rejects_non_finite_score(self, bad_score: float) -> None:
        with pytest.raises(ValidationError, match="score must be a finite number"):
            Detection(
                timestamp=100.0,
                score=bad_score,
                level=DetectionLevel.NORMAL,
                source=DetectionSource.NONE,
                mode=DetectionMode.MODEL,
                events=(),
                incident_open=False,
            )

    def test_cold_start_requires_score_none(self) -> None:
        with pytest.raises(ValidationError, match="mode COLD_START requires score to be None"):
            Detection(
                timestamp=100.0,
                score=0.5,
                level=DetectionLevel.NORMAL,
                source=DetectionSource.NONE,
                mode=DetectionMode.COLD_START,
                events=(),
                incident_open=False,
            )

    def test_model_mode_requires_score(self) -> None:
        with pytest.raises(ValidationError, match="mode MODEL requires a finite score"):
            Detection(
                timestamp=100.0,
                score=None,
                level=DetectionLevel.NORMAL,
                source=DetectionSource.NONE,
                mode=DetectionMode.MODEL,
                events=(),
                incident_open=False,
            )

    def test_normal_level_requires_source_none(self) -> None:
        with pytest.raises(
            ValidationError,
            match="level NORMAL requires source NONE",
        ):
            Detection(
                timestamp=100.0,
                score=0.1,
                level=DetectionLevel.NORMAL,
                source=DetectionSource.MODEL,
                mode=DetectionMode.MODEL,
                events=(),
                incident_open=False,
            )

    @pytest.mark.parametrize(
        "level",
        [DetectionLevel.LOWER, DetectionLevel.UPPER],
    )
    def test_above_normal_level_rejects_source_none(self, level: DetectionLevel) -> None:
        with pytest.raises(
            ValidationError,
            match="level above NORMAL requires source MODEL or LIMIT",
        ):
            Detection(
                timestamp=100.0,
                score=0.9,
                level=level,
                source=DetectionSource.NONE,
                mode=DetectionMode.MODEL,
                events=(),
                incident_open=True,
            )
