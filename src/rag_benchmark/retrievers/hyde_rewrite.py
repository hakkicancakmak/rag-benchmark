"""Method 6: Query Rewrite + HyDE (chunk-level Hybrid RRF with hypothetical passage)."""

from __future__ import annotations

from ..gemini_client import AIClient
from ..models import Chunk, Document, RetrievalHit, TokenUsage
from .base import BaseRetriever, SharedRawIndexData, rrf_fuse
from .bm25 import BM25Retriever
from .naive_vector import NaiveVectorRetriever


class HydeRewriteRetriever(BaseRetriever):
    name = "hyde_rewrite"
    label = "Query Rewrite / HyDE"
    requires_api = True

    def __init__(self, client: AIClient, shared: SharedRawIndexData | None = None) -> None:
        self.client = client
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

    def retrieve(self, query: str, top_k: int = 5) -> tuple[list[RetrievalHit], TokenUsage]:
        total_usage = TokenUsage()

        prompt = (
            "Given this engineering search query, produce:\n"
            "1) `hyde`: a concise 2-sentence hypothetical technical documentation excerpt answering it (matching English + Turkish technical terms).\n"
            "2) `expanded_terms`: 6-10 bilingual (Turkish + English) search keywords or service concepts.\n"
            'Return ONLY valid JSON: {"hyde": "...", "expanded_terms": ["...", "..."]}\n\n'
            f"Query: {query}"
        )
        parsed, llm_u = self.client.generate_json(prompt, max_output_tokens=220)
        total_usage.add(llm_u)

        hyde_text = str(parsed.get("hyde", "")).strip() if isinstance(parsed, dict) else ""
        raw_terms = parsed.get("expanded_terms", []) if isinstance(parsed, dict) else []
        expanded_str = " ".join(str(t) for t in raw_terms) if isinstance(raw_terms, list) else ""

        bm25_orig = [h.chunk_id for h in self.bm25.search_chunks(query, limit=25)]
        bm25_exp = (
            [h.chunk_id for h in self.bm25.search_chunks(f"{query} {expanded_str}", limit=25)]
            if expanded_str
            else bm25_orig
        )

        to_embed = [query, hyde_text] if hyde_text else [query]
        vecs, emb_u = self.client.embed_texts(to_embed, task_type="RETRIEVAL_QUERY")
        total_usage.add(emb_u)

        vec_orig = [h.chunk_id for h in self.vector.search_with_vector(vecs[0], limit=25)]
        ranked_lists = [bm25_orig, bm25_exp, vec_orig]
        weights = [0.8, 0.7, 1.2]
        if vecs.shape[0] > 1:
            vec_hyde = [h.chunk_id for h in self.vector.search_with_vector(vecs[1], limit=25)]
            ranked_lists.append(vec_hyde)
            weights.append(1.1)

        fused = rrf_fuse(ranked_lists, k=20, weights=weights)
        hits = [
            RetrievalHit(
                chunk_id=cid,
                doc_id=self._chunk_doc_map.get(cid, cid.split("#", 1)[0]),
                score=score,
            )
            for cid, score in fused[:top_k]
        ]
        return hits, total_usage
