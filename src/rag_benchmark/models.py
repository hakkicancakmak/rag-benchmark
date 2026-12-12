"""Core domain models for corpus documents, chunks, queries, and metrics."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

QueryCategory = Literal["exact_term", "semantic", "contextual", "multi_hop"]
DocLanguage = Literal["tr", "en", "mixed"]


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    domain: str
    language: DocLanguage
    entities: list[str]
    relations: list[tuple[str, str, str]]
    content: str


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_id: str
    doc_title: str
    section: str
    index: int
    text: str
    entities: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class QueryItem:
    id: str
    category: QueryCategory
    language: DocLanguage
    query: str
    relevant_chunk_ids: list[str]
    notes: str = ""


@dataclass
class TokenUsage:
    embed_tokens: int = 0
    llm_input_tokens: int = 0
    llm_output_tokens: int = 0

    def add(self, other: TokenUsage) -> None:
        self.embed_tokens += other.embed_tokens
        self.llm_input_tokens += other.llm_input_tokens
        self.llm_output_tokens += other.llm_output_tokens


@dataclass
class RetrievalHit:
    chunk_id: str
    doc_id: str
    score: float


@dataclass
class QueryRunRecord:
    query_id: str
    category: QueryCategory
    retrieved_chunk_ids: list[str]
    relevant_chunk_ids: list[str]
    latency_ms: float
    recall_at_5: float
    mrr_at_5: float
    ndcg_at_5: float
    usage: TokenUsage


@dataclass
class MethodSummary:
    method: str
    label: str
    requires_api: bool
    index_time_s: float
    index_usage: TokenUsage
    query_usage: TokenUsage
    recall_at_5: float
    mrr_at_5: float
    ndcg_at_5: float
    p50_ms: float
    p95_ms: float
    mean_ms: float
    category_recall_at_5: dict[str, float]
    index_cost_usd: float
    cost_per_1k_queries_usd: float
