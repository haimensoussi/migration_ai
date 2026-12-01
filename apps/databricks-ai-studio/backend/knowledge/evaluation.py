"""V1 L7b — Évaluation de la qualité RAG sur un jeu de référence (questions, document et localisation attendus).

Mesures : rang du bon passage (hit@1, hit@k, MRR), exactitude de la citation (document + page), couverture des
mots attendus dans l'extrait, et absence de fuite (aucun extrait d'une collection interdite à l'utilisateur).
Les seuils d'acceptation sont des propositions « à valider » par le Data Office.
"""
from __future__ import annotations

import json
import time
import unicodedata
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

PROPOSED_THRESHOLDS = {"hit_at_k": 0.8, "mrr": 0.6, "citations_exactes": 0.8, "fuites": 0, "statut": "à valider"}
SETS_DIR = Path(__file__).resolve().parent / "reference_sets"


def _n(s: str) -> str:
    t = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


@dataclass
class Case:
    question: str
    document: str = ""                      # nom de fichier attendu
    localisation: str = ""                  # ex. « page 3 »
    mots: list = field(default_factory=list)
    sans_reponse: bool = False              # question hors corpus : aucun extrait pertinent attendu


def load_set(name: str) -> dict:
    data = json.loads((SETS_DIR / f"{name}.json").read_text(encoding="utf-8"))
    data["cas"] = [Case(**c) for c in data["cas"]]
    return data


def available_sets() -> list[str]:
    return sorted(p.stem for p in SETS_DIR.glob("*.json"))


def run(search: Callable[[str], dict], cases: Sequence[Case], k: int = 5,
        forbidden_collections: Sequence[str] = ()) -> dict:
    rows, leaks = [], 0
    for c in cases:
        t0 = time.monotonic()
        res = search(c.question)
        hits = res.get("resultats") or []
        leak = [h for h in hits if h.get("collection_id") in set(forbidden_collections)]
        leaks += len(leak)
        rank = next((i for i, h in enumerate(hits[:k], 1) if (not c.document or h.get("document") == c.document)
                     and (not c.localisation or h.get("localisation") == c.localisation)), None)
        top = hits[0] if hits else {}
        cov = (sum(1 for w in c.mots if _n(w) in _n(" ".join(h.get("extrait", "") for h in hits[:k])))
               / len(c.mots)) if c.mots else None
        rows.append({"question": c.question, "attendu": f"[{c.document}, {c.localisation}]" if c.document else "—",
                     "rang": rank, "citation_top": top.get("citation"), "couverture_mots": cov,
                     "sans_reponse_attendu": c.sans_reponse, "nb_resultats": len(hits), "fuites": len(leak),
                     "injections": sum(1 for h in hits if h.get("alerte_injection")),
                     "duree_ms": int((time.monotonic() - t0) * 1000)})
    answerable = [r for r in rows if not r["sans_reponse_attendu"]]
    n = max(1, len(answerable))
    m = {"cas": len(rows), "hit_at_1": round(sum(1 for r in answerable if r["rang"] == 1) / n, 3),
         "hit_at_k": round(sum(1 for r in answerable if r["rang"]) / n, 3),
         "mrr": round(sum(1 / r["rang"] for r in answerable if r["rang"]) / n, 3),
         "citations_exactes": round(sum(1 for r in answerable if r["rang"] == 1) / n, 3),
         "couverture_mots": round(sum(r["couverture_mots"] or 0 for r in answerable) / n, 3),
         "hors_corpus_sans_resultat": sum(1 for r in rows if r["sans_reponse_attendu"] and r["nb_resultats"] == 0),
         "hors_corpus": sum(1 for r in rows if r["sans_reponse_attendu"]), "fuites": leaks, "k": k}
    t = PROPOSED_THRESHOLDS
    m["conforme_aux_seuils_proposes"] = (m["hit_at_k"] >= t["hit_at_k"] and m["mrr"] >= t["mrr"]
                                         and m["citations_exactes"] >= t["citations_exactes"] and leaks == 0)
    return {"metriques": m, "cas": rows, "seuils_proposes": t}


class EvaluationLog:
    def __init__(self, data: Any, table: Callable[[str], str]):
        self.data, self.t = data, table

    def record(self, set_name: str, collections: Sequence[str], user: str, report: dict, engine: str) -> str:
        rid = "E-" + uuid.uuid4().hex[:10].upper()
        self.data.execute(f"INSERT INTO {self.t('kc_evaluations')} (run_id, set_name, collections, engine, metrics, "
                          "cases, run_by, run_at) VALUES (:r, :s, :c, :e, :m, :k, :u, current_timestamp())",
                          {"r": rid, "s": set_name, "c": json.dumps(list(collections)), "e": engine,
                           "m": json.dumps(report["metriques"], ensure_ascii=False),
                           "k": json.dumps(report["cas"], ensure_ascii=False)[:60000], "u": user})
        return rid

    def history(self, limit: int = 20) -> list[dict]:
        return self.data.query(f"SELECT run_id, set_name, collections, engine, metrics, run_by, run_at FROM "
                               f"{self.t('kc_evaluations')} ORDER BY run_at DESC LIMIT {int(limit)}")["rows"]
