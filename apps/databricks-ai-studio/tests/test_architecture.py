"""R8 — Architecture & Dependency Checks : frontières Core / Providers / Adapters et indépendance technologique.

Garde-fous automatisés (analyse AST, pas de simple recherche de texte) :
* SDK Databricks importé uniquement par les adaptateurs de couche 4 ;
* Core (backend hors providers et adaptateurs, tools/) et pages (ui/, views/ hors ui/state.py) n'importent aucun
  adaptateur ;
* aucun accès direct aux services du WorkspaceClient (w.tables, w.jobs, api_client...) hors couche 4 et ui/state ;
* ctx.workspace, ctx.sql et ctx.app_sql absents (alias D4 retirés en R9) ; aucun repli implicite sur Databricks.
Chaque règle est aussi testée par mutation : un code fautif injecté doit être détecté.
Puis tests fonctionnels R8 (JobsProvider, CatalogOps, dialecte) et exécution du Core sans SDK ni réseau.
"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

SDK_ALLOWED = {"backend/model_client.py", "backend/security.py", "backend/sql_client.py"}
ADAPTERS = ("backend.model_client", "backend.sql_client", "backend.security", "backend.providers.databricks_")
# Importeurs autorisés des adaptateurs : couche 4 elle-même, racine de composition, repli D4 documenté
ADAPTER_IMPORTERS = {"ui/state.py", "backend/providers/databricks_factory.py",   # R9 : catalog.py n'importe plus
                     "backend/providers/databricks_data.py"}                       # la couche 4 (repli retiré)
SDK_SERVICES = {"api_client", "tables", "catalogs", "schemas", "jobs", "current_user", "serving_endpoints",
                "statement_execution", "connections", "functions", "grants", "workspace", "clusters", "pipelines",
                "warehouses", "secrets", "files", "dbfs", "apps"}
CLIENT_NAMES = {"w", "_w", "ws", "workspace_client"}
LEGACY_CTX = {"sql", "workspace", "app_sql"}     # R9 : alias D4 retirés, toute réintroduction est une violation


def _layer(rel: str) -> str:
    if rel in SDK_ALLOWED or rel.startswith("backend/providers/databricks_"):
        return "adapter"
    if rel.startswith("backend/saas/"):
        return "saas"                   # D5 : conservé, non importé par l'App (écart R8-3, contrôlé à part)
    if rel.startswith("backend/providers/"):
        return "providers"
    if rel == "ui/state.py":
        return "root"
    if rel.startswith(("ui/", "views/")) or rel == "app.py":
        return "pages"
    return "core"                       # backend/* restant et tools/*


def _type_checking_lines(tree) -> set[int]:
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.If) and "TYPE_CHECKING" in ast.unparse(n.test):
            for m in ast.walk(n):
                if hasattr(m, "lineno"):
                    out.add(m.lineno)
    return out


def violations(rel: str, source: str) -> list[str]:
    """Règles d'architecture pour un fichier ; renvoie la liste des violations (vide = conforme)."""
    tree, layer, out = ast.parse(source), _layer(rel), []
    skip = _type_checking_lines(tree)
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)) and n.lineno not in skip:
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
            for m in mods:
                if (m == "databricks" or m.startswith("databricks.")) and rel not in SDK_ALLOWED:
                    out.append(f"{rel}:{n.lineno} import du SDK Databricks ({m})")
                if any(m == a or m.startswith(a) for a in ADAPTERS) and layer != "adapter" \
                        and rel not in ADAPTER_IMPORTERS:
                    out.append(f"{rel}:{n.lineno} import d'un adaptateur de couche 4 ({m})")
        if isinstance(n, ast.Attribute) and layer in ("core", "pages", "providers"):
            base = n.value
            if isinstance(base, ast.Name) and base.id == "ctx" and n.attr in LEGACY_CTX:
                out.append(f"{rel}:{n.lineno} ctx.{n.attr} (alias historique retiré en R9)")
            if n.attr == "api_client":
                out.append(f"{rel}:{n.lineno} api_client")
            if isinstance(base, ast.Name) and base.id in CLIENT_NAMES and n.attr in SDK_SERVICES:
                out.append(f"{rel}:{n.lineno} service du WorkspaceClient ({base.id}.{n.attr})")
    return out


def _sources():
    for d in ("backend", "tools", "ui", "views"):
        for f in sorted((ROOT / d).rglob("*.py")):
            rel = f.relative_to(ROOT).as_posix()
            if "__pycache__" not in rel:
                yield rel, f.read_text(encoding="utf-8")
    if (ROOT / "app.py").exists():
        yield "app.py", (ROOT / "app.py").read_text(encoding="utf-8")


# --- Garde-fous sur le code réel ---------------------------------------------------------------------------------
def test_codebase_respects_layer_boundaries():
    bad = [v for rel, src in _sources() for v in violations(rel, src)]
    assert bad == [], "\n".join(bad)


def test_saas_package_is_not_imported_by_the_app():
    bad = []
    for rel, src in _sources():
        if rel.startswith("backend/saas/"):
            continue
        for n in ast.walk(ast.parse(src)):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                [n.module or ""] if isinstance(n, ast.ImportFrom) else []
            bad += [f"{rel}:{n.lineno}" for m in mods if m.startswith("backend.saas")]
    assert bad == []


def test_sdk_is_imported_by_exactly_the_documented_adapters():
    users = set()
    for rel, src in _sources():
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("databricks"):
                users.add(rel)
            if isinstance(n, ast.Import) and any(a.name.startswith("databricks") for a in n.names):
                users.add(rel)
    assert users == SDK_ALLOWED


def test_providers_contracts_import_no_adapter_at_module_level():
    for rel in ("backend/providers/__init__.py", "backend/providers/data.py", "backend/providers/llm.py",
                "backend/providers/catalog.py", "backend/providers/jobs.py", "backend/providers/dialect.py",
                "backend/providers/factory.py", "backend/providers/errors.py"):
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
        mods = [(n.module or "") if isinstance(n, ast.ImportFrom) else n.names[0].name for n in top]
        assert not [m for m in mods if m.startswith(("databricks",) + ADAPTERS)], rel


# --- Mutation : chaque règle détecte un code fautif injecté --------------------------------------------------------
@pytest.mark.parametrize("rel, code, expected", [
    ("backend/agent_runtime.py", "from databricks.sdk import WorkspaceClient\n", "SDK"),
    ("tools/uc_tools.py", "import databricks.sdk\n", "SDK"),
    ("views/hakim.py", "from backend.model_client import ModelClient\n", "adaptateur"),
    ("backend/orchestrator.py", "from backend.sql_client import SqlClient\n", "adaptateur"),
    ("tools/sql_tools.py", "from backend.providers.databricks_data import DatabricksDataProvider\n", "adaptateur"),
    ("tools/job_tools.py", "def f(ctx):\n    return ctx.workspace.api_client\n", "ctx.workspace"),
    ("tools/custom_tools.py", "def f(ctx):\n    return ctx.sql.query('x')\n", "ctx.sql"),
    ("ui/layout.py", "def f(w):\n    return w.current_user.me()\n", "WorkspaceClient"),
    ("views/transformation.py", "def f(_w):\n    return list(_w.catalogs.list())\n", "WorkspaceClient"),
    ("backend/hakim.py", "def f(x):\n    return x.api_client.do('GET', '/')\n", "api_client"),
])
def test_guard_detects_injected_violation(rel, code, expected):
    found = violations(rel, code)
    assert found and any(expected in v for v in found), found


def test_guard_accepts_allowed_patterns():
    assert violations("backend/sql_client.py", "from databricks.sdk import WorkspaceClient\n") == []
    assert violations("ui/state.py", "from backend.sql_client import SqlClient\n") == []
    assert violations("backend/agent_repository.py",
                      "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from backend.sql_client import S\n") == []
    assert violations("tools/common.py", "def r(ctx):\n    return ctx.data\n") == []


@pytest.mark.parametrize("code", ["def r(ctx):\n    return ctx.sql\n", "def r(ctx):\n    return ctx.app_sql\n",
                                  "def r(ctx):\n    return ctx.workspace\n"])
def test_guard_rejects_legacy_aliases_everywhere(code):
    assert violations("tools/common.py", code) and violations("backend/tool_designer.py", code)   # R9


def test_no_implicit_databricks_fallback_left():
    from backend.providers.catalog import catalog_ops
    from backend.providers.dialect import dialect_of

    class Raw:                                                            # client SQL brut, sans contrat
        def query(self, *a, **k):
            return {"rows": []}
    assert catalog_ops(Raw()) is None                                      # R9 : plus de DatabricksCatalogOps implicite
    with pytest.raises(TypeError):
        dialect_of(Raw())


# --- R8 : capacité Jobs (ctx.workspace retiré des outils) ---------------------------------------------------------
class MockJobs:
    def __init__(self):
        self.calls = []

    def get_run(self, run_id):
        self.calls.append(("get", run_id))
        return {"run_id": run_id, "job_id": 7, "run_name": "r", "state": {"life_cycle_state": "TERMINATED",
                "result_state": "SUCCESS"}, "run_page_url": "u"}

    def list_runs(self, job_id, limit=5):
        self.calls.append(("list", job_id, limit))
        return [self.get_run(1), self.get_run(2)]


def _ctx(**kw):
    from backend.tool_registry import ToolContext
    return ToolContext(**kw)


def test_job_status_uses_jobs_provider():
    from backend.providers.jobs import JobsProvider
    from tools.job_tools import get_job_status
    j = MockJobs()
    assert isinstance(j, JobsProvider)
    assert get_job_status(_ctx(jobs=j), run_id=5)["execution"]["resultat"] == "SUCCESS"
    assert len(get_job_status(_ctx(jobs=j), job_id=7)["dernieres_executions"]) == 2
    assert ("list", 7, 5) in j.calls


def test_job_status_without_capability_is_explicit():
    from backend.tool_registry import ToolError
    from tools.job_tools import get_job_status
    with pytest.raises(ToolError, match="Jobs absente"):
        get_job_status(_ctx(), run_id=1)
    with pytest.raises(ToolError, match="run_id ou job_id"):
        get_job_status(_ctx(jobs=MockJobs()))


def test_databricks_jobs_provider_same_calls_as_before():
    from backend.providers.databricks_jobs import DatabricksJobsProvider

    class Api:
        def __init__(self):
            self.calls = []

        def do(self, method, path, query=None):
            self.calls.append((method, path, query))
            return {"runs": [{"run_id": 1}]} if path.endswith("list") else {"run_id": query["run_id"]}

    api = Api()
    p = DatabricksJobsProvider(api)
    assert p.get_run(3) == {"run_id": 3} and p.list_runs(9) == [{"run_id": 1}]
    assert api.calls == [("GET", "/api/2.1/jobs/runs/get", {"run_id": 3}),
                         ("GET", "/api/2.1/jobs/runs/list", {"job_id": 9, "limit": 5})]


def test_factory_assembles_jobs_for_user_only():
    from types import SimpleNamespace
    from backend.providers import factory

    class Sql:
        def query(self, *a, **k):
            return {"columns": [], "rows": [], "truncated": False}

        def execute(self, *a, **k):
            return None

    class Ws:
        api_client = object()

    s = SimpleNamespace(data_provider="databricks", llm_provider="databricks")
    host = SimpleNamespace(sql=Sql(), workspace=Ws())
    assert factory.build(s, host, "app", with_llm=False).jobs is None          # compte de service : pas de Jobs
    assert type(factory.build(s, host, "u@x", with_llm=False, with_jobs=True).jobs).__name__ == \
        "DatabricksJobsProvider"


# --- R8 : capacités de catalogue (E1, E2) --------------------------------------------------------------------------
class MockCatalog:
    def __init__(self):
        self.calls = []

    def catalog_kinds(self):
        return {"c": ""}

    def check_table(self, full_name):
        self.calls.append(("table", full_name))

    def table_details(self, full_name):
        return {"columns": [{"name": "a", "type": "int", "comment": None}], "details": {"Owner": "x"}}

    def explain(self, statement, params=None):
        self.calls.append(("explain", statement))
        return "== Physical Plan =="

    def list_connections(self):
        return [{"name": "pa_http", "type": "HTTP", "owner": "o", "comment": None},
                {"name": "system_x", "type": "HTTP", "owner": "o", "comment": None},
                {"name": "pg", "type": "POSTGRESQL", "owner": "o", "comment": None}]

    def check_connection(self, name):
        self.calls.append(("conn", name))

    def check_function(self, name):
        self.calls.append(("fn", name))

    def http_request(self, request):
        self.calls.append(("http", request))
        return {"status_code": 200, "text": '{"ok": true}'}

    def explain_http(self, request):
        return "== Physical Plan =="


class DataWithCatalog:
    """DataProvider sous contrat exposant une capacité de catalogue simulée (aucun SQL Databricks attendu)."""

    def __init__(self, catalog=None):
        from backend.providers.dialect import AnsiDialect
        self.catalog, self.dialect, self.statements = catalog, AnsiDialect(), []

    def query(self, statement, params=None, row_limit=None):
        self.statements.append(statement)
        return {"columns": ["n_lignes", "nn_0", "d_0"], "rows": [{"n_lignes": 3, "nn_0": 3, "d_0": 2}],
                "truncated": False}

    def describe_table(self, full_name):
        return [{"name": "a", "type": "int", "comment": None}]


def test_catalog_ops_resolution():
    from backend.providers.catalog import CatalogOps, catalog_ops
    m = MockCatalog()
    assert isinstance(m, CatalogOps) and catalog_ops(DataWithCatalog(m)) is m
    assert catalog_ops(DataWithCatalog(None)) is None                    # sous contrat sans capacité
    assert catalog_ops(None) is None

    from backend.providers.databricks_data import DatabricksDataProvider

    class Transport:                                                      # transport SQL factice
        def query(self, *a, **k):
            return {"rows": []}
    assert type(catalog_ops(DatabricksDataProvider(Transport()))).__name__ == "DatabricksCatalogOps"


def test_describe_and_profile_without_engine_specific_sql():
    from tools import uc_tools
    dp = DataWithCatalog(MockCatalog())
    d = uc_tools.describe_table(_ctx(data=dp), "c.s.t")
    assert d["colonnes"][0]["name"] == "a" and d["details"] == {"Owner": "x"}
    prof = uc_tools.get_table_profile(_ctx(data=dp), "c.s.t")
    assert prof and not [s for s in dp.statements if "DESCRIBE" in s or "`" in s]
    assert any('"a"' in s for s in dp.statements)                       # identifiant cité selon le dialecte


def test_describe_falls_back_to_contract_without_catalog():
    from tools import uc_tools
    d = uc_tools.describe_table(_ctx(data=DataWithCatalog(None)), "c.s.t")
    assert d["nombre_colonnes"] == 1 and d["details"] == {}


def test_http_call_through_catalog_capability():
    from backend import tool_builder as tb
    from tools.custom_tools import http_call
    m = MockCatalog()
    draft = tb.normalize({"type": "http_connection", "tool_id": "ping_flux", "name": "Ping",
                          "description": "Appelle le service de test via la connexion gouvernée pa_http.",
                          "category": "Exploitation", "connection": "pa_http", "method": "GET", "path": "/p/{{x}}",
                          "parameters": [{"name": "x", "type": "string", "description": "x", "example": "a b"}]})
    spec = tb.build_spec(draft, "u")
    out = http_call(_ctx(data=DataWithCatalog(m)), spec, x="a b")
    assert out["statut_http"] == 200
    req = m.calls[-1][1]
    assert req["connection"] == "pa_http" and req["path"] == "/p/a%20b" and json.loads(req["params"]) == {}
    from backend.tool_registry import ToolError
    with pytest.raises(ToolError, match="indisponible"):
        http_call(_ctx(data=DataWithCatalog(None)), spec, x="a")


def test_tool_builder_checks_through_capability_and_warns_without():
    from backend import tool_builder as tb
    from tools.catalog import BUILTIN_TOOLS
    existing = {t.tool_id: t for t in BUILTIN_TOOLS}
    draft = tb.normalize({"type": "sql_template", "tool_id": "compte_gares", "name": "Compte",
                          "description": "Compte les lignes de la table de test pour une valeur de r donnée.",
                          "category": "Données", "sql": "SELECT count(*) AS n FROM c.s.t WHERE r = :r",
                          "parameters": [{"name": "r", "type": "string", "description": "r", "example": "x"}]})
    m = MockCatalog()
    assert tb.check(draft, existing, "u", DataWithCatalog(m)).ok
    assert ("table", "c.s.t") in m.calls and any(c[0] == "explain" for c in m.calls)
    c = tb.check(draft, existing, "u", DataWithCatalog(None))
    assert c.ok and any("non vérifié" in w for w in c.warnings)          # absence signalée, pas masquée


def test_databricks_catalog_ops_keeps_exact_statements():
    from backend.providers.databricks_catalog import DatabricksCatalogOps, http_statement

    class Sql:
        def __init__(self):
            self.calls = []

        def query(self, statement, params=None, row_limit=None):
            self.calls.append((statement, row_limit))
            if statement.startswith("DESCRIBE TABLE EXTENDED"):
                return {"rows": [{"col_name": "a", "data_type": "int", "comment": None},
                                 {"col_name": "", "data_type": "", "comment": ""},
                                 {"col_name": "# Detailed Table Information", "data_type": "", "comment": ""},
                                 {"col_name": "Owner", "data_type": "moi", "comment": ""}]}
            if statement == "SHOW CONNECTIONS":
                return {"rows": [{"connection_name": "h", "connection_type": "HTTP", "owner": "o"}]}
            return {"rows": [{"plan": "ok"}]}

    s = Sql()
    ops = DatabricksCatalogOps(s)
    ops.check_table("c.s.t")
    ops.check_connection("h")
    ops.check_function("c.s.f")
    assert ops.table_details("c.s.t") == {"columns": [{"name": "a", "type": "int", "comment": None}],
                                          "details": {"Owner": "moi"}}
    assert ops.list_connections()[0]["name"] == "h" and ops.explain("SELECT 1") == "ok"
    assert [c[0] for c in s.calls[:3]] == ["DESCRIBE TABLE `c`.`s`.`t`", "DESCRIBE CONNECTION `h`",
                                           "DESCRIBE FUNCTION `c`.`s`.`f`"]
    with pytest.raises(ValueError):
        http_statement({"connection": "x'; DROP", "method": "GET", "path": "/", "json": None, "headers": "{}",
                        "params": "{}"})


# --- R8 (E5) : tendances du tableau de bord sur le dialecte -------------------------------------------------------
def test_dashboard_trends_sql_uses_dialect(monkeypatch):
    import types
    if "streamlit" not in sys.modules:                 # page Streamlit : décorateurs neutralisés pour le test
        try:
            import streamlit  # noqa: F401
        except ImportError:
            fake = types.ModuleType("streamlit")
            fake.cache_data = lambda *a, **k: (lambda f: f)
            fake.cache_resource = lambda *a, **k: (lambda f: f)
            monkeypatch.setitem(sys.modules, "streamlit", fake)
            monkeypatch.setitem(sys.modules, "ui.state", types.ModuleType("ui.state"))
    from backend.providers.dialect import DATABRICKS, AnsiDialect
    from ui import dashboard_data as dd
    a, c = dd.trends_agents_sql(AnsiDialect()), dd.trends_conversations_sql(AnsiDialect())
    assert "DATE_TRUNC('month', CURRENT_TIMESTAMP)" in a and "INTERVAL 30 DAYS" not in c and "current_timestamp()" not in c
    assert "date_trunc('MONTH', current_timestamp())" in dd.trends_agents_sql(DATABRICKS)


# --- Indépendance technologique : Core sans SDK ni réseau ---------------------------------------------------------
def test_core_runs_without_sdk_and_without_network():
    code = r'''
import sys, socket, importlib, importlib.abc, pkgutil, pathlib
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name == "databricks" or name.startswith("databricks."):
            raise ImportError("SDK Databricks interdit : " + name)
sys.meta_path.insert(0, Block())
def no_net(*a, **k):
    raise OSError("réseau interdit")
socket.socket.connect = no_net
socket.create_connection = no_net
sys.path.insert(0, "tests")
skip = {"backend.model_client", "backend.security", "backend.sql_client"}
mods = []
for base in ("backend", "tools"):
    for f in sorted(pathlib.Path(base).rglob("*.py")):
        m = ".".join(f.with_suffix("").parts).replace(".__init__", "")
        if m in skip or m.startswith("backend.saas"):
            continue
        importlib.import_module(m); mods.append(m)
import pytest
rc = pytest.main(["-q", "-p", "no:cacheprovider", "tests/test_architecture.py", "tests/test_llm_centralization.py",
                  "tests/test_sql_isolation.py", "tests/test_core_decoupling.py",
                  "-k", "not core_runs_without and not subprocess and not without_sdk"])
assert not [m for m in sys.modules if m == "databricks" or m.startswith("databricks.")]
print("MODULES", len(mods), "RC", int(rc))
'''
    env = {"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    if sys.platform == "win32":   # Windows : Python ne demarre pas sans SYSTEMROOT (aucune donnee d'identification)
        import os
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ})
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                       timeout=300, env=env)
    assert "RC 0" in r.stdout, (r.stdout[-3000:], r.stderr[-2000:])
