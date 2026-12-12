"""Thin, provider-isolated Google AI Studio (Gemini) REST client with token accounting."""

from __future__ import annotations

import json
import time
from typing import Any, Protocol

import httpx
import numpy as np

from .models import TokenUsage
from .text_norm import estimate_tokens

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class AIClient(Protocol):
    def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> tuple[np.ndarray, TokenUsage]:
        ...

    def generate_json(self, prompt: str, max_output_tokens: int = 256) -> tuple[Any, TokenUsage]:
        ...


class GeminiClient:
    """Direct REST client for Gemini embeddings and Flash JSON completions."""

    def __init__(
        self,
        api_key: str,
        embed_model: str = "gemini-embedding-2",
        llm_model: str = "gemini-3.8-flash",
        embedding_dim: int = 768,
        timeout_s: float = 45.0,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required for live Gemini API calls.")
        self.api_key = api_key
        self.embed_model = embed_model
        self.llm_model = llm_model
        self.embedding_dim = embedding_dim
        self._http = httpx.Client(
            timeout=timeout_s,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=12),
        )

    def close(self) -> None:
        self._http.close()

    def _post_with_retry(self, url: str, payload: dict[str, Any], max_retries: int = 6) -> dict[str, Any]:
        last_err: Exception | None = None
        for attempt in range(max_retries):
            try:
                resp = self._http.post(
                    url,
                    headers={
                        "Content-Type": "application/json",
                        "x-goog-api-key": self.api_key,
                    },
                    json=payload,
                )
                if resp.status_code in (429, 500, 502, 503, 504):
                    wait_s = min(10.0, 1.5 * (2**attempt))
                    time.sleep(wait_s)
                    continue
                resp.raise_for_status()
                return resp.json()
            except (httpx.HTTPError, ValueError) as exc:
                last_err = exc
                if attempt + 1 < max_retries:
                    time.sleep(min(8.0, 1.2 * (2**attempt)))
        raise RuntimeError(f"Gemini API request failed after {max_retries} attempts: {last_err}")

    def embed_texts(
        self,
        texts: list[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> tuple[np.ndarray, TokenUsage]:
        if not texts:
            return np.zeros((0, self.embedding_dim), dtype=np.float32), TokenUsage()

        url = f"{BASE_URL}/models/{self.embed_model}:batchEmbedContents"
        all_vecs: list[list[float]] = []
        total_tokens = 0
        batch_size = 32

        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            requests = [
                {
                    "model": f"models/{self.embed_model}",
                    "content": {"parts": [{"text": text}]},
                    "taskType": task_type,
                    "outputDimensionality": self.embedding_dim,
                }
                for text in batch
            ]
            data = self._post_with_retry(url, {"requests": requests})
            embeddings = data.get("embeddings", [])
            if len(embeddings) != len(batch):
                raise RuntimeError(
                    f"Expected {len(batch)} embeddings, got {len(embeddings)}"
                )
            for item in embeddings:
                all_vecs.append(item["values"])
            total_tokens += sum(estimate_tokens(t) for t in batch)

        mat = np.asarray(all_vecs, dtype=np.float32)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        mat = mat / norms
        return mat, TokenUsage(embed_tokens=total_tokens)

    def generate_json(self, prompt: str, max_output_tokens: int = 256) -> tuple[Any, TokenUsage]:
        url = f"{BASE_URL}/models/{self.llm_model}:generateContent"
        gen_config: dict[str, Any] = {
            "temperature": 0.0,
            "maxOutputTokens": max_output_tokens,
            "responseMimeType": "application/json",
        }
        # Disable hidden reasoning budget on Gemini 2.5/3.x Flash for deterministic low-latency rerank/rewrite
        if "2.5" in self.llm_model or "3." in self.llm_model:
            gen_config["thinkingConfig"] = {"thinkingBudget": 0}

        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": gen_config,
        }
        data = self._post_with_retry(url, payload)
        meta = data.get("usageMetadata", {})
        usage = TokenUsage(
            llm_input_tokens=int(meta.get("promptTokenCount", estimate_tokens(prompt))),
            llm_output_tokens=int(meta.get("candidatesTokenCount", 0)),
        )

        candidates = data.get("candidates", [])
        if not candidates:
            return {}, usage
        parts = candidates[0].get("content", {}).get("parts", [])
        raw_text = "".join(str(p.get("text", "")) for p in parts).strip()
        if not raw_text:
            return {}, usage

        try:
            return json.loads(raw_text), usage
        except json.JSONDecodeError:
            # Strip accidental markdown fences if present
            cleaned = raw_text.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            try:
                return json.loads(cleaned), usage
            except json.JSONDecodeError:
                return {"raw": raw_text}, usage
