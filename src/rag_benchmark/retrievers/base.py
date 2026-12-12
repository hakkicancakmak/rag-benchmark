"""Base retriever interface, RRF fusion, and shared embedding cache helpers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np

from ..models import Chunk, Document, RetrievalHit, TokenUsage


def rrf_fuse(ranked_lists: list[list[str]], k: int = 60, weights: list[float] | None = None) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion over document or chunk ID lists."""
    scores: dict[str, float] = {}
    used_weights = weights or [1.0] * len(ranked_lists)
    for items, weight in zip(ranked_lists, used_weights):
        for rank, item_id in enumerate(items, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + weight * (1.0 / (k + rank))
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)


def dedupe_hits_to_docs(hits: list[RetrievalHit], top_k: int) -> list[RetrievalHit]:
    """Collapse chunk-level hits to unique documents, keeping highest score per doc."""
    seen: set[str] = set()
    out: list[RetrievalHit] = []
    for hit in hits:
        if hit.doc_id in seen:
            continue
        seen.add(hit.doc_id)
        out.append(hit)
        if len(out) >= top_k:
            break
    return out


@dataclass
class SharedRawIndexData:
    """Allows multiple retrievers on identical raw chunks to share one embedding pass
    while still reporting each method's own full indexing cost and time honestly."""

    raw_embeddings: np.ndarray | None = None
    raw_embed_time_s: float = 0.0
    raw_embed_usage: TokenUsage | None = None


class BaseRetriever(ABC):
    name: str
    label: str
    requires_api: bool = True

    @abstractmethod
    def index(self, docs: list[Document], chunks: list[Chunk]) -> tuple[float, TokenUsage]:
        """Build index and return (index_time_seconds, token_usage)."""

    @abstractmethod
    def retrieve(self, query: str, top_k: int = 5) -> tuple[list[RetrievalHit], TokenUsage]:
        """Return up to top_k deduplicated document hits and query token usage."""
