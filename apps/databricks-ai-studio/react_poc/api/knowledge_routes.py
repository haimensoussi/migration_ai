"""Lot 4 : Knowledge Center (views/knowledge_center.py), meme Core : KnowledgeCenter, evaluation, access.preset,
AgentExtensions. Droits, indexation, citations et anti-fuite restent dans le Core. Depot en JSON base64 (pas de
dependance multipart). Recherche citee et analyse : resultats ici, reponse redigee par HAKIM (pre-remplissage).
"""
from __future__ import annotations

import base64
import binascii

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from react_poc.api import host as H
from react_poc.api.migration_routes import _call, ok, session

router = APIRouter(prefix="/api/kc")
VIS = {"prive": "Priv\u00e9e", "workspace": "Workspace", "entreprise": "Entreprise"}
MAX_BYTES = 25 * 1024 * 1024


def _ctx(sess: H.UserSession):
    kc = _call("Knowledge Center indisponible", sess.knowledge_center)
    return kc, sess.workspace_keys(), H.knowledge_admin(sess.email)


def _visible(sess: H.UserSession) -> tuple:
    kc, keys, admin = _ctx(sess)
    cols = _call("Knowledge Center indisponible", lambda: kc.visible(sess.email, keys, admin))
    return kc, keys, admin, {c["collection_id"]: c for c in cols}


def _wk(sess: H.UserSession) -> str:
    aw = sess.active_workspace()
    return aw.workspace.key if aw else ""


def _read(cid: str, by_id: dict) -> dict:
    if cid not in by_id:
        raise HTTPException(404, "Collection introuvable ou non accessible.")
    return by_id[cid]


@router.get("")
def overview(sess: H.UserSession = Depends(session)):
    from backend.knowledge import evaluation as KE
    from backend.knowledge import extraction as X
    kc, keys, admin, by_id = _visible(sess)
    cols = [{**c, "modifiable": kc.can_write(c, sess.email, keys, admin)} for c in by_id.values()]
    try:
        hist = H.evaluation_log().history()
    except Exception:  # noqa: BLE001 - historique facultatif (comme Streamlit)
        hist = []
    return ok({"collections": cols, "moteur": f"Vector Search hybride ({kc.index})" if kc.index else
               "plein texte (index Vector Search non configur\u00e9)", "visibilites": VIS, "workspace": _wk(sess),
               "formats": sorted(X.FORMATS), "jeux": KE.available_sets(), "seuils": KE.PROPOSED_THRESHOLDS,
               "historique": hist})


class CollectionBody(BaseModel):
    name: str
    description: str = ""
    visibility: str = "workspace"


@router.post("/collections")
def create_collection(body: CollectionBody, sess: H.UserSession = Depends(session)):
    """F110 : nouvelle collection (visibilite privee, Workspace actif ou entreprise)."""
    if body.visibility not in VIS:
        raise HTTPException(400, "Visibilit\u00e9 : prive, workspace ou entreprise.")
    kc, _, _ = _ctx(sess)
    return ok(_call("Cr\u00e9ation impossible", lambda: kc.create_collection(body.name, sess.email, body.visibility,
                                                                           _wk(sess), body.description), 400))


@router.get("/collections/{cid}/documents")
def documents(cid: str, sess: H.UserSession = Depends(session)):
    kc, _, _, by_id = _visible(sess)
    _read(cid, by_id)
    return ok(_call("Lecture des documents impossible", lambda: kc.documents([cid])))


class UploadBody(BaseModel):
    files: list[dict]                       # [{"name": ..., "content_b64": ...}]


@router.post("/collections/{cid}/upload")
def upload(cid: str, body: UploadBody, sess: H.UserSession = Depends(session)):
    """F111 : depot puis indexation, fichier par fichier ; un echec n'empeche pas les suivants."""
    kc, keys, admin, by_id = _visible(sess)
    if not kc.can_write(_read(cid, by_id), sess.email, keys, admin):
        raise HTTPException(403, "D\u00e9p\u00f4t r\u00e9serv\u00e9 au propri\u00e9taire et aux membres du Workspace de la collection.")
    out = []
    for f in body.files:
        name = str(f.get("name") or "")
        try:
            raw = base64.b64decode(str(f.get("content_b64") or ""), validate=True)
            if not raw or len(raw) > MAX_BYTES:
                raise ValueError(f"taille invalide (1 octet \u00e0 {MAX_BYTES // (1024 * 1024)} Mo)")
            d = kc.upload(cid, name, raw, sess.email, keys, admin)
            if d.get("inchange"):
                out.append({"fichier": name, "statut": "inchange", "detail": "d\u00e9j\u00e0 index\u00e9"})
                continue
            r = kc.index_document(d["doc_id"])
            out.append({"fichier": name, "statut": r["status"], "passages": r.get("chunks"), "detail": r.get("error") or ""})
        except (binascii.Error, Exception) as e:  # noqa: BLE001 - fichier par fichier, message d'origine
            out.append({"fichier": name, "statut": "echec", "detail": str(e)})
    return ok({"resultats": out})


def _doc(kc, cid: str, did: str) -> dict:
    d = next((x for x in kc.documents([cid]) if x["doc_id"] == did), None)
    if d is None:
        raise HTTPException(404, "Document introuvable dans cette collection.")
    return d


@router.post("/collections/{cid}/documents/{did}/reindex")
def reindex(cid: str, did: str, sess: H.UserSession = Depends(session)):
    kc, keys, admin, by_id = _visible(sess)
    if not kc.can_write(_read(cid, by_id), sess.email, keys, admin):
        raise HTTPException(403, "R\u00e9serv\u00e9 aux r\u00e9dacteurs de la collection.")
    _doc(kc, cid, did)
    return ok(_call("R\u00e9indexation impossible", lambda: kc.index_document(did), 400))


@router.delete("/collections/{cid}/documents/{did}")
def delete_document(cid: str, did: str, sess: H.UserSession = Depends(session)):
    kc, keys, admin, by_id = _visible(sess)
    _read(cid, by_id)
    _doc(kc, cid, did)
    _call("Suppression impossible", lambda: kc.delete_document(did, sess.email, keys, admin), 400)
    return ok({"ok": True})


class SearchBody(BaseModel):
    question: str
    collections: list[str] = []
    k: int = 5
    rerank: bool = True


@router.post("/search")
def search(body: SearchBody, sess: H.UserSession = Depends(session)):
    """F112 : recherche citee, restreinte aux collections accessibles (le Core filtre aussi)."""
    if not body.question.strip():
        raise HTTPException(400, "Saisissez une question.")
    kc, keys, admin, by_id = _visible(sess)
    pick = [c for c in body.collections if c in by_id] or None
    k = max(1, min(10, body.k))
    return ok(_call("Recherche impossible", lambda: kc.search(body.question, sess.email, keys, admin, pick, k=k,
                                                              use_rerank=body.rerank), 400))


@router.get("/indexed")
def indexed(sess: H.UserSession = Depends(session)):
    """F113 : documents indexes des collections accessibles (choix pour l'analyse par HAKIM)."""
    kc, _, _, by_id = _visible(sess)
    return ok([{"doc_id": d["doc_id"], "file_name": d["file_name"], "collection": by_id.get(d.get("collection_id"), {}).get("name")}
               for d in _call("Lecture impossible", lambda: kc.documents(list(by_id))) if d["status"] == "indexe"])


class EvalBody(BaseModel):
    jeu: str
    collections: list[str]
    k: int = 5


@router.post("/evaluate")
def evaluate(body: EvalBody, sess: H.UserSession = Depends(session)):
    """F114 : evaluation sur un jeu de reference (rang, citation, couverture, fuites), journalisee si possible."""
    from backend.knowledge import evaluation as KE
    if body.jeu not in KE.available_sets():
        raise HTTPException(400, "Jeu de r\u00e9f\u00e9rence inconnu.")
    kc, keys, admin, by_id = _visible(sess)
    cols = [c for c in body.collections if c in by_id]
    if not cols:
        raise HTTPException(400, "Choisissez au moins une collection accessible.")
    k = max(1, min(10, body.k))
    ref = KE.load_set(body.jeu)
    rep = _call("\u00c9valuation impossible", lambda: KE.run(lambda q: kc.search(q, sess.email, keys, admin, cols, k=k), ref["cas"], k=k), 400)
    try:
        rid, err = H.evaluation_log().record(body.jeu, cols, sess.email, rep, "vector" if kc.index else "plein_texte"), ""
    except Exception as e:  # noqa: BLE001 - resultat affiche meme si le journal echoue (comme Streamlit)
        rid, err = "", str(e)
    return ok({**rep, "description": ref.get("description"), "evaluation_id": rid, "journal_erreur": err})


class AgentBody(BaseModel):
    nom: str = "Agent documentaire"
    collections: list[str]


@router.post("/agent")
def knowledge_agent(body: AgentBody, sess: H.UserSession = Depends(session)):
    """F115 : Knowledge Agent en brouillon (preset du Core : un outil en lecture, reponses citees)."""
    from backend import personas as PP
    from backend.knowledge import access as KA
    kc, keys, admin, by_id = _visible(sess)
    cols = [c for c in body.collections if c in by_id]
    if not cols or not body.nom.strip():
        raise HTTPException(400, "Nom et au moins une collection accessible requis.")

    def create():
        meta, cfg = KA.preset(body.nom[:80], [by_id[c]["name"] for c in cols], H.settings().default_model,
                              handle=PP.suggest_handle(body.nom))
        aid = H.repository().create_agent(meta, cfg, sess.email, "brouillon")
        H.agent_extensions().save(aid, _wk(sess), cols, sess.email, list(by_id), keys)
        sess.refresh_data()
        return {"agent_id": aid, "nom": body.nom}
    return ok(_call("Cr\u00e9ation impossible", create, 400))
