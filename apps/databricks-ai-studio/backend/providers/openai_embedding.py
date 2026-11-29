"""EmbeddingProvider OpenAI (V0.3, lot V3-07) : même transport, clé et activation que OpenAILLMProvider."""
from __future__ import annotations

from typing import Any, Sequence

from backend.providers.embedding import batches, check_vectors
from backend.providers.openai_llm import OpenAILLMProvider, build_llm


class OpenAIEmbeddingProvider:
    def __init__(self, client: OpenAILLMProvider):
        self.client = client

    def embed(self, texts: Sequence[str], model: str) -> list[list[float]]:
        out: list[list[float]] = []
        for chunk in batches(texts):
            data = self.client._call("POST", "/embeddings", {"model": model, "input": chunk})
            rows = sorted(data.get("data") or [], key=lambda d: d.get("index", 0))
            out.extend(check_vectors([d.get("embedding") for d in rows], len(chunk)))
        return out

    def health(self) -> Any:
        return self.client.health()


def build_embedding(settings: Any, host: Any, identity: str) -> OpenAIEmbeddingProvider:
    return OpenAIEmbeddingProvider(build_llm(settings, host, identity))
