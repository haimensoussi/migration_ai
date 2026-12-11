"""V1.1 I1 (L01, L05, L06, L19) — Capability Framework, templates, manifeste, Factory Engine, mutualisation."""
import os

import pytest

from backend.factory import manifest as M
from backend.factory import templates as T
from backend.factory.assets import Asset, AssetRegistry, parse_ref
from backend.factory.capabilities import RESERVED, CapabilityManifest, CapabilityRegistry, MenuEntry, validate
from backend.factory.engine import ActivationRefused, FactoryEngine, FactoryError, GenerationRequest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWNER = {"workspace_owner"}
DEMO = [("Finance Intelligence", "Finance", ["Améliorer la rentabilité", "Maîtriser les budgets"], ["Grand livre"]),
        ("HR Intelligence", "RH", ["Réduire le turnover", "Anticiper les compétences"], ["Effectifs"]),
        ("Project Intelligence", "Projets", ["Tenir les délais", "Maîtriser les coûts projet"], ["Portefeuille projets"]),
        ("SNCF Network Intelligence", "Réseau", ["Améliorer la régularité", "Réduire les incidents"], ["Circulations"])]


def demo_cap(version="1.0.0", **kw):
    """Capacité FICTIVE de test (DEMO_CAPABILITY) — ne représente ni Enterprise Twin ni Physical Intelligence."""
    base = dict(cap_id="DEMO_CAPABILITY", name="Capacité de démonstration", version=version,
                description="Capacité fictive de test d'extensibilité",
                menus=(MenuEntry("Démo capacité", T.BUSINESS),), assets=("tool:demo_tool@latest",),
                events_out=("demo.done",), requires=("WS17",))
    base.update(kw)
    return CapabilityManifest(**base)


@pytest.fixture
def eng():
    e = FactoryEngine()
    e.assets.publish(Asset("tool", "demo_tool", "1.0.0", "Outil de démo"))
    e.assets.publish(Asset("skill", "kpi_analysis", "1.0.0", "Analyse KPI"))
    return e


def make(e, i=0, **kw):
    n, d, o, s = DEMO[i]
    return e.generate(GenerationRequest(n, d, o, s, owner="alice", synthetic=True, **kw))


# -- L05 templates ------------------------------------------------------------------------------------------------
def test_template_has_20_standard_components_in_3_spaces():
    t = T.get("generic")
    assert t.version == "1.4.0" and t.ids() == [f"WS{i:02d}" for i in range(1, 21)]
    assert {c.space for c in t.components} == {T.COMMON, T.MAKER, T.BUSINESS}
    names = [c.name for c in t.components]
    for n in ("Accueil", "HAKIM", "Maker Studio", "Business Portal", "EIA Factory", "Agent Mesh", "Gouvernance"):
        assert n in names


def test_template_pages_reuse_existing_v1_views():
    # Streamlit retire le 10/12/2026 : l'identifiant de page « views/....py » doit avoir sa route React
    from react_poc.api import navigation as NAV
    for c in T.COMPONENTS:
        if c.page:
            assert NAV.page_target(c.page, c.name).get("route"), c.page


def test_template_register_requires_mandatory_components():
    with pytest.raises(ValueError):
        T.register(T.WorkspaceTemplate("generic", "9.9.9", T.COMPONENTS[:5]))
    assert "generic@9.9.9" not in T.TEMPLATES


# -- L05 manifeste --------------------------------------------------------------------------------------------------
def test_manifest_validation_and_diff():
    m = M.WorkspaceManifest("ws-x", "Finance Intelligence", "Finance", ("A",), components=("WS01",))
    assert M.validate(m, ["WS01"]) == []
    assert "au moins un objectif" in " ".join(M.validate(M.WorkspaceManifest("w", "Nom ok", "D", ()), []))
    n = m.evolve(config={"seuil": "5"}, capabilities={"X": "1.0.0"})
    d = M.diff(m, n)
    assert n.revision == 2 and d["config"]["ajoutes"] == ["seuil"] and d["capabilities"]["ajoutes"] == ["X"]
    assert m.fingerprint() != n.fingerprint() and m.fingerprint() == m.evolve().fingerprint()


# -- Capability Framework -------------------------------------------------------------------------------------------
def test_reserved_future_capabilities_are_not_activable():
    reg = CapabilityRegistry()
    ids = {r.cap_id: r.target_version for r in RESERVED}
    assert ids == {"ENT_TWIN": "V3", "GROWTH_STRATEGY": "V3", "PHYSICAL_CORE": "V4", "TWIN_SYNC": "V5"}
    with pytest.raises(PermissionError):
        reg.publish(CapabilityManifest("ENT_TWIN", "Faux twin", "1.0.0"))
    assert all(r.menus == () and r.assets == () for r in RESERVED)       # aucune fonctionnalité V3-V5


def test_capability_manifest_validation():
    assert validate(demo_cap()) == []
    assert validate(demo_cap(cap_id="bad")) and validate(demo_cap(version="1.0"))
    assert validate(demo_cap(requires=("DEMO_CAPABILITY",)))


def test_publish_is_idempotent_and_versioned():
    reg = CapabilityRegistry()
    reg.publish(demo_cap())
    reg.publish(demo_cap())
    with pytest.raises(ValueError):
        reg.publish(demo_cap(name="Autre contenu"))
    reg.publish(demo_cap("1.1.0"))
    assert reg.get("DEMO_CAPABILITY").version == "1.1.0" and reg.get("DEMO_CAPABILITY", "1.0.0")


# -- L06 Factory Engine ---------------------------------------------------------------------------------------------
def test_generate_four_demo_workspaces_deterministic_without_llm(eng):
    ids = []
    for i in range(4):
        m, created = make(eng, i, assets=["skill:kpi_analysis@latest"])
        assert created and len(m.components) == 20 and m.synthetic and m.org_ref == ""
        ids.append(m.workspace_id)
    assert len(set(ids)) == 4 and eng.llm_calls == 0
    again, created = make(eng, 0, assets=["skill:kpi_analysis@latest"])
    assert not created and again.workspace_id == ids[0] and again.revision == 1          # idempotent


def test_generate_refuses_name_conflict_and_unknown_asset(eng):
    make(eng, 0)
    with pytest.raises(FactoryError):
        eng.generate(GenerationRequest("Finance Intelligence", "Autre", ["X"]))
    with pytest.raises(KeyError):
        eng.generate(GenerationRequest("Nouveau WS", "D", ["X"], assets=["tool:absent@latest"]))
    assert len(eng.store.manifests) == 1


def test_manifest_contains_no_business_org_and_no_data(eng):
    m, _ = make(eng, 0)
    d = m.to_dict()
    assert "agents" not in d and "teams" not in d
    assert tuple(d["sources"]) == ("Grand livre",) and d["org_ref"] == ""


# -- Scénario d'extensibilité (étapes 1-14, sans HAKIM réel : branché en I3) ----------------------------------------
def test_extensibility_scenario_with_demo_capability(eng):
    fin, _ = make(eng, 0)
    hr, _ = make(eng, 1)
    eng.set_org_ref(fin.workspace_id, "org:finance@1")                     # organisation publiée (EIA, I4)
    before = eng.get(fin.workspace_id)
    hr_before = eng.get(hr.workspace_id).fingerprint()
    eng.caps.publish(demo_cap())                                           # 3. enregistrement
    assert eng.check(fin.workspace_id, "DEMO_CAPABILITY", OWNER) == []     # 4. compatibilité
    prop = [p for p in eng.context(fin.workspace_id, OWNER)["proposables"]]
    assert [p["cap_id"] for p in prop] == ["DEMO_CAPABILITY"]              # 5. proposable par HAKIM
    with pytest.raises(FactoryError):
        eng.activate(fin.workspace_id, "DEMO_CAPABILITY", OWNER, approved_by="")   # 6. validation obligatoire
    act = eng.activate(fin.workspace_id, "DEMO_CAPABILITY", OWNER, approved_by="alice")  # 7.
    labels = [e["label"] for e in eng.navigation(fin.workspace_id)[T.BUSINESS]]
    assert "Démo capacité" in labels                                       # 8. menus générés
    assert eng.context(fin.workspace_id, OWNER)["capabilities"] == {"DEMO_CAPABILITY": "1.0.0"}  # 9.
    assert act.workspace_id == before.workspace_id                         # 10. pas de recréation, conservation
    for k in ("objectives", "sources", "org_ref", "config", "components", "name", "domain"):
        assert getattr(act, k) == getattr(before, k), k
    eng.caps.publish(demo_cap("1.1.0"))                                    # 11. mise à niveau
    up = eng.upgrade(fin.workspace_id, "DEMO_CAPABILITY", "1.1.0", OWNER, "alice")
    assert up.caps()["DEMO_CAPABILITY"] == "1.1.0" and up.org_ref == "org:finance@1"
    down = eng.deactivate(fin.workspace_id, "DEMO_CAPABILITY", "alice")    # 12. désactivation
    assert down.caps() == {} and "tool:demo_tool@latest" not in down.assets
    assert "Démo capacité" not in [e["label"] for e in eng.navigation(fin.workspace_id)[T.BUSINESS]]
    back = eng.rollback(fin.workspace_id, "test")                          # 13. rollback
    assert back.caps()["DEMO_CAPABILITY"] == "1.1.0"
    assert eng.get(hr.workspace_id).fingerprint() == hr_before             # 14. autres Workspaces intacts


def test_activation_refused_missing_dependency_and_permission(eng):
    fin, _ = make(eng, 0)
    eng.caps.publish(demo_cap(cap_id="DEMO_CHILD", requires=("DEMO_CAPABILITY>=1.0.0",), menus=()))
    with pytest.raises(ActivationRefused) as e:
        eng.activate(fin.workspace_id, "DEMO_CHILD", OWNER, "alice")
    assert "dépendance DEMO_CAPABILITY non active" in e.value.reasons
    eng.caps.publish(demo_cap(permissions=("domain_admin",)))
    with pytest.raises(ActivationRefused) as e:
        eng.activate(fin.workspace_id, "DEMO_CAPABILITY", {"business_user"}, "alice")
    assert any("permission manquante" in r for r in e.value.reasons)
    assert eng.get(fin.workspace_id).caps() == {}


def test_activation_refused_reserved_and_dependents_block_deactivation(eng):
    fin, _ = make(eng, 0)
    assert "réservée" in " ".join(eng.check(fin.workspace_id, "PHYSICAL_CORE", OWNER))
    eng.caps.publish(demo_cap())
    eng.caps.publish(demo_cap(cap_id="DEMO_CHILD", requires=("DEMO_CAPABILITY",), menus=()))
    eng.activate(fin.workspace_id, "DEMO_CAPABILITY", OWNER, "alice")
    eng.activate(fin.workspace_id, "DEMO_CHILD", OWNER, "alice")
    with pytest.raises(ActivationRefused):
        eng.deactivate(fin.workspace_id, "DEMO_CAPABILITY", "alice")


def test_failed_verification_triggers_automatic_rollback(eng):
    fin, _ = make(eng, 0)
    eng.caps.publish(demo_cap())
    with pytest.raises(FactoryError, match="rollback"):
        eng.activate(fin.workspace_id, "DEMO_CAPABILITY", OWNER, "alice", verify=lambda m: ["contrôle simulé KO"])
    assert eng.get(fin.workspace_id) == fin and eng.store.journal[-1][2] == "rollback"


def test_activation_is_idempotent(eng):
    fin, _ = make(eng, 0)
    eng.caps.publish(demo_cap())
    a = eng.activate(fin.workspace_id, "DEMO_CAPABILITY", OWNER, "alice")
    b = eng.activate(fin.workspace_id, "DEMO_CAPABILITY", OWNER, "alice")
    assert a == b


def test_archived_workspace_cannot_activate(eng):
    fin, _ = make(eng, 0)
    eng.store.save(fin.evolve(status="archive"), "archive")
    eng.caps.publish(demo_cap())
    assert "Workspace archivé" in eng.check(fin.workspace_id, "DEMO_CAPABILITY", OWNER)


# -- L19 mutualisation ----------------------------------------------------------------------------------------------
def test_asset_published_once_visible_everywhere_without_copy(eng):
    ws = [make(eng, i, assets=["skill:kpi_analysis@latest"])[0] for i in range(4)]
    assert eng.assets.users("skill", "kpi_analysis") == {w.workspace_id for w in ws}
    eng.assets.publish(Asset("skill", "kpi_analysis", "1.1.0", "Analyse KPI v1.1"))
    for w in ws:
        assert eng.assets.resolve(w.assets[0]).version == "1.1.0"           # nouvelle version visible partout
        assert eng.get(w.workspace_id).assets == ("skill:kpi_analysis@latest",)  # référence, pas de copie
    assert eng.assets.count() == 3


def test_asset_pinned_version_and_invalid_refs():
    reg = AssetRegistry()
    reg.publish(Asset("model", "forecast", "1.0.0", "Prévision"))
    reg.publish(Asset("model", "forecast", "2.0.0", "Prévision v2"))
    assert reg.resolve("model:forecast@1.0.0").version == "1.0.0"
    with pytest.raises(ValueError):
        parse_ref("Model forecast")
    with pytest.raises(ValueError):
        reg.publish(Asset("model", "forecast", "1.0.0", "contenu modifié"))
