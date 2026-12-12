"""Phase 1 — B (mise en service) et F (Business Cockpit, performance métier/technique, GROW dans le Workspace)."""
from backend.factory import workspace_cockpit as WC
from backend.factory import workspace_dimensions as WD
from backend.factory import workspace_factory as WF

ARCH = {"status": "deployee",
        "deployment": {"statut": "brouillon", "agents": [{"cle": "E1", "agent_id": "a1", "handle": "ventes-analyse-2"}],
                       "equipes": [{"team_id": "t1", "handle": "ventes-2"}]},
        "workforce": {"spec": {"statut": "brouillon", "employes": [{"id": "E1", "identite": {"handle": "ventes-analyse"}}]}}}


def test_go_live_draft_team_blocks_activation_and_names_responsible():
    g = WF.go_live(ARCH, {"t1": "brouillon"}, owner=True, team_admin=False)
    st = {r["id"]: r for r in g["lignes"]}
    assert [r["id"] for r in g["lignes"]] == ["organisation", "brouillons", "publication", "activation"]
    assert st["organisation"]["etat"] == st["brouillons"]["etat"] == "fait"
    assert st["publication"]["etat"] == "a_faire" and st["publication"]["responsable"] == "Administrateur des équipes"
    assert st["publication"]["peut_agir"] is False                    # propriétaire non administrateur
    assert st["activation"]["etat"] == "bloque" and st["activation"]["peut_agir"] is False
    assert g["operationnelle"] is False and "AI Team publiée" in g["reste"]
    assert st["publication"]["equipes"] == [{"handle": "ventes-2", "statut": "brouillon"}]
    assert WF.go_live(ARCH, {"t1": "brouillon"}, owner=True, team_admin=True)["lignes"][2]["peut_agir"] is True


def test_go_live_operational_only_when_all_done():
    arch = {**ARCH, "workforce": {"spec": {**ARCH["workforce"]["spec"], "statut": "active"}}}
    g = WF.go_live(arch, {"t1": "publie"}, owner=True, team_admin=False)
    assert g["operationnelle"] is True and g["reste"] == []
    assert WF.go_live({}, {}, owner=True, team_admin=True)["lignes"][0]["etat"] == "bloque"


def test_objectives_only_validated_and_measured_on_principal():
    objs = [{"id": "o1", "kpi_ref": "k", "statut": "a_valider", "valeur_cible": 10, "cible_debut": "2026-01", "cible_fin": "2026-02"},
            {"id": "o2", "kpi_ref": "autre", "statut": "valide", "valeur_cible": 10, "cible_debut": "2026-01", "cible_fin": "2026-02"},
            {"id": "o3", "kpi_ref": "k", "statut": "valide", "valeur_cible": 100, "cible_debut": "2026-01", "cible_fin": "2026-02"}]
    rows = {r["objectif"]: r for r in WC.objectives_status(objs, "k", {"2026-01": 40.0, "2026-02": 50.0})}
    assert "non validé" in rows["o1"]["situation"] and rows["o1"]["realise"] is None
    assert "KPI différent" in rows["o2"]["situation"]
    assert rows["o3"]["cible"] == 100 and rows["o3"]["realise"] == 90.0 and rows["o3"]["ecart"] is not None
    assert "aucune donnée" in WC.objectives_status(objs[2:], "k", {})[0]["situation"]


def test_assemble_counts_and_workforce_state():
    c = WC.assemble(principal=None, assessment=None, kpi_error="KPI principal non choisi", objectives=[],
                    decisions=[{"decision_id": "d1", "title": "x", "status": "en_attente"}],
                    actions=[{"action_id": "a", "status": "executee"}, {"action_id": "b", "status": "a_valider"}],
                    alerts=None, workforce_live={"operationnelle": False, "reste": ["AI Team publiée"]})
    assert c["decisions"]["a_prendre"] == 1 and c["actions"]["en_cours"] == 1
    assert c["ai_workforce"] == {"operationnelle": False, "reste": ["AI Team publiée"]}


def test_performance_split_and_deployed_agent_by_employee_key():
    spec = ARCH["workforce"]["spec"]
    p = WD.performance_view(spec, ARCH["deployment"], {"a1": {"conversations": 3}}, [])
    assert p["metier"][0].keys() >= {"Livrables produits", "Validés", "Actions L3"}
    assert "Conversations (30 j)" not in p["metier"][0] and p["technique"][0]["Conversations (30 j)"] == 3
    assert p["technique"][0]["Agent déployé"] == "oui"                 # handle suffixé -2 : la clé fait foi


def test_result_summary_is_bounded():
    s = WD._result_summary({"ca": 12.5, "lignes": [1, 2], "texte": "x" * 300})
    assert s.startswith("ca : 12.5") and len(s) <= 140


def test_grow_modules_open_inside_workspace():
    d = WD.dimensions({"workspace_id": "ws-1", "sources": ["c.s.t"]}, [])
    routes = {m["id"]: m["route"] for m in d["GROW"]["modules"]}      # WD.dimensions renvoie {BUILD, WORK, MANAGE, GROW}
    assert all(r == "/workspaces/ws-1?tab=GROW" for r in routes.values()), routes
    legacy = WD.dimensions({"sources": ["c.s.t"]}, [])
    assert {m["route"] for m in legacy["GROW"]["modules"]} == {"/grow"}
