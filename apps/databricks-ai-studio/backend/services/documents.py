"""DocumentService (V0.3, lot V3-08) : lecture, découpage, indexation et recherche de documents.

Service Python (pas un Provider) assemblé sur StorageProvider, EmbeddingProvider et VectorStoreProvider.
Les formats binaires (PDF, DOCX, images) sont analysés par ai_parse_document via le DataProvider (décision RAG
validée) ; le texte brut est lu directement. Aucun SDK.
"""
from __future__ import annotations

import json
import re
from typing import Any, Mapping, Sequence

from backend.providers.errors import CapabilityNotSupported, ProviderConfigError

TEXT_EXT = (".txt", ".md", ".csv", ".json")
_VOLUME = re.compile(r"^/Volumes/[A-Za-z0-9_\-./ ]+$")
DEFAULT_EMBEDDING_MODEL = "databricks-qwen3-embedding-0-6b"


def chunk_text(text: str, size: int = 1200, overlap: int = 150) -> list[str]:
    """Passages d'au plus ``size`` caractères, coupés aux paragraphes puis aux phrases, avec recouvrement."""
    if size <= overlap or overlap < 0:
        raise ProviderConfigError("Paramètres de découpage invalides (size > overlap >= 0).")
    paras = [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]
    pieces: list[str] = []
    for p in paras:
        if len(p) <= size:
            pieces.append(p)
            continue
        for s in re.split(r"(?<=[.!?;])\s+", p):
            while len(s) > size:
                pieces.append(s[:size]); s = s[size - overlap:]
            if s:
                pieces.append(s)
    chunks, cur = [], ""
    for piece in pieces:
        if cur and len(cur) + 1 + len(piece) > size:
            chunks.append(cur)
            cur = (cur[-overlap:] + " " if overlap else "") + piece
            cur = cur[-size:]
        else:
            cur = f"{cur} {piece}".strip() if cur else piece
    if cur:
        chunks.append(cur)
    return chunks


class DocumentService:
    def __init__(self, *, storage: Any = None, embedding: Any = None, vector_store: Any = None, data: Any = None,
                 embedding_model: str = DEFAULT_EMBEDDING_MODEL):
        self.storage, self.embedding, self.vector_store, self.data = storage, embedding, vector_store, data
        self.embedding_model = embedding_model

    def _need(self, name: str) -> Any:
        dep = getattr(self, name)
        if dep is None:
            raise CapabilityNotSupported(f"DocumentService : Provider {name} non configuré.")
        return dep

    def read_text(self, path: str) -> str:
        if path.lower().endswith(TEXT_EXT):
            return self._need("storage").read(path).decode("utf-8", "replace")
        return self.parse_document(path)

    def parse_document(self, path: str) -> str:
        """Texte d'un document binaire via ai_parse_document (exécuté avec l'identité du DataProvider)."""
        data = self._need("data")
        if not _VOLUME.match(path or "") or ".." in path.split("/") or "'" in path:
            raise ProviderConfigError(f"Chemin de Volume invalide : {path!r}")
        r = data.query(f"SELECT ai_parse_document(content) AS parsed FROM read_files('{path}', format => 'binaryFile')",
                       row_limit=1)
        rows = r.get("rows") or []
        if not rows:
            return ""
        parsed = rows[0].get("parsed")
        if isinstance(parsed, str):
            try:
                parsed = json.loads(parsed)
            except ValueError:
                return parsed
        elements = ((parsed or {}).get("document") or {}).get("elements") or []
        return "\n\n".join(str(e.get("content") or "").strip() for e in elements if (e.get("content") or "").strip())

    def ingest_text(self, doc_id: str, text: str, index: str, metadata: Mapping[str, Any] | None = None,
                    size: int = 1200, overlap: int = 150) -> int:
        chunks = chunk_text(text, size, overlap)
        if not chunks:
            return 0
        vectors = self._need("embedding").embed(chunks, self.embedding_model)
        items = [{"id": f"{doc_id}#{i:04d}", "text": c, "vector": v,
                  "metadata": {**dict(metadata or {}), "doc_id": doc_id, "chunk": i}}
                 for i, (c, v) in enumerate(zip(chunks, vectors))]
        return self._need("vector_store").upsert(index, items)

    def ingest_file(self, path: str, index: str, doc_id: str | None = None,
                    metadata: Mapping[str, Any] | None = None) -> int:
        return self.ingest_text(doc_id or path, self.read_text(path), index, {**dict(metadata or {}), "source": path})

    def search(self, index: str, query: str, k: int = 5, filters: Mapping[str, Any] | None = None,
               hybrid: bool = True) -> list[dict]:
        vec = self._need("embedding").embed([query], self.embedding_model)[0]
        return self._need("vector_store").query(index, vector=vec, text=query if hybrid else None, k=k,
                                                filters=filters)
