"""Phase 3 — E : membres et rôles (visibilité membres + administrateurs, ajout direct, droits du contributeur)."""
import pytest

from backend.factory import manifest as M
from backend.factory import workspace_members as WM
from backend.factory.engine import FactoryStore

OWNER = "owner@sncf.fr"


def ws(owner=OWNER, config=()):
    return M.WorkspaceManifest(workspace_id="ws-x", name="Sales recette", domain="Ventes", objectives=("o",),
                               owner=owner, config=tuple(config))


def test_roles_and_visibility():
    m = ws(config=[("member:c@sncf.fr", "contributeur"), ("member:l@sncf.fr", "lecteur")])
    assert WM.role_of(m, "OWNER@sncf.fr") == WM.OWNER
    assert WM.role_of(m, "c@sncf.fr") == WM.CONTRIB and WM.role_of(m, "l@sncf.fr") == WM.READER
    assert WM.role_of(m, "x@sncf.fr") is None                         # non membre : invisible
    assert WM.role_of(m, "x@sncf.fr", is_admin=True) == WM.ADMIN
    assert WM.visible([m], "x@sncf.fr") == [] and WM.visible([m], "c@sncf.fr") == [m]
    assert WM.role_of(ws(owner=""), "x@sncf.fr") == WM.READER          # démonstration historique sans propriétaire


def test_contributor_rights_exclude_validation_build_activation():
    r = WM.rights(WM.CONTRIB)
    assert r["voir"] and r["proposer"] and r["discovery"] and r["architecture"]
    assert not any(r[a] for a in ("valider", "construire", "activer", "kpi_principal", "gerer_membres", "initialiser"))
    lr = WM.rights(WM.READER)
    assert lr["voir"] and not any(v for k, v in lr.items() if k != "voir")
    assert all(WM.rights(WM.OWNER).values()) and all(WM.rights(WM.ADMIN).values())
    assert not any(WM.rights(None).values())
    assert "Contributeur" in WM.refusal(WM.CONTRIB, "valider")


def test_add_change_remove_member_traced_in_journal():
    store = FactoryStore()
    m = store.save(ws(), "create")
    m = store.save(m.evolve(config=WM.with_member(m, " C@SNCF.fr ", "contributeur")), "membre_ajout", "c@sncf.fr : Contributeur")
    assert WM.members(m) == [{"email": OWNER, "role": WM.OWNER}, {"email": "c@sncf.fr", "role": WM.CONTRIB}]
    m = store.save(m.evolve(config=WM.with_member(m, "c@sncf.fr", "lecteur")), "membre_role")
    assert WM.role_of(m, "c@sncf.fr") == WM.READER and m.revision == 3
    m = store.save(m.evolve(config=WM.without_member(m, "c@sncf.fr")), "membre_retrait")
    assert WM.role_of(m, "c@sncf.fr") is None
    assert [j[2] for j in store.journal] == ["create", "membre_ajout", "membre_role", "membre_retrait"]
    assert len(store.history["ws-x"]) == 3                             # révisions conservées (rien supprimé)


def test_member_rules_refused():
    m = ws()
    with pytest.raises(WM.MemberError, match="invalide"):
        WM.with_member(m, "pas-un-mail", "lecteur")
    with pytest.raises(WM.MemberError, match="Rôle inconnu"):
        WM.with_member(m, "a@sncf.fr", "proprietaire")
    with pytest.raises(WM.MemberError, match="propriétaire"):
        WM.with_member(m, OWNER, "lecteur")
    with pytest.raises(WM.MemberError, match="n'est pas membre"):
        WM.without_member(m, "a@sncf.fr")


@pytest.fixture
def api(monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from backend.factory import portal_ops as PO
    from backend.factory.service import build_service
    from backend.security import UserIdentity
    from react_poc.api import host as H
    from react_poc.api import main as MAIN
    svc = build_service(None)
    sess = H.UserSession("k", None, None, UserIdentity(email="c@sncf.fr", mode="developpement"))
    sess.is_admin = lambda: False
    monkeypatch.setattr(H, "session_for", lambda headers: sess)
    monkeypatch.setattr(H, "factory_service", lambda: svc)
    from backend.eia_factory import OrgRegistry
    reg = OrgRegistry()
    monkeypatch.setattr(H, "org_registry", lambda: reg)
    tc = type("TC", (), {"plan_contexts": lambda self, user, admin: []})()   # aucun moteur technique encore
    monkeypatch.setattr(H, "transformation_service", lambda: tc)
    p = PO.propose_create(svc, OWNER, set(), "Ventes Phase3", "Ventes", "Suivre le CA", "c.s.t")
    PO.decide(svc, p.proposal_id, OWNER, set(), True)
    return TestClient(MAIN.app), svc, sess, svc.find("Ventes Phase3").workspace_id


def _as(sess, email):
    sess.ident = type(sess.ident)(email=email, mode="developpement")
    sess.email = email


def test_api_non_member_404_owner_adds_contributor_cannot_manage(api):
    c, svc, sess, wid = api
    assert c.get(f"/api/workspaces/{wid}/members").status_code == 404          # c@ non membre : invisible
    assert c.get(f"/api/workspaces/{wid}/scope").status_code == 404
    assert c.get("/api/decisions", params={"workspace": wid}).status_code == 404
    assert all(w["workspace_id"] != wid for w in c.get("/api/shell").json()["workspaces"])
    _as(sess, OWNER)
    r = c.post(f"/api/workspaces/{wid}/members", json={"email": "c@sncf.fr", "role": "contributeur"})
    assert r.status_code == 200, r.text
    assert {"email": "c@sncf.fr", "role": "contributeur", "libelle": "Contributeur"} in r.json()["membres"]
    assert any(j[2] == "membre_ajout" and "c@sncf.fr" in j[3] and OWNER in j[3] for j in svc.engine.store.journal)
    _as(sess, "c@sncf.fr")
    v = c.get(f"/api/workspaces/{wid}/members").json()
    assert v["mon_role"] == "contributeur" and v["droits"]["discovery"] and not v["droits"]["valider"]
    assert any(w["workspace_id"] == wid for w in c.get("/api/shell").json()["workspaces"])
    r = c.post(f"/api/workspaces/{wid}/members", json={"email": "x@sncf.fr", "role": "lecteur"})
    assert r.status_code == 403 and "Contributeur" in r.json()["detail"]
    assert c.post(f"/api/workspaces/{wid}/factory/init", json={}).status_code == 403
    _as(sess, OWNER)
    r = c.post(f"/api/workspaces/{wid}/members/remove", json={"email": "c@sncf.fr"})
    assert r.status_code == 200 and all(m["email"] != "c@sncf.fr" for m in r.json()["membres"])
    _as(sess, "c@sncf.fr")
    assert c.get(f"/api/workspaces/{wid}/members").status_code == 404


def test_other_config_entries_untouched():
    m = ws(config=[("theme", "vert")])
    cfg = WM.with_member(m, "a@sncf.fr", "lecteur")
    assert cfg["theme"] == "vert" and WM.members(m.evolve(config=cfg))[1]["email"] == "a@sncf.fr"
