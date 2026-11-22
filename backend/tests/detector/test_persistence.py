"""Tests for sliding persistence window in mendro.detector.persistence."""

import pytest

from mendro.detector.persistence import PersistenceWindow


class TestPersistenceWindowValidation:
    """Validation of constructor parameters (1 <= m <= n)."""

    def test_valid_parameters(self) -> None:
        window = PersistenceWindow(m=3, n=5)
        assert window.size == 0
        assert window.upper_count == 0

    def test_m_equals_n_is_valid(self) -> None:
        window = PersistenceWindow(m=5, n=5)
        assert window.size == 0

    def test_m_equals_one_is_valid(self) -> None:
        window = PersistenceWindow(m=1, n=1)
        assert window.size == 0

    @pytest.mark.parametrize("m", [0, -1, -5])
    def test_m_less_than_one_raises(self, m: int) -> None:
        with pytest.raises(ValueError, match="m must be at least 1"):
            PersistenceWindow(m=m, n=5)

    @pytest.mark.parametrize(
        ("m", "n"),
        [
            (3, 2),
            (5, 4),
            (10, 1),
        ],
    )
    def test_n_less_than_m_raises(self, m: int, n: int) -> None:
        with pytest.raises(ValueError, match="n must be at least m"):
            PersistenceWindow(m=m, n=n)

    @pytest.mark.parametrize(
        ("m", "n"),
        [
            (True, 5),  # bool is subclass of int in python
            (3, False),
            (1.5, 5),
            (3, 5.0),
            ("3", 5),
        ],
    )
    def test_non_integer_types_raise(self, m: object, n: object) -> None:
        with pytest.raises(ValueError, match="integer"):
            PersistenceWindow(m=m, n=n)  # type: ignore[arg-type]


class TestPersistenceWindowExactSequences:
    """Exact sequence tests specified in Prompt D5."""

    def test_three_of_five_t_f_t_f_t(self) -> None:
        """T F T F T gives True on the 5th."""
        window = PersistenceWindow(m=3, n=5)
        sequence = [True, False, True, False, True]
        results = [window.update(flag) for flag in sequence]
        assert results == [False, False, False, False, True]
        assert window.size == 5
        assert window.upper_count == 3

    def test_three_of_five_t_t_f(self) -> None:
        """T T F gives False."""
        window = PersistenceWindow(m=3, n=5)
        sequence = [True, True, False]
        results = [window.update(flag) for flag in sequence]
        assert results == [False, False, False]
        assert window.size == 3
        assert window.upper_count == 2

    def test_three_of_five_t_t_t(self) -> None:
        """T T T gives True on the 3rd."""
        window = PersistenceWindow(m=3, n=5)
        sequence = [True, True, True]
        results = [window.update(flag) for flag in sequence]
        assert results == [False, False, True]
        assert window.size == 3
        assert window.upper_count == 3

    def test_fewer_than_m_flags_never_true(self) -> None:
        """With fewer than m flags held it uses what it has; earliest True is m-th."""
        window = PersistenceWindow(m=3, n=5)
        assert window.update(True) is False
        assert window.size == 1
        assert window.upper_count == 1
        assert window.update(True) is False
        assert window.size == 2
        assert window.upper_count == 2

    def test_old_flags_fall_out_after_n(self) -> None:
        """Old flags fall out after n samples."""
        window = PersistenceWindow(m=3, n=5)
        # Push 3 Trues and 2 Falses -> size 5, upper 3 -> True
        for flag in [True, True, True, False, False]:
            window.update(flag)
        assert window.upper_count == 3
        assert window.size == 5

        # Push one False -> oldest True falls out -> window has [T, T, F, F, F] -> upper 2 -> False
        assert window.update(False) is False
        assert window.size == 5
        assert window.upper_count == 2

        # Push another False -> another True falls out -> upper 1 -> False
        assert window.update(False) is False
        assert window.size == 5
        assert window.upper_count == 1

        # Push another False -> last True falls out -> upper 0 -> False
        assert window.update(False) is False
        assert window.size == 5
        assert window.upper_count == 0

    def test_reset_empties_window(self) -> None:
        """reset() empties flags held and upper_count."""
        window = PersistenceWindow(m=3, n=5)
        window.update(True)
        window.update(True)
        window.update(True)
        assert window.size == 3
        assert window.upper_count == 3

        window.reset()
        assert window.size == 0
        assert window.upper_count == 0

        # Updates after reset start clean
        assert window.update(True) is False
        assert window.size == 1
        assert window.upper_count == 1

    def test_read_only_properties(self) -> None:
        """size and upper_count are read-only properties."""
        window = PersistenceWindow(m=2, n=4)
        with pytest.raises(AttributeError):
            window.size = 5  # type: ignore[misc]
        with pytest.raises(AttributeError):
            window.upper_count = 2  # type: ignore[misc]
