"""Temps de réponse des agents : cache du registre, préchargement groupé des membres, invalidation."""
from types import SimpleNamespace

from backend.agent_repository import AgentRepository, invalidate_all


def _row(aid, v=1, name="A"):
    return {"agent_id": aid, "name": name, "version": v, "model_endpoint": "m", "instructions": "i",
            "tool_ids": "[]", "knowledge_tables": "[]", "temperature": None, "max_iterations": 6}


class Sql:
    def __init__(self, rows):
        self.rows, self.calls = rows, []

    def query(self, sql, params=None):
        self.calls.append(sql)
        if " IN (" in sql:
            return {"rows": [r for r in self.rows if r["agent_id"] in (params or {}).values()]}
        return {"rows": [r for r in self.rows if r["agent_id"] == (params or {}).get("agent_id")]}

    def execute(self, sql, params=None):
        self.calls.append(sql)


def _repo(rows):
    s = SimpleNamespace(table=lambda t: t, max_iterations=6)
    return AgentRepository(Sql(rows), s)


def test_prechargement_une_seule_requete_pour_tous_les_membres():
    repo = _repo([_row("a"), _row("b"), _row("c")])
    assert repo.prefetch_configs(["a", "b", "c", "inconnu"]) == 3
    n = len(repo.sql.calls)
    assert repo.get_config("a").agent_id == "a" and repo.get_config("c") and repo.get_config("inconnu") is None
    assert len(repo.sql.calls) == n == 1                    # aucune relecture unitaire
    assert repo.prefetch_configs(["a", "b"]) == 0            # déjà en cache


def test_ecriture_ou_publication_vide_le_cache():
    repo = _repo([_row("a", name="Avant")])
    assert repo.get_config("a").name == "Avant"
    repo.sql.rows[0]["name"] = "Après"
    assert repo.get_config("a").name == "Avant"             # cache court
    invalidate_all()                                           # ex. publication d'un agent
    assert repo.get_config("a").name == "Après"


def test_cache_renvoie_des_copies():
    repo = _repo([_row("a")])
    c1 = repo.get_config("a")
    c1.tool_ids.append("x")
    assert "x" not in repo.get_config("a").tool_ids
