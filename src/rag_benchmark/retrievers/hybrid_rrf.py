"""Method 3: Hybrid RAG (chunk-level BM25 + Dense Vector fused via RRF)."""

from __future__ import annotations

from ..gemini_client import AIClient
from ..models import Chunk, Document, RetrievalHit, TokenUsage
from .base import BaseRetriever, SharedRawIndexData, rrf_fuse
from .bm25 import BM25Retriever
from .naive_vector import NaiveVectorRetriever


class HybridRrfRetriever(BaseRetriever):
    name = "hybrid_rrf"
    label = "Hybrid RAG (BM25 + Vector RRF)"
    requires_api = True

    def __init__(self, client: AIClient, shared: SharedRawIndexData | None = None) -> None:
        self.bm25 = BM25Retriever()
        self.vector = NaiveVectorRetriever(client=client, shared=shared)
        self._chunk_doc_map: dict[str, str] = {}

    def index(self, docs: list[Document], chunks: list[Chunk]) -> tuple[float, TokenUsage]:
        bm25_t, bm25_u = self.bm25.index(docs, chunks)
        vec_t, vec_u = self.vector.index(docs, chunks)
        usage = TokenUsage()
        usage.add(bm25_u)
        usage.add(vec_u)
        self._chunk_doc_map = {c.id: c.doc_id for c in chunks}
        return bm25_t + vec_t, usage

    def retrieve_ranked_chunks(
        self, query: str, limit: int = 15
    ) -> tuple[list[RetrievalHit], TokenUsage]:
        bm25_ids = [h.chunk_id for h in self.bm25.search_chunks(query, limit=25)]
        vec_hits, usage = self.vector.search_chunks(query, limit=25)
        vec_ids = [h.chunk_id for h in vec_hits]

        fused = rrf_fuse([bm25_ids, vec_ids], k=20, weights=[0.85, 1.15])
        hits = [
            RetrievalHit(
                chunk_id=cid,
                doc_id=self._chunk_doc_map.get(cid, cid.split("#", 1)[0]),
                score=score,
            )
            for cid, score in fused[:limit]
        ]
        return hits, usage

    def retrieve(self, query: str, top_k: int = 5) -> tuple[list[RetrievalHit], TokenUsage]:
        return self.retrieve_ranked_chunks(query, limit=top_k)
