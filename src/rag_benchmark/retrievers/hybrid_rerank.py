"""Method 4: Two-Stage Hybrid + LLM Reranker (Hybrid top-15 chunks -> Flash rerank -> top-5)."""

from __future__ import annotations

from ..gemini_client import AIClient
from ..models import Chunk, Document, RetrievalHit, TokenUsage
from .base import BaseRetriever, SharedRawIndexData
from .hybrid_rrf import HybridRrfRetriever


class HybridRerankRetriever(BaseRetriever):
    name = "hybrid_rerank"
    label = "Hybrid + Reranker"
    requires_api = True

    def __init__(
        self,
        client: AIClient,
        shared: SharedRawIndexData | None = None,
        candidate_k: int = 15,
    ) -> None:
        self.client = client
        self.hybrid = HybridRrfRetriever(client=client, shared=shared)
        self.candidate_k = candidate_k
        self._chunk_text: dict[str, str] = {}
        self._chunk_doc_map: dict[str, str] = {}

    def index(self, docs: list[Document], chunks: list[Chunk]) -> tuple[float, TokenUsage]:
        t, usage = self.hybrid.index(docs, chunks)
        self._chunk_text = {c.id: c.text.replace("\n", " ")[:480] for c in chunks}
        self._chunk_doc_map = {c.id: c.doc_id for c in chunks}
        return t, usage

    def retrieve(self, query: str, top_k: int = 5) -> tuple[list[RetrievalHit], TokenUsage]:
        candidates, total_usage = self.hybrid.retrieve_ranked_chunks(query, limit=self.candidate_k)
        if not candidates:
            return [], total_usage

        cand_lines = [
            f"- {hit.chunk_id}: {self._chunk_text.get(hit.chunk_id, '')}"
            for hit in candidates
        ]
        prompt = (
            "You are a precision search reranker for a bilingual (Turkish + English) engineering knowledge base.\n"
            f"Query: {query}\n\n"
            "Rank the candidate chunks from most directly answering the query to least relevant.\n"
            "If the query links two systems, place BOTH relevant chunks near the top.\n"
            f'Return ONLY valid JSON: {{"ranked_chunk_ids": ["id1", "id2", ...]}} with up to {top_k} chunk IDs from below.\n\n'
            "Candidates:\n" + "\n".join(cand_lines)
        )

        parsed, llm_usage = self.client.generate_json(prompt, max_output_tokens=192)
        total_usage.add(llm_usage)

        valid_ids = {h.chunk_id for h in candidates}
        ranked_raw = parsed.get("ranked_chunk_ids", []) if isinstance(parsed, dict) else []
        ordered_ids: list[str] = []
        if isinstance(ranked_raw, list):
            for cid in ranked_raw:
                s = str(cid).strip()
                if s in valid_ids and s not in ordered_ids:
                    ordered_ids.append(s)

        for hit in candidates:
            if len(ordered_ids) >= top_k:
                break
            if hit.chunk_id not in ordered_ids:
                ordered_ids.append(hit.chunk_id)

        reranked = [
            RetrievalHit(
                chunk_id=cid,
                doc_id=self._chunk_doc_map.get(cid, cid.split("#", 1)[0]),
                score=float(top_k - idx),
            )
            for idx, cid in enumerate(ordered_ids[:top_k])
        ]
        return reranked, total_usage
