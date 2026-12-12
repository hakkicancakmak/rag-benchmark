# RAG Benchmark Results

- **Timestamp (UTC):** `2026-12-12T11:06:02.622416+00:00`
- **Corpus:** 400 documents (1200 raw chunks) · Bilingual TR + EN
- **Queries:** 100 labeled queries (4 categories × 25)
- **Models:** `gemini-embedding-2` (768d) + `gemini-3.8-flash`

## Overall Metrics (Chunk-Level Top-5)

| Method | Recall@5 | MRR@5 | NDCG@5 | p50 (ms) | p95 (ms) | Index (s) | Cost / 1k Queries (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 (SQLite FTS5) | 50.0% | 0.448 | 0.451 | 0.2 | 0.5 | 0.04 | $0.0000 |
| Naive Vector RAG | 73.5% | 0.676 | 0.680 | 336.3 | 436.3 | 33.80 | $0.0047 |
| Hybrid RAG (BM25 + Vector RRF) | 68.0% | 0.566 | 0.583 | 330.3 | 361.9 | 33.84 | $0.0047 |
| Hybrid + Reranker | 80.0% | 0.783 | 0.783 | 2195.6 | 3476.8 | 33.83 | $1.0658 |
| Contextual RAG | 89.5% | 0.793 | 0.804 | 330.7 | 354.4 | 154.18 | $0.0047 |
| Query Rewrite / HyDE | 71.5% | 0.636 | 0.648 | 3391.7 | 4141.4 | 33.84 | $0.7761 |
| Entity GraphRAG (Lightweight) | 76.0% | 0.591 | 0.619 | 333.5 | 368.9 | 33.84 | $0.0047 |

## Recall@5 by Query Category (Chunk-Level)

| Method | Exact Term | Semantic (Cross-Lingual) | Contextual (Pronoun) | Multi-Hop (2 Docs) |
| :--- | ---: | ---: | ---: | ---: |
| BM25 (SQLite FTS5) | 100.0% | 28.0% | 12.0% | 60.0% |
| Naive Vector RAG | 88.0% | 100.0% | 12.0% | 94.0% |
| Hybrid RAG (BM25 + Vector RRF) | 92.0% | 88.0% | 12.0% | 80.0% |
| Hybrid + Reranker | 100.0% | 100.0% | 24.0% | 96.0% |
| Contextual RAG | 96.0% | 80.0% | 100.0% | 82.0% |
| Query Rewrite / HyDE | 92.0% | 96.0% | 8.0% | 90.0% |
| Entity GraphRAG (Lightweight) | 100.0% | 76.0% | 40.0% | 88.0% |
