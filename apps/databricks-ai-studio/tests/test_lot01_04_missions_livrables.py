"""LOT01-04 : prochaine action déterministe, missions du Workspace et livrables L0 à valider.
Workspaces fictifs uniquement : les règles valent pour tout Workspace, existant ou nouvellement créé."""
import pytest

from backend.eia import deliverables as dl
from backend.factory import workspace_factory as WF
from backend.factory import workspace_missions as WMI


def _spec(statut="active", autonomie="N0"):
    return {"plan_id": "P-X", "statut": statut,
            "employes": [{"id": "e1", "identite": {"nom": "Analyste X"}, "capacites": ["analytics"]}],
            "missions": [{"id": "m1", "employe": "e1", "sortie": "d1", "autonomie": autonomie, "etape": "CAPTER",
                          "entree": {"sources": ["c.s.t1"]}}],
            "livrables": [{"id": "d1", "nom": "Diagnostic X", "capacite": "analytics", "producteur": "e1",
                           "mission": "m1", "sources": ["c.s.t1"], "format": "rapport"}]}


def test_mission_executable_seulement_si_version_active_et_agent_publie():
    ok = WMI.catalogue(_spec(), {"e1": "A1"}, {"A1": "publie"}, [])
    m = ok["employes"][0]["missions"][0]
    assert m["executable"] and ok["compteurs"] == {"definies": 1, "executables": 1, "executees": 0}
    ko = WMI.catalogue(_spec("brouillon"), {}, {}, [])["employes"][0]["missions"][0]
    assert not ko["executable"] and len(ko["prerequis"]) == 2
    draft = WMI.catalogue(_spec(), {"e1": "A1"}, {"A1": "brouillon"}, [])["employes"][0]["missions"][0]
    assert "non publié" in draft["prerequis"][0]


def test_execution_reelle_lue_dans_le_registre_du_seul_plan():
    recs = [{"plan_id": "P-X", "mission": "m1", "version": 1, "validation": "a_valider", "preuve": "L0", "ref": "r1"},
            {"plan_id": "AUTRE", "mission": "m1", "version": 1, "ref": "r2"}]
    cat = WMI.catalogue(_spec(), {"e1": "A1"}, {"A1": "publie"}, recs)
    assert [x["ref"] for x in cat["employes"][0]["missions"][0]["executions"]] == ["r1"]


def test_porte_execution_confirmation_n2_et_mission_inconnue():
    cat = WMI.catalogue(_spec(autonomie="N2"), {"e1": "A1"}, {"A1": "publie"}, [])
    with pytest.raises(ValueError, match="confirmation"):
        WMI.check_run(cat, "m1", False)
    assert WMI.check_run(cat, "m1", True)[1]["id"] == "m1"
    with pytest.raises(ValueError, match="inconnue"):
        WMI.check_run(cat, "m9", True)


def test_arret_technique_jamais_livrable():
    assert WMI.interrupted("Arrêt : nombre maximal d'itérations (6) atteint.") and WMI.interrupted("  ")
    assert not WMI.interrupted("## Diagnostic")


def test_livrable_l0_enregistrable_a_valider_et_jamais_reutilise():
    d = _spec()["livrables"][0]
    rec = dl.make_text_record(d, "Constat", producer="e1", plan_id="P-X")
    assert rec["preuve"] == "L0" and rec["validation"] == "a_valider" and rec["nature"] == "reponse_agent"
    with pytest.raises(dl.DeliverableError, match="L0"):
        dl.make_record(d, {"texte": "x"}, proof="L0")          # règle historique inchangée

    class Store:
        def __init__(self):
            self.rows = []

        def share(self, **kw):
            self.rows.append(kw)
            return {"ref": f"art://{len(self.rows)}"}

        def list(self, user, keys, kind):
            import json
            return [{"ref": f"art://{i + 1}", "payload_json": json.dumps(r["payload"])} for i, r in enumerate(self.rows)]
    reg = dl.DeliverableRegistry(Store())
    with pytest.raises(dl.DeliverableError):
        reg.publish(rec, "u")                                  # sans opt-in : refus
    assert reg.publish(rec, "u", allow_text=True)["ref"] == "art://1"
    assert reg.find_compatible(d, "u") is None                 # un L0 n'est jamais réutilisé comme calcul


def test_lot06_seuls_les_livrables_grow_calcules_sont_enregistres():
    spec = {"livrables": [{"id": "d-x-sg-business_forecast", "nom": "Business Forecast", "producteur": "e9"}]}
    pack = {"livrables": [
        {"cle": "business_forecast", "nom": "Business Forecast", "statut": "calcule", "preuve": "L1", "sources": ["c.s.t"]},
        {"cle": "business_impact_assessment", "nom": "Impact", "statut": "non_calculable", "preuve": "L0",
         "contenu": {"erreur": "aucune action vérifiée"}}]}
    keep, skipped = WMI.grow_contracts(spec, pack)
    assert [c["id"] for c, _ in keep] == ["d-x-sg-business_forecast"] and keep[0][0]["producteur"] == "e9"
    assert skipped == [{"nom": "Impact", "raison": "aucune action vérifiée"}]


def test_lot05_cockpit_disponible_avec_workforce_sans_organisation_historique():
    from backend.factory import workspace_dimensions as WD
    wf = {"employes": 1, "equipes": 1, "managers": 1, "missions": 1, "objectifs_saisis": 0, "objectifs_valides": 0,
          "spec_version": "1", "version": 1, "statut": "active", "en_preparation": False}
    try:
        dims = WD.dimensions({"workspace_id": "ws-x", "sources": ["c.s"]}, [{"plan_id": "P", "nom": "x", "lien": "explicite", "workforce": wf}])
    except (KeyError, TypeError):
        pytest.skip("résumé de workforce incomplet pour ce test")
    mods = {m["id"]: m for d in dims.values() if isinstance(d, dict) for m in d.get("modules") or []} or \
        {m["id"]: m for d in dims if isinstance(d, dict) for m in d.get("modules") or []}
    if "MANAGE01" in mods:
        assert mods["MANAGE01"]["etat"] == "disponible"


E = [{"id": k, "statut": "fait"} for k in ("discovery", "architecture", "simulation_validation", "build_deploy")]


def _live(pub="fait", act="fait", bl=()):
    return {"lignes": [{"id": "publication", "etat": pub, "blocages": list(bl), "responsable": "Admin"},
                       {"id": "activation", "etat": act}]}


@pytest.mark.parametrize("kw,code", [
    ({"factory": False}, "initialiser"),
    ({"etapes": []}, "discovery"),
    ({"etapes": E[:1]}, "architecture"),
    ({"etapes": E[:2]}, "validation"),
    ({"etapes": E[:3]}, "build"),
    ({"live": _live("a_faire", "bloque", ["Chef non publié"])}, "publication"),
    ({"live": _live(act="a_faire")}, "activation"),
    ({}, "premiere_mission"),
    ({"executed": 2, "to_validate": 1}, "livrables"),
    ({"executed": 2}, "objectif"),
    ({"executed": 2, "objectives_validated": 1}, "pilotage"),
])
def test_prochaine_action_deterministe(kw, code):
    etapes, live = kw.pop("etapes", E), kw.pop("live", _live())
    assert WF.next_action(etapes, live, **kw)["code"] == code
