"""Tests for read-only scored sample range queries on SqliteSampleRepository."""

from __future__ import annotations

import pytest

from mendro.collector.fakes import make_sample
from mendro.storage.sample_repository import ScoredSample, SqliteSampleRepository, StorageError


class TestRangeScored:
    def test_returns_samples_with_scores_and_levels_in_half_open_range(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        s1 = make_sample(timestamp=100.0, cpu_pct=10.0)
        s2 = make_sample(timestamp=105.0, cpu_pct=50.0, llm_running=True)
        s3 = make_sample(timestamp=110.0, cpu_pct=95.0)
        s4 = make_sample(timestamp=115.0, cpu_pct=20.0)
        repo.add_many([s1, s2, s3, s4])

        # s1 is cold_start (score=None, level=0), s2 is unscored or model (score=0.4, level=0),
        # s3 is upper (score=0.95, level=2), s4 is outside [100.0, 115.0)
        repo.write_detection(100.0, None, 0)
        repo.write_detection(105.0, 0.4, 0)
        repo.write_detection(110.0, 0.95, 2)
        repo.write_detection(115.0, 0.1, 0)

        rows = repo.range_scored(100.0, 115.0)
        assert len(rows) == 3
        assert all(isinstance(r, ScoredSample) for r in rows)
        assert [r.sample for r in rows] == [s1, s2, s3]
        assert rows[0].anomaly_score is None
        assert rows[0].detection_level == 0
        assert rows[1].anomaly_score == pytest.approx(0.4)
        assert rows[1].detection_level == 0
        assert rows[2].anomaly_score == pytest.approx(0.95)
        assert rows[2].detection_level == 2
        repo.close()

    def test_unscored_rows_return_none_for_score_and_level(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        s1 = make_sample(timestamp=200.0)
        repo.add(s1)

        rows = repo.range_scored(200.0, 205.0)
        assert len(rows) == 1
        assert rows[0].sample == s1
        assert rows[0].anomaly_score is None
        assert rows[0].detection_level is None
        repo.close()

    def test_rejects_invalid_bounds_and_closed_repo(self) -> None:
        repo = SqliteSampleRepository(":memory:")
        with pytest.raises(ValueError):
            repo.range_scored(100.0, 99.0)
        with pytest.raises(ValueError):
            repo.range_scored(float("nan"), 100.0)
        repo.close()
        with pytest.raises(StorageError):
            repo.range_scored(0.0, 100.0)
