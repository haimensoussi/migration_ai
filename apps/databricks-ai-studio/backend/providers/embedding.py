"""Contrat EmbeddingProvider (V0.3, lot V3-07) : vecteurs de textes, sans SDK."""
from __future__ import annotations

from typing import Protocol, Sequence, runtime_checkable

from backend.providers.errors import LLMError

MAX_BATCH = 64


@runtime_checkable
class EmbeddingProvider(Protocol):
    def embed(self, texts: Sequence[str], model: str) -> list[list[float]]: ...


def check_vectors(vectors: list, n: int) -> list[list[float]]:
    if len(vectors) != n or any(not v or not all(isinstance(x, (int, float)) for x in v) for v in vectors):
        raise LLMError("Réponse d'embedding incohérente (nombre ou format des vecteurs).")
    dims = {len(v) for v in vectors}
    if len(dims) > 1:
        raise LLMError("Vecteurs de dimensions différentes.")
    return [[float(x) for x in v] for v in vectors]


def batches(texts: Sequence[str], size: int = MAX_BATCH):
    for i in range(0, len(texts), size):
        yield list(texts[i:i + size])
