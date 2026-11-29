"""R5 — persistance sur DataProvider : cohérence des équipes (O2), masquage des valeurs (O1), horodatages (O3),
colonnes complètes (O4), séparation des identités et inventaire des canaux."""
import datetime as dt
import re
import types
from pathlib import Path

import pytest

from backend.providers import DataError, DataPermissionError
from backend.providers.data import DataProvider
from backend.providers.databricks_data import DatabricksDataProvider, classify_error, redact
from backend.team_repository import TEAM_COLUMNS, TeamRepository
from backend.tool_registry import ToolContext
from tools.common import reader, writer

ROOT = Path(__file__).resolve().parents[1]
AG = [{"agent_id": "c", "name": "Clara", "handle": "clara", "status": "publie", "tool_ids": ["execute_sql"]},
      {"agent_id": "m", "name": "Margot", "handle": "margot", "status": "publie", "tool_ids": ["render_map"]},
      {"agent_id": "j", "name": "Jules", "handle": "jules", "status": "publie", "tool_ids": ["agent:c"]}]
OLD = {"team_id": "q", "name": "Qualité", "handle": "qualite", "mission": "m", "filiere": "Transverse", "icon": "groups",
       "lead_agent_id": "j", "human_owner": None, "status": "brouillon", "owner": "owner@sncf.fr",
       "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-02T00:00:00Z"}
OLD_MEMBERS = [{"team_id": "q", "agent_id": "j", "role": "chef", "is_primary": False, "position": 0},
               {"team_id": "q", "agent_id": "c", "role": "membre", "is_primary": True, "position": 1}]


class Store:
    """DataProvider en mémoire (équipes) : applique upsert / replace_where et peut faire échouer une table."""
    def __init__(self, teams=(), members=(), fail=None):
        self.teams, self.members = [dict(r) for r in teams], [dict(r) for r in members]
        self.ops, self.fail = [], fail

    def query(self, statement, params=None, row_limit=None):
        if "team_members" in statement:
            return {"rows": [dict(m) for m in self.members]}
        if "teams" in statement:
            return {"rows": [dict(t) for t in self.teams]}
        return {"rows": []}

    def execute(self, statement, params=None):
        self.ops.append(("execute", statement.split()[0], params))

    def upsert(self, table, rows, keys, update_columns=None):
        self.ops.append(("upsert", table, [dict(r) for r in rows], list(keys), list(update_columns)))
        for r in rows:
            cur = next((t for t in self.teams if t["team_id"] == r["team_id"]), None)
            cur.update({k: r[k] for k in update_columns}) if cur else self.teams.append(dict(r))
        return len(rows)

    def replace_where(self, table, match, rows):
        self.ops.append(("replace_where", table, dict(match), [dict(r) for r in rows]))
        if self.fail and table.endswith(self.fail):
            raise DataError("[DELTA_VIOLATE_CONSTRAINT_WITH_VALUES] contrainte violée by row with values: x")
        target = self.members if table.endswith("team_members") else self.teams
        target[:] = [r for r in target if r["team_id"] != match["team_id"]] + [dict(r) for r in rows]
        return len(rows)


def _settings(admin=False):
    return types.SimpleNamespace(table=lambda n: f"`c`.`s`.`{n}`", full_name=lambda n: f"c.s.{n}",
                                 team_admins=("admin@sncf.fr",) if admin else (), tool_admins=())


def _repo(store, admin=False):
    agents = types.SimpleNamespace(sql=store, s=_settings(admin), list_agents=lambda: AG)
    return TeamRepository(agents)


# --- O2 : cohérence des écritures d'équipe ------------------------------------------------------------------------
def test_create_team_uses_one_upsert_and_one_replace_where():
    store = Store()
    tid = _repo(store).save({"name": "Géo", "handle": "geo", "members": ["m"]}, "u@sncf.fr")
    kinds = [o[0] for o in store.ops]
    assert kinds == ["upsert", "replace_where", "execute"]                 # fiche, composition, historique
    _, table, rows, keys, upd = store.ops[0]
    assert table == "c.s.teams" and keys == ["team_id"] and set(rows[0]) == set(TEAM_COLUMNS)
    assert "owner" not in upd and "created_at" not in upd and rows[0]["owner"] == "u@sncf.fr"
    _, mtable, match, members = store.ops[1]
    assert mtable == "c.s.team_members" and match == {"team_id": tid}
    assert [(m["agent_id"], m["role"], m["position"]) for m in members] == [("m", "membre", 1)]
    assert store.teams[0]["team_id"] == tid and store.members[0]["team_id"] == tid


def test_no_partial_membership_and_no_delete_then_insert_loop():
    store = Store()
    _repo(store).save({"name": "Géo", "handle": "geo", "members": ["m"]}, "u@sncf.fr")
    assert not any(o[0] == "execute" and o[1] in ("DELETE", "MERGE") for o in store.ops)
    assert sum(o[0] == "replace_where" for o in store.ops) == 1


def test_failed_membership_restores_existing_team():
    store = Store([OLD], OLD_MEMBERS, fail="team_members")
    with pytest.raises(DataError, match="DELTA_VIOLATE_CONSTRAINT"):
        _repo(store).save({"team_id": "q", "name": "Renommée", "handle": "qualite", "members": ["c", "m"],
                           "lead_agent_id": "j"}, "owner@sncf.fr")
    assert store.teams == [OLD]                                            # fiche rétablie à l'identique
    assert store.members == OLD_MEMBERS                                    # composition intacte
    assert not any(o[0] == "execute" for o in store.ops)                   # pas d'historique d'un échec


def test_failed_membership_removes_created_team():
    store = Store(fail="team_members")
    with pytest.raises(DataError):
        _repo(store).save({"name": "Géo", "handle": "geo", "members": ["m"]}, "u@sncf.fr")
    assert store.teams == [] and store.members == []
    assert store.ops[-1][0] == "replace_where" and store.ops[-1][1] == "c.s.teams" and store.ops[-1][3] == []


def test_team_and_members_share_one_explicit_utc_instant():
    store = Store()
    _repo(store).save({"name": "Géo", "handle": "geo", "members": ["m"]}, "u@sncf.fr")
    row, member = store.ops[0][2][0], store.ops[1][3][0]
    assert row["created_at"] == row["updated_at"] == member["added_at"]
    assert row["created_at"].utcoffset() == dt.timedelta(0)               # O3 : instant UTC explicite (ISO +00:00)


# --- Instructions réelles générées par DatabricksDataProvider ------------------------------------------------------
TYPES = {"teams": [("team_id", "string"), ("name", "string"), ("handle", "string"), ("mission", "string"),
                   ("filiere", "string"), ("icon", "string"), ("lead_agent_id", "string"), ("human_owner", "string"),
                   ("status", "string"), ("owner", "string"), ("created_at", "timestamp"), ("updated_at", "timestamp")],
         "team_members": [("team_id", "string"), ("agent_id", "string"), ("role", "string"), ("is_primary", "boolean"),
                          ("position", "int"), ("added_by", "string"), ("added_at", "timestamp")]}


class Sql:
    def __init__(self):
        self.stmts = []

    def query(self, statement, params=None, row_limit=None):
        m = re.match(r"DESCRIBE TABLE `c`\.`s`\.`(\w+)`", statement)
        if m:
            return {"rows": [{"col_name": n, "data_type": t} for n, t in TYPES[m.group(1)]]}
        return {"rows": []}

    def execute(self, statement, params=None):
        self.stmts.append((statement, params))


def test_generated_statements_are_atomic_and_complete():
    sql = Sql()
    _repo(DatabricksDataProvider(sql, "app")).save({"name": "Géo", "handle": "geo", "members": ["m"]}, "u@sncf.fr")
    merge, members, history = (s for s, _ in sql.stmts)
    assert merge.startswith("MERGE INTO `c`.`s`.`teams`") and "t.`owner`" not in merge.split("WHEN NOT MATCHED")[0]
    assert "t.`created_at`" not in merge.split("WHEN NOT MATCHED")[0]
    assert members.startswith("INSERT INTO `c`.`s`.`team_members` REPLACE WHERE `team_id` = CAST(:dp_m0 AS string)")
    assert "CAST(NULL" not in members                                      # O4 : toutes les colonnes fournies
    assert history.lstrip().startswith("INSERT INTO `c`.`s`.`team_history`")
    assert '+00:00' in sql.stmts[0][1]["dp_rows"]                         # O3 : instant UTC transmis avec décalage


# --- O1 : valeurs de lignes masquées -----------------------------------------------------------------------------
class SqlError(Exception):
    pass


LEAKS = [
    ("[DELTA_VIOLATE_CONSTRAINT_WITH_VALUES] CHECK constraint pos (position >= 0) violated by row with values:\n"
     " - position : -1\n - agent_id : jean.dupont@sncf.fr", "DELTA_VIOLATE_CONSTRAINT_WITH_VALUES"),
    ("[MALFORMED_RECORD_IN_PARSING.WITHOUT_SUGGESTION] Malformed records are detected in record parsing: "
     "[[[jean.dupont@sncf.fr,null]]]. Parse Mode: FAILFAST.", "Parse Mode: FAILFAST"),
    ("[CAST_INVALID_INPUT] The value 'jean.dupont@sncf.fr' of the type \"STRING\" cannot be cast to \"INT\"",
     "CAST_INVALID_INPUT"),
]


@pytest.mark.parametrize("msg,kept", LEAKS)
def test_row_values_are_redacted(msg, kept):
    out = str(classify_error(SqlError(msg)))
    assert "jean.dupont" not in out and "masqué" in out and kept in out


def test_redacted_error_does_not_chain_the_original():
    class Boom:
        def execute(self, statement, params=None):
            raise SqlError(LEAKS[0][0])
    with pytest.raises(DataError) as ei:
        DatabricksDataProvider(Boom()).execute("INSERT ...")
    assert ei.value.__cause__ is None and ei.value.__suppress_context__


def test_messages_without_values_are_unchanged_and_chained():
    msg = "[INSUFFICIENT_PERMISSIONS] User does not have MODIFY on Table"
    assert redact(msg) == msg

    class Deny:
        def execute(self, statement, params=None):
            raise SqlError(msg)
    with pytest.raises(DataPermissionError) as ei:
        DatabricksDataProvider(Deny()).execute("UPDATE ...")
    assert str(ei.value) == msg and isinstance(ei.value.__cause__, SqlError)


def test_audit_journal_receives_redacted_error():
    from tools.hakim_write_tools import audit
    sql = Sql()
    p = types.SimpleNamespace(repo=types.SimpleNamespace(sql=DatabricksDataProvider(sql, "app")),
                              t=lambda n: f"`c`.`s`.`{n}`", conv="c1", user="u@sncf.fr")
    err = str(classify_error(SqlError(LEAKS[0][0])))
    audit(p, "creer_equipe", "equipe", "q", {}, None, None, "erreur", err)
    stmt, params = sql.stmts[0]
    assert "copilot_actions" in stmt and "jean.dupont" not in params["e"]


# --- Identités ----------------------------------------------------------------------------------------------------
class Forbidden:
    def __getattr__(self, name):
        raise AssertionError(f"canal interdit : {name}")


def test_user_writes_never_use_the_service_account():
    user, app = object(), Forbidden()
    ctx = ToolContext(data=user, app_data=app, max_rows=10)
    assert writer(ctx) is user and reader(ctx) is user


def test_eia_tools_store_on_the_user_channel():
    from tools import eia_cycle_tools, eia_factory_tools, eia_staff_tools
    user = object()
    ctx = ToolContext(data=user, app_data=Forbidden(), max_rows=10)
    for mod in (eia_cycle_tools, eia_factory_tools, eia_staff_tools):
        assert mod._repo(ctx).s.sql is user, mod.__name__


# --- Inventaire -------------------------------------------------------------------------------------------------
PERSISTENCE = ["backend/agent_repository.py", "backend/team_repository.py", "backend/agent_contracts.py",
               "backend/publication.py", "backend/transformation.py", "backend/eia/store.py", "backend/flux.py",
               "backend/mesh_org.py"]


def test_persistence_uses_only_data_provider_members():
    members = {m for m in dir(DataProvider) if not m.startswith("_")}
    for f in PERSISTENCE:
        used = set(re.findall(r"self\.sql\.(\w+)\(", (ROOT / f).read_text(encoding="utf-8")))
        assert used <= members, (f, used - members)


def test_no_store_built_on_a_raw_sql_client():
    hits = []
    for d in ("tools", "ui", "views", "backend"):
        for f in (ROOT / d).rglob("*.py"):
            src = f.read_text(encoding="utf-8")
            hits += [f"{f.name}: {m}" for m in re.findall(r"SqlEiaStore\((ctx\.sql|sql)\b", src)]
            if f.name != "state.py" and d != "backend":
                hits += [f"{f.name}: SqlClient" for _ in re.findall(r"SqlClient\(", src)]
    assert hits == []
