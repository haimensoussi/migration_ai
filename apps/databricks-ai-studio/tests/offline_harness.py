"""R10 — Harnais hors ligne : DISCOVERY exécuté dans un processus isolé, sans SDK Databricks, sans réseau, sans
credentials ; fournisseurs choisis UNIQUEMENT par configuration (AI_STUDIO_DATA_PROVIDER=memory,
AI_STUDIO_LLM_PROVIDER=mock). Jeux de données reproductibles, réponses LLM scriptées.

Usage : python tests/offline_harness.py  -> JSON sur la sortie standard (étapes, statuts, journal SQL complet).
Ce fichier joue le rôle de l'hébergement (comme ui/state) : il est le seul à connaître MemoryDatabase.
Aucune réponse SQL n'est programmée : chaque instruction est réellement exécutée par SQLite, et toute instruction
en échec est rapportée (statut « echec ») avec son appelant.
"""
from __future__ import annotations

import builtins
import inspect
import json
import os
import pathlib
import socket
import sys
import time
import traceback
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parents[1]
BLOCKED = ("databricks", "mlflow", "requests", "urllib3", "httpx", "openai")
USER, OTHER, ADMIN = "alice@sncf.fr", "bob@sncf.fr", "admin@sncf.fr"
GARES = "dataops_dev.ai_studio.data_gares_de_voyageurs"


# --- 1. Isolation (avant tout import applicatif) ---------------------------------------------------------------
def isolate() -> dict:
    for k in list(os.environ):
        if k.startswith(("DATABRICKS_", "DISCOVERY_IT")) or k in ("OPENAI_API_KEY", "AZURE_OPENAI_API_KEY"):
            del os.environ[k]
    os.environ.update({"AI_STUDIO_DATA_PROVIDER": "memory", "AI_STUDIO_LLM_PROVIDER": "mock",
                       "AI_STUDIO_CATALOG": "dataops_dev", "AI_STUDIO_SCHEMA": "ai_studio",
                       "HOME": "/nonexistent-offline"})
    attempts = {"imports": [], "network": []}
    real_import = builtins.__import__

    def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        if level == 0 and name.split(".")[0] in BLOCKED:
            attempts["imports"].append(name)
            raise ImportError(f"[R10 hors ligne] import interdit : {name}")
        return real_import(name, globals, locals, fromlist, level)

    def no_net(*a, **k):
        attempts["network"].append(repr(a[:1]))
        raise OSError("[R10 hors ligne] accès réseau interdit")

    builtins.__import__ = guarded_import
    socket.socket.connect = no_net
    socket.socket.connect_ex = no_net
    socket.create_connection = no_net
    socket.getaddrinfo = no_net
    for m in list(sys.modules):
        if m.split(".")[0] in BLOCKED:
            del sys.modules[m]
    return attempts


# --- 2. Jeux de données reproductibles ----------------------------------------------------------------------
REGIONS = [("75", "Île-de-France", 48.85, 2.35), ("67", "Grand Est", 48.58, 7.75), ("59", "Hauts-de-France", 50.63, 3.06),
           ("69", "Auvergne-Rhône-Alpes", 45.76, 4.84), ("33", "Nouvelle-Aquitaine", 44.84, -0.58)]
WEIGHTS = [8, 6, 5, 4, 3]          # 26 gares ; classement attendu : IDF 8, GE 6, HdF 5, AuRA 4, N-Aq 3


def gares() -> list[dict]:
    rows, n = [], 0
    for (dep, reg, lat, lon), w in zip(REGIONS, WEIGHTS):
        for i in range(w):
            n += 1
            rows.append({"code_uic": f"87{n:06d}", "nom_gare": f"Gare {reg} {i + 1}", "trigramme": f"G{n:02d}",
                         "code_commune": f"{dep}{i + 100:03d}", "region": reg, "segment_drg": "abc"[i % 3],
                         "latitude": round(lat + i * 0.01, 5), "longitude": round(lon + i * 0.01, 5)})
    return rows


def build_world():
    from backend.config import load_settings
    from backend.providers import factory
    from backend.providers.memory_data import MemoryDatabase   # hébergement de test uniquement
    S = load_settings()
    db = MemoryDatabase()
    ddl_failures = {}
    for f in sorted((ROOT / "database").glob("*.sql")):
        ddl_failures[f.name] = db.load_script(f.read_text(encoding="utf-8"))
    db.load_rows(GARES, gares(), "Gares de voyageurs (jeu R10 reproductible)")
    db.load_rows("dataops_dev.ai_studio.data_paie_confidentiel", [{"matricule": "X1", "salaire": 1.0}], "Non accordée")
    config = [n for n in db.tables() if not n.split(".")[2].startswith("data_")]
    db.grant("app", *[n.lower() for n in config])                     # compte de service : configuration
    db.grant(USER, "dataops_dev.ai_studio.data_gares_*")               # utilisateur : données métier autorisées
    db.grant(OTHER, "dataops_dev.ai_studio.data_gares_*")
    host = SimpleNamespace(memory=db, llm_script=[], llm_models=("mock-chat",))
    app = factory.build(S, SimpleNamespace(memory=db), "app", with_llm=False)
    return S, db, host, app, ddl_failures


# --- 3. Scénarios --------------------------------------------------------------------------------------------
class Run:
    def __init__(self, db):
        self.db, self.steps = db, []

    def step(self, scenario, name, fn):
        j0, t0 = len(self.db.journal), time.time()
        rec = {"scenario": scenario, "etape": name}
        try:
            rec.update(statut="ok", resultat=_short(fn()))
        except Exception as e:  # noqa: BLE001 - chaque échec est rapporté, jamais masqué
            rec.update(statut="erreur", erreur=f"{type(e).__name__}: {str(e)[:400]}",
                       trace=traceback.format_exc()[-1500:])
        rec["duree_ms"] = int((time.time() - t0) * 1000)
        jr = self.db.journal[j0:]
        rec["sql_total"] = len(jr)
        rec["sql_echecs"] = [j for j in jr if j["statut"] == "echec"]
        rec["sql_refus"] = [j for j in jr if j["statut"] == "refus"]
        rec["identites"] = sorted({j["identite"] for j in jr})
        if rec["statut"] == "ok" and rec["sql_echecs"]:
            rec["statut"] = "partiel"
        self.steps.append(rec)
        return rec


def _short(v):
    s = json.dumps(v, ensure_ascii=False, default=str)
    return s if len(s) <= 600 else s[:600] + "…"


def bundle(S, host, user, script):
    from backend.providers import factory
    return factory.build(S, SimpleNamespace(**{**vars(host), "llm_script": script}), user)


def ctx_for(S, b, app, user, allowed=None):
    from backend.tool_registry import ToolContext
    kw = dict(data=b.data, llm=b.llm, app_data=app.data, user_email=user, settings=S, allowed_tables=allowed)
    names = inspect.signature(ToolContext).parameters
    return ToolContext(**{k: v for k, v in kw.items() if k in names and v is not None})


def _cfg(repo, ids, key):
    """Configuration lue dans le dépôt si l'agent a pu être persisté ; sinon construite en mémoire (écart tracé)."""
    from backend.agent_runtime import AgentConfig
    if key in ids:
        return repo.get_config(ids[key]), "depot_agents"
    defs = {"hakim": ("HAKIM R10", "Tu es HAKIM.", ["execute_sql", "render_map"]),
            "carto": ("Carto Réseau", "Rôle : Carto Réseau.", ["render_map"]),
            "sup": ("Superviseur R10", "Rôle de superviseur.", ["agent:mem-carto"])}
    n, ins, tools = defs[key]
    return AgentConfig(f"mem-{key}", 1, n, "mock-chat", ins, tools, [GARES]), \
        "memoire (depot_agents indisponible hors ligne)"


def _expect_denied(fn):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        msg = f"{type(e).__name__}: {e}"
        if "PERMISSION" in msg.upper() or "accès" in msg or "autoris" in msg or "hors des connaissances" in msg:
            return {"refuse": True, "erreur": msg[:200]}
        raise
    raise AssertionError("Accès NON refusé")


def _policy_row(pid, effect, action):
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    return {"policy_id": pid, "name": "Test R10", "effect": effect, "actions": json.dumps([f"tool:{action}"]),
            "roles": json.dumps([]), "resources": json.dumps(["*"]), "conditions": json.dumps({}), "priority": 1,
            "status": "actif", "created_by": ADMIN, "created_at": now, "updated_at": now}


def scenarios(S, db, host, app):
    from backend.agent_repository import AgentRepository
    from backend.agent_runtime import AgentRuntime
    from backend.orchestrator import ASK_AGENT, Orchestrator
    from backend.providers.memory_llm import call_tool, say
    from backend.team_repository import TeamRepository
    from backend.tool_registry import ToolRegistry
    from tools.catalog import BUILTIN_TOOLS
    from tools.map_tools import render_map
    from tools.report_tools import generate_report
    from tools.sql_tools import execute_sql
    R = Run(db)
    repo = AgentRepository(app.data, S)
    TOP = f"SELECT region, COUNT(*) AS nb_gares FROM {GARES} GROUP BY region ORDER BY nb_gares DESC LIMIT 5"
    MAP = f"SELECT nom_gare, latitude, longitude FROM {GARES}"

    # 0. Identités
    R.step("identites", "current_user utilisateur vs service", lambda: {
        "utilisateur": bundle(S, host, USER, []).data.current_user(), "service": app.data.current_user(),
        "distincts": bundle(S, host, USER, []).data.current_user() != app.data.current_user()})

    # 1. Agents et équipes
    ids = {}

    def create_agents():
        for key, (name, ins, tools) in {"hakim": ("HAKIM R10", "Tu es HAKIM.", ["execute_sql", "render_map"]),
                                        "carto": ("Carto Réseau", "Rôle : Carto Réseau.", ["render_map"])}.items():
            ids[key] = repo.create_agent({"name": name, "description": name, "category": "Transverse"},
                                         {"model_endpoint": "mock-chat", "instructions": ins, "tool_ids": tools,
                                          "knowledge_tables": [GARES]}, ADMIN)
        ids["sup"] = repo.create_agent({"name": "Superviseur R10", "description": "Supervise", "category": "Transverse"},
                                       {"model_endpoint": "mock-chat", "instructions": "Rôle de superviseur.",
                                        "tool_ids": [f"agent:{ids['carto']}"], "knowledge_tables": []}, ADMIN)
        return ids
    R.step("agents_equipes", "créer 3 agents (brouillon)", create_agents)
    R.step("agents_equipes", "consulter agents + configuration", lambda: {
        "nb": len(repo.list_agents()), "cfg_hakim_tools": list(repo.get_config(ids["hakim"]).tool_ids)})
    teams = TeamRepository(repo)
    R.step("agents_equipes", "créer une équipe", lambda: teams.save(
        {"name": "Équipe R10", "mission": "Test hors ligne", "members": [ids.get("hakim"), ids.get("carto")],
         "lead_agent_id": ids.get("hakim"), "human_owner": ADMIN}, ADMIN))
    R.step("agents_equipes", "consulter les équipes", lambda: [t["name"] for t in teams.list_teams()])

    # 2. Outils SQL, carte, reporting
    reg = ToolRegistry(BUILTIN_TOOLS)
    ub = bundle(S, host, USER, [])
    uctx = ctx_for(S, ub, app, USER, allowed=[GARES])
    R.step("outils", "execute_sql top 5 régions", lambda: execute_sql(uctx, TOP)["lignes"])
    R.step("outils", "render_map gares", lambda: {k: v for k, v in render_map(uctx, MAP, "Gares").items()
                                                  if k not in ("points", "map", "figure", "html")})
    R.step("outils", "generate_report", lambda: str(generate_report(
        uctx, titre="Rapport R10", sections=[{"titre": "Top régions", "texte": "Classement", "requete": TOP,
                                               "type": "barres_horizontales", "x": "region", "y": "nb_gares"}]))[:300])

    # 3. Refus d'accès
    R.step("refus", "utilisateur -> table non accordée (provider)", lambda: _expect_denied(
        lambda: ub.data.query("SELECT * FROM `dataops_dev`.`ai_studio`.`data_paie_confidentiel`")))
    R.step("refus", "outil execute_sql -> table non accordée", lambda: _expect_denied(
        lambda: execute_sql(uctx, "SELECT * FROM dataops_dev.ai_studio.data_paie_confidentiel")))
    R.step("refus", "utilisateur -> table de configuration (agents)", lambda: _expect_denied(
        lambda: ub.data.query("SELECT * FROM `dataops_dev`.`ai_studio`.`agents`")))
    R.step("refus", "service -> données métier", lambda: _expect_denied(
        lambda: app.data.query(f"SELECT * FROM {GARES}")))

    # 4. HAKIM mono-agent (runtime réel + LLM scripté)
    def hakim_mono():
        script = [call_tool("execute_sql", query=TOP), call_tool("render_map", query=MAP, title="Gares"),
                  say("Top 5 : Île-de-France 8, Grand Est 6, Hauts-de-France 5, Auvergne-Rhône-Alpes 4, "
                      "Nouvelle-Aquitaine 3.")]
        b = bundle(S, host, USER, script)
        cfg, origine = _cfg(repo, ids, "hakim")
        events = []
        rt = AgentRuntime(b.llm, reg, ctx_for(S, b, app, USER, allowed=[GARES]), on_tool_event=events.append)
        tr = rt.run(cfg, [{"role": "user", "content": "Top 5 des régions par nombre de gares, puis carte."}])
        return {"config": origine, "reponse": tr.final_text, "outils": [e.tool_id for e in events],
                "statuts_outils": [getattr(e, "status", None) for e in events], "appels_llm": len(b.llm.calls)}
    R.step("hakim", "HAKIM mono-agent (SQL + carte)", hakim_mono)

    # 5. HAKIM multi-agents (superviseur -> Carto Réseau, orchestrateur réel)
    def hakim_multi():
        script = {"Rôle de superviseur": [call_tool(ASK_AGENT, agent="Carto Réseau", question="Carte des gares"),
                                          say("Synthèse : carte produite par Carto Réseau.")],
                  "Carto Réseau": [call_tool("render_map", query=MAP, title="Gares"), say("Carte de 26 gares.")]}
        b = bundle(S, host, USER, script)
        sup, origine = _cfg(repo, ids, "sup")
        carto, _ = _cfg(repo, ids, "carto")
        load = lambda aid: ({"agent_id": aid, "name": carto.name, "status": "publie"}, carto) \
            if aid == carto.agent_id else None
        sub_events = []
        orch = Orchestrator(b.llm, reg, lambda: ctx_for(S, b, app, USER, allowed=[GARES]), load,
                            on_sub_event=lambda a, e: sub_events.append((a, e.tool_id)))
        rt, run_cfg, warnings = orch.prepare(sup)
        tr = rt.run(run_cfg, [{"role": "user", "content": "Fais faire la carte des gares par Carto Réseau."}])
        return {"config": origine, "reponse": tr.final_text, "routes": [c["route"] for c in b.llm.calls],
                "sous_agent_outils": sub_events, "avertissements": warnings, "appels_llm": len(b.llm.calls)}
    R.step("hakim", "HAKIM multi-agents (délégation)", hakim_multi)

    # 6. Workflows (EIA : exécution, étapes, recommandation, mission)
    def workflow():
        from backend.eia.store import EiaRepository, SqlEiaStore
        er = EiaRepository(SqlEiaStore(app.data, S.table))
        run = er.start_run("team-r10", "manuel", "Analyse gares", ADMIN, {"etapes": ["sql", "carte"]})
        er.save_step(run, "s1", "HAKIM R10", "termine", output="ok")
        er.end_run(run, "termine", "fini")
        rc = er.save_recommendations("team-r10", run, [{"title": "Reco R10", "rationale": "Test", "priority": 1}])[0]
        er.set_recommendation_status(rc, "selectionnee", ADMIN)
        mid = er.create_mission_draft("team-r10", {"title": "Mission R10", "recommendation_id": rc,
                                                   "success_kpis": ["Délai de traitement"],
                                                   "objective": "Test hors ligne"}, [{"title": "Tâche 1"}], ADMIN)
        return {"run": run, "etapes": len(er.steps(run)), "mission": mid, "missions": len(er.missions("team-r10"))}
    R.step("workflows", "exécution EIA + mission", workflow)

    # 7. Transformation Center
    def transfo():
        from backend import transformation as T
        svc = T.TransformationService(T.SqlTransformationStore(app.data, S.table))
        d = T.discover(T.provider_lister(ub.data), ub.data, "dataops_dev", "ai_studio", tables=[GARES.split(".")[-1]])
        pid = svc.create({"name": "Plan R10"}, ADMIN)
        return {"tables": len(d.get("tables", [])), "plan": pid}
    R.step("transformation", "découverte + plan", transfo)

    # 8. Policy Engine
    def policy():
        from backend import policy_engine as pe
        app.data.upsert("dataops_dev.ai_studio.agent_policies", [_policy_row("POL-R10", "deny", "execute_sql")],
                        ["policy_id"])
        gate = pe.PolicyGate(pe.SqlPolicyStore(app.data, S.table), mode="enforce", ttl=0)
        deny = gate.check(pe.Request(principal=USER, action="tool:execute_sql", resource=GARES))
        allow = gate.check(pe.Request(principal=USER, action="tool:render_map", resource=GARES))
        return {"execute_sql": [deny.allowed, deny.reason], "render_map": [allow.allowed, allow.reason]}
    R.step("policy", "décision deny/allow + journal", policy)

    # 9. SaaS
    def saas():
        from backend.saas.models import Identity
        from backend.saas.store import SqlStore
        from backend.saas.tenant_service import TenantService
        st = SqlStore(app.data, S.table)
        svc = TenantService(st, [ADMIN], "dataops_dev", "app")
        t = svc.create_tenant(Identity(ADMIN, "jeton_utilisateur"), "Entreprise R10", "entreprise_r10", USER)
        return {"tenant": t.tenant_id, "roles": sorted(st.roles()), "membres": len(st.members(t.tenant_id))}
    R.step("saas", "création d'organisation", saas)
    return R.steps


def main():
    attempts = isolate()
    t0 = time.time()
    S, db, host, app, ddl = build_world()
    steps = scenarios(S, db, host, app)
    loaded = sorted(m for m in sys.modules if m.split(".")[0] in BLOCKED)
    out = {"isolation": {"imports_bloques": attempts["imports"], "reseau_bloque": attempts["network"],
                         "modules_interdits_charges": loaded,
                         "env_databricks": sorted(k for k in os.environ if k.startswith("DATABRICKS_")),
                         "providers": [S.data_provider, S.llm_provider], "duree_s": round(time.time() - t0, 2)},
           "ddl_echecs": ddl, "etapes": steps, "journal": db.journal}
    json.dump(out, sys.stdout, ensure_ascii=False, default=str)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()
