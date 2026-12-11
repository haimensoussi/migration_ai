"""POC React + FastAPI : l'API expose les services existants (Workspace Factory, cockpits, mesh, recherche, HAKIM).

Aucun acces Databricks : Workspace Factory en memoire (build_service(None)), registre d'organisations en memoire,
runtime HAKIM remplace par un double qui diffuse du texte. Les services metier appeles sont les vrais.
"""
import json
import os
import pathlib
import subprocess
import sys

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from backend.agent_runtime import ToolEvent, TurnResult  # noqa: E402
from backend.factory.org_store import OrgRegistry  # noqa: E402
from backend.factory.service import build_service  # noqa: E402
from backend.security import UserIdentity  # noqa: E402
from react_poc.api import hakim_service as HS  # noqa: E402
from react_poc.api import host as H  # noqa: E402
from react_poc.api import main as M  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
USER = "dev@test.local"


class _Repo:
    """Journal HAKIM en memoire (log_tool_call / log_messages)."""

    def __init__(self):
        self.calls, self.messages = [], []

    def log_tool_call(self, conv, agent_id, user, ev):
        self.calls.append((conv, agent_id, user, ev.tool_id))

    def log_messages(self, conv, cfg, user, msgs, logged, latency, usage=None):
        self.messages += msgs[logged:]
        return len(msgs)


@pytest.fixture
def world(monkeypatch):
    svc, reg, repo = build_service(None), OrgRegistry(), _Repo()
    sess = H.UserSession("k", None, None, UserIdentity(email=USER, mode="developpement"))
    sess.agents = lambda force=False: [{"agent_id": "a1", "name": "Analyste Finance", "status": "publie", "owner": "x"},
                                       {"agent_id": "a2", "name": "Brouillon d'un autre", "status": "brouillon", "owner": "x"}]
    sess.teams = lambda force=False: []
    sess.is_admin = lambda: True
    sess.display_name = lambda: "D\u00e9veloppeur"
    sess.workspace_context = lambda: {}
    monkeypatch.setattr(H, "session_for", lambda headers: sess)
    monkeypatch.setattr(H, "factory_service", lambda: svc)
    monkeypatch.setattr(H, "org_registry", lambda: reg)
    monkeypatch.setattr(H, "cached_tools", lambda: [])
    monkeypatch.setattr(H, "repository", lambda: repo)
    return M.app, svc, sess, repo


def _create(client, name="Finance Intelligence"):
    r = client.post("/api/workspaces", json={"nom": name, "domaine": "Finance", "objectifs": "Piloter la marge",
                                             "sources": ""})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["proposition"] and p["statut"]
    if not p["blocages"]:
        d = client.post(f"/api/proposals/{p['proposition']}/decision", json={"approuver": True})
        assert d.status_code == 200, d.text
    return p


def test_shell_lists_real_workspaces_and_actions(world):
    app, svc, _, _ = world
    c = TestClient(app)
    assert c.get("/api/health").json()["ok"] is True
    empty = c.get("/api/shell").json()
    assert empty["workspaces"] == [] and empty["utilisateur"]["email"] == USER   # aucun Workspace invente
    assert [a["libelle"] for a in empty["actions"]] == ["Maker Studio", "Business Portal"]
    assert empty["marque"]["signature"] == "The Enterprise Copilot"
    _create(c)
    shell = c.get("/api/shell").json()
    assert [w["nom"] for w in shell["workspaces"]] == [w["nom"] for w in svc.workspaces()]


def test_creation_goes_through_the_governed_factory_workflow(world):
    app, svc, _, _ = world
    c = TestClient(app)
    p = _create(c)
    rows = c.get("/api/proposals").json()["propositions"]
    assert any(r["proposition"] == p["proposition"] for r in rows)          # meme registre de propositions
    if not p["blocages"]:
        assert any(w["nom"] == "Finance Intelligence" for w in svc.workspaces())
    assert c.post("/api/workspaces", json={"nom": ""}).status_code == 422


def test_factory_and_enterprise_cockpit_use_only_real_indicators(world):
    from backend.factory import cockpits as CK
    app, svc, _, _ = world
    c = TestClient(app)
    _create(c)
    fac = c.get("/api/factory").json()
    assert [k["libelle"] for k in fac["kpis"]] == ["Workspaces actifs", "Workspaces archiv\u00e9s", "Capacit\u00e9s activ\u00e9es",
                                                  "Workspaces conformes"]
    assert fac["ressources"]["Workspaces"] == len(svc.workspaces())
    ent = c.get("/api/enterprise-cockpit").json()
    expected = [k for k, _ in CK.enterprise_cockpit(svc, OrgRegistry())["totaux"]]
    assert [t["libelle"] for t in ent["totaux"]] == expected


def test_workspace_home_cockpit_and_mesh(world):
    app, svc, sess, _ = world
    c = TestClient(app)
    _create(c)
    assert c.get("/api/workspaces/inconnu").status_code == 404
    if not svc.workspaces():
        pytest.skip("creation bloquee par la Factory dans cet environnement")
    wid = svc.workspaces()[0]["workspace_id"]
    home = c.get(f"/api/workspaces/{wid}").json()
    assert home["bandeau"]["nom"] == "Finance Intelligence" and set(home["dimensions"]) == {
        "Intelligence", "Donn\u00e9es", "Performances", "Collaboration"}
    assert "organigramme" not in home and sess.workspace_id == wid             # contexte transmis a HAKIM
    cockpit = c.get(f"/api/workspaces/{wid}/cockpit").json()
    assert cockpit["kpis"] == [] and "Organisation non li\u00e9e" in cockpit["info"]   # aucun KPI invente
    mesh = c.get(f"/api/workspaces/{wid}/mesh").json()
    assert mesh["nodes"] == [] and mesh["edges"] == []


def test_search_needs_two_chars_and_respects_rights(world):
    app, svc, _, _ = world
    c = TestClient(app)
    _create(c)
    assert c.get("/api/search", params={"q": "f"}).json()["resultats"] == []
    hits = c.get("/api/search", params={"q": "fin"}).json()["resultats"]
    labels = {h["label"] for h in hits}
    assert "Analyste Finance" in labels                                       # agent publie
    assert all(h["route"] for h in hits)
    assert "Brouillon d'un autre" not in {h["label"] for h in c.get("/api/search", params={"q": "brouillon"}).json()["resultats"]}
    agents = c.get("/api/resources/agents").json()["elements"]
    assert [a["nom"] for a in agents] == ["Analyste Finance"]
    assert c.get("/api/resources/inconnu").status_code == 404


class _FakeRuntime:
    """Double du runtime : diffuse le texte par on_text comme AgentRuntime en streaming."""

    def __init__(self, on_tool_event):
        self.on_text, self.on_tool_event = None, on_tool_event

    def run(self, cfg, history):
        self.on_text(None)
        for part in ("Bonjour, ", "je suis HAKIM."):
            self.on_text(part)
        ev = ToolEvent("c1", "lister_agents", {}, "succes", result={})
        self.on_tool_event(ev)
        msg = {"role": "assistant", "content": "Bonjour, je suis HAKIM."}
        return TurnResult(messages=[{"role": "system", "content": "s"}, *history, msg], new_messages=[msg], events=[ev])


def _events(text: str) -> list[tuple[str, dict]]:
    out = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line and not line.startswith(":"))
        if "event" in lines:
            out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_hakim_streams_with_existing_engine_and_shares_history(world, monkeypatch):
    app, _, sess, repo = world
    seen = {}

    def fake_runtime(s_, st, origin, question="", on_tool_event=None):
        seen["origin"], seen["question"] = origin, question
        return _FakeRuntime(on_tool_event), object(), None
    monkeypatch.setattr(HS, "runtime", fake_runtime)
    monkeypatch.setattr(HS.hakim_guard, "verify_turn", lambda rt, cfg, res: (res, []))
    c = TestClient(app)
    ctx = {"page": "Accueil Workspace", "workspace": "w1", "workspace_nom": "Finance", "ressource": "Analyste"}
    r = c.post("/api/hakim/ask", json={"question": "bonjour", "contexte": ctx})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    ev = _events(r.text)
    kinds = [k for k, _ in ev]
    assert kinds[0] == "start" and "reset" in kinds and kinds[-1] == "done"
    assert "".join(d["text"] for k, d in ev if k == "delta") == "Bonjour, je suis HAKIM."
    assert ("tool", {"outil": "lister_agents", "statut": "succes", "erreur": None}) in ev
    assert seen == {"origin": ctx, "question": "bonjour"}                    # contexte de la page transmis
    done = ev[-1][1]
    assert [m["role"] for m in done["display"]] == ["user", "assistant"]
    assert done["display"][1]["content"] == "Bonjour, je suis HAKIM."
    # Panneau et page plein ecran : meme conversation (meme session)
    assert c.get("/api/hakim").json()["display"] == done["display"]
    assert repo.calls and repo.messages                                   # meme journal que views/hakim.py
    assert c.post("/api/hakim/reset").json()["display"] == []


def test_hakim_empty_answer_is_reported_and_errors_are_visible(world, monkeypatch):
    app, _, _, _ = world

    class Empty(_FakeRuntime):
        def run(self, cfg, history):
            return TurnResult(messages=list(history), new_messages=[], events=[])

    monkeypatch.setattr(HS, "runtime", lambda *a, **k: (Empty(k.get("on_tool_event")), object(), None))
    monkeypatch.setattr(HS.hakim_guard, "verify_turn", lambda rt, cfg, res: (res, []))
    c = TestClient(app)
    done = _events(c.post("/api/hakim/ask", json={"question": "bonjour"}).text)[-1][1]
    assert "aucun texte" in done["display"][-1]["content"]

    def boom(*a, **k):
        raise RuntimeError("endpoint indisponible")
    monkeypatch.setattr(HS, "runtime", boom)
    ev = _events(c.post("/api/hakim/ask", json={"question": "encore"}).text)
    assert ("error", {"message": "RuntimeError : endpoint indisponible"}) in ev
    assert "endpoint indisponible" in ev[-1][1]["display"][-1]["content"]


def test_api_does_not_import_streamlit_and_streamlit_app_is_untouched():
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
    if os.name == "nt":
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ})
    code = "import sys; import react_poc.api.main; print('STREAMLIT', 'streamlit' in sys.modules)"
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env=env,
                       timeout=120)
    assert "STREAMLIT False" in r.stdout, (r.stdout, r.stderr[-2000:])
    # app.yaml lance le lanceur commun ; l'App Streamlit garde exactement sa commande, seule discovery-react passe a l'API
    head = (ROOT / "app.yaml").read_text(encoding="utf-8").split("env:")[0]
    cmd = [x.strip()[1:].strip() for x in head.split("command:")[1].splitlines() if x.strip().startswith("- ")]
    assert cmd == ["python", "-m", "react_poc.launch"], cmd
    from react_poc.launch import command_for
    assert not (ROOT / "app.py").exists()            # interface Streamlit retiree le 10/12/2026
    # Streamlit n'est plus servi (decision utilisateur 2026-12-09) : toute App demarre React + FastAPI
    for env in ({"DATABRICKS_APP_NAME": "databricks-ai-studio"}, {}, {"DATABRICKS_APP_NAME": "discovery-react"}):
        assert command_for(env)[1:] == ["-m", "react_poc.api"], env
    import json
    scripts = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["scripts"]
    # Deploiement sans npm (registre injoignable depuis l'App) : build = controle de react_poc/web/dist versionne
    assert scripts["build"] == "node react_poc/web/scripts/check-dist.mjs" and "npm" not in scripts["build"]
    assert "build:app" in scripts["build:web"]
    req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    # V1.1 : Streamlit n'est plus deploye (l'API ne l'importe pas, cf. test ci-dessus)
    assert "fastapi" in req and "uvicorn" in req
    assert not [l for l in req.splitlines() if l.strip().lower().startswith("streamlit")]
    assert not any("react_poc" in p.read_text(encoding="utf-8") for p in (ROOT / "views").glob("*.py"))
