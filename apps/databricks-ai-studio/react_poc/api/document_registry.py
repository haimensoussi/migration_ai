"""Livrables multi-formats dans le registre existant (Business Deliverables Registry : backend.eia.deliverables sur
ArtifactStore, table shared_artifacts, type « livrable »). Aucun nouveau registre ni nouvelle table.

Chaque document produit dans le Chat ou HAKIM est publié en version (n+1 si même titre et même producteur) avec son
Workspace, son AI Employee producteur, sa mission, ses sources, ses formats, sa version et son statut de validation.
Le registre conserve le résultat structuré (jamais un fichier) : tout format est régénéré à la demande, sans nouveau
calcul. Limite du registre (40 000 caractères) : les tableaux sont réduits si besoin, et le document est alors marqué
« extrait » (le fichier complet reste téléchargeable dans la conversation).
"""
from __future__ import annotations

import hashlib
import json
import re

from react_poc.api import host as H

CAPACITE = "document"
NATURE = "document_multiformat"


def _registry():
    from backend.eia import deliverables as dl
    from backend.runtime.artifacts import ArtifactStore, MAX_PAYLOAD
    return dl, dl.DeliverableRegistry(ArtifactStore(H.app_providers().data, H.settings().full_name)), MAX_PAYLOAD


def _fit(d: dict, limit: int) -> tuple[dict, bool]:
    """Document qui tient dans le registre : lignes des tableaux réduites (200 -> 50 -> 20 -> 5) si nécessaire."""
    if len(json.dumps(d, ensure_ascii=False, default=str)) < limit - 4000:
        return d, False
    for n in (50, 20, 5, 0):
        secs = []
        for s in d["sections"]:
            s2 = dict(s)
            for k in ("tableau", "graphique"):
                if isinstance(s.get(k), dict):
                    s2[k] = {**s[k], "lignes": list(s[k].get("lignes") or [])[:n]}
            secs.append(s2)
        d2 = {**d, "sections": secs}
        if len(json.dumps(d2, ensure_ascii=False, default=str)) < limit - 4000:
            return d2, True
    return {**d, "sections": [{**s, "tableau": None, "graphique": None} for s in d["sections"]]}, True


def doc_id(d: dict) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (d.get("titre") or "livrable").lower()).strip("-")[:40]
    h = hashlib.sha1(f"{d.get('titre')}|{d.get('producteur')}".encode()).hexdigest()[:8]
    return f"doc-{slug}-{h}"


def persist(sess: H.UserSession, entry: dict, mission: str = "") -> dict:
    """Publie le document (entrée de hakim_outputs.register_document) ; renvoie {ref, version} ou {erreur}."""
    try:
        dl, reg, limit = _registry()
        d = {**entry["document"], "workspace": entry["document"].get("workspace") or getattr(sess, "workspace_id", "")}
        stored, cut = _fit(d, limit)
        computed = any(s.get("graphique") for s in d["sections"])
        contract = {"id": doc_id(d), "capacite": CAPACITE, "nom": d["titre"], "producteur": d["producteur"],
                    "mission": mission[:300] or d.get("modele_libelle") or "", "objectif": d.get("modele_libelle", ""),
                    "sources": d.get("sources") or [], "domaine": d.get("workspace") or ""}
        rec = dl.make_record(contract, {"document": stored, "formats": entry.get("formats") or [], "extrait": cut},
                             proof="L1" if computed else "L2", producer=d["producteur"], valid_hours=24 * 30)
        rec.update(nature=NATURE, workspace=d.get("workspace") or "", formats=entry.get("formats") or [])
        out = reg.publish_version(rec, sess.email, "", "prive", workspace_keys=sess.workspace_keys())
        entry["ref"], entry["version"] = out["ref"], out["version"]
        return {"ref": out["ref"], "version": out["version"], "extrait": cut}
    except Exception as e:  # noqa: BLE001 - registre indisponible : le livrable reste téléchargeable dans la conversation
        return {"erreur": f"Enregistrement dans le registre impossible : {e}"}


def history(sess: H.UserSession, workspace: str = "") -> list[dict]:
    """Historique des livrables multi-formats visibles par l'utilisateur (plus récents d'abord)."""
    _, reg, _ = _registry()
    out = []
    for p in reg.records(sess.email, sess.workspace_keys()):
        if p.get("nature") != NATURE or (workspace and p.get("workspace") != workspace):
            continue
        doc = (p.get("resultat") or {}).get("document") or {}
        out.append({"ref": p["ref"], "id": p.get("id"), "titre": p.get("nom"), "producteur": p.get("producteur"),
                    "mission": p.get("mission"), "workspace": p.get("workspace"), "version": p.get("version"),
                    "statut": p.get("validation"), "preuve": p.get("preuve"), "produit_le": p.get("produit_le"),
                    "sources": p.get("sources") or [], "formats": p.get("formats") or [],
                    "modele": doc.get("modele_libelle", ""), "extrait": bool((p.get("resultat") or {}).get("extrait")),
                    "reutilisations": len(p.get("reutilisations") or [])})
    return sorted(out, key=lambda r: r.get("produit_le") or "", reverse=True)


def stored_document(sess: H.UserSession, ref: str) -> dict | None:
    """Document d'une version du registre (visibilité contrôlée par le registre) ; None si absent ou non visible."""
    _, reg, _ = _registry()
    for p in reg.records(sess.email, sess.workspace_keys()):
        if p.get("ref") == ref and p.get("nature") == NATURE:
            return (p.get("resultat") or {}).get("document")
    return None
