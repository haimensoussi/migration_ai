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
        return H.session_for(request.headers)
    except H.UserAuthMissing as e:
        raise HTTPException(401, str(e)) from e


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
                      for w in H.factory_service().workspaces()]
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
    hits = search_hits(q, svc.workspaces(), _visible(sess.agents(), sess.email), _visible(sess.teams(), sess.email),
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
    counts = {"Workspaces": len(home["cartes"])}
    for label, fn in (("Agents", lambda: len(sess.agents())), ("\u00c9quipes", lambda: len(sess.teams())),
                      ("Outils", lambda: len(H.cached_tools()))):
        try:
            counts[label] = fn()
        except Exception:  # noqa: BLE001 - registre indisponible : compteur omis, aucune valeur inventee
            pass
    names = {w["workspace_id"]: w["nom"] for w in svc.workspaces()}
    events = [{"date": j[0], "workspace": names.get(j[1], j[1]), "action": j[2], "detail": j[3]}
              for j in reversed(svc.engine.store.journal)][:8]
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
    return ok({"proposition": p.proposal_id, "statut": p.status, "blocages": p.blocking()})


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
               "detail": getattr(run, "detail", "")})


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
            plans = WD.link_plans(m.workspace_id, m.sources, H.transformation_service().plan_contexts(sess.email, sess.is_admin()))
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
        ws_info = {"sources": list(m.sources), "org_ref": m.org_ref or None, "travaux": travaux}
        return {"workspace_id": m.workspace_id, "nom": m.name, "domaine": m.domain, "plans": plans,
                "dimensions": WD.dimensions(ws_info, plans, n4_configure=n4), "autonomie": {"n4": n4, "n5": False},
                "avertissements": avert}
    return ok(sess.cached(f"dimensions:{m.workspace_id}", compute, force=refresh))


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
            for p in WD.link_plans(m.workspace_id, m.sources, H.transformation_service().plan_contexts(sess.email, sess.is_admin()))[:5]:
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
                records = reg.records(sess.email, sess.workspace_keys())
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


# --- RUN, TRANSFORM, GROW, Marketplace, Gouvernance (avant la route SPA : priorite des routes /api) ---------------
from react_poc.api.platform_routes import router as platform_router  # noqa: E402

app.include_router(platform_router)

# --- Pages Streamlit migrees (Maker Studio, EIA, politiques, Providers) ------------------------------------------
from react_poc.api.migration_routes import router as migration_router  # noqa: E402

app.include_router(migration_router)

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
