"""Lot 2 pour HAKIM : creer_visuel (gantt, simulateur) et creer_dashboard, mêmes moteurs que render_chart."""
import types

import pytest

from backend import hakim
from backend.providers.databricks_data import DatabricksDataProvider
from backend.tool_registry import ToolContext, ToolError, ToolRegistry
from tools.chart_tools import simulate
from tools.hakim_report_tools import build_report
from tools.hakim_tools import Platform

REG = ToolRegistry(hakim.TOOLS)
ROWS = [{"tache": "Lot A", "debut": "2026-01-01", "fin": "2026-02-15", "ca": 1000},
        {"tache": "Lot B", "debut": "2026-02-01", "fin": "2026-03-31", "ca": 500}]


class Sql:
    def query(self, statement, params=None, row_limit=None):
        return {"rows": [dict(r) for r in ROWS], "columns": list(ROWS[0]), "truncated": False}


def ctx():
    plat = Platform(types.SimpleNamespace(), types.SimpleNamespace(), "a@sncf.fr", False, {})
    return ToolContext(data=DatabricksDataProvider(Sql()), user_email="a@sncf.fr", max_rows=200, platform=plat)


def run(c, tid, **a):
    return REG.run(REG.specs[tid], c, a)


def test_hakim_specs_expose_lot2():
    enum = REG.specs["creer_visuel"].input_schema["properties"]["type"]["enum"]
    assert {"gantt", "simulateur"} <= set(enum)
    d = REG.specs["creer_dashboard"]
    assert d.read_only and not d.requires_confirmation and d.executor == "tools.hakim_report_tools:creer_dashboard"
    assert [t.tool_id for t in hakim.TOOLS].count("creer_dashboard") == 1


def test_hakim_gantt_visual():
    c = ctx()
    r = run(c, "creer_visuel", titre="Planning", requete="SELECT tache, debut, fin FROM t", type="gantt",
            x="tache", y="debut", fin="fin")
    v = c.platform.visuals[r["visuel_id"]]
    assert v["type"] == "gantt" and v["fin"] == "fin" and "planning" in r


def test_hakim_simulateur_visual_matches_engine():
    c = ctx()
    r = run(c, "creer_visuel", titre="Scénario", requete="SELECT tache, ca FROM t", type="simulateur", x="tache",
            y="ca", leviers=[{"nom": "Prix", "defaut": 10}])
    v = c.platform.visuals[r["visuel_id"]]
    assert simulate(v) == {"base": 1500.0, "scenario": 1650.0, "facteur": 1.1} and "simulation" in r


def test_hakim_dashboard_visual_and_report():
    c = ctx()
    r = run(c, "creer_dashboard", titre="Vue Sales", panneaux=[
        {"titre": "CA", "requete": "SELECT tache, ca FROM t", "type": "barres", "x": "tache", "y": "ca"},
        {"titre": "KO", "requete": "SELECT tache FROM t", "type": "barres", "x": "zz", "y": "ca"}])
    vid = r["visuel_id"]
    v = c.platform.visuals[vid]
    assert v["type"] == "dashboard" and len(v["panneaux"]) == 1 and len(r["erreurs"]) == 1 and "_ui_chart" not in r
    rep = build_report("R", [{"titre": "S", "visuel_id": vid}], c.platform.visuals, "a@sncf.fr")
    assert "SELECT tache, ca FROM t" in rep["markdown"] and "chart1_1" in rep["html"]


def test_hakim_dashboard_empty_raises():
    with pytest.raises(ToolError):
        run(ctx(), "creer_dashboard", titre="Vide", panneaux=[])
