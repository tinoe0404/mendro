"""Tests for LLMSettings configuration validation and defaults."""

from urllib.parse import urlparse

import pytest
from pydantic import ValidationError

from mendro.config.settings import LLMSettings, Settings


def test_llm_settings_defaults_and_settings_wiring() -> None:
    cfg = LLMSettings()
    parsed = urlparse(cfg.ollama_base_url)
    assert parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    assert cfg.model_tag == "qwen2.5:7b"
    assert cfg.embed_model_tag == "nomic-embed-text"
    assert cfg.connect_timeout_s == 5.0
    assert cfg.read_timeout_s == 30.0
    assert cfg.max_response_bytes == 65_536
    assert cfg.max_tokens == 100
    assert cfg.min_free_ram_mb == 6144
    assert cfg.min_free_disk_mb == 8192
    assert cfg.rag_top_k == 3
    assert cfg.cloud_enabled is False

    app_settings = Settings()
    assert app_settings.llm == LLMSettings()


def test_llm_settings_is_frozen() -> None:
    cfg = LLMSettings()
    with pytest.raises(ValidationError):
        cfg.cloud_enabled = True  # type: ignore[misc]


@pytest.mark.parametrize(
    "valid_url",
    [
        "http://127.0.0.1:11434",
        "http://localhost:11434",
        "http://[::1]:11434",
        "https://127.0.0.1:11434",
    ],
)
def test_llm_settings_accepts_loopback_urls(valid_url: str) -> None:
    cfg = LLMSettings(ollama_base_url=valid_url)
    assert cfg.ollama_base_url == valid_url


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://192.168.1.50:11434",
        "https://api.openai.com/v1",
        "http://0.0.0.0:11434",
        "ftp://127.0.0.1:11434",
        "not-a-url",
    ],
)
def test_llm_settings_rejects_non_loopback_or_invalid_urls(bad_url: str) -> None:
    with pytest.raises(ValidationError):
        LLMSettings(ollama_base_url=bad_url)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"model_tag": ""},
        {"embed_model_tag": "   "},
        {"connect_timeout_s": 0.0},
        {"read_timeout_s": -1.0},
        {"max_response_bytes": 0},
        {"max_tokens": 0},
        {"min_free_ram_mb": -1},
        {"min_free_disk_mb": -1},
        {"rag_top_k": 0},
    ],
)
def test_llm_settings_rejects_invalid_bounds(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        LLMSettings(**kwargs)  # type: ignore[arg-type]
