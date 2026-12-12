"""Local open-source embedding & cross-encoder reranker wrappers (CUDA/CPU)."""

from __future__ import annotations

import gc
from typing import Any, Protocol

import numpy as np

from .models import Chunk, Document, RetrievalHit, TokenUsage
from .retrievers.base import BaseRetriever, SharedRawIndexData
from .retrievers.hybrid_rrf import HybridRrfRetriever


class CrossEncoderScorer(Protocol):
    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        ...


def detect_torch_device() -> tuple[str, str]:
    """Return (device_str, anonymized_hardware_profile) without leaking personal GPU model names."""
    import torch

    if torch.cuda.is_available():
        vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        return "cuda", f"CUDA GPU ({vram_gb:.0f} GB VRAM, FP16)"
    return "cpu", "Local CPU"


def cuda_sync_if_available() -> None:
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.synchronize()
    except ImportError:
        pass


class LocalSentenceTransformerClient:
    """Zero-API local HuggingFace SentenceTransformer embedder (Qwen3-Embedding, BGE-M3, etc.)."""

    def __init__(
        self,
        model_name: str,
        device: str | None = None,
        batch_size: int = 16,
    ) -> None:
        import torch
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.batch_size = batch_size
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")

        model_kwargs: dict[str, Any] = {}
        if self.device == "cuda":
            model_kwargs["dtype"] = torch.float16

        self._model = SentenceTransformer(
            model_name,
            device=self.device,
            trust_remote_code=True,
            model_kwargs=model_kwargs,
        )
        # Warm up GPU kernels before benchmark timing begins
        self.embed_texts(["warmup query"], task_type="RETRIEVAL_QUERY")

    def embed_texts(
        self,
        texts: list[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> tuple[np.ndarray, TokenUsage]:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32), TokenUsage()

        encode_kwargs: dict[str, Any] = {
            "batch_size": self.batch_size,
            "normalize_embeddings": True,
            "show_progress_bar": False,
            "convert_to_numpy": True,
        }
        # Qwen3-Embedding expects prompt_name="query" for retrieval queries
        if task_type == "RETRIEVAL_QUERY" and "qwen3" in self.model_name.lower():
            encode_kwargs["prompt_name"] = "query"

        vecs = self._model.encode(texts, **encode_kwargs)
        cuda_sync_if_available()
        return np.asarray(vecs, dtype=np.float32), TokenUsage()

    def generate_json(self, prompt: str, max_output_tokens: int = 256) -> tuple[Any, TokenUsage]:
        raise NotImplementedError("LocalSentenceTransformerClient only supports embeddings.")

    def close(self) -> None:
        del self._model
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass


class LocalCrossEncoderClient:
    """Zero-API local multilingual cross-encoder reranker (e.g. BAAI/bge-reranker-v2-m3)."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        device: str | None = None,
        batch_size: int = 16,
    ) -> None:
        import torch
        from sentence_transformers import CrossEncoder

        self.model_name = model_name
        self.batch_size = batch_size
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")

        model_kwargs: dict[str, Any] = {}
        if self.device == "cuda":
            model_kwargs["dtype"] = torch.float16

        self._model = CrossEncoder(
            model_name,
            device=self.device,
            trust_remote_code=True,
            model_kwargs=model_kwargs,
        )
        # Warm up GPU kernels before timing
        self.score_pairs([("warmup query", "warmup document passage")])

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        if not pairs:
            return []
        scores = self._model.predict(
            pairs,
            batch_size=self.batch_size,
            show_progress_bar=False,
        )
        cuda_sync_if_available()
        return [float(s) for s in scores]

    def close(self) -> None:
        del self._model
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass


class LocalCrossEncoderRerankRetriever(BaseRetriever):
    """Two-stage 100% local retriever: Hybrid RRF top-15 -> local CrossEncoder -> top-5."""

    requires_api = False

    def __init__(
        self,
        name: str,
        label: str,
        embed_client: Any,
        reranker: CrossEncoderScorer,
        shared: SharedRawIndexData | None = None,
        candidate_k: int = 15,
    ) -> None:
        self.name = name
        self.label = label
        self.hybrid = HybridRrfRetriever(client=embed_client, shared=shared)
        self.reranker = reranker
        self.candidate_k = candidate_k
        self._chunk_text: dict[str, str] = {}
        self._chunk_doc_map: dict[str, str] = {}

    def index(self, docs: list[Document], chunks: list[Chunk]) -> tuple[float, TokenUsage]:
        t, usage = self.hybrid.index(docs, chunks)
        self._chunk_text = {c.id: c.text for c in chunks}
        self._chunk_doc_map = {c.id: c.doc_id for c in chunks}
        return t, usage

    def retrieve(self, query: str, top_k: int = 5) -> tuple[list[RetrievalHit], TokenUsage]:
        candidates, usage = self.hybrid.retrieve_ranked_chunks(query, limit=self.candidate_k)
        if not candidates:
            return [], usage

        pairs = [(query, self._chunk_text.get(hit.chunk_id, "")) for hit in candidates]
        scores = self.reranker.score_pairs(pairs)
        scored = sorted(
            zip(candidates, scores, strict=True),
            key=lambda item: item[1],
            reverse=True,
        )
        hits = [
            RetrievalHit(
                chunk_id=hit.chunk_id,
                doc_id=self._chunk_doc_map.get(hit.chunk_id, hit.doc_id),
                score=score,
            )
            for hit, score in scored[:top_k]
        ]
        return hits, usage
