"""Couverture V1.1 : fonctionnalités complétées (F04, F28 et câblage des routes)."""
import re
from pathlib import Path

import pytest

from backend import schema_setup as SS

ROOT = Path(__file__).resolve().parents[1]


def test_split_ignores_semicolons_in_strings_and_comments():
    sql = "-- commentaire ; avec l'apostrophe\nCREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.t (a STRING COMMENT 'x; y') ;\nSELECT 1;"
    parts = SS.split_sql(sql)
    assert len(parts) == 2 and "'x; y'" in parts[0]


def test_statements_cover_every_create_and_only_create(tmp_path):
    (tmp_path / "a.sql").write_text(
        "CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.t1 (updated_at TIMESTAMP COMMENT 'insert or update');\n"
        "ALTER TABLE dataops_dev.ai_studio.t1 ADD COLUMNS (x STRING);\n"
        "CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.t2 (a INT);\n", encoding="utf-8")
    assert [s["table"] for s in SS.statements(tmp_path)] == ["t1", "t2"]
    assert [r["État"] for r in SS.plan({"T1"}, tmp_path)] == ["présente", "absente"]
    ddl = SS.ddl_for("t2", "cat", "sch", tmp_path)
    assert ddl.startswith("CREATE TABLE IF NOT EXISTS cat.sch.t2")
    assert "cat.sch.t1" in SS.ddl_for("t1", "cat", "sch", tmp_path)   # mots dans un commentaire : acceptés


def test_ddl_refuses_other_verbs_and_bad_names(tmp_path):
    (tmp_path / "b.sql").write_text("CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.t3 AS SELECT * FROM x WHERE 1=1 "
                                    "UNION ALL SELECT * FROM y; ", encoding="utf-8")
    with pytest.raises(ValueError):
        SS.ddl_for("t3", "cat;drop", "sch", tmp_path)
    with pytest.raises(ValueError):
        SS.ddl_for("absente", "cat", "sch", tmp_path)


def test_real_scripts_parse_without_refusal():
    st = SS.statements()
    assert len(st) >= 60
    for s in st:
        SS.ddl_for(s["table"], "dataops_dev", "ai_studio")


def test_factory_services_point_to_existing_react_routes():
    from backend.factory.portal_model import SERVICES
    from react_poc.api.completion_routes import SERVICE_ROUTES
    app = (ROOT / "react_poc/web/src/App.tsx").read_text(encoding="utf-8")
    paths = set(re.findall(r'path="([^"]+)"', app))
    for _, page, _ in SERVICES:
        assert SERVICE_ROUTES.get(page) in paths, page


def test_completion_routes_are_registered():
    from react_poc.api.main import app
    routes = {getattr(r, "path", "") for r in app.routes}
    for p in ("/api/governance/tables", "/api/governance/tables/init", "/api/governance/calls", "/api/governance/profiles",
              "/api/governance/consumption", "/api/governance/identity", "/api/factory/services", "/api/factory/discover",
              "/api/factory/demos", "/api/mesh/directory", "/api/mesh/search", "/api/teams/models", "/api/teams/guardrails",
              "/api/teams/system-agents", "/api/teams/{team_id}/knowledge", "/api/mentions",
              "/api/maker/agents/{agent_id}/persona", "/api/maker/agents/{agent_id}/sheet",
              "/api/maker/tools/{tool_id}/restore/{version}", "/api/maker/flux", "/api/maker/flux/check",
              "/api/maker/flux/{flux_id}/config", "/api/hakim/voice", "/api/hakim/voice/session", "/api/hakim/voice/tool"):
        assert p in routes, p


def test_writes_are_guarded():
    src = (ROOT / "react_poc/api/completion_routes.py").read_text(encoding="utf-8")
    for fn in ("def tables_init", "def profile_save", "def factory_demo_build"):
        body = src.split(fn, 1)[1].split("\n@router", 1)[0]
        assert "_admin(sess)" in body, fn
    restore = src.split("def tool_restore", 1)[1].split("\n@router", 1)[0]
    assert 'status="brouillon"' in restore and "owner != sess.email" in restore
