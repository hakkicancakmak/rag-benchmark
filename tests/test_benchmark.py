"""Unit and end-to-end pipeline tests (fully deterministic with mock AI client)."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import numpy as np

from rag_benchmark.chunking import chunk_corpus_raw
from rag_benchmark.config import BenchmarkConfig
from rag_benchmark.dataset import load_corpus, load_queries
from rag_benchmark.local_runner import format_local_markdown_summary, run_local_benchmark
from rag_benchmark.metrics import mrr_at_k, ndcg_at_k, percentile, recall_at_k
from rag_benchmark.models import TokenUsage
from rag_benchmark.runner import ALL_METHOD_NAMES, format_markdown_summary, run_benchmark
from rag_benchmark.text_norm import extract_query_terms, normalize_for_index


class FakeAIClient:
    """Deterministic hashed bag-of-words embedder + mock JSON LLM for offline CI tests."""

    def __init__(self, dim: int = 64) -> None:
        self.dim = dim

    def embed_texts(
        self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT"
    ) -> tuple[np.ndarray, TokenUsage]:
        vecs = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for tok in normalize_for_index(text).split():
                h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
                vecs[row, h % self.dim] += 1.0
            norm = float(np.linalg.norm(vecs[row]))
            if norm > 0:
                vecs[row] /= norm
        return vecs, TokenUsage(embed_tokens=sum(max(1, len(t) // 4) for t in texts))

    def generate_json(self, prompt: str, max_output_tokens: int = 256) -> tuple[Any, TokenUsage]:
        usage = TokenUsage(llm_input_tokens=60, llm_output_tokens=24)
        if "ranked_chunk_ids" in prompt:
            ids = re.findall(r"^- ([a-z0-9-]+#c\d+):", prompt, flags=re.MULTILINE)
            return {"ranked_chunk_ids": ids[:5]}, usage
        if "Contextual Retrieval" in prompt:
            chunk_ids = re.findall(r"^\[([a-z0-9-]+#c\d+)\]", prompt, flags=re.MULTILINE)
            title_m = re.search(r"Document title:\s*(.+)", prompt)
            title = title_m.group(1).strip() if title_m else "Document"
            return {cid: f"Section belonging to {title}." for cid in chunk_ids}, usage
        return {
            "hyde": "Technical documentation excerpt discussing timeouts, errors, and queues.",
            "expanded_terms": ["timeout", "queue", "retry", "ledger"],
        }, usage


def test_dataset_integrity() -> None:
    root = Path(__file__).resolve().parents[1]
    docs = load_corpus(root / "data" / "corpus.json")
    queries = load_queries(root / "data" / "queries.json")

    assert len(docs) == 400
    assert len(queries) == 100

    doc_ids = {d.id for d in docs}
    assert len(doc_ids) == 400

    valid_chunks = {c.id for c in chunk_corpus_raw(docs, max_chars=750, overlap=80)}
    assert len(valid_chunks) == 1200
    by_cat: dict[str, int] = {}
    for q in queries:
        by_cat[q.category] = by_cat.get(q.category, 0) + 1
        assert len(q.relevant_chunk_ids) >= 1
        for rel in q.relevant_chunk_ids:
            assert rel in valid_chunks
        if q.category == "multi_hop":
            assert len(q.relevant_chunk_ids) == 2
            assert len({c.split("#", 1)[0] for c in q.relevant_chunk_ids}) == 2

    assert by_cat == {"exact_term": 25, "semantic": 25, "contextual": 25, "multi_hop": 25}


def test_turkish_normalization_and_query_terms() -> None:
    norm = normalize_for_index("Şifre İşlemleri ERR_SETTLEMENT_409")
    assert "sifre" in norm
    assert "islemleri" in norm
    assert "err_settlement_409" in norm
    assert "settlement" in norm

    terms = extract_query_terms("ERR_SETTLEMENT_409 hatası hangi tabloyu kilitler?")
    assert "err_settlement_409" in terms
    assert "hangi" not in terms


def test_ir_metrics() -> None:
    assert recall_at_k(["a", "b", "c"], ["a", "c"], k=5) == 1.0
    assert recall_at_k(["a", "b", "c"], ["a", "d"], k=5) == 0.5
    assert mrr_at_k(["x", "a", "b"], ["a"], k=5) == 0.5
    assert ndcg_at_k(["a", "b"], ["a", "b"], k=5) == 1.0
    assert percentile([10.0, 20.0, 30.0, 40.0], 50) == 25.0


def test_chunking_preserves_doc_ids() -> None:
    root = Path(__file__).resolve().parents[1]
    docs = load_corpus(root / "data" / "corpus.json")
    chunks = chunk_corpus_raw(docs)
    assert len(chunks) >= len(docs) * 3
    assert {c.doc_id for c in chunks} == {d.id for d in docs}


def test_all_7_methods_run_end_to_end_with_mock_client() -> None:
    root = Path(__file__).resolve().parents[1]
    config = BenchmarkConfig.from_env(project_root=root)
    payload = run_benchmark(
        config=config,
        selected_methods=ALL_METHOD_NAMES,
        offline=False,
        client_override=FakeAIClient(dim=64),
        verbose=False,
    )
    assert len(payload["summaries"]) == 7
    methods = [s["method"] for s in payload["summaries"]]
    assert methods == ALL_METHOD_NAMES
    for summary in payload["summaries"]:
        assert 0.0 <= summary["recall_at_5"] <= 1.0
        assert 0.0 <= summary["mrr_at_5"] <= 1.0
        assert set(summary["category_recall_at_5"].keys()) == {
            "exact_term",
            "semantic",
            "contextual",
            "multi_hop",
        }

    md = format_markdown_summary(payload)
    assert "BM25 (SQLite FTS5)" in md
    assert "Entity GraphRAG (Lightweight)" in md


class FakeCrossEncoder:
    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        scores: list[float] = []
        for q, doc in pairs:
            q_set = set(normalize_for_index(q).split())
            d_set = set(normalize_for_index(doc).split())
            scores.append(float(len(q_set & d_set)))
        return scores


def test_local_open_source_track_with_mocks() -> None:
    root = Path(__file__).resolve().parents[1]
    config = BenchmarkConfig.from_env(project_root=root)
    fake_embed = FakeAIClient(dim=64)
    payload = run_local_benchmark(
        config=config,
        embed_clients_override={"qwen3_0_6b": fake_embed, "bge_m3": fake_embed},
        reranker_override=FakeCrossEncoder(),
        verbose=False,
    )
    assert len(payload["summaries"]) == 6
    assert all(s["cost_per_1k_queries_usd"] == 0.0 for s in payload["summaries"])
    md = format_local_markdown_summary(payload)
    assert "Qwen3-Embedding-0.6B + BGE-Reranker-v2-m3" in md
    assert "BGE-M3 + BGE-Reranker-v2-m3" in md
