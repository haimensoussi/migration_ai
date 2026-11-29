"""Contrat VectorStoreProvider (V0.3, lot V3-07) : index de passages, recherche vectorielle et hybride."""
from __future__ import annotations

from typing import Any, Mapping, Protocol, Sequence, TypedDict, runtime_checkable


class VectorItem(TypedDict, total=False):
    id: str
    text: str
    vector: list[float]
    metadata: dict[str, Any]


class Hit(TypedDict):
    id: str
    score: float
    text: str
    metadata: dict[str, Any]


@runtime_checkable
class VectorStoreProvider(Protocol):
    def upsert(self, index: str, items: Sequence[VectorItem]) -> int: ...
    def query(self, index: str, vector: Sequence[float] | None = None, text: str | None = None, k: int = 5,
              filters: Mapping[str, Any] | None = None) -> list[Hit]: ...
    def delete(self, index: str, ids: Sequence[str]) -> int: ...
