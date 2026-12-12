"""Runtime configuration and transparent pricing estimates for rag-benchmark."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class PricingConfig:
    """Published Google AI Studio per-1M token USD rates (overrideable)."""

    embed_input_per_1m_usd: float = 0.20
    llm_input_per_1m_usd: float = 0.75
    llm_output_per_1m_usd: float = 3.75


@dataclass(frozen=True)
class BenchmarkConfig:
    project_root: Path
    corpus_path: Path
    queries_path: Path
    results_dir: Path
    gemini_api_key: str
    embed_model: str
    llm_model: str
    embedding_dim: int
    top_k: int = 5
    chunk_size_chars: int = 750
    chunk_overlap_chars: int = 80
    pricing: PricingConfig = PricingConfig()

    @classmethod
    def from_env(cls, project_root: Path | None = None) -> BenchmarkConfig:
        root = project_root or Path(__file__).resolve().parents[2]
        load_dotenv(root / ".env", override=False)

        return cls(
            project_root=root,
            corpus_path=root / "data" / "corpus.json",
            queries_path=root / "data" / "queries.json",
            results_dir=root / "results",
            gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
            embed_model=os.environ.get("GEMINI_EMBED_MODEL", "gemini-embedding-2").strip(),
            llm_model=os.environ.get("GEMINI_LLM_MODEL", "gemini-3.8-flash").strip(),
            embedding_dim=int(os.environ.get("EMBEDDING_DIM", "768")),
        )
