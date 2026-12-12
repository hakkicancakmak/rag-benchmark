"""Method 2: Naive Vector RAG (raw chunks + dense embeddings + cosine, chunk-level)."""

from __future__ import annotations

import time

import numpy as np

from ..gemini_client import AIClient
from ..models import Chunk, Document, RetrievalHit, TokenUsage
from .base import BaseRetriever, SharedRawIndexData


class NaiveVectorRetriever(BaseRetriever):
    name = "naive_vector"
    label = "Naive Vector RAG"
    requires_api = True

    def __init__(self, client: AIClient, shared: SharedRawIndexData | None = None) -> None:
        self.client = client
        self.shared = shared
        self._chunks: list[Chunk] = []
        self._matrix: np.ndarray | None = None

    def index(self, docs: list[Document], chunks: list[Chunk]) -> tuple[float, TokenUsage]:
        self._chunks = list(chunks)
        if self.shared is not None and self.shared.raw_embeddings is not None:
            self._matrix = self.shared.raw_embeddings
            usage = self.shared.raw_embed_usage or TokenUsage()
            return self.shared.raw_embed_time_s, TokenUsage(
                embed_tokens=usage.embed_tokens,
                llm_input_tokens=usage.llm_input_tokens,
                llm_output_tokens=usage.llm_output_tokens,
            )

        started = time.perf_counter()
        matrix, usage = self.client.embed_texts(
            [c.text for c in chunks], task_type="RETRIEVAL_DOCUMENT"
        )
        elapsed = time.perf_counter() - started
        self._matrix = matrix
        if self.shared is not None:
            self.shared.raw_embeddings = matrix
            self.shared.raw_embed_time_s = elapsed
            self.shared.raw_embed_usage = TokenUsage(embed_tokens=usage.embed_tokens)
        return elapsed, usage

    def search_with_vector(self, query_vec: np.ndarray, limit: int = 25) -> list[RetrievalHit]:
        if self._matrix is None or len(self._chunks) == 0:
            return []
        scores = self._matrix @ query_vec
        top_indices = np.argsort(-scores)[:limit]
        return [
            RetrievalHit(
                chunk_id=self._chunks[int(idx)].id,
                doc_id=self._chunks[int(idx)].doc_id,
                score=float(scores[int(idx)]),
            )
            for idx in top_indices
        ]

    def score_all_chunks(self, query_vec: np.ndarray) -> dict[str, float]:
        if self._matrix is None or len(self._chunks) == 0:
            return {}
        scores = self._matrix @ query_vec
        return {self._chunks[i].id: float(scores[i]) for i in range(len(self._chunks))}

    def search_chunks(self, query: str, limit: int = 25) -> tuple[list[RetrievalHit], TokenUsage]:
        q_mat, usage = self.client.embed_texts([query], task_type="RETRIEVAL_QUERY")
        if q_mat.shape[0] == 0:
            return [], usage
        return self.search_with_vector(q_mat[0], limit=limit), usage

    def retrieve(self, query: str, top_k: int = 5) -> tuple[list[RetrievalHit], TokenUsage]:
        return self.search_chunks(query, limit=top_k)
