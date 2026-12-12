"""Information retrieval evaluation metrics and cost calculation helpers."""

from __future__ import annotations

import math

from .config import PricingConfig
from .models import TokenUsage


def recall_at_k(retrieved: list[str], relevant: list[str], k: int = 5) -> float:
    if not relevant:
        return 0.0
    rel_set = set(relevant)
    top = set(retrieved[:k])
    return len(top & rel_set) / len(rel_set)


def mrr_at_k(retrieved: list[str], relevant: list[str], k: int = 5) -> float:
    rel_set = set(relevant)
    for rank, doc_id in enumerate(retrieved[:k], start=1):
        if doc_id in rel_set:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved: list[str], relevant: list[str], k: int = 5) -> float:
    rel_set = set(relevant)
    if not rel_set:
        return 0.0
    dcg = 0.0
    for rank, doc_id in enumerate(retrieved[:k], start=1):
        if doc_id in rel_set:
            dcg += 1.0 / math.log2(rank + 1)

    ideal_hits = min(len(rel_set), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * (p / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return ordered[lo]
    weight = idx - lo
    return ordered[lo] * (1.0 - weight) + ordered[hi] * weight


def estimate_cost_usd(usage: TokenUsage, pricing: PricingConfig) -> float:
    embed_cost = (usage.embed_tokens / 1_000_000) * pricing.embed_input_per_1m_usd
    llm_in_cost = (usage.llm_input_tokens / 1_000_000) * pricing.llm_input_per_1m_usd
    llm_out_cost = (usage.llm_output_tokens / 1_000_000) * pricing.llm_output_per_1m_usd
    return embed_cost + llm_in_cost + llm_out_cost
