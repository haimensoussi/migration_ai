"""Chat interactif : périmètre déterministe des missions (Workspace fictif), outil de présentation, suite de discussion."""
from types import SimpleNamespace

from react_poc.api import chat_missions as CM
from tools.mission_ui_tools import show_missions


def _m(mid, etape, executable=True, executions=(), livrable="Livrable", autonomie="N1"):
    return {"id": mid, "etape": etape, "autonomie": autonomie, "executable": executable, "prerequis": [] if executable else ["x"],
            "livrable": {"nom": livrable} if livrable else None, "objectif": "obj", "executions": list(executions),
            "sources": [], "confirmation_requise": autonomie in ("N2", "N3")}


CAT = {"version_active": True, "employes": [
    {"id": "chef", "nom": "Chef", "agent": "a-chef", "missions": [_m("m0", "COORDONNER", livrable="Plan d'équipe")]},
    {"id": "e1", "nom": "Analyste", "agent": "a-1", "missions": [
        _m("m1", "CAPTER", executions=[{"validation": "a_valider"}], livrable="Diagnostic"),
        _m("m2", "COMPRENDRE", livrable=None)]},
    {"id": "e2", "nom": "Prévisionniste", "agent": "a-2", "missions": [
        _m("m3", "PRÉDIRE", executable=False, livrable="Prévision"), _m("m4", "ARBITRER", livrable="Reco")]},
    {"id": "e3", "nom": "Hors équipe", "agent": "a-3", "missions": [_m("m5", "EXÉCUTER", autonomie="N3", livrable="Plan")]},
]}


def test_perimetre_superviseur_employe_workspace_et_absent():
    eq = CM.scope(CAT, "a-chef", ["a-1", "a-2"])
    assert eq["perimetre"] == "equipe" and {m["id"] for m in eq["missions"]} == {"m0", "m1", "m2", "m3", "m4"}
    assert CM.scope(CAT, "a-1")["perimetre"] == "employe" and [m["id"] for m in CM.scope(CAT, "a-1")["missions"]] == ["m1", "m2"]
    assert CM.scope(CAT, None)["compteurs"] == {"definies": 6, "executables": 5, "executees": 1}
    assert CM.scope(CAT, "inconnu") is None


def test_titres_metier_statuts_et_ordre_du_cycle():
    v = CM.scope(CAT, None)
    by = {m["id"]: m for m in v["missions"]}
    assert by["m1"]["titre"] == "Diagnostic" and by["m2"]["titre"] == "obj"          # livrable, sinon objectif
    assert (by["m1"]["statut"], by["m3"]["statut"], by["m4"]["statut"]) == ("a_valider", "non_executable", "a_lancer")
    assert [m["etape"] for m in v["missions"]][:2] == ["COORDONNER", "CAPTER"]
    assert by["m5"]["confirmation_requise"] and by["m5"]["employe"]["agent"] == "a-3"


def test_affichage_compact_une_mission_executable_par_employe():
    v = CM.scope(CAT, None)
    assert v["principales"] == ["m0", "m1", "m4", "m5"]                              # m3 non exécutable écartée


def test_prochaines_missions_deterministes():
    ms = CM.scope(CAT, None)["missions"]
    assert CM.suivantes(ms, "m1") == ["m2", "m4", "m5"]                              # m3 non exécutable exclue
    assert CM.suivantes(ms, "m5") == [] and CM.suivantes(ms, "absente") == []


def test_outil_de_presentation_sans_donnees():
    out = show_missions(None)
    assert out["_ui_bloc"] == {"type": "missions"} and "registre" in out["message"]


def test_suite_de_discussion_amorcee():
    sess = SimpleNamespace(values={})
    CM.seed_followup(sess, "a-1", "consigne", "réponse")
    s = sess.values["chat:a-1"][1]
    assert [m["role"] for m in s["history"]] == ["user", "assistant"] and s["pending"] is None and s["conv"]
