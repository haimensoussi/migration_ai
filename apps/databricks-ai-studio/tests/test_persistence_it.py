"""R5 — intégration RÉELLE de la persistance des équipes sur DataProvider (Delta, SQL Warehouse).

Ignorés par défaut. Lancement : DISCOVERY_IT=1 DATABRICKS_WAREHOUSE_ID=<id> pytest tests/test_persistence_it.py
Écritures limitées à trois tables jetables zz_r5_it_<aléa>_* créées (CREATE TABLE ... LIKE les tables réelles, donc
même schéma) puis supprimées ; les tables métier ne sont que décrites (lecture seule).
"""
import os
import types
import uuid

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("DISCOVERY_IT") != "1", reason="intégration Databricks désactivée")

CAT = os.environ.get("AI_STUDIO_CATALOG", "dataops_dev")
SCH = os.environ.get("AI_STUDIO_SCHEMA", "ai_studio")
AG = [{"agent_id": "m", "name": "Margot", "handle": "margot", "status": "publie", "tool_ids": []},
      {"agent_id": "boom", "name": "Interdit", "handle": "interdit", "status": "publie", "tool_ids": []}]


@pytest.fixture(scope="module")
def dp():
    from databricks.sdk import WorkspaceClient
    from backend.providers.databricks_data import DatabricksDataProvider
    from backend.sql_client import SqlClient
    return DatabricksDataProvider(SqlClient(WorkspaceClient(), os.environ["DATABRICKS_WAREHOUSE_ID"]))


@pytest.fixture()
def repo(dp):
    from backend.team_repository import TeamRepository
    tag = f"zz_r5_it_{uuid.uuid4().hex[:8]}_"
    names = ("teams", "team_members", "team_history")
    for n in names:
        dp.execute(f"CREATE TABLE {dp.qualify(CAT, SCH, tag + n)} LIKE {dp.qualify(CAT, SCH, n)}")
    # Contrainte jetable : provoque un échec RÉEL de l'écriture de la composition (agent « boom »)
    dp.execute(f"ALTER TABLE {dp.qualify(CAT, SCH, tag + 'team_members')} ADD CONSTRAINT pas_boom "
               "CHECK (agent_id <> 'boom')")
    s = types.SimpleNamespace(table=lambda n: dp.qualify(CAT, SCH, tag + n), full_name=lambda n: f"{CAT}.{SCH}.{tag}{n}",
                              team_admins=(), tool_admins=())
    try:
        yield TeamRepository(types.SimpleNamespace(sql=dp, s=s, list_agents=lambda: AG))
    finally:
        for n in names:
            dp.execute(f"DROP TABLE IF EXISTS {dp.qualify(CAT, SCH, tag + n)}")


def _state(repo, tid):
    t = next((x for x in repo.list_teams() if x["team_id"] == tid), None)
    return t and {k: t[k] for k in ("name", "status", "owner", "created_at", "updated_at", "members")}


def test_create_then_read_back_with_server_consistent_utc_time(repo, dp):
    tid = repo.save({"name": "Géo IT", "handle": "geoit", "members": ["m"]}, "it@sncf.fr")
    st = _state(repo, tid)
    assert st["members"] == ["m"] and st["owner"] == "it@sncf.fr" and st["status"] == "brouillon"
    drift = dp.query(f"SELECT abs(unix_timestamp(current_timestamp()) - unix_timestamp(created_at)) AS d, "
                     f"created_at = updated_at AS same FROM {repo.s.table('teams')} WHERE team_id = :t",
                     {"t": tid})["rows"][0]
    assert int(drift["d"]) < 300 and str(drift["same"]).lower() == "true"     # O3 : instant UTC correct côté serveur
    hist = repo.history(tid)
    assert len(hist) == 1 and hist[0]["action"] == "creation"


def test_real_failure_restores_existing_team_and_keeps_members(repo):
    from backend.providers import DataError
    tid = repo.save({"name": "Géo IT", "handle": "geoit", "members": ["m"]}, "it@sncf.fr")
    before = _state(repo, tid)
    with pytest.raises(DataError) as ei:
        repo.save({"team_id": tid, "name": "Renommée", "handle": "geoit", "members": ["boom"]}, "it@sncf.fr")
    assert "pas_boom" in str(ei.value) and "boom\n" not in str(ei.value) and ": boom" not in str(ei.value)  # O1
    assert _state(repo, tid) == before                                    # fiche et composition inchangées
    assert len(repo.history(tid)) == 1                                    # aucun historique pour l'échec


def test_real_failure_on_creation_leaves_no_team(repo):
    from backend.providers import DataError
    with pytest.raises(DataError):
        repo.save({"name": "Boom IT", "handle": "boomit", "members": ["boom"]}, "it@sncf.fr")
    assert repo.list_teams(include_archived=True) == []
    assert repo.sql.query(f"SELECT count(*) AS n FROM {repo.s.table('team_members')}")["rows"][0]["n"] in (0, "0")


def test_rows_cover_every_column_of_the_real_tables(dp):
    """O4 : aucune colonne des tables réelles n'est remplie à NULL par défaut (lecture seule du schéma)."""
    from backend.team_repository import TEAM_COLUMNS
    assert [c["name"] for c in dp.describe_table(f"{CAT}.{SCH}.teams")] == list(TEAM_COLUMNS)
    assert {c["name"] for c in dp.describe_table(f"{CAT}.{SCH}.team_members")} == {
        "team_id", "agent_id", "role", "is_primary", "position", "added_by", "added_at"}
