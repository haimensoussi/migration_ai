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
        sess = H.session_for(request.headers)
    except H.UserAuthMissing as e:
        raise HTTPException(401, str(e)) from e
    from react_poc.api import ws_scope              # E : ?workspace= d'un Workspace dont on n'est pas membre : 404
    ws_scope.guard(sess, str(request.path_params.get("wid") or request.query_params.get("workspace") or ""))
    return sess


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
def decisions(workspace: str = "", sess: H.UserSession = Depends(session)):
    may = sess.may_validate()
    center = _call("Decision Center", sess.decision_center)
    inbox = _call("Decision Center", lambda: center.inbox(sess.email, may, sess.workspace_keys()))
    hist = _call("Historique des d\u00e9cisions", lambda: center.history(200 if workspace else 50))
    if workspace:                         # A2 : filtrage serveur sur le périmètre du Workspace courant
        from backend.factory import workspace_scope as WS
        from react_poc.api.ws_scope import scope_for
        sc = scope_for(sess, workspace)
        inbox, hist = WS.decisions(inbox, sc), WS.decisions(hist, sc)[:50]
        return ok({"valideur": may, "boite": inbox, "historique": hist, "workspace": workspace,
                   "perimetre": WS.summary(sc)})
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
def actions(workspace: str = "", sess: H.UserSession = Depends(session)):
    from backend import action_center as AC
    may, keys = sess.may_validate(), sess.workspace_keys()
    ac = _call("Action Center", sess.action_center)
    acts = _call("Action Center", lambda: ac.list(sess.email, keys, may))
    miss = _call("Missions", lambda: ac.missions(sess.email, keys, may))
    if workspace:                         # A2 : actions et missions issues des décisions du Workspace
        from backend.factory import workspace_scope as WS
        from react_poc.api.ws_scope import scope_for
        sc = scope_for(sess, workspace)
        center = _call("Decision Center", sess.decision_center)
        dids = [d.get("decision_id") for d in WS.decisions(
            _call("Historique des d\u00e9cisions", lambda: center.history(500)), sc) if d.get("decision_id")]
        acts, miss = WS.actions(acts, sc, dids), WS.actions(miss, sc, dids)
        return ok({"niveaux": AC.LEVELS, "types": AC.KINDS, "valideur": may, "actions": acts, "missions": miss,
                   "workspace": workspace, "perimetre": WS.summary(sc)})
    return ok({"niveaux": AC.LEVELS, "types": AC.KINDS, "valideur": may, "actions": acts, "missions": miss})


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


# --- Lot 2 : Decision Center (views/decisions.py) -------------------------------------------------------------------
class BatchBody(BaseModel):
    ids: list[str]


@router.post("/decisions-batch")
def decisions_batch(body: BatchBody, sess: H.UserSession = Depends(session)):
    """F46 : validation par lot (RV7) ; le Core n'accepte que des decisions M1 de meme type."""
    may = sess.may_validate()
    if not may:
        raise HTTPException(403, "Validation par lot r\u00e9serv\u00e9e aux valideurs.")
    if not body.ids:
        raise HTTPException(400, "S\u00e9lectionnez au moins une d\u00e9cision.")
    center = _call("Decision Center", sess.decision_center)
    try:
        res = center.decide_batch(body.ids, sess.email, "validee", "Validation par lot", may_validate=may)
    except Exception as e:  # noqa: BLE001 - regle RV7 ou droits : message d'origine
        raise HTTPException(400, str(e)) from e
    return ok({"validees": len(res), "resultats": res})


@router.get("/decisions/{decision_id}/hakim")
def decision_hakim(decision_id: str, sess: H.UserSession = Depends(session)):
    """F47 : texte pre-rempli pour HAKIM (relancer une decision validee, renvoyer une variante avec le commentaire).
    Rien n'est execute : l'utilisateur envoie la demande puis confirme dans HAKIM."""
    center = _call("Decision Center", sess.decision_center)
    r = _call("Decision Center", lambda: center.get(decision_id))
    if r is None:
        raise HTTPException(404, f"D\u00e9cision introuvable : {decision_id}")
    if (r.get("requested_by") or "").lower() != sess.email.lower():
        raise HTTPException(403, "R\u00e9serv\u00e9 au demandeur de la d\u00e9cision.")
    if r.get("status") == "validee":
        text = (f"La d\u00e9cision {r['decision_id']} ({r['title']}) est valid\u00e9e : "
                f"ex\u00e9cute-la avec les m\u00eames arguments : {r.get('payload_json')}")
    elif r.get("status") == "variante":
        text = (f"Variante demand\u00e9e pour {r['decision_id']} ({r['title']}) : "
                f"{r.get('decision_comment')}. Propose une nouvelle version.")
    else:
        raise HTTPException(400, "Seules les d\u00e9cisions valid\u00e9es ou en variante se relancent dans HAKIM.")
    return ok({"texte": text, "statut": r["status"]})


@router.get("/decisions-policy")
def decisions_policy(sess: H.UserSession = Depends(session)):
    """F48 : journal du moteur de politiques (200 dernieres decisions), reserve aux valideurs et administrateurs."""
    if not sess.may_validate():
        raise HTTPException(403, "R\u00e9serv\u00e9 aux valideurs et administrateurs.")
    gate = _call("Moteur de politiques", sess.policy_gate)
    rows = _call("Journal des politiques", lambda: H.app_providers().data.query(
        "SELECT decided_at, principal, action, resource, allowed, enforced, mode, policy_id, reason FROM "
        f"{H.settings().full_name('policy_decisions')} ORDER BY decided_at DESC LIMIT 200").get("rows") or [])
    return ok({"mode": gate.mode, "decisions": rows})


@router.get("/write-classes")
def write_classes(sess: H.UserSession = Depends(session)):
    """F49 : classes d'ecriture (FB42) et classe declaree de chaque outil (lecture seule)."""
    from backend import write_classes as WC
    return ok({"classes": [{"classe": k, "libelle": WC.LABELS[k], **WC.RULES[k]} for k in WC.CLASSES],
               "outils": sorted(({"outil": t, "classe": c} for t, c in WC.EXPLICIT.items()),
                                key=lambda x: (x["classe"], x["outil"]))})


# --- Lot 2 : Action Center, creation d'actions et de missions (views/action_center.py) ----------------------------
def _wk(sess: H.UserSession) -> str:
    aw = sess.active_workspace()
    return aw.workspace.key if aw else ""


@router.get("/actions-form")
def actions_form(sess: H.UserSession = Depends(session)):
    """Listes des formulaires Nouvelle action et Mission (memes filtres que l'Action Center)."""
    me, may = sess.email.lower(), sess.may_validate()
    center = _call("Decision Center", sess.decision_center)
    hist = _call("Historique des d\u00e9cisions", lambda: center.history(200))
    mine = [d for d in hist if (d.get("requested_by") or "").lower() == me or may]
    flux = [t.tool_id for t in H.cached_tools() if t.category == "Flux" and t.status == "publie"]
    pick = lambda d: {"decision_id": d["decision_id"], "titre": d.get("title"), "statut": d.get("status")}  # noqa: E731
    return ok({"decisions": [pick(d) for d in mine], "flux": flux,
               "validees": [pick(d) for d in mine if d.get("status") in ("validee", "executee")],
               "workspace": _wk(sess)})


class ActionBody(BaseModel):
    titre: str
    type: str
    niveau: str = "N2"
    decision_id: str = ""
    flux_id: str = ""
    job_id: int = 0
    parametres: dict = {}


@router.post("/actions")
def action_create(body: ActionBody, sess: H.UserSession = Depends(session)):
    """F51 : nouvelle action (ac.propose) ; N3 cree la decision a valider, N4 refuse par le Core."""
    ac = _call("Action Center", sess.action_center)
    p = body.parametres or {}
    payload = ({"flux_id": body.flux_id, "arguments": p} if body.type == "flux" else
               {"job_id": int(body.job_id), "parameters": p} if body.type == "job" else p)
    try:
        a = ac.propose(title=body.titre, kind=body.type, level=body.niveau, user=sess.email,
                       decision_id=body.decision_id, payload=payload, workspace_key=_wk(sess))
    except Exception as e:  # noqa: BLE001 - regle de l'Action Center : message d'origine
        raise HTTPException(400, str(e)) from e
    return ok(a)


class MissionBody(BaseModel):
    decision_id: str
    titre: str = ""
    objectif: str = ""
    taches: list[str] = []


@router.post("/missions")
def mission_create(body: MissionBody, sess: H.UserSession = Depends(session)):
    """F52 : mission depuis une decision validee (ac.mission_from_decision), taches preparees (N2)."""
    ac = _call("Action Center", sess.action_center)
    try:
        m = ac.mission_from_decision(body.decision_id, sess.email, body.titre or "Mission", body.objectif,
                                     [t for t in body.taches if t.strip()], _wk(sess))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, str(e)) from e
    return ok(m)


# --- Lot 2 : bilans et enseignements (views/learning.py) -----------------------------------------------------------
def _action_bilans(sess: H.UserSession) -> list[dict]:
    from backend import learning as LN
    may, keys = sess.may_validate(), sess.workspace_keys()
    ac = _call("Action Center", sess.action_center)
    ms = _call("Missions", lambda: ac.missions(sess.email, keys, may))[:20]
    return [{"mission": m.get("title"), **LN.bilan_action_mission(m, ac.list(sess.email, keys, may, mission_id=m["mission_id"]))}
            for m in ms]


@router.get("/learning-bilans")
def learning_bilans(sess: H.UserSession = Depends(session)):
    """F60 : bilans prevu / realise des missions de l'Action Center (20 dernieres)."""
    from backend import learning as LN
    return ok({"bilans": _action_bilans(sess), "types": LN.KINDS, "portees": list(LN.SCOPES), "limite": LN.LIMIT,
               "workspace": _wk(sess)})


class LessonBody(BaseModel):
    source: str                     # "action" (mission de l'Action Center) ou "eia" (bilan LEARN calcule)
    mission_id: str
    titre: str
    enseignement: str
    type: str
    portee: str = "projet"


@router.post("/learning-propose")
def learning_propose(body: LessonBody, sess: H.UserSession = Depends(session)):
    """F61 : proposer un enseignement depuis un bilan recalcule cote serveur (jamais fourni par le client) ;
    valide ensuite par un valideur (second regard)."""
    if body.source == "action":
        b = next((x for x in _action_bilans(sess) if str(x.get("source_id")) == body.mission_id), None)
        if b is None:
            raise HTTPException(404, f"Mission introuvable : {body.mission_id}")
        if not b.get("evaluable"):
            raise HTTPException(400, "Mission non termin\u00e9e : bilan non \u00e9valuable.")
    elif body.source == "eia":
        b = sess.values.get("ln_eia_b")
        if not b or str(b.get("source_id")) != body.mission_id:
            raise HTTPException(400, "Calculez d'abord le bilan de cette mission EIA.")
    else:
        raise HTTPException(400, "Source : action ou eia.")
    lc = _call("Learning Center", sess.learning_center)
    wk = _wk(sess)
    try:
        r = lc.propose(title=body.titre, enseignement=body.enseignement, kind=body.type, user=sess.email,
                       source_kind=b["source_kind"], source_id=str(b.get("source_id") or ""),
                       constat=" ".join(b.get("constats") or []), bilan=b, scope=body.portee,
                       workspace_key="" if body.portee == "entreprise" else wk)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, str(e)) from e
    return ok(r)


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
    builders = (("AI Employee Builder", "/transform/maker/agents", "/resources/agents",
                 "Cr\u00e9er, versionner et soumettre un AI Employee ; copilote de cr\u00e9ation."),
                ("AI Workforce", "/transform/eia-factory", "/resources/teams",
                 "D\u00e9couverte, architecture, recette et organigramme des AI Employees."),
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
