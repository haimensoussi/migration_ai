"""Couverture V1.1 — fonctionnalités manquantes branchées sur le Core existant (aucun nouveau moteur).

Lot 5 Factory : F21 découverte avec les droits de l'utilisateur, F27 Workspaces de démonstration, F28 services.
Lot 8 Gouvernance : F04 initialisation des tables, F119 filtre erreurs et refus, F122 profils de Providers,
F123 consommation, F124 audit d'identité.
Toute écriture est réservée aux administrateurs des outils et déclenchée par un clic explicite.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from react_poc.api import host as H
from react_poc.api.migration_routes import _call, _provider_admin, ok, session

router = APIRouter()   # inclus dans le routeur /api de migration_routes


def _admin(sess: H.UserSession) -> None:
    if not _provider_admin(sess):
        raise HTTPException(403, "R\u00e9serv\u00e9 aux administrateurs des outils.")


# --- F04 : initialisation des tables (non destructive) -------------------------------------------------------------
def _existing_tables() -> set[str]:
    S = H.settings()
    rows = H.repository().sql.query(f"SHOW TABLES IN `{S.catalog}`.`{S.schema}`")["rows"]
    return {str(r.get("tableName") or r.get("table_name") or "") for r in rows}


@router.get("/governance/tables")
def tables_status(sess: H.UserSession = Depends(session)):
    from backend import schema_setup as SS
    S = H.settings()
    rows = SS.plan(_call("Catalogue", _existing_tables))
    return ok({"schema": f"{S.catalog}.{S.schema}", "tables": rows, "absentes": sum(r["\u00c9tat"] == "absente" for r in rows),
               "admin": _provider_admin(sess)})


class TablesInit(BaseModel):
    tables: list[str] = Field(default_factory=list)


@router.post("/governance/tables/init")
def tables_init(body: TablesInit, sess: H.UserSession = Depends(session)):
    """Crée uniquement les tables ABSENTES demandées (CREATE TABLE IF NOT EXISTS) ; rien n'est modifié ni supprimé."""
    from backend import schema_setup as SS
    _admin(sess)
    S, absent = H.settings(), None
    absent = {r["Table"] for r in SS.plan(_call("Catalogue", _existing_tables)) if r["\u00c9tat"] == "absente"}
    out = []
    for t in body.tables[:80]:
        if t not in absent:
            out.append({"Table": t, "R\u00e9sultat": "ignor\u00e9e (d\u00e9j\u00e0 pr\u00e9sente ou non d\u00e9clar\u00e9e)"})
            continue
        try:
            H.repository().sql.execute(SS.ddl_for(t, S.catalog, S.schema))
            out.append({"Table": t, "R\u00e9sultat": "cr\u00e9\u00e9e"})
        except Exception as e:  # noqa: BLE001
            out.append({"Table": t, "R\u00e9sultat": f"erreur : {e}"})
    return ok({"resultats": out, "acteur": sess.email})


# --- F119 : appels d'outils en erreur ou refusés --------------------------------------------------------------------
@router.get("/governance/calls")
def tool_calls(statut: str = "", limit: int = 200, sess: H.UserSession = Depends(session)):
    rows = _call("Journal des appels", lambda: H.repository().recent_tool_calls(max(1, min(limit, 500))))
    keep = {"erreur", "refuse"} if statut == "erreurs_refus" else ({statut} if statut else None)
    sel = [r for r in rows if keep is None or str(r.get("status")) in keep]
    return ok({"appels": sel, "total_lus": len(rows), "statuts": sorted({str(r.get("status")) for r in rows})})


# --- F122 : profils de Providers par Workspace -----------------------------------------------------------------------
def _profile_store():
    from backend.providers.profiles import ProfileStore
    return ProfileStore(H.app_providers().data, H.settings().full_name("provider_profiles"))


@router.get("/governance/profiles")
def profiles(sess: H.UserSession = Depends(session)):
    from backend.providers import factory as F
    from backend.services import provider_center as pc
    from react_poc.api.main import _service
    svc, _ = _service()
    store, rows = _profile_store(), []
    for w in svc.workspaces():
        p = _call("Profil", lambda w=w: store.get(w["workspace_id"]))
        rows.append({"workspace_id": w["workspace_id"], "Workspace": w.get("nom"),
                     "Providers": dict(p.providers) if p else {}, "Mod\u00e8les": dict(p.models) if p else {},
                     "Secrets": dict(p.secrets) if p else {}, "Modifi\u00e9 par": p.updated_by if p else "",
                     "Modifi\u00e9 le": p.updated_at if p else "", "Profil": "d\u00e9fini" if p else "configuration globale"})
    return ok({"profils": rows, "familles": {f: pc.activable(f) for f in F.FAMILIES}, "admin": _provider_admin(sess)})


class ProfileBody(BaseModel):
    providers: dict[str, str] = Field(default_factory=dict)
    models: dict[str, str] = Field(default_factory=dict)
    secrets: dict[str, str] = Field(default_factory=dict)


@router.post("/governance/profiles/{wid}")
def profile_save(wid: str, body: ProfileBody, sess: H.UserSession = Depends(session)):
    from backend.services import provider_center as pc
    _admin(sess)
    p = _call("Profil", lambda: pc.save_profile(_profile_store(), wid, body.providers, body.models, body.secrets,
                                                 actor=sess.email, is_admin=True), 400)
    return ok({"workspace_id": p.workspace_id, "providers": dict(p.providers), "models": dict(p.models),
               "updated_by": p.updated_by, "updated_at": p.updated_at})


# --- F123 : consommation (mesures du runtime depuis le démarrage de l'App) -----------------------------------------
@router.get("/governance/consumption")
def consumption(sess: H.UserSession = Depends(session)):
    from backend.runtime import metering as MT
    from backend.services import provider_center as pc
    L = MT.LEDGER
    return ok({"par_agent": L.summary("agent_id"), "par_workflow": L.workflow_summary(),
               "providers": pc.metrics_rows(), "tarifs": [{"Mod\u00e8le": k, "Entr\u00e9e (USD / 1M)": v[0], "Sortie (USD / 1M)": v[1]}
                                                     for k, v in MT.prices().items()],
               "portee": "Mesures en m\u00e9moire depuis le d\u00e9marrage de l'App (aucune estimation) ; un co\u00fbt sans tarif connu est compt\u00e9 \u00ab non \u00e9valu\u00e9 \u00bb."})


# --- F124 : audit d'identité des appels d'outils ---------------------------------------------------------------------
@router.get("/governance/identity")
def identity_audit(alertes: bool = False, sess: H.UserSession = Depends(session)):
    from backend.runtime.identity_audit import AUDIT
    rows = AUDIT.rows(only_alerts=alertes)[-500:]
    return ok({"lignes": list(reversed(rows)), "total": len(rows), "non_conformes": sum(not r["conforme"] for r in rows)})


# --- F28 : services de la Factory -------------------------------------------------------------------------------------
SERVICE_ROUTES = {"views/factory_home.py": "/transform/factory", "views/workspace_home.py": "/transform/factory",
                  "views/hakim.py": "/hakim", "views/transformation.py": "/transform/plans",
                  "views/team_builder.py": "/transform/eia-factory", "views/agent_builder.py": "/transform/maker/agents",
                  "views/agent_catalog.py": "/marketplace", "views/tool_catalog.py": "/transform/maker/tools",
                  "views/knowledge_center.py": "/resources/knowledge", "views/agent_mesh.py": "/transform/mesh",
                  "views/decisions.py": "/run/decisions", "views/factory_cockpit.py": "/run/business-cockpits",
                  "views/monitoring.py": "/governance/monitoring"}


@router.get("/factory/services")
def factory_services(sess: H.UserSession = Depends(session)):
    from backend.factory.portal_model import SERVICES
    return ok({"services": [{"Service": n, "Description": d, "route": SERVICE_ROUTES.get(p)} for n, p, d in SERVICES]})


# --- F21 : découverte des sources avec les droits de l'utilisateur ----------------------------------------------------
class DiscoverBody(BaseModel):
    sources: list[str] = Field(default_factory=list)


@router.post("/factory/discover")
def factory_discover(body: DiscoverBody, sess: H.UserSession = Depends(session)):
    """Statistiques agrégées calculées avec les droits de l'utilisateur ; aucune ligne copiée, aucune écriture."""
    from react_poc.api.main import _user_discovery
    src = [s.strip() for s in body.sources if s.strip()][:20]
    if not src:
        raise HTTPException(400, "Indiquer au moins une table catalogue.sch\u00e9ma.table.")
    d = _call("D\u00e9couverte", lambda: _user_discovery(sess)(src), 400)
    tables = [{"Table": t.get("table"), "Lignes": t.get("lignes", t.get("rows")), "Colonnes": len(t.get("colonnes") or t.get("columns") or []),
               "Erreur": t.get("erreur", "")} for t in d.get("tables") or []]
    return ok({"tables": tables, "liens_probables": d.get("liens_probables") or [], "constats": d.get("constats") or [],
               "utilisateur": sess.email})


# --- F27 : Workspaces de démonstration ---------------------------------------------------------------------------------
@router.get("/factory/demos")
def factory_demos(sess: H.UserSession = Depends(session)):
    from backend.factory import demos as DM
    from react_poc.api.main import _service
    svc, _ = _service()
    rows = []
    for d in DM.descriptors():
        m = svc.find(d["nom"])
        rows.append({"cle": d["cle"], "Workspace": d["nom"], "Domaine": d.get("domaine"), "Sources": len(d.get("sources") or []),
                     "Statut des sources": d.get("statut_sources", ""), "Existe": "oui" if m else "non",
                     "workspace_id": m.workspace_id if m else ""})
    return ok({"demos": rows, "admin": _provider_admin(sess)})


@router.post("/factory/demos/{key}")
def factory_demo_build(key: str, sess: H.UserSession = Depends(session)):
    """Crée (ou reprend) le Workspace, génère son organisation (AG10) et la lie : validation = clic de l'administrateur."""
    from backend.factory import demos as DM
    from react_poc.api.main import _service, _user_discovery
    _admin(sess)
    if key not in DM.DEMOS:
        raise HTTPException(404, "D\u00e9monstration inconnue.")
    svc, reg = _service()
    m, org = _call("D\u00e9monstration", lambda: DM.build(svc, reg, key, _user_discovery(sess), approved_by=sess.email,
                                                       owner=sess.email), 400)
    return ok({"workspace_id": m.workspace_id, "org_ref": getattr(m, "org_ref", ""),
               "agents": len((org or {}).get("agents") or []) if isinstance(org, dict) else None})


# =================================== Lot 6 : Agent Mesh et Équipes (lecture seule) ==================================
def _mesh(sess: H.UserSession):
    """Même construction que tools.hakim_mesh_tools.load_mesh (backend.mesh_org), hors contexte HAKIM."""
    from backend import mesh_org as MO
    from backend.agent_contracts import ContractRepository
    repo = H.repository()
    agents = sess.agents()
    contracts = ContractRepository(repo.sql, repo.s).latest_all()
    mesh = MO.build_mesh(agents, sess.teams(), contracts, MO.domain_names(repo.sql, H.settings().table("domains")))
    return mesh, agents, contracts


@router.get("/mesh/directory")
def mesh_directory(sess: H.UserSession = Depends(session)):
    """F75 — Annuaire domaine -> équipes publiées -> agents, et écarts (même calcul que l'outil HAKIM trouver_agents)."""
    mesh, _, _ = _call("Agent Mesh", lambda: _mesh(sess))
    return ok({k: mesh.get(k) for k in ("domaines", "sans_domaine", "hors_equipe", "equipes_hors_domaine", "incoherences")})


@router.get("/mesh/search")
def mesh_search(capacite: str = "", domaine: str = "", sess: H.UserSession = Depends(session)):
    """F77 — Recherche par capacité (backend.mesh_org.search, comme trouver_agents)."""
    from backend import mesh_org as MO
    mesh, agents, contracts = _call("Agent Mesh", lambda: _mesh(sess))
    names = [d["domaine"] for d in mesh["domaines"]]
    if domaine and MO.norm(domaine) not in {MO.norm(n) for n in names}:
        raise HTTPException(400, f"Domaine inconnu : {domaine}. Domaines : {', '.join(names)}.")
    return ok({**MO.search(mesh, agents, contracts, capacite[:200], domaine[:80]), "domaines": names})


@router.get("/teams/models")
def team_models(sess: H.UserSession = Depends(session)):
    """F106 — Modèles d'équipe : catalogue du Core et modèles enregistrés (artefacts « blueprint » visibles)."""
    from backend import team_design as TD
    from backend.runtime.artifacts import ArtifactStore
    saved, err = [], ""
    try:
        store = ArtifactStore(H.app_providers().data, H.settings().full_name)
        for r in store.list(sess.email, sess.workspace_keys(), kind="blueprint") or []:
            row = r[0] if isinstance(r, tuple) else r
            saved.append({k: row.get(k) for k in ("ref", "title", "owner", "created_at", "version") if k in row})
    except Exception as e:  # noqa: BLE001
        err = f"Mod\u00e8les enregistr\u00e9s indisponibles : {e}"
    core = [{"id": b["id"], "Mod\u00e8le": b.get("nom"), "Description": b.get("description"), "R\u00f4les": len(b.get("roles") or []),
             "roles": b.get("roles") or []} for b in TD.blueprints()]
    return ok({"catalogue": core, "enregistres": saved, "erreur": err})


@router.get("/teams/guardrails")
def team_guardrails(sess: H.UserSession = Depends(session)):
    """F107 — Garde-fous communs à toutes les équipes, lus dans le Core (aucune valeur saisie ici)."""
    from backend import orchestrator as OR
    from backend import team_design as TD
    from backend import teams as TM
    limits = [{"Garde-fou": "\u00c9changes d\u00e9l\u00e9gu\u00e9s par demande (d\u00e9faut)", "Valeur": TD.DEFAULT_LIMITS.get("max_echanges"), "Source": "team_design.DEFAULT_LIMITS"},
              {"Garde-fou": "Dur\u00e9e maximale d'une demande (s)", "Valeur": TD.DEFAULT_LIMITS.get("max_secondes"), "Source": "team_design.DEFAULT_LIMITS"},
              {"Garde-fou": "\u00c9changes agent -> agent au plus (orchestrateur)", "Valeur": OR.MAX_DELEGATIONS, "Source": "orchestrator.MAX_DELEGATIONS"},
              {"Garde-fou": "Dur\u00e9e au-del\u00e0 de laquelle aucun \u00e9change n'est lanc\u00e9 (s)", "Valeur": OR.MAX_SECONDS, "Source": "orchestrator.MAX_SECONDS"},
              {"Garde-fou": "It\u00e9rations d'un agent membre", "Valeur": OR.SUB_MAX_ITERATIONS, "Source": "orchestrator.SUB_MAX_ITERATIONS"},
              {"Garde-fou": "Membres par \u00e9quipe au plus", "Valeur": TM.MAX_MEMBERS, "Source": "teams.MAX_MEMBERS"},
              {"Garde-fou": "Longueur maximale de la mission", "Valeur": TM.MAX_MISSION, "Source": "teams.MAX_MISSION"}]
    rules = [ln[2:].replace("{max_delegations}", str(OR.MAX_DELEGATIONS)) for ln in OR.SUPERVISOR_GUIDE.splitlines() if ln.startswith("- ")]
    return ok({"limites": limits, "regles": rules, "statuts": list(TM.STATUSES)})


@router.get("/teams/system-agents")
def system_agents(sess: H.UserSession = Depends(session)):
    """F108 — Agents système de DISCOVERY (backend.system_agents.AGENTS)."""
    from backend import system_agents as SA
    return ok({"agents": [{"Appel": a.name, "Nom": a.title, "Catalogue": a.code, "Mission": a.mission, "\u00c9tapes": a.steps,
                           "Outils": len(a.tools), "outils": list(a.tools), "Consigne": a.focus} for a in SA.AGENTS.values()]})


@router.get("/teams/{team_id}/knowledge")
def team_knowledge(team_id: str, sess: H.UserSession = Depends(session)):
    """F132 — Connaissances d'une équipe : sources de connaissance déclarées par son chef et ses membres."""
    team = next((t for t in _call("\u00c9quipes", sess.teams) if t.get("team_id") == team_id), None)
    if team is None or (team.get("status") != "publie" and team.get("owner") != sess.email):
        raise HTTPException(404, "\u00c9quipe introuvable ou non accessible.")
    repo, names = H.repository(), {a.get("agent_id"): a.get("name") for a in sess.agents()}
    ids = ([team["lead_agent_id"]] if team.get("lead_agent_id") else []) + list(team.get("members") or [])
    rows, sources = [], {}
    for aid in ids:
        cfg = _call("Configuration", lambda aid=aid: repo.get_config(aid))
        tabs = list(getattr(cfg, "knowledge_tables", None) or []) if cfg else []
        rows.append({"Agent": names.get(aid, aid), "R\u00f4le": "chef" if aid == team.get("lead_agent_id") else "membre",
                     "Sources de connaissance": len(tabs), "tables": tabs})
        for t in tabs:
            sources.setdefault(t, []).append(names.get(aid, aid))
    return ok({"equipe": team.get("name"), "agents": rows,
               "sources": [{"Source": s, "Utilis\u00e9e par": ", ".join(v)} for s, v in sorted(sources.items())]})


# =================================== Lot 7 : Maker Studio et HAKIM =================================================
@router.get("/mentions")
def mentions(texte: str = "", sess: H.UserSession = Depends(session)):
    """F16 / F85 — Agents et équipes appelables avec @ (publiés ou à moi) et mentions reconnues dans un texte."""
    from backend import mentions as MN
    from backend import personas as PS
    from backend import system_agents as SA
    agents = [a for a in sess.agents() if a.get("status") != "archive" and (a.get("status") == "publie" or a.get("owner") == sess.email)]
    found = MN.parse_mentions(texte[:4000], agents) if texte else None
    return ok({"appelables": [{"appel": PS.mention(a), "nom": PS.display(a), "agent_id": a.get("agent_id"),
                               "accroche": a.get("tagline") or "", "statut": a.get("status") or ""}
                              for a in agents if PS.mention(a)],
               # agents système de HAKIM (@decouverte, @architecte, @builder, @gouvernance) : aiguillage de HAKIM
               "systeme": [{"appel": s.name, "nom": s.title, "accroche": s.mission} for s in SA.AGENTS.values()],
               "mentions": [getattr(x, "__dict__", x) for x in ([found] if found else [])]})


def _own_agent(sess: H.UserSession, agent_id: str, write: bool = False) -> dict:
    a = _call("Registre d'agents", lambda: H.repository().get_agent(agent_id))
    if not a or (a.get("status") != "publie" and a.get("owner") != sess.email):
        raise HTTPException(404, "Agent introuvable ou non accessible.")
    if write and a.get("owner") != sess.email:
        raise HTTPException(403, "Seul le propri\u00e9taire peut modifier cet agent.")
    return a


@router.get("/maker/agents/{agent_id}/persona")
def persona_get(agent_id: str, sess: H.UserSession = Depends(session)):
    """F81 — Identité de l'agent : prénom, nom d'appel @, accroche, exemples, anciens noms."""
    from backend import personas as PS
    a = _own_agent(sess, agent_id)
    return ok({"persona": PS.normalize(a), "badge": PS.AI_BADGE, "modifiable": a.get("owner") == sess.email,
               "limites": {"persona": PS.MAX_PERSONA, "accroche": PS.MAX_TAGLINE, "exemples": PS.MAX_EXAMPLES, "alias": PS.MAX_ALIASES}})


class PersonaBody(BaseModel):
    handle: str = ""
    persona: str = ""
    tagline: str = ""
    call_examples: list[str] = Field(default_factory=list)
    aliases: list[str] = Field(default_factory=list)


@router.post("/maker/agents/{agent_id}/persona")
def persona_save(agent_id: str, body: PersonaBody, sess: H.UserSession = Depends(session)):
    _own_agent(sess, agent_id, write=True)
    _call("Persona", lambda: H.repository().set_persona(agent_id, body.model_dump()), 400)
    sess.refresh_data()
    return ok({"agent_id": agent_id, "handle": body.handle})


@router.get("/maker/agents/{agent_id}/sheet")
def agent_sheet(agent_id: str, sess: H.UserSession = Depends(session)):
    """F83 — Fiche produit : identité, mission, outils et classes d'écriture, connaissances, version, statut."""
    from backend import agent_extensions as AX
    from backend import personas as PS
    a = _own_agent(sess, agent_id)
    cfg = _call("Configuration", lambda: H.repository().get_config(agent_id))
    tool_ids = list(getattr(cfg, "tool_ids", None) or []) if cfg else []
    specs = {t.tool_id: t for t in H.cached_tools()}
    classes = AX.classes(tool_ids, specs)
    return ok({"nom": PS.display(a), "badge": PS.AI_BADGE, "appel": PS.mention(a) if a.get("handle") else "",
               "accroche": a.get("tagline") or "", "description": a.get("description") or "", "categorie": a.get("category") or "",
               "statut": a.get("status"), "version": a.get("current_version"), "proprietaire": a.get("owner"),
               "exemples": PS.normalize(a)["call_examples"], "modele": getattr(cfg, "model_endpoint", "") if cfg else "",
               "outils": [{"Outil": specs[t].name if t in specs else t, "tool_id": t,
                           "Lecture seule": "oui" if (t in specs and specs[t].read_only) else "non",
                           "Confirmation": "oui" if (t in specs and specs[t].requires_confirmation) else "non"} for t in tool_ids],
               "classes": classes, "synthese_classes": AX.summary(classes),
               "connaissances": list(getattr(cfg, "knowledge_tables", None) or []) if cfg else []})


class RestoreBody(BaseModel):
    note: str = ""


@router.post("/maker/tools/{tool_id}/restore/{version}")
def tool_restore(tool_id: str, version: int, body: RestoreBody, sess: H.UserSession = Depends(session)):
    """F90 — Restaure une version d'un outil créé : nouvelle version EN BROUILLON (jamais publiée d'office)."""
    import json
    from dataclasses import replace
    from backend.tool_registry import ToolSpec
    repo = H.repository()
    exists, owner = _call("Outil", lambda: repo.tool_owner(tool_id))
    if not exists or owner != sess.email:
        raise HTTPException(403, "Seul le propri\u00e9taire d'un outil cr\u00e9\u00e9 peut le restaurer.")
    row = next((r for r in _call("Versions", lambda: repo.tool_versions(tool_id)) if int(r["version"]) == version), None)
    if row is None:
        raise HTTPException(404, f"Version {version} introuvable.")
    spec = replace(ToolSpec.from_row(json.loads(row["spec"])), status="brouillon")
    test = {"restauration_de": version, "test_initial": row.get("test_result")}
    v = _call("Restauration", lambda: repo.save_custom_tool(spec, sess.email, test, (body.note or f"Restauration de la version {version}")[:500]), 400)
    sess.refresh_data()
    return ok({"outil": tool_id, "version": v, "restauree_depuis": version, "statut": "brouillon"})


class FluxBody(BaseModel):
    brouillon: dict
    note: str = ""


@router.post("/maker/flux/check")
def flux_check(body: FluxBody, sess: H.UserSession = Depends(session)):
    from backend import flux as FX
    existing = {t.tool_id: (t.owner or "__integre__") for t in H.cached_tools()}
    d = FX.normalize(body.brouillon)
    return ok({"brouillon": d, "erreurs": FX.check(d, existing, sess.email), "schema": FX.input_schema(d)})


@router.post("/maker/flux")
def flux_save(body: FluxBody, sess: H.UserSession = Depends(session)):
    """F92 — Créer ou modifier un flux (brouillon versionné) ; la publication passe par le circuit existant."""
    from backend import flux as FX
    existing = {t.tool_id: (t.owner or "__integre__") for t in H.cached_tools()}
    d = FX.normalize(body.brouillon)
    errs = FX.check(d, existing, sess.email)
    if errs:
        raise HTTPException(400, " ".join(errs))
    spec = FX.build_spec(d, sess.email, status="brouillon")
    v = _call("Enregistrement", lambda: H.repository().save_custom_tool(spec, sess.email, {"verification": "conforme"}, body.note), 400)
    sess.refresh_data()
    return ok({"flux": spec.tool_id, "version": v, "statut": "brouillon"})


@router.get("/maker/flux/{flux_id}/config")
def flux_config(flux_id: str, sess: H.UserSession = Depends(session)):
    """F94 — Configuration Power Automate : requêtes SQL du connecteur et schéma JSON des paramètres."""
    from backend import flux as FX
    spec = next((t for t in H.cached_tools() if t.tool_id == flux_id), None)
    if spec is None or not FX.is_flux(spec) or (spec.status != "publie" and spec.owner != sess.email):
        raise HTTPException(404, "Flux introuvable ou non accessible.")
    return ok({"flux": flux_id, "brouillon": FX.draft_from_spec(spec), "table": H.settings().full_name(FX.TABLE),
               "requetes": FX.pa_queries(spec, H.settings().full_name(FX.TABLE)), "schema_parametres": FX.json_schema(spec),
               "versions": _call("Versions", lambda: H.repository().tool_versions(flux_id))})


# =================================== Lot 9 : HakimAI Voix =========================================================
@router.get("/hakim/voice")
def voice_status(sess: H.UserSession = Depends(session)):
    """F17 — État de HakimAI Voix (jamais la clé) et outils autorisés (lecture seule)."""
    from backend import hakim
    from backend import voice as V
    dispo, msg = V.status()
    s = V.settings()
    return ok({"disponible": dispo, "message": msg, "modele": s["model"], "voix": s["voice"], "max_secondes": s["max_seconds"],
               "max_appels": s["max_tool_calls"], "outils": [t.tool_id for t in V.voice_specs(hakim.TOOLS)],
               "avertissement": "La voix et les r\u00e9ponses transitent par OpenAI (hors Databricks) : accord s\u00e9curit\u00e9 requis."})


@router.post("/hakim/voice/session")
def voice_session(sess: H.UserSession = Depends(session)):
    """Clé éphémère pour la connexion WebRTC ; session fixée côté serveur (modèle, consignes, outils en lecture)."""
    from backend import hakim
    from backend import voice as V
    dispo, msg = V.status()
    if not dispo:
        raise HTTPException(503, msg)
    s = V.settings()
    try:
        key = V.mint_client_secret(V.api_key(), V.session_config(V.voice_specs(hakim.TOOLS), s["model"], s["voice"]))
    except V.VoiceError as e:
        raise HTTPException(502, str(e)) from None
    return ok({**key, "modele": s["model"], "url": V.CALLS_URL, "max_secondes": s["max_seconds"]})


class VoiceTool(BaseModel):
    name: str
    arguments: dict | str = Field(default_factory=dict)
    call_id: str = ""


@router.post("/hakim/voice/tool")
def voice_tool(body: VoiceTool, sess: H.UserSession = Depends(session)):
    """Exécute un outil demandé par le modèle vocal : liste blanche en lecture seule, droits de l'utilisateur, journalisé."""
    from backend import hakim
    from backend import voice as V
    from backend.tool_registry import ToolRegistry
    if not V.status()[0]:
        raise HTTPException(503, V.status()[1])
    ev, out = V.run_tool(ToolRegistry(V.voice_specs(hakim.TOOLS)), sess.tool_context(agent_id="hakimai"), body.name,
                         body.arguments, body.call_id)
    try:
        H.repository().log_tool_call("voice", "hakimai", sess.email, ev)
    except Exception:  # noqa: BLE001 - journal indisponible : l'appel reste renvoyé, sans masquer son résultat
        pass
    return ok({"statut": ev.status, "sortie": out})
