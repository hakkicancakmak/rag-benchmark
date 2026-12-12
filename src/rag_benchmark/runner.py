"""Benchmark runner, aggregation, and JSON/Markdown report generation."""

from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .chunking import chunk_corpus_raw
from .config import BenchmarkConfig
from .dataset import load_corpus, load_queries
from .gemini_client import AIClient, GeminiClient
from .metrics import estimate_cost_usd, mrr_at_k, ndcg_at_k, percentile, recall_at_k
from .models import MethodSummary, QueryRunRecord, TokenUsage
from .retrievers import (
    BaseRetriever,
    BM25Retriever,
    ContextualRagRetriever,
    EntityGraphRetriever,
    HybridRerankRetriever,
    HybridRrfRetriever,
    HydeRewriteRetriever,
    NaiveVectorRetriever,
    SharedRawIndexData,
)

ALL_METHOD_NAMES = [
    "bm25",
    "naive_vector",
    "hybrid_rrf",
    "hybrid_rerank",
    "contextual_rag",
    "hyde_rewrite",
    "entity_graph",
]


def build_retrievers(
    client: AIClient | None,
    selected_methods: list[str] | None = None,
) -> list[BaseRetriever]:
    shared = SharedRawIndexData()
    methods = selected_methods or list(ALL_METHOD_NAMES)

    retrievers: list[BaseRetriever] = []
    for name in methods:
        if name == "bm25":
            retrievers.append(BM25Retriever())
        elif name == "naive_vector":
            if client is None:
                continue
            retrievers.append(NaiveVectorRetriever(client=client, shared=shared))
        elif name == "hybrid_rrf":
            if client is None:
                continue
            retrievers.append(HybridRrfRetriever(client=client, shared=shared))
        elif name == "hybrid_rerank":
            if client is None:
                continue
            retrievers.append(HybridRerankRetriever(client=client, shared=shared))
        elif name == "contextual_rag":
            if client is None:
                continue
            retrievers.append(ContextualRagRetriever(client=client))
        elif name == "hyde_rewrite":
            if client is None:
                continue
            retrievers.append(HydeRewriteRetriever(client=client, shared=shared))
        elif name == "entity_graph":
            if client is None:
                continue
            retrievers.append(EntityGraphRetriever(client=client, shared=shared))
        else:
            raise ValueError(f"Unknown RAG method: {name}")
    return retrievers


def run_benchmark(
    config: BenchmarkConfig,
    selected_methods: list[str] | None = None,
    offline: bool = False,
    client_override: AIClient | None = None,
    verbose: bool = True,
) -> dict:
    docs = load_corpus(config.corpus_path)
    queries = load_queries(config.queries_path)
    chunks = chunk_corpus_raw(
        docs,
        max_chars=config.chunk_size_chars,
        overlap=config.chunk_overlap_chars,
    )

    owned_client: GeminiClient | None = None
    client: AIClient | None = client_override
    if client is None and not offline:
        owned_client = GeminiClient(
            api_key=config.gemini_api_key,
            embed_model=config.embed_model,
            llm_model=config.llm_model,
            embedding_dim=config.embedding_dim,
        )
        client = owned_client

    try:
        retrievers = build_retrievers(
            client=client,
            selected_methods=["bm25"] if offline else selected_methods,
        )
        summaries: list[MethodSummary] = []
        per_method_records: dict[str, list[dict]] = {}

        for retriever in retrievers:
            if verbose:
                print(f"[rag-bench] Indexing: {retriever.label} ...", flush=True)
            index_time_s, index_usage = retriever.index(docs, chunks)

            records: list[QueryRunRecord] = []
            query_usage_total = TokenUsage()
            latencies_ms: list[float] = []
            cat_recalls: dict[str, list[float]] = defaultdict(list)

            if verbose:
                print(
                    f"[rag-bench] Running {len(queries)} queries on {retriever.label} ...",
                    flush=True,
                )

            for q in queries:
                t0 = time.perf_counter()
                hits, q_usage = retriever.retrieve(q.query, top_k=config.top_k)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0

                retrieved_ids = [h.chunk_id for h in hits]
                rec = recall_at_k(retrieved_ids, q.relevant_chunk_ids, k=config.top_k)
                mrr = mrr_at_k(retrieved_ids, q.relevant_chunk_ids, k=config.top_k)
                ndcg = ndcg_at_k(retrieved_ids, q.relevant_chunk_ids, k=config.top_k)

                query_usage_total.add(q_usage)
                latencies_ms.append(elapsed_ms)
                cat_recalls[q.category].append(rec)
                records.append(
                    QueryRunRecord(
                        query_id=q.id,
                        category=q.category,
                        retrieved_chunk_ids=retrieved_ids,
                        relevant_chunk_ids=q.relevant_chunk_ids,
                        latency_ms=round(elapsed_ms, 2),
                        recall_at_5=round(rec, 4),
                        mrr_at_5=round(mrr, 4),
                        ndcg_at_5=round(ndcg, 4),
                        usage=q_usage,
                    )
                )

            n = max(1, len(records))
            avg_recall = sum(r.recall_at_5 for r in records) / n
            avg_mrr = sum(r.mrr_at_5 for r in records) / n
            avg_ndcg = sum(r.ndcg_at_5 for r in records) / n
            cat_avg = {
                cat: round(sum(vals) / len(vals), 4) for cat, vals in sorted(cat_recalls.items())
            }

            index_cost = estimate_cost_usd(index_usage, config.pricing)
            total_query_cost = estimate_cost_usd(query_usage_total, config.pricing)
            cost_per_1k = (total_query_cost / n) * 1000.0

            summary = MethodSummary(
                method=retriever.name,
                label=retriever.label,
                requires_api=retriever.requires_api,
                index_time_s=round(index_time_s, 3),
                index_usage=index_usage,
                query_usage=query_usage_total,
                recall_at_5=round(avg_recall, 4),
                mrr_at_5=round(avg_mrr, 4),
                ndcg_at_5=round(avg_ndcg, 4),
                p50_ms=round(percentile(latencies_ms, 50), 2),
                p95_ms=round(percentile(latencies_ms, 95), 2),
                mean_ms=round(sum(latencies_ms) / n, 2),
                category_recall_at_5=cat_avg,
                index_cost_usd=round(index_cost, 6),
                cost_per_1k_queries_usd=round(cost_per_1k, 4),
            )
            summaries.append(summary)
            per_method_records[retriever.name] = [asdict(r) for r in records]

            if verbose:
                print(
                    f"  -> {retriever.label}: Recall@5={summary.recall_at_5:.3f} | "
                    f"MRR@5={summary.mrr_at_5:.3f} | p50={summary.p50_ms:.1f}ms | "
                    f"p95={summary.p95_ms:.1f}ms | $/1k={summary.cost_per_1k_queries_usd:.4f}",
                    flush=True,
                )

        payload = {
            "metadata": {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "corpus_documents": len(docs),
                "raw_chunks": len(chunks),
                "queries": len(queries),
                "top_k": config.top_k,
                "embed_model": config.embed_model,
                "llm_model": config.llm_model,
                "embedding_dim": config.embedding_dim,
                "pricing_usd_per_1m_tokens": asdict(config.pricing),
                "offline": offline,
            },
            "summaries": [asdict(s) for s in summaries],
            "records": per_method_records,
        }
        return payload
    finally:
        if owned_client is not None:
            owned_client.close()


def format_markdown_summary(payload: dict) -> str:
    meta = payload["metadata"]
    summaries = payload["summaries"]

    lines = [
        "# RAG Benchmark Results",
        "",
        f"- **Timestamp (UTC):** `{meta['timestamp_utc']}`",
        f"- **Corpus:** {meta['corpus_documents']} documents ({meta['raw_chunks']} raw chunks) · Bilingual TR + EN",
        f"- **Queries:** {meta['queries']} labeled queries (4 categories × {meta['queries'] // 4})",
        f"- **Models:** `{meta['embed_model']}` ({meta['embedding_dim']}d) + `{meta['llm_model']}`",
        "",
        "## Overall Metrics (Chunk-Level Top-5)",
        "",
        "| Method | Recall@5 | MRR@5 | NDCG@5 | p50 (ms) | p95 (ms) | Index (s) | Cost / 1k Queries (USD) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in summaries:
        lines.append(
            f"| {s['label']} | {s['recall_at_5']*100:.1f}% | {s['mrr_at_5']:.3f} | "
            f"{s['ndcg_at_5']:.3f} | {s['p50_ms']:.1f} | {s['p95_ms']:.1f} | "
            f"{s['index_time_s']:.2f} | ${s['cost_per_1k_queries_usd']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## Recall@5 by Query Category (Chunk-Level)",
            "",
            "| Method | Exact Term | Semantic (Cross-Lingual) | Contextual (Pronoun) | Multi-Hop (2 Docs) |",
            "| :--- | ---: | ---: | ---: | ---: |",
        ]
    )
    for s in summaries:
        cats = s["category_recall_at_5"]
        lines.append(
            f"| {s['label']} | {cats.get('exact_term', 0)*100:.1f}% | "
            f"{cats.get('semantic', 0)*100:.1f}% | {cats.get('contextual', 0)*100:.1f}% | "
            f"{cats.get('multi_hop', 0)*100:.1f}% |"
        )

    lines.append("")
    return "\n".join(lines)


def save_results(payload: dict, results_dir: Path) -> tuple[Path, Path]:
    results_dir.mkdir(parents=True, exist_ok=True)
    json_path = results_dir / "benchmark-results.json"
    md_path = results_dir / "SUMMARY.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(format_markdown_summary(payload), encoding="utf-8")
    return json_path, md_path
