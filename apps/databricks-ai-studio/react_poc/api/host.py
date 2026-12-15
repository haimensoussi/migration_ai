"""Hebergement FastAPI de DISCOVERY : le meme cablage que ui/state, sans Streamlit.

ui/state lit l'identite dans st.context.headers et garde les caches dans st.session_state ; ici, l'identite vient des
en-tetes de la requete (memes en-tetes X-Forwarded-* de Databricks Apps) et l'etat de chaque utilisateur vit dans un
UserSession en memoire du processus. Aucune regle metier n'est ecrite ici : uniquement l'assemblage des services
existants (backend.*, tools.*), avec les memes constructeurs, les memes identites (utilisateur / compte de service).
"""
from __future__ import annotations

import functools
import hashlib
import os
import threading
import time
import uuid
from types import SimpleNamespace
from typing import Any, Mapping

from backend.agent_repository import AgentRepository
from backend.config import Settings, load_settings
from backend.providers import factory as provider_factory
from backend.security import UserAuthMissing, UserIdentity, app_client, resolve_user, user_display_name
from backend.sql_client import SqlClient
from backend.tool_registry import ToolContext, ToolRegistry

TTL_S = 60


# --- Niveau processus (equivalent des st.cache_resource de ui/state) ------------------------------------------------
@functools.lru_cache(maxsize=1)
def settings() -> Settings:
    return load_settings()


@functools.lru_cache(maxsize=1)
def _app_w():
    return app_client()


@functools.lru_cache(maxsize=1)
def _app_sql() -> SqlClient:
    s = settings()
    return SqlClient(_app_w(), s.warehouse_id, s.sql_timeout_s)


@functools.lru_cache(maxsize=1)
def app_providers() -> provider_factory.ProviderBundle:
    return provider_factory.build(settings(), SimpleNamespace(workspace=_app_w(), sql=_app_sql()), "app",
                                  with_llm=False)


@functools.lru_cache(maxsize=1)
def repository() -> AgentRepository:
    return AgentRepository(app_providers().data, settings())


@functools.lru_cache(maxsize=1)
def factory_service():
    from backend.factory.service import build_service
    return build_service(app_providers().data, settings().full_name)


@functools.lru_cache(maxsize=1)
def org_registry():
    from backend.eia import store as es
    from backend.factory.org_store import PersistentOrgRegistry
    return PersistentOrgRegistry(es.EiaRepository(es.SqlEiaStore(app_providers().data, settings().table)))


@functools.lru_cache(maxsize=1)
def kpi_registry():
    """Registre des KPI des Workspaces (wf_kpi_registry, compte de service) : meme construction que ui/state."""
    from backend.factory.kpi_registry import KpiRegistry
    return KpiRegistry(app_providers().data, settings().full_name)


@functools.lru_cache(maxsize=1)
def transformation_service():
    from backend.transformation import SqlTransformationStore, TransformationService
    return TransformationService(SqlTransformationStore(repository().sql, settings().table))


@functools.lru_cache(maxsize=1)
def contract_repository():
    from backend.agent_contracts import ContractRepository
    return ContractRepository(repository().sql, settings())


@functools.lru_cache(maxsize=1)
def publication_service():
    from backend.publication import PublicationService
    return PublicationService(repository().sql, settings())


class _Ttl:
    """Cache a duree de vie (equivalent de st.cache_data(ttl=...))."""

    def __init__(self, ttl: float = TTL_S):
        self.ttl, self.value, self.at, self.lock = ttl, None, 0.0, threading.Lock()

    def get(self, compute, force: bool = False):
        with self.lock:
            if force or self.value is None or time.monotonic() - self.at > self.ttl:
                self.value, self.at = compute(), time.monotonic()
            return self.value

    def clear(self) -> None:
        with self.lock:
            self.value = None


_TOOLS = _Ttl()
_CONNECTIONS = _Ttl()


def cached_tools():
    return _TOOLS.get(lambda: repository().list_tools())


def active_connections() -> list:
    from backend.providers.connections import ConnectionStore

    def load():
        try:
            return ConnectionStore(app_providers().data, settings().full_name("provider_connections")).list()
        except Exception:  # noqa: BLE001 - le referentiel ne doit jamais empecher l'application de demarrer
            return []
    return _CONNECTIONS.get(load)


def provider_settings():
    from backend.providers.connections import SettingsOverlay, active_providers, settings_overlay
    conns = active_connections()
    provider_factory.set_operational(active_providers(conns))
    return SettingsOverlay(settings(), settings_overlay(conns))


def registry() -> ToolRegistry:
    from backend.agent_repository import UNIVERSAL_TOOLS
    from tools.catalog import BUILTIN_TOOLS
    specs = list(cached_tools())
    known = {s.tool_id for s in specs}
    return ToolRegistry(specs + [t for t in BUILTIN_TOOLS if t.tool_id in UNIVERSAL_TOOLS and t.tool_id not in known])


def knowledge_admin(email: str) -> bool:
    raw = os.environ.get("AI_STUDIO_KC_ADMINS") or os.environ.get("AI_STUDIO_TEAM_ADMINS", "")
    return email.lower() in {x.strip().lower() for x in raw.split(",") if x.strip()}


def evaluation_log():
    """Journal des evaluations du Knowledge Center (meme construction que ui/state)."""
    from backend.knowledge.evaluation import EvaluationLog
    return EvaluationLog(app_providers().data, settings().full_name)


def agent_extensions():
    """Collections rattachees aux agents (meme construction que ui/state)."""
    from backend.agent_extensions import AgentExtensions
    return AgentExtensions(app_providers().data, settings().full_name)


def team_repository():
    from backend.team_repository import TeamRepository
    r = TeamRepository(repository(), publication_service())
    r.require_test = os.environ.get("AI_STUDIO_TEAM_TEST_REQUIRED", "true").lower() != "false"
    return r


# --- Niveau utilisateur (equivalent de st.session_state) ------------------------------------------------------------
def _header(headers: Mapping[str, str], name: str) -> str:
    return next((v for k, v in headers.items() if k.lower() == name.lower()), "")


class UserSession:
    """Etat d'un utilisateur : clients a son identite, caches, Workspace actif et conversation HAKIM partagee."""

    def __init__(self, key: str, w, sql, ident: UserIdentity):
        self.key, self.w, self.sql, self.ident = key, w, sql, ident
        self.email = ident.email
        self.lock = threading.RLock()          # un seul tour HAKIM a la fois par utilisateur
        self.values: dict[str, Any] = {}
        self._providers = None
        self.hakim: dict | None = None
        self.workspace_id = ""                 # Workspace Factory affiche (cle WH.KEY de l'application Streamlit)
        self.workspace_key = ""                # Workspace d'acces actif (cle workspace_id de ui/state)

    # Fournisseurs de l'utilisateur (meme jeton, meme identite, memes permissions Unity Catalog)
    def providers(self) -> provider_factory.ProviderBundle:
        if self._providers is None:
            self._providers = provider_factory.build(provider_settings(), SimpleNamespace(workspace=self.w, sql=self.sql),
                                                     self.email)
        return self._providers

    def llm(self):
        return self.providers().llm

    def display_name(self) -> str:
        return user_display_name(self.w) or self.email

    # Caches de session (meme logique que ui/state.agents / teams / workspace_accesses)
    def cached(self, name: str, compute, ttl: float | None = None, force: bool = False):
        hit = self.values.get(name)
        if not force and hit is not None and (ttl is None or time.monotonic() - hit[0] < ttl):
            return hit[1]
        value = compute()
        self.values[name] = (time.monotonic(), value)
        return value

    def refresh_data(self) -> None:
        _TOOLS.clear()
        for k in ("agents", "teams", "contracts"):
            self.values.pop(k, None)

    def agents(self, force: bool = False) -> list[dict]:
        return self.cached("agents", lambda: repository().list_agents(), force=force)

    def teams(self, force: bool = False) -> list[dict]:
        def load():
            try:
                return team_repository().list_teams()
            except Exception:  # noqa: BLE001 - tables absentes : pas d'equipes
                return []
        return self.cached("teams", load, force=force)

    def contracts(self, force: bool = False) -> dict:
        return self.cached("contracts", lambda: contract_repository().latest_all(), force=force)

    def is_admin(self) -> bool:
        try:
            return bool(team_repository().is_admin(self.email))
        except Exception:  # noqa: BLE001
            return False

    # Workspaces d'acces (V1 L2) et contexte HAKIM du Workspace actif (FB27)
    def workspace_service(self):
        from backend.workspaces import WorkspaceService
        return WorkspaceService(app_providers().data, settings().full_name)

    def workspace_accesses(self, force: bool = False) -> list:
        def load():
            try:
                return self.workspace_service().accesses(self.email)
            except Exception:  # noqa: BLE001 - la navigation ne bloque jamais l'application
                return []
        return self.cached("ws_access", load, ttl=TTL_S, force=force)

    def active_workspace(self):
        acc = self.workspace_accesses()
        return next((a for a in acc if a.workspace.key == self.workspace_key), None) or \
            next((a for a in acc if not a.read_only), None) or (acc[0] if acc else None)

    def workspace_keys(self) -> list[str]:
        return [k for k in (getattr(getattr(a, "workspace", None), "key", None) for a in self.workspace_accesses()) if k]

    def workspace_context(self) -> dict:
        a = self.active_workspace()
        if a is None:
            return {}

        def load():
            try:
                return self.workspace_service().context(self.email, a.workspace.key, self.teams())
            except Exception:  # noqa: BLE001
                return {}
        # Temps de réponse : relu à chaque message d'agent (4 requêtes SQL) ; même durée de vie que les accès.
        return self.cached(f"ws_context:{a.workspace.key}", load, ttl=TTL_S)

    # Gouvernance (V1 L4)
    def decision_center(self):
        from backend.decisions import DecisionCenter
        return DecisionCenter(app_providers().data, settings().full_name)

    def policy_gate(self):
        from backend.policy_engine import MODES, PolicyGate, SqlPolicyStore
        mode = os.environ.get("AI_STUDIO_POLICY_MODE", "audit").strip().lower()
        mode = mode if mode in MODES else "audit"
        gate = self.values.get("policy_gate")
        if gate is None or gate[1].mode != mode:
            gate = (0.0, PolicyGate(SqlPolicyStore(app_providers().data, settings().full_name), mode=mode))
            self.values["policy_gate"] = gate
        return gate[1]

    def governance(self, origin: str = ""):
        from backend.governance import Governance
        try:
            center = self.decision_center()
        except Exception:  # noqa: BLE001 - sans Centre, les actions M3 sont bloquees (fermeture sure)
            center = None
        try:
            gate = self.policy_gate()
        except Exception:  # noqa: BLE001
            gate = None
        a = self.active_workspace() if "ws_access" in self.values else None
        return Governance(principal=self.email, gate=gate, center=center,
                          workspace_key=a.workspace.key if a else "", origin=origin)

    # Knowledge Center (V1 L7) et Learning Center (V1 L10)
    def knowledge_center(self):
        from backend.knowledge.center import KnowledgeCenter
        from backend.providers.databricks_factory import _roots
        host = SimpleNamespace(workspace=self.w, sql=self.sql)
        try:
            storage = provider_factory.build_one("storage", "databricks", provider_settings(), host, self.email)
        except Exception:  # noqa: BLE001 - depot indisponible : recherche toujours possible
            storage = None
        index = os.environ.get("AI_STUDIO_KC_INDEX", "").strip()
        vector = None
        if index:
            from backend.providers.databricks_vector import DatabricksVectorStore
            vector = DatabricksVectorStore(self.w.vector_search_indexes,
                                           columns=["chunk_id", "content", "doc_id", "collection_id", "file_name", "location"])
        return KnowledgeCenter(app_providers().data, settings().full_name, storage=storage,
                               parser_data=self.providers().data, vector_store=vector, index=index,
                               root=_roots(provider_settings())[0])

    def knowledge_access(self):
        from backend.agent_extensions import AgentExtensions
        from backend.knowledge.access import KnowledgeAccess
        ext = AgentExtensions(app_providers().data, settings().full_name)
        return KnowledgeAccess(self.knowledge_center(), self.email, self.workspace_keys(), knowledge_admin(self.email),
                               lambda agent_id: ext.get(agent_id).get("collections", []))

    def learning_center(self):
        from backend.learning import LearningCenter
        return LearningCenter(app_providers().data, settings().full_name)

    # Valideur et Action Center (memes regles que ui/state.may_validate / ui/state.action_center)
    def may_validate(self) -> bool:
        if self.is_admin():
            return True
        return any({"platform_admin", "domain_admin", "domain_validator"} & set(getattr(a, "roles", ()) or ())
                   for a in self.workspace_accesses())

    def action_center(self):
        from backend import action_center as AC
        from backend.eia import autopilot_service as aps
        allow = aps.job_allowlist()
        try:
            jobs = self.providers().jobs
        except Exception:  # noqa: BLE001
            jobs = None

        def _submit_flux(flux_id: str, args: dict, user: str) -> dict:
            from tools.flow_tools import submit
            spec = next((t for t in cached_tools() if t.tool_id == flux_id), None)
            if spec is None or spec.category != "Flux" or spec.status != "publie":
                raise ValueError(f"Flux non publi\u00e9 : {flux_id}")
            return submit(app_providers().data, spec, args, user, "action-center", "")

        return AC.ActionCenter(app_providers().data, settings().full_name, self.decision_center(),
                               {"tache": AC.internal_executor, "notification": AC.internal_executor,
                                "flux": AC.flux_executor(_submit_flux), "job": AC.job_executor(jobs, allow)},
                               n4_policy=aps.policy_from_env())        # MIG03 : None (variable absente) = N4 fermé

    # Contexte d'outils et runtimes (memes constructeurs que ui/state)
    def tool_context(self, **overrides) -> ToolContext:
        p = self.providers()
        kw = dict(max_rows=settings().max_rows, user_email=self.email, data=p.data, llm=p.llm, jobs=p.jobs)
        kw.update(overrides)
        kw.setdefault("governance", self.governance("DISCOVERY React"))
        kw.setdefault("knowledge", self.knowledge_access)       # construit au premier appel seulement
        return ToolContext(**kw)

    def build_runtime(self, on_tool_event=None, conversation_id: str = ""):
        from backend.agent_runtime import AgentRuntime
        ctx = self.tool_context(conversation_id=conversation_id, app_data=app_providers().data)
        return AgentRuntime(self.llm(), registry(), ctx, on_tool_event=on_tool_event)

    def build_runtime_for(self, cfg, on_tool_event=None, conversation_id: str = "", on_sub_event=None):
        from backend.orchestrator import Orchestrator, is_supervisor, sub_agent_ids
        if not is_supervisor(cfg):
            return self.build_runtime(on_tool_event, conversation_id), cfg, []
        repo = repository()
        try:                       # 1er message : configurations des membres en une requête (au lieu d'une par membre)
            repo.prefetch_configs(sub_agent_ids(cfg.tool_ids))
        except Exception:  # noqa: BLE001 - repli : chargement unitaire inchangé
            pass

        def ctx_factory():
            return self.tool_context(max_rows=settings().max_rows, conversation_id=conversation_id,
                                     app_data=app_providers().data)

        def load(aid):
            a = repo.get_agent(aid)
            c = repo.get_config(aid) if a else None
            if not a or not c or a.get("status") == "archive":
                return None
            if a.get("status") != "publie" and a.get("owner") != self.email:
                return None
            from dataclasses import replace
            from react_poc.api.shell_model import with_presentation
            return a, replace(c, instructions=with_presentation(c.instructions))

        from backend.runtime.task_context import TaskContext
        ws = (self.workspace_context().get("workspace") or {}).get("chemin", "")
        orch = Orchestrator(self.llm(), registry(), ctx_factory, load, on_sub_event=on_sub_event,
                            task_context=TaskContext(workspace=ws))
        return orch.prepare(cfg, on_tool_event)

    def build_designer(self):
        from backend.agent_designer import AgentDesigner
        return AgentDesigner(self.llm(), registry(), self.tool_context(), settings().default_model)

    def build_tool_designer(self):
        from backend.tool_designer import ToolDesigner
        return ToolDesigner(self.llm(), registry(), self.tool_context(), settings().default_model, self.email)

    def sql_result_cache(self):
        from backend.cockpit import ResultCache
        store = self.values.setdefault("cockpit_store", (0.0, {}))[1]
        return ResultCache(self.providers().data, self.email, ttl=300, store=store)


_SESSIONS: dict[str, UserSession] = {}
_SESSIONS_LOCK = threading.Lock()


def session_for(headers: Mapping[str, str]) -> UserSession:
    """Session de l'utilisateur de la requete (cle : jeton transmis par Databricks Apps, ou poste de developpement).

    Le panneau HAKIM et la page HAKIM AI utilisent la meme session : historique et contexte communs."""
    token = _header(headers, "X-Forwarded-Access-Token")
    email = _header(headers, "X-Forwarded-Email") or _header(headers, "X-Forwarded-Preferred-Username")
    key = hashlib.sha256(f"{email}|{token}".encode()).hexdigest()[:24]
    with _SESSIONS_LOCK:
        s = _SESSIONS.get(key)
        if s is None:
            w, ident = resolve_user(dict(headers), _app_w().config.host)
            s = UserSession(key, w, SqlClient(w, settings().warehouse_id, settings().sql_timeout_s), ident)
            # Meme utilisateur, nouveau jeton (renouvellement) : l'etat de session est conserve.
            prev = next((x for x in _SESSIONS.values() if x.email == s.email and s.email not in ("", "inconnu")), None)
            if prev is not None:
                s.values, s.hakim, s.workspace_id, s.workspace_key = prev.values, prev.hakim, prev.workspace_id, prev.workspace_key
                s.lock = prev.lock
                _SESSIONS.pop(prev.key, None)
            _SESSIONS[key] = s
        return s


def new_conversation_id() -> str:
    return uuid.uuid4().hex


__all__ = ["settings", "app_providers", "repository", "factory_service", "org_registry", "registry", "cached_tools",
           "team_repository", "transformation_service", "UserSession", "session_for", "UserAuthMissing"]
