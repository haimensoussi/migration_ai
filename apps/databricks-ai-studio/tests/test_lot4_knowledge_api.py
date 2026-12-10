"""Lot 4 : Knowledge Center. KnowledgeCenter simule (droits, depot, indexation) ; evaluation.run et access.preset
sont les vrais du Core."""
import base64
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from backend.knowledge import evaluation as KE  # noqa: E402
from backend.security import UserIdentity  # noqa: E402
from react_poc.api import host as H  # noqa: E402
from react_poc.api import main as M  # noqa: E402

USER = "dev@test.local"
B64 = lambda b: base64.b64encode(b).decode()  # noqa: E731


class KC:
    index = ""

    def __init__(self):
        self.calls = []
        self.cols = [{"collection_id": "C1", "name": "Mes docs", "owner": USER, "visibility": "prive", "workspace_key": ""},
                     {"collection_id": "C2", "name": "Lecture", "owner": "x@sncf.fr", "visibility": "entreprise", "workspace_key": ""}]
        self.docs = [{"doc_id": "D1", "collection_id": "C1", "file_name": "a.pdf", "status": "indexe"},
                     {"doc_id": "D2", "collection_id": "C1", "file_name": "b.pdf", "status": "erreur"}]

    def visible(self, user, keys, admin):
        return self.cols

    @staticmethod
    def can_write(c, user, keys, admin=False):
        return admin or c["owner"] == user

    def create_collection(self, *a):
        self.calls.append(("create", a))
        if not a[0].strip():
            raise ValueError("Nom obligatoire.")
        return {"collection_id": "C9", "name": a[0]}

    def documents(self, ids):
        return [d for d in self.docs if d["collection_id"] in ids]

    def upload(self, cid, name, raw, user, keys, admin):
        self.calls.append(("upload", cid, name, raw))
        if name == "bad.exe":
            raise ValueError("Format non pris en charge.")
        return {"doc_id": "D9", "inchange": name == "same.pdf"}

    def index_document(self, did):
        self.calls.append(("index", did))
        return {"status": "indexe", "chunks": 3}

    def delete_document(self, did, user, keys, admin):
        self.calls.append(("delete", did))

    def search(self, q, user, keys, admin, cols=None, k=5, use_rerank=True):
        self.calls.append(("search", q, cols, k, use_rerank))
        return {"resultats": [{"ref": 1, "citation": "a.pdf, p. 2", "collection": "Mes docs", "score": 0.9, "extrait": q, "lien": ""}]}


@pytest.fixture
def world(monkeypatch):
    sess = H.UserSession("k", None, None, UserIdentity(email=USER, mode="developpement"))
    kc, saved, created = KC(), {}, {}
    sess.knowledge_center = lambda: kc
    sess.workspace_keys = lambda: ["WK1"]
    sess.active_workspace = lambda: NS(workspace=NS(key="WK1"))
    sess.refresh_data = lambda: None
    monkeypatch.setattr(H, "session_for", lambda headers: sess)
    monkeypatch.setattr(H, "knowledge_admin", lambda e: False)
    monkeypatch.setattr(H, "evaluation_log", lambda: NS(history=lambda: [{"id": "E0"}], record=lambda *a: "E1"))
    monkeypatch.setattr(H, "agent_extensions", lambda: NS(save=lambda *a: saved.update(a=a)))
    monkeypatch.setattr(H, "repository", lambda: NS(create_agent=lambda meta, cfg, user, st: created.update(meta=meta, cfg=cfg, st=st) or "AG1"))
    monkeypatch.setattr(H, "settings", lambda: NS(default_model="m"))
    return TestClient(M.app), kc, saved, created


def test_overview_and_collection_creation(world):
    c, kc, _, _ = world
    v = c.get("/api/kc").json()
    assert [x["modifiable"] for x in v["collections"]] == [True, False] and v["jeux"] == KE.available_sets()
    assert v["historique"] == [{"id": "E0"}] and "plein texte" in v["moteur"] and ".pdf" in v["formats"]
    assert c.post("/api/kc/collections", json={"name": "N", "visibility": "workspace"}).status_code == 200   # F110
    assert kc.calls[-1] == ("create", ("N", USER, "workspace", "WK1", ""))
    assert c.post("/api/kc/collections", json={"name": "N", "visibility": "public"}).status_code == 400
    assert c.post("/api/kc/collections", json={"name": " "}).status_code == 400                           # regle du Core


def test_upload_index_reindex_delete(world):
    c, kc, _, _ = world
    files = [{"name": "a.pdf", "content_b64": B64(b"%PDF")}, {"name": "same.pdf", "content_b64": B64(b"x")},
             {"name": "bad.exe", "content_b64": B64(b"x")}, {"name": "vide.pdf", "content_b64": ""},
             {"name": "casse.pdf", "content_b64": "!!pas du base64"}]
    r = c.post("/api/kc/collections/C1/upload", json={"files": files}).json()["resultats"]          # F111
    assert [x["statut"] for x in r] == ["indexe", "inchange", "echec", "echec", "echec"]
    assert ("upload", "C1", "a.pdf", b"%PDF") in kc.calls and kc.calls.count(("index", "D9")) == 1
    assert c.post("/api/kc/collections/C2/upload", json={"files": files[:1]}).status_code == 403    # lecture seule
    assert c.post("/api/kc/collections/C7/upload", json={"files": files[:1]}).status_code == 404
    assert c.post("/api/kc/collections/C1/documents/D1/reindex").json()["chunks"] == 3
    assert c.post("/api/kc/collections/C1/documents/D7/reindex").status_code == 404
    assert c.delete("/api/kc/collections/C1/documents/D1").status_code == 200 and kc.calls[-1] == ("delete", "D1")
    assert c.get("/api/kc/collections/C1/documents").json()[0]["doc_id"] == "D1"


def test_search_indexed_and_evaluation(world):
    c, kc, _, _ = world
    assert c.post("/api/kc/search", json={"question": " "}).status_code == 400
    r = c.post("/api/kc/search", json={"question": "q", "collections": ["C1", "C9"], "k": 50, "rerank": False}).json()  # F112
    assert r["resultats"][0]["citation"] == "a.pdf, p. 2" and kc.calls[-1] == ("search", "q", ["C1"], 10, False)
    assert [d["doc_id"] for d in c.get("/api/kc/indexed").json()] == ["D1"]                       # F113
    sets = KE.available_sets()
    assert c.post("/api/kc/evaluate", json={"jeu": "inconnu", "collections": ["C1"]}).status_code == 400
    if sets:                                                                                     # F114
        assert c.post("/api/kc/evaluate", json={"jeu": sets[0], "collections": ["C9"]}).status_code == 400
        e = c.post("/api/kc/evaluate", json={"jeu": sets[0], "collections": ["C1"], "k": 3}).json()
        assert e["evaluation_id"] == "E1" and "metriques" in e and e["metriques"]["k"] == 3


def test_knowledge_agent(world):
    c, _, saved, created = world
    assert c.post("/api/kc/agent", json={"nom": "Doc", "collections": ["C9"]}).status_code == 400
    r = c.post("/api/kc/agent", json={"nom": "Doc", "collections": ["C1", "C2"]}).json()               # F115
    assert r == {"agent_id": "AG1", "nom": "Doc"} and created["st"] == "brouillon"
    assert saved["a"] == ("AG1", "WK1", ["C1", "C2"], USER, ["C1", "C2"], ["WK1"])
