"""Couche 4 — VectorStoreProvider sur Mosaic AI Vector Search (index Direct Access), identité de la session."""
from __future__ import annotations

import json
from typing import Any, Mapping, Sequence

from backend.providers.errors import DataError, DataPermissionError, ProviderConfigError
from backend.providers.vector_store import Hit, VectorItem

COLUMNS = ["id", "text", "metadata"]


def _err(e: Exception, index: str) -> Exception:
    t = str(e)
    if "PERMISSION_DENIED" in t or "403" in t:
        return DataPermissionError(f"Accès refusé à l'index {index}.")
    return DataError(f"Vector Search en échec sur {index} ({type(e).__name__}).")


class DatabricksVectorStore:
    def __init__(self, indexes: Any, columns: Sequence[str] | None = None):
        """columns : (identifiant, texte, autres...) ; défaut id/text/metadata (index DISCOVERY). Recette réelle
        V0.3 : les index existants (ex. corisk_chunks_index : chunk_id, content, ...) ont leurs propres colonnes."""
        self.indexes = indexes
        self.columns = list(columns or COLUMNS)
        if len(self.columns) < 2:
            raise ProviderConfigError("Colonnes Vector Search : identifiant et texte au minimum.")

    def upsert(self, index: str, items: Sequence[VectorItem]) -> int:
        rows = [{"id": i["id"], "text": i.get("text", ""), "vector": list(i["vector"]),
                 "metadata": json.dumps(i.get("metadata") or {}, ensure_ascii=False)} for i in items]
        try:
            self.indexes.upsert_data_vector_index(index_name=index, inputs_json=json.dumps(rows))
        except Exception as e:
            raise _err(e, index) from None
        return len(rows)

    def query(self, index: str, vector: Sequence[float] | None = None, text: str | None = None, k: int = 5,
              filters: Mapping[str, Any] | None = None) -> list[Hit]:
        if vector is None and not text:
            raise ProviderConfigError("Recherche vectorielle sans vecteur ni texte.")
        kw: dict[str, Any] = {"index_name": index, "columns": self.columns, "num_results": int(k)}
        if vector is not None:
            kw["query_vector"] = list(vector)
        if text:
            kw["query_text"] = text
            if vector is not None:
                kw["query_type"] = "HYBRID"
        if filters:
            kw["filters_json"] = json.dumps(dict(filters))
        try:
            r = self.indexes.query_index(**kw)
        except Exception as e:
            raise _err(e, index) from None
        rows = getattr(getattr(r, "result", None), "data_array", None) or []
        hits: list[Hit] = []
        for row in rows:          # colonnes demandées puis score
            extra = self.columns[2:]
            if extra == ["metadata"]:
                try:
                    meta = json.loads(row[2] or "{}")
                except (TypeError, ValueError):
                    meta = {}
            else:
                meta = {c: row[2 + i] for i, c in enumerate(extra) if 2 + i < len(row) - 1}
            hits.append({"id": str(row[0]), "text": row[1] or "", "metadata": meta, "score": float(row[-1])})
        return hits

    def delete(self, index: str, ids: Sequence[str]) -> int:
        try:
            self.indexes.delete_data_vector_index(index_name=index, primary_keys=list(ids))
        except Exception as e:
            raise _err(e, index) from None
        return len(ids)
