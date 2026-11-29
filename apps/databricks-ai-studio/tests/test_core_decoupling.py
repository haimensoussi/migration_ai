"""R4/R9 — découplage du Core : outils de lecture sur ctx.data, séparation des identités, inventaire (alias retirés en R9)."""
import re
from pathlib import Path

import pytest

from backend.providers.databricks_data import DatabricksDataProvider
from backend.tool_registry import ToolContext
from tools.common import reader

ROOT = Path(__file__).resolve().parents[1]


class Recorder:
    """Transport SQL factice (niveau SqlClient) : enregistre les lectures et répond selon l'instruction."""
    def __init__(self):
        self.calls = []

    def query(self, statement, params=None, row_limit=None):
        self.calls.append(statement)
        s = statement.upper()
        if s.startswith("SHOW TABLES"):
            rows = [{"database": "s", "tableName": "t", "isTemporary": "false"}]
        elif s.startswith("DESCRIBE"):
            rows = [{"col_name": "a", "data_type": "int", "comment": None}, {"col_name": "", "data_type": ""}]
        elif "N_LIGNES" in s:
            rows = [{"n_lignes": "2", "nn_0": "2", "d_0": "2"}]
        elif "LATITUDE" in s:
            rows = [{"latitude": "48.8", "longitude": "2.3"}]
        else:
            rows = [{"x": "1", "v": "5"}]
        return {"columns": list(rows[0]), "rows": rows, "truncated": False, "types": {k: "STRING" for k in rows[0]}}


class Forbidden:
    """Compte de service : tout appel est une régression."""
    def __getattr__(self, name):
        raise AssertionError(f"canal interdit utilisé : {name}")


def _ctx(data=None, app_data=None):
    return ToolContext(data=DatabricksDataProvider(data) if data is not None else None,
                       app_data=app_data if app_data is not None else Forbidden(), max_rows=100)


def _calls():
    from tools import chart_tools, excel_tools, map_tools, report_tools, sql_tools, uc_tools
    return {
        "execute_sql": lambda c: sql_tools.execute_sql(c, "SELECT 1 AS x"),
        "build_chart": lambda c: chart_tools.build_chart(c, "T", "SELECT 1 AS x, 5 AS v", "tableau"),
        "render_map": lambda c: map_tools.render_map(c, "SELECT 48.8 AS latitude, 2.3 AS longitude"),
        "render_kpi": lambda c: report_tools.render_kpi(c, "SELECT 5 AS v", "v"),
        "list_tables": lambda c: uc_tools.list_tables(c, "c", "s"),
        "describe_table": lambda c: uc_tools.describe_table(c, "c.s.t"),
        "get_table_profile": lambda c: uc_tools.get_table_profile(c, "c.s.t"),
        "export_excel": lambda c: excel_tools.export_excel(c, "T", [{"nom": "a", "requete": "SELECT 1 AS x"}]),
    }


@pytest.mark.parametrize("name", list(_calls()))
def test_read_tools_use_the_data_provider(name):
    data = Recorder()
    _calls()[name](_ctx(data=data))          # le compte de service lèverait AssertionError
    assert data.calls, name


def test_legacy_aliases_are_removed_from_tool_context():
    import dataclasses
    names = {f.name for f in dataclasses.fields(ToolContext)}
    assert not names & {"sql", "workspace", "app_sql"}                  # R9 : alias D4 retirés
    assert ToolContext().data is None                                    # tous les champs sont optionnels


def test_reader_never_uses_the_service_account():
    assert reader(ToolContext(data="utilisateur", app_data="service")) == "utilisateur"
    assert reader(ToolContext(app_data="service")) is None              # sans DataProvider : jamais le compte de service


def test_kpi_source_reads_through_reader():
    from backend.eia.adapters import SqlKpiSource
    data = Recorder()
    c = _ctx(data=data)
    src = SqlKpiSource(reader(c))
    assert src.client is c.data


# --- Inventaire : plus aucun accès aux alias historiques ctx.sql / ctx.workspace (R9) ---------------------------
ALLOWED_SQL = {}   # R5 : SqlEiaStore et tool_builder.check ; R8 : http_call ; R9 : repli reader() retiré


def _count(pattern):
    out = {}
    for f in sorted((ROOT / "tools").glob("*.py")):
        n = len(re.findall(pattern, f.read_text(encoding="utf-8")))
        if n:
            out[f"tools/{f.name}"] = n
    return out


def test_remaining_ctx_sql_sites_are_the_documented_ones():
    assert _count(r"ctx\.sql\b") == ALLOWED_SQL


def test_remaining_workspace_sites_are_isolated():
    # R8 : API Jobs via ctx.jobs (JobsProvider) ; plus aucun ctx.workspace dans tools/
    assert _count(r"ctx\.workspace\b") == {}


def test_no_read_query_left_on_ctx_sql():
    assert _count(r"ctx\.sql\.query\(") == {}     # R8 : http_call migré
