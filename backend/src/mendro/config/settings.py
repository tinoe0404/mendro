"""Application settings and collector configuration."""

import os
from pathlib import Path
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, model_validator

SECONDS_PER_DAY: float = 86400.0


class CollectorSettings(BaseModel):
    """Configuration settings for the metric collector.

    Defaults defined here are the single source of truth for collector timing,
    paths, and thresholds across the application.
    """

    model_config = ConfigDict(frozen=True)

    interval_s: float = Field(default=5.0)
    growth_window_s: float = Field(default=60.0)
    disk_path: str = Field(default="/")
    db_path: str = Field(default=".local/mendro.db")
    retention_days: int = Field(default=14)
    prune_interval_s: float = Field(default=3600.0)
    own_process_names: tuple[str, ...] = Field(default=())
    otel_enabled: bool = Field(default=True)
    # Run read-only tracker feed every N collector ticks (default 6 = 30s at 5s)
    # so a bounded directory walk cannot delay collection. After LLM runs,
    # llm_running-gated skips mean growth may remain "unknown" until enough
    # post-LLM samples accrue.
    tracker_feed_every_n_ticks: int = Field(default=6)

    @model_validator(mode="after")
    def validate_rules(self) -> "CollectorSettings":
        """Validate inter-field invariants and non-empty bounds."""
        if self.interval_s <= 0:
            raise ValueError("interval_s must be greater than 0")
        if self.growth_window_s < 3 * self.interval_s:
            raise ValueError(
                f"growth_window_s must be at least 3 * interval_s ({3 * self.interval_s})"
            )
        if self.retention_days < 1:
            raise ValueError("retention_days must be at least 1")
        if self.prune_interval_s <= 0:
            raise ValueError("prune_interval_s must be greater than 0")
        if self.tracker_feed_every_n_ticks < 1:
            raise ValueError("tracker_feed_every_n_ticks must be at least 1")
        return self

    @property
    def retention_s(self) -> float:
        """Return the retention period in seconds."""
        return float(self.retention_days * SECONDS_PER_DAY)

    def config_warnings(self) -> list[str]:
        """Check for operational misconfigurations and return warnings.

        Returns:
            list[str]: Warning messages, if any. Empty list if configuration is clean.
        """
        warnings: list[str] = []
        try:
            resolved_disk = Path(self.disk_path).resolve()
            resolved_db = Path(self.db_path).resolve()
            if resolved_db.is_relative_to(resolved_disk):
                warnings.append(
                    f"db_path is located under disk_path ({resolved_db} under {resolved_disk}); "
                    "database writes will appear in monitored disk usage"
                )
        except (ValueError, OSError):
            pass
        return warnings


class VerifierSettings(BaseModel):
    """Configuration settings for the verifier (Decisions 0028, 0030, 0031).

    `memory_leak_process_ram_pct` (12.5%, half of `MemoryMax=3G` on the 12 GB VM)
    and `busy_connection_threshold` (12, 3x normal/leak max of 4 connections) were
    decided from V4 VM measurements (Decision 0031, `evaluation/v4/`).
    """

    model_config = ConfigDict(frozen=True)

    # One collector sampling period: a verification completes inside one sample.
    verify_timeout_s: float = Field(default=5.0)
    # Bounds state drift between approval and execution; leaves room for one action.
    approval_ttl_s: float = Field(default=30.0)
    # Single-Sample Check 2 (Decision 0028); raised only if V4 adds a window.
    sample_window_n: int = Field(default=1)
    min_usable_samples: int = Field(default=1)
    # Half of shopapp.service MemoryMax=3G on 12 GB VM RAM (Decision 0031).
    memory_leak_process_ram_pct: float = Field(default=12.5)
    # 64 MiB headroom for manifest/.gz headers, SQLite audit writes, and FS metadata.
    space_margin_bytes: int = Field(default=64 * 1024 * 1024)
    # 3x measured normal/leak max of 4 TCP :8000 connections (Decision 0031).
    busy_connection_threshold: int | None = Field(default=12)

    @model_validator(mode="after")
    def validate_rules(self) -> "VerifierSettings":
        """Validate verifier bounds and the window invariant."""
        if self.verify_timeout_s <= 0:
            raise ValueError("verify_timeout_s must be greater than 0")
        if self.approval_ttl_s <= 0:
            raise ValueError("approval_ttl_s must be greater than 0")
        if self.sample_window_n < 1:
            raise ValueError("sample_window_n must be at least 1")
        if self.min_usable_samples < 1:
            raise ValueError("min_usable_samples must be at least 1")
        if self.min_usable_samples > self.sample_window_n:
            raise ValueError("min_usable_samples must be less than or equal to sample_window_n")
        if not 0 < self.memory_leak_process_ram_pct <= 100:
            raise ValueError("memory_leak_process_ram_pct must be in (0, 100]")
        if self.space_margin_bytes < 0:
            raise ValueError("space_margin_bytes must be non-negative")
        if self.busy_connection_threshold is not None and self.busy_connection_threshold < 1:
            raise ValueError("busy_connection_threshold must be at least 1")
        return self


class Settings:
    def __init__(self) -> None:
        self.env: str = os.getenv("MENDRO_ENV", "development")
        self.sandbox_root: str | None = os.getenv("MENDRO_SANDBOX_ROOT", None)
        self.collector: CollectorSettings = CollectorSettings()
        self.detector: DetectorSettings = DetectorSettings()
        self.matcher: MatcherSettings = MatcherSettings()
        self.llm: LLMSettings = LLMSettings()
        self.verifier: VerifierSettings = VerifierSettings()
        self.explain: ExplainSettings = ExplainSettings()
        self.notify: NotifySettings = NotifySettings()
        self.relay: RelaySettings = RelaySettings()

    def is_sandbox_configured(self) -> bool:
        return bool(self.sandbox_root and self.sandbox_root.strip())

    def assert_sandbox_configured(self) -> None:
        if not self.is_sandbox_configured():
            msg = (
                "Sandbox root is not configured. "
                "Destructive actions refuse to run on un-sandboxed systems."
            )
            raise RuntimeError(msg)


class DetectorSettings(BaseModel):
    """Configuration settings for the anomaly detector.

    Defaults defined here are the single source of truth for detector model,
    threshold, window, and retraining parameters across the application.
    """

    model_config = ConfigDict(frozen=True)

    n_estimators: int = Field(default=200)
    seed: int = Field(default=42)
    lower_percentile: float = Field(default=99.0)
    upper_percentile: float = Field(default=99.9)
    persistence_m: int = Field(default=3)
    persistence_n: int = Field(default=5)
    clear_samples: int = Field(default=5)
    max_gap_s: float = Field(default=30.0)
    min_train_samples: int = Field(default=1000)
    train_window_s: float = Field(default=86400.0)
    exclusion_margin_s: float = Field(default=1800.0)
    retrain_check_interval_s: float = Field(default=300.0)
    retrain_interval_s: float = Field(default=3600.0)

    @model_validator(mode="after")
    def validate_rules(self) -> "DetectorSettings":
        """Validate detector setting bounds and inter-field relationships."""
        if self.n_estimators < 1:
            raise ValueError("n_estimators must be at least 1")
        if self.lower_percentile <= 0:
            raise ValueError("lower_percentile must be greater than 0")
        if self.lower_percentile >= self.upper_percentile:
            raise ValueError("lower_percentile must be strictly less than upper_percentile")
        if self.upper_percentile >= 100:
            raise ValueError("upper_percentile must be less than 100")
        if self.persistence_m < 1:
            raise ValueError("persistence_m must be at least 1")
        if self.persistence_m > self.persistence_n:
            raise ValueError("persistence_m must be less than or equal to persistence_n")
        if self.clear_samples < 1:
            raise ValueError("clear_samples must be at least 1")
        if self.max_gap_s <= 0:
            raise ValueError("max_gap_s must be greater than 0")
        if self.min_train_samples < 100:
            raise ValueError("min_train_samples must be at least 100")
        if self.train_window_s <= 0:
            raise ValueError("train_window_s must be greater than 0")
        if self.exclusion_margin_s < 0:
            raise ValueError("exclusion_margin_s must be non-negative")
        if self.retrain_check_interval_s <= 0:
            raise ValueError("retrain_check_interval_s must be greater than 0")
        if self.retrain_check_interval_s > self.retrain_interval_s:
            raise ValueError(
                "retrain_check_interval_s must be less than or equal to retrain_interval_s"
            )
        return self

    def config_warnings(self, sample_interval_s: float) -> list[str]:
        """Check for operational misconfigurations and return warnings.

        Args:
            sample_interval_s: The collection interval in seconds.

        Returns:
            list[str]: Warning messages, if any. Empty list if configuration is clean.
        """
        warnings: list[str] = []
        if self.max_gap_s <= sample_interval_s:
            warnings.append(
                f"max_gap_s ({self.max_gap_s}s) is shorter than or equal to "
                f"sample_interval_s ({sample_interval_s}s); counters will reset on every sample"
            )
        needed_window = self.min_train_samples * sample_interval_s
        if self.train_window_s < needed_window:
            warnings.append(
                f"train_window_s ({self.train_window_s}s) is too short to hold "
                f"min_train_samples ({self.min_train_samples}) at sample interval "
                f"{sample_interval_s}s ({needed_window}s needed)"
            )
        return warnings


class MatcherSettings(BaseModel):
    """Configuration settings for the deterministic fault matcher (Decisions 0023, 0024).

    Defaults are taken from the V1 testbed minimum fault signatures, not from
    policy.yaml's 2 pct/min fixed safety limit.
    """

    model_config = ConfigDict(frozen=True)

    # Minimum filesystem disk growth (pct/min) to match disk_temp_files (V1 min signature).
    disk_temp_growth_pct_per_min: float = Field(default=0.5)
    # Minimum filesystem disk growth (pct/min) to match disk_logs (V1 min signature).
    disk_logs_growth_pct_per_min: float = Field(default=0.2)
    # Minimum RAM rise (percentage points) to match memory_leak (V1-7 / Decision 0024).
    memory_leak_ram_rise_pct: float = Field(default=10.0)
    # Minimum per-folder growth (bytes/min) when FolderGrowthTracker has history.
    folder_growth_min_bytes_per_min: float = Field(default=1.0)

    @model_validator(mode="after")
    def validate_rules(self) -> "MatcherSettings":
        """Validate that all matcher thresholds are strictly positive."""
        if self.disk_temp_growth_pct_per_min <= 0:
            raise ValueError("disk_temp_growth_pct_per_min must be greater than 0")
        if self.disk_logs_growth_pct_per_min <= 0:
            raise ValueError("disk_logs_growth_pct_per_min must be greater than 0")
        if self.memory_leak_ram_rise_pct <= 0:
            raise ValueError("memory_leak_ram_rise_pct must be greater than 0")
        if self.folder_growth_min_bytes_per_min <= 0:
            raise ValueError("folder_growth_min_bytes_per_min must be greater than 0")
        return self


_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})


class LLMSettings(BaseModel):
    """Configuration settings for the T4 LLM recorder and resource gate.

    Resource-gate thresholds (min_free_ram_mb, min_free_disk_mb) are Mac
    placeholders until V3 measures VM sizing.
    """

    model_config = ConfigDict(frozen=True)

    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    # Default switched from qwen2.5:7b to qwen2.5:3b per Decision 0029 (V3 latency rule).
    model_tag: str = Field(default="qwen2.5:3b")
    embed_model_tag: str = Field(default="nomic-embed-text")
    connect_timeout_s: float = Field(default=5.0)
    read_timeout_s: float = Field(default=30.0)
    max_response_bytes: int = Field(default=65_536)
    max_tokens: int = Field(default=100)
    # Mac placeholder until V3: headroom for 7B Q4 weights + KV cache without swapping.
    min_free_ram_mb: int = Field(default=6144)
    # Mac placeholder until V3: headroom for Ollama model blobs + OS/log space.
    min_free_disk_mb: int = Field(default=8192)
    rag_top_k: int = Field(default=3)
    # H4 latency probe: keep model loaded across warm runs (positive; 0 would unload).
    probe_keep_alive: str = Field(default="10m")
    cloud_enabled: bool = Field(default=False)

    @model_validator(mode="after")
    def validate_rules(self) -> "LLMSettings":
        """Validate loopback Ollama URL, pinned tags, timeouts, and thresholds."""
        parsed = urlparse(self.ollama_base_url)
        if parsed.scheme not in {"http", "https"} or parsed.hostname not in _LOOPBACK_HOSTS:
            raise ValueError(
                "ollama_base_url must use http(s) and a loopback host "
                "(127.0.0.1, localhost, or ::1)"
            )
        if not self.model_tag.strip():
            raise ValueError("model_tag must be non-empty")
        if not self.embed_model_tag.strip():
            raise ValueError("embed_model_tag must be non-empty")
        if self.connect_timeout_s <= 0:
            raise ValueError("connect_timeout_s must be greater than 0")
        if self.read_timeout_s <= 0:
            raise ValueError("read_timeout_s must be greater than 0")
        if self.max_response_bytes <= 0:
            raise ValueError("max_response_bytes must be greater than 0")
        if self.max_tokens <= 0:
            raise ValueError("max_tokens must be greater than 0")
        if self.min_free_ram_mb < 0:
            raise ValueError("min_free_ram_mb must be non-negative")
        if self.min_free_disk_mb < 0:
            raise ValueError("min_free_disk_mb must be non-negative")
        if self.rag_top_k < 1:
            raise ValueError("rag_top_k must be at least 1")
        keep_alive = self.probe_keep_alive.strip()
        if not keep_alive or keep_alive == "0":
            raise ValueError("probe_keep_alive must be a positive keep_alive value")
        return self


class ExplainSettings(BaseModel):
    """Configuration settings for Phase T8 explanation generation."""

    model_config = ConfigDict(frozen=True)

    # Off by default: fixed template is always the official explanation and alert text.
    llm_wording_enabled: bool = Field(default=False)
    llm_timeout_s: float = Field(default=15.0)
    max_ai_summary_chars: int = Field(default=600)

    @model_validator(mode="after")
    def validate_rules(self) -> "ExplainSettings":
        """Validate explain timing and length bounds."""
        if self.llm_timeout_s <= 0:
            raise ValueError("llm_timeout_s must be greater than 0")
        if self.max_ai_summary_chars < 10:
            raise ValueError("max_ai_summary_chars must be at least 10")
        return self


class NotifySettings(BaseModel):
    """Configuration settings for Phase T8 outbox retry and delivery."""

    model_config = ConfigDict(frozen=True)

    base_backoff_s: float = Field(default=30.0)
    max_backoff_s: float = Field(default=3600.0)
    credential_backoff_s: float = Field(default=3600.0)
    send_timeout_s: float = Field(default=10.0)
    max_response_bytes: int = Field(default=65_536)

    @model_validator(mode="after")
    def validate_rules(self) -> "NotifySettings":
        """Validate backoff and HTTP bounds."""
        if self.base_backoff_s <= 0:
            raise ValueError("base_backoff_s must be greater than 0")
        if self.max_backoff_s < self.base_backoff_s:
            raise ValueError("max_backoff_s must be greater than or equal to base_backoff_s")
        if self.credential_backoff_s <= 0:
            raise ValueError("credential_backoff_s must be greater than 0")
        if self.send_timeout_s <= 0:
            raise ValueError("send_timeout_s must be greater than 0")
        if self.max_response_bytes <= 0:
            raise ValueError("max_response_bytes must be greater than 0")
        return self


class RelaySettings(BaseModel):
    """Configuration settings for agent-to-relay signing (deployment deferred to V6)."""

    model_config = ConfigDict(frozen=True)

    relay_url: str = Field(default="")
    machine_id: str = Field(default="")
    connect_timeout_s: float = Field(default=5.0)
    read_timeout_s: float = Field(default=10.0)

    @model_validator(mode="after")
    def validate_rules(self) -> "RelaySettings":
        """Validate relay client timeout bounds."""
        if self.connect_timeout_s <= 0:
            raise ValueError("connect_timeout_s must be greater than 0")
        if self.read_timeout_s <= 0:
            raise ValueError("read_timeout_s must be greater than 0")
        return self


settings = Settings()
