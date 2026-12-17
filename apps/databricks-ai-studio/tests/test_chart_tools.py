import json

import pytest

from backend.agent_runtime import AgentConfig, AgentRuntime
from backend.tool_registry import ToolContext, ToolError, ToolRegistry
from tools.catalog import BUILTIN_TOOLS

REG = ToolRegistry(BUILTIN_TOOLS)
ROWS = [{"drg": "DRG A", "total": "1500.5"}, {"drg": "DRG B", "total": "20"}]


class Sql:
    def query(self, statement, params=None, row_limit=None):
        return {"rows": [dict(r) for r in ROWS], "columns": ["drg", "total"], "truncated": False,
                "types": {"drg": "STRING", "total": "DOUBLE"}}


def ctx():
    return ToolContext(data=Sql(), user_email="a@sncf.fr", max_rows=200)


def test_published_read_only_spec():
    spec = REG.specs["render_chart"]
    assert spec.status == "publie" and spec.read_only and not spec.requires_confirmation
    assert spec.category == "Visualisation" and spec.executor == "tools.chart_tools:render_chart"


def test_chart_result_and_errors():
    r = REG.run(REG.specs["render_chart"], ctx(), {"query": "SELECT drg, total FROM t", "type": "barres",
                                                   "x": "drg", "y": "total"})
    assert r["statistiques_y"]["somme"] == 1520.5 and r["_ui_chart"]["lignes"][0]["total"] == 1500.5
    with pytest.raises(ToolError):
        REG.run(REG.specs["render_chart"], ctx(), {"query": "DROP TABLE t", "type": "barres", "x": "drg", "y": "total"})
    with pytest.raises(ToolError, match="absente"):
        REG.run(REG.specs["render_chart"], ctx(), {"query": "SELECT 1", "type": "barres", "x": "zz", "y": "total"})
    with pytest.raises(ToolError):
        REG.run(REG.specs["render_chart"], ctx(), {"query": "SELECT 1", "type": "carte"})


class Model:
    def __init__(self):
        self.calls = 0
        self.seen = []

    def chat(self, endpoint, messages, tools=None, temperature=0.1):
        self.calls += 1
        self.seen.append(messages)
        if self.calls == 1:
            return {"message": {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                    "function": {"name": "render_chart", "arguments": json.dumps(
                        {"query": "SELECT drg, total FROM t", "type": "barres", "x": "drg", "y": "total"})}}]}}
        return {"message": {"role": "assistant", "content": "ok"}}


def test_model_never_receives_full_chart_data():
    m = Model()
    rt = AgentRuntime(m, REG, ctx())
    res = rt.run(AgentConfig("a", 1, "A", "m", "Instructions de test suffisantes.", ["render_chart"]),
                 [{"role": "user", "content": "trace"}])
    tool_msg = next(x for x in m.seen[-1] if x.get("role") == "tool")
    assert "_ui_chart" not in tool_msg["content"] and res.events[0].result["_ui_chart"]["type"] == "barres"


def test_small_results_are_sent_in_full_to_the_model():
    from tools.chart_tools import summary
    v = {"titre": "T", "type": "barres", "y": "n", "colonnes": ["k", "n"], "tronque": False, "limite": 200,
         "lignes": [{"k": i, "n": i} for i in range(15)]}
    assert summary(v)["apercu_complet"] and len(summary(v)["apercu"]) == 15
    v["lignes"] = [{"k": i, "n": i} for i in range(80)]
    s = summary(v)
    assert not s["apercu_complet"] and len(s["apercu"]) == 20 and "partiel" in s["note"]


def test_group_breakdown_is_computed_by_the_app():
    from tools.chart_tools import summary
    v = {"titre": "T", "type": "barres", "y": "n", "couleur": "g", "colonnes": ["k", "g", "n"], "tronque": False,
         "limite": 200, "lignes": [{"k": 1, "g": "A", "n": 2}, {"k": 2, "g": "B", "n": 3}, {"k": 3, "g": "A", "n": 5}]}
    assert summary(v)["repartition_par_g"] == [{"valeur": "A", "lignes": 2, "somme_y": 7.0},
                                               {"valeur": "B", "lignes": 1, "somme_y": 3.0}]


# --- LOT 2 : types interactifs ---

GANTT_ROWS = [{"tache": "A", "debut": "2024-01-01", "fin": "2024-02-15"},
              {"tache": "B", "debut": "2024-02-01", "fin": "2024-03-10"}]


class GanttSql:
    def query(self, statement, params=None, row_limit=None):
        return {"rows": GANTT_ROWS, "columns": ["tache", "debut", "fin"], "truncated": False,
                "types": {"tache": "STRING", "debut": "DATE", "fin": "DATE"}}


def gctx():
    return ToolContext(data=GanttSql(), user_email="a@sncf.fr", max_rows=200)


def test_gantt_build_and_summary():
    from tools.chart_tools import build_chart, summary, INTERACTIVE_KINDS
    v = build_chart(gctx(), "Planning", "SELECT * FROM t", "gantt", "tache", "debut", limit=50, end="fin",
                    kinds=INTERACTIVE_KINDS)
    assert v["type"] == "gantt" and v["fin"] == "fin"
    s = summary(v)
    assert s["planning"]["taches_datees"] == 2
    assert s["planning"]["debut"] == "2024-01-01" and s["planning"]["fin"] == "2024-03-10"
    with pytest.raises(ToolError, match="fin"):
        build_chart(gctx(), "P", "SELECT 1", "gantt", "tache", "debut", end="", kinds=INTERACTIVE_KINDS)


def test_gantt_svg_contains_tasks():
    from tools.chart_tools import build_chart, INTERACTIVE_KINDS
    from tools.document_formats import svg_gantt
    v = build_chart(gctx(), "Planning", "SELECT * FROM t", "gantt", "tache", "debut", limit=50, end="fin",
                    kinds=INTERACTIVE_KINDS)
    svg = svg_gantt(v)
    assert "<svg" in svg and "A" in svg and "B" in svg


def test_simulateur_build_and_simulate():
    from tools.chart_tools import build_chart, simulate, INTERACTIVE_KINDS
    v = build_chart(ctx(), "Scénario", "SELECT drg, total FROM t", "simulateur", "drg", "total", limit=50,
                    levers=[{"nom": "Tarif", "min": -20, "max": 50, "defaut": 10}], kinds=INTERACTIVE_KINDS)
    assert v["type"] == "simulateur" and len(v["leviers"]) == 1 and "formule" in v
    base, sc = simulate(v)["base"], simulate(v, {"Tarif": 10})["scenario"]
    assert sc == round(base * 1.10, 4)
    # valeur par défaut 10 % : même résultat sans override explicite
    assert simulate(v)["scenario"] == round(base * 1.10, 4)


def test_simulateur_lever_validation():
    from tools.chart_tools import INTERACTIVE_KINDS, build_chart
    with pytest.raises(ToolError, match="au moins un levier"):
        build_chart(ctx(), "S", "SELECT drg, total FROM t", "simulateur", "drg", "total",
                    levers=[], kinds=INTERACTIVE_KINDS)
    with pytest.raises(ToolError, match="bornes"):
        build_chart(ctx(), "S", "SELECT drg, total FROM t", "simulateur", "drg", "total",
                    levers=[{"nom": "Tarif", "min": 50, "max": -10, "defaut": 0}], kinds=INTERACTIVE_KINDS)


def test_render_dashboard_composes_panels_and_kpis():
    from tools.dashboard_tools import render_dashboard
    from types import SimpleNamespace
    r = render_dashboard(ctx(), "Dashboard test",
                         panneaux=[{"titre": "P1", "requete": "SELECT drg, total FROM t",
                                    "type": "barres", "x": "drg", "y": "total"}],
                         indicateurs=[{"titre": "Total", "requete": "SELECT drg, total FROM t",
                                       "valeur": "total"}])
    assert r["_ui_chart"]["type"] == "dashboard"
    assert len(r["_ui_chart"]["panneaux"]) == 1
    assert len(r["_ui_chart"]["kpis"]) == 1
    assert not r.get("erreurs")


def test_render_dashboard_partial_failure_does_not_block():
    from tools.dashboard_tools import render_dashboard
    # panneau valide + panneau invalide (colonne y absente) => 1 panneau affiché, erreur signalée
    r = render_dashboard(ctx(), "Dash",
                         panneaux=[{"titre": "OK", "requete": "SELECT drg, total FROM t", "type": "barres",
                                    "x": "drg", "y": "total"},
                                   {"titre": "KO", "requete": "SELECT drg FROM t", "type": "barres",
                                    "x": "drg", "y": "inexistant"}])
    assert len(r["_ui_chart"]["panneaux"]) == 1
    assert len(r["erreurs"]) == 1 and "KO" in r["erreurs"][0]


def test_render_dashboard_empty_raises():
    from tools.dashboard_tools import render_dashboard
    with pytest.raises(ToolError):
        render_dashboard(ctx(), "Vide")
