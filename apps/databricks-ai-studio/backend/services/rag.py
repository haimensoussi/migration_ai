"""RAG de bout en bout (V0.3) : question -> recherche hybride -> réponse sourcée par le LLM du Provider.

Le modèle ne reçoit que les passages retrouvés ; la réponse cite ses sources [n]. Sans passage pertinent, aucune
réponse n'est inventée. Aucun SDK : DocumentService + LLMProvider + call_model (mesuré par l'observabilité).
"""
from __future__ import annotations

import re
from typing import Any, Mapping

from backend.llm_calls import call_model
from backend.services.documents import DocumentService

SYSTEM = ("Tu réponds uniquement à partir des extraits fournis, en français. Cite chaque information avec la référence "
          "[n] de l'extrait. Si les extraits ne contiennent pas la réponse, dis-le explicitement.")
NO_ANSWER = "Aucun document indexé ne permet de répondre à cette question."


class RagService:
    def __init__(self, documents: DocumentService, llm: Any, model: str, *, k: int = 5, min_score: float = 0.0,
                 max_context_chars: int = 12000):
        self.documents, self.llm, self.model = documents, llm, model
        self.k, self.min_score, self.max_context_chars = k, min_score, max_context_chars

    def context(self, hits: list[dict]) -> str:
        parts, size = [], 0
        for i, h in enumerate(hits, 1):
            src = (h.get("metadata") or {}).get("source") or (h.get("metadata") or {}).get("doc_id") or h["id"]
            block = f"[{i}] (source : {src})\n{h['text']}"
            if size + len(block) > self.max_context_chars:
                break
            parts.append(block)
            size += len(block)
        return "\n\n".join(parts)

    def answer(self, index: str, question: str, filters: Mapping[str, Any] | None = None) -> dict:
        hits = [h for h in self.documents.search(index, question, k=self.k, filters=filters)
                if h.get("score", 0) >= self.min_score]
        if not hits:
            return {"answer": NO_ANSWER, "sources": [], "used": []}
        ctx = self.context(hits)
        resp = call_model(self.llm, self.model, [{"role": "system", "content": SYSTEM},
                                                  {"role": "user", "content": f"Extraits :\n{ctx}\n\nQuestion : {question}"}],
                          temperature=0.0)
        text = resp["message"].get("content") or ""
        cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", text) if 0 < int(n) <= len(hits)})
        sources = [{"ref": i, "id": hits[i - 1]["id"], "score": hits[i - 1].get("score"),
                    "source": (hits[i - 1].get("metadata") or {}).get("source")} for i in range(1, len(hits) + 1)]
        return {"answer": text, "sources": sources, "used": cited}
