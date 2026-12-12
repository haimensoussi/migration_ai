"""Phase 1 — A : périmètre du Workspace et filtrage serveur (isolation entre Workspaces)."""
from backend.eia import deliverables as dl
from backend.factory import workspace_scope as WS


def _arch(plan_id, agents, teams, emps):
    return {"arch_id": f"ar-{plan_id}",
            "deployment": {"statut": "brouillon",
                           "agents": [{"cle": k, "agent_id": a, "handle": f"h-{a}"} for k, a in agents],
                           "equipes": [{"cle": "eq", "team_id": t, "handle": f"t-{t}"} for t in teams]},
            "workforce": {"spec": {"plan_id": plan_id, "statut": "brouillon",
                                   "employes": [{"id": e} for e in emps]}}}


# Deux Workspaces dont les employés portent les mêmes identifiants (cas réel : ag01-ventes)
A = WS.scope("ws-a", {"plan_id": "tp_a"}, _arch("tp_a", [("ag01-ventes", "agA1")], ["teamA"], ["ag01-ventes"]))
B = WS.scope("ws-b", {"plan_id": "tp_b"}, _arch("tp_b", [("ag01-ventes", "agB1")], ["teamB"], ["ag01-ventes"]))


def test_scope_reads_deployment_and_spec():
    assert A["agent_ids"] == ["agA1"] and A["team_ids"] == ["teamA"] and A["plan_id"] == "tp_a"
    assert A["employes"] == ["ag01-ventes"] and A["deploiement"] == "brouillon"
    assert WS.summary(WS.scope("ws-x", None, None)) == {"agents": 0, "equipes": 0, "employes": 0, "deploiement": "aucun"}


def test_decisions_are_isolated_by_deployed_agent():
    rows = [{"decision_id": "D1", "agent_id": "agA1"}, {"decision_id": "D2", "agent_id": "agB1"},
            {"decision_id": "D3", "agent_id": "", "workspace_key": "ws-b"}, {"decision_id": "D4"}]
    assert [r["decision_id"] for r in WS.decisions(rows, A)] == ["D1"]
    assert [r["decision_id"] for r in WS.decisions(rows, B)] == ["D2", "D3"]


def test_actions_follow_their_decision():
    rows = [{"action_id": "X1", "decision_id": "D1"}, {"action_id": "X2", "decision_id": "D2"},
            {"action_id": "X3", "workspace_key": "ws-a"}]
    assert [r["action_id"] for r in WS.actions(rows, A, ["D1"])] == ["X1", "X3"]
    assert WS.actions(rows, B, []) == []


def test_teams_limited_to_deployed_ones():
    assert WS.teams(["teamA", "teamB", "autre"], A) == ["teamA"]
    assert WS.teams(["autre"], A) == []


def test_deliverables_strict_by_plan_even_with_same_employee_ids():
    c = {"id": "d-ag01-ventes-x", "nom": "Analyse", "capacite": "analytics", "producteur": "ag01-ventes",
         "mission": "m-ag01-ventes-x", "sources": ["t"]}
    ra = dl.make_record(c, {"v": 1}, proof="L1", plan_id="tp_a")
    rb = dl.make_record(c, {"v": 2}, proof="L1", plan_id="tp_b")
    legacy = dl.make_record(c, {"v": 3}, proof="L1")                 # ancien livrable sans rattachement
    assert ra["plan_id"] == "tp_a" and legacy["plan_id"] == ""
    assert WS.deliverables([ra, rb, legacy], {"plan_id": "tp_a"}) == [ra]
    assert WS.deliverables([ra, rb, legacy], {"plan_id": ""}) == []


class _Store:
    """Registre minimal : list / share, comme ArtifactStore."""

    def __init__(self):
        self.rows = []

    def share(self, **kw):
        ref = f"art://{len(self.rows)}"
        import json
        self.rows.append({"ref": ref, "payload_json": json.dumps(kw["payload"])})
        return {"ref": ref}

    def list(self, user, keys, kind=None):
        return list(self.rows)


def test_version_numbering_is_per_workspace():
    reg = dl.DeliverableRegistry(_Store())
    c = {"id": "d-1", "nom": "L", "capacite": "analytics", "producteur": "ag01", "sources": ["t"]}
    a1 = reg.publish_version(dl.make_record(c, {"v": 1}, proof="L1", plan_id="tp_a"), "u")
    b1 = reg.publish_version(dl.make_record(c, {"v": 1}, proof="L1", plan_id="tp_b"), "u")
    a2 = reg.publish_version(dl.make_record(c, {"v": 2}, proof="L1", plan_id="tp_a"), "u")
    assert (a1["version"], b1["version"], a2["version"]) == (1, 1, 2)
    assert a2["remplace"] == a1["ref"]
