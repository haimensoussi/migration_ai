"""Migration React des fonctionnalites Streamlit restantes : memes services du Core, memes regles, memes identites.

Maker Studio : Agent Builder (AgentRepository, AgentDesigner), Tool Builder (tool_builder, ToolDesigner), Flux,
validation et publication (PublicationService), Chat & Test (Orchestrator / AgentRuntime via build_runtime_for).
EIA : Team Builder / EIA Factory (team_builder, org_designer), Missions et Alertes (eia.console, eia.engine).
Gouvernance : politiques (policy_decisions, write_classes), Providers (ConnectionStore, provider_center).

Aucune regle n'est reecrite : les controles (publication via validation, second regard, statut des outils,
proprietaire, contrôles AG08, decisions humaines EIA) restent ceux des services. Les identites sont celles des vues
Streamlit : l'utilisateur pour les donnees EIA et les tests, le compte de service pour les registres.
"""
from __future__ import annotations

import datetime as dt
import json
import time
import uuid
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from react_poc.api import host as H

router = APIRouter(prefix="/api")


def _jsonable(v: Any) -> Any:
    return json.loads(json.dumps(v, default=lambda o: getattr(o, "__dict__", str(o)), ensure_ascii=False))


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


def _call(label: str, fn: Callable[[], Any], status: int = 503) -> Any:
    try:
        return fn()
    except HTTPException:
        raise
    except (ValueError, PermissionError, KeyError) as e:     # regle metier refusee : message du service
        raise HTTPException(400 if not isinstance(e, PermissionError) else 403, str(e)) from e
    except Exception as e:  # noqa: BLE001 - service indisponible ou refus du service : message d'origine
        raise HTTPException(status, f"{label} : {e}") from e


def _block(fn: Callable[[], Any]) -> dict:
    """Bloc facultatif : valeur ou erreur affichee, jamais de donnee de repli."""
    try:
        return {"valeur": fn(), "erreur": ""}
    except Exception as e:  # noqa: BLE001
        return {"valeur": None, "erreur": str(e)}


def _spec_row(t) -> dict:
    return {"id": t.tool_id, "nom": t.name, "categorie": getattr(t, "category", ""), "statut": getattr(t, "status", ""),
            "proprietaire": getattr(t, "owner", ""), "description": getattr(t, "description", "")}


# =================================================== Agent Builder ==============================================
AGENT_META = ("name", "description", "icon", "category", "handle", "persona", "tagline", "call_examples", "aliases")
AGENT_CFG = ("model_endpoint", "instructions", "tool_ids", "knowledge_tables", "temperature", "max_iterations")


class AgentBody(BaseModel):
    name: str = Field(min_length=1)
    description: str = ""
    icon: str = ""
    category: str = "G\u00e9n\u00e9ral"
    handle: str = ""
    persona: str = ""
    tagline: str = ""
    call_examples: list[str] = Field(default_factory=list)
    aliases: list[str] = Field(default_factory=list)
    model_endpoint: str = ""
    instructions: str = Field(min_length=20)
    tool_ids: list[str] = Field(default_factory=list)
    knowledge_tables: list[str] = Field(default_factory=list)
    temperature: float = 0.1
    max_iterations: int = 8


def _cfg_dict(cfg) -> dict:
    return {k: getattr(cfg, k, None) for k in AGENT_CFG}


@router.get("/maker/agents")
def my_agents(sess: H.UserSession = Depends(session)):
    """Mes agents (proprietaire) et agents publies ; meme visibilite que Mes agents / Marketplace."""
    rows = _call("Registre d'agents", lambda: sess.agents(force=True))
    keep = ("agent_id", "name", "description", "category", "status", "owner", "current_version", "updated_at")
    return ok({"agents": [{k: a.get(k) for k in keep} for a in rows
                          if a.get("owner") == sess.email or a.get("status") == "publie"],
               "modele_defaut": H.settings().default_model,
               "outils": [_spec_row(t) for t in H.cached_tools() if getattr(t, "status", "publie") == "publie"]})


@router.get("/maker/agents/{agent_id}")
def agent_detail(agent_id: str, sess: H.UserSession = Depends(session)):
    repo = H.repository()
    a = _call("Registre d'agents", lambda: repo.get_agent(agent_id))
    if not a or (a.get("status") != "publie" and a.get("owner") != sess.email):
        raise HTTPException(404, "Agent introuvable ou non accessible.")
    cfg = _call("Configuration", lambda: repo.get_config(agent_id))
    return ok({"agent": a, "config": _cfg_dict(cfg) if cfg else {}, "modifiable": a.get("owner") == sess.email})


@router.post("/maker/agents")
def save_agent(body: AgentBody, agent_id: str = "", sess: H.UserSession = Depends(session)):
    """Brouillon uniquement : la publication passe par une demande de validation (regle du depot)."""
    repo, d = H.repository(), body.model_dump()
    meta = {k: d[k] for k in AGENT_META}
    cfg = {k: d[k] for k in AGENT_CFG}
    cfg["model_endpoint"] = cfg["model_endpoint"] or H.settings().default_model
    if agent_id:
        a = _call("Registre d'agents", lambda: repo.get_agent(agent_id))
        if not a or a.get("owner") != sess.email:
            raise HTTPException(403, "Seul le propri\u00e9taire peut modifier cet agent.")
        v = _call("Enregistrement", lambda: repo.save_version(agent_id, meta, cfg, sess.email, "brouillon"), 400)
        out = {"agent_id": agent_id, "version": v}
    else:
        out = {"agent_id": _call("Cr\u00e9ation", lambda: repo.create_agent(meta, cfg, sess.email, "brouillon"), 400),
               "version": 1}
    sess.refresh_data()
    return ok(out)


class DesignBody(BaseModel):
    description: str = Field(min_length=10)
    perimetre: str = ""


@router.post("/maker/agents/design")
def design_agent(body: DesignBody, sess: H.UserSession = Depends(session)):
    """Copilote de creation (AgentDesigner) : proposition de brouillon, jamais enregistree automatiquement."""
    t0 = time.monotonic()
    res = _call("Copilote de cr\u00e9ation", lambda: sess.build_designer().design(body.description, body.perimetre or None))
    try:
        H.repository().log_generation("creation", sess.email, body.description, body.perimetre or None,
                                      H.settings().default_model, res.raw_proposal, res.draft, res.warnings,
                                      latency_ms=int((time.monotonic() - t0) * 1000))
    except Exception:  # noqa: BLE001 - la journalisation ne bloque pas la proposition
        pass
    return ok({"brouillon": res.draft, "avertissements": res.warnings, "hypotheses": res.hypotheses,
               "questions_test": res.test_questions})


@router.post("/maker/agents/{agent_id}/actions/{op}")
def agent_op(agent_id: str, op: str, sess: H.UserSession = Depends(session)):
    pub, repo = H.publication_service(), H.repository()
    a = _call("Registre d'agents", lambda: repo.get_agent(agent_id))
    if not a or a.get("owner") != sess.email:
        raise HTTPException(403, "Seul le propri\u00e9taire peut agir sur cet agent.")
    if op == "submit":
        rid, warns = _call("Publication", lambda: pub.submit(agent_id, sess.email), 400)
        out = {"demande": rid, "avertissements": warns}
    elif op == "cancel":
        _call("Publication", lambda: pub.cancel(agent_id, sess.email), 400)
        out = {"statut": "brouillon"}
    elif op == "archive":
        _call("Archivage", lambda: repo.set_status(agent_id, "archive"), 400)
        out = {"statut": "archive"}
    else:
        raise HTTPException(404, f"Op\u00e9ration inconnue : {op}")
    sess.refresh_data()
    return ok(out)


# =================================================== Validation et publication ==================================
@router.get("/maker/validation")
def validation(sess: H.UserSession = Depends(session)):
    pub = H.publication_service()
    return ok({"a_valider": _call("Validation", lambda: pub.pending_for(sess.email)),
               "domaines": _call("Validation", lambda: pub.validable_domains(sess.email)),
               "historique": _call("Validation", lambda: pub.requests(limit=100))})


class PubDecision(BaseModel):
    approuver: bool
    note: str = ""


@router.post("/maker/validation/{request_id}")
def validation_decide(request_id: str, body: PubDecision, sess: H.UserSession = Depends(session)):
    st = _call("Validation", lambda: H.publication_service().decide(request_id, sess.email, body.approuver, body.note), 400)
    sess.refresh_data()
    return ok({"statut": st})


# =================================================== Chat & Test ================================================
class ChatBody(BaseModel):
    message: str = Field(min_length=1)
    nouvelle: bool = False


@router.post("/maker/agents/{agent_id}/chat")
def agent_chat(agent_id: str, body: ChatBody, sess: H.UserSession = Depends(session)):
    """Un tour de conversation avec l'agent (meme runtime que Chat & Test, avec les droits de l'utilisateur)."""
    from dataclasses import replace
    from react_poc.api.shell_model import with_presentation
    repo = H.repository()
    a = _call("Registre d'agents", lambda: repo.get_agent(agent_id))
    if not a or a.get("status") == "archive" or (a.get("status") != "publie" and a.get("owner") != sess.email):
        raise HTTPException(404, "Agent introuvable ou non accessible.")
    cfg = _call("Configuration", lambda: repo.get_config(agent_id))
    key = f"chat:{agent_id}"
    with sess.lock:
        s = sess.values.get(key, (0, None))[1]
        if s is None or body.nouvelle:
            s = {"conv": uuid.uuid4().hex, "history": [], "logged": 0, "pending": None}
            sess.values[key] = (time.monotonic(), s)

        def log(ev):
            try:
                repo.log_tool_call(s["conv"], agent_id, sess.email, ev)
            except Exception:  # noqa: BLE001
                pass
        shown = replace(cfg, instructions=with_presentation(cfg.instructions))
        rt, exec_cfg, warns = _call("Runtime", lambda: sess.build_runtime_for(shown, on_tool_event=log,
                                                                               conversation_id=s["conv"]))
        if s.get("pending"):
            raise HTTPException(400, "Une action de l'agent attend votre d\u00e9cision (Approuver / Refuser).")
        user_msg = {"role": "user", "content": body.message}
        res = _call("Agent", lambda: rt.run(exec_cfg, s["history"] + [user_msg]))
        _chat_record(sess, s, cfg, res, [user_msg])
    return ok(_chat_reply(s, res, warns, sess))


def _chat_record(sess: H.UserSession, s: dict, cfg, res, prefix: list[dict]) -> None:
    """Meme traitement que handle() de ui/chat_panel : action en attente, historique, journal."""
    if getattr(res, "pending", None):
        s["pending"] = {"pending": res.pending, "messages": res.messages}
    else:
        s["pending"] = None
        s["history"] = [m for m in res.messages if m["role"] != "system"]
    try:
        s["logged"] = H.repository().log_messages(s["conv"], cfg, sess.email, prefix + list(res.new_messages),
                                                  s["logged"], res.latency_ms, usage=getattr(res, "usage", None))
    except Exception:  # noqa: BLE001
        pass


def _chat_outputs(sess: H.UserSession | None, res, mission: str = "") -> list[dict]:
    """Sorties affichables des outils du tour (graphiques, tableaux, SmartArt et organigrammes, cartes, KPI, Excel,
    rapports), y compris celles d'un agent sollicité par délégation ou d'une équipe : même mise en forme que HAKIM
    (hakim_outputs.mesh_view). Les contenus lourds restent côté serveur et sont servis par /api/hakim/visuals,
    /api/hakim/files et /api/hakim/reports (conversation de l'utilisateur)."""
    if sess is None or not getattr(res, "events", None):
        return []
    from react_poc.api import hakim_outputs as HO
    from react_poc.api import hakim_service as HS
    st = HS.state(sess)
    evs = [{"tool_id": e.tool_id, "arguments": e.arguments or {}, "status": e.status, "result": e.result,
            "error": e.error, "duration_ms": getattr(e, "duration_ms", 0)} for e in res.events]
    out = []
    has = lambda step: any(step.get(k) for k in ("visuels", "excels", "kpis", "rapports", "documents"))  # noqa: E731
    for step in (HO.mesh_view(st, {"events": evs}) or {}).get("etapes") or []:
        if has(step):
            out.append(step)
    for ev in evs:                       # demander_a_equipe : sorties de l'équipe (résultat _ui_mesh)
        mesh = ev["result"].get("_ui_mesh") if ev["status"] == "succes" and isinstance(ev["result"], dict) else None
        for step in (HO.mesh_view(st, mesh) or {}).get("etapes") or []:
            if has(step):
                out.append(step)
    _persist_documents(sess, st, out, mission)
    return out


def _persist_documents(sess: H.UserSession, st: dict, steps: list[dict], mission: str = "") -> None:
    """Livrables multi-formats : enregistrés dans le registre existant (Workspace, producteur, mission, sources,
    formats, version, statut). Un échec d'enregistrement est affiché, le téléchargement reste possible."""
    from react_poc.api import document_registry as DR
    from react_poc.api import hakim_outputs as HO
    for step in steps:
        for d in step.get("documents") or []:
            entry = HO.document(st, d["id"])
            if entry is not None and not entry.get("ref"):
                d.update(DR.persist(sess, entry, mission))


def _chat_reply(s: dict, res, warns=None, sess: H.UserSession | None = None) -> dict:
    text = "\n\n".join(m["content"] for m in res.new_messages if m.get("role") == "assistant" and m.get("content"))
    p = (s.get("pending") or {}).get("pending")
    try:
        asked = [m.get("content") for m in (s.get("history") or []) if isinstance(m, dict) and m.get("role") == "user"]
        sorties = _chat_outputs(sess, res, str(asked[-1] if asked else "")[:300])
    except Exception as e:  # noqa: BLE001 - sortie illisible : signalée, la réponse reste affichée
        sorties, warns = [], list(warns or []) + [f"Sorties des outils non affichables : {e}"]
    return {"conversation": s["conv"],
            "reponse": text or ("" if p else "L'agent n'a renvoy\u00e9 aucun texte."),
            "outils": [{"outil": e.tool_id, "statut": e.status, "erreur": e.error} for e in res.events],
            "sorties": sorties,
            # Chat interactif : blocs choisis par le modèle (outil de présentation), contenu lu par l'application
            "blocs": [e.result["_ui_bloc"] for e in res.events if e.status == "succes" and isinstance(e.result, dict)
                      and isinstance(e.result.get("_ui_bloc"), dict)][:1],
            "avertissements": [str(w) for w in (warns or [])],
            "en_attente": {"outil": p.get("tool"), "arguments": p.get("arguments")} if p else None}


class ChatDecision(BaseModel):
    approuver: bool


@router.post("/maker/agents/{agent_id}/chat/decision")
def agent_chat_decision(agent_id: str, body: ChatDecision, sess: H.UserSession = Depends(session)):
    """Approuver ou refuser l'outil d'ecriture demande par l'agent (rt.resume, comme Chat & Test)."""
    from dataclasses import replace
    from react_poc.api.shell_model import with_presentation
    repo = H.repository()
    cfg = _call("Configuration", lambda: repo.get_config(agent_id))
    with sess.lock:
        s = sess.values.get(f"chat:{agent_id}", (0, None))[1]
        if not s or not s.get("pending"):
            raise HTTPException(400, "Aucune action en attente.")

        def log(ev):
            try:
                repo.log_tool_call(s["conv"], agent_id, sess.email, ev)
            except Exception:  # noqa: BLE001
                pass
        shown = replace(cfg, instructions=with_presentation(cfg.instructions))
        rt, exec_cfg, warns = _call("Runtime", lambda: sess.build_runtime_for(shown, on_tool_event=log,
                                                                               conversation_id=s["conv"]))
        pend = s["pending"]
        res = _call("Agent", lambda: rt.resume(exec_cfg, pend["messages"], {pend["pending"]["call"]["id"]: body.approuver}))
        _chat_record(sess, s, cfg, res, [])
    return ok(_chat_reply(s, res, warns, sess))


# =================================================== Tool Builder et Flux =======================================
@router.get("/maker/tools")
def tools(sess: H.UserSession = Depends(session)):
    from backend import tool_builder as tb
    rows = [{**_spec_row(t), "personnalise": tb.is_custom(t)} for t in H.cached_tools()
            if getattr(t, "status", "publie") == "publie" or getattr(t, "owner", "") == sess.email]
    return ok({"outils": rows})


@router.get("/maker/tools/{tool_id}")
def tool_detail(tool_id: str, sess: H.UserSession = Depends(session)):
    from backend import tool_builder as tb
    spec = next((t for t in H.cached_tools() if t.tool_id == tool_id), None)
    if spec is None:
        raise HTTPException(404, "Outil introuvable.")
    return ok({"outil": _spec_row(spec), "brouillon": tb.draft_from_spec(spec) if tb.is_custom(spec) else None,
               "versions": _call("Versions", lambda: H.repository().tool_versions(tool_id)),
               "modifiable": tb.is_custom(spec) and getattr(spec, "owner", "") == sess.email})


class ToolDraft(BaseModel):
    brouillon: dict
    arguments_test: dict = Field(default_factory=dict)
    statut: str = "brouillon"
    note: str = ""


@router.post("/maker/tools/test")
def tool_test(body: ToolDraft, sess: H.UserSession = Depends(session)):
    """Verification (acces, compilation) puis test, comme le Tool Builder ; aucune ecriture."""
    from backend import tool_builder as tb
    draft = tb.normalize(body.brouillon)
    existing = {t.tool_id: t for t in H.cached_tools()}
    chk = _call("V\u00e9rification", lambda: tb.check(draft, existing, sess.email, sess.sql), 400)
    result = None
    if chk.ok:
        spec = tb.build_spec(draft, sess.email)
        result = _call("Test", lambda: tb.run_test(spec, body.arguments_test, sess.tool_context(user_email="")), 400)
    return ok({"empreinte": tb.fingerprint(draft), "erreurs": chk.errors, "avertissements": chk.warnings,
               "resultat": result})


@router.post("/maker/tools")
def tool_save(body: ToolDraft, sess: H.UserSession = Depends(session)):
    """Enregistrement apres un test reussi sur la meme empreinte (regle du Tool Builder)."""
    from backend import tool_builder as tb
    draft = tb.normalize(body.brouillon)
    existing = {t.tool_id: t for t in H.cached_tools()}
    chk = _call("V\u00e9rification", lambda: tb.check(draft, existing, sess.email, sess.sql), 400)
    if not chk.ok:
        raise HTTPException(400, " ".join(chk.errors))
    spec = tb.build_spec(draft, sess.email)
    result = _call("Test", lambda: tb.run_test(spec, body.arguments_test, sess.tool_context(user_email="")), 400)
    if not (isinstance(result, dict) and result.get("ok", result.get("succes", True)) and not result.get("error")):
        raise HTTPException(400, "Test en \u00e9chec : l'outil n'est pas enregistr\u00e9.")
    spec = tb.build_spec(draft, sess.email, status=body.statut if body.statut in ("brouillon", "publie") else "brouillon")
    v = _call("Enregistrement", lambda: H.repository().save_custom_tool(spec, sess.email, result, body.note), 400)
    sess.refresh_data()
    return ok({"outil": spec.tool_id, "version": v, "statut": spec.status})


class ToolStatus(BaseModel):
    statut: str


@router.post("/maker/tools/{tool_id}/status")
def tool_status(tool_id: str, body: ToolStatus, sess: H.UserSession = Depends(session)):
    _call("Statut", lambda: H.repository().set_tool_status(tool_id, body.statut, sess.email), 400)
    sess.refresh_data()
    return ok({"outil": tool_id, "statut": body.statut})


@router.post("/maker/tools/design")
def tool_design(body: DesignBody, sess: H.UserSession = Depends(session)):
    res = _call("Copilote d'outils", lambda: sess.build_tool_designer().design(body.description, body.perimetre or None))
    return ok({"brouillon": res.draft, "erreurs": res.check.errors, "avertissements": res.check.warnings,
               "hypotheses": res.hypotheses, "non_supporte": res.unsupported})


@router.get("/maker/flux")
def flux(sess: H.UserSession = Depends(session)):
    from backend import flux as FX
    specs = [t for t in H.cached_tools() if FX.is_flux(t)]
    return ok({"flux": [_spec_row(t) for t in specs if t.status == "publie" or t.owner == sess.email],
               "demandes": _call("Demandes de flux", lambda: H.repository().list_flux_requests(sess.email))})


class FluxTest(BaseModel):
    arguments: dict = Field(default_factory=dict)


@router.post("/maker/flux/{flux_id}/test")
def flux_test(flux_id: str, body: FluxTest, sess: H.UserSession = Depends(session)):
    """Banc de test de la page Flux : depose une demande de test en attente (flow_tools.submit, test=True)."""
    from backend import flux as FX
    from tools import flow_tools
    spec = next((t for t in H.cached_tools() if t.tool_id == flux_id), None)
    if spec is None or not FX.is_flux(spec):
        raise HTTPException(404, "Flux introuvable.")
    if spec.status != "publie" and spec.owner != sess.email:
        raise HTTPException(403, "Flux non publi\u00e9 appartenant \u00e0 un autre utilisateur.")
    return ok(_call("Test du flux", lambda: flow_tools.submit(H.app_providers().data, spec, body.arguments, sess.email,
                                                              "", "", test=True), 400))


# =================================================== EIA : Team Builder, Missions, Alertes =======================
def _eia_repo(sess: H.UserSession):
    from backend.eia import store as es
    return es.EiaRepository(es.SqlEiaStore(sess.providers().data, H.settings().table))     # identite utilisateur


def _team(sess: H.UserSession, team_id: str, workspace: str = ""):
    from backend import config as app_config
    from backend.eia import team_builder as tb
    repo = _eia_repo(sess)
    teams = _call("\u00c9quipes EIA", lambda: tb.teams(repo))
    if workspace:                         # A2 : seulement les équipes déployées par le Workspace courant
        from backend.factory import workspace_scope as WS
        from react_poc.api.ws_scope import scope_for
        teams = WS.teams(teams, scope_for(sess, workspace))
        if team_id and team_id not in teams:
            raise HTTPException(403, f"\u00c9quipe hors du Workspace : {team_id}")
        if not teams:
            raise HTTPException(404, "Aucune \u00e9quipe de ce Workspace n'est encore d\u00e9ploy\u00e9e et configur\u00e9e.")
    if not teams:
        raise HTTPException(404, "Aucune \u00e9quipe EIA configur\u00e9e.")
    tid = team_id or teams[0]
    if tid not in teams:
        raise HTTPException(404, f"\u00c9quipe inconnue : {tid}")
    cfg = _call("Configuration d'\u00e9quipe", lambda: tb.resolve(tid, repo, app_config.data_scope()), 400)
    return cfg, repo, teams


def _team_ws(sess: H.UserSession, team_id: str, workspace: str = ""):
    """A2 : sans Workspace, appel inchangé (compatibilité) ; avec Workspace, équipes du Workspace seulement."""
    return _team(sess, team_id, workspace) if workspace else _team(sess, team_id)


@router.get("/eia/cockpit")
def eia_domain_cockpit(team: str = "", horizon: int = 3, refresh: bool = False, workspace: str = "",
                       sess: H.UserSession = Depends(session)):
    """Cockpit KPI du domaine (views/cockpit.py) : valeurs, variations, tendance, prevision et alertes, lecture seule
    avec les droits de l'utilisateur ; seuils et previsions gardent leur statut ("a valider")."""
    import datetime as dt
    from backend import cockpit as CP
    from backend.eia.adapters import SqlKpiSource
    if not 1 <= horizon <= 6:
        raise HTTPException(400, "Horizon de pr\u00e9vision : 1 \u00e0 6 mois.")
    cfg, _, teams = _team_ws(sess, team, workspace)
    cache = sess.sql_result_cache()
    if refresh:
        cache.store.clear()
    cp = _call("Cockpit", lambda: CP.cockpit(cfg, SqlKpiSource(cache), dt.date.today(), horizon))
    return ok({**cp, "equipes": teams, "horizon": horizon,
               "cache": {"reutilises": cache.hits, "lus": cache.misses}})


@router.get("/eia/missions")
def eia_missions(team: str = "", workspace: str = "", sess: H.UserSession = Depends(session)):
    from backend.eia import console as cs
    cfg, repo, teams = _team_ws(sess, team, workspace)
    return ok({"equipes": teams, "equipe": cfg.team_id, "libelles": cs.LABELS,
               "recommandations": _call("Recommandations", lambda: cs.open_recommendations(repo, cfg.team_id)),
               "missions": _call("Missions", lambda: repo.missions(cfg.team_id)),
               "cycles": _call("Cycles", lambda: cs.runs(repo, cfg.team_id))})


@router.get("/eia/missions/{mission_id}")
def eia_mission(mission_id: str, team: str = "", workspace: str = "", sess: H.UserSession = Depends(session)):
    from backend.eia import console as cs
    cfg, repo, _ = _team_ws(sess, team, workspace)
    return ok(_call("Mission", lambda: cs.mission_detail(repo, cfg.team_id, mission_id), 400))


class EiaDecision(BaseModel):
    objet: str
    statut: str
    task_id: str = ""
    assignment_id: str = ""


@router.post("/eia/missions/{mission_id}/decision")
def eia_decide(mission_id: str, body: EiaDecision, team: str = "", workspace: str = "", sess: H.UserSession = Depends(session)):
    from backend.eia import console as cs
    cfg, repo, _ = _team_ws(sess, team, workspace)
    return ok(_call("D\u00e9cision", lambda: cs.decide(repo, cfg.team_id, sess.email, mission_id, body.objet, body.statut,
                                                     task_id=body.task_id, assignment_id=body.assignment_id), 400))


@router.post("/eia/recommendations/{reco_id}/prepare")
def eia_prepare(reco_id: str, team: str = "", workspace: str = "", sess: H.UserSession = Depends(session)):
    from backend.eia import engine
    from backend.eia.adapters import SqlKpiSource
    cfg, repo, _ = _team_ws(sess, team, workspace)
    return ok(_call("Pr\u00e9paration", lambda: engine.prepare_mission(cfg, repo, reco_id, sess.email,
                                                                    source=SqlKpiSource(sess.sql)), 400))


@router.post("/eia/cycle")
def eia_cycle(team: str = "", workspace: str = "", sess: H.UserSession = Depends(session)):
    """Cycle d'analyse (propositions uniquement : aucune decision n'est prise par un agent)."""
    from backend.eia import engine
    from backend.eia.adapters import SqlKpiSource
    cfg, repo, _ = _team_ws(sess, team, workspace)
    def run():
        engine._human(sess.email)                  # meme controle que la page Streamlit : declenche par un humain
        out = engine.run_cycle(cfg, SqlKpiSource(sess.sql), repo, actor=sess.email)
        return {"run_id": out.get("run_id"), "statut": out.get("statut"), "synthese": out.get("synthese")}
    return ok(_call("Cycle", run, 400))


@router.post("/eia/missions/{mission_id}/learn")
def eia_learn(mission_id: str, team: str = "", workspace: str = "", sess: H.UserSession = Depends(session)):
    """Bilan d'une mission terminee (engine.learn_mission), comme l'onglet Missions."""
    from backend.eia import engine
    from backend.eia.adapters import SqlKpiSource
    cfg, repo, _ = _team_ws(sess, team, workspace)
    return ok(_call("Bilan", lambda: engine.learn_mission(cfg, repo, SqlKpiSource(sess.sql), mission_id), 400))


@router.post("/eia/missions/{mission_id}/bilan")
def eia_learning_bilan(mission_id: str, team: str = "", workspace: str = "", sess: H.UserSession = Depends(session)):
    """F60 : bilan LEARN d'une mission EIA cloturee (LN.bilan_eia_mission), conserve en session pour F61."""
    from backend import learning as LN
    from backend.eia import engine
    from backend.eia.adapters import SqlKpiSource
    cfg, repo, _ = _team_ws(sess, team, workspace)
    b = _call("Bilan", lambda: LN.bilan_eia_mission(engine.learn_mission(cfg, repo, SqlKpiSource(sess.sql), mission_id)), 400)
    sess.values["ln_eia_b"] = b
    return ok(b)


@router.get("/eia/alerts")
def eia_alerts(team: str = "", workspace: str = "", sess: H.UserSession = Depends(session)):
    from backend.eia import console as cs
    cfg, repo, teams = _team_ws(sess, team, workspace)
    alerts = _call("Alertes", lambda: repo.alerts(cfg.team_id, limit=1000))
    return ok({"equipes": teams, "equipe": cfg.team_id, "synthese": cs.alert_summary(alerts),
               "canal": _call("Canal", lambda: cs.notification_status(cfg, alerts, dt.date.today())),
               "alertes": [{**a, "actions": cs.alert_actions(a)} for a in alerts]})


class AlertDecision(BaseModel):
    statut: str


@router.post("/eia/alerts/{alert_id}")
def eia_alert_decide(alert_id: str, body: AlertDecision, team: str = "", workspace: str = "", sess: H.UserSession = Depends(session)):
    from backend.eia import console as cs
    cfg, repo, _ = _team_ws(sess, team, workspace)
    _call("Alerte", lambda: cs.decide_alert(repo, cfg.team_id, sess.email, alert_id, body.statut), 400)
    return ok({"alerte": alert_id, "statut": body.statut})


# --- Team Builder / EIA Factory ---------------------------------------------------------------------------------
@router.get("/eia/factory")
def eia_factory(sess: H.UserSession = Depends(session)):
    """Plans avec decouverte (source du Team Builder) et equipes concues (team_configs)."""
    from backend.eia import team_builder as tb
    svc, admin = H.transformation_service(), sess.is_admin()
    plans = []
    for p in _call("Transformation Center", lambda: svc.list_plans(sess.email, admin)):
        try:
            full = svc.get(p["plan_id"], sess.email, admin)
        except Exception:  # noqa: BLE001 - plan non lisible : ignore
            continue
        if full.get("discovery"):
            plans.append({"plan_id": p["plan_id"], "nom": p.get("name"), "decouverte": full["discovery"].get("date"),
                          "perimetre": full["discovery"].get("perimetre")})
    repo = _eia_repo(sess)
    configs = _call("\u00c9quipes con\u00e7ues", repo.team_configs)
    return ok({"plans": plans, "configurations": [{**r, "manquants": tb.deployable(r)} for r in configs],
               "phases": list(tb.PHASES), "max_kpis": tb.MAX_KPIS, "filieres": list(_filieres())})


def _filieres():
    from backend import teams as TM
    return TM.FILIERES


class TeamRun(BaseModel):
    plan_id: str
    phase: str = "decouverte"
    team_id: str = ""
    nom: str = ""
    description: str = ""
    objectifs: list[str] = Field(default_factory=list)
    kpi_ids: list[str] | None = None


def _discovery(sess: H.UserSession, plan_id: str) -> dict:
    p = _call("Plan", lambda: H.transformation_service().get(plan_id, sess.email, sess.is_admin()), 404)
    if not p.get("discovery"):
        raise HTTPException(400, "Ce plan n'a pas de d\u00e9couverte : lancez-la dans le Transformation Center.")
    return p["discovery"]


@router.post("/eia/factory/run")
def eia_factory_run(body: TeamRun, sess: H.UserSession = Depends(session)):
    """Phases AG01 / AG10 / AG08 jusqu'a la phase demandee ; aucune ecriture (team_builder.run)."""
    from backend import config as app_config
    from backend.eia import team_builder as tb
    from backend.eia.adapters import SqlKpiSource
    disc = _discovery(sess, body.plan_id)
    out = _call("Team Builder", lambda: tb.run(lambda: disc, SqlKpiSource(sess.sql), team_id=body.team_id, name=body.nom,
                                               description=body.description, objectives=body.objectifs,
                                               kpi_ids=body.kpi_ids, owner=sess.email, upto=body.phase,
                                               data_scope=app_config.data_scope()), 400)
    sess.values["tb_out"] = (time.monotonic(), {"plan_id": body.plan_id, "out": out})
    return ok(out)


@router.post("/eia/factory/draft")
def eia_factory_draft(sess: H.UserSession = Depends(session)):
    """Enregistre en brouillon le dernier resultat complet (phase deploiement) du Team Builder."""
    from backend.eia import team_builder as tb
    last = (sess.values.get("tb_out") or (0, None))[1]
    out = (last or {}).get("out") or {}
    if out.get("phase_atteinte") != "deploiement":
        raise HTTPException(400, "Ex\u00e9cutez d'abord le Team Builder jusqu'\u00e0 la phase d\u00e9ploiement.")
    row = tb.build(out["architecture"], out["controles"], out.get("recette"), sess.email)
    return ok({"configuration": _call("Enregistrement", lambda: _eia_repo(sess).save_team_config(row), 400)})


class ConfigStatus(BaseModel):
    statut: str


@router.post("/eia/factory/configs/{config_id}")
def eia_config_status(config_id: str, body: ConfigStatus, sess: H.UserSession = Depends(session)):
    from backend.eia import team_builder as tb
    repo = _eia_repo(sess)
    if body.statut not in ("en_service", "retiree"):
        raise HTTPException(400, "Statut : en_service | retiree")
    rows = {r["config_id"]: r for r in _call("\u00c9quipes con\u00e7ues", repo.team_configs)}
    if config_id not in rows:
        raise HTTPException(404, "Configuration introuvable.")
    if body.statut == "en_service":
        missing = tb.deployable(rows[config_id])
        if missing:
            raise HTTPException(400, " ; ".join(missing))
        _call("Mise en service", lambda: repo.set_team_config_status(config_id, "en_service", sess.email, missing), 400)
    else:
        _call("Retrait", lambda: repo.set_team_config_status(config_id, "retiree", sess.email), 400)
    return ok({"configuration": config_id, "statut": body.statut})


class OrgBody(BaseModel):
    plan_id: str
    domaine: str = Field(min_length=1)
    filiere: str = "Transverse"
    equipe_eia: str = ""


@router.post("/eia/factory/org")
def eia_org_propose(body: OrgBody, sess: H.UserSession = Depends(session)):
    """Organigramme d'agents propose (apercu sans ecriture), conserve en session pour le deploiement."""
    from backend.eia import org_designer as od
    from backend.eia import team_builder as tb
    disc = _discovery(sess, body.plan_id)
    taken = [a.get("handle") for a in sess.agents()] + [t.get("handle") for t in sess.teams()]
    org = _call("Organigramme", lambda: od.propose(disc, tb.kpi_candidates(disc), domain=body.domaine,
                                                   filiere=body.filiere, owner=sess.email,
                                                   eia_team_id=body.equipe_eia, taken=taken), 400)
    sess.values["tb_org"] = (time.monotonic(), org)
    return ok(org)


class DeployBody(BaseModel):
    agents: list[str] = Field(min_length=1)


@router.post("/eia/factory/org/deploy")
def eia_org_deploy(body: DeployBody, sess: H.UserSession = Depends(session)):
    """Cree les agents et equipes selectionnes en brouillon, au nom de l'utilisateur (org_designer.deploy)."""
    from backend.eia import org_designer as od
    org = (sess.values.get("tb_org") or (0, None))[1]
    if not org:
        raise HTTPException(400, "Proposez d'abord un organigramme.")
    res = _call("D\u00e9ploiement", lambda: od.deploy(org, body.agents, H.repository(), H.team_repository(), sess.email), 400)
    sess.refresh_data()
    return ok(res)


# =================================================== Team Builder : modes IA / manuel / modele (ui/team_builder_modes)
def _design_agents(sess: H.UserSession) -> list[dict]:
    return [a for a in sess.agents() if a.get("status") != "archive"]


def _draft_view(sess: H.UserSession, d: dict) -> dict:
    """Brouillon commun + organigramme + controles (TM.validate) + ecarts avec la version enregistree."""
    from backend import team_design as TD
    from backend import teams as TM
    agents = _design_agents(sess)
    team = d["equipe"]
    out = {"brouillon": d, "organigramme": TD.org(team, agents, d.get("roles")),
           "erreurs": TM.validate(TM.normalize(team), sess.agents(), sess.teams()), "ecarts": None}
    if d.get("team_id"):
        cur = next((t for t in sess.teams() if t["team_id"] == d["team_id"]), None)
        if cur:
            out["ecarts"] = TD.diff(cur, team)
    return out


@router.get("/maker/teams/design")
def team_design_catalog(sess: H.UserSession = Depends(session)):
    from backend import team_design as TD
    from backend import teams as TM
    agents = _design_agents(sess)
    return ok({"modes": TD.MODES, "modeles": TD.blueprints(), "filieres": list(TM.FILIERES),
               "limites": TD.DEFAULT_LIMITS, "max_membres": TM.MAX_MEMBERS, "max_mission": TM.MAX_MISSION,
               "agents": [{"agent_id": a["agent_id"], "name": a.get("name"), "status": a.get("status"),
                           "coordinateur": TM.is_coordinator(a), "tool_ids": a.get("tool_ids") or []} for a in agents]})


class TeamPropose(BaseModel):
    mode: str
    filiere: str = "Transverse"
    objectif: str = ""
    nom: str = ""
    mission: str = ""
    chef: str | None = None
    membres: list[str] = Field(default_factory=list)
    limites: dict = Field(default_factory=dict)
    modele: str = ""


@router.post("/maker/teams/design/propose")
def team_design_propose(body: TeamPropose, sess: H.UserSession = Depends(session)):
    """Les trois modes produisent le meme brouillon (team_design) ; rien n'est enregistre."""
    from backend import team_design as TD
    agents = _design_agents(sess)

    def build():
        if body.mode == "ia":
            if not body.objectif.strip():
                raise ValueError("Objectif obligatoire.")
            return TD.assisted(body.objectif, agents, filiere=body.filiere, owner=sess.email)
        if body.mode == "manuel":
            lim = {k: int(v) for k, v in body.limites.items() if k in TD.DEFAULT_LIMITS}
            return TD.manual(body.nom, body.mission, body.chef, body.membres, body.filiere, sess.email, limits=lim)
        if body.mode == "modele":
            return TD.from_blueprint(body.modele, agents, filiere=body.filiere, owner=sess.email)
        raise ValueError("Mode : ia | manuel | modele")
    return ok(_draft_view(sess, _call("Brouillon d'\u00e9quipe", lambda: build().as_dict(), 400)))


class TeamEdit(BaseModel):
    brouillon: dict
    operation: str
    agent_id: str | None = None


@router.post("/maker/teams/design/edit")
def team_design_edit(body: TeamEdit, sess: H.UserSession = Depends(session)):
    """Actions de l'editeur d'organigramme (fonctions pures de team_design)."""
    from backend import team_design as TD
    ops = {"monter": lambda t, a: TD.move(t, a, -1), "descendre": lambda t, a: TD.move(t, a, 1),
           "principal": TD.toggle_primary, "retirer": TD.remove_member, "ajouter": TD.add_member,
           "chef": TD.set_lead}
    if body.operation not in ops:
        raise HTTPException(400, f"Op\u00e9ration inconnue : {body.operation}")
    d = dict(body.brouillon)
    d["equipe"] = _call("\u00c9dition", lambda: ops[body.operation](d["equipe"], body.agent_id), 400)
    return ok(_draft_view(sess, d))


class TeamSave(BaseModel):
    brouillon: dict


@router.post("/maker/teams/design/save")
def team_design_save(body: TeamSave, sess: H.UserSession = Depends(session)):
    """Enregistrement en brouillon (TeamRepository.save) ; refuse si les controles d'equipe echouent."""
    from backend import teams as TM
    d = body.brouillon
    errs = TM.validate(TM.normalize(d["equipe"]), sess.agents(), sess.teams())
    if errs:
        raise HTTPException(400, " ".join(errs))
    tid = _call("Enregistrement", lambda: H.team_repository().save(
        {**d["equipe"], "team_id": d.get("team_id")}, sess.email,
        note=f"Team Builder ({d.get('mode_libelle', '')})"), 400)
    sess.refresh_data()
    return ok(_draft_view(sess, {**d, "team_id": tid}))


def _team_row(sess: H.UserSession, team_id: str) -> dict:
    team = next((t for t in sess.teams(force=True) if t["team_id"] == team_id), None)
    if team is None:
        raise HTTPException(404, "\u00c9quipe introuvable.")
    return team


@router.get("/maker/teams/{team_id}/test")
def team_test_state(team_id: str, sess: H.UserSession = Depends(session)):
    from backend.runtime import team_testing as TT
    team = _team_row(sess, team_id)
    ready = _block(lambda: TT.publish_ready(H.team_repository().test_history(team_id), team))
    return ok({"scenarios": [{"question": s.question, "attendus": list(s.attendus), "membres": list(s.membres)}
                             for s in TT.default_scenarios(team, sess.agents())],
               "publiable": ready["valeur"][0] if ready["valeur"] else False,
               "motif": ready["valeur"][1] if ready["valeur"] else ready["erreur"]})


class TeamTest(BaseModel):
    scenarios: list[dict] = Field(min_length=1)


@router.post("/maker/teams/{team_id}/test")
def team_test_run(team_id: str, body: TeamTest, sess: H.UserSession = Depends(session)):
    """Scenarios rejoues sur l'agent cible de l'equipe (meme runtime), rapport historise (record_test)."""
    from backend import teams as TM
    from backend.runtime import team_testing as TT
    team = _team_row(sess, team_id)
    target = TM.target_agent(TM.normalize(team))
    cfg = H.repository().get_config(target) if target else None
    if cfg is None:
        raise HTTPException(400, "\u00c9quipe sans agent cible (chef ou membre unique) : test impossible.")

    # Recette SC05 : la délégation passe par l'outil dynamique ask_agent (argument « agent » = nom de l'agent) ;
    # on la rattache à l'agent_id attendu par les scénarios (sinon le contrôle « délégation » échoue toujours).
    # Noms rattachés en priorité aux membres de CETTE équipe (des homonymes existent dans d'autres équipes).
    tnorm = TM.normalize(team)
    team_ids = set(tnorm.get("members") or []) | {tnorm.get("lead_agent_id") or ""}
    agents_all = sess.agents()
    by_name = {str(a.get("name") or ""): a["agent_id"] for a in agents_all if a["agent_id"] not in team_ids}
    by_name.update({str(a.get("name") or ""): a["agent_id"] for a in agents_all if a["agent_id"] in team_ids})

    def _delegue(e) -> str | None:
        if str(e.tool_id).startswith("agent:"):
            return e.tool_id[6:]
        if e.tool_id == "ask_agent":
            nom = str((e.arguments or {}).get("agent") or "")
            return by_name.get(nom, nom or None)
        return None

    def ask(q: str) -> dict:
        rt, run_cfg, _ = sess.build_runtime_for(cfg, conversation_id="team-test")
        res = rt.run(run_cfg, [{"role": "user", "content": q}])
        ev = [{"outil": e.tool_id, "statut": e.status, "agent": _delegue(e)} for e in res.events]
        return {"texte": res.final_text or "", "evenements": ev, "en_attente": bool(res.pending)}
    scs = [TT.Scenario(str(s.get("question") or ""), [str(x) for x in s.get("attendus") or []],
                       [str(x) for x in s.get("membres") or []]) for s in body.scenarios if str(s.get("question") or "").strip()]
    rep = _call("Test d'\u00e9quipe", lambda: TT.run(team, scs, ask), 400)
    _call("Historique de test", lambda: H.team_repository().record_test(team_id, sess.email, rep))
    return ok(rep)


@router.post("/maker/teams/{team_id}/blueprint")
def team_blueprint(team_id: str, body: TeamSave, sess: H.UserSession = Depends(session)):
    """Enregistre l'equipe comme Team Blueprint (artefact prive, a valider avant la Marketplace)."""
    from backend import team_design as TD
    from backend.runtime.artifacts import ArtifactStore
    team = _team_row(sess, team_id)
    art = _call("Mod\u00e8le", lambda: ArtifactStore(H.app_providers().data, H.settings().full_name).share(
        kind="blueprint", title=f"Mod\u00e8le \u2014 {team.get('name')}", owner=sess.email,
        payload=TD.to_blueprint(team, _design_agents(sess), body.brouillon.get("roles")), workspace_key="",
        visibility="prive", nature="reel", source_ref=f"team:{team_id}"), 400)
    return ok({"ref": art.get("ref")})


# =================================================== Gouvernance : politiques et Providers ========================
@router.get("/governance/policies")
def policies(sess: H.UserSession = Depends(session)):
    from backend import write_classes as WC
    classes = [{"classe": k, "libelle": WC.LABELS[k], **WC.RULES[k]} for k in WC.CLASSES]
    outils = sorted(({"outil": t, "classe": c} for t, c in WC.EXPLICIT.items()), key=lambda x: (x["classe"], x["outil"]))
    journal, mode, err = [], "", ""
    if sess.may_validate():
        try:
            mode = sess.policy_gate().mode
            journal = H.app_providers().data.query(
                "SELECT decided_at, principal, action, resource, allowed, enforced, mode, policy_id, reason FROM "
                f"{H.settings().full_name('policy_decisions')} ORDER BY decided_at DESC LIMIT 200").get("rows") or []
        except Exception as e:  # noqa: BLE001
            err = f"Journal des politiques illisible : {e}"
    else:
        err = "Journal r\u00e9serv\u00e9 aux valideurs et administrateurs."
    return ok({"classes": classes, "outils": outils, "mode": mode, "journal": journal, "erreur": err})


@router.get("/governance/providers")
def providers(sess: H.UserSession = Depends(session)):
    from backend.services import provider_center as pc
    out: dict[str, Any] = {"catalogue": _call("Catalogue", pc.catalogue_rows), "metriques": _call("M\u00e9triques", pc.metrics_rows),
                           "historique": _call("Historique", pc.supervision_history), "admin": _provider_admin(sess)}
    from backend.providers import connections as cx
    out["technologies"] = {k: {"libelle": t.label, "auth": list(t.auth), "ressources": list(t.resources), "doc": t.doc}
                           for k, t in cx.TECHNOLOGIES.items()}
    try:
        conns = _conn_store().list()          # toutes les connexions, comme la page Streamlit (cstore.list())
        out["connexions"] = [{"connection_id": c.connection_id, **r} for c, r in zip(conns, pc.connection_rows(conns))]
        out["erreur_connexions"] = ""
    except Exception as e:  # noqa: BLE001
        out["connexions"], out["erreur_connexions"] = [], str(e)
    try:
        from types import SimpleNamespace
        out["supervision"], out["erreur_supervision"] = pc.supervision_rows(
            sess.providers(), H.provider_settings(), SimpleNamespace(workspace=sess.w, sql=sess.sql)), ""
    except Exception as e:  # noqa: BLE001
        out["supervision"], out["erreur_supervision"] = [], str(e)
    return ok(out)


def _provider_admin(sess: H.UserSession) -> bool:
    """Meme regle que views/providers.py : administrateurs des outils (settings.tool_admins)."""
    return sess.email.lower() in {x.lower() for x in (getattr(H.settings(), "tool_admins", None) or ())}


def _conn_store():
    from backend.providers.connections import ConnectionStore
    return ConnectionStore(H.app_providers().data, H.settings().full_name("provider_connections"))


CONN_FIELDS = ("name", "workspace_id", "endpoint", "port", "protocol", "api_version", "auth_method", "secret_ref",
               "tenant_id", "client_id", "resources", "params", "timeout_s", "retries")


class ConnBody(BaseModel):
    technologie: str = ""
    champs: dict = Field(default_factory=dict)


@router.post("/governance/providers")
def provider_configure(body: ConnBody, connection_id: str = "", sess: H.UserSession = Depends(session)):
    """Etape 1 : configurer. References env:NOM ou secret:scope/cle uniquement (controle du ConnectionStore)."""
    from backend.providers import connections as cx
    from backend.services import provider_center as pc
    admin = _provider_admin(sess)
    if not admin:
        raise HTTPException(403, "R\u00e9serv\u00e9 aux administrateurs des outils.")
    store = _conn_store()
    base = _call("Connexion", lambda: store.get(connection_id)) if connection_id else None
    if connection_id and base is None:
        raise HTTPException(404, "Connexion introuvable.")
    tech = base.technology if base else body.technologie
    if tech not in cx.TECHNOLOGIES:
        raise HTTPException(400, f"Technologie inconnue : {tech}")
    base = base or cx.new_connection(tech, "", connection_id="")
    # Champs non saisis : valeurs actuelles de la connexion (le formulaire Streamlit est pre-rempli de la meme facon)
    fields = {k: (pc.to_json(getattr(base, k)) if k in ("resources", "params") else getattr(base, k))
              for k in CONN_FIELDS if hasattr(base, k)}
    fields.update({k: v for k, v in body.champs.items() if k in CONN_FIELDS and v not in ("", None)})
    c = _call("Configuration", lambda: store.configure(pc.connection_from_form(base, tech, **fields),
                                                        actor=sess.email, is_admin=admin), 400)
    H._CONNECTIONS.clear()
    return ok({"connexion": c.connection_id, "statut": c.status})


@router.post("/governance/providers/{connection_id}/{op}")
def provider_op(connection_id: str, op: str, sess: H.UserSession = Depends(session)):
    """Etapes 2 a 4 (tester, valider, activer) et desactivation ; regles du ConnectionStore, administrateurs."""
    from backend.providers import connections as cx
    admin = _provider_admin(sess)
    if not admin:
        raise HTTPException(403, "R\u00e9serv\u00e9 aux administrateurs des outils.")
    store = _conn_store()
    c = _call("Connexion", lambda: store.get(connection_id))
    if c is None:
        raise HTTPException(404, "Connexion introuvable.")
    if op == "test":
        result = _call("Test", lambda: cx.test_connection(c), 400)
        _call("Test", lambda: store.record_test(c, result, actor=sess.email, is_admin=admin), 400)
        return ok({"connexion": connection_id, "test": result})
    fns = {"validate": store.validate, "activate": store.activate, "deactivate": store.deactivate}
    if op not in fns:
        raise HTTPException(404, f"Op\u00e9ration inconnue : {op}")
    c = _call("Connexion", lambda: fns[op](c, actor=sess.email, is_admin=admin), 400)
    H._CONNECTIONS.clear()
    return ok({"connexion": connection_id, "operation": op, "statut": getattr(c, "status", "")})

# Les routes de couverture V1.1 (completion_routes) sont incluses par main.py sous le prefixe /api.
