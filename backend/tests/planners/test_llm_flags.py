"""Tests for LLMFlagProvider backed by threading.Event."""

import threading

import pytest

from mendro.planners.llm_flags import LLMFlagProvider


def test_llm_flag_provider_defaults_false_and_toggles() -> None:
    flags = LLMFlagProvider()
    assert flags.during_incident() is False
    assert flags.llm_running() is False

    flags.set_running(True)
    assert flags.llm_running() is True
    assert flags.during_incident() is False

    flags.set_running(False)
    assert flags.llm_running() is False


def test_llm_flag_provider_active_context_resets_on_return_and_error() -> None:
    flags = LLMFlagProvider()

    with flags.active():
        assert flags.llm_running() is True
    assert flags.llm_running() is False

    with pytest.raises(RuntimeError, match="boom"), flags.active():
        assert flags.llm_running() is True
        raise RuntimeError("boom")
    assert flags.llm_running() is False


def test_llm_flag_provider_accepts_shared_event() -> None:
    event = threading.Event()
    flags = LLMFlagProvider(event=event)
    assert flags.llm_running() is False

    event.set()
    assert flags.llm_running() is True
    event.clear()
    assert flags.llm_running() is False
