# rag-benchmark

A reproducible, open-source benchmark comparing **7 Retrieval-Augmented Generation (RAG) architectures** and **Cloud API vs. Local Open-Source Multilingual Models** on a **400-document (1,200-chunk), 100-query bilingual (Turkish + English)** engineering corpus with realistic high-similarity distractors.

- **Cloud Track:** Google AI Studio `gemini-embedding-2` (`768d`) + `gemini-3.8-flash` (`thinkingBudget=0`) + local SQLite FTS5
- **Local Open-Source GPU Track (`$0` API):** `Qwen/Qwen3-Embedding-0.6B`, `BAAI/bge-m3`, and `BAAI/bge-reranker-v2-m3` on a `16 GB VRAM` local CUDA GPU (`FP16`)

Companion write-ups:
- English: https://hakkicancakmak.com/en/blog/rag-benchmark
- Turkish: https://hakkicancakmak.com/blog/rag-benchmark

![7 RAG Architectures: Recall@5, p95 Latency and Query Cost](docs/assets/01-recall-vs-latency.png)

## Dataset Design (400 Docs · 1,200 Chunks · 100 Queries)

Compact 100-chunk benchmarks hide Stage-1 retrieval failures because pulling top-15 candidates inspects nearly 15% of the entire index. This corpus scales to **1,200 chunks** (`top-15 = 1.25%`) by combining:

- **60 core architecture documents (180 chunks):** Bilingual TR+EN FinTech, backend/microservices, MCP/AI, and infrastructure specs.
- **120 near-neighbor incident catalog distractors (360 chunks):** Adjacent opaque error codes (`ERR4090`, `ERR4092`, `POL4030`, etc.) designed to stress-test dense embeddings against lexical precision.
- **120 operational release digests & capacity logs (360 chunks):** Domain-overlapping Turkish and English sprint notes.
- **100 auxiliary microservice SLA cards (300 chunks):** Auxiliary services sharing the exact same standardized `#c2` operational limits template without naming the service inside `#c2` (125+ near-identical SLA chunks total).
- **100 chunk-labeled queries (`4 × 25`):** `exact_term`, cross-lingual `semantic`, shared-template `contextual`, and two-document `multi_hop`.

---

## Track 1: 7 RAG Architectures (Cloud GA + SQLite FTS5)

- **Models:** `gemini-embedding-2` (`768d`) + `gemini-3.8-flash` (`thinkingBudget=0`)
- **Timestamp (UTC):** `2026-12-12T11:06:02Z`
- **Pricing Basis (USD / 1M tokens):** Embed input `$0.20` · Flash input `$0.75` (2026 intro rate) · Flash output `$3.75`

### Overall Metrics (Chunk-Level Top-5)

| Method | Recall@5 | MRR@5 | NDCG@5 | p50 (ms) | p95 (ms) | Index (s) | Index Cost | Cost / 1k Queries |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **BM25 (SQLite FTS5)** | 50.0% | 0.448 | 0.451 | 0.2 | 0.5 | 0.04 | $0.0000 | $0.0000 |
| **Naive Vector RAG** | 73.5% | 0.676 | 0.680 | 336.3 | 436.3 | 33.80 | $0.0133 | $0.0047 |
| **Hybrid RAG (BM25 + Vector RRF)** | 68.0% | 0.566 | 0.583 | 330.3 | 361.9 | 33.84 | $0.0133 | $0.0047 |
| **Hybrid + Reranker** | 80.0% | 0.783 | 0.783 | 2195.6 | 3476.8 | 33.83 | $0.0133 | $1.0658 |
| **Contextual RAG** | **89.5%** | **0.793** | **0.804** | 330.7 | **354.4** | 154.18 | $0.3746 | **$0.0047** |
| **Query Rewrite / HyDE** | 71.5% | 0.636 | 0.648 | 3391.7 | 4141.4 | 33.84 | $0.0133 | $0.7761 |
| **Entity GraphRAG (Lightweight)** | 76.0% | 0.591 | 0.619 | 333.5 | 368.9 | 33.84 | $0.0133 | $0.0047 |

### Recall@5 by Query Category (25 Queries per Category)

![Recall@5 Breakdown by Query Category](docs/assets/02-category-heatmap.png)

| Method | Exact Term | Semantic (Cross-Lingual) | Contextual (125 SLA) | Multi-Hop (2 Docs) |
| :--- | ---: | ---: | ---: | ---: |
| BM25 (SQLite FTS5) | **100.0%** | 28.0% | 12.0% | 60.0% |
| Naive Vector RAG | 88.0% | **100.0%** | 12.0% | 94.0% |
| Hybrid RAG (BM25 + Vector RRF) | 92.0% | 88.0% | 12.0% | 80.0% |
| Hybrid + Reranker | **100.0%** | **100.0%** | 24.0% | **96.0%** |
| **Contextual RAG** | 96.0% | 80.0% | **100.0%** | 82.0% |
| Query Rewrite / HyDE | 92.0% | 96.0% | 8.0% | 90.0% |
| Entity GraphRAG (Lightweight) | **100.0%** | 76.0% | 40.0% | 88.0% |

---

## Track 2: Cloud API vs. Local Open-Source Multilingual Models (`16 GB VRAM` Local GPU)

Same **400 TR+EN docs (1,200 chunks)** and **100 queries**, evaluated 100% locally in FP16 CUDA with zero external API calls (`$0.0000`).

![Cloud API vs Local Open-Source Multilingual Models](docs/assets/03-cloud-vs-local-os.png)

| Local Open-Source Stack | Recall@5 | MRR@5 | NDCG@5 | p50 (ms) | p95 (ms) | Index (s) | Exact | Semantic | Contextual | Multi-Hop |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Qwen3-Embedding-0.6B` (Naive Vector) | 58.0% | 0.484 | 0.488 | 53.7 | 74.7 | 4.82 | 60.0% | 80.0% | 16.0% | 76.0% |
| `Qwen3-Embedding-0.6B` + BM25 (RRF) | 59.0% | 0.491 | 0.499 | 55.7 | 76.8 | 4.87 | 76.0% | 68.0% | 20.0% | 72.0% |
| `Qwen3-Embedding-0.6B` + `bge-reranker-v2-m3` | 67.5% | 0.641 | 0.633 | 89.9 | 111.7 | 4.86 | 92.0% | 80.0% | 16.0% | 82.0% |
| `BAAI/bge-m3` (Naive Vector) | 66.5% | 0.638 | 0.626 | 19.0 | 24.5 | 1.75 | 92.0% | 88.0% | 8.0% | 78.0% |
| `BAAI/bge-m3` + BM25 (RRF) | 68.5% | 0.583 | 0.587 | 18.9 | 24.8 | 1.79 | 96.0% | 88.0% | 12.0% | 78.0% |
| **`BAAI/bge-m3` + `bge-reranker-v2-m3`** | **71.0%** | **0.662** | **0.664** | **53.9** | **64.3** | **1.79** | **96.0%** | **96.0%** | 4.0% | **88.0%** |

## Key Engineering Takeaways

1. **You cannot rerank a chunk Stage 1 failed to retrieve — Contextual RAG (`89.5%`) beats Hybrid + Reranker (`80.0%`) at scale:** With 125+ identical SLA templates in a 1,200-chunk index, raw Stage-1 retrieval drops to `12%` on Contextual queries, capping even `gemini-3.8-flash` reranking at `24%`. Spending `$0.37` once at index time lifts Contextual recall to `100%` while running **`9.8x` faster (`354 ms` vs `3,477 ms` p95)** and **`227x` cheaper (`$0.0047` vs `$1.0658 / 1k`)** per query.
2. **Adjacent opaque codes break dense embeddings:** Adding near-neighbor error codes (`ERR4090`/`ERR4091`/`ERR4092`) pushed `gemini-embedding-2` down to `88%` and `Qwen3-Embedding-0.6B` down to `60%` on Exact Term queries, while `BM25` held `100%` at `0.5 ms`.
3. **`BAAI/bge-m3` outperforms `Qwen3-Embedding-0.6B` at 1,200 chunks and runs `3x` faster:** On a `16 GB VRAM` local GPU, `BGE-M3 + bge-reranker-v2-m3` hits **`96%` Exact, `96%` Cross-Lingual TR↔EN, and `88%` Multi-Hop** in **`64.3 ms` p95** (`54x` faster than cloud LLM reranking) at `$0.0000` API cost.
4. **Lightweight Entity GraphRAG (`76.0%`) earns its keep at scale:** Beating Naive Vector (`73.5%`), Hybrid RRF (`68.0%`), and HyDE (`71.5%`) at embedding-only cost (`$0.0047 / 1k`) by reaching `100%` Exact, `88%` Multi-Hop, and `40%` Contextual (`3.3x` over raw Hybrid).
5. **HyDE (`71.5%`, `4,141 ms` p95, `$0.7761 / 1k`) underperforms on every axis:** Hallucinated SLA numbers actively hurt Contextual recall (`8%`), making HyDE slower, pricier, and less accurate than plain Naive Vector (`73.5%`).

## Reproduce Locally

Requires Python `>= 3.10` and [`uv`](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/hakkicancakmak/rag-benchmark.git
cd rag-benchmark
uv sync --extra dev

# 1. Offline unit tests + BM25 baseline (no API key, no GPU)
uv run pytest -v
uv run rag-bench run --offline

# 2. Cloud 7-way track (requires GEMINI_API_KEY)
cp .env.example .env
uv run rag-bench run

# 3. Local open-source GPU/CPU track (Qwen3-Embedding-0.6B, BAAI/bge-m3, bge-reranker-v2-m3)
uv sync --extra local
uv run rag-bench local
```

*(Windows tip: set `HF_HUB_DISABLE_XET=1` if unauthenticated HuggingFace Hub downloads stall.)*

## License

MIT
