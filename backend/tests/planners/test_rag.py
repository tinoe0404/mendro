"""Tests for RunbookRAG (SQLite vector store, numpy cosine, and Ollama embedding transport)."""

import json
from collections.abc import Sequence
from pathlib import Path

import httpx
import pytest

from mendro.config.settings import LLMSettings
from mendro.models.enums import FaultType, Operation
from mendro.planners.rag import (
    EmbeddingTransport,
    OllamaEmbeddingTransport,
    RAGError,
    RunbookEntry,
    RunbookRAG,
    load_runbooks,
)


def _sample_entries() -> list[RunbookEntry]:
    return [
        RunbookEntry(
            id="rb-temp",
            fault_type=FaultType.DISK_TEMP_FILES,
            recommended_operation=Operation.CLEAR_TEMP,
            title="Temp files filling disk",
            guidance="Clear temp export files in /sandbox/app/tmp.",
            safe_boundary="Never touch /sandbox/db.",
        ),
        RunbookEntry(
            id="rb-logs",
            fault_type=FaultType.DISK_LOGS,
            recommended_operation=Operation.ROTATE_LOGS,
            title="Verbose logs filling disk",
            guidance="Rotate logs in /sandbox/app/logs.",
            safe_boundary="Only /sandbox/app/logs.",
        ),
        RunbookEntry(
            id="rb-mem",
            fault_type=FaultType.MEMORY_LEAK,
            recommended_operation=Operation.RESTART_APPLICATION,
            title="Memory leak in shopapp",
            guidance="Restart shopapp.service when RAM climbs.",
            safe_boundary="Only shopapp.service.",
        ),
    ]


class FakeEmbeddingTransport:
    """Deterministic keyword-based embedding transport for unit tests."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts: Sequence[str], *, model_tag: str) -> list[list[float]]:
        self.calls.append(list(texts))
        vectors: list[list[float]] = []
        for text in texts:
            lower = text.lower()
            vectors.append(
                [
                    1.0 if "temp" in lower else 0.0,
                    1.0 if "log" in lower else 0.0,
                    1.0 if ("memory" in lower or "ram" in lower) else 0.0,
                ]
            )
        return vectors


def test_load_runbooks_reads_default_corpus() -> None:
    entries = load_runbooks()
    assert 20 <= len(entries) <= 30
    assert all(isinstance(e, RunbookEntry) for e in entries)


def test_runbook_rag_indexes_once_and_retrieves_top_k_by_cosine(tmp_path: Path) -> None:
    db_path = tmp_path / "rag.db"
    transport = FakeEmbeddingTransport()
    assert isinstance(transport, EmbeddingTransport)

    rag = RunbookRAG(
        entries=_sample_entries(),
        db_path=db_path,
        transport=transport,
        settings=LLMSettings(rag_top_k=2),
    )
    rag.ensure_indexed()
    assert len(transport.calls) == 1
    assert len(transport.calls[0]) == 3

    # Second ensure_indexed() reuses SQLite vectors without re-embedding.
    rag.ensure_indexed()
    assert len(transport.calls) == 1

    hits = rag.retrieve("disk temp export growing rapidly", top_k=2)
    assert len(hits) == 2
    assert hits[0].id == "rb-temp"


def test_runbook_rag_handles_zero_norm_vectors_without_nan(tmp_path: Path) -> None:
    db_path = tmp_path / "rag_zero.db"
    transport = FakeEmbeddingTransport()
    rag = RunbookRAG(
        entries=_sample_entries(),
        db_path=db_path,
        transport=transport,
        settings=LLMSettings(rag_top_k=2),
    )
    rag.ensure_indexed()

    hits = rag.retrieve("completely unrelated query", top_k=2)
    assert len(hits) == 2


def test_ollama_embedding_transport_with_mock_http() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embed"
        body = json.loads(request.content.decode("utf-8"))
        assert body["model"] == "nomic-embed-text"
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2], [0.3, 0.4]]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    transport = OllamaEmbeddingTransport(settings=LLMSettings(), client=client)
    vectors = transport.embed(["a", "b"], model_tag="nomic-embed-text")
    assert vectors == [[0.1, 0.2], [0.3, 0.4]]


def test_ollama_embedding_transport_rejects_oversized_response() -> None:
    big_payload = json.dumps({"embeddings": [[0.1] * 200]})
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, text=big_payload))
    )
    transport = OllamaEmbeddingTransport(
        settings=LLMSettings(max_response_bytes=64),
        client=client,
    )
    with pytest.raises(RAGError, match="max_response_bytes"):
        transport.embed(["a"], model_tag="nomic-embed-text")


def test_ollama_embedding_transport_rejects_http_error_or_bad_count() -> None:
    err_client = httpx.Client(
        transport=httpx.MockTransport(lambda _req: httpx.Response(500, text="server error"))
    )
    with pytest.raises(RAGError, match="status 500"):
        OllamaEmbeddingTransport(settings=LLMSettings(), client=err_client).embed(
            ["a"], model_tag="nomic-embed-text"
        )

    mismatch_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(200, json={"embeddings": [[0.1, 0.2]]})
        )
    )
    with pytest.raises(RAGError, match="expected 2 embeddings"):
        OllamaEmbeddingTransport(settings=LLMSettings(), client=mismatch_client).embed(
            ["a", "b"], model_tag="nomic-embed-text"
        )


def test_load_runbooks_error_paths(tmp_path: Path) -> None:
    with pytest.raises(RAGError, match="not found"):
        load_runbooks(tmp_path / "missing.json")

    bad_file = tmp_path / "not_list.json"
    bad_file.write_text('{"not": "a list"}', encoding="utf-8")
    with pytest.raises(RAGError, match="Expected JSON list"):
        load_runbooks(bad_file)


def test_ollama_embedding_transport_error_paths_and_close() -> None:
    def raise_http(_req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    err_client = httpx.Client(transport=httpx.MockTransport(raise_http))
    with pytest.raises(RAGError, match="request failed"):
        OllamaEmbeddingTransport(settings=LLMSettings(), client=err_client).embed(
            ["a"], model_tag="nomic-embed-text"
        )

    bad_json_client = httpx.Client(
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, text="{bad"))
    )
    with pytest.raises(RAGError, match="Malformed JSON"):
        OllamaEmbeddingTransport(settings=LLMSettings(), client=bad_json_client).embed(
            ["a"], model_tag="nomic-embed-text"
        )

    owned = OllamaEmbeddingTransport(settings=LLMSettings())
    assert owned.embed([], model_tag="nomic-embed-text") == []
    owned.close()


def test_runbook_rag_error_paths_and_empty_edges(tmp_path: Path) -> None:
    class _BadCountTransport:
        def __init__(self, count: int) -> None:
            self.count = count

        def embed(self, texts: Sequence[str], *, model_tag: str) -> list[list[float]]:
            return [[1.0, 0.0] for _ in range(self.count)]

    with pytest.raises(RAGError, match="Expected 3 vectors"):
        RunbookRAG(
            entries=_sample_entries(),
            db_path=tmp_path / "bad_count.db",
            transport=_BadCountTransport(1),
        ).ensure_indexed()

    rag_empty = RunbookRAG(
        entries=[],
        db_path=tmp_path / "empty.db",
        transport=FakeEmbeddingTransport(),
    )
    assert rag_empty.retrieve("anything") == []

    rag = RunbookRAG(
        entries=_sample_entries(),
        db_path=tmp_path / "ok.db",
        transport=FakeEmbeddingTransport(),
    )
    assert rag.retrieve("temp", top_k=0) == []

    class _QueryMismatchTransport:
        def embed(self, texts: Sequence[str], *, model_tag: str) -> list[list[float]]:
            if len(texts) > 1:
                return [[1.0, 0.0] for _ in texts]
            return []

    rag_bad_query = RunbookRAG(
        entries=_sample_entries(),
        db_path=tmp_path / "bad_q.db",
        transport=_QueryMismatchTransport(),
    )
    with pytest.raises(RAGError, match="single query vector"):
        rag_bad_query.retrieve("temp", top_k=1)
