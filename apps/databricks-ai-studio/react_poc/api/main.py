"""API FastAPI de DISCOVERY pour l'interface React : expose les services Python existants, sans les reecrire.

Sources : backend.factory (portal_model, portal_ops, cockpits, service), backend.hakim (via hakim_service),
ui.denf_mesh.payload (organisation AG10 -> noeuds et liens), ui.denf_pages.search_hits (recherche dans les registres).
Identite : en-tetes X-Forwarded-* de Databricks Apps (droits de l'utilisateur) ; en local, identite du developpeur.
Le frontend compile (react_poc/web/dist) est servi par la meme application : un seul port (Databricks Apps, Azure).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from react_poc.api import hakim_service as HS
from react_poc.api import host as H
from react_poc.api import navigation as NAV

WEB_DIST = Path(__file__).resolve().parents[1] / "web" / "dist"
BRAND = {"nom": "DISCOVERY", "signature": "The Enterprise Copilot", "piliers": ["RUN", "TRANSFORM", "GROW"]}

app = FastAPI(title="DISCOVERY API", version="1.0.0-dev", docs_url="/api/docs", openapi_url="/api/openapi.json")


def _jsonable(v: Any) -> Any:
    return json.loads(json.dumps(v, default=str, ensure_ascii=False))


def ok(v: Any) -> JSONResponse:
    return JSONResponse(_jsonable(v))


def session(request: Request) -> H.UserSession:
    try:
        sess = H.session_for(request.headers)
    except H.UserAuthMissing as e:
        raise HTTPException(401, str(e)) from e
    from react_poc.api import ws_scope              # E : Workspace invisible pour un non-membre (404)
    ws_scope.guard(sess, str(request.path_params.get("wid") or request.query_params.get("workspace") or ""))
    return sess


def _mine(sess: H.UserSession, rows: list[dict]) -> list[dict]:
    """E : Workspaces dont l'utilisateur est membre (ou tous pour un administrateur)."""
    from backend.factory import workspace_members as WM
    svc = H.factory_service()
    keep = {m.workspace_id for m in WM.visible(svc.engine.store.manifests.values(), sess.email, sess.is_admin())}
    return [r for r in rows if r.get("workspace_id") in keep]


def _service():
    try:
        return H.factory_service(), H.org_registry()
    except Exception as e:  # noqa: BLE001 - service indisponible : message explicite, aucune donnee de repli
        raise HTTPException(503, f"Workspace Factory indisponible : {e}") from e


def _org(reg, manifest):
    if not manifest.org_ref:
        return None
    try:
        return reg.find(manifest.org_ref)
    except Exception:  # noqa: BLE001 - organisation illisible : traitee comme non liee
        return None


def _manifest(svc, wid: str):
    m = svc.find(wid)
    if m is None:
        raise HTTPException(404, f"Workspace introuvable : {wid}")
    return m


# Actions du bandeau (ui/denf_pages.ACTIONS) : routes React (Maker Studio est le hub des builders).
ACTION_ROUTES = {"Maker Studio": "/transform/maker", "Business Portal": "/run/business-portal"}


def _visible(rows, email: str):
    return [r for r in rows if r.get("status") == "publie" or r.get("owner") == email]


def _visible_tools(email: str) -> list:
    return [t for t in H.cached_tools() if getattr(t, "status", "publie") == "publie" or getattr(t, "owner", "") == email]


# --- Shell -----------------------------------------------------------------------------------------------------------
@app.get("/api/health")
def health():
    """Etat de l'App et du frontend precompile servi (empreinte du build comparee aux sources deployees)."""
    from react_poc.api import frontend as FE
    return {"ok": True, "frontend": FE.status(WEB_DIST.parent)}


@app.get("/api/shell")
def shell(sess: H.UserSession = Depends(session)):
    """Utilisateur, Workspaces du menu (registre reel), actions Maker Studio / Business Portal, marque."""
    from react_poc.api.shell_model import ACTIONS
    try:
        workspaces = [{"workspace_id": w["workspace_id"], "nom": w["nom"], "domaine": w["domaine"], "statut": w["statut"]}
                      for w in _mine(sess, H.factory_service().workspaces())]
        error = ""
    except Exception as e:  # noqa: BLE001 - le shell s'affiche meme si la Factory est indisponible
        workspaces, error = [], f"Workspace Factory indisponible : {e}"
    return ok({"utilisateur": {"email": sess.email, "nom": sess.display_name(), "mode": sess.ident.mode,
                               "admin": sess.is_admin()},
               "workspaces": workspaces, "workspace_actif": sess.workspace_id, "erreur": error,
               "actions": [{"libelle": label, "page": page,
                            "route": ACTION_ROUTES.get(label) or NAV.page_target(page, label)["route"]}
                           for page, label, _ in ACTIONS],
               "marque": BRAND})


@app.get("/api/search")
def search(q: str = "", sess: H.UserSession = Depends(session)):
    from react_poc.api.shell_model import search_hits
    svc, _ = _service()
    hits = search_hits(q, _mine(sess, svc.workspaces()), _visible(sess.agents(), sess.email), _visible(sess.teams(), sess.email),
                       _visible_tools(sess.email))
    routes = {"views/agent_catalog.py": "/resources/agents", "views/equipes.py": "/resources/teams",
              "views/tool_catalog.py": "/resources/tools"}
    for h in hits:
        h["route"] = f"/workspaces/{h['workspace_id']}" if h.get("workspace_id") else routes.get(h.get("page", ""))
    return ok({"q": q, "resultats": hits})


# --- Factory Portal --------------------------------------------------------------------------------------------------
@app.get("/api/factory")
def factory(sess: H.UserSession = Depends(session)):
    """Accueil Factory : cartes des Workspaces et indicateurs (portal_model.factory_home)."""
    from backend.factory import portal_model as PM
    svc, reg = _service()
    home = PM.factory_home(svc, lambda ref: reg.known(ref))
    mine = {w["workspace_id"] for w in _mine(sess, svc.workspaces())}
    home["cartes"] = [c for c in home["cartes"] if c.get("workspace_id") in mine or not c.get("workspace_id")]
    counts = {"Workspaces": len(home["cartes"])}
    for label, fn in (("Agents", lambda: len(sess.agents())), ("\u00c9quipes", lambda: len(sess.teams())),
                      ("Outils", lambda: len(H.cached_tools()))):
        try:
            counts[label] = fn()
        except Exception:  # noqa: BLE001 - registre indisponible : compteur omis, aucune valeur inventee
            pass
    names = {w["workspace_id"]: w["nom"] for w in svc.workspaces()}
    events = [{"date": j[0], "workspace": names.get(j[1], j[1]), "action": j[2], "detail": j[3]}
              for j in reversed(svc.engine.store.journal) if j[1] in mine][:8]
    return ok({"cartes": home["cartes"], "kpis": [{"libelle": k, "valeur": v} for k, v in home["kpis"]],
               "ressources": counts, "activites": events})


class CreateWorkspace(BaseModel):
    nom: str = Field(min_length=1)
    domaine: str = ""
    objectifs: str = ""
    sources: str = ""


@app.post("/api/workspaces")
def create_workspace(body: CreateWorkspace, sess: H.UserSession = Depends(session)):
    """Creation via la Workspace Factory existante : proposition, puis execution apres validation humaine."""
    from backend.factory import portal_ops as PO
    svc, _ = _service()
    try:
        p = PO.propose_create(svc, sess.email, PO.roles(sess.is_admin()), body.nom, body.domaine, body.objectifs,
                              body.sources)
    except Exception as e:  # noqa: BLE001 - regle metier refusee : message de la Factory
        raise HTTPException(400, str(e)) from e
    return ok({"proposition": p.proposal_id, "statut": p.status, "blocages": p.blocking(),
               "workspace_id": (p.preview or {}).get("workspace_id") or p.workspace_id})


@app.get("/api/proposals")
def proposals(sess: H.UserSession = Depends(session)):
    from backend.factory import portal_ops as PO
    svc, _ = _service()
    r = PO.roles(sess.is_admin())
    rows = PO.supervision(svc, None)
    for row in rows:
        row["peut_decider"] = bool(PO.can_decide(svc, row["proposition"], sess.email, r))
    return ok({"propositions": rows, "executions": PO.runs(svc)[:20]})


class Decision(BaseModel):
    approuver: bool
    motif: str = ""


@app.post("/api/proposals/{proposal_id}/decision")
def decide_proposal(proposal_id: str, body: Decision, sess: H.UserSession = Depends(session)):
    from backend.factory import portal_ops as PO
    svc, _ = _service()
    r = PO.roles(sess.is_admin())
    if not PO.can_decide(svc, proposal_id, sess.email, r):
        raise HTTPException(403, "Vous ne pouvez pas d\u00e9cider de cette proposition.")
    try:
        run = PO.decide(svc, proposal_id, sess.email, r, body.approuver, body.motif)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, str(e)) from e
    return ok({"statut": getattr(run, "status", "refusee" if not body.approuver else ""),
               "detail": getattr(run, "detail", ""), "workspace_id": getattr(run, "workspace_id", None)})


@app.get("/api/enterprise-cockpit")
def enterprise_cockpit(sess: H.UserSession = Depends(session)):
    """Indicateurs reels de cockpits.enterprise_cockpit (aucun KPI invente)."""
    from backend.factory import cockpits as CK
    svc, reg = _service()
    ent = CK.enterprise_cockpit(svc, reg)
    ent["totaux"] = [{"libelle": k, "valeur": v} for k, v in ent["totaux"]]
    return ok(ent)


# --- Workspace Home --------------------------------------------------------------------------------------------------
@app.get("/api/workspaces/{wid}")
def workspace(wid: str, sess: H.UserSession = Depends(session)):
    from backend.factory import portal_model as PM
    svc, reg = _service()
    m = _manifest(svc, wid)
    sess.workspace_id = m.workspace_id                # Workspace affiche : contexte transmis a HAKIM
    home = PM.workspace_home(svc, m.workspace_id, _org(reg, m))
    home.pop("organigramme", None)                    # remplace par le mesh interactif (React Flow)
    home["workspace_id"] = m.workspace_id
    home["sources"] = list(m.sources)
    home["capacites"] = list(m.caps())
    return ok(home)


@app.get("/api/workspaces/{wid}/cockpit")
def workspace_cockpit(wid: str, refresh: bool = False, sess: H.UserSession = Depends(session)):
    """Business Cockpit : KPI reels calcules avec les droits de l'utilisateur (cache de session, Recalculer)."""
    from backend.factory import cockpits as CK
    svc, reg = _service()
    m = _manifest(svc, wid)
    org = _org(reg, m)

    def compute():
        if not org:
            return CK.business_cockpit(m, None, None)
        try:
            return CK.business_cockpit(m, org, sess.sql_result_cache())
        except Exception as e:  # noqa: BLE001 - erreur conservee : pas de nouvel essai a chaque affichage
            return {"workspace": m.name, "kpis": [], "info": f"KPI indisponibles : {e}"}
    return ok(sess.cached(f"cockpit:{m.workspace_id}", compute, force=refresh))


def _layers(couches: str) -> tuple[str, ...]:
    """Couches de l'organigramme, meme regle que workspace_home.py : managers toujours, agents si une couche est
    choisie, outils sur demande (les outils impliquent les agents)."""
    extra = [c.strip() for c in (couches or "").split(",") if c.strip()]
    bad = [c for c in extra if c not in ("agents", "outils")]
    if bad:
        raise HTTPException(400, f"Couches possibles : agents, outils (re\u00e7u : {', '.join(bad)})")
    return ("managers",) + (("agents",) if extra else ()) + (("outils",) if "outils" in extra else ())


def _mesh(org: dict | None, layers=("managers", "agents")) -> dict:
    from react_poc.api.shell_model import NODE_PAGES, payload
    if not org:
        return {"root": None, "nodes": [], "edges": [], "info": "Organisation non g\u00e9n\u00e9r\u00e9e."}
    try:
        data = payload(org, layers)
    except ValueError as e:
        return {"root": None, "nodes": [], "edges": [], "info": str(e)}
    routes = {"views/agent_catalog.py": "/resources/agents", "views/equipes.py": "/resources/teams"}
    for n in data["nodes"]:
        page = (NODE_PAGES.get(n["type"]) or (None,))[0]
        n["route"] = routes.get(page or "")
    return data


@app.get("/api/workspaces/{wid}/mesh")
def workspace_mesh(wid: str, couches: str = "agents", sess: H.UserSession = Depends(session)):
    """Agent Mesh genere a partir de l'organisation liee (AG10), filtre par couches (agents, outils)."""
    layers = _layers(couches)
    svc, reg = _service()
    m = _manifest(svc, wid)
    return ok(_mesh(_org(reg, m), layers))


# --- Business Portal, organisation (AG10) et registre des KPI (business_portal.py, factory_portal.py) -------------
@app.get("/api/workspaces/{wid}/portal")
def workspace_portal(wid: str, sess: H.UserSession = Depends(session)):
    """Objectifs, alertes, KPI candidats et agents porteurs, agents (PO.business_portal) + registre des KPI."""
    from backend.factory import portal_ops as PO
    svc, reg = _service()
    m = _manifest(svc, wid)
    out = PO.business_portal(svc, m.workspace_id, _org(reg, m))
    try:
        out["registre"] = {"lignes": H.kpi_registry().list(m.workspace_id), "erreur": ""}
    except Exception as e:  # noqa: BLE001 - registre indisponible : signale, le portail reste affiche
        out["registre"] = {"lignes": [], "erreur": f"Registre des KPI indisponible : {e}"}
    out["organisation"] = {"org_ref": m.org_ref or None, "connue": bool(m.org_ref and reg.known(m.org_ref))}
    out["sources"] = list(m.sources)
    return ok(out)


# --- Workspace Integration : BUILD | WORK | MANAGE | GROW (composition de l'existant, aucune table) -------------------
@app.get("/api/workspaces/{wid}/dimensions")
def workspace_dimensions(wid: str, refresh: bool = False, sess: H.UserSession = Depends(session)):
    """Plans rattachés (sources communes ou désignation explicite), leur WorkforceSpec V2 et les modules des 4 dimensions,
    lus avec les droits de l'utilisateur (même règle de visibilité des plans que le Transformation Center)."""
    from backend.eia import autopilot_service as aps
    from backend.factory import workspace_dimensions as WD
    from react_poc.api.migration_routes import _eia_repo
    svc, reg = _service()
    m = _manifest(svc, wid)

    def compute():
        avert = []
        try:
            plans = WD.link_plans(m.workspace_id, m.sources, H.transformation_service().plan_contexts(sess.email, sess.is_admin()),
                                  explicit_only=True)                   # C03 : jamais un plan existant
        except Exception as e:  # noqa: BLE001 - Transformation Center indisponible : le Workspace reste affiché
            plans, avert = [], [f"Plans de transformation indisponibles : {e}"]
        if plans:
            try:
                repo = _eia_repo(sess)
                for p in plans[:5]:                                       # borne : plans les plus proches seulement
                    arch = repo.current_architecture(p["plan_id"]) or {}
                    p["architecture"] = {"arch_id": arch.get("arch_id"), "statut": arch.get("status")} if arch else None
                    p["workforce"] = WD.workforce_summary(arch.get("workforce"))
            except Exception as e:  # noqa: BLE001
                avert.append(f"WorkforceSpec illisible : {e}")
        try:
            n4 = bool(getattr(aps.policy_from_env(), "n4_allowlist", None))
        except Exception as e:  # noqa: BLE001 - politique invalide : N4 considéré fermé
            n4, avert = False, avert + [f"Politique N4 invalide, N4 fermé : {e}"]
        travaux = (PM_home(svc, m) or {}).get("travaux") or []
        ws_info = {"sources": list(m.sources), "org_ref": m.org_ref or None, "travaux": travaux,
                   "workspace_id": m.workspace_id}          # C04 : modules ouverts dans le Workspace
        return {"workspace_id": m.workspace_id, "nom": m.name, "domaine": m.domain, "plans": plans,
                "dimensions": WD.dimensions(ws_info, plans, n4_configure=n4, autopilot_planifie=_autopilot_planned()),
                "autonomie": {"n4": n4, "n5": False},
                "avertissements": avert}
    return ok(sess.cached(f"dimensions:{m.workspace_id}", compute, force=refresh))


def _autopilot_planned() -> bool:
    """LOT05 : un déclenchement planifié n'existe que si un principal de job Autopilot est autorisé (app.yaml)."""
    try:
        from backend.eia import autopilot_service as aps
        return bool(aps.autopilot_principals())
    except Exception:  # noqa: BLE001
        return False


def PM_home(svc, m) -> dict | None:
    """Journal récent du Workspace (même source que l'accueil), sans l'organigramme."""
    from backend.factory import portal_model as PM
    try:
        return PM.workspace_home(svc, m.workspace_id, None)
    except Exception:  # noqa: BLE001 - journal indisponible : liste vide
        return None


@app.get("/api/workspaces/{wid}/views")
def workspace_views(wid: str, type: str = "", depuis: str = "", refresh: bool = False,
                    sess: H.UserSession = Depends(session)):
    """WS02 : livrables (WORK04), activité (WORK05) et performance (MANAGE05) du plan rattaché qui porte une
    WorkforceSpec. Lecture seule, droits de l'utilisateur ; chaque source indisponible est signalée, jamais inventée."""
    from backend.eia import autopilot as AP
    from backend.eia import deliverables as dl
    from backend.factory import workspace_dimensions as WD
    from backend.runtime.artifacts import ArtifactStore
    from react_poc.api.migration_routes import _eia_repo
    svc, _ = _service()
    m = _manifest(svc, wid)

    def compute():
        avert, plan, arch = [], None, {}
        try:
            repo = _eia_repo(sess)
            for p in WD.link_plans(m.workspace_id, m.sources, H.transformation_service().plan_contexts(sess.email, sess.is_admin()),
                                   explicit_only=True)[:5]:
                a = repo.current_architecture(p["plan_id"]) or {}
                if (a.get("workforce") or {}).get("spec"):
                    plan, arch = p, a
                    break
        except Exception as e:  # noqa: BLE001
            repo = None
            avert.append(f"Plans ou WorkforceSpec indisponibles : {e}")
        spec = (arch.get("workforce") or {}).get("spec") or {}
        records, events, kpi = [], [], {}
        if spec:
            try:
                reg = dl.DeliverableRegistry(ArtifactStore(H.app_providers().data, H.settings().full_name))
                from backend.factory import workspace_scope as WS
                records = WS.deliverables(reg.records(sess.email, sess.workspace_keys()), spec)   # A1 : strict
            except Exception as e:  # noqa: BLE001
                avert.append(f"Registre des livrables indisponible : {e}")
            try:
                events = list(repo.events(arch["arch_id"]))
                for o in spec.get("objectifs") or []:
                    if o.get("origine") == "saisi":
                        events += repo.events(AP.actions_key(spec["plan_id"], o["id"]))
            except Exception as e:  # noqa: BLE001
                avert.append(f"Événements EIA indisponibles : {e}")
            try:
                kpi = H.contract_repository().kpi_by_agent(30)
            except Exception as e:  # noqa: BLE001
                avert.append(f"Mesures d'exécution (agent_kpi_daily) indisponibles : {e}")
        journal = (PM_home(svc, m) or {}).get("travaux") or []
        return {"plan": plan, "spec": bool(spec), "records": records, "events": events, "journal": journal, "kpi": kpi,
                "deployment": arch.get("deployment") or {}, "spec_doc": spec, "avertissements": avert}

    raw = sess.cached(f"views:{m.workspace_id}", compute, force=refresh)
    spec = raw["spec_doc"]
    return ok({"workspace_id": m.workspace_id, "plan": raw["plan"], "avertissements": raw["avertissements"],
               "livrables": WD.deliverables_view(spec, raw["records"]) if spec else None,
               "activite": WD.activity_view(raw["events"], raw["journal"], kind=type, since=depuis),
               "performance": WD.performance_view(spec, raw["deployment"], raw["kpi"], raw["records"]) if spec else None})


# ============================ LOT03-04 : missions du Workspace et livrables (générique, tout Workspace) ==========
def _missions_ctx(sess: H.UserSession, wid: str):
    """(manifeste, plan technique, architecture, spec, catalogue, registre) du Workspace, avec les droits de l'utilisateur."""
    from backend.eia import deliverables as dl
    from backend.factory import workspace_missions as WMI
    from backend.factory import workspace_scope as WS
    from backend.runtime.artifacts import ArtifactStore
    from tools.hakim_workforce_tools import _deployed
    m, _, plan, arch = _factory_ctx(sess, wid)
    spec = ((arch or {}).get("workforce") or {}).get("spec") or {}
    reg = dl.DeliverableRegistry(ArtifactStore(H.app_providers().data, H.settings().full_name))
    records = WS.deliverables(reg.records(sess.email, sess.workspace_keys()), spec) if spec else []
    deployed = _deployed(arch or {}, spec) if spec else {}
    status = {a["agent_id"]: a.get("status") for a in sess.agents(force=True)}
    cat = WMI.catalogue(spec, deployed, status, records) if spec else None
    return m, plan, arch, spec, cat, reg


@app.get("/api/workspaces/{wid}/missions")
def workspace_missions(wid: str, sess: H.UserSession = Depends(session)):
    """LOT03 : AI Employees, missions disponibles (WorkforceSpec), prérequis et exécutions réelles (registre)."""
    m, _plan, _arch, spec, cat, _reg = _missions_ctx(sess, wid)
    if not spec:
        return ok({"workspace_id": m.workspace_id, "catalogue": None,
                   "message": "AI Workforce non construite : onglet BUILD (Discovery puis AI Workforce Architecture)."})
    return ok({"workspace_id": m.workspace_id, "catalogue": cat, "message": ""})


class MissionRun(BaseModel):
    demande: str = ""
    confirme: bool = False


@app.post("/api/workspaces/{wid}/missions/{mission_id}/run")
def workspace_mission_run(wid: str, mission_id: str, body: MissionRun, sess: H.UserSession = Depends(session)):
    """LOT03-04 : exécute une mission par l'AI Employee publié qui la porte (runtime existant, droits de l'utilisateur)
    et enregistre sa réponse comme livrable « produit, non calculé (L0) » à valider. Aucune action réelle : un appel
    d'outil soumis à validation reste en attente et est signalé."""
    return ok(_run_mission(sess, wid, mission_id, body))


@app.post("/api/workspaces/{wid}/missions/{mission_id}/run-stream")
def workspace_mission_run_stream(wid: str, mission_id: str, body: MissionRun, sess: H.UserSession = Depends(session)):
    """Chat interactif : même exécution que /run (mêmes contrôles), progression réelle relayée en SSE (étapes et
    appels d'outils du runtime), puis résultat (événement done). Erreur : événement error, aucun livrable."""
    import queue
    import threading
    q: queue.Queue = queue.Queue()

    def step(code: str, statut: str, libelle: str):
        q.put(("tool", {"etape": code, "outil": code, "statut": statut, "libelle": libelle}))

    def target():
        try:
            res = _run_mission(sess, wid, mission_id, body, step=step,
                               on_tool_event=lambda ev: q.put(("tool", {"outil": ev.tool_id, "statut": ev.status,
                                                                        "erreur": ev.error})))
            q.put(("done", res))
        except HTTPException as e:
            q.put(("error", {"message": str(e.detail)}))
        except Exception as e:  # noqa: BLE001 - erreur technique affichée dans la conversation
            q.put(("error", {"message": f"{type(e).__name__} : {e}"}))
        finally:
            q.put(("end", None))

    def gen():
        threading.Thread(target=target, daemon=True).start()
        while True:
            try:
                kind, data = q.get(timeout=HS.KEEPALIVE_S)
            except queue.Empty:
                yield ": keepalive\n\n"
                continue
            if kind == "end":
                break
            yield HS._sse(kind, data)
    return _sse(gen())


@app.get("/api/chat/missions")
def chat_missions(agent_id: str = "", workspace_id: str = "", sess: H.UserSession = Depends(session)):
    """Chat interactif : missions de l'agent de la conversation, lues dans le catalogue du Workspace (même source que
    WORK et Mission Center). Workspace : celui indiqué, sinon le premier Workspace accessible où l'agent est déployé."""
    from backend.orchestrator import sub_agent_ids
    from react_poc.api import chat_missions as CM
    from react_poc.api import ws_scope
    wids = [workspace_id] if workspace_id else [w["workspace_id"] for w in H.factory_service().workspaces()]
    subs: list[str] = []
    if agent_id:
        cfg = H.repository().get_config(agent_id)
        subs = sub_agent_ids(cfg.tool_ids) if cfg else []
    if agent_id and not workspace_id:
        def find() -> str:                       # premier Workspace accessible où l'agent est déployé (cache de session)
            for w in wids:
                try:
                    if agent_id in ws_scope.scope_for(sess, w)["agent_ids"]:
                        return w
                except HTTPException:
                    continue
            return ""
        found = sess.cached(f"chat_ws:{agent_id}", find)
        wids = [found] if found else []
    for wid in wids:
        m, _plan, _arch, spec, cat, _reg = _missions_ctx(sess, wid)
        view = CM.scope(cat, agent_id or None, subs) if cat else None
        if view is None:
            if workspace_id:
                return ok({"workspace_id": m.workspace_id, "workspace": m.name, "vue": None,
                           "message": "Cet agent ne porte aucune mission dans ce Workspace." if cat else
                           "AI Workforce non construite : onglet BUILD."})
            continue
        return ok({"workspace_id": m.workspace_id, "workspace": m.name, "vue": view, "message": ""})
    return ok({"workspace_id": "", "workspace": "", "vue": None,
               "message": "Aucune mission : cet agent n'est déployé dans aucun Workspace accessible."})


def _run_mission(sess: H.UserSession, wid: str, mission_id: str, body: MissionRun, step=None, on_tool_event=None) -> dict:
    """Exécution d'une mission (contrôles, runtime existant, livrable L0) ; `step` reçoit les étapes réelles."""
    from backend.eia import deliverables as dl
    step = step or (lambda *_a: None)
    step("preparation", "en_cours", "Contrôle des droits et des prérequis")
    from backend.factory import workspace_missions as WMI
    from react_poc.api import ws_scope
    m, _plan, _arch, spec, cat, reg = _missions_ctx(sess, wid)
    ws_scope.require(sess, m, "proposer")
    if not cat:
        raise HTTPException(400, "AI Workforce non construite : onglet BUILD.")
    try:
        emp, mission = WMI.check_run(cat, mission_id, body.confirme)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    cfg = H.repository().get_config(emp["agent"])
    if cfg is None:
        raise HTTPException(400, "Configuration de l'AI Employee illisible.")
    from dataclasses import replace as _replace
    step("preparation", "succes", "Contrôle des droits et des prérequis")
    step("execution", "en_cours", f"Exécution par {emp['nom']}")
    rt, run_cfg, _w = sess.build_runtime_for(cfg, on_tool_event=on_tool_event, conversation_id=f"mission-{mission_id}")
    # Une mission complète demande plus d'échanges qu'une question de chat (borné : 12 appels au modèle).
    run_cfg = _replace(run_cfg, max_iterations=max(int(getattr(run_cfg, "max_iterations", 6) or 6), WMI.MAX_ITERATIONS))
    prompt = WMI.prompt(body.demande, mission, emp)
    res = rt.run(run_cfg, [{"role": "user", "content": prompt}])
    if WMI.interrupted(res.final_text):          # erreur technique : jamais enregistrée comme livrable
        raise HTTPException(502, f"Exécution interrompue, aucun livrable enregistré : {res.final_text}")
    step("execution", "succes", f"Exécution par {emp['nom']}")
    step("livrable", "en_cours", "Enregistrement du livrable")
    contract = next(d for d in spec["livrables"] if d["id"] == mission["livrable"]["id"])
    try:
        rec = dl.make_text_record({**contract, "mission": mission_id}, res.final_text or "", producer=emp["id"],
                                  plan_id=spec.get("plan_id") or "", demande=body.demande)
        saved = reg.publish_version(rec, sess.email, "", "prive", workspace_keys=sess.workspace_keys(), allow_text=True)
    except dl.DeliverableError as e:
        raise HTTPException(400, f"Aucun livrable enregistré : {e}") from e
    ws_scope.forget(sess, m.workspace_id)          # vues WORK, cockpit et contexte HAKIM recalculés au prochain affichage
    step("livrable", "succes", "Enregistrement du livrable")
    from react_poc.api import chat_missions as CM
    from react_poc.api.migration_routes import _chat_outputs
    try:
        sorties = _chat_outputs(sess, res)       # KPI, graphiques, tableaux, rapports produits par les outils
    except Exception:  # noqa: BLE001 - sorties illisibles : le livrable reste enregistré
        sorties = []
    if not res.pending:
        CM.seed_followup(sess, emp["agent"], prompt, res.final_text or "")
    suivantes = CM.suivantes((CM.scope(cat, None) or {}).get("missions") or [], mission_id)
    return {"mission": mission_id, "employe": emp["nom"], "agent_id": emp["agent"], "workspace_id": m.workspace_id,
               "statut": "en_attente_validation_outil" if res.pending else "produit",
               "outil_en_attente": (res.pending or {}).get("tool_id") if res.pending else None,
               "livrable": {"ref": saved["ref"], "version": saved["version"], "nom": saved.get("nom"), "preuve": "L0",
                            "validation": "a_valider", "produit_le": saved.get("produit_le")},
               "texte": (res.final_text or "")[:20000], "sorties": sorties, "suivantes": suivantes,
               "outils": [{"outil": e.tool_id, "statut": e.status} for e in res.events],
               "regle": "Réponse de l'AI Employee (L0, non calculée) : à valider par un humain avant usage."}


@app.get("/api/workspaces/{wid}/deliverables/{ref:path}")
def workspace_deliverable(wid: str, ref: str, sess: H.UserSession = Depends(session)):
    """LOT04 : un livrable du Workspace (contenu complet, sources, versions, validations)."""
    _m, _plan, _arch, spec, _cat, reg = _missions_ctx(sess, wid)
    from backend.factory import workspace_scope as WS
    recs = WS.deliverables(reg.records(sess.email, sess.workspace_keys()), spec) if spec else []
    hit = next((r for r in recs if r.get("ref") == ref), None)
    if hit is None:
        raise HTTPException(404, "Livrable introuvable dans ce Workspace.")
    versions = sorted((r for r in recs if r.get("id") == hit.get("id")), key=lambda r: int(r.get("version") or 0), reverse=True)
    return ok({"livrable": hit, "versions": [{"version": r.get("version"), "ref": r.get("ref"), "produit_le": r.get("produit_le"),
                                              "validation": r.get("validation"), "preuve": r.get("preuve")} for r in versions]})


class DeliverableDecision(BaseModel):
    verdict: str
    motif: str = ""


@app.post("/api/workspaces/{wid}/deliverables/{ref:path}/decision")
def workspace_deliverable_decide(wid: str, ref: str, body: DeliverableDecision, sess: H.UserSession = Depends(session)):
    """LOT04 : validation humaine d'un livrable (valide / rejete avec motif), règle existante du registre."""
    from backend.eia import deliverables as dl
    from react_poc.api import ws_scope
    m, _plan, _arch, _spec, _cat, reg = _missions_ctx(sess, wid)
    ws_scope.require(sess, m, "valider")
    try:
        out = reg.decide(ref, body.verdict, sess.email, body.motif)
    except dl.DeliverableError as e:
        raise HTTPException(400, str(e)) from e
    ws_scope.forget(sess, m.workspace_id)
    return ok({"ref": ref, "validation": out.get("validation")})


@app.get("/api/workspaces/{wid}/scope")
def workspace_scope(wid: str, refresh: bool = False, sess: H.UserSession = Depends(session)):
    """A2 : périmètre du Workspace (AI Employees et AI Teams déployés) ; sans identifiant de plan exposé."""
    from backend.factory import workspace_scope as WS
    from react_poc.api.ws_scope import scope_for
    sc = scope_for(sess, wid, refresh)
    return ok({"workspace_id": wid, "agents": sc["agent_ids"], "handles": sc["handles"], "equipes": sc["team_ids"],
               "employes": sc["employes"], "resume": WS.summary(sc)})


# --- C03 : EIA Factory native du Workspace (plan technique invisible, moteurs existants) ----------------------------
@app.get("/api/workspace-factory/connexions")
def factory_connections(sess: H.UserSession = Depends(session)):
    """Connexions sélectionnables à la création d'un Workspace (v1 : découverte par Unity Catalog uniquement)."""
    from backend.factory import workspace_factory as WF
    return ok({"connexions": WF.connections(H.active_connections())})


def _factory_ctx(sess: H.UserSession, wid: str):
    from backend.factory import workspace_factory as WF
    from react_poc.api.migration_routes import _eia_repo
    from react_poc.api import ws_scope
    svc, _ = _service()
    m = _manifest(svc, wid)
    tc = H.transformation_service()
    plan = ws_scope.technical_plan(sess, m)         # E : lisible par tout membre du Workspace
    arch = None
    if plan:
        plan = tc.get(plan["plan_id"], sess.email, True)
        try:
            arch = _eia_repo(sess).current_architecture(plan["plan_id"])
        except Exception:  # noqa: BLE001 - table absente : pas encore d'architecture
            arch = None
    return m, tc, plan, arch


def _factory_owner(sess: H.UserSession, m, action: str = "valider") -> str:
    """E : droit d'agir selon le rôle dans le Workspace (par défaut : propriétaire ou administrateur)."""
    from react_poc.api import ws_scope
    return ws_scope.require(sess, m, action)


# --- E : membres du Workspace (propriétaire, contributeur, lecteur) -------------------------------------------------
class MemberBody(BaseModel):
    email: str
    role: str = "lecteur"


def _members_view(sess: H.UserSession, m) -> dict:
    from backend.factory import workspace_members as WM
    from react_poc.api import ws_scope
    r = ws_scope.role(sess, m)
    return {"workspace_id": m.workspace_id, "mon_role": r, "droits": WM.rights(r), "roles": list(WM.ROLES),
            "libelles": WM.LABELS, "membres": [{**x, "libelle": WM.LABELS.get(x["role"], x["role"])} for x in WM.members(m)],
            "note": "Un rôle n'ouvre aucun accès aux données : chacun lit les sources avec ses propres droits."}


@app.get("/api/workspaces/{wid}/members")
def workspace_members(wid: str, sess: H.UserSession = Depends(session)):
    svc, _ = _service()
    return ok(_members_view(sess, _manifest(svc, wid)))


@app.post("/api/workspaces/{wid}/members")
def workspace_member_set(wid: str, body: MemberBody, sess: H.UserSession = Depends(session)):
    """E : le propriétaire (ou un administrateur) ajoute un membre ou change son rôle ; tracé dans le journal."""
    from backend.factory import workspace_members as WM
    svc, _ = _service()
    m = _manifest(svc, wid)
    _factory_owner(sess, m, "gerer_membres")
    try:
        cfg = WM.with_member(m, body.email, body.role)
    except WM.MemberError as e:
        raise HTTPException(400, str(e)) from e
    before = dict(m.config).get(WM.PREFIX + body.email.strip().lower())
    action = "membre_role" if before else "membre_ajout"
    svc.engine.store.save(m.evolve(config=cfg), action,
                          f"{body.email.strip().lower()} : {WM.LABELS[body.role]} (par {sess.email})")
    _forget_ws(sess, m.workspace_id)
    return ok(_members_view(sess, svc.find(m.workspace_id)))


class MemberRemove(BaseModel):
    email: str


@app.post("/api/workspaces/{wid}/members/remove")
def workspace_member_remove_post(wid: str, body: MemberRemove, sess: H.UserSession = Depends(session)):
    """E : même action que DELETE, pour le client web (api.post)."""
    return workspace_member_remove(wid, body.email, sess)


@app.delete("/api/workspaces/{wid}/members/{email}")
def workspace_member_remove(wid: str, email: str, sess: H.UserSession = Depends(session)):
    from backend.factory import workspace_members as WM
    svc, _ = _service()
    m = _manifest(svc, wid)
    _factory_owner(sess, m, "gerer_membres")
    try:
        cfg = WM.without_member(m, email)
    except WM.MemberError as e:
        raise HTTPException(400, str(e)) from e
    svc.engine.store.save(m.evolve(config=cfg), "membre_retrait", f"{email.strip().lower()} (par {sess.email})")
    _forget_ws(sess, m.workspace_id)
    return ok(_members_view(sess, svc.find(m.workspace_id)))


def _forget_ws(sess: H.UserSession, wid: str) -> None:
    from react_poc.api import ws_scope
    ws_scope.forget(sess, wid)


@app.get("/api/workspaces/{wid}/factory")
def workspace_factory(wid: str, sess: H.UserSession = Depends(session)):
    """État des 4 étapes de l'EIA Factory du Workspace. `factory_id` = plan technique, à transmettre aux composants
    existants (/api/tc/plans/{factory_id}/...) ; il n'est jamais pr\u00e9sent\u00e9 comme un plan \u00e0 l'utilisateur."""
    from backend.factory import workspace_dimensions as WD
    from backend.factory import workspace_factory as WF
    m, _, plan, arch = _factory_ctx(sess, wid)
    tech = ((plan or {}).get("context") or {}).get(WF.TECH_KEY) or {}
    d = (plan or {}).get("discovery") or {}
    owner = sess.is_admin() or (m.owner or "").lower() == sess.email.lower()
    try:                                   # B : statut de publication des équipes déployées (registre existant)
        team_status = {t.get("team_id"): t.get("status") for t in sess.teams(force=True)}
        team_admin = bool(H.team_repository().is_admin(sess.email))
    except Exception:  # noqa: BLE001 - registre illisible : publication affichée « inconnu »
        team_status, team_admin = {}, False
    blockers: dict[str, list[str]] = {}
    try:                                   # Recette UX (SC05) : prérequis de publication, contrôles existants (lecture)
        from backend import teams as T
        from backend.runtime.team_testing import publish_ready
        trepo = H.team_repository()
        mine = {t["team_id"] for t in ((arch or {}).get("deployment") or {}).get("equipes") or [] if t.get("team_id")}
        agents = trepo.agents.list_agents()
        for t in trepo.list_teams(include_archived=True):
            if t["team_id"] in mine and t.get("status") != "publie":
                errs = list(T.publish_errors(T.normalize(t), agents))
                if trepo.require_test:
                    okt, why = publish_ready(trepo.test_history(t["team_id"]), t)
                    if not okt:
                        errs.append(why)
                blockers[t["team_id"]] = errs
    except Exception:  # noqa: BLE001 - contrôles illisibles : aucun blocage inventé
        blockers = {}
    live = WF.go_live(arch, team_status, owner=owner, team_admin=team_admin, blockers=blockers) if arch else None
    from backend.factory import workspace_members as WM
    from react_poc.api import ws_scope
    my_role = ws_scope.role(sess, m)
    st = WF.state(plan, arch, m.sources)
    wsum = WD.workforce_summary((arch or {}).get("workforce")) or {}
    executed = to_validate = 0
    spec_doc = ((arch or {}).get("workforce") or {}).get("spec") or {}
    if spec_doc:                           # LOT01 : exécutions réelles lues dans le registre (jamais déduites de la spec)
        try:
            from backend.eia import deliverables as dl
            from backend.factory import workspace_scope as WS
            from backend.runtime.artifacts import ArtifactStore
            reg = dl.DeliverableRegistry(ArtifactStore(H.app_providers().data, H.settings().full_name))
            recs = WS.deliverables(reg.records(sess.email, sess.workspace_keys()), spec_doc)
            executed = len(recs)
            to_validate = sum(1 for r in recs if r.get("validation") == "a_valider")
        except Exception:  # noqa: BLE001 - registre illisible : aucune exécution inventée
            executed = to_validate = 0
    nxt = WF.next_action(st.get("etapes") or [], live, executed=executed, to_validate=to_validate,
                         objectives_validated=int(wsum.get("objectifs_valides") or 0), factory=bool(plan))
    return ok({"mon_role": my_role, "prochaine_action": nxt, "droits": WM.rights(my_role), "mise_en_service": live, "workspace_id": m.workspace_id, "nom": m.name, "domaine": m.domain, "sources": list(m.sources),
               "factory_id": plan["plan_id"] if plan else None, "connexion": tech.get("connexion"),
               "proprietaire": sess.is_admin() or (m.owner or "").lower() == sess.email.lower(),
               "decouverte": {"date": d.get("date"), "perimetre": d.get("perimetre"),
                              "tables": len([t for t in d.get("tables") or [] if "erreur" not in t]),
                              "liens": len(d.get("liens_probables") or [])} if d else None,
               "workforce": WD.workforce_summary((arch or {}).get("workforce")),
               "agents_deployables": [k for k, a in (((arch or {}).get("eia") or {}).get("agents") or {}).items()
                                      if a.get("deployable")], **st,
               # A10.1 : boutons BUILD décidés ici (état réel + droits du rôle) ; le navigateur ne calcule aucune transition
               "actions": WF.actions(workspace_id=m.workspace_id, factory_id=plan["plan_id"] if plan else None, nom=m.name,
                                     st=st, arch=arch, rights=WM.rights(my_role), has_discovery=bool(d),
                                     has_workforce=bool(spec_doc),
                                     deployables=[k for k, a in (((arch or {}).get("eia") or {}).get("agents") or {}).items()
                                                  if a.get("deployable")])})


class PerimeterBody(BaseModel):
    sources: list[str]
    confirme: bool = False


def _perimeter_impact(sess: H.UserSession, wid: str, sources: list[str]):
    from backend.factory import workspace_factory as WF
    m, tc, plan, arch = _factory_ctx(sess, wid)
    spec = ((arch or {}).get("workforce") or {}).get("spec")
    try:
        imp = WF.scope_impact(m.sources, sources, spec, bool((plan or {}).get("discovery")), (arch or {}).get("status") or "")
    except WF.FactoryError as e:
        raise HTTPException(400, str(e)) from e
    return m, tc, plan, imp


@app.post("/api/workspaces/{wid}/perimetre/impact")
def workspace_perimeter_impact(wid: str, body: PerimeterBody, sess: H.UserSession = Depends(session)):
    """A1 — analyse d'impact d'un nouveau périmètre (lecture seule, aucune écriture)."""
    _, _, _, imp = _perimeter_impact(sess, wid, body.sources)
    return ok(imp)


@app.post("/api/workspaces/{wid}/perimetre")
def workspace_perimeter_set(wid: str, body: PerimeterBody, sess: H.UserSession = Depends(session)):
    """A1 — le propriétaire habilité modifie le périmètre après lecture de l'impact (confirme=true), tracé au journal.

    Rien n'est supprimé : l'organisation active continue de servir, la Découverte est à relancer."""
    from backend.factory import workspace_factory as WF
    svc, _ = _service()
    m, tc, plan, imp = _perimeter_impact(sess, wid, body.sources)
    _factory_owner(sess, m, "valider")
    if not body.confirme:
        raise HTTPException(400, "Confirmez après lecture de l'analyse d'impact (confirme=true).")
    if imp["inchange"]:
        return ok({**imp, "enregistre": False})
    new = tuple(".".join(str(s).strip().split(".")) for s in body.sources if str(s).strip())
    svc.engine.store.save(m.evolve(sources=new), "perimetre",
                          f"+{len(imp['ajoutees'])} / -{len(imp['retirees'])} table(s) (par {sess.email})")
    if plan:                                # le plan technique suit le manifeste (sources de la prochaine Découverte)
        tech = dict(((plan.get("context") or {}).get(WF.TECH_KEY)) or {})
        tc._set_internal(plan["plan_id"], sess.email, WF.TECH_KEY, {**tech, "sources": list(new)})
    _forget_ws(sess, m.workspace_id)
    return ok({**imp, "enregistre": True})


class FactoryInit(BaseModel):
    connexion: str = ""


@app.post("/api/workspaces/{wid}/factory/init")
def workspace_factory_init(wid: str, body: FactoryInit, sess: H.UserSession = Depends(session)):
    """Crée (une fois) le plan technique du Workspace : aucun plan existant n'est réutilisé."""
    from backend.factory import workspace_factory as WF
    m, tc, _, _ = _factory_ctx(sess, wid)
    _factory_owner(sess, m, "initialiser")
    try:
        plan, created = WF.ensure_plan(tc, m, sess.email, tc.plan_contexts(sess.email, sess.is_admin()),
                                       body.connexion, H.active_connections())
    except WF.FactoryError as e:
        raise HTTPException(400, str(e)) from e
    sess.values.pop(f"dimensions:{m.workspace_id}", None)
    sess.values.pop(f"views:{m.workspace_id}", None)
    return ok({"factory_id": plan["plan_id"], "cree": created})


@app.post("/api/workspaces/{wid}/factory/discover")
def workspace_factory_discover(wid: str, sess: H.UserSession = Depends(session)):
    """Discovery du domaine du Workspace (tous ses schémas), moteur transformation.discover, droits de l'utilisateur."""
    from backend import transformation as T
    from backend.factory import workspace_factory as WF
    m, tc, plan, _ = _factory_ctx(sess, wid)
    _factory_owner(sess, m, "discovery")             # E : contributeur autorisé
    if not plan:
        raise HTTPException(400, "Initialisez d'abord l'EIA Factory du Workspace.")
    dp = sess.providers().data                      # lecture avec les droits de l'utilisateur qui lance

    def run(cat: str, sch: str, tables: list[str]) -> dict:
        return T.discover(T.provider_lister(dp), dp, cat, sch, prefix=None, tables=tables, tags=T.provider_tags(dp))
    try:
        # moteur détenu par le propriétaire du Workspace (règle du Core) ; un contributeur l'alimente par délégation
        out = WF.discover(tc, plan["plan_id"], plan.get("owner") or sess.email, m.sources, run)
    except (WF.FactoryError, T.TransformationError) as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:  # noqa: BLE001 - droits ou entrepot indisponibles : message explicite
        raise HTTPException(502, f"D\u00e9couverte impossible : {e}") from e
    sess.values.pop(f"dimensions:{m.workspace_id}", None)
    return ok({"factory_id": plan["plan_id"], **out})


class StrategyBody(BaseModel):
    kpi: str = ""
    horizon: int = 6


class KpiChoiceBody(BaseModel):
    kpi: str


def _kpi_alternatives(sess: H.UserSession, m, cands: list, current: str) -> dict:
    from backend.factory import workspace_kpi as WK
    dp = sess.providers().data
    return WK.alternatives(cands, current, m.sources, lambda cat: dp.list_schemas(cat))


@app.get("/api/workspaces/{wid}/kpi")
def workspace_kpi(wid: str, sess: H.UserSession = Depends(session)):
    """C : KPI candidats (Discovery) et KPI principal validé du Workspace ; aucune sélection automatique."""
    from backend.eia import team_builder as tb
    from backend.factory import workspace_kpi as WK
    m, _, plan, _ = _factory_ctx(sess, wid)
    d = (plan or {}).get("discovery")
    cands = tb.kpi_candidates(d) if d else []
    p = WK.principal((plan or {}).get("context"))
    out = {"candidats": WK.candidates_view(cands), "principal": p, "min_mois": WK.MIN_MONTHS,
           "modifiable": sess.is_admin() or (m.owner or "").lower() == sess.email.lower(),
           "info": "" if d else "Lancez d'abord la Discovery du Workspace (onglet BUILD)."}
    if d and not any(c["eligible"] for c in out["candidats"]):
        out["alternatives"] = _kpi_alternatives(sess, m, cands, "")
        out["info"] = "Aucun KPI candidat n'a assez d'historique pour GROW."
    return ok(out)


def _kpi_series(sess: H.UserSession, d: dict, kdef: dict) -> dict:
    """Série mensuelle réelle d'un KPI candidat (même chemin que GROW : team_builder + fetch_kpi, droits utilisateur)."""
    from backend.eia import kpi as K
    from backend.eia import team_builder as tb
    from backend.eia import team_config as tcfg
    from tools.eia_kpi_tools import fetch_kpi
    cfg = tcfg.from_dict(tb.design("ws_cockpit", "Business Cockpit", "", [], [kdef], [kdef["id"]], sess.email)["config"])
    return K.by_dimension(fetch_kpi(sess.tool_context(), cfg, kdef["id"], "business_cockpit")[1]).get("", {})


@app.get("/api/workspaces/{wid}/business-cockpit")
def workspace_business_cockpit(wid: str, refresh: bool = False, sess: H.UserSession = Depends(session)):
    """F : écran principal de MANAGE. KPI principal, objectifs validés (réalisé, écart), décisions, actions,
    alertes et état de mise en service ; lecture seule, droits de l'utilisateur, périmètre du Workspace."""
    from backend.eia import strategy_growth as SG
    from backend.eia import team_builder as tb
    from backend.factory import workspace_cockpit as WC
    from backend.factory import workspace_factory as WF
    from backend.factory import workspace_kpi as WK
    from backend.factory import workspace_scope as WS
    from react_poc.api.ws_scope import scope_for
    m, _, plan, arch = _factory_ctx(sess, wid)

    def compute():
        spec = ((arch or {}).get("workforce") or {}).get("spec") or {}
        d = (plan or {}).get("discovery")
        p = WK.principal((plan or {}).get("context"))
        series, assess, info = {}, None, ""
        if not p:
            info = "KPI principal non choisi : choisissez-le et validez-le (MANAGE · KPI principal, ou GROW)."
        elif d:
            try:
                kdef = SG.pick_kpi(tb.kpi_candidates(d), p["id"])
                series = _kpi_series(sess, d, kdef)
                pack = SG.compose(spec or None, kdef, series, {}, horizon=3)
                assess = next((x["contenu"] for x in pack["livrables"] if x["cle"] == "business_assessment"), None)
            except Exception as e:  # noqa: BLE001 - KPI illisible : signalé, aucune valeur inventée
                info = f"KPI principal non calculé : {e}"
        sc = scope_for(sess, wid)
        center = sess.decision_center()
        inbox = WS.decisions(center.inbox(sess.email, sess.may_validate(), sess.workspace_keys()), sc)
        dids = [x.get("decision_id") for x in WS.decisions(center.history(500), sc)] + [x.get("decision_id") for x in inbox]
        acts = WS.actions(sess.action_center().list(sess.email, sess.workspace_keys(), sess.may_validate()), sc, dids)
        alerts = None
        if sc["team_ids"]:
            alerts = {"equipes": len(sc["team_ids"]), "note": "Alertes consultables quand l'équipe EIA est configurée."}
        live = None
        try:
            team_status = {t.get("team_id"): t.get("status") for t in sess.teams()}
            live = WF.go_live(arch, team_status, owner=False, team_admin=False) if arch else None
        except Exception:  # noqa: BLE001
            live = None
        return WC.assemble(principal=p, assessment=assess, kpi_error=info,
                           objectives=WC.objectives_status(spec.get("objectifs") or [], (p or {}).get("id", ""), series),
                           decisions=inbox, actions=acts, alerts=alerts, workforce_live=live)
    return ok(sess.cached(f"bcockpit:{m.workspace_id}", compute, force=refresh))


@app.post("/api/workspaces/{wid}/kpi")
def workspace_kpi_choose(wid: str, body: KpiChoiceBody, sess: H.UserSession = Depends(session)):
    """C : le propriétaire choisit et valide le KPI principal (tracé : qui, quand) ; refus motivé sinon."""
    from backend.eia import team_builder as tb
    from backend.factory import workspace_kpi as WK
    m, tc, plan, _ = _factory_ctx(sess, wid)
    _factory_owner(sess, m)
    d = (plan or {}).get("discovery")
    if not d:
        raise HTTPException(400, "Lancez d'abord la Discovery du Workspace (onglet BUILD).")
    cands = tb.kpi_candidates(d)
    try:
        rec = WK.choose(cands, body.kpi, sess.email)
    except WK.KpiChoiceError as e:
        return ok({"valide": False, "raison": str(e), "alternatives": _kpi_alternatives(sess, m, cands, body.kpi)})
    tc._set_internal(plan["plan_id"], sess.email, "_kpi_principal", rec)
    avert = list(rec["avertissements"])
    try:
        H.kpi_registry().validate_principal(m.workspace_id, rec, sess.email)
    except Exception as e:  # noqa: BLE001 - registre indisponible : choix conservé, signalé
        avert.append(f"Registre KPI non mis à jour : {e}")
    from react_poc.api import ws_scope
    ws_scope.forget(sess, m.workspace_id)
    return ok({"valide": True, "principal": rec, "avertissements": avert})


@app.post("/api/workspaces/{wid}/factory/strategy")
def workspace_strategy(wid: str, body: StrategyBody, sess: H.UserSession = Depends(session)):
    """C06 : 7 livrables de l'AI Strategy & Growth Manager, calculés sur un KPI réel du Workspace (lecture seule,
    droits de l'utilisateur, moteurs existants kpi / forecast / simulation). LOT06 : les livrables calculés sont
    enregistrés dans le registre du Workspace (à valider) ; les données sources ne sont jamais modifiées."""
    from backend.eia import kpi as K
    from backend.eia import strategy_growth as SG
    from backend.eia import team_builder as tb
    from backend.eia import team_config as tcfg
    from tools.eia_kpi_tools import fetch_kpi
    _, _, plan, arch = _factory_ctx(sess, wid)
    d = (plan or {}).get("discovery")
    if not d:
        raise HTTPException(400, "Lancez d'abord la Discovery du Workspace.")
    from backend.factory import workspace_kpi as WK
    cands = tb.kpi_candidates(d)
    chosen = body.kpi or (WK.principal((plan or {}).get("context")) or {}).get("id")
    if not chosen:                         # C : jamais de KPI de croissance choisi automatiquement
        raise HTTPException(400, "Choisissez et validez d'abord le KPI principal du Workspace.")
    try:
        kdef = SG.pick_kpi(cands, chosen)
        segs = [s for s in (SG.segment_kpi(kdef, c) for c in SG.segment_columns(d, kdef["table"])) if s]
        allk = [kdef] + segs
        cfg = tcfg.from_dict(tb.design("ws_strategie", "AI Strategy & Growth Manager", "", [], allk,
                                       [k["id"] for k in allk], sess.email)["config"])
        ctx = sess.tool_context()
        _k, points, _ev, notes = fetch_kpi(ctx, cfg, kdef["id"], "strategy_growth")
        segments = {}
        for s in segs:
            try:
                segments[s["label"].split(" par ")[-1]] = K.by_dimension(fetch_kpi(ctx, cfg, s["id"], "strategy_growth")[1])
            except Exception:  # noqa: BLE001 - une ventilation illisible n'empêche pas les autres livrables
                continue
        pack = SG.compose(((arch or {}).get("workforce") or {}).get("spec"), kdef, K.by_dimension(points).get("", {}),
                          segments, horizon=body.horizon,
                          notes={k: v for k, v in notes.items() if k in ("mois_exclus_incomplets", "lignes_lues")})
    except SG.StrategyError as e:
        alt = _kpi_alternatives(sess, _manifest(_service()[0], wid), cands, chosen)
        hint = ""
        if alt["kpi"]:
            hint += " Autres KPI possibles : " + ", ".join(f"{a['libelle']} ({a['historique_mois']} mois)" for a in alt["kpi"][:3]) + "."
        if alt["schemas"]:
            hint += " Schémas du même domaine lisibles : " + ", ".join(alt["schemas"]) + "."
        raise HTTPException(400, str(e) + hint) from e
    except Exception as e:  # noqa: BLE001 - droits, entrepôt ou requête : erreur technique explicite
        raise HTTPException(502, f"Calcul impossible : {e}") from e
    saved, skipped = _save_grow(sess, wid, ((arch or {}).get("workforce") or {}).get("spec"), pack)
    return ok({**pack, "resume": SG.summary(pack), "enregistres": saved, "non_enregistres": skipped,
               "kpi_disponibles": [{"id": c["id"], "libelle": c["label"]} for c in cands]})


def _save_grow(sess: H.UserSession, wid: str, spec: dict | None, pack: dict) -> tuple[list, list]:
    """LOT06 : chaque livrable GROW calculé devient une version du registre (à valider), rattachée au plan du
    Workspace ; un livrable non calculable n'est jamais enregistré ni complété."""
    from backend.eia import deliverables as dl
    from backend.factory import workspace_missions as WMI
    from backend.runtime.artifacts import ArtifactStore
    from react_poc.api import ws_scope
    keep, skipped = WMI.grow_contracts(spec, pack)
    if not spec or not keep:
        return [], skipped + ([{"nom": "7 livrables", "raison": "AI Workforce non construite : aucun rattachement"}]
                              if not spec and keep else [])
    reg = dl.DeliverableRegistry(ArtifactStore(H.app_providers().data, H.settings().full_name))
    saved = []
    for c, x in keep:
        try:
            rec = dl.make_record(c, {"contenu": x.get("contenu"), "nature": x.get("nature"), "limites": x.get("limites")},
                                 proof=x["preuve"], producer=c.get("producteur") or "", assumptions=x.get("hypotheses") or [],
                                 plan_id=spec.get("plan_id") or "", valid_hours=24 * 30)
            out = reg.publish_version(rec, sess.email, "", "prive", workspace_keys=sess.workspace_keys())
            saved.append({"nom": x.get("nom"), "ref": out["ref"], "version": out["version"], "preuve": x["preuve"]})
        except Exception as e:  # noqa: BLE001 - un échec d'enregistrement est signalé, jamais masqué
            skipped.append({"nom": x.get("nom"), "raison": f"enregistrement impossible : {e}"})
    ws_scope.forget(sess, wid)
    return saved, skipped


def _user_discovery(sess: H.UserSession):
    """Decouverte des sources avec les droits de l'utilisateur (statistiques agregees, aucune ligne copiee)."""
    from backend.factory.discovery import user_discovery
    from tools.common import reader, table_lister
    ctx = sess.tool_context()
    return user_discovery(table_lister(ctx), reader(ctx))


@app.post("/api/workspaces/{wid}/org/generate")
def workspace_org_generate(wid: str, sess: H.UserSession = Depends(session)):
    """Organisation proposee par AG10 (apercu sans ecriture), conservee en session jusqu'a la liaison."""
    import time
    from backend.factory import portal_ops as PO
    svc, _ = _service()
    m = _manifest(svc, wid)
    try:
        org = PO.generate_org(svc, m.workspace_id, _user_discovery(sess))
    except PO.PortalError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:  # noqa: BLE001 - decouverte ou conception en echec : message explicite
        raise HTTPException(502, f"G\u00e9n\u00e9ration de l'organisation impossible : {e}") from e
    sess.values["wf_org_preview"] = (time.monotonic(), org)
    eia = org.get("eia") or {}
    return ok({"workspace_id": m.workspace_id, "agents": len(eia.get("agents") or {}),
               "equipes": len(eia.get("equipes") or []), "kpis": len(org.get("kpi_candidats") or []),
               "avertissements": [str(w) for w in org.get("avertissements") or []], "mesh": _mesh(org)})


@app.post("/api/workspaces/{wid}/org/link")
def workspace_org_link(wid: str, sess: H.UserSession = Depends(session)):
    """Decision humaine (confirmee cote React) : lie l'organisation proposee au Workspace (proprietaire ou admin),
    puis enregistre ses KPI candidats dans le registre (etape distincte, comme factory_portal.py)."""
    from backend.factory import portal_ops as PO
    svc, reg = _service()
    m = _manifest(svc, wid)
    org = (sess.values.get("wf_org_preview") or (0, None))[1]
    if not org or org.get("workspace_id") != m.workspace_id:
        raise HTTPException(400, "G\u00e9n\u00e9rez d'abord l'organisation de ce Workspace.")
    try:
        PO.link_org(svc, reg, m.workspace_id, org, sess.email, PO.roles(sess.is_admin()))
    except PO.PortalError as e:
        raise HTTPException(403, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Liaison impossible : {e}") from e
    note = PO.register_kpis(H.kpi_registry(), m.workspace_id, org, sess.email)
    sess.values.pop("wf_org_preview", None)
    return ok({"lie": True, "org_ref": svc.engine.get(m.workspace_id).org_ref,
               "message": "Organisation li\u00e9e au Workspace et sauvegard\u00e9e." + (f" {note}" if note else ""),
               "registre_ok": not note})


@app.get("/api/resources/{kind}")
def resources(kind: str, sess: H.UserSession = Depends(session)):
    """Ressources partagees visibles par l'utilisateur (publiees ou a lui) : agents, equipes, outils."""
    if kind == "agents":
        rows = [{"id": a.get("agent_id"), "nom": a.get("name"), "categorie": a.get("category") or "",
                 "description": a.get("tagline") or a.get("description") or "", "statut": a.get("status"),
                 "proprietaire": a.get("owner")} for a in _visible(sess.agents(), sess.email)]
    elif kind == "teams":
        rows = [{"id": t.get("team_id"), "nom": t.get("name"), "categorie": "", "description": t.get("description") or "",
                 "statut": t.get("status"), "proprietaire": t.get("owner")} for t in _visible(sess.teams(), sess.email)]
    elif kind == "tools":
        rows = [{"id": t.tool_id, "nom": t.name, "categorie": getattr(t, "category", ""),
                 "description": getattr(t, "description", ""), "statut": getattr(t, "status", ""),
                 "proprietaire": getattr(t, "owner", "")} for t in _visible_tools(sess.email)]
    else:
        raise HTTPException(404, f"Type de ressource inconnu : {kind}")
    return ok({"type": kind, "elements": rows})


# --- HAKIM -----------------------------------------------------------------------------------------------------------
class Ask(BaseModel):
    question: str
    contexte: dict = Field(default_factory=dict)


class HakimDecision(BaseModel):
    approuver: bool
    contexte: dict = Field(default_factory=dict)


def _sse(gen) -> StreamingResponse:
    return StreamingResponse(gen, media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/hakim")
def hakim_state(sess: H.UserSession = Depends(session)):
    return ok(HS.snapshot(HS.state(sess)))


@app.post("/api/hakim/ask")
def hakim_ask(body: Ask, sess: H.UserSession = Depends(session)):
    return _sse(HS.ask_events(sess, body.question, body.contexte))


@app.post("/api/hakim/decision")
def hakim_decision(body: HakimDecision, sess: H.UserSession = Depends(session)):
    return _sse(HS.decide_events(sess, body.approuver, body.contexte))


@app.post("/api/hakim/reset")
def hakim_reset(sess: H.UserSession = Depends(session)):
    return ok(HS.snapshot(HS.reset(sess)))


@app.get("/api/hakim/visuals/{visual_id}")
def hakim_visual(visual_id: str, sess: H.UserSession = Depends(session)):
    """Contenu d'un visuel HAKIM (SmartArt, graphique, tableau, carte) pour l'affichage React."""
    v = HS.visual(sess, visual_id)
    if v is None:
        raise HTTPException(404, "Visuel introuvable dans cette conversation.")
    return ok(v)


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@app.get("/api/hakim/files/{file_id}")
def hakim_file(file_id: str, sess: H.UserSession = Depends(session)):
    """Telechargement d'un fichier Excel produit dans la conversation (equivalent du download_button Streamlit)."""
    from urllib.parse import quote
    from fastapi.responses import Response
    f = HS.excel(sess, file_id)
    if f is None:
        raise HTTPException(404, "Fichier introuvable dans cette conversation.")
    name, data = f
    return Response(data, media_type=XLSX_MIME, headers={
        "Content-Disposition": f"attachment; filename=\"export.xlsx\"; filename*=UTF-8''{quote(name)}",
        "Cache-Control": "no-store"})


@app.get("/api/hakim/reports/{report_id}/download")
def hakim_report_download(report_id: str, format: str = "html", sess: H.UserSession = Depends(session)):
    """Telechargement d'un rapport en HTML ou Markdown (equivalent des download_button de report_view)."""
    from urllib.parse import quote
    from fastapi.responses import Response
    f = HS.report_file(sess, report_id, format)
    if f is None:
        raise HTTPException(404, "Rapport ou format introuvable (formats : html, md).")
    name, data, mime = f
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f"attachment; filename=\"rapport.{format}\"; filename*=UTF-8''{quote(name)}",
        "Cache-Control": "no-store"})


@app.get("/api/hakim/reports/{report_id}")
def hakim_report(report_id: str, sess: H.UserSession = Depends(session)):
    r = HS.report(sess, report_id)
    if r is None:
        raise HTTPException(404, "Rapport introuvable dans cette conversation.")
    return ok(r)


# --- Livrables multi-formats (generate_document) : un document structuré, tous les formats sans nouveau calcul ---
def _document_file(doc: dict | None, fmt: str):
    from urllib.parse import quote
    from fastapi.responses import Response
    from tools import document_formats as DF
    if doc is None:
        raise HTTPException(404, "Livrable introuvable ou non partagé avec vous.")
    try:
        name, mime, data = DF.render(doc, fmt)
    except DF.DocumentError as e:
        raise HTTPException(400, str(e)) from e
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f"attachment; filename=\"livrable.{DF.FORMATS[fmt][0]}\"; filename*=UTF-8''{quote(name)}",
        "Cache-Control": "no-store"})


def _document_preview(doc: dict | None) -> dict:
    from tools import document_formats as DF
    if doc is None:
        raise HTTPException(404, "Livrable introuvable ou non partagé avec vous.")
    d = DF.normalize(doc)
    return {"titre": d["titre"], "modele": d["modele_libelle"], "producteur": d["producteur"], "date": d["date"],
            "sources": d["sources"], "disponibles": DF.available(d), "html": DF.to_html(d).decode("utf-8"),
            "svg": DF.to_svg(d).decode("utf-8") if "svg" in DF.available(d) else ""}


@app.get("/api/hakim/documents/{doc_id}/download")
def hakim_document_download(doc_id: str, format: str = "docx", sess: H.UserSession = Depends(session)):
    from react_poc.api import hakim_outputs as HO
    e = HO.document(HS.state(sess), doc_id)
    return _document_file(e["document"] if e else None, format)


@app.get("/api/hakim/documents/{doc_id}")
def hakim_document(doc_id: str, sess: H.UserSession = Depends(session)):
    from react_poc.api import hakim_outputs as HO
    e = HO.document(HS.state(sess), doc_id)
    return ok({**_document_preview(e["document"] if e else None), "ref": (e or {}).get("ref", ""),
               "version": (e or {}).get("version")})


@app.get("/api/documents")
def documents_history(workspace: str = "", grouper: bool = False, sess: H.UserSession = Depends(session)):
    """Historique des livrables multi-formats du registre visibles par l'utilisateur (Chat, HAKIM, WORK).
    grouper=true : une ligne par document avec l'historique de ses versions (WORK · Business Deliverables)."""
    from react_poc.api import document_registry as DR
    try:
        rows = DR.history(sess, workspace)
        return ok({"livrables": DR.grouped(rows) if grouper else rows})
    except Exception as e:  # noqa: BLE001 - registre indisponible : message explicite
        raise HTTPException(503, f"Registre des livrables indisponible : {e}") from e


@app.get("/api/documents/models")
def documents_models(sess: H.UserSession = Depends(session)):
    """Lot 3 : modèles de document (libellé et structure recommandée) utilisés par generate_document."""
    from tools import document_formats as DF
    return ok({"modeles": DF.models()})


@app.get("/api/documents/download")
def documents_download(ref: str, format: str = "docx", sess: H.UserSession = Depends(session)):
    from react_poc.api import document_registry as DR
    return _document_file(DR.stored_document(sess, ref), format)


@app.get("/api/documents/preview")
def documents_preview(ref: str, sess: H.UserSession = Depends(session)):
    from react_poc.api import document_registry as DR
    return ok(_document_preview(DR.stored_document(sess, ref)))


# --- RUN, TRANSFORM, GROW, Marketplace, Gouvernance (avant la route SPA : priorite des routes /api) ---------------
from react_poc.api.platform_routes import router as platform_router  # noqa: E402

app.include_router(platform_router)

# --- Pages Streamlit migrees (Maker Studio, EIA, politiques, Providers) ------------------------------------------
from react_poc.api.migration_routes import router as migration_router  # noqa: E402

app.include_router(migration_router)

# --- Couverture V1.1 : fonctionnalites completees (Factory, Mesh, Equipes, Maker, Gouvernance, Voix) -------------
from react_poc.api.completion_routes import router as completion_router  # noqa: E402

app.include_router(completion_router, prefix="/api")

# --- Lot 3 : Transformation Center ---------------------------------------------------------------------------------
from react_poc.api.transformation_routes import router as transformation_router  # noqa: E402

app.include_router(transformation_router)

# --- Lot 4 : Knowledge Center -------------------------------------------------------------------------------------
from react_poc.api.knowledge_routes import router as knowledge_router  # noqa: E402

app.include_router(knowledge_router)


# --- Frontend compile (production : meme port que l'API) ----------------------------------------------------------
if (WEB_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Route d'API inconnue.")
    target = (WEB_DIST / path).resolve()
    if path and target.is_file() and WEB_DIST.resolve() in target.parents:
        return FileResponse(target)
    index = WEB_DIST / "index.html"
    if index.is_file():                                # route React : index.html, jamais mis en cache
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"message": "Frontend non compil\u00e9 : react_poc/web/dist absent (npm run build sur le poste, puis commit de dist)."}, status_code=404)
