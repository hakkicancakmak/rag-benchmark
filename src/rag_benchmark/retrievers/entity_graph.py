"""Method 7: Lightweight Local Entity GraphRAG (Hybrid chunks + 1-hop entity relation expansion)."""

from __future__ import annotations

import time
from collections import defaultdict

from ..gemini_client import AIClient
from ..models import Chunk, Document, RetrievalHit, TokenUsage
from ..text_norm import normalize_for_index
from .base import BaseRetriever, SharedRawIndexData, rrf_fuse
from .bm25 import BM25Retriever
from .naive_vector import NaiveVectorRetriever


class EntityGraphRetriever(BaseRetriever):
    name = "entity_graph"
    label = "Entity GraphRAG (Lightweight)"
    requires_api = True

    def __init__(self, client: AIClient, shared: SharedRawIndexData | None = None) -> None:
        self.client = client
        self.bm25 = BM25Retriever()
        self.vector = NaiveVectorRetriever(client=client, shared=shared)
        self._entity_to_docs: dict[str, set[str]] = defaultdict(set)
        self._doc_to_entities: dict[str, set[str]] = defaultdict(set)
        self._entity_neighbors: dict[str, set[str]] = defaultdict(set)
        self._doc_to_chunks: dict[str, list[str]] = defaultdict(list)
        self._chunk_doc_map: dict[str, str] = {}

    def index(self, docs: list[Document], chunks: list[Chunk]) -> tuple[float, TokenUsage]:
        bm25_t, bm25_u = self.bm25.index(docs, chunks)
        vec_t, vec_u = self.vector.index(docs, chunks)
        usage = TokenUsage()
        usage.add(bm25_u)
        usage.add(vec_u)

        started = time.perf_counter()
        self._entity_to_docs.clear()
        self._doc_to_entities.clear()
        self._entity_neighbors.clear()
        self._doc_to_chunks.clear()
        self._chunk_doc_map = {c.id: c.doc_id for c in chunks}

        for chunk in chunks:
            self._doc_to_chunks[chunk.doc_id].append(chunk.id)

        for doc in docs:
            for ent in doc.entities:
                key = normalize_for_index(ent)
                if key:
                    self._entity_to_docs[key].add(doc.id)
                    self._doc_to_entities[doc.id].add(key)

            for src, _rel, dst in doc.relations:
                s_key = normalize_for_index(src)
                d_key = normalize_for_index(dst)
                if s_key and d_key:
                    self._entity_neighbors[s_key].add(d_key)
                    self._entity_neighbors[d_key].add(s_key)
                    self._entity_to_docs[s_key].add(doc.id)
                    self._entity_to_docs[d_key].add(doc.id)
                    self._doc_to_entities[doc.id].add(s_key)
                    self._doc_to_entities[doc.id].add(d_key)

        graph_t = time.perf_counter() - started
        return bm25_t + vec_t + graph_t, usage

    def retrieve(self, query: str, top_k: int = 5) -> tuple[list[RetrievalHit], TokenUsage]:
        bm25_ids = [h.chunk_id for h in self.bm25.search_chunks(query, limit=25)]
        q_mat, usage = self.client.embed_texts([query], task_type="RETRIEVAL_QUERY")
        if q_mat.shape[0] == 0:
            return [], usage

        q_vec = q_mat[0]
        vec_hits = self.vector.search_with_vector(q_vec, limit=25)
        vec_ids = [h.chunk_id for h in vec_hits]
        all_vec_scores = self.vector.score_all_chunks(q_vec)

        hybrid_fused = rrf_fuse([bm25_ids, vec_ids], k=20, weights=[0.85, 1.15])
        hybrid_chunk_ids = [cid for cid, _ in hybrid_fused[:20]]

        q_norm = normalize_for_index(query)
        q_tokens = set(q_norm.split())

        matched_entities: set[str] = set()
        for ent_key in self._entity_to_docs:
            if ent_key in q_norm or (len(ent_key) >= 4 and ent_key in q_tokens):
                matched_entities.add(ent_key)

        # Seed top-2 documents from first-stage hybrid hits
        seed_docs: list[str] = []
        for cid in hybrid_chunk_ids:
            doc_id = self._chunk_doc_map.get(cid, cid.split("#", 1)[0])
            if doc_id not in seed_docs:
                seed_docs.append(doc_id)
            if len(seed_docs) >= 2:
                break

        seed_entities: set[str] = set(matched_entities)
        for doc_id in seed_docs:
            seed_entities.update(self._doc_to_entities.get(doc_id, set()))

        doc_graph_scores: dict[str, float] = defaultdict(float)
        for ent in matched_entities:
            for doc_id in self._entity_to_docs.get(ent, set()):
                doc_graph_scores[doc_id] += 2.5
            for neighbor in self._entity_neighbors.get(ent, set()):
                for doc_id in self._entity_to_docs.get(neighbor, set()):
                    doc_graph_scores[doc_id] += 1.5

        for ent in seed_entities:
            for neighbor in self._entity_neighbors.get(ent, set()):
                for doc_id in self._entity_to_docs.get(neighbor, set()):
                    if doc_id not in seed_docs:
                        doc_graph_scores[doc_id] += 0.9
            for doc_id in self._entity_to_docs.get(ent, set()):
                if doc_id not in seed_docs:
                    doc_graph_scores[doc_id] += 0.7

        # Map each graph-discovered document to its best query-aligned chunks
        graph_chunk_scores: list[tuple[str, float]] = []
        for doc_id, g_score in doc_graph_scores.items():
            doc_chunks = self._doc_to_chunks.get(doc_id, [])
            if not doc_chunks:
                continue
            ranked_doc_chunks = sorted(
                doc_chunks,
                key=lambda cid: all_vec_scores.get(cid, -1.0),
                reverse=True,
            )
            for rank_i, cid in enumerate(ranked_doc_chunks[:2]):
                sim = max(0.0, all_vec_scores.get(cid, 0.0))
                decay = 1.0 if rank_i == 0 else 0.72
                graph_chunk_scores.append((cid, g_score * decay * (0.35 + sim)))

        graph_chunk_ranked = [
            cid for cid, _ in sorted(graph_chunk_scores, key=lambda kv: kv[1], reverse=True)[:12]
        ]

        if not graph_chunk_ranked:
            return [
                RetrievalHit(
                    chunk_id=cid,
                    doc_id=self._chunk_doc_map.get(cid, cid.split("#", 1)[0]),
                    score=score,
                )
                for cid, score in hybrid_fused[:top_k]
            ], usage

        fused = rrf_fuse([hybrid_chunk_ids, graph_chunk_ranked], k=20, weights=[1.2, 0.85])
        hits = [
            RetrievalHit(
                chunk_id=cid,
                doc_id=self._chunk_doc_map.get(cid, cid.split("#", 1)[0]),
                score=score,
            )
            for cid, score in fused[:top_k]
        ]
        return hits, usage
