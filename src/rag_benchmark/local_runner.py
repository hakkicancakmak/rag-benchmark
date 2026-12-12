"""Local open-source GPU/CPU benchmark track (Qwen3-Embedding, BGE-M3, bge-reranker-v2-m3)."""

from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .chunking import chunk_corpus_raw
from .config import BenchmarkConfig
from .dataset import load_corpus, load_queries
from .local_models import (
    CrossEncoderScorer,
    LocalCrossEncoderClient,
    LocalCrossEncoderRerankRetriever,
    LocalSentenceTransformerClient,
    cuda_sync_if_available,
    detect_torch_device,
)
from .metrics import mrr_at_k, ndcg_at_k, percentile, recall_at_k
from .models import MethodSummary, QueryRunRecord, TokenUsage
from .retrievers import (
    BaseRetriever,
    HybridRrfRetriever,
    NaiveVectorRetriever,
    SharedRawIndexData,
)

DEFAULT_LOCAL_EMBED_MODELS = [
    ("qwen3_0_6b", "Qwen3-Embedding-0.6B", "Qwen/Qwen3-Embedding-0.6B"),
    ("bge_m3", "BGE-M3", "BAAI/bge-m3"),
]
DEFAULT_LOCAL_RERANK_MODEL = "BAAI/bge-reranker-v2-m3"


def _evaluate_retriever(
    retriever: BaseRetriever,
    docs: list,
    chunks: list,
    queries: list,
    top_k: int,
    verbose: bool,
) -> tuple[MethodSummary, list[dict]]:
    if verbose:
        print(f"[rag-bench:local] Indexing: {retriever.label} ...", flush=True)
    cuda_sync_if_available()
    index_time_s, index_usage = retriever.index(docs, chunks)
    cuda_sync_if_available()

    records: list[QueryRunRecord] = []
    latencies_ms: list[float] = []
    cat_recalls: dict[str, list[float]] = defaultdict(list)

    if verbose:
        print(
            f"[rag-bench:local] Running {len(queries)} queries on {retriever.label} ...",
            flush=True,
        )

    for q in queries:
        cuda_sync_if_available()
        t0 = time.perf_counter()
        hits, q_usage = retriever.retrieve(q.query, top_k=top_k)
        cuda_sync_if_available()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        retrieved_ids = [h.chunk_id for h in hits]
        rec = recall_at_k(retrieved_ids, q.relevant_chunk_ids, k=top_k)
        mrr = mrr_at_k(retrieved_ids, q.relevant_chunk_ids, k=top_k)
        ndcg = ndcg_at_k(retrieved_ids, q.relevant_chunk_ids, k=top_k)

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
    summary = MethodSummary(
        method=retriever.name,
        label=retriever.label,
        requires_api=False,
        index_time_s=round(index_time_s, 3),
        index_usage=index_usage,
        query_usage=TokenUsage(),
        recall_at_5=round(sum(r.recall_at_5 for r in records) / n, 4),
        mrr_at_5=round(sum(r.mrr_at_5 for r in records) / n, 4),
        ndcg_at_5=round(sum(r.ndcg_at_5 for r in records) / n, 4),
        p50_ms=round(percentile(latencies_ms, 50), 2),
        p95_ms=round(percentile(latencies_ms, 95), 2),
        mean_ms=round(sum(latencies_ms) / n, 2),
        category_recall_at_5={
            cat: round(sum(vals) / len(vals), 4) for cat, vals in sorted(cat_recalls.items())
        },
        index_cost_usd=0.0,
        cost_per_1k_queries_usd=0.0,
    )
    if verbose:
        print(
            f"  -> {retriever.label}: Recall@5={summary.recall_at_5:.3f} | "
            f"MRR@5={summary.mrr_at_5:.3f} | p50={summary.p50_ms:.1f}ms | "
            f"p95={summary.p95_ms:.1f}ms | $/1k=0.0000",
            flush=True,
        )
    return summary, [asdict(r) for r in records]


def run_local_benchmark(
    config: BenchmarkConfig,
    embed_specs: list[tuple[str, str, str]] | None = None,
    rerank_model: str = DEFAULT_LOCAL_RERANK_MODEL,
    embed_clients_override: dict[str, Any] | None = None,
    reranker_override: CrossEncoderScorer | None = None,
    verbose: bool = True,
) -> dict:
    docs = load_corpus(config.corpus_path)
    queries = load_queries(config.queries_path)
    chunks = chunk_corpus_raw(
        docs,
        max_chars=config.chunk_size_chars,
        overlap=config.chunk_overlap_chars,
    )

    specs = embed_specs or list(DEFAULT_LOCAL_EMBED_MODELS)
    if embed_clients_override is not None:
        device_str, hw_name = "mock", "Mock Local Device"
    else:
        device_str, hw_name = detect_torch_device()

    owned_reranker: LocalCrossEncoderClient | None = None
    reranker: CrossEncoderScorer
    if reranker_override is not None:
        reranker = reranker_override
    else:
        if verbose:
            print(f"[rag-bench:local] Loading reranker {rerank_model} on {hw_name} ...", flush=True)
        owned_reranker = LocalCrossEncoderClient(model_name=rerank_model, device=device_str)
        reranker = owned_reranker

    summaries: list[MethodSummary] = []
    per_method_records: dict[str, list[dict]] = {}

    try:
        for short_id, display_name, hf_model in specs:
            owned_embed: LocalSentenceTransformerClient | None = None
            if embed_clients_override is not None:
                embed_client = embed_clients_override[short_id]
            else:
                if verbose:
                    print(f"[rag-bench:local] Loading embedder {hf_model} on {hw_name} ...", flush=True)
                owned_embed = LocalSentenceTransformerClient(model_name=hf_model, device=device_str)
                embed_client = owned_embed

            try:
                shared = SharedRawIndexData()

                vec_ret = NaiveVectorRetriever(client=embed_client, shared=shared)
                vec_ret.name = f"{short_id}_vector"
                vec_ret.label = f"{display_name} (Naive Vector)"
                vec_ret.requires_api = False

                hyb_ret = HybridRrfRetriever(client=embed_client, shared=shared)
                hyb_ret.name = f"{short_id}_hybrid"
                hyb_ret.label = f"{display_name} + BM25 (Hybrid RRF)"
                hyb_ret.requires_api = False

                rerank_ret = LocalCrossEncoderRerankRetriever(
                    name=f"{short_id}_bge_rerank",
                    label=f"{display_name} + BGE-Reranker-v2-m3",
                    embed_client=embed_client,
                    reranker=reranker,
                    shared=shared,
                )

                for ret in (vec_ret, hyb_ret, rerank_ret):
                    summary, recs = _evaluate_retriever(
                        retriever=ret,
                        docs=docs,
                        chunks=chunks,
                        queries=queries,
                        top_k=config.top_k,
                        verbose=verbose,
                    )
                    summaries.append(summary)
                    per_method_records[ret.name] = recs
            finally:
                if owned_embed is not None:
                    owned_embed.close()
    finally:
        if owned_reranker is not None:
            owned_reranker.close()

    return {
        "metadata": {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "corpus_documents": len(docs),
            "raw_chunks": len(chunks),
            "queries": len(queries),
            "top_k": config.top_k,
            "device": device_str,
            "hardware": hw_name,
            "embed_models": [m for _, _, m in specs],
            "rerank_model": rerank_model,
        },
        "summaries": [asdict(s) for s in summaries],
        "records": per_method_records,
    }


def format_local_markdown_summary(payload: dict) -> str:
    meta = payload["metadata"]
    summaries = payload["summaries"]
    lines = [
        "# Local Open-Source Turkish RAG Benchmark Results",
        "",
        f"- **Timestamp (UTC):** `{meta['timestamp_utc']}`",
        f"- **Hardware:** `{meta['hardware']}`",
        f"- **Embed Models:** {', '.join(f'`{m}`' for m in meta['embed_models'])}",
        f"- **Local Reranker:** `{meta['rerank_model']}`",
        f"- **Corpus / Queries:** {meta['corpus_documents']} docs ({meta['raw_chunks']} chunks) · {meta['queries']} queries",
        "",
        "## Overall Metrics (Chunk-Level Top-5 · Zero API Cost)",
        "",
        "| Local Stack | Recall@5 | MRR@5 | NDCG@5 | p50 (ms) | p95 (ms) | Index (s) | Cost / 1k Queries |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in summaries:
        lines.append(
            f"| {s['label']} | {s['recall_at_5']*100:.1f}% | {s['mrr_at_5']:.3f} | "
            f"{s['ndcg_at_5']:.3f} | {s['p50_ms']:.1f} | {s['p95_ms']:.1f} | "
            f"{s['index_time_s']:.2f} | $0.0000 |"
        )

    lines.extend(
        [
            "",
            "## Recall@5 by Query Category (Local Open-Source)",
            "",
            "| Local Stack | Exact Term | Semantic (Cross-Lingual) | Contextual (SLA) | Multi-Hop (2 Docs) |",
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


def save_local_results(payload: dict, results_dir: Path) -> tuple[Path, Path]:
    results_dir.mkdir(parents=True, exist_ok=True)
    json_path = results_dir / "local-benchmark-results.json"
    md_path = results_dir / "LOCAL_SUMMARY.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(format_local_markdown_summary(payload), encoding="utf-8")
    return json_path, md_path
