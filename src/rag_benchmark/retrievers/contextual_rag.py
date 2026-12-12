"""Method 5: Contextual RAG (Anthropic-style LLM context prepending at index time)."""

from __future__ import annotations

import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

from ..gemini_client import AIClient
from ..models import Chunk, Document, RetrievalHit, TokenUsage
from .base import BaseRetriever
from .hybrid_rrf import HybridRrfRetriever


class ContextualRagRetriever(BaseRetriever):
    name = "contextual_rag"
    label = "Contextual RAG"
    requires_api = True

    def __init__(self, client: AIClient, max_workers: int = 8) -> None:
        self.client = client
        self.max_workers = max(1, max_workers)
        # Uses its own dedicated (non-shared) Hybrid index on enriched chunks
        self.hybrid = HybridRrfRetriever(client=client, shared=None)

    def _enrich_doc_chunks(self, doc: Document, doc_chunks: list[Chunk]) -> tuple[list[Chunk], TokenUsage]:
        chunk_block = "\n\n".join(f"[{c.id}]\n{c.text}" for c in doc_chunks)
        prompt = (
            "You enrich document chunks for retrieval (Contextual Retrieval).\n"
            f"Document title: {doc.title}\n"
            f"Full document:\n{doc.content}\n\n"
            "For each chunk below, write one concise sentence (max 25 words, same language as the document) "
            "stating which service/system/component this chunk belongs to and what topic it covers.\n"
            'Return ONLY valid JSON mapping chunk_id to context sentence: {"chunk_id": "context sentence"}\n\n'
            f"Chunks:\n{chunk_block}"
        )
        parsed, usage = self.client.generate_json(prompt, max_output_tokens=384)
        ctx_map = parsed if isinstance(parsed, dict) else {}

        enriched: list[Chunk] = []
        for c in doc_chunks:
            ctx = str(ctx_map.get(c.id, "")).strip()
            if not ctx:
                ctx = f"Document: {doc.title} ({c.section})."
            enriched.append(
                Chunk(
                    id=c.id,
                    doc_id=c.doc_id,
                    doc_title=c.doc_title,
                    section=c.section,
                    index=c.index,
                    text=f"[Context: {ctx}]\n{c.text}",
                    entities=list(c.entities),
                )
            )
        return enriched, usage

    def index(self, docs: list[Document], chunks: list[Chunk]) -> tuple[float, TokenUsage]:
        started = time.perf_counter()
        by_doc: dict[str, list[Chunk]] = defaultdict(list)
        for chunk in chunks:
            by_doc[chunk.doc_id].append(chunk)

        doc_map = {d.id: d for d in docs}
        doc_order = list(by_doc.keys())
        enriched_by_doc: dict[str, list[Chunk]] = {}
        total_usage = TokenUsage()

        if self.max_workers == 1 or len(doc_order) <= 4:
            for doc_id in doc_order:
                new_chunks, llm_u = self._enrich_doc_chunks(doc_map[doc_id], by_doc[doc_id])
                enriched_by_doc[doc_id] = new_chunks
                total_usage.add(llm_u)
        else:
            completed = 0
            with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                futures = {
                    pool.submit(self._enrich_doc_chunks, doc_map[doc_id], by_doc[doc_id]): doc_id
                    for doc_id in doc_order
                }
                for fut in as_completed(futures):
                    doc_id = futures[fut]
                    new_chunks, llm_u = fut.result()
                    enriched_by_doc[doc_id] = new_chunks
                    total_usage.add(llm_u)
                    completed += 1
                    if completed % 100 == 0 or completed == len(doc_order):
                        print(
                            f"    [contextual] enriched {completed}/{len(doc_order)} docs ...",
                            flush=True,
                        )

        enriched_chunks: list[Chunk] = []
        for doc_id in doc_order:
            enriched_chunks.extend(enriched_by_doc[doc_id])

        _, idx_usage = self.hybrid.index(docs, enriched_chunks)
        total_usage.add(idx_usage)
        return time.perf_counter() - started, total_usage

    def retrieve(self, query: str, top_k: int = 5) -> tuple[list[RetrievalHit], TokenUsage]:
        return self.hybrid.retrieve(query, top_k=top_k)
