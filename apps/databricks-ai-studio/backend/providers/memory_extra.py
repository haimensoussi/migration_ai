"""Providers de test hors ligne V0.3 : identité fixe, stockage en mémoire, embedding déterministe et index
vectoriel en mémoire (cosinus + BM25 fusionnés par RRF, approche validée en tranche RAG T0).
L'InMemoryVectorStore est aussi utilisable en production pour de petits corpus (aucun SDK)."""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Any, Mapping, Sequence

from backend.providers.embedding import check_vectors
from backend.providers.errors import DataNotFound, ProviderConfigError
from backend.providers.identity import StaticIdentityProvider
from backend.providers.storage import FileInfo, check_path
from backend.providers.vector_store import Hit, VectorItem

_WORD = re.compile(r"[\w']+", re.UNICODE)


def tokens(text: str) -> list[str]:
    return [t.lower() for t in _WORD.findall(text or "") if len(t) > 1]


class MemoryStorage:
    def __init__(self, roots: Sequence[str] = ("/Volumes/test/",)):
        self.roots, self.files = tuple(roots), {}

    def read(self, path: str) -> bytes:
        p = check_path(path, self.roots)
        if p not in self.files:
            raise DataNotFound(f"Fichier introuvable : {p}")
        return self.files[p]

    def write(self, path: str, data: bytes, overwrite: bool = False) -> None:
        p = check_path(path, self.roots)
        if p in self.files and not overwrite:
            raise ProviderConfigError(f"Le fichier existe déjà : {p}")
        self.files[p] = bytes(data)

    def list(self, path: str) -> list[FileInfo]:
        p = check_path(path, self.roots).rstrip("/") + "/"
        return [{"path": k, "name": k[len(p):], "is_dir": False, "size": len(v)}
                for k, v in sorted(self.files.items()) if k.startswith(p) and "/" not in k[len(p):]]

    def delete(self, path: str) -> None:
        self.files.pop(check_path(path, self.roots), None)

    def exists(self, path: str) -> bool:
        return check_path(path, self.roots) in self.files

    def health(self) -> bool:
        return True


class HashEmbeddingProvider:
    """Sac de mots haché sur ``dims`` dimensions, normalisé : déterministe, sans modèle."""

    def __init__(self, dims: int = 64):
        self.dims = dims

    def embed(self, texts: Sequence[str], model: str) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * self.dims
            for tok in tokens(t):
                v[int(hashlib.md5(tok.encode()).hexdigest(), 16) % self.dims] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v] if any(v) else [1.0 / math.sqrt(self.dims)] * self.dims)
        return check_vectors(out, len(texts))

    def health(self) -> bool:
        return True


def _cos(a: Sequence[float], b: Sequence[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


class InMemoryVectorStore:
    RRF_K = 60

    def __init__(self):
        self.indexes: dict[str, dict[str, VectorItem]] = {}

    def upsert(self, index: str, items: Sequence[VectorItem]) -> int:
        ix = self.indexes.setdefault(index, {})
        for i in items:
            if not i.get("id"):
                raise ProviderConfigError("Passage sans identifiant.")
            ix[i["id"]] = {"id": i["id"], "text": i.get("text", ""), "vector": list(i.get("vector") or []),
                           "metadata": dict(i.get("metadata") or {})}
        return len(items)

    def delete(self, index: str, ids: Sequence[str]) -> int:
        ix = self.indexes.get(index, {})
        return sum(1 for i in ids if ix.pop(i, None) is not None)

    def _bm25(self, items: list[VectorItem], query: str, k1: float = 1.5, b: float = 0.75) -> dict[str, float]:
        docs = {i["id"]: tokens(i.get("text", "")) for i in items}
        n = len(docs) or 1
        avg = sum(len(d) for d in docs.values()) / n or 1.0
        df = Counter(t for d in docs.values() for t in set(d))
        scores = {}
        for did, d in docs.items():
            tf, s = Counter(d), 0.0
            for q in set(tokens(query)):
                if tf[q]:
                    idf = math.log(1 + (n - df[q] + 0.5) / (df[q] + 0.5))
                    s += idf * tf[q] * (k1 + 1) / (tf[q] + k1 * (1 - b + b * len(d) / avg))
            if s > 0:
                scores[did] = s
        return scores

    def query(self, index: str, vector: Sequence[float] | None = None, text: str | None = None, k: int = 5,
              filters: Mapping[str, Any] | None = None) -> list[Hit]:
        if vector is None and not text:
            raise ProviderConfigError("Recherche vectorielle sans vecteur ni texte.")
        items = [i for i in self.indexes.get(index, {}).values()
                 if all(i["metadata"].get(f) == v for f, v in (filters or {}).items())]
        rankings = []
        if vector is not None:
            rankings.append(sorted(((i["id"], _cos(vector, i["vector"])) for i in items if i["vector"]),
                                   key=lambda x: -x[1]))
        if text:
            rankings.append(sorted(self._bm25(items, text).items(), key=lambda x: -x[1]))
        if len(rankings) == 1:
            ranked = rankings[0]
        else:                                                  # fusion RRF
            fused: dict[str, float] = {}
            for r in rankings:
                for pos, (did, _) in enumerate(r):
                    fused[did] = fused.get(did, 0.0) + 1.0 / (self.RRF_K + pos + 1)
            ranked = sorted(fused.items(), key=lambda x: -x[1])
        by_id = {i["id"]: i for i in items}
        return [{"id": did, "score": round(float(s), 6), "text": by_id[did]["text"], "metadata": by_id[did]["metadata"]}
                for did, s in ranked[:k]]

    def health(self) -> bool:
        return True


def build_identity(settings: Any, host: Any, identity: str) -> StaticIdentityProvider:
    return StaticIdentityProvider(identity, kind="service" if identity == "app" else "utilisateur")


def build_storage(settings: Any, host: Any, identity: str) -> MemoryStorage:
    return getattr(host, "storage", None) or MemoryStorage()


def build_embedding(settings: Any, host: Any, identity: str) -> HashEmbeddingProvider:
    return HashEmbeddingProvider()


def build_vector_store(settings: Any, host: Any, identity: str) -> InMemoryVectorStore:
    return getattr(host, "vector_store", None) or InMemoryVectorStore()
