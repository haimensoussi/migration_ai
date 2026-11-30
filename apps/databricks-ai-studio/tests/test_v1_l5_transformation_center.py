"""V1 L5 : Transformation Center 4 onglets, portes séquentielles, Business Skills, Find Skills, réel / hypothèse,
partage d'artefacts ; parcours A de bout en bout (portes VR01 à VR06) sur un plan du domaine Gares."""
from pathlib import Path

import pytest

from backend import business_skills as BS
from backend import decisions as DC
from backend import hakim
from backend import provenance as PV
from backend import transformation_center as TC
from backend import write_classes as WC
from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from backend.runtime.artifacts import ArtifactStore
from tools.catalog import BUILTIN_TOOLS

ROOT = Path(__file__).resolve().parents[1]
T = lambda n: f"dataops_dev.ai_studio.{n}"  # noqa: E731
DONE = [{"libelle": x, "statut": "fait"} for x in ("a", "b", "c", "d")]
PLAN = {"plan_id": "P-GARES", "name": "Gares", "owner": "owner@sncf.fr"}


def _data(*ddl):
    db = MemoryDatabase()
    db.load_script("\n".join((ROOT / f"database/{f}").read_text(encoding="utf-8") for f in ddl))
    db.grant("app", "dataops_dev.ai_studio.*")
    return InMemoryDataProvider(db, "app")


@pytest.fixture
def center():
    return DC.DecisionCenter(_data("decision_schema.sql"), T)


def test_exactly_four_tabs_and_gates():
    assert [t["label"] for t in TC.TABS] == ["Connexions & Découverte", "Domaines & Opportunités",
                                             "Skills & Architecture EIA", "Validation & Déploiement"]
    assert [vr for t in TC.TABS for vr, *_ in t["gates"]] == ["VR01", "VR02", "VR03", "VR04", "VR05", "VR06"]
    assert sorted(s for t in TC.TABS for s in t["steps"]) == [1, 2, 3, 4, 5, 6, 7]


def test_sequential_validation_tc2(center):
    st = TC.tab_states(DONE, TC.gate_statuses(center, "P-GARES"))
    assert st[0]["portes"][0]["soumission_possible"] and not st[1]["portes"][0]["soumission_possible"]
    assert st[1]["portes"][0]["raison"] == "onglet précédent non validé"
    with pytest.raises(ValueError, match="TC2"):
        TC.submit_gate(center, PLAN, st, "VR02", "owner@sncf.fr")
    with pytest.raises(PermissionError):
        TC.submit_gate(center, PLAN, st, "VR01", "autre@sncf.fr")
    todo = TC.tab_states([{"statut": "a_faire"}] * 4, {})
    assert todo[0]["portes"][0]["raison"] == "travail de l'onglet non commencé"


def test_parcours_a_gares_end_to_end(center):
    """Parcours A : chaque porte soumise par le propriétaire puis décidée dans le Centre, dans l'ordre."""
    for vr in ("VR01", "VR02", "VR03", "VR04", "VR05", "VR06"):
        st = TC.tab_states(DONE, TC.gate_statuses(center, "P-GARES"))
        d = TC.submit_gate(center, PLAN, st, vr, "owner@sncf.fr", fiche={"preuves": ["data_gares_de_voyageurs"]})
        assert d["kind"] == vr and d["origin"] == "Transformation Center"
        if d["second_regard"]:
            with pytest.raises(DataPermissionError):
                center.decide(d["decision_id"], "owner@sncf.fr", "validee", may_validate=True)
            center.decide(d["decision_id"], "dataoffice@sncf.fr", "validee", "ok", may_validate=True)
        else:
            center.decide(d["decision_id"], "owner@sncf.fr", "validee", "ok")
    final = TC.tab_states(DONE, TC.gate_statuses(center, "P-GARES"))
    assert all(t["valide"] for t in final)
    assert {r["kind"] for r in center.history()} == {"VR01", "VR02", "VR03", "VR04", "VR05", "VR06"}
    assert [vr for t in TC.TABS for vr, _, _, sr in t["gates"] if sr] == ["VR02", "VR05", "VR06"]
    assert center.inbox("owner@sncf.fr") == []                       # portes validées : rien à exécuter


def test_refused_gate_can_be_resubmitted(center):
    st = TC.tab_states(DONE, {})
    d = TC.submit_gate(center, PLAN, st, "VR01", "owner@sncf.fr")
    center.decide(d["decision_id"], "owner@sncf.fr", "refusee", "périmètre trop large")
    st = TC.tab_states(DONE, TC.gate_statuses(center, "P-GARES"))
    assert st[0]["portes"][0]["statut"] == "refusee" and st[0]["portes"][0]["soumission_possible"]
    assert TC.submit_gate(center, PLAN, st, "VR01", "owner@sncf.fr")["decision_id"] != d["decision_id"]


def test_business_skills_view_hides_tools_and_status():
    avail = {t.tool_id for t in BUILTIN_TOOLS}
    metier = BS.business_view(avail, "metier")
    assert len(metier) == 9 and all("outils" not in r for r in metier) and {r["validation"] for r in metier} == {"à valider"}
    assert "outils" in BS.business_view(avail, "technique")[0]
    sk = {s.skill_id: s for s in BS.SKILLS}
    assert BS.status(sk["SK01"], avail) == "existant" and BS.status(sk["SK05"], avail) == "manquant"
    assert BS.status(sk["SK01"], {"list_tables"}) == "partiel" and BS.status(sk["SK03"], set()) == "manquant"


def test_find_skills_reuse_adapt_create():
    specs = list(BUILTIN_TOOLS)
    r = BS.find_skills("Cartographier le réseau de gares", specs)
    assert r["decision_proposee"] == "reutiliser" and r["candidats"][0]["id"] == "SK03"
    a = BS.find_skills("Analyser la fréquentation", specs)
    assert a["decision_proposee"] == "adapter" and a["candidats"][0]["id"] == "SK02"
    c = BS.find_skills("Optimiser les achats de traverses", specs)
    assert c["decision_proposee"] == "creer" and "VR04" in c["validation"]
    assert c["provenance"]["nature"] == "mixte"
    ag = BS.find_skills("Cartographier les gares", specs, agents=[{"agent_id": "x", "name": "Cartographe des gares",
                                                                   "description": "carte réseau", "status": "publie"}])
    assert any(x["source"] == "Agent" for x in ag["candidats"])


def test_provenance_labels():
    assert PV.label(["t1"], [])["nature"] == "reel" and PV.label([], ["h"])["nature"] == "hypothese"
    assert PV.label(["t"], ["h"])["libelle"] == "Réel + hypothèses" and PV.label()["nature"] == "inconnu"
    d = PV.for_discovery({"tables": [{"full_name": "c.s.gares"}], "links": [{"from": "a", "to": "b"}]})
    assert d["nature"] == "mixte" and d["sources"] == ["c.s.gares"]
    assert PV.for_item({"status": "propose", "evidence": {}, "payload": {}})["nature"] == "hypothese"
    assert PV.badge(d).startswith(":orange")


def test_artifact_sharing_visibility():
    s = ArtifactStore(_data("artifact_schema.sql"), T)
    a = s.share(kind="decouverte", title="Découverte Gares", owner="a@sncf.fr", payload={"tables": ["t"]},
                workspace_key="domain:gares", nature="reel", source_ref="plan:P")
    s.share(kind="rapport", title="Privé", owner="a@sncf.fr", payload={}, visibility="prive")
    s.share(kind="carte", title="Public", owner="c@sncf.fr", payload={}, visibility="entreprise")
    assert a["ref"].startswith("art://A-")
    assert {x["title"] for x in s.list("b@sncf.fr", ["domain:gares"])} == {"Découverte Gares", "Public"}
    assert {x["title"] for x in s.list("b@sncf.fr", ["domain:pte"])} == {"Public"}
    assert len(s.list("a@sncf.fr", [])) == 3
    assert s.get(a["ref"], "b@sncf.fr", ["domain:gares"])["payload"] == {"tables": ["t"]}
    with pytest.raises(DataPermissionError):
        s.get(a["ref"], "b@sncf.fr", ["domain:pte"])
    with pytest.raises(ProviderConfigError):
        s.share(kind="decouverte", title="x", owner="a", payload={"x": "y" * 50000}, workspace_key="w")
    with pytest.raises(ProviderConfigError):
        s.share(kind="decouverte", title="x", owner="a", payload={}, visibility="workspace")


def test_hakim_tools_and_wiring():
    by = {t.tool_id: t for t in hakim.TOOLS}
    assert by["transformation_center_etat"].read_only and by["rechercher_skills"].read_only
    assert by["soumettre_porte"].requires_confirmation and WC.EXPLICIT["soumettre_porte"] == "M1"
    assert "transformation_center_etat" in hakim.config("m").tool_ids
    v = (ROOT / "views/transformation.py").read_text(encoding="utf-8")
    assert "TCU.header(tc_states[0]" in v and "t3 = t4 = t_mesh" in v and "TCU.skills_section" in v
    nav = (ROOT / "ui/navigation.py").read_text(encoding="utf-8")
    assert '"views/business_skills.py", "Business Skills"' in nav
    ui = (ROOT / "ui/transformation_center_ui.py").read_text(encoding="utf-8")
    assert "icon=" not in ui and "switch_page(\"views/decisions.py\")" in ui
