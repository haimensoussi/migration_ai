"""EIA Factory L02 : Dynamic Business Skills, Deliverables Registry, routage minimal."""
import datetime as dt
import importlib.util
import json
import pathlib

import pytest

from backend import llm_calls
from backend import sector_packs as SP
from backend.eia import deliverables as dl
from backend.eia import mesh_architect as ma
from backend.eia import org_designer as od
from backend.eia import skills_engine as se
from backend.eia import workforce_routing as wr
from backend.eia import workforce_spec as ws
from backend.packs.demo_skills import PACK as DEMO_SKILLS
from backend.packs.demo_vocabulary import PACK as VOCAB
from backend.runtime.artifacts import ArtifactStore
from tools.catalog import BUILTIN_TOOLS

_spec = importlib.util.spec_from_file_location("t_mesh2", pathlib.Path(__file__).with_name("test_eia_mesh.py"))
t_mesh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t_mesh)
KNOWN = {t.tool_id for t in BUILTIN_TOOLS}


class FakeData:
    def __init__(self):
        self.rows = {}

    def upsert(self, table, rows, keys):
        for r in rows:
            self.rows[r[keys[0]]] = dict(r)

    def query(self, statement, params=None):
        rows = list(self.rows.values())
        if params and "a" in params:
            rows = [r for r in rows if r["artifact_id"] == params["a"]]
        return {"rows": sorted(rows, key=lambda r: r["created_at"], reverse=True)}


@pytest.fixture(autouse=True)
def vocab():
    SP.register(VOCAB)
    yield
    SP.unregister(VOCAB.manifest.pack_id)
    SP.unregister(DEMO_SKILLS.manifest.pack_id)


def _spec_of(builder=None):
    d, c = (builder or t_mesh.sales)()
    m = ma.propose_mesh(d, c, "Horizon")
    a = ma.design_eia(m)
    return a, ws.build(plan_id="p1", discovery=d, mesh=m, eia=a)


def _store():
    return ArtifactStore(FakeData(), lambda n: f"c.s.{n}")


def test_skill_compute_points_to_existing_functions():
    assert se.check_compute() == []
    assert callable(se.resolve_compute("forecast"))


def test_mission_graph_is_acyclic():
    for b in (t_mesh.sales, t_mesh.enterprise):
        _, s = _spec_of(b)
        g = {m["id"]: set(m["dependances"]) for m in s["missions"]}
        state = {}

        def visit(n):
            assert state.get(n) != 1, f"cycle via {n}"
            if state.get(n) == 2:
                return
            state[n] = 1
            for p in g.get(n, ()):
                visit(p)
            state[n] = 2
        for n in g:
            visit(n)


def test_equip_gives_valid_tested_skills_shared_per_capability_and_domain():
    _, s = _spec_of()
    s2, skills, journal = se.equip(s, known_tools=KNOWN)
    assert ws.validate(s2, KNOWN) == [] and skills
    assert all(se.validate_skill(x, KNOWN) == [] and x["statut"] == "a_valider" for x in skills)
    assert all(j["test"] for j in journal) and {j["decision"] for j in journal} == {"deduite"}   # sans modèle
    assert len({x["skill_id"] for x in skills}) == len(skills)                                   # Produce Once
    assert all(e["skills"] for e in s2["employes"])
    assert all(m["skills"] for m in s2["missions"])


def test_skill_files_are_declarative():
    _, s = _spec_of()
    _, skills, _ = se.equip(s, known_tools=KNOWN)
    f = se.to_files(skills[0])
    assert set(f) == {"SKILL.md", "config.yaml", "rules.yaml"} and f["SKILL.md"].startswith("# ")
    yaml = pytest.importorskip("yaml")
    for x in skills:
        ff = se.to_files(x)
        assert yaml.safe_load(ff["config.yaml"])["skill_id"] == x["skill_id"]
        assert yaml.safe_load(ff["rules.yaml"])["criteres_qualite"]


def test_validation_refuses_unknown_tools_compute_and_unvalidated_thresholds():
    s = se.make_skill(nom="x", capacite="analytics", domaine="D", expertise="e", criteres_qualite=["q"],
                      outils=["outil_fictif"], compute=["calcul_fictif"], regles=["Seuil de 15 % sur la marge"])
    errs = se.validate_skill(s, KNOWN)
    assert any("Outil inconnu" in e for e in errs) and any("SkillCompute" in e for e in errs)
    assert any("à valider" in e for e in errs)
    with pytest.raises(se.SkillError):
        se.SkillRegistry(_store()).publish(s, "a@x")


def test_registry_reuses_published_skill_and_keeps_latest_version():
    _, s = _spec_of()
    _, skills, _ = se.equip(s, known_tools=KNOWN)
    reg = se.SkillRegistry(_store())
    sk = skills[0]
    reg.publish(sk, "a@x")
    reg.publish({**sk, "version": "1.1.0"}, "a@x")
    got = reg.skills("b@x")
    assert [x["version"] for x in got if x["skill_id"] == sk["skill_id"]] == ["1.1.0"]
    _, _, journal = se.equip(s, reg.skills("b@x"), KNOWN)
    assert any(j["decision"] == "reutilisee" and j["skill"] == f"{sk['skill_id']}@1.1.0" for j in journal)


def test_model_generation_is_structured_and_traced(monkeypatch):
    seen = {}

    def fake(llm, model, msgs, schema, **kw):
        seen["schema"] = schema
        return {"nom": "Analyse générée", "description": "d", "expertise": "Expertise générée", "instructions": ["i"],
                "methodologie": ["m"], "regles": ["r (à valider)"], "contraintes": [], "criteres_qualite": ["q"],
                "livrables": ["rapport"]}
    monkeypatch.setattr(llm_calls, "call_structured", fake)
    s, how = se.resolve("analytics", "Ventes", {"tables": ["c.s.t"]}, llm=object(), model="m")
    assert how == "generee" and s["origine"] == "generee" and s["skill_md"]["expertise"] == "Expertise générée"
    assert seen["schema"] is se.SKILL_SCHEMA and se.validate_skill(s, KNOWN) == []

    def boom(*a, **k):
        raise RuntimeError("indisponible")
    monkeypatch.setattr(llm_calls, "call_structured", boom)
    s2, how2 = se.resolve("analytics", "Ventes", {}, llm=object(), model="m")
    assert how2 == "deduite" and s2["origine"] == "deduite"


def test_demo_skills_are_an_optional_pack():
    assert all(x["_source"] != "pack:demo_skills_gares" for x in se.catalogue())
    assert SP.validate(DEMO_SKILLS) == []
    SP.register(DEMO_SKILLS)
    assert len([x for x in se.catalogue() if x["_source"] == "pack:demo_skills_gares"]) == 9


def test_skills_are_injected_in_agent_instructions():
    a, s = _spec_of()
    s2, skills, _ = se.equip(s, known_tools=KNOWN)
    e2 = se.apply_to_eia(a, s2, skills)
    k = next(iter(e2["agents"]))
    text = od.instructions(e2["agents"][k], e2)
    assert "## Business Skills" in text and e2["agents"][k]["skills"][0].split("@")[0] in text
    assert "## Business Skills" not in od.instructions(a["agents"][k], a)          # comportement inchangé sans Skills


def test_routing_uses_minimal_workforce():
    _, s = _spec_of()
    simple = wr.route("Quel est le CA du mois ?", s)
    assert simple["mode"] == "direct" and len(simple["employes"]) == 1 and simple["appels_modele_routage"] == 0
    fc = wr.route("Prévois les ventes des six prochains mois", s)
    assert [e[:4] for e in fc["employes"]] == ["ag02", "ag01"] and fc["vagues"][0][0].startswith("ag01")
    marge = wr.route("Comment augmenter notre marge ?", s)
    assert sorted(e[:4] for e in marge["employes"]) == ["ag01", "ag02", "ag03"]
    strat = wr.route("Construis une stratégie de croissance", s)
    assert strat["employes"][0].startswith("chef-") and strat["limites"]
    no_pred = {**s, "employes": [e for e in s["employes"] if e["template"] != "AG02"]}
    none = wr.route("Prévois les ventes", no_pred)                   # aucun porteur : signalé, jamais inventé
    assert none["mode"] == "aucun" and none["capacites_sans_porteur"] == ["prediction"]


def test_deliverables_registry_produce_once_use_everywhere():
    _, s = _spec_of()
    c = s["livrables"][0]
    reg = dl.DeliverableRegistry(_store())
    t0 = dt.datetime(2026, 12, 10, 8, 0, 0)
    with pytest.raises(dl.DeliverableError):
        dl.make_record(c, {"texte": "x"}, proof="L0")
    rec = dl.make_record(c, {"lignes": 12, "kpi": 1.5}, proof="L1", now=t0, valid_hours=24)
    art = reg.publish(rec, "a@x", "ws1")
    hit = reg.find_compatible(c, "b@x", ["ws1"], now=t0 + dt.timedelta(hours=2))
    assert hit and hit["ref"] == art["ref"] and hit["preuve"] == "L1"
    assert reg.find_compatible(c, "b@x", ["ws1"], now=t0 + dt.timedelta(hours=30)) is None       # expiré
    assert reg.find_compatible(c, "b@x", ["autre"], now=t0) is None                              # non visible
    assert reg.find_compatible({**c, "sources": ["x.y.z"]}, "b@x", ["ws1"], now=t0) is None       # autre périmètre
    reg.mark_reused(art["ref"], "c@x", "m1", now=t0)
    again = reg.find_compatible(c, "b@x", ["ws1"], now=t0 + dt.timedelta(hours=1))
    assert [r["par"] for r in again["reutilisations"]] == ["c@x"]
    assert json.loads(next(iter(reg.store.data.rows.values()))["payload_json"])["validation"] == "a_valider"
