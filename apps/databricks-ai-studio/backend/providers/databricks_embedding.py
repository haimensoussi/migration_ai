"""Couche 4 — EmbeddingProvider sur Model Serving (ex. databricks-qwen3-embedding-0-6b), identité de la session."""
from __future__ import annotations

from typing import Any, Sequence

from backend.providers.embedding import batches, check_vectors
from backend.providers.errors import LLMError, LLMPermissionError


class DatabricksEmbeddingProvider:
    def __init__(self, serving: Any):
        self.serving = serving

    def embed(self, texts: Sequence[str], model: str) -> list[list[float]]:
        out: list[list[float]] = []
        for chunk in batches(texts):
            try:
                resp = self.serving.query(name=model, input=chunk)
            except Exception as e:
                text = str(e)
                if "PERMISSION_DENIED" in text or "403" in text:
                    raise LLMPermissionError(f"Accès refusé à l'endpoint d'embedding {model}.") from None
                raise LLMError(f"Échec de l'endpoint d'embedding {model} ({type(e).__name__}).") from None
            data = getattr(resp, "data", None) or []
            out.extend(check_vectors([getattr(d, "embedding", None) or (d.get("embedding") if isinstance(d, dict)
                                      else None) for d in data], len(chunk)))
        return out
