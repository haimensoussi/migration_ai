"""Accès aux services depuis Streamlit : cache des clients, identité de l'utilisateur."""
from __future__ import annotations

import hashlib
from types import SimpleNamespace

import streamlit as st

from backend.agent_repository import AgentRepository
from backend.agent_runtime import AgentRuntime, ToolEvent
from backend.config import Settings, load_settings
from backend.providers import factory as provider_factory
from backend.security import UserAuthMissing, UserIdentity, app_client, resolve_user, user_display_name
from backend.sql_client import SqlClient
from backend.tool_registry import ToolContext, ToolRegistry


@st.cache_resource
def settings() -> Settings:
    return load_settings()


@st.cache_resource
def _app_w():
    return app_client()


@st.cache_resource
def _app_sql() -> SqlClient:
    """Client SQL du compte de service (couche 4) : utilisé uniquement par app_providers()."""
    s = settings()
    return SqlClient(_app_w(), s.warehouse_id, s.sql_timeout_s)


@st.cache_resource
def repository() -> AgentRepository:
    """R5 : persistance de la plateforme sur le DataProvider du compte de service (app_providers().data).

    repository().sql est ce DataProvider : agents, équipes, contrats, publication, transformation, flux, Mesh et
    journal d'audit passent par le contrat, sous l'identité du compte de service comme avant R5."""
    return AgentRepository(app_providers().data, settings())


def _headers() -> dict:
    try:
        return dict(st.context.headers)
    except Exception:  # noqa: BLE001
        return {}


def user_session():
    """(WorkspaceClient, SqlClient, UserIdentity) de l'utilisateur ; mis en cache par jeton dans la session."""
    headers = _headers()
    token = next((v for k, v in headers.items() if k.lower() == "x-forwarded-access-token"), "")
    key = hashlib.sha256(token.encode()).hexdigest()[:16]
    cached = st.session_state.get("_user_session")
    if cached and cached[0] == key:
        return cached[1]
    w, ident = resolve_user(headers, _app_w().config.host)
    s = settings()
    value = (w, SqlClient(w, s.warehouse_id, s.sql_timeout_s), ident)
    st.session_state["_user_session"] = (key, value)
    return value


@st.cache_data(ttl=60, show_spinner=False)
def active_connections() -> list:
    """Connexions du référentiel (identité de l'App), relues au plus toutes les 60 s ; table absente : aucune."""
    from backend.providers.connections import ConnectionStore
    try:
        return ConnectionStore(app_providers().data, settings().full_name("provider_connections")).list()
    except Exception:  # noqa: BLE001 - le référentiel ne doit jamais empêcher l'App de démarrer
        return []


def provider_settings():
    """Settings complétés par les connexions activées (Configurer -> Tester -> Valider -> Activer), sans code."""
    from backend.providers.connections import SettingsOverlay, active_providers, settings_overlay
    conns = active_connections()
    provider_factory.set_operational(active_providers(conns))
    return SettingsOverlay(settings(), settings_overlay(conns))


def user_providers() -> provider_factory.ProviderBundle:
    """Fournisseurs de l'utilisateur (R3), assemblés par la Provider Factory sur les MÊMES clients que user_session :
    même jeton, même identité, mêmes permissions Unity Catalog. Reconstruits si le jeton (donc le SqlClient) change."""
    w, sql, ident = user_session()
    cached = st.session_state.get("_user_providers")
    if cached and cached[0] is sql:
        return cached[1]
    bundle = provider_factory.build(provider_settings(), SimpleNamespace(workspace=w, sql=sql), ident.email)
    st.session_state["_user_providers"] = (sql, bundle)
    return bundle


@st.cache_resource
def app_providers() -> provider_factory.ProviderBundle:
    """Compte de service de l'App (tables de configuration) : données seules, sur _app_sql()."""
    return provider_factory.build(settings(), SimpleNamespace(workspace=_app_w(), sql=_app_sql()), "app",
                                  with_llm=False)


@st.cache_resource
def factory_service():
    """V1.1 I3 : Workspace Factory (tables wf_* sous le compte de service de l'App ; Python First, sans LLM).

    Créée au premier appel d'un outil factory_* de HakimAI, puis partagée par le processus."""
    from backend.factory.service import build_service
    return build_service(app_providers().data, settings().full_name)


@st.cache_resource
def org_registry():
    """V1.1 I5c : organisations liées, sauvegardées dans eia_architectures (compte de service, comme les tables wf_*)."""
    from backend.eia import store as es
    from backend.factory.org_store import PersistentOrgRegistry
    return PersistentOrgRegistry(es.EiaRepository(es.SqlEiaStore(app_providers().data, settings().table)))


@st.cache_resource
def kpi_registry():
    """V1.1 I5c (S64) : registre des KPI des Workspaces (wf_kpi_registry, compte de service)."""
    from backend.factory.kpi_registry import KpiRegistry
    return KpiRegistry(app_providers().data, settings().full_name)


def tool_context(**overrides) -> ToolContext:
    """Point unique de construction du ToolContext utilisateur : clients historiques + fournisseurs (même identité)."""
    w, sql, ident = user_session()
    p = user_providers()
    kw = dict(max_rows=settings().max_rows, user_email=ident.email, data=p.data, llm=p.llm, jobs=p.jobs)
    kw.update(overrides)
    if "governance" not in kw:
        kw["governance"] = governance(ident.email)        # V1 L4 : politique, classes d'écriture, Centre de décisions
    if "knowledge" not in kw:
        kw["knowledge"] = lambda: knowledge_access(ident.email)   # V1 L7b : construit au premier appel seulement
    return ToolContext(**kw)


def current_user() -> UserIdentity:
    try:
        return user_session()[2]
    except UserAuthMissing:
        h = _headers()
        email = next((v for k, v in h.items() if k.lower() == "x-forwarded-email"), "inconnu")
        return UserIdentity(email=email, mode="jeton absent")


@st.cache_data(ttl=60, show_spinner=False)
def cached_tools():
    return repository().list_tools()


def registry() -> ToolRegistry:
    """Outils de la table, complétés par les outils universels intégrés pas encore enregistrés (ex. render_smartart)."""
    from backend.agent_repository import UNIVERSAL_TOOLS
    from tools.catalog import BUILTIN_TOOLS
    specs = list(cached_tools())
    known = {s.tool_id for s in specs}
    return ToolRegistry(specs + [t for t in BUILTIN_TOOLS if t.tool_id in UNIVERSAL_TOOLS and t.tool_id not in known])


@st.cache_data(ttl=300, show_spinner=False)
def _chat_endpoints(_llm, key: str):
    return _llm.list_models()          # R7 : contrat LLMProvider (identité de l'utilisateur)


def chat_endpoints() -> list[str]:
    ident = user_session()[2]
    return [e["name"] for e in _chat_endpoints(user_llm(), ident.email)]


def display_name() -> str:
    """R8 (N3) : nom affiché de l'utilisateur, lu par la couche d'hébergement (backend.security) avec son jeton."""
    w, _, ident = user_session()
    return user_display_name(w) or ident.email


def user_llm():
    """R7 : LLMProvider de l'utilisateur (Provider Factory, même jeton que user_session ; droits CAN_QUERY)."""
    return user_providers().llm


def build_runtime(on_tool_event=None, conversation_id: str = "") -> AgentRuntime:
    w, sql, ident = user_session()
    ctx = tool_context(conversation_id=conversation_id, app_data=app_providers().data)
    return AgentRuntime(user_llm(), registry(), ctx, on_tool_event=on_tool_event)


def build_runtime_for(cfg, on_tool_event=None, conversation_id: str = "", on_sub_event=None):
    """(runtime, configuration d'exécution, avertissements) ; orchestre les agents délégués si l'agent est superviseur."""
    from backend.orchestrator import Orchestrator, is_supervisor
    if not is_supervisor(cfg):
        return build_runtime(on_tool_event, conversation_id), cfg, []
    w, sql, ident = user_session()
    s = settings()
    repo = repository()

    def ctx_factory():
        return tool_context(max_rows=s.max_rows, conversation_id=conversation_id,
                            app_data=app_providers().data)

    def load(aid):
        a = repo.get_agent(aid)
        c = repo.get_config(aid) if a else None
        if not a or not c or a.get("status") == "archive":
            return None
        if a.get("status") != "publie" and a.get("owner") != ident.email:
            return None
        from dataclasses import replace
        from ui.discovery_icons import with_presentation
        return a, replace(c, instructions=with_presentation(c.instructions))

    from backend.runtime.task_context import TaskContext
    ws = (workspace_context().get("workspace") or {}).get("chemin", "")
    orch = Orchestrator(user_llm(), registry(), ctx_factory, load, on_sub_event=on_sub_event,
                        task_context=TaskContext(workspace=ws))      # OPT-14
    return orch.prepare(cfg, on_tool_event)


def team_repository():
    import os as _os
    from backend.team_repository import TeamRepository
    r = TeamRepository(repository(), publication_service())
    r.require_test = _os.environ.get("AI_STUDIO_TEAM_TEST_REQUIRED", "true").lower() != "false"   # V1 L6 TB2
    return r


def teams(force: bool = False) -> list[dict]:
    if force or "_teams_cache" not in st.session_state:
        try:
            st.session_state["_teams_cache"] = team_repository().list_teams()
        except Exception:  # noqa: BLE001  (tables absentes : pas d'équipes)
            st.session_state["_teams_cache"] = []
    return st.session_state["_teams_cache"]


def mentionable_agents() -> list[dict]:
    """Équipes publiées (ou à soi) puis agents publiés ou dont l'utilisateur est propriétaire."""
    from backend import teams as T
    email = current_user().email
    visible = [a for a in agents() if a.get("status") == "publie" or a.get("owner") == email]
    ids = {a["agent_id"] for a in visible}
    entries = []
    for t in teams():
        if t.get("status") == "publie" or t.get("owner") == email:
            e = T.mention_entry(T.normalize(t) | {"owner": t.get("owner")}, visible)
            if e and e["agent_id"] in ids:
                entries.append(e)
    return entries + visible


def build_designer():
    """Copilote de conception, sous l'identité de l'utilisateur (exploration avec ses droits)."""
    from backend.agent_designer import AgentDesigner
    w, sql, ident = user_session()
    ctx = tool_context()
    return AgentDesigner(user_llm(), registry(), ctx, settings().default_model)


def build_tool_designer():
    """Copilote d'outils, sous l'identité de l'utilisateur (exploration et vérifications avec ses droits)."""
    from backend.tool_designer import ToolDesigner
    w, sql, ident = user_session()
    ctx = tool_context()
    return ToolDesigner(user_llm(), registry(), ctx, settings().default_model, ident.email)


def refresh_data():
    cached_tools.clear()
    st.session_state.pop("_agents_cache", None)
    st.session_state.pop("_teams_cache", None)
    st.session_state.pop("_contracts_cache", None)


def agents(force: bool = False) -> list[dict]:
    if force or "_agents_cache" not in st.session_state:
        st.session_state["_agents_cache"] = repository().list_agents()
    return st.session_state["_agents_cache"]


@st.cache_resource
def transformation_service():
    """HakimAI Transformation : tables transformation_* via le compte de l'App, règles dans le service."""
    from backend.transformation import SqlTransformationStore, TransformationService
    return TransformationService(SqlTransformationStore(repository().sql, settings().table))


@st.cache_resource
def contract_repository():
    """Agentic Mesh phase 1 : fiches contrat et indicateurs des agents (compte de l'App)."""
    from backend.agent_contracts import ContractRepository
    return ContractRepository(repository().sql, settings())


@st.cache_resource
def publication_service():
    """Agentic Mesh phase 2 : soumission et validation des publications par domaine."""
    from backend.publication import PublicationService
    return PublicationService(repository().sql, settings())


def contracts(force: bool = False) -> dict:
    if force or "_contracts_cache" not in st.session_state:
        st.session_state["_contracts_cache"] = contract_repository().latest_all()
    return st.session_state["_contracts_cache"]


def agent_kpis(days: int = 30) -> dict:
    """Indicateurs par agent ; recalcul de la fenêtre glissante au plus une fois par jour et par session."""
    import datetime as _dt
    key = f"_kpi_cache_{days}"
    if st.session_state.get("_kpi_day") != _dt.date.today():
        try:
            contract_repository().refresh_kpi(days + 5)
        except Exception:  # noqa: BLE001 - affichage sur les dernières valeurs calculées
            pass
        st.session_state["_kpi_day"] = _dt.date.today()
        st.session_state.pop(key, None)
    if key not in st.session_state:
        st.session_state[key] = contract_repository().kpi_by_agent(days)
    return st.session_state[key]


__all__ = ["settings", "repository", "user_session", "current_user", "registry", "chat_endpoints",
           "build_runtime", "refresh_data", "agents", "ToolEvent", "UserAuthMissing", "transformation_service",
           "user_providers", "app_providers", "tool_context"]


# -- V1 L2 : Workspaces et profils ------------------------------------------------------------------------------
def workspace_service():
    from backend.workspaces import WorkspaceService
    return WorkspaceService(app_providers().data, settings().full_name)


def workspace_accesses(force: bool = False) -> list:
    """Workspaces accessibles à l'utilisateur (cache de session 60 s) ; [] si le modèle est illisible."""
    import time as _t
    cache = st.session_state.get("_ws_access")
    if not force and cache and _t.monotonic() - cache[0] < 60:
        return cache[1]
    try:
        acc = workspace_service().accesses(current_user().email)
    except Exception:  # noqa: BLE001 - l'en-tête et la navigation ne bloquent jamais l'application
        acc = []
    st.session_state["_ws_access"] = (_t.monotonic(), acc)
    return acc


def active_workspace():
    """Access du Workspace actif (clé « type:id » en session) ; à défaut le premier accessible."""
    acc = workspace_accesses()
    key = st.session_state.get("workspace_id")
    return next((a for a in acc if a.workspace.key == key), None) or \
        next((a for a in acc if not a.read_only), None) or (acc[0] if acc else None)


def workspace_context() -> dict:
    """Contexte HAKIM du Workspace actif (FB27) ; vide si indisponible."""
    a = active_workspace()
    if a is None:
        return {}
    try:
        return workspace_service().context(current_user().email, a.workspace.key, teams())
    except Exception:  # noqa: BLE001
        return {}


def user_profile() -> str:
    """FB22 : « technique » ou « metier » ; un profil technique peut choisir la vue métier (session)."""
    import os as _os
    from backend.workspaces import WorkspaceService
    real = WorkspaceService.profile(workspace_accesses(), _os.environ.get("AI_STUDIO_DEFAULT_PROFILE", "technique"))
    return "metier" if real == "metier" or st.session_state.get("profile_view") == "metier" else "technique"


# -- V1 L4 : gouvernance et Centre de décisions ---------------------------------------------------------------
def decision_center():
    from backend.decisions import DecisionCenter
    return DecisionCenter(app_providers().data, settings().full_name)


def policy_gate():
    """PolicyGate de la session (mode AI_STUDIO_POLICY_MODE : off | audit (défaut) | enforce)."""
    import os as _os
    from backend.policy_engine import MODES, PolicyGate, SqlPolicyStore
    mode = _os.environ.get("AI_STUDIO_POLICY_MODE", "audit").strip().lower()
    mode = mode if mode in MODES else "audit"
    gate = st.session_state.get("_policy_gate")
    if gate is None or gate.mode != mode:
        gate = PolicyGate(SqlPolicyStore(app_providers().data, settings().full_name), mode=mode)
        st.session_state["_policy_gate"] = gate
    return gate


def governance(email: str):
    from backend.governance import Governance
    try:
        center = decision_center()
    except Exception:  # noqa: BLE001 - sans Centre, les actions M3 sont bloquées (fermeture sûre)
        center = None
    try:
        gate = policy_gate()
    except Exception:  # noqa: BLE001
        gate = None
    a = active_workspace() if "_ws_access" in st.session_state else None
    return Governance(principal=email, gate=gate, center=center,
                      workspace_key=a.workspace.key if a else "", origin=st.session_state.get("_page_title", ""))


def may_validate(email: str) -> bool:
    """Valideur : administrateur de la plateforme, ou rôle domain_admin / domain_validator / platform_admin."""
    try:
        if team_repository().is_admin(email):
            return True
    except Exception:  # noqa: BLE001
        pass
    return any({"platform_admin", "domain_admin", "domain_validator"} & set(a.roles) for a in workspace_accesses())


# -- V1 L7a : Knowledge Center -----------------------------------------------------------------------------------
KC_INDEX_COLUMNS = ["chunk_id", "content", "doc_id", "collection_id", "file_name", "location"]


def workspace_keys() -> list[str]:
    out = []
    for a in workspace_accesses():
        k = getattr(getattr(a, "workspace", None), "key", None)
        if k:
            out.append(k)
    return out


def knowledge_admin(email: str) -> bool:
    import os as _os
    raw = _os.environ.get("AI_STUDIO_KC_ADMINS") or _os.environ.get("AI_STUDIO_TEAM_ADMINS", "")
    return email.lower() in {x.strip().lower() for x in raw.split(",") if x.strip()}


def knowledge_center():
    """Tables kc_* : compte de service ; ai_parse_document, Volume et Vector Search : identité de l'utilisateur (KC6)."""
    import os as _os
    from backend.knowledge.center import KnowledgeCenter
    from backend.providers.databricks_factory import _roots
    w, sql, ident = user_session()
    host = SimpleNamespace(workspace=w, sql=sql)
    try:
        storage = provider_factory.build_one("storage", "databricks", provider_settings(), host, ident.email)
    except Exception:  # noqa: BLE001 - dépôt indisponible : recherche toujours possible
        storage = None
    index = _os.environ.get("AI_STUDIO_KC_INDEX", "").strip()
    vector = None
    if index:
        from backend.providers.databricks_vector import DatabricksVectorStore
        vector = DatabricksVectorStore(w.vector_search_indexes, columns=KC_INDEX_COLUMNS)
    return KnowledgeCenter(app_providers().data, settings().full_name, storage=storage,
                           parser_data=user_providers().data, vector_store=vector, index=index,
                           root=_roots(provider_settings())[0])


# -- V1 L8 : Agent Builder (rattachement), Marketplace, Sector Packs ---------------------------------------------
def agent_extensions():
    from backend.agent_extensions import AgentExtensions
    return AgentExtensions(app_providers().data, settings().full_name)


def reuse_log():
    from backend.marketplace import ReuseLog
    return ReuseLog(app_providers().data, settings().full_name)


def sector_packs() -> list:
    """Packs enregistrés via le contrat (FB46) ; pack factice actif sauf AI_STUDIO_DEMO_PACK=false."""
    import os as _os
    from backend import sector_packs as SP
    if _os.environ.get("AI_STUDIO_DEMO_PACK", "true").lower() != "false" and "demo_pack" not in SP.REGISTRY.packs:
        from backend.packs.demo_pack import PACK
        SP.register(PACK)
    return SP.packs()


def saved_blueprints(email: str) -> list[dict]:
    try:
        from backend.runtime.artifacts import ArtifactStore
        import json as _j
        rows = ArtifactStore(app_providers().data, settings().full_name).list(email, workspace_keys(), kind="blueprint")
        return [{**a, "payload": _j.loads(a.get("payload_json") or "{}")} for a in rows]
    except Exception:  # noqa: BLE001
        return []


# -- V1 L7b : accès documentaire des agents, évaluation ------------------------------------------------------------
def knowledge_access(email: str):
    from backend.knowledge.access import KnowledgeAccess
    ext = agent_extensions()
    return KnowledgeAccess(knowledge_center(), email, workspace_keys(), knowledge_admin(email),
                           lambda agent_id: ext.get(agent_id).get("collections", []))


def evaluation_log():
    from backend.knowledge.evaluation import EvaluationLog
    return EvaluationLog(app_providers().data, settings().full_name)


# -- V1 L9 : Action Center (FB17, FB62), Cockpit (FB10) ------------------------------------------------------------
def action_center(email: str):
    import os as _os
    from backend import action_center as AC
    allow = {int(x) for x in _os.environ.get("AI_STUDIO_JOB_ALLOWLIST", "").replace(";", ",").split(",")
             if x.strip().isdigit()}
    try:
        jobs = user_providers().jobs
    except Exception:  # noqa: BLE001
        jobs = None

    def _submit_flux(flux_id: str, args: dict, user: str) -> dict:
        from tools.flow_tools import submit
        spec = next((t for t in cached_tools() if t.tool_id == flux_id), None)
        if spec is None or spec.category != "Flux" or spec.status != "publie":
            raise ValueError(f"Flux non publié : {flux_id}")
        return submit(app_providers().data, spec, args, user, "action-center", "")

    return AC.ActionCenter(app_providers().data, settings().full_name, decision_center(),
                           {"tache": AC.internal_executor, "notification": AC.internal_executor,
                            "flux": AC.flux_executor(_submit_flux), "job": AC.job_executor(jobs, allow)})


def sql_result_cache(email: str, client):
    """OPT-05 : cache de session (5 min) des résultats SQL identiques du cockpit."""
    from backend.cockpit import ResultCache
    store = st.session_state.setdefault("_cockpit_cache", {})
    return ResultCache(client, email, ttl=300, store=store)


# -- V1 L10 : Learning Center (FB18) ------------------------------------------------------------------------------
def learning_center():
    from backend.learning import LearningCenter
    return LearningCenter(app_providers().data, settings().full_name)
