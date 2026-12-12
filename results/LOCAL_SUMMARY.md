# Local Open-Source Turkish RAG Benchmark Results

- **Timestamp (UTC):** `2026-12-12T10:52:07.642694+00:00`
- **Hardware:** `CUDA GPU (16 GB VRAM, FP16)`
- **Embed Models:** `Qwen/Qwen3-Embedding-0.6B`, `BAAI/bge-m3`
- **Local Reranker:** `BAAI/bge-reranker-v2-m3`
- **Corpus / Queries:** 400 docs (1200 chunks) · 100 queries

## Overall Metrics (Chunk-Level Top-5 · Zero API Cost)

| Local Stack | Recall@5 | MRR@5 | NDCG@5 | p50 (ms) | p95 (ms) | Index (s) | Cost / 1k Queries |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3-Embedding-0.6B (Naive Vector) | 58.0% | 0.484 | 0.488 | 53.7 | 74.7 | 4.82 | $0.0000 |
| Qwen3-Embedding-0.6B + BM25 (Hybrid RRF) | 59.0% | 0.491 | 0.499 | 55.7 | 76.8 | 4.87 | $0.0000 |
| Qwen3-Embedding-0.6B + BGE-Reranker-v2-m3 | 67.5% | 0.641 | 0.633 | 89.9 | 111.7 | 4.86 | $0.0000 |
| BGE-M3 (Naive Vector) | 66.5% | 0.638 | 0.626 | 19.0 | 24.5 | 1.75 | $0.0000 |
| BGE-M3 + BM25 (Hybrid RRF) | 68.5% | 0.583 | 0.587 | 18.9 | 24.8 | 1.79 | $0.0000 |
| BGE-M3 + BGE-Reranker-v2-m3 | 71.0% | 0.662 | 0.664 | 53.9 | 64.3 | 1.79 | $0.0000 |

## Recall@5 by Query Category (Local Open-Source)

| Local Stack | Exact Term | Semantic (Cross-Lingual) | Contextual (SLA) | Multi-Hop (2 Docs) |
| :--- | ---: | ---: | ---: | ---: |
| Qwen3-Embedding-0.6B (Naive Vector) | 60.0% | 80.0% | 16.0% | 76.0% |
| Qwen3-Embedding-0.6B + BM25 (Hybrid RRF) | 76.0% | 68.0% | 20.0% | 72.0% |
| Qwen3-Embedding-0.6B + BGE-Reranker-v2-m3 | 92.0% | 80.0% | 16.0% | 82.0% |
| BGE-M3 (Naive Vector) | 92.0% | 88.0% | 8.0% | 78.0% |
| BGE-M3 + BM25 (Hybrid RRF) | 96.0% | 88.0% | 12.0% | 78.0% |
| BGE-M3 + BGE-Reranker-v2-m3 | 96.0% | 96.0% | 4.0% | 88.0% |
