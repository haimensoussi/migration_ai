"""V1 L8 : Agent Builder (Workspace, collections, classes), Marketplace (Skills, Team Blueprints, agents, outils,
Sector Packs, réutilisation tracée), contrat Sector Pack testé par un pack factice (FB46)."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend import agent_extensions as AX
from backend import marketplace as MK
from backend import sector_packs as SP
from backend.packs.demo_pack import PACK, DemoPack
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from tools.catalog import BUILTIN_TOOLS

ROOT = Path(__file__).resolve().parents[1]
T = lambda n: f"dataops_dev.ai_studio.{n}"  # noqa: E731
AG = [{"agent_id": "a1", "name": "Analyste des équipements", "description": "exploration données KPI anomalies",
       "status": "publie", "tool_ids": ["execute_sql"], "owner": "o@sncf.fr"},
      {"agent_id": "a2", "name": "Rapporteur", "description": "synthèse rapport", "status": "publie", "tool_ids": []},
      {"agent_id": "a3", "name": "Brouillon", "description": "x", "status": "brouillon", "tool_ids": []}]


def _data():
    db = MemoryDatabase()
    db.load_script((ROOT / "database/marketplace_schema.sql").read_text(encoding="utf-8"))
    db.grant("app", "dataops_dev.ai_studio.*")
    return InMemoryDataProvider(db, "app")


@pytest.fixture(autouse=True)
def _clean():
    SP.REGISTRY.packs.clear()
    yield
    SP.REGISTRY.packs.clear()


def test_demo_pack_respects_contract():
    assert isinstance(PACK, SP.SectorPack) and SP.validate(PACK) == []
    SP.register(PACK)
    assert [p.manifest.pack_id for p in SP.packs()] == ["demo_pack"]
    c = SP.contributions("blueprints")
    assert c[0]["pack_id"] == "demo_pack" and c[0]["validation"] == "à valider"
    with pytest.raises(ValueError):
        SP.contributions("code")


def test_contract_rejects_bad_packs():
    class Bad(DemoPack):
        manifest = SP.PackManifest(pack_id="X!", name="", version="1", sector="", contract="2.0")

        def kpis(self):
            return [{"id": "k", "seuil": 95, "statut": "officiel"}, {"id": "k"}]

        def skills(self):
            return [{"id": "s", "run": lambda: 1}]

        def glossaire(self):
            raise RuntimeError("panne")
    errs = " ".join(SP.validate(Bad()))
    for frag in ("pack_id", "version", "incompatible", "name et sector", "kpis : identifiants", "seuil",
                 "aucun code exécutable", "glossaire : erreur"):
        assert frag in errs, frag
    assert SP.validate(object())[0].startswith("Le pack n'implémente pas")
    with pytest.raises(ValueError, match="refusé"):
        SP.register(Bad())
    assert SP.packs() == []


def test_marketplace_catalog_kinds_and_search():
    SP.register(PACK)
    saved = [{"ref": "art://A-1", "title": "Modèle — Gares", "owner": "o@sncf.fr",
              "payload": {"nom": "Modèle — Gares", "mission": "gares", "roles": [{"role": "Analyste", "outils": []}],
                          "statut": "à valider"}}]
    items = MK.catalog(AG, BUILTIN_TOOLS, saved)
    kinds = {i["kind"] for i in items}
    assert kinds == {"skill", "blueprint", "agent", "outil", "pack"}
    assert {i["id"] for i in items if i["kind"] == "agent"} == {"a1", "a2"}
    ids = {i["id"] for i in items if i["kind"] == "blueprint"}
    assert {"tpl:equipe_surveillance", "art://A-1", "pack:demo_pack:demo_equipe_suivi"} <= ids
    assert any(i["id"] == "pack:demo_pack:demo_suivi_equipements" for i in items if i["kind"] == "skill")
    assert all(i["validation"] == "à valider" for i in items if i["kind"] in ("skill", "blueprint", "pack"))
    assert MK.search(items, "suivi factice", "blueprint")[0]["id"] == "pack:demo_pack:demo_equipe_suivi"
    assert MK.search(items, "", "pack")[0]["contenus"]["kpis"] == 1


def test_blueprint_reuse_three_sources():
    SP.register(PACK)
    d = MK.blueprint_draft("pack:demo_pack:demo_equipe_suivi", AG, owner="o@sncf.fr")
    assert d.mode == "modele" and d.team["members"] == ["a1", "a2"] and d.source.startswith("Sector Pack")
    assert d.roles["a1"] == "Analyste des équipements"
    t = MK.blueprint_draft("tpl:equipe_surveillance", AG)
    assert t.mode == "modele"
    saved = [{"ref": "art://A-1", "title": "Modèle", "payload": {"nom": "Modèle", "roles": [{"role": "Rapporteur",
                                                                                         "outils": []}]}}]
    s = MK.blueprint_draft("art://A-1", AG, saved)
    assert s.team["members"] == ["a2"]
    with pytest.raises(KeyError):
        MK.blueprint_draft("art://A-X", AG, saved)


def test_reuse_log_counts():
    r = MK.ReuseLog(_data(), T)
    r.record("blueprint", "tpl:x", "a@sncf.fr", "domain:gares")
    r.record("blueprint", "tpl:x", "b@sncf.fr")
    r.record("skill", "SK01", "a@sncf.fr")
    assert r.counts() == {("blueprint", "tpl:x"): 2, ("skill", "SK01"): 1}
    with pytest.raises(ValueError):
        r.record("inconnu", "x", "a")


def test_agent_extensions_and_classes():
    x = AX.AgentExtensions(_data(), T)
    assert x.get("a1") == {"agent_id": "a1", "workspace_key": "", "collections": []}
    x.save("a1", "domain:gares", ["C-2", "C-1", "C-1"], "o@sncf.fr", ["C-1", "C-2"], ["domain:gares"])
    assert x.get("a1")["collections"] == ["C-1", "C-2"] and x.all()["a1"]["workspace_key"] == "domain:gares"
    x.save("a1", "", [], "o@sncf.fr", [], [])
    assert x.get("a1")["collections"] == [] and len(x.all()) == 1
    with pytest.raises(PermissionError, match="Workspace"):
        x.save("a1", "domain:pte", [], "o@sncf.fr", [], ["domain:gares"])
    with pytest.raises(PermissionError, match="Collections"):
        x.save("a1", "", ["C-9"], "o@sncf.fr", ["C-1"], [])
    specs = {t.tool_id: t for t in BUILTIN_TOOLS}
    rows = AX.classes(["execute_sql", "run_job", "agent:a2", "inconnu"], specs)
    assert [r["classe"] for r in rows] == ["L", "M3", "L", "M3"]
    assert AX.summary(rows)["validation_humaine"] and AX.summary([])["classe_max"] == "L"


def test_ui_wiring():
    m = (ROOT / "views/marketplace.py").read_text(encoding="utf-8")
    assert '"Business Skills", "Team Blueprints", "Sector Packs"' in m and 'reuse_log().record("blueprint"' in m
    a = (ROOT / "views/agent_builder.py").read_text(encoding="utf-8")
    assert "agent_extensions().save(" in a and "AX.classes(" in a and "Collections documentaires" in a
    s = (ROOT / "ui/state.py").read_text(encoding="utf-8")
    assert "AI_STUDIO_DEMO_PACK" in s and "def saved_blueprints" in s
