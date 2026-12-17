"""Persistance Unity Catalog (tables Delta) des agents, versions, outils et historiques.

Écritures réalisées par le service principal de l'App (MODIFY sur le schéma ai_studio uniquement).
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import threading
import time
import uuid
import weakref
from typing import TYPE_CHECKING, Any

from backend.agent_runtime import AgentConfig, ToolEvent
from backend.config import Settings
from backend.providers.dialect import dialect_of
from backend.tool_registry import ToolSpec

if TYPE_CHECKING:   # R4 : annotation seule, aucun import du SDK à l'exécution (persistance migrée en R5)
    from backend.sql_client import SqlClient


# Outils de restitution ajoutés à tout nouvel agent (Agent Builder, concepteur IA, HakimAI, équipes) :
# lecture seule, droits de l'utilisateur, chiffres calculés par l'application.
DEFAULT_TOOLS = ("render_chart", "render_kpi", "generate_report", "generate_document",   # 15/12 : livrables multi-formats
                 "render_dashboard")   # 16/12 : dashboard métier interactif (composition render_chart + render_kpi)
# Outils de présentation ajoutés à l'exécution de TOUS les agents, existants compris, sans nouvelle version :
# aucune lecture de données ni écriture (schémas dessinés par l'application).
UNIVERSAL_TOOLS = ("render_smartart", "show_missions")   # show_missions : bloc du Chat interactif (registre)


def with_default_tools(tool_ids: list | None) -> list:
    """Ajoute les outils par défaut absents, sans doublon ni changement de l'ordre existant."""
    ids = list(tool_ids or [])
    return ids + [t for t in DEFAULT_TOOLS if t not in ids]


def with_universal_tools(tool_ids: list | None) -> list:
    ids = list(tool_ids or [])
    return ids + [t for t in UNIVERSAL_TOOLS if t not in ids]


_INSTANCES: weakref.WeakSet = weakref.WeakSet()


def invalidate_all() -> None:
    """À appeler par tout autre écrivain de la table agents (ex. backend.publication : statut publié)."""
    for r in list(_INSTANCES):
        r.invalidate()


def _writes(fn):
    """Écriture sur agents / agent_versions : cache vidé avant et après (jamais de configuration périmée servie)."""
    import functools

    @functools.wraps(fn)
    def wrapper(self, *a, **kw):
        self.invalidate()
        try:
            return fn(self, *a, **kw)
        finally:
            self.invalidate()
    return wrapper


CREATED_EXECUTORS = ("tools.custom_tools:", "tools.flow_tools:call_flow")

# T103 : jetons du tour (format OpenAI renvoyé par Model Serving)
TOKEN_KEYS = ("prompt_tokens", "completion_tokens", "total_tokens")


def token_counts(usage: dict | None) -> dict:
    """{prompt, completion, total} entiers ou None ; total recalculé si le modèle ne le fournit pas."""
    u = usage or {}

    def num(k):
        v = u.get(k)
        return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None
    p, c, t = (num(k) for k in TOKEN_KEYS)
    if t is None and p is not None and c is not None:
        t = p + c
    return {"prompt_tokens": p, "completion_tokens": c, "total_tokens": t}


def _no_direct_publish(status: str | None) -> None:
    """Agentic Mesh phase 2 : un agent n'est publié que par backend.publication (validation traçée)."""
    if status in ("publie", "en_validation"):
        raise ValueError("La publication d'un agent passe par une demande de validation (Mes agents > Soumettre).")


def _is_created(executor: str) -> bool:
    """Outil créé dans DISCOVERY (outil générique ou flux Power Automate), par opposition aux outils intégrés."""
    return executor.startswith(CREATED_EXECUTORS[0]) or executor == CREATED_EXECUTORS[1]


def _loads(v: Any, default):
    try:
        return json.loads(v) if v else default
    except (TypeError, json.JSONDecodeError):
        return default


class AgentRepository:
    # Temps de réponse : un tour de chat d'un chef d'équipe relisait le registre complet puis la configuration de
    # chaque membre (2 requêtes SQL par agent). Cache court en mémoire, vidé à chaque écriture de ce dépôt (seul
    # écrivain des tables agents / agent_versions). Les contrôles d'accès restent faits par l'appelant à chaque appel.
    CACHE_TTL_S = 30.0

    def __init__(self, sql: SqlClient, settings: Settings):
        self.sql, self.s = sql, settings
        self._cache: dict = {}
        self._cache_lock = threading.Lock()
        _INSTANCES.add(self)

    def _cached(self, key, load):
        now = time.monotonic()
        with self._cache_lock:
            hit = self._cache.get(key)
        if hit is not None and now - hit[0] < self.CACHE_TTL_S:
            return copy.deepcopy(hit[1])
        value = load()
        with self._cache_lock:
            self._cache[key] = (now, value)
        return copy.deepcopy(value)

    def invalidate(self) -> None:
        """Vide le cache (toute écriture sur un agent ou une version)."""
        with self._cache_lock:
            self._cache.clear()

    # -- Agents ---------------------------------------------------------------
    def list_agents(self) -> list[dict]:
        return self._cached(("list",), self._list_agents)

    def _list_agents(self) -> list[dict]:
        r = self.sql.query(f"""
            SELECT a.agent_id, a.name, a.description, a.icon, a.category, a.status, a.current_version,
                   a.owner, a.updated_at, a.handle, a.persona, a.tagline, a.call_examples, a.aliases,
                   v.model_endpoint, v.tool_ids, v.knowledge_tables
            FROM {self.s.table('agents')} a
            LEFT JOIN {self.s.table('agent_versions')} v
              ON a.agent_id = v.agent_id AND a.current_version = v.version
            WHERE a.status <> 'archive'
            ORDER BY a.updated_at DESC""")
        for a in r["rows"]:
            a["current_version"] = int(a["current_version"])
            a["tool_ids"] = _loads(a["tool_ids"], [])
            a["knowledge_tables"] = _loads(a["knowledge_tables"], [])
            a["call_examples"] = _loads(a.get("call_examples"), [])
            a["aliases"] = _loads(a.get("aliases"), [])
        return r["rows"]

    @_writes
    def set_persona(self, agent_id: str, persona: dict) -> None:
        """Identité de l'agent (prénom = colonne name ; nom d'appel, rôle, accroche, exemples, anciens noms)."""
        from backend import personas
        p = personas.normalize(persona)
        errs = personas.validate(p, self.list_agents() + self._team_keys(), agent_id)
        if errs:
            raise ValueError(" ".join(errs))
        self.sql.execute(f"""
            UPDATE {self.s.table('agents')} SET handle = :handle, persona = :persona, tagline = :tagline,
                   call_examples = :call_examples, aliases = :aliases, updated_at = current_timestamp()
            WHERE agent_id = :agent_id""", {"agent_id": agent_id, **personas.to_row(p)})

    def get_agent(self, agent_id: str) -> dict | None:
        return next((a for a in self.list_agents() if a["agent_id"] == agent_id), None)

    def get_config(self, agent_id: str, version: int | None = None) -> AgentConfig | None:
        return self._cached(("config", agent_id, version), lambda: self._get_config(agent_id, version))

    def _get_config(self, agent_id: str, version: int | None = None) -> AgentConfig | None:
        r = self.sql.query(f"""
            SELECT a.name, v.* FROM {self.s.table('agents')} a
            JOIN {self.s.table('agent_versions')} v ON a.agent_id = v.agent_id
            WHERE a.agent_id = :agent_id AND v.version = coalesce(CAST(:version AS INT), a.current_version)""",
            {"agent_id": agent_id, "version": version})
        if not r["rows"]:
            return None
        return self._to_config(agent_id, r["rows"][0])

    def prefetch_configs(self, agent_ids) -> int:
        """Temps de réponse (1er message d'un chef d'équipe) : configurations courantes de plusieurs agents en UNE
        requête, placées dans le cache de get_config. Renvoie le nombre chargé ; aucun contrôle d'accès ici."""
        now = time.monotonic()
        with self._cache_lock:
            todo = sorted({str(a) for a in agent_ids or [] if a} - {k[1] for k, v in self._cache.items()
                          if k[0] == "config" and k[2] is None and now - v[0] < self.CACHE_TTL_S})
        if not todo:
            return 0
        params = {f"a{i}": a for i, a in enumerate(todo)}
        r = self.sql.query(f"""
            SELECT a.name, v.* FROM {self.s.table('agents')} a
            JOIN {self.s.table('agent_versions')} v ON a.agent_id = v.agent_id AND v.version = a.current_version
            WHERE a.agent_id IN ({", ".join(":" + k for k in params)})""", params)
        rows = {str(x["agent_id"]): x for x in r.get("rows") or []}
        with self._cache_lock:
            for a in todo:                      # agent absent : None mis en cache (pas de relecture inutile)
                self._cache[("config", a, None)] = (now, self._to_config(a, rows[a]) if a in rows else None)
        return len(rows)

    def _to_config(self, agent_id: str, v: dict) -> AgentConfig:
        return AgentConfig(agent_id=agent_id, version=int(v["version"]), name=v["name"],
                           model_endpoint=v["model_endpoint"], instructions=v["instructions"],
                           tool_ids=with_universal_tools(_loads(v["tool_ids"], [])),
                           knowledge_tables=_loads(v["knowledge_tables"], []),
                           temperature=float(v["temperature"]) if v["temperature"] is not None else None,
                           max_iterations=int(v["max_iterations"] or self.s.max_iterations))

    @_writes
    def _insert_version(self, agent_id: str, version: int, cfg: dict, user: str) -> None:
        self.sql.execute(f"""
            INSERT INTO {self.s.table('agent_versions')}
            (agent_id, version, model_endpoint, instructions, tool_ids, knowledge_tables, temperature,
             max_iterations, created_by, created_at)
            VALUES (:agent_id, :version, :model, :instructions, :tools, :tables, :temperature, :max_it, :user,
                    current_timestamp())""",
            {"agent_id": agent_id, "version": version, "model": cfg["model_endpoint"],
             "instructions": cfg["instructions"], "tools": json.dumps(cfg.get("tool_ids", [])),
             "tables": json.dumps(cfg.get("knowledge_tables", [])),
             "temperature": float(cfg.get("temperature", 0.1)),
             "max_it": int(cfg.get("max_iterations", self.s.max_iterations)), "user": user})

    @_writes
    def create_agent(self, meta: dict, cfg: dict, user: str, status: str = "brouillon") -> str:
        """La version est écrite avant l'en-tête : un échec intermédiaire ne laisse qu'une version orpheline."""
        _no_direct_publish(status)
        agent_id = uuid.uuid4().hex
        self._check_persona(meta, agent_id)
        cfg = {**cfg, "tool_ids": with_default_tools(cfg.get("tool_ids"))}
        self._insert_version(agent_id, 1, cfg, user)
        self.sql.execute(f"""
            INSERT INTO {self.s.table('agents')}
            (agent_id, name, description, icon, category, status, current_version, owner, created_at, updated_at)
            VALUES (:agent_id, :name, :description, :icon, :category, :status, 1, :owner,
                    current_timestamp(), current_timestamp())""",
            {"agent_id": agent_id, "name": meta["name"], "description": meta.get("description", ""),
             "icon": meta.get("icon", ""), "category": meta.get("category", "Général"),
             "status": status, "owner": user})
        if meta.get("handle"):
            self.set_persona(agent_id, meta)
        return agent_id

    def _team_keys(self) -> list[dict]:
        """Noms d'appel des équipes actives, réservés face aux agents (table absente : aucune équipe)."""
        try:
            rows = self.sql.query(f"SELECT team_id, name, handle FROM {self.s.table('teams')} "
                                  "WHERE status <> 'archive'")["rows"]
            return [{"agent_id": "team:" + r["team_id"], "name": f"Équipe {r['name']}", "handle": r["handle"]}
                    for r in rows if r.get("team_id") and r.get("handle")]
        except Exception:  # noqa: BLE001
            return []

    def _check_persona(self, meta: dict, agent_id: str) -> None:
        if meta.get("handle"):
            from backend import personas
            errs = personas.validate(personas.normalize(meta), self.list_agents() + self._team_keys(), agent_id)
            if errs:
                raise ValueError(" ".join(errs))

    @_writes
    def save_version(self, agent_id: str, meta: dict, cfg: dict, user: str, status: str | None = None) -> int:
        _no_direct_publish(status)
        r = self.sql.query(f"SELECT coalesce(max(version), 0) + 1 AS v FROM {self.s.table('agent_versions')} "
                           "WHERE agent_id = :agent_id", {"agent_id": agent_id})
        version = int(r["rows"][0]["v"])
        self._check_persona(meta, agent_id)
        self._insert_version(agent_id, version, cfg, user)
        self.sql.execute(f"""
            UPDATE {self.s.table('agents')} SET name = :name, description = :description, icon = :icon,
                   category = :category, status = coalesce(:status, status), current_version = :version,
                   updated_at = current_timestamp()
            WHERE agent_id = :agent_id""",
            {"agent_id": agent_id, "name": meta["name"], "description": meta.get("description", ""),
             "icon": meta.get("icon", ""), "category": meta.get("category", "Général"),
             "status": status, "version": version})
        if meta.get("handle"):
            self.set_persona(agent_id, meta)
        return version

    @_writes
    def set_status(self, agent_id: str, status: str) -> None:
        _no_direct_publish(status)
        if status not in ("brouillon", "archive"):
            raise ValueError(status)
        self.sql.execute(f"UPDATE {self.s.table('agents')} SET status = :status, updated_at = current_timestamp() "
                         "WHERE agent_id = :agent_id", {"agent_id": agent_id, "status": status})

    # -- Outils ---------------------------------------------------------------
    def list_tools(self) -> list[ToolSpec]:
        r = self.sql.query(f"SELECT * FROM {self.s.table('tools')} ORDER BY category, tool_id")
        return [ToolSpec.from_row(x) for x in r["rows"]]

    def upsert_tool(self, spec: ToolSpec) -> None:
        # R6 : DataProvider.upsert (une instruction, clé tool_id) au lieu d'un MERGE écrit en SQL Databricks
        row = {**spec.to_row(), "updated_at": dt.datetime.now(dt.timezone.utc)}
        self.sql.upsert(self.s.full_name("tools"), [row], keys=["tool_id"])

    # -- Outils créés -----------------------------------------------------------
    def tool_owner(self, tool_id: str) -> tuple[bool, str]:
        exists, owner, _ = self._tool_info(tool_id)
        return exists, owner

    def _tool_info(self, tool_id: str) -> tuple[bool, str, bool]:
        r = self.sql.query(f"SELECT executor, coalesce(owner, '') AS owner, read_only FROM {self.s.table('tools')} "
                           "WHERE tool_id = :t", {"t": tool_id})
        if not r["rows"]:
            return False, "", True
        row = r["rows"][0]
        ro = row["read_only"] if isinstance(row["read_only"], bool) else str(row["read_only"]).lower() == "true"
        if not _is_created(str(row["executor"])):
            return True, "__integre__", ro
        return True, row["owner"], ro

    def _check_publish(self, read_only: bool, user: str) -> None:
        """Un outil qui écrit ou envoie des données ne peut être publié que par un administrateur des outils."""
        if not read_only and user.lower() not in set(getattr(self.s, "tool_admins", ()) or ()):
            raise PermissionError("Cet outil écrit ou envoie des données : seul un administrateur des outils "
                                  "(AI_STUDIO_TOOL_ADMINS) peut le publier. Enregistrez-le en brouillon.")

    def save_custom_tool(self, spec: ToolSpec, user: str, test_result: dict, note: str = "") -> int:
        """Enregistre une nouvelle version d'un outil créé. Refuse d'écraser un outil intégré ou d'un autre utilisateur."""
        if not _is_created(spec.executor):
            raise ValueError("Seuls les outils créés (exécuteurs génériques) peuvent être enregistrés ici.")
        exists, owner = self.tool_owner(spec.tool_id)
        if exists and owner != user:
            raise PermissionError(f"L'identifiant « {spec.tool_id} » appartient à un autre outil.")
        if spec.status == "publie":
            self._check_publish(spec.read_only, user)
        r = self.sql.query(f"SELECT coalesce(max(version), 0) + 1 AS v FROM {self.s.table('tool_versions')} "
                           "WHERE tool_id = :t", {"t": spec.tool_id})
        v = int(r["rows"][0]["v"])
        from dataclasses import replace
        spec = replace(spec, version=str(v), owner=user)
        self.sql.execute(f"INSERT INTO {self.s.table('tool_versions')} "
                         "(tool_id, version, spec, test_result, note, created_by, created_at) "
                         "VALUES (:t, :v, :spec, :test, :note, :u, current_timestamp())",
                         {"t": spec.tool_id, "v": v, "spec": json.dumps(spec.to_row(), ensure_ascii=False),
                          "test": json.dumps(test_result, ensure_ascii=False, default=str)[:20000],
                          "note": note[:500], "u": user})
        self.upsert_tool(spec)
        return v

    def set_tool_status(self, tool_id: str, status: str, user: str) -> None:
        if status not in ("brouillon", "publie", "retire"):
            raise ValueError(f"Statut inconnu : {status}")
        exists, owner, read_only = self._tool_info(tool_id)
        if not exists or owner != user:
            raise PermissionError("Seul le propriétaire d'un outil créé peut changer son statut.")
        if status == "publie":
            self._check_publish(read_only, user)
        self.sql.execute(f"UPDATE {self.s.table('tools')} SET status = :s, updated_at = current_timestamp() "
                         "WHERE tool_id = :t AND owner = :u", {"s": status, "t": tool_id, "u": user})

    def tool_owners(self) -> dict:
        """{tool_id: propriétaire} ; « __integre__ » pour un outil intégré (contrôle d'unicité des identifiants)."""
        r = self.sql.query(f"SELECT tool_id, executor, coalesce(owner, '') AS owner FROM {self.s.table('tools')}")
        return {x["tool_id"]: (x["owner"] if _is_created(str(x["executor"])) else "__integre__") for x in r["rows"]}

    def list_flux_requests(self, user: str, flux_id: str | None = None, limit: int = 50) -> list[dict]:
        """Demandes de flux de l'utilisateur, les plus récentes d'abord."""
        where, params = "user_name = :u", {"u": user}
        if flux_id:
            where, params["f"] = where + " AND flux_id = :f", flux_id
        r = self.sql.query(
            f"SELECT demande_id, flux_id, flux_version, agent_id, statut, test, parametres, reponse, erreur, "
            f"created_at, pris_en_charge_at, termine_at FROM {self.s.table('flux_demandes')} WHERE {where} "
            f"ORDER BY created_at DESC LIMIT {max(1, min(int(limit), 500))}", params)
        return r["rows"]

    def tool_versions(self, tool_id: str) -> list[dict]:
        r = self.sql.query(f"SELECT version, spec, test_result, note, created_by, created_at "
                           f"FROM {self.s.table('tool_versions')} WHERE tool_id = :t ORDER BY version DESC",
                           {"t": tool_id})
        return r["rows"]

    # -- Historique -----------------------------------------------------------
    def next_message_index(self, conversation_id: str) -> int:
        r = self.sql.query(f"SELECT coalesce(max(message_index), -1) + 1 AS i FROM {self.s.table('conversations')} "
                           "WHERE conversation_id = :c", {"c": conversation_id})
        return int(r["rows"][0]["i"])

    def log_messages(self, conversation_id: str, cfg: AgentConfig, user: str, messages: list[dict],
                     start_index: int, latency_ms: int | None = None, usage: dict | None = None) -> int:
        """usage : jetons consommés par le tour (TurnResult.usage), portés comme la latence par la réponse finale."""
        rows, params = [], {"c": conversation_id, "a": cfg.agent_id, "v": cfg.version, "u": user}
        model = getattr(cfg, "model_endpoint", None)
        # La latence du tour n'est portée que par la réponse finale (dernier message assistant sans appel d'outil)
        final = max((i for i, m in enumerate(messages) if m["role"] == "assistant" and not m.get("tool_calls")),
                    default=None)
        tok = token_counts(usage)
        for i, m in enumerate(messages):
            content = m.get("content") or ""
            if m.get("tool_calls"):
                content = json.dumps({"content": content, "tool_calls": m["tool_calls"]}, ensure_ascii=False)
            fin = i == final
            params.update({f"i{i}": start_index + i, f"r{i}": m["role"], f"t{i}": content[:20000],
                           f"l{i}": latency_ms if fin else None, f"pt{i}": tok["prompt_tokens"] if fin else None,
                           f"ct{i}": tok["completion_tokens"] if fin else None,
                           f"tt{i}": tok["total_tokens"] if fin else None,
                           f"me{i}": model if m["role"] == "assistant" else None})
            rows.append(f"(:c, CAST(:i{i} AS INT), :a, CAST(:v AS INT), :u, :r{i}, :t{i}, CAST(:l{i} AS BIGINT), "
                        f"current_timestamp(), CAST(:pt{i} AS BIGINT), CAST(:ct{i} AS BIGINT), CAST(:tt{i} AS BIGINT), "
                        f"CAST(:me{i} AS STRING))")
        if rows:
            self.sql.execute(f"INSERT INTO {self.s.table('conversations')} (conversation_id, message_index, agent_id, "
                             "agent_version, user_name, role, content, latency_ms, created_at, prompt_tokens, "
                             "completion_tokens, total_tokens, model_endpoint) VALUES " + ", ".join(rows), params)
        return start_index + len(rows)

    def log_tool_call(self, conversation_id: str, agent_id: str, user: str, ev: ToolEvent) -> None:
        res = ({k: v for k, v in ev.result.items() if not str(k).startswith("_ui")}   # points de carte non journalisés
               if isinstance(ev.result, dict) else ev.result)
        preview = json.dumps(res, ensure_ascii=False, default=str)[:4000] if res is not None else None
        args = ev.arguments
        if ev.tool_id == "http_call" and isinstance(args, dict) and args.get("url"):
            from tools.http_tools import mask_url        # signature / jeton de l'URL jamais journalisés
            args = {**args, "url": mask_url(str(args["url"]))}
        self.sql.execute(f"""
            INSERT INTO {self.s.table('tool_calls')} (call_id, conversation_id, agent_id, tool_id, arguments, status,
              result_preview, error, duration_ms, user_name, created_at)
            VALUES (:id, :c, :a, :t, :args, :st, CAST(:p AS STRING), CAST(:e AS STRING), CAST(:d AS BIGINT), :u, current_timestamp())""",
            {"id": ev.call_id, "c": conversation_id, "a": agent_id, "t": ev.tool_id,
             "args": json.dumps(args, ensure_ascii=False, default=str), "st": ev.status,
             "p": preview, "e": ev.error, "d": int(ev.duration_ms), "u": user})

    def recent_agent_errors(self, agent_id: str, limit: int = 15) -> list[dict]:
        r = self.sql.query(f"""
            SELECT tool_id, status, error, created_at FROM {self.s.table('tool_calls')}
            WHERE agent_id = :a AND status <> 'succes' ORDER BY created_at DESC LIMIT {int(limit)}""", {"a": agent_id})
        return r["rows"]

    def log_generation(self, kind: str, user: str, prompt: str, scope: str | None, model_endpoint: str,
                       proposal: dict | None = None, draft: dict | None = None, warnings: list | None = None,
                       status: str = "propose", error: str | None = None, latency_ms: int | None = None) -> str:
        gid = uuid.uuid4().hex
        self.sql.execute(f"""
            INSERT INTO {self.s.table('generation_log')} (generation_id, kind, user_name, prompt, scope,
              model_endpoint, proposal, draft, warnings, status, error, latency_ms, created_at)
            VALUES (:id, :k, :u, :p, CAST(:sc AS STRING), :m, CAST(:pr AS STRING), CAST(:d AS STRING),
                    CAST(:w AS STRING), :st, CAST(:e AS STRING), CAST(:l AS BIGINT), current_timestamp())""",
            {"id": gid, "k": kind, "u": user, "p": prompt[:20000], "sc": scope, "m": model_endpoint,
             "pr": json.dumps(proposal, ensure_ascii=False)[:20000] if proposal is not None else None,
             "d": json.dumps(draft, ensure_ascii=False)[:20000] if draft is not None else None,
             "w": json.dumps(warnings or [], ensure_ascii=False), "st": status,
             "e": (error or "")[:4000] or None, "l": latency_ms})
        return gid

    # -- Indicateurs ----------------------------------------------------------
    def dashboard_stats(self) -> dict:
        r = self.sql.query(f"""
            SELECT
              (SELECT count(*) FROM {self.s.table('agents')} WHERE status <> 'archive') AS agents,
              (SELECT count(*) FROM {self.s.table('agents')} WHERE status = 'publie') AS publies,
              (SELECT count(*) FROM {self.s.table('agents')} WHERE status = 'brouillon') AS brouillons,
              (SELECT count(*) FROM {self.s.table('tools')} WHERE status = 'publie') AS outils,
              (SELECT count(DISTINCT conversation_id) FROM {self.s.table('conversations')}) AS conversations""")
        return {k: int(v or 0) for k, v in r["rows"][0].items()}

    def recent_tool_calls(self, limit: int = 20) -> list[dict]:
        r = self.sql.query(f"""
            SELECT c.created_at, coalesce(a.name, c.agent_id) AS agent, c.tool_id, c.status, c.duration_ms,
                   c.user_name, c.error
            FROM {self.s.table('tool_calls')} c LEFT JOIN {self.s.table('agents')} a ON a.agent_id = c.agent_id
            ORDER BY c.created_at DESC LIMIT {int(limit)}""")
        return r["rows"]

    def tool_call_stats(self) -> list[dict]:
        r = self.sql.query(f"""
            SELECT tool_id, count(*) AS appels, sum(CASE WHEN status = 'succes' THEN 1 ELSE 0 END) AS succes,
                   sum(CASE WHEN status = 'erreur' THEN 1 ELSE 0 END) AS erreurs,
                   sum(CASE WHEN status = 'refuse' THEN 1 ELSE 0 END) AS refus,
                   round(avg(duration_ms)) AS duree_moy_ms, max(created_at) AS dernier_appel
            FROM {self.s.table('tool_calls')} GROUP BY tool_id ORDER BY appels DESC""")
        return r["rows"]

    def turn_latency_stats(self) -> list[dict]:
        day = dialect_of(self.sql).date_of("c.created_at")
        r = self.sql.query(f"""
            SELECT {day} AS jour, coalesce(a.name, c.agent_id) AS agent, count(*) AS reponses,
                   round(avg(c.latency_ms)) AS latence_moy_ms, max(c.latency_ms) AS latence_max_ms
            FROM {self.s.table('conversations')} c LEFT JOIN {self.s.table('agents')} a ON a.agent_id = c.agent_id
            WHERE c.role = 'assistant' AND c.latency_ms IS NOT NULL
            GROUP BY {day}, coalesce(a.name, c.agent_id) ORDER BY jour DESC, reponses DESC LIMIT 100""")
        return r["rows"]
