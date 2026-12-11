"""WS02 : vues Business Deliverables (WORK04), Activity Center (WORK05), Workforce Performance (MANAGE05)."""
from backend.factory import workspace_dimensions as WD

SPEC = {"plan_id": "P1",
        "employes": [{"id": "m", "fiche_poste": {"intitule": "Chef", "role": "AI Manager"}, "identite": {"handle": "chef"}},
                     {"id": "e1", "fiche_poste": {"intitule": "Analyste", "role": "AI Employee"}, "identite": {"handle": "ana"}},
                     {"id": "e2", "fiche_poste": {"intitule": "Prévisionniste"}, "identite": {"handle": "prev"}}],
        "missions": [{"id": "m1", "employe": "e1"}, {"id": "m2", "employe": "e1"}, {"id": "m3", "employe": "e2"}],
        "livrables": [{"id": "d1", "nom": "Diagnostic", "capacite": "analytics", "producteur": "e1", "mission": "m1", "preuve_cible": "L1"},
                      {"id": "d2", "nom": "Prévision", "capacite": "prediction", "producteur": "e2", "mission": "m3", "preuve_cible": "L1"}],
        "objectifs": [{"id": "o1", "origine": "saisi"}]}
REC = [{"id": "d1", "nom": "Diagnostic", "version": 1, "producteur": "e1", "mission": "m1", "produit_le": "2026-12-01",
        "preuve": "L1", "validation": "a_valider", "sources": ["a", "b"], "ref": "art://1"},
       {"id": "d1", "nom": "Diagnostic", "version": 2, "producteur": "e1", "mission": "m1", "produit_le": "2026-12-02",
        "preuve": "L1", "validation": "valide", "sources": ["a"], "ref": "art://2"},
       {"id": "x", "nom": "Autre plan", "version": 1, "producteur": "zz", "mission": "autre", "produit_le": "2026-12-03",
        "preuve": "L3", "validation": "valide"}]


def test_deliverables_separate_catalogue_from_really_produced():
    v = WD.deliverables_view(SPEC, REC)
    assert v["possibles"] == 2 and v["produits_distincts"] == 1 and v["versions"] == 2 and v["valides"] == 1
    assert [c["Produit"] for c in v["catalogue"]] == ["v2", "non"]          # dernière version ; d2 jamais produit
    assert [p["ref"] for p in v["produits"]] == ["art://2", "art://1"]      # plus récent d'abord ; autre plan exclu
    assert v["produits"][0]["Producteur"] == "Analyste"


def test_activity_merges_sources_filters_and_sorts():
    ev = [{"created_at": "2026-12-02 10:00:00", "object_type": "architecture", "object_id": "A", "event_type": "workforce_modifie", "actor": "u"},
          {"created_at": "2026-11-01 10:00:00", "object_type": "autopilot", "object_id": "k", "event_type": "action_proposee", "actor": "sp"}]
    jr = [{"date": "2026-12-05", "action": "Workspace créé", "detail": "rev 1"}]
    a = WD.activity_view(ev, jr)
    assert a["total"] == 3 and a["lignes"][0]["Événement"] == "Workspace créé" and a["types"] == ["architecture", "autopilot", "workspace"]
    assert WD.activity_view(ev, jr, kind="autopilot")["total"] == 1
    assert WD.activity_view(ev, jr, since="2026-12-01")["total"] == 2


def test_performance_uses_measured_values_only():
    dep = {"agents": [{"handle": "ana", "agent_id": "A1"}, {"handle": "chef", "agent_id": "A0"}]}
    kpi = {"A1": {"conversations": 3, "appels_outils": 10, "taux_succes_outils": 0.9, "latence_moy_ms": 1200}}
    p = WD.performance_view(SPEC, dep, kpi, REC)
    rows = {r["AI Employee"]: r for r in p["lignes"]}
    assert rows["Analyste"]["Missions"] == 2 and rows["Analyste"]["Livrables produits"] == 2 and rows["Analyste"]["Validés"] == 1
    assert rows["Analyste"]["Conversations (30 j)"] == 3 and rows["Analyste"]["Succès outils"] == 0.9
    assert rows["Prévisionniste"]["Agent déployé"] == "non" and rows["Prévisionniste"]["Succès outils"] is None
    assert rows["Chef"]["Conversations (30 j)"] == 0                      # déployé mais aucune mesure : zéro, pas d'estimation
    assert "non mesurés" in p["non_mesure"] and not any("gain" in k.lower() for r in p["lignes"] for k in r)


def test_ws02_modules_become_available_only_with_a_workforce():
    ws = {"sources": ["c.s.t"], "org_ref": None, "travaux": []}
    no = {m["id"]: m["etat"] for d in WD.dimensions(ws, []).values() for m in d["modules"]}
    assert no["WORK04"] == "a_configurer" and no["MANAGE05"] == "a_configurer" and no["WORK05"] == "disponible"
    linked = [{"plan_id": "P1", "nom": "P1", "lien": "explicite", "workforce": WD.workforce_summary({"spec": {**SPEC, "statut": "brouillon"}})}]
    yes = {m["id"]: m["etat"] for d in WD.dimensions(ws, linked).values() for m in d["modules"]}
    assert yes["WORK04"] == yes["MANAGE05"] == "disponible"
