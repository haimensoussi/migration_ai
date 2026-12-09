"""Routes RUN - TRANSFORM - GROW - Gouvernance de l'API DISCOVERY : exposition des services existants du Core.

Aucune regle metier ici. Chaque route appelle un service deja utilise par l'application Streamlit (DecisionCenter,
ActionCenter, LearningCenter, marketplace, business_skills, sector_packs, CapabilityRegistry, TransformationService,
KnowledgeCenter, AgentRepository). Un service indisponible renvoie une erreur explicite, jamais une donnee de repli.
Les capacites reservees du registre (GROWTH_STRATEGY, ENT_TWIN, PHYSICAL_CORE, TWIN_SYNC) sont renvoyees avec
l'etat "a_venir" : elles ne sont jamais presentees comme operationnelles.
"""
from __future__ import annotations

import json
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from react_poc.api import coverage_registry as COV
from react_poc.api import host as H
from react_poc.api import navigation as NAV

router = APIRouter(prefix="/api")

# Organisation cible de l'entite GROW, telle que decrite par le porteur du produit (2026-12-08).
# Ce n'est pas un registre d'agents : aucun de ces agents n'existe encore, l'etat est donc "a_venir".
GROW_TEAM = (
    ("Strategy & Growth Manager", "Pilote l'entit\u00e9 sous la supervision de HAKIM."),
    ("SWOT Analysis Agent", "Analyse forces, faiblesses, opportunit\u00e9s et menaces."),
    ("Strategy & Growth Agent", "Propose des orientations et des plans de d\u00e9veloppement."),
    ("Performance Agent", "Suit les r\u00e9sultats et les \u00e9carts aux objectifs."),
    ("Innovation Agent", "Identifie les opportunit\u00e9s d'innovation."),
    ("Transformation Agent", "Relie la strat\u00e9gie aux plans de transformation."),
    ("Project Manager & Planning Agent", "Planifie les projets et affecte les missions."),
)
GROW_LOOP = ("Comprendre la situation", "Analyser (SWOT)", "Proposer des orientations", "Planifier",
             "Affecter les missions", "Suivre les r\u00e9sultats", "Ajuster")


def _jsonable(v: Any) -> Any:
    return json.loads(json.dumps(v, default=str, ensure_ascii=False))


def ok(v: Any) -> JSONResponse:
    return JSONResponse(_jsonable(v))


def session(request: Request) -> H.UserSession:
    try:
        return H.session_for(request.headers)
    except H.UserAuthMissing as e:
        raise HTTPException(401, str(e)) from e


def _call(label: str, fn: Callable[[], Any]) -> Any:
    """Appel d'un service du Core : 503 explicite si le service est indisponible."""
    try:
        return fn()
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001 - service indisponible : message explicite, aucune donnee inventee
        raise HTTPException(503, f"{label} indisponible : {e}") from e


def _block(fn: Callable[[], Any]) -> dict:
    """Bloc d'une page de synthese : {valeur} ou {erreur} ; un bloc en erreur n'empeche pas les autres."""
    try:
        return {"valeur": fn(), "erreur": ""}
    except Exception as e:  # noqa: BLE001
        return {"valeur": None, "erreur": str(e)}


def _workspaces() -> list[dict]:
    return H.factory_service().workspaces()


# --- Navigation dynamique -------------------------------------------------------------------------------------------
@router.get("/navigation")
def navigation(sess: H.UserSession = Depends(session)):
    try:
        ws, err = _workspaces(), ""
    except Exception as e:  # noqa: BLE001 - le menu s'affiche meme si la Factory est indisponible
        ws, err = [], f"Workspace Factory indisponible : {e}"
    return ok({"groupes": NAV.menu(ws), "couverture": NAV.coverage(), "erreur": err})


# --- Enterprise Home ------------------------------------------------------------------------------------------------
@router.get("/home")
def home(sess: H.UserSession = Depends(session)):
    """Synthese RUN / TRANSFORM / GROW a partir des seuls services reels ; chaque bloc peut etre en erreur."""
    from backend.factory import cockpits as CK
    mv = _block(sess.may_validate)
    may = bool(mv["valeur"])
    keys = _block(sess.workspace_keys)["valeur"] or []

    def enterprise():
        ent = CK.enterprise_cockpit(H.factory_service(), H.org_registry())
        return {"totaux": [{"libelle": k, "valeur": v} for k, v in ent["totaux"]], "workspaces": ent["workspaces"]}

    def decisions():
        rows = sess.decision_center().inbox(sess.email, may, keys)
        return {"ouvertes": len(rows), "m3": sum(1 for r in rows if r.get("write_class") == "M3"),
                "en_retard": sum(1 for r in rows if (r.get("escalade") or {}).get("niveau", 0) > 0),
                "prioritaires": [{"id": r.get("decision_id"), "titre": r.get("title"), "classe": r.get("write_class"),
                                  "statut": r.get("status")} for r in rows[:5]]}

    def actions():
        rows = sess.action_center().list(sess.email, keys, may)
        open_ = [r for r in rows if r.get("status") not in ("executee", "annulee", "echec", "information")]
        return {"en_cours": len(open_), "echecs": sum(1 for r in rows if r.get("status") == "echec"),
                "liste": [{"id": r.get("action_id"), "titre": r.get("title"), "niveau": r.get("level"),
                           "statut": r.get("status")} for r in open_[:5]]}

    return ok({"enterprise": _block(enterprise), "decisions": _block(decisions), "actions": _block(actions),
               "apprentissage": _block(lambda: len(sess.learning_center().inbox(sess.email, keys, may))),
               "grow": {"etat": NAV.A_VENIR if "GROWTH_STRATEGY" in NAV.reserved_capabilities() else NAV.OPERATIONNEL,
                        "detail": CK.GROWTH_STRATEGY},
               "couverture": NAV.coverage(), "fonctionnel": COV.summary()})


@router.get("/coverage")
def coverage(sess: H.UserSession = Depends(session)):
    """Couverture fonctionnelle V1.1 : 132 fonctionnalites de l'ancienne application, etat et lot (recette)."""
    return ok({"resume": COV.summary(), "fonctionnalites": COV.features()})


# --- RUN : Decision Center ------------------------------------------------------------------------------------------
class Verdict(BaseModel):
    verdict: str
    commentaire: str = ""


@router.get("/decisions")
def decisions(sess: H.UserSession = Depends(session)):
    may = sess.may_validate()
    center = _call("Decision Center", sess.decision_center)
    inbox = _call("Decision Center", lambda: center.inbox(sess.email, may, sess.workspace_keys()))
    hist = _call("Historique des d\u00e9cisions", lambda: center.history(50))
    return ok({"valideur": may, "boite": inbox, "historique": hist})


@router.post("/decisions/{decision_id}")
def decide(decision_id: str, body: Verdict, sess: H.UserSession = Depends(session)):
    center = _call("Decision Center", sess.decision_center)
    try:
        return ok(center.decide(decision_id, sess.email, body.verdict, body.commentaire, may_validate=sess.may_validate()))
    except Exception as e:  # noqa: BLE001 - regle du Centre (second regard, motif, droits) : message d'origine
        raise HTTPException(400, str(e)) from e


# --- RUN : Action Center --------------------------------------------------------------------------------------------
class CancelBody(BaseModel):
    motif: str = ""


@router.get("/actions")
def actions(sess: H.UserSession = Depends(session)):
    from backend import action_center as AC
    may, keys = sess.may_validate(), sess.workspace_keys()
    ac = _call("Action Center", sess.action_center)
    return ok({"niveaux": AC.LEVELS, "types": AC.KINDS, "valideur": may,
               "actions": _call("Action Center", lambda: ac.list(sess.email, keys, may)),
               "missions": _call("Missions", lambda: ac.missions(sess.email, keys, may))})


@router.post("/actions/{action_id}/{op}")
def action_op(action_id: str, op: str, body: CancelBody | None = None, sess: H.UserSession = Depends(session)):
    ac = _call("Action Center", sess.action_center)
    try:
        if op == "promote":
            return ok(ac.promote(action_id, sess.email))
        if op == "execute":
            return ok(ac.execute(action_id, sess.email))
        if op == "cancel":
            return ok(ac.cancel(action_id, sess.email, (body.motif if body else "")))
    except Exception as e:  # noqa: BLE001 - regle de l'Action Center (validation N3, motif) : message d'origine
        raise HTTPException(400, str(e)) from e
    raise HTTPException(404, f"Op\u00e9ration inconnue : {op}")


# --- RUN : Learning Center ------------------------------------------------------------------------------------------
@router.get("/learning")
def learning(q: str = "", sess: H.UserSession = Depends(session)):
    from backend import learning as LN
    may, keys = sess.may_validate(), sess.workspace_keys()
    lc = _call("Learning Center", sess.learning_center)
    return ok({"types": LN.KINDS, "valideur": may, "boite": _call("Learning Center", lambda: lc.inbox(sess.email, keys, may)),
               "memoire": _call("M\u00e9moire", lambda: lc.memory(keys, q, 20))})


@router.post("/learning/{lesson_id}")
def learning_decide(lesson_id: str, body: Verdict, sess: H.UserSession = Depends(session)):
    lc = _call("Learning Center", sess.learning_center)
    try:
        return ok(lc.decide(lesson_id, sess.email, body.verdict, body.commentaire, sess.may_validate()))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, str(e)) from e


# --- RUN : Business Cockpits (liste ; le detail reste /api/workspaces/{id}/cockpit) --------------------------------
@router.get("/business-cockpits")
def business_cockpits(sess: H.UserSession = Depends(session)):
    svc, reg = H.factory_service(), H.org_registry()
    rows = []
    for w in _call("Workspace Factory", svc.workspaces):
        if w.get("statut") == "archive":
            continue
        m = svc.find(w["workspace_id"])
        linked = bool(m and m.org_ref and _block(lambda: reg.known(m.org_ref))["valeur"])
        rows.append({"workspace_id": w["workspace_id"], "nom": w["nom"], "domaine": w.get("domaine", ""),
                     "organisation": linked})
    return ok({"cockpits": rows})


# --- TRANSFORM ------------------------------------------------------------------------------------------------------
@router.get("/transformation/plans")
def plans(sess: H.UserSession = Depends(session)):
    rows = _call("Transformation Center", lambda: H.transformation_service().list_plans(sess.email, sess.is_admin()))
    keep = ("plan_id", "name", "owner", "status", "created_at", "updated_at")
    return ok({"plans": [{k: p.get(k) for k in keep} for p in rows if p.get("status") != "archive"]})


@router.get("/skills")
def skills(sess: H.UserSession = Depends(session)):
    from backend import business_skills as BS
    avail = {t.tool_id for t in _call("Registre d'outils", H.cached_tools)}
    return ok({"skills": BS.business_view(avail, "metier" if not sess.is_admin() else "technique")})


@router.get("/maker")
def maker(sess: H.UserSession = Depends(session)):
    """Maker Studio : builders migres en React (memes services du Core que les pages Streamlit de reference)."""
    builders = (("Agent Builder", "/transform/maker/agents", "/resources/agents",
                 "Cr\u00e9er, versionner et soumettre un agent ; copilote de cr\u00e9ation."),
                ("Team Builder", "/transform/eia-factory", "/resources/teams",
                 "D\u00e9couverte, architecture, recette et organigramme d'agents."),
                ("Tool Builder", "/transform/maker/tools", "/resources/tools",
                 "Concevoir, tester puis enregistrer un outil."),
                ("Flux Builder", "/transform/maker/flux", "", "Flux publi\u00e9s, banc de test et demandes."),
                ("Business Skills", "/transform/skills", "/transform/skills", "Comp\u00e9tences m\u00e9tier."),
                ("Validation et publication", "/governance/validation", "",
                 "Demandes de publication \u00e0 d\u00e9cider."),
                ("Tests (Chat & Test)", "/transform/maker/agents", "",
                 "Tester un agent depuis sa fiche (onglet Test)."))
    return ok({"builders": [{"nom": n, "route": route, "catalogue": cat or None, "edition": NAV.OPERATIONNEL,
                             "detail": d} for n, route, cat, d in builders]})


# --- GROW -----------------------------------------------------------------------------------------------------------
@router.get("/grow")
def grow(sess: H.UserSession = Depends(session)):
    """Strategy & Growth Center : etat de la capacite (registre Core) et donnees reelles disponibles."""
    from backend.factory import cockpits as CK
    reserved = NAV.reserved_capabilities()
    cap = reserved.get("GROWTH_STRATEGY")
    portfolio = _block(lambda: [{"plan_id": p.get("plan_id"), "nom": p.get("name"), "statut": p.get("status")}
                                for p in H.transformation_service().list_plans(sess.email, sess.is_admin())
                                if p.get("status") != "archive"])
    perf = _block(lambda: [{"libelle": k, "valeur": v}
                           for k, v in CK.enterprise_cockpit(H.factory_service(), H.org_registry())["totaux"]])
    return ok({"etat": NAV.A_VENIR if cap else NAV.OPERATIONNEL,
               "capacite": cap or {"nom": "Growth & Strategy Factory"}, "detail": CK.GROWTH_STRATEGY,
               "equipe": [{"nom": n, "mission": m, "etat": NAV.A_VENIR if cap else "", "superviseur": "HAKIM"}
                          for n, m in GROW_TEAM],
               "boucle": list(GROW_LOOP), "validation_humaine": True,
               "portefeuille": portfolio, "performance": perf})


# --- Marketplace et ressources partagees ----------------------------------------------------------------------------
@router.get("/marketplace")
def marketplace(q: str = "", kind: str = "", sess: H.UserSession = Depends(session)):
    from backend import marketplace as MK
    agents = [a for a in _call("Registre d'agents", sess.agents)
              if a.get("status") == "publie" or a.get("owner") == sess.email]
    tools = _call("Registre d'outils", H.cached_tools)
    items = MK.search(MK.catalog(agents, tools), q, kind)
    return ok({"elements": items, "types": sorted({i.get("kind", "") for i in items})})


@router.get("/sector-packs")
def sector_packs(sess: H.UserSession = Depends(session)):
    """Packs enregistres via le contrat ; le pack de demonstration n'est jamais active ici."""
    from backend import sector_packs as SP
    out = []
    for p in SP.packs():
        m = p.manifest
        out.append({"id": m.pack_id, "nom": m.name, "version": m.version, "secteur": m.sector, "statut": m.status,
                    "responsable": m.owner, "description": m.description,
                    "contenus": {k: len(getattr(p, k)()) for k in SP.KINDS}, "erreurs": SP.validate(p)})
    return ok({"contrat": SP.CONTRACT_VERSION, "packs": out})


@router.get("/knowledge")
def knowledge(sess: H.UserSession = Depends(session)):
    kc = _call("Knowledge Center", sess.knowledge_center)
    cols = _call("Knowledge Center", lambda: kc.visible(sess.email, sess.workspace_keys(), H.knowledge_admin(sess.email)))
    return ok({"collections": cols})


# --- Gouvernance ----------------------------------------------------------------------------------------------------
@router.get("/capabilities")
def capabilities(sess: H.UserSession = Depends(session)):
    from backend.factory.capabilities import RESERVEE
    reg = _call("Registre de capacit\u00e9s", lambda: H.factory_service().engine.caps)
    return ok({"capacites": [{"id": m.cap_id, "nom": m.name, "version": m.version, "description": m.description,
                              "statut": m.status, "reservee": m.status == RESERVEE, "cible": m.target_version,
                              "dependances": list(m.requires)} for m in reg.list()]})


@router.get("/monitoring")
def monitoring(sess: H.UserSession = Depends(session)):
    repo = H.repository()
    return ok({"outils": _block(repo.tool_call_stats), "latences": _block(repo.turn_latency_stats),
               "recents": _block(lambda: repo.recent_tool_calls(50)),
               "couts": "Consommation des mod\u00e8les (tokens, co\u00fbts) : non disponible (acc\u00e8s au catalogue system requis)."})
