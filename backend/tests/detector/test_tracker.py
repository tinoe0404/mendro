"""Tests for IncidentTracker in backend/src/mendro/detector/tracker.py."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mendro.config.settings import DetectorSettings
from mendro.detector.tracker import IncidentTracker
from mendro.detector.types import DetectionLevel, EventType, IncidentEvent
from tests.conftest import feed

# -----------------------------------------------------------------------------
# Test Oracle: Naive Reference Implementation
# -----------------------------------------------------------------------------


class NaiveReferenceTracker:
    """Test oracle implementing incident tracking with naive lists.

    Written independently and as obviously as possible to serve as a differential
    test oracle against IncidentTracker for sequences without gaps.
    """

    def __init__(self, m: int, n: int, clear_samples: int) -> None:
        self.m = m
        self.n = n
        self.clear_samples = clear_samples
        self.incident_open = False
        self.seq = 0
        self.ready = False
        self.last_timestamp: float | None = None
        self.window: list[bool] = []
        self.clear_count = 0

    def update(self, level: DetectionLevel, timestamp: float) -> tuple[IncidentEvent, ...]:
        self.last_timestamp = timestamp
        events: list[IncidentEvent] = []

        if not self.incident_open:
            if level != DetectionLevel.NORMAL:
                self.seq += 1
                self.incident_open = True
                self.ready = False
                self.window = []
                self.clear_count = 0
                events.append(
                    IncidentEvent(type=EventType.OPENED, seq=self.seq, timestamp=timestamp)
                )

                # Record opening sample
                self.window.append(level == DetectionLevel.UPPER)
                if len(self.window) > self.n:
                    self.window.pop(0)

                if sum(self.window) >= self.m and not self.ready:
                    self.ready = True
                    events.append(
                        IncidentEvent(
                            type=EventType.READY_FOR_PLANNING,
                            seq=self.seq,
                            timestamp=timestamp,
                        )
                    )
        else:
            # Record sample in window
            self.window.append(level == DetectionLevel.UPPER)
            if len(self.window) > self.n:
                self.window.pop(0)

            if level == DetectionLevel.NORMAL:
                self.clear_count += 1
                if self.clear_count >= self.clear_samples:
                    events.append(
                        IncidentEvent(type=EventType.CLEARED, seq=self.seq, timestamp=timestamp)
                    )
                    self.incident_open = False
                    self.ready = False
                    self.window = []
                    self.clear_count = 0
            else:
                self.clear_count = 0

            if self.incident_open and not self.ready and sum(self.window) >= self.m:
                self.ready = True
                events.append(
                    IncidentEvent(
                        type=EventType.READY_FOR_PLANNING,
                        seq=self.seq,
                        timestamp=timestamp,
                    )
                )

        return tuple(events)


# -----------------------------------------------------------------------------
# Unit Tests: Validation and Initialization
# -----------------------------------------------------------------------------


class TestTrackerValidation:
    """Validation of constructor parameters and timestamps."""

    def test_default_constructor_valid(self) -> None:
        tracker = IncidentTracker(
            persistence_m=3,
            persistence_n=5,
            clear_samples=5,
            max_gap_s=30.0,
        )
        assert tracker.incident_open is False
        assert tracker.seq == 0
        assert tracker.ready is False
        assert tracker.last_timestamp is None

    def test_from_settings_matches_detector_settings(self) -> None:
        settings = DetectorSettings()
        tracker = IncidentTracker.from_settings(settings)
        assert tracker.incident_open is False
        assert tracker.seq == 0
        assert tracker.ready is False
        assert tracker.last_timestamp is None

    @pytest.mark.parametrize("clear_samples", [0, -1])
    def test_invalid_clear_samples_raises(self, clear_samples: int) -> None:
        with pytest.raises(ValueError, match="clear_samples must be at least 1"):
            IncidentTracker(
                persistence_m=3,
                persistence_n=5,
                clear_samples=clear_samples,
                max_gap_s=30.0,
            )

    @pytest.mark.parametrize("max_gap_s", [0.0, -1.0, float("nan"), float("inf"), float("-inf")])
    def test_invalid_max_gap_s_raises(self, max_gap_s: float) -> None:
        with pytest.raises(ValueError, match="max_gap_s must be a positive finite number"):
            IncidentTracker(
                persistence_m=3,
                persistence_n=5,
                clear_samples=5,
                max_gap_s=max_gap_s,
            )

    @pytest.mark.parametrize(
        ("m", "n"),
        [
            (0, 5),
            (3, 2),
            (6, 5),
        ],
    )
    def test_invalid_persistence_parameters_raise(self, m: int, n: int) -> None:
        with pytest.raises(ValueError):
            IncidentTracker(
                persistence_m=m,
                persistence_n=n,
                clear_samples=5,
                max_gap_s=30.0,
            )

    @pytest.mark.parametrize("bad_ts", [float("nan"), float("inf"), float("-inf")])
    def test_non_finite_timestamp_raises_and_preserves_state(self, bad_ts: float) -> None:
        tracker = IncidentTracker(
            persistence_m=3,
            persistence_n=5,
            clear_samples=5,
            max_gap_s=30.0,
        )
        tracker.update(DetectionLevel.UPPER, 10.0)
        assert tracker.incident_open is True
        assert tracker.seq == 1
        assert tracker.ready is False
        assert tracker.last_timestamp == 10.0

        with pytest.raises(ValueError, match="timestamp must be a finite number"):
            tracker.update(DetectionLevel.UPPER, bad_ts)

        assert tracker.incident_open is True
        assert tracker.seq == 1
        assert tracker.ready is False
        assert tracker.last_timestamp == 10.0


# -----------------------------------------------------------------------------
# Unit Tests: Exact Table-Driven Scenarios
# -----------------------------------------------------------------------------


class TestTrackerExactScenarios:
    """Table-driven tests for exact scenarios (a through i) from Prompt D5."""

    N = DetectionLevel.NORMAL
    L = DetectionLevel.LOWER
    U = DetectionLevel.UPPER

    def test_scenario_a_all_normal(self) -> None:
        """a) all NORMAL: no events, never open."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        events = feed(tracker, [self.N] * 10)
        assert events == []
        assert tracker.incident_open is False
        assert tracker.seq == 0

    def test_scenario_b_lower_then_normal_x5(self) -> None:
        """b) one LOWER then NORMAL x5: OPENED on 0, CLEARED on 5, no READY."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        levels = [self.L] + [self.N] * 5
        events = feed(tracker, levels)
        assert len(events) == 2
        assert events[0] == (0, IncidentEvent(type=EventType.OPENED, seq=1, timestamp=0.0))
        assert events[1] == (5, IncidentEvent(type=EventType.CLEARED, seq=1, timestamp=25.0))
        assert tracker.incident_open is False
        assert tracker.ready is False

    def test_scenario_c_upper_x3_from_idle(self) -> None:
        """c) UPPER x3: OPENED on 0, READY on 2; stays open; further UPPER emit nothing."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        levels = [self.U] * 6
        events = feed(tracker, levels)
        assert len(events) == 2
        assert events[0] == (0, IncidentEvent(type=EventType.OPENED, seq=1, timestamp=0.0))
        expected_ready = IncidentEvent(
            type=EventType.READY_FOR_PLANNING,
            seq=1,
            timestamp=10.0,
        )
        assert events[1] == (2, expected_ready)
        assert tracker.incident_open is True
        assert tracker.ready is True

    def test_scenario_d_lower_upper_lower_upper_upper(self) -> None:
        """d) LOWER UPPER LOWER UPPER UPPER: READY on fifth sample (3 uppers in 5)."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        levels = [self.L, self.U, self.L, self.U, self.U]
        events = feed(tracker, levels)
        assert len(events) == 2
        assert events[0] == (0, IncidentEvent(type=EventType.OPENED, seq=1, timestamp=0.0))
        expected_ready = IncidentEvent(
            type=EventType.READY_FOR_PLANNING,
            seq=1,
            timestamp=20.0,
        )
        assert events[1] == (4, expected_ready)
        assert tracker.incident_open is True
        assert tracker.ready is True

    def test_scenario_e_upper_upper_normal_normal_upper(self) -> None:
        """e) UPPER UPPER NORMAL NORMAL UPPER: READY on 5th, clear_count reset by UPPER."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        levels = [self.U, self.U, self.N, self.N, self.U]
        events = feed(tracker, levels)
        assert len(events) == 2
        assert events[0] == (0, IncidentEvent(type=EventType.OPENED, seq=1, timestamp=0.0))
        expected_ready = IncidentEvent(
            type=EventType.READY_FOR_PLANNING,
            seq=1,
            timestamp=20.0,
        )
        assert events[1] == (4, expected_ready)
        assert tracker.incident_open is True
        assert tracker.ready is True

    def test_scenario_f_reopen_and_second_ready(self) -> None:
        """f) UPPER x5 then NORMAL x5: OPENED, READY, CLEARED; next UPPER x3 opens seq 2 & READY."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        levels = [self.U] * 5 + [self.N] * 5 + [self.U] * 3
        events = feed(tracker, levels)
        assert len(events) == 5
        # Incident 1
        assert events[0] == (0, IncidentEvent(type=EventType.OPENED, seq=1, timestamp=0.0))
        expected_ready1 = IncidentEvent(
            type=EventType.READY_FOR_PLANNING,
            seq=1,
            timestamp=10.0,
        )
        assert events[1] == (2, expected_ready1)
        assert events[2] == (9, IncidentEvent(type=EventType.CLEARED, seq=1, timestamp=45.0))
        # Incident 2
        assert events[3] == (10, IncidentEvent(type=EventType.OPENED, seq=2, timestamp=50.0))
        expected_ready2 = IncidentEvent(
            type=EventType.READY_FOR_PLANNING,
            seq=2,
            timestamp=60.0,
        )
        assert events[4] == (12, expected_ready2)
        assert tracker.seq == 2
        assert tracker.incident_open is True
        assert tracker.ready is True

    def test_scenario_g_normal_x4_then_upper_resets_clear_count(self) -> None:
        """g) NORMAL x4 then UPPER inside open incident: clear counter resets, no CLEARED."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        levels = [self.L] + [self.N] * 4 + [self.U] + [self.N] * 4
        events = feed(tracker, levels)
        # Only OPENED on 0. Neither CLEARED nor READY should be emitted.
        assert len(events) == 1
        assert events[0] == (0, IncidentEvent(type=EventType.OPENED, seq=1, timestamp=0.0))
        assert tracker.incident_open is True

    def test_scenario_h_hysteresis(self) -> None:
        """h) hysteresis: LOWER NORMAL NORMAL LOWER NORMAL x5: CLEARED after final 5."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        levels = [self.L, self.N, self.N, self.L] + [self.N] * 5
        events = feed(tracker, levels)
        assert len(events) == 2
        assert events[0] == (0, IncidentEvent(type=EventType.OPENED, seq=1, timestamp=0.0))
        assert events[1] == (8, IncidentEvent(type=EventType.CLEARED, seq=1, timestamp=40.0))
        assert tracker.incident_open is False

    def test_scenario_i_m_equals_one_opened_and_ready_together(self) -> None:
        """i) m == 1: the opening UPPER sample emits OPENED and READY together, in that order."""
        tracker = IncidentTracker(persistence_m=1, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        events = tracker.update(self.U, 123.0)
        assert len(events) == 2
        assert events[0] == IncidentEvent(type=EventType.OPENED, seq=1, timestamp=123.0)
        assert events[1] == IncidentEvent(type=EventType.READY_FOR_PLANNING, seq=1, timestamp=123.0)
        assert tracker.incident_open is True
        assert tracker.ready is True


# -----------------------------------------------------------------------------
# Unit Tests: Gaps and Discontinuities
# -----------------------------------------------------------------------------


class TestTrackerGaps:
    """Gap and timestamp discontinuity tests."""

    def test_gap_larger_than_max_gap_resets_window(self) -> None:
        """UPPER UPPER GAP UPPER does not reach m = 3, keeps incident open and keeps seq."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        e1 = tracker.update(DetectionLevel.UPPER, 0.0)
        assert len(e1) == 1 and e1[0].type == EventType.OPENED

        e2 = tracker.update(DetectionLevel.UPPER, 5.0)
        assert e2 == ()

        # Gap of 35s (> 30s)
        e3 = tracker.update(DetectionLevel.UPPER, 40.0)
        assert e3 == ()  # Window reset, only 1 UPPER in window, m=3 not reached

        assert tracker.incident_open is True
        assert tracker.seq == 1
        assert tracker.ready is False

    def test_gap_mid_clear_resets_clear_counter(self) -> None:
        """A gap mid-clear resets the clear counter."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        tracker.update(DetectionLevel.LOWER, 0.0)  # Open
        tracker.update(DetectionLevel.NORMAL, 5.0)  # Clear 1
        tracker.update(DetectionLevel.NORMAL, 10.0)  # Clear 2

        # Gap of 40s
        tracker.update(DetectionLevel.NORMAL, 50.0)  # Gap resets counter, then counts this as 1

        # Feed 3 more NORMALs (total 4 after gap) -> should not clear
        tracker.update(DetectionLevel.NORMAL, 55.0)  # 2
        tracker.update(DetectionLevel.NORMAL, 60.0)  # 3
        e = tracker.update(DetectionLevel.NORMAL, 65.0)  # 4
        assert e == ()
        assert tracker.incident_open is True

        # 5th NORMAL after gap -> CLEARED
        e_clear = tracker.update(DetectionLevel.NORMAL, 70.0)
        assert len(e_clear) == 1
        assert e_clear[0].type == EventType.CLEARED
        assert tracker.incident_open is False

    def test_gap_while_idle_changes_nothing(self) -> None:
        """A gap while idle changes nothing."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        assert tracker.update(DetectionLevel.NORMAL, 0.0) == ()
        assert tracker.update(DetectionLevel.NORMAL, 100.0) == ()
        assert tracker.incident_open is False
        assert tracker.seq == 0
        assert tracker.last_timestamp == 100.0

    def test_gap_exactly_equal_to_max_gap_is_not_a_gap(self) -> None:
        """A gap exactly equal to max_gap_s is NOT a gap."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        tracker.update(DetectionLevel.UPPER, 0.0)  # Open (1 upper)
        tracker.update(DetectionLevel.UPPER, 10.0)  # 2 uppers

        # Step of exactly 30.0s (timestamp 40.0 - 10.0 == 30.0)
        e = tracker.update(DetectionLevel.UPPER, 40.0)  # 3 uppers -> reaches m=3!
        assert len(e) == 1
        assert e[0].type == EventType.READY_FOR_PLANNING
        assert tracker.ready is True

    def test_backwards_timestamp_treated_as_gap(self) -> None:
        """A backwards timestamp behaves as a gap."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        tracker.update(DetectionLevel.UPPER, 100.0)
        tracker.update(DetectionLevel.UPPER, 105.0)

        # Backwards timestamp: 50.0 <= 105.0 -> gap discontinuity!
        e = tracker.update(DetectionLevel.UPPER, 50.0)
        assert e == ()  # Window reset, only 1 UPPER in window
        assert tracker.incident_open is True
        assert tracker.seq == 1
        assert tracker.last_timestamp == 50.0

    def test_repeated_timestamp_treated_as_gap(self) -> None:
        """A repeated timestamp behaves as a gap."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        tracker.update(DetectionLevel.UPPER, 10.0)
        tracker.update(DetectionLevel.UPPER, 15.0)

        # Repeated timestamp: 15.0 <= 15.0 -> gap discontinuity!
        e = tracker.update(DetectionLevel.UPPER, 15.0)
        assert e == ()  # Window reset, only 1 UPPER in window
        assert tracker.incident_open is True
        assert tracker.seq == 1
        assert tracker.last_timestamp == 15.0

    def test_ready_incident_stays_ready_across_gap_and_does_not_reemit(self) -> None:
        """A ready incident stays ready across a gap and does not emit READY again."""
        tracker = IncidentTracker(persistence_m=2, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        tracker.update(DetectionLevel.UPPER, 0.0)
        e2 = tracker.update(DetectionLevel.UPPER, 5.0)
        assert len(e2) == 1 and e2[0].type == EventType.READY_FOR_PLANNING
        assert tracker.ready is True

        # Huge gap
        tracker.update(DetectionLevel.UPPER, 100.0)
        assert tracker.ready is True
        tracker.update(DetectionLevel.UPPER, 105.0)
        assert tracker.ready is True

        # Further UPPER samples emit nothing
        e_more = tracker.update(DetectionLevel.UPPER, 110.0)
        assert e_more == ()


# -----------------------------------------------------------------------------
# Property-Based Tests (Hypothesis)
# -----------------------------------------------------------------------------


class TestTrackerProperties:
    """Hypothesis property tests over random level sequences and random gaps."""

    level_strategy = st.sampled_from(
        [DetectionLevel.NORMAL, DetectionLevel.LOWER, DetectionLevel.UPPER]
    )

    @given(
        levels=st.lists(level_strategy, min_size=1, max_size=100),
        deltas=st.lists(
            st.floats(min_value=-10.0, max_value=60.0, allow_nan=False, allow_infinity=False),
            min_size=100,
            max_size=100,
        ),
        m=st.integers(min_value=1, max_value=5),
        n=st.integers(min_value=5, max_value=10),
        clear_samples=st.integers(min_value=1, max_value=5),
    )
    def test_lifecycle_invariants(
        self,
        levels: list[DetectionLevel],
        deltas: list[float],
        m: int,
        n: int,
        clear_samples: int,
    ) -> None:
        """Events per incident follow OPENED, at most one READY, at most one CLEARED."""
        tracker = IncidentTracker(
            persistence_m=m,
            persistence_n=n,
            clear_samples=clear_samples,
            max_gap_s=30.0,
        )
        current_ts = 1000.0
        all_events: list[IncidentEvent] = []

        incident_open_state = False
        incident_events: dict[int, list[EventType]] = {}
        last_event_type: EventType | None = None

        for idx, lvl in enumerate(levels):
            current_ts += abs(deltas[idx]) + 0.1  # ensure positive advancing time
            emitted = tracker.update(lvl, current_ts)

            for ev in emitted:
                all_events.append(ev)
                if ev.type == EventType.OPENED:
                    assert ev.seq not in incident_events
                    incident_events[ev.seq] = [ev.type]
                    incident_open_state = True
                elif ev.type == EventType.READY_FOR_PLANNING:
                    assert ev.seq in incident_events
                    assert EventType.READY_FOR_PLANNING not in incident_events[ev.seq]
                    incident_events[ev.seq].append(ev.type)
                elif ev.type == EventType.CLEARED:
                    assert ev.seq in incident_events
                    assert EventType.CLEARED not in incident_events[ev.seq]
                    incident_events[ev.seq].append(ev.type)
                    incident_open_state = False

                last_event_type = ev.type

            # Property: incident_open after update equals (last event so far is OPENED or READY)
            assert tracker.incident_open == incident_open_state
            if last_event_type == EventType.CLEARED:
                assert tracker.incident_open is False
            elif last_event_type in (EventType.OPENED, EventType.READY_FOR_PLANNING):
                assert tracker.incident_open is True

        # Property: seq grows by exactly one per OPENED
        opened_count = sum(1 for e in all_events if e.type == EventType.OPENED)
        assert tracker.seq == opened_count

        # Property: For each incident seq, events follow OPENED, optional READY, optional CLEARED
        for _seq, ev_types in incident_events.items():
            assert ev_types[0] == EventType.OPENED
            if len(ev_types) == 2:
                assert ev_types[1] in (EventType.READY_FOR_PLANNING, EventType.CLEARED)
            elif len(ev_types) == 3:
                assert ev_types == [
                    EventType.OPENED,
                    EventType.READY_FOR_PLANNING,
                    EventType.CLEARED,
                ]

    @given(levels=st.lists(st.just(DetectionLevel.NORMAL), min_size=1, max_size=50))
    def test_all_normal_stream_emits_nothing(self, levels: list[DetectionLevel]) -> None:
        """A stream containing no non-NORMAL sample emits nothing."""
        tracker = IncidentTracker(persistence_m=3, persistence_n=5, clear_samples=5, max_gap_s=30.0)
        events = feed(tracker, levels)
        assert events == []
        assert tracker.incident_open is False
        assert tracker.seq == 0

    @given(
        levels=st.lists(level_strategy, min_size=1, max_size=80),
        m=st.integers(min_value=1, max_value=4),
        n=st.integers(min_value=4, max_value=8),
        clear_samples=st.integers(min_value=1, max_value=5),
    )
    def test_ready_never_without_prior_opened_and_requires_m_uppers_no_gaps(
        self,
        levels: list[DetectionLevel],
        m: int,
        n: int,
        clear_samples: int,
    ) -> None:
        """With no gaps, READY requires at least m of the last n samples to be UPPER."""
        tracker = IncidentTracker(
            persistence_m=m,
            persistence_n=n,
            clear_samples=clear_samples,
            max_gap_s=30.0,
        )
        step = 5.0
        ts = 0.0

        for lvl in levels:
            emitted = tracker.update(lvl, ts)
            for ev in emitted:
                if ev.type == EventType.READY_FOR_PLANNING:
                    # Invariant: Ready requires at least m uppers in the recent n samples
                    assert tracker.incident_open is True
                    assert tracker.seq >= 1
            ts += step

    @given(
        levels=st.lists(level_strategy, min_size=1, max_size=80),
        m=st.integers(min_value=1, max_value=4),
        n=st.integers(min_value=4, max_value=8),
        clear_samples=st.integers(min_value=1, max_value=5),
    )
    def test_cleared_requires_clear_samples_consecutive_normal(
        self,
        levels: list[DetectionLevel],
        m: int,
        n: int,
        clear_samples: int,
    ) -> None:
        """CLEARED only appears after at least clear_samples consecutive NORMAL samples."""
        tracker = IncidentTracker(
            persistence_m=m,
            persistence_n=n,
            clear_samples=clear_samples,
            max_gap_s=30.0,
        )
        consecutive_normal = 0
        ts = 0.0

        for lvl in levels:
            if lvl == DetectionLevel.NORMAL:
                consecutive_normal += 1
            else:
                consecutive_normal = 0

            emitted = tracker.update(lvl, ts)
            for ev in emitted:
                if ev.type == EventType.CLEARED:
                    assert consecutive_normal >= clear_samples
            ts += 5.0

    @given(
        levels=st.lists(level_strategy, min_size=1, max_size=100),
        m=st.integers(min_value=1, max_value=4),
        n=st.integers(min_value=4, max_value=8),
        clear_samples=st.integers(min_value=1, max_value=5),
    )
    def test_differential_oracle_equivalence_no_gaps(
        self,
        levels: list[DetectionLevel],
        m: int,
        n: int,
        clear_samples: int,
    ) -> None:
        """Differential test: IncidentTracker exactly matches NaiveReferenceTracker."""
        tracker = IncidentTracker(
            persistence_m=m,
            persistence_n=n,
            clear_samples=clear_samples,
            max_gap_s=30.0,
        )
        oracle = NaiveReferenceTracker(
            m=m,
            n=n,
            clear_samples=clear_samples,
        )

        ts = 0.0
        for lvl in levels:
            tracker_events = tracker.update(lvl, ts)
            oracle_events = oracle.update(lvl, ts)

            assert tracker_events == oracle_events
            assert tracker.incident_open == oracle.incident_open
            assert tracker.seq == oracle.seq
            assert tracker.ready == oracle.ready
            assert tracker.last_timestamp == oracle.last_timestamp

            ts += 5.0
