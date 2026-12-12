"""Method 1: Local SQLite FTS5 BM25 baseline (zero API calls, chunk-level)."""

from __future__ import annotations

import sqlite3
import time

from ..models import Chunk, Document, RetrievalHit, TokenUsage
from ..text_norm import extract_query_terms, normalize_for_index
from .base import BaseRetriever


class BM25Retriever(BaseRetriever):
    name = "bm25"
    label = "BM25 (SQLite FTS5)"
    requires_api = False

    def __init__(self) -> None:
        self._conn: sqlite3.Connection | None = None

    def index(self, docs: list[Document], chunks: list[Chunk]) -> tuple[float, TokenUsage]:
        started = time.perf_counter()
        if self._conn is not None:
            self._conn.close()
        conn = sqlite3.connect(":memory:")
        conn.execute(
            "CREATE VIRTUAL TABLE chunks_fts USING fts5("
            "chunk_id UNINDEXED, doc_id UNINDEXED, body, tokenize='unicode61')"
        )
        rows = [(c.id, c.doc_id, normalize_for_index(c.text)) for c in chunks]
        conn.executemany("INSERT INTO chunks_fts (chunk_id, doc_id, body) VALUES (?, ?, ?)", rows)
        conn.commit()
        self._conn = conn
        return time.perf_counter() - started, TokenUsage()

    def search_chunks(self, query: str, limit: int = 25) -> list[RetrievalHit]:
        if self._conn is None:
            raise RuntimeError("BM25Retriever must be indexed before querying.")
        terms = extract_query_terms(query)
        if not terms:
            return []
        fts_query = " OR ".join(f'"{t}"' for t in terms[:24])
        cursor = self._conn.execute(
            "SELECT chunk_id, doc_id, bm25(chunks_fts) AS rank "
            "FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY rank LIMIT ?",
            (fts_query, limit),
        )
        return [
            RetrievalHit(chunk_id=row[0], doc_id=row[1], score=float(-row[2]))
            for row in cursor.fetchall()
        ]

    def retrieve(self, query: str, top_k: int = 5) -> tuple[list[RetrievalHit], TokenUsage]:
        return self.search_chunks(query, limit=top_k), TokenUsage()
