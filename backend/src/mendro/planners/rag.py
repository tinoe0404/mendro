"""Runbook RAG backed by SQLite vector storage and numpy cosine similarity."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import httpx
import numpy as np
from pydantic import BaseModel, ConfigDict

from mendro.config.settings import LLMSettings
from mendro.models.enums import FaultType, Operation

DEFAULT_RUNBOOKS_PATH: Path = Path(__file__).resolve().with_name("runbooks.json")


class RAGError(RuntimeError):
    """Raised when runbook loading, embedding transport, or retrieval fails."""


class RunbookEntry(BaseModel):
    """Frozen structured runbook entry for T4 RAG."""

    model_config = ConfigDict(frozen=True)

    id: str
    fault_type: FaultType
    recommended_operation: Operation | None = None
    title: str
    guidance: str
    safe_boundary: str

    def render_text(self) -> str:
        """Render canonical text used for embedding and prompt context."""
        op_text = self.recommended_operation.value if self.recommended_operation else "none"
        return (
            f"[{self.id}] fault={self.fault_type.value} operation={op_text} | "
            f"{self.title}: {self.guidance} Boundary: {self.safe_boundary}"
        )

    def content_hash(self) -> str:
        """Return deterministic SHA-256 digest of the rendered entry text."""
        return hashlib.sha256(self.render_text().encode("utf-8")).hexdigest()


@runtime_checkable
class EmbeddingTransport(Protocol):
    """Protocol for computing dense embedding vectors for input texts."""

    def embed(self, texts: Sequence[str], *, model_tag: str) -> list[list[float]]:
        """Return one embedding vector per input text."""
        ...


def load_runbooks(path: Path | None = None) -> tuple[RunbookEntry, ...]:
    """Load and validate structured runbook entries from JSON."""
    target = path if path is not None else DEFAULT_RUNBOOKS_PATH
    if not target.is_file():
        raise RAGError(f"Runbooks file not found: {target}")
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise RAGError(f"Expected JSON list in {target}")
    return tuple(RunbookEntry.model_validate(item) for item in raw)


class OllamaEmbeddingTransport:
    """HTTP transport calling Ollama's loopback /api/embed endpoint."""

    def __init__(self, settings: LLMSettings, client: httpx.Client | None = None) -> None:
        self._settings = settings
        self._owns_client = client is None
        self._client = (
            client
            if client is not None
            else httpx.Client(
                base_url=settings.ollama_base_url,
                timeout=httpx.Timeout(
                    connect=settings.connect_timeout_s,
                    read=settings.read_timeout_s,
                    write=settings.connect_timeout_s,
                    pool=settings.connect_timeout_s,
                ),
            )
        )

    def embed(self, texts: Sequence[str], *, model_tag: str) -> list[list[float]]:
        """Embed texts using Ollama /api/embed with response size cap."""
        if not texts:
            return []
        url = f"{self._settings.ollama_base_url.rstrip('/')}/api/embed"
        try:
            response = self._client.post(
                url,
                json={"model": model_tag, "input": list(texts)},
            )
        except httpx.HTTPError as exc:
            raise RAGError(f"Ollama embed request failed: {exc}") from exc

        if response.status_code != 200:
            raise RAGError(f"Ollama embed returned status {response.status_code}")

        if len(response.content) > self._settings.max_response_bytes:
            raise RAGError(
                f"Ollama embed response ({len(response.content)} bytes) exceeds "
                f"max_response_bytes ({self._settings.max_response_bytes})"
            )

        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise RAGError(f"Malformed JSON from Ollama embed: {exc}") from exc

        vectors = payload.get("embeddings") if isinstance(payload, dict) else None
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            got = len(vectors) if isinstance(vectors, list) else "non-list"
            raise RAGError(f"Ollama embed expected {len(texts)} embeddings, got {got}")

        return [[float(v) for v in vec] for vec in vectors]

    def close(self) -> None:
        """Close the underlying httpx.Client if owned by this instance."""
        if self._owns_client:
            self._client.close()


class RunbookRAG:
    """SQLite-backed runbook vector store with numpy cosine retrieval."""

    def __init__(
        self,
        entries: Sequence[RunbookEntry],
        db_path: Path,
        transport: EmbeddingTransport,
        settings: LLMSettings | None = None,
    ) -> None:
        self._entries = list(entries)
        self._by_id: dict[str, RunbookEntry] = {entry.id: entry for entry in self._entries}
        self._db_path = db_path
        self._transport = transport
        self._settings = settings if settings is not None else LLMSettings()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(str(self._db_path))

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runbook_vectors (
                    id TEXT PRIMARY KEY,
                    fault_type TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    vector_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def ensure_indexed(self) -> None:
        """Compute and store embeddings for any missing or updated runbook entries."""
        with self._connect() as conn:
            rows = conn.execute("SELECT id, content_hash FROM runbook_vectors").fetchall()
        existing: dict[str, str] = {str(row[0]): str(row[1]) for row in rows}

        stale = [entry for entry in self._entries if existing.get(entry.id) != entry.content_hash()]
        if not stale:
            return

        vectors: list[list[float]] = []
        batch_size = 4
        for start in range(0, len(stale), batch_size):
            chunk = stale[start : start + batch_size]
            chunk_vectors = self._transport.embed(
                [entry.render_text() for entry in chunk],
                model_tag=self._settings.embed_model_tag,
            )
            if len(chunk_vectors) != len(chunk):
                raise RAGError(f"Expected {len(chunk)} vectors, got {len(chunk_vectors)}")
            vectors.extend(chunk_vectors)

        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO runbook_vectors (id, fault_type, content_hash, vector_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    fault_type = excluded.fault_type,
                    content_hash = excluded.content_hash,
                    vector_json = excluded.vector_json
                """,
                [
                    (
                        entry.id,
                        entry.fault_type.value,
                        entry.content_hash(),
                        json.dumps(vec),
                    )
                    for entry, vec in zip(stale, vectors, strict=True)
                ],
            )
            conn.commit()

    def retrieve(self, query: str, top_k: int | None = None) -> list[RunbookEntry]:
        """Return up to top_k RunbookEntry items ranked by cosine similarity."""
        if not self._entries:
            return []
        self.ensure_indexed()
        k = top_k if top_k is not None else self._settings.rag_top_k
        if k <= 0:
            return []

        query_vecs = self._transport.embed([query], model_tag=self._settings.embed_model_tag)
        if len(query_vecs) != 1:
            raise RAGError("Embedding transport did not return a single query vector")
        q_vec = np.asarray(query_vecs[0], dtype=np.float64)
        q_norm = float(np.linalg.norm(q_vec))

        with self._connect() as conn:
            rows = conn.execute("SELECT id, vector_json FROM runbook_vectors").fetchall()

        scored: list[tuple[float, RunbookEntry]] = []
        for entry_id, vector_json in rows:
            entry = self._by_id.get(str(entry_id))
            if entry is None:
                continue
            d_vec = np.asarray(json.loads(str(vector_json)), dtype=np.float64)
            d_norm = float(np.linalg.norm(d_vec))
            score = (
                float(np.dot(q_vec, d_vec) / (q_norm * d_norm))
                if q_norm > 0.0 and d_norm > 0.0
                else 0.0
            )
            scored.append((score, entry))

        scored.sort(key=lambda item: (-item[0], item[1].id))
        return [entry for _, entry in scored[:k]]
