"""V1 L7a (FB39, FB63) — Outils documentaires de HAKIM : collections, recherche citée, résumé et comparaison.
Lecture seule ; chaque appel est filtré par les collections visibles de l'utilisateur (KC5)."""
from __future__ import annotations

from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.tool_registry import ToolContext, ToolError
from backend.knowledge.access import balise
from tools.hakim_tools import _p


def _kc(ctx: ToolContext):
    p = _p(ctx)
    if not p.knowledge:
        raise ToolError("Knowledge Center indisponible dans cette session.")
    center, keys, admin = p.knowledge
    return p, center, keys, admin


def lister_collections(ctx: ToolContext) -> dict:
    p, kc, keys, admin = _kc(ctx)
    cols = kc.visible(p.user, keys, admin)
    docs = kc.documents([c["collection_id"] for c in cols])
    return {"collections": [{"id": c["collection_id"], "nom": c["name"], "visibilite": c["visibility"],
                             "documents": sum(1 for d in docs if d["collection_id"] == c["collection_id"]),
                             "indexes": sum(1 for d in docs if d["collection_id"] == c["collection_id"]
                                            and d["status"] == "indexe")} for c in cols],
            "documents": [{"id": d["doc_id"], "nom": d["file_name"], "collection": d["collection_id"],
                           "statut": d["status"]} for d in docs[:100]]}


def rechercher_documents(ctx: ToolContext, question: str, collections: list | None = None, k: int = 5) -> dict:
    p, kc, keys, admin = _kc(ctx)
    try:
        return balise(kc.search(question, p.user, keys, admin, collections or None, k=max(1, min(int(k or 5), 10))))
    except (DataPermissionError, ProviderConfigError) as e:
        raise ToolError(str(e)) from e


def analyser_documents(ctx: ToolContext, documents: list, mode: str = "resume") -> dict:
    p, kc, keys, admin = _kc(ctx)
    try:
        return kc.analyse(list(documents or []), p.user, keys, admin, mode=mode)
    except (DataPermissionError, ProviderConfigError) as e:
        raise ToolError(str(e)) from e
