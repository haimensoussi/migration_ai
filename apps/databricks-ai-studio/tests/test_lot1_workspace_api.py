"""Lot 1 : Workspace et Business Portal (F25 F26 F31 F34-F37), cockpit de domaine et prevision (F39 F43).
Services reels du Core (Factory, AG10, liaison, droits) ; seuls la decouverte SQL et le registre persistant sont simules."""
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from backend.eia_factory import OrgRegistry  # noqa: E402
from backend.factory import portal_ops as PO  # noqa: E402
from backend.factory.service import build_service  # noqa: E402
from backend.security import UserIdentity  # noqa: E402
from react_poc.api import host as H  # noqa: E402
from react_poc.api import main as M  # noqa: E402
from react_poc.api import migration_routes as MR  # noqa: E402

USER, OTHER = "dev@test.local", "autre@sncf.fr"
SRC = "dataops_dev.ai_studio.data_sales_orders\ndataops_dev.ai_studio.data_products"


def discover(tables):
    cols = [{"nom": "id", "type": "string"}, {"nom": "created_at", "type": "date"}, {"nom": "status", "type": "string"}]
    disc = {"tables": [{"table": t, "lignes": 10, "colonnes": cols} for t in tables], "liens_probables": []}
    return disc, [{"id": "nb_" + t.split(".")[-1], "table": t, "previsible": True} for t in tables]


class Kpis:
    def __init__(self, fail=False):
        self.rows, self.fail = {}, fail

    def register(self, wid, org, actor):
        if self.fail:
            raise RuntimeError("table absente")
        for k in org.get("kpi_candidats") or []:
            self.rows[(wid, k["id"])] = {"kpi_id": k["id"], "label": k.get("label") or k["id"], "status": "a_valider"}
        return len(self.rows)

    def list(self, wid):
        return [r for (w, _), r in sorted(self.rows.items()) if w == wid]


@pytest.fixture
def world(monkeypatch):
    svc, reg, kpis = build_service(None), OrgRegistry(), Kpis()
    sess = H.UserSession("k", None, None, UserIdentity(email=USER, mode="developpement"))
    sess.is_admin = lambda: False
    monkeypatch.setattr(H, "session_for", lambda headers: sess)
    monkeypatch.setattr(H, "factory_service", lambda: svc)
    monkeypatch.setattr(H, "org_registry", lambda: reg)
    monkeypatch.setattr(H, "kpi_registry", lambda: kpis)
    monkeypatch.setattr(M, "_user_discovery", lambda s: discover)
    return TestClient(M.app), svc, sess, kpis


def _workspace(svc, owner=USER, sources=SRC):
    p = PO.propose_create(svc, owner, set(), "Finance Test", "Finance", "Suivre le CA; Marges", sources)
    PO.decide(svc, p.proposal_id, owner, set(), True)
    return svc.find("Finance Test").workspace_id


def test_portal_before_organisation(world):
    c, svc, _, _ = world
    wid = _workspace(svc)
    p = c.get(f"/api/workspaces/{wid}/portal").json()
    assert p["objectifs"] == ["Suivre le CA", "Marges"]                                   # F34
    assert any(a["niveau"] == "info" and "Organisation non g" in a["message"] for a in p["alertes"])   # F35
    assert p["kpis"] == [] and p["agents"] == [] and p["registre"] == {"lignes": [], "erreur": ""}
    assert p["organisation"] == {"org_ref": None, "connue": False} and len(p["sources"]) == 2
    assert c.get("/api/workspaces/inconnu/portal").status_code == 404


def test_generate_link_then_portal_and_registry(world):
    c, svc, sess, kpis = world
    wid = _workspace(svc)
    assert c.post(f"/api/workspaces/{wid}/org/link").status_code == 400          # rien a lier avant generation
    g = c.post(f"/api/workspaces/{wid}/org/generate")
    assert g.status_code == 200, g.text
    prev = g.json()
    assert prev["agents"] > 0 and prev["equipes"] > 0 and prev["mesh"]["nodes"]
    assert svc.find("Finance Test").org_ref in (None, "")                          # apercu : aucune ecriture
    r = c.post(f"/api/workspaces/{wid}/org/link")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["lie"] and body["org_ref"] and body["registre_ok"]                 # F25
    assert "wf_org_preview" not in sess.values
    p = c.get(f"/api/workspaces/{wid}/portal").json()
    assert p["organisation"] == {"org_ref": body["org_ref"], "connue": True}
    model = PO.business_portal(svc, wid, H.org_registry().find(body["org_ref"]))
    assert p["kpis"] == model["kpis"] and p["agents"] == model["agents"] and p["agents"]   # F36 F37 : meme modele
    assert [x["kpi_id"] for x in p["registre"]["lignes"]] == sorted(x["kpi_id"] for x in kpis.list(wid))   # F26
    assert p["registre"]["lignes"] and all(x["status"] == "a_valider" for x in p["registre"]["lignes"])


def test_link_rights_and_registry_failure_is_reported(world, monkeypatch):
    from backend.factory import workspace_members as WM
    c, svc, sess, _ = world
    wid = _workspace(svc, owner=OTHER)
    assert c.post(f"/api/workspaces/{wid}/org/generate").status_code == 404     # phase 3 E : non-membre, invisible
    m = svc.find(wid)
    svc.engine.store.save(m.evolve(config=WM.with_member(m, USER, "lecteur")), "membre_ajout", f"{USER} : Lecteur")
    assert c.post(f"/api/workspaces/{wid}/org/generate").status_code == 200     # membre lecteur : aperçu en lecture
    r = c.post(f"/api/workspaces/{wid}/org/link")
    assert r.status_code == 403 and "propri" in r.json()["detail"]                # ni proprietaire ni admin
    sess.is_admin = lambda: True
    monkeypatch.setattr(H, "kpi_registry", lambda: Kpis(fail=True))
    r = c.post(f"/api/workspaces/{wid}/org/link")
    assert r.status_code == 200 and r.json()["lie"] and not r.json()["registre_ok"]  # liaison acquise, echec signale
    assert "Registre des KPI non mis" in r.json()["message"]


def test_generate_without_sources_is_refused(world):
    c, svc, _, _ = world
    wid = _workspace(svc, sources="")
    r = c.post(f"/api/workspaces/{wid}/org/generate")
    assert r.status_code == 400 and "Aucune source" in r.json()["detail"]


def test_mesh_layers_filter(world):
    c, svc, _, _ = world
    wid = _workspace(svc)
    c.post(f"/api/workspaces/{wid}/org/generate")
    c.post(f"/api/workspaces/{wid}/org/link")
    types = lambda q: {n["type"] for n in c.get(f"/api/workspaces/{wid}/mesh{q}").json()["nodes"]}  # noqa: E731
    assert "agent" in types("") and "outil" not in types("")                     # defaut : managers + agents
    assert "agent" not in types("?couches=")                                      # managers seuls
    assert M._layers("outils") == ("managers", "agents", "outils")                # les outils impliquent les agents
    assert c.get(f"/api/workspaces/{wid}/mesh?couches=pilotes").status_code == 400


class _Cache:
    def __init__(self):
        self.store, self.hits, self.misses = {"x": 1}, 2, 3


def test_domain_cockpit_uses_core_with_horizon(world, monkeypatch):
    from backend import cockpit as CP
    c, _, sess, _ = world
    seen, cache = {}, _Cache()
    monkeypatch.setattr(MR, "_team", lambda s, t: ("cfg-" + (t or "T1"), None, ["T1", "T2"]))
    sess.sql_result_cache = lambda: cache

    def fake(cfg, source, today, horizon):
        seen.update(cfg=cfg, horizon=horizon, source=type(source).__name__)
        return {"equipe": "T1", "nom": "Finance", "kpis": [], "alertes": 0, "critiques": 0, "statut_seuils": "\u00e0 valider"}
    monkeypatch.setattr(CP, "cockpit", fake)
    r = c.get("/api/eia/cockpit?team=T2&horizon=5").json()
    assert seen == {"cfg": "cfg-T2", "horizon": 5, "source": "SqlKpiSource"}       # F43 F39
    assert r["equipes"] == ["T1", "T2"] and r["statut_seuils"] == "\u00e0 valider" and r["cache"] == {"reutilises": 2, "lus": 3}
    assert cache.store == {"x": 1}
    c.get("/api/eia/cockpit?refresh=true")
    assert cache.store == {}                                                        # Rafraichir vide le cache
    assert c.get("/api/eia/cockpit?horizon=7").status_code == 400
