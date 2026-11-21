"""Tests for synthetic data generator in backend/src/mendro/detector/synthetic.py."""

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from mendro.detector.synthetic import (
    CONFIG_ERROR_CPU_ADD,
    DISK_LOGS_RATE,
    DISK_TEMP_FILES_RATE,
    MEMORY_LEAK_RATE,
    RAM_CAP,
    SERVICE_DOWN_CPU_MULT,
    SERVICE_DOWN_NET_MULT,
    FaultLabel,
    LabelledSeries,
    SyntheticConfig,
    generate_faulty,
    generate_normal,
)
from mendro.models import FaultType

REAL_FAULTS = [
    FaultType.DISK_TEMP_FILES,
    FaultType.DISK_LOGS,
    FaultType.MEMORY_LEAK,
    FaultType.SERVICE_DOWN,
    FaultType.CONFIG_ERROR,
]


class TestSyntheticConfigAndLabel:
    def test_synthetic_config_defaults(self) -> None:
        cfg = SyntheticConfig()
        assert cfg.seed == 1234
        assert cfg.interval_s == 5.0
        assert cfg.growth_window_s == 60.0
        assert cfg.start_ts == 1_700_000_000.0

    def test_synthetic_config_is_frozen(self) -> None:
        cfg = SyntheticConfig()
        with pytest.raises(ValidationError):
            cfg.seed = 999  # type: ignore[misc]

    @pytest.mark.parametrize("bad_interval", [0.0, -1.0, float("nan")])
    def test_synthetic_config_rejects_invalid_interval(self, bad_interval: float) -> None:
        with pytest.raises(ValidationError, match="interval_s must be a finite positive number"):
            SyntheticConfig(interval_s=bad_interval)

    def test_synthetic_config_rejects_growth_window_too_short(self) -> None:
        with pytest.raises(
            ValidationError, match="growth_window_s must be at least 3 \\* interval_s"
        ):
            SyntheticConfig(interval_s=5.0, growth_window_s=14.0)

    def test_fault_label_valid(self) -> None:
        lbl = FaultLabel(
            fault_type=FaultType.DISK_TEMP_FILES,
            onset_ts=100.0,
            end_ts=200.0,
        )
        assert lbl.fault_type == FaultType.DISK_TEMP_FILES
        assert lbl.onset_ts == 100.0
        assert lbl.end_ts == 200.0

    def test_fault_label_rejects_unknown(self) -> None:
        with pytest.raises(ValidationError, match="fault_type must not be unknown"):
            FaultLabel(
                fault_type=FaultType.UNKNOWN,
                onset_ts=100.0,
                end_ts=200.0,
            )

    @pytest.mark.parametrize(
        ("onset", "end"),
        [
            (100.0, 100.0),
            (100.0, 99.0),
            (100.0, -50.0),
        ],
    )
    def test_fault_label_rejects_non_increasing_window(self, onset: float, end: float) -> None:
        with pytest.raises(ValidationError, match="end_ts must be strictly greater than onset_ts"):
            FaultLabel(
                fault_type=FaultType.DISK_TEMP_FILES,
                onset_ts=onset,
                end_ts=end,
            )

    @pytest.mark.parametrize(
        ("onset", "end"),
        [
            (float("nan"), 100.0),
            (100.0, float("nan")),
            (float("-inf"), 100.0),
            (100.0, float("inf")),
        ],
    )
    def test_fault_label_rejects_non_finite_ts(self, onset: float, end: float) -> None:
        with pytest.raises(ValidationError, match="onset_ts and end_ts must be finite numbers"):
            FaultLabel(
                fault_type=FaultType.DISK_TEMP_FILES,
                onset_ts=onset,
                end_ts=end,
            )


class TestValidationErrors:
    def test_rejects_unknown_fault_type(self) -> None:
        with pytest.raises(ValueError, match="fault_type must be one of the five real faults"):
            generate_faulty(
                fault_type=FaultType.UNKNOWN,
                n_samples=100,
                onset_index=10,
                duration_samples=20,
            )

    @pytest.mark.parametrize("bad_n", [0, -1, -50])
    def test_rejects_n_samples_less_than_one(self, bad_n: int) -> None:
        with pytest.raises(ValueError, match="n_samples must be at least 1"):
            generate_normal(bad_n)
        with pytest.raises(ValueError, match="n_samples must be at least 1"):
            generate_faulty(FaultType.DISK_TEMP_FILES, bad_n, 0, 1)

    @pytest.mark.parametrize("bad_onset", [-1, -10])
    def test_rejects_negative_onset_index(self, bad_onset: int) -> None:
        with pytest.raises(ValueError, match="onset_index must be non-negative"):
            generate_faulty(FaultType.DISK_TEMP_FILES, 100, bad_onset, 10)

    @pytest.mark.parametrize("bad_dur", [0, -1, -10])
    def test_rejects_duration_less_than_one(self, bad_dur: int) -> None:
        with pytest.raises(ValueError, match="duration_samples must be at least 1"):
            generate_faulty(FaultType.DISK_TEMP_FILES, 100, 10, bad_dur)

    @pytest.mark.parametrize(
        ("onset", "dur", "n"),
        [
            (80, 25, 100),
            (100, 1, 100),
            (50, 60, 100),
        ],
    )
    def test_rejects_window_exceeding_n_samples(self, onset: int, dur: int, n: int) -> None:
        with pytest.raises(
            ValueError, match="onset_index \\+ duration_samples must not exceed n_samples"
        ):
            generate_faulty(FaultType.DISK_TEMP_FILES, n, onset, dur)


class TestGeneratorDeterminismAndSanity:
    def test_determinism_and_length(self) -> None:
        cfg = SyntheticConfig(seed=42)
        run1 = generate_normal(500, cfg)
        run2 = generate_normal(500, cfg)

        assert len(run1) == 500
        assert len(run2) == 500
        assert run1 == run2

        diff_cfg = SyntheticConfig(seed=99)
        diff_run = generate_normal(500, diff_cfg)
        assert run1 != diff_run

    def test_timestamps_increase_by_interval(self) -> None:
        cfg = SyntheticConfig(seed=42, interval_s=2.5, start_ts=1000.0)
        samples = generate_normal(100, cfg)
        for i, s in enumerate(samples):
            assert s.timestamp == pytest.approx(1000.0 + i * 2.5)

    def test_sample_validity(self) -> None:
        samples = generate_normal(500, SyntheticConfig(seed=123))
        for s in samples:
            assert math.isfinite(s.timestamp)
            assert math.isfinite(s.cpu_pct)
            assert 0.0 <= s.cpu_pct <= 100.0
            assert math.isfinite(s.ram_pct)
            assert 0.0 <= s.ram_pct <= 100.0
            assert math.isfinite(s.disk_pct)
            assert 0.0 <= s.disk_pct <= 100.0
            assert math.isfinite(s.disk_growth_pct_per_min)
            assert math.isfinite(s.net_kbps)
            assert s.net_kbps >= 0.0
            assert s.during_incident is False
            assert s.llm_running is False

    def test_normal_sanity_loose_bounds(self) -> None:
        samples = generate_normal(20_000, SyntheticConfig(seed=1234))
        cpu_vals = [s.cpu_pct for s in samples]
        ram_vals = [s.ram_pct for s in samples]
        disk_vals = [s.disk_pct for s in samples]
        growth_vals = [s.disk_growth_pct_per_min for s in samples]
        net_vals = [s.net_kbps for s in samples]

        # cpu mean within 15 to 35
        assert 15.0 <= float(np.mean(cpu_vals)) <= 35.0

        # ram mean within 38 to 58
        assert 38.0 <= float(np.mean(ram_vals)) <= 58.0

        # disk stays within 50 to 65
        assert min(disk_vals) >= 50.0
        assert max(disk_vals) <= 65.0

        # mean absolute growth below 0.05
        assert float(np.mean(np.abs(growth_vals))) < 0.05

        # net median within 100 to 220
        assert 100.0 <= float(np.median(net_vals)) <= 220.0

    def test_prefix_stability(self) -> None:
        cfg = SyntheticConfig(seed=777)
        short_run = generate_normal(1000, cfg)
        long_run = generate_normal(5000, cfg)

        assert len(short_run) == 1000
        assert short_run == long_run[:1000]


class TestFaultShapes:
    @pytest.mark.parametrize("fault_type", REAL_FAULTS)
    def test_fault_vs_base_invariance_outside_window(self, fault_type: FaultType) -> None:
        cfg = SyntheticConfig(seed=42, interval_s=5.0, growth_window_s=60.0)
        n_samples = 400
        onset_index = 50
        duration_samples = 100
        growth_window_samples = int(round(cfg.growth_window_s / cfg.interval_s))  # 12

        normal_series = generate_normal(n_samples, cfg)
        faulty = generate_faulty(fault_type, n_samples, onset_index, duration_samples, cfg)

        assert isinstance(faulty, LabelledSeries)
        assert len(faulty.samples) == n_samples
        assert faulty.label is not None
        assert faulty.label.fault_type == fault_type
        assert faulty.label.onset_ts == normal_series[onset_index].timestamp
        assert faulty.label.end_ts == (
            normal_series[onset_index].timestamp + duration_samples * cfg.interval_s
        )

        # Before onset: strictly equal
        assert faulty.samples[:onset_index] == normal_series[:onset_index]

        # After onset + duration + growth_window_samples: strictly equal
        resume_index = onset_index + duration_samples + growth_window_samples
        assert faulty.samples[resume_index:] == normal_series[resume_index:]

    def test_disk_temp_files_effect(self) -> None:
        cfg = SyntheticConfig(seed=42, interval_s=5.0)
        n_samples = 300
        onset_index = 50
        duration_samples = 120  # 10 minutes

        normal = generate_normal(n_samples, cfg)
        faulty = generate_faulty(
            FaultType.DISK_TEMP_FILES, n_samples, onset_index, duration_samples, cfg
        )

        onset_disk = normal[onset_index].disk_pct
        for j in range(duration_samples):
            s = faulty.samples[onset_index + j]
            elapsed_min = (j + 1) * (cfg.interval_s / 60.0)
            expected_disk = min(99.0, onset_disk + DISK_TEMP_FILES_RATE * elapsed_min)
            assert s.disk_pct == pytest.approx(expected_disk, abs=1e-4)

        # Mean growth during fully developed window is close to rate
        k = int(round(cfg.growth_window_s / cfg.interval_s))
        window_growth = [
            s.disk_growth_pct_per_min
            for s in faulty.samples[onset_index + k : onset_index + duration_samples]
        ]
        assert float(np.mean(window_growth)) == pytest.approx(DISK_TEMP_FILES_RATE, abs=1e-3)

    def test_disk_logs_effect_slower_than_temp_files(self) -> None:
        cfg = SyntheticConfig(seed=42, interval_s=5.0)
        n_samples = 300
        onset_index = 50
        duration_samples = 120

        faulty_logs = generate_faulty(
            FaultType.DISK_LOGS, n_samples, onset_index, duration_samples, cfg
        )
        faulty_temp = generate_faulty(
            FaultType.DISK_TEMP_FILES, n_samples, onset_index, duration_samples, cfg
        )

        end_disk_logs = faulty_logs.samples[onset_index + duration_samples - 1].disk_pct
        end_disk_temp = faulty_temp.samples[onset_index + duration_samples - 1].disk_pct

        assert end_disk_logs < end_disk_temp
        assert DISK_LOGS_RATE < DISK_TEMP_FILES_RATE

        onset_disk = faulty_logs.samples[onset_index - 1].disk_pct
        elapsed_min = duration_samples * (cfg.interval_s / 60.0)
        assert end_disk_logs == pytest.approx(onset_disk + DISK_LOGS_RATE * elapsed_min, abs=0.1)

    def test_memory_leak_effect(self) -> None:
        cfg = SyntheticConfig(seed=42, interval_s=5.0)
        n_samples = 300
        onset_index = 50
        duration_samples = 100

        normal = generate_normal(n_samples, cfg)
        faulty = generate_faulty(
            FaultType.MEMORY_LEAK, n_samples, onset_index, duration_samples, cfg
        )

        # Disk is completely untouched
        for norm_s, fault_s in zip(normal, faulty.samples, strict=True):
            assert fault_s.disk_pct == norm_s.disk_pct
            assert fault_s.disk_growth_pct_per_min == norm_s.disk_growth_pct_per_min

        # RAM increases linearly
        onset_ram = normal[onset_index].ram_pct
        for j in range(duration_samples):
            s = faulty.samples[onset_index + j]
            elapsed_min = (j + 1) * (cfg.interval_s / 60.0)
            expected_ram = min(RAM_CAP, onset_ram + MEMORY_LEAK_RATE * elapsed_min)
            assert s.ram_pct == pytest.approx(expected_ram, abs=1e-4)

    def test_service_down_effect(self) -> None:
        cfg = SyntheticConfig(seed=42, interval_s=5.0)
        n_samples = 300
        onset_index = 50
        duration_samples = 100

        normal = generate_normal(n_samples, cfg)
        faulty = generate_faulty(
            FaultType.SERVICE_DOWN, n_samples, onset_index, duration_samples, cfg
        )

        fault_slice = slice(onset_index, onset_index + duration_samples)
        normal_window_cpu = [s.cpu_pct for s in normal[fault_slice]]
        faulty_window_cpu = [s.cpu_pct for s in faulty.samples[fault_slice]]
        assert float(np.mean(faulty_window_cpu)) < (float(np.mean(normal_window_cpu)) / 3.0)

        for norm_s, fault_s in zip(
            normal[fault_slice],
            faulty.samples[fault_slice],
            strict=True,
        ):
            expected_cpu = norm_s.cpu_pct * SERVICE_DOWN_CPU_MULT
            assert fault_s.cpu_pct == pytest.approx(expected_cpu, abs=1e-4)
            expected_net = norm_s.net_kbps * SERVICE_DOWN_NET_MULT
            assert fault_s.net_kbps == pytest.approx(expected_net, abs=1e-4)

    def test_config_error_effect(self) -> None:
        cfg = SyntheticConfig(seed=42, interval_s=5.0)
        n_samples = 300
        onset_index = 50
        duration_samples = 100

        normal = generate_normal(n_samples, cfg)
        faulty = generate_faulty(
            FaultType.CONFIG_ERROR, n_samples, onset_index, duration_samples, cfg
        )

        fault_slice = slice(onset_index, onset_index + duration_samples)
        normal_window_cpu = [s.cpu_pct for s in normal[fault_slice]]
        faulty_window_cpu = [s.cpu_pct for s in faulty.samples[fault_slice]]
        assert float(np.mean(faulty_window_cpu)) == pytest.approx(
            float(np.mean(normal_window_cpu)) + CONFIG_ERROR_CPU_ADD, abs=0.5
        )

        for norm_s, fault_s in zip(
            normal[onset_index : onset_index + duration_samples],
            faulty.samples[onset_index : onset_index + duration_samples],
            strict=True,
        ):
            expected = min(100.0, norm_s.cpu_pct + CONFIG_ERROR_CPU_ADD)
            assert fault_s.cpu_pct == pytest.approx(expected, abs=1e-4)

    def test_cap_holds_for_long_ramp(self) -> None:
        cfg = SyntheticConfig(seed=42, interval_s=5.0)
        n_samples = 2000
        onset_index = 10
        duration_samples = 1900

        faulty = generate_faulty(
            FaultType.DISK_TEMP_FILES, n_samples, onset_index, duration_samples, cfg
        )
        for s in faulty.samples[onset_index : onset_index + duration_samples]:
            assert s.disk_pct <= 99.0

        faulty_mem = generate_faulty(
            FaultType.MEMORY_LEAK, n_samples, onset_index, duration_samples, cfg
        )
        for s in faulty_mem.samples[onset_index : onset_index + duration_samples]:
            assert s.ram_pct <= 99.0


class TestPropertySynthetic:
    @settings(derandomize=True, deadline=None)
    @given(
        seed=st.integers(min_value=1, max_value=10_000),
        fault_type=st.sampled_from(REAL_FAULTS),
        n_samples=st.integers(min_value=200, max_value=600),
        onset_ratio=st.floats(min_value=0.05, max_value=0.4),
        dur_ratio=st.floats(min_value=0.1, max_value=0.5),
    )
    def test_property_validity_and_labels(
        self,
        seed: int,
        fault_type: FaultType,
        n_samples: int,
        onset_ratio: float,
        dur_ratio: float,
    ) -> None:
        cfg = SyntheticConfig(seed=seed)
        onset_index = int(n_samples * onset_ratio)
        duration_samples = max(1, int(n_samples * dur_ratio))
        if onset_index + duration_samples > n_samples:
            duration_samples = n_samples - onset_index

        series = generate_faulty(
            fault_type=fault_type,
            n_samples=n_samples,
            onset_index=onset_index,
            duration_samples=duration_samples,
            config=cfg,
        )

        assert len(series.samples) == n_samples
        assert series.label is not None
        assert series.label.fault_type == fault_type
        assert series.label.onset_ts < series.label.end_ts
        assert series.label.onset_ts == series.samples[onset_index].timestamp
        assert series.label.end_ts == (series.label.onset_ts + duration_samples * cfg.interval_s)

        # Monotonic timestamps and validity
        prev_ts = -math.inf
        for s in series.samples:
            assert s.timestamp > prev_ts
            prev_ts = s.timestamp
            assert 0.0 <= s.cpu_pct <= 100.0
            assert 0.0 <= s.ram_pct <= 100.0
            assert 0.0 <= s.disk_pct <= 100.0
            assert s.net_kbps >= 0.0
            assert s.during_incident is False
            assert s.llm_running is False
