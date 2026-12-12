"""Lot 0 : navigation HAKIM vers React (F09) et registre de couverture fonctionnelle."""
import re
from pathlib import Path

from react_poc.api import navigation as NAV
from tools.hakim_tools import PAGES

ROOT = Path(__file__).resolve().parents[1]
APP_TSX = (ROOT / "react_poc" / "web" / "src" / "App.tsx").read_text(encoding="utf-8")
# menu de l'ancienne application Streamlit (ui/navigation.py, retiree le 10/12/2026), fige ici
OLD_MENU = ['views/accueil.py', 'views/action_center.py', 'views/agent_builder.py', 'views/agent_catalog.py', 'views/agent_mesh.py', 'views/assessment.py', 'views/business_portal.py', 'views/business_skills.py', 'views/chat.py', 'views/cockpit.py', 'views/decisions.py', 'views/equipes.py', 'views/factory_cockpit.py', 'views/factory_home.py', 'views/factory_portal.py', 'views/flux.py', 'views/hakim.py', 'views/hakim_voix.py', 'views/knowledge_center.py', 'views/learning.py', 'views/marketplace.py', 'views/mes_agents.py', 'views/missions.py', 'views/monitoring.py', 'views/notifications.py', 'views/parametres.py', 'views/providers.py', 'views/team_builder.py', 'views/tool_catalog.py', 'views/transformation.py', 'views/validation.py', 'views/workspace_home.py']


def _react_route_exists(route: str) -> bool:
    for pat in re.findall(r'path="([^"]+)"', APP_TSX):
        if pat == "*":
            continue
        rx = "^" + re.sub(r":[a-zA-Z]+", "[^/]+", pat) + "$"
        if re.match(rx, route):
            return True
    return False


def test_every_old_page_has_a_route_or_a_lot():
    assert len(OLD_MENU) == 32            # menu de l'ancienne application (ui/navigation.py), HakimAI Voix compris
    missing = [p for p in OLD_MENU if p not in NAV.PAGE_ROUTES]
    assert missing == []


def test_routes_exist_in_react_app():
    bad = [(p, r) for p, r in NAV.PAGE_ROUTES.items() if isinstance(r, str) and not _react_route_exists(r)]
    assert bad == []


def test_every_hakim_target_resolves():
    for key, (path, title, _) in PAGES.items():
        t = NAV.page_target(path, title)
        assert t["route"] or "lot" in t["detail"], key
    assert NAV.page_target("views/chat.py", "Chat & Test")["route"] == "/chat"          # page Chat (mentions @)
    assert NAV.page_target("views/parametres.py", "Param\u00e8tres") == {
        "route": None, "detail": "Param\u00e8tres : pas encore disponible, livr\u00e9 au lot 8 de V1.1."}
    assert NAV.page_target("views/inconnue.py")["route"] is None


def test_snapshot_adds_route_to_navigation(monkeypatch):
    from react_poc.api import hakim_service as HS
    s = HS.new_state()
    s["display"] = [{"role": "assistant", "content": "Voici", "nav": [
        {"path": "views/flux.py", "title": "Flux Builder", "reason": "r"},
        {"path": "views/hakim_voix.py", "title": "HakimAI Voix", "reason": ""}]}]
    nav = HS.snapshot(s)["display"][0]["nav"]
    assert nav[0]["route"] == "/transform/maker/flux" and nav[0]["reason"] == "r"
    assert nav[1]["route"] is None and "lot 9" in nav[1]["detail"]
    assert "route" not in s["display"][0]["nav"][0]          # l'etat de la conversation n'est pas modifie


# --- Registre de couverture fonctionnelle ---------------------------------------------------------------------------
def test_coverage_registry_matches_the_audit():
    from react_poc.api import coverage_registry as COV
    ids = [f[0] for f in COV.FEATURES]
    assert len(ids) == 132 and len(set(ids)) == 132
    s = COV.summary()
    # bilan : 61 M, 12 P, 59 X ; lot 0 : F09 F13 (P -> M) ; lot 1 : F37 F40 (P -> M), F26 F31 F34 F35 F36 F39 F43 (X -> M)
    # lot 2 : F46 F47 F48 F49 F51 F52 F60 F61 (X -> M)
    # lot 3 : F64-F72 F74 F126-F129 F131 (X -> M), F130 (P -> M)
    # lot 4 : F110-F115 (X -> M)
    # completion 12/12 : 21 X -> M, F16 et F17 X -> P (voir le docstring du registre)
    # F16 -> M (12/12, recette navigateur : liste @ dans HAKIM et la page Chat)
    # partielles completees 12/12 : F12 F24 F76 F95 F102 F103 F104 (P -> M) ; F17 reste P
    assert (s["M"], s["P"], s["X"]) == (131, 1, 0)
    assert (s["stricte"], s["ponderee"]) == (99.2, 99.6)
    assert [i for i, _, _, e, _ in COV.FEATURES if e != COV.M] == ["F17"]
    lot4 = {i for i, _, _, e, lo in COV.FEATURES if lo == 4}
    assert lot4 == {"F110", "F111", "F112", "F113", "F114", "F115"} and all(
        e == COV.M for i, _, _, e, lo in COV.FEATURES if lo == 4)
    lot3 = {i for i, _, _, e, lo in COV.FEATURES if lo == 3}
    assert lot3 == {"F64", "F65", "F66", "F67", "F68", "F69", "F70", "F71", "F72", "F74", "F126", "F127", "F128", "F129", "F130", "F131"}
    assert all(e == COV.M for i, _, _, e, lo in COV.FEATURES if lo == 3)
    lot2 = {i for i, _, _, e, lo in COV.FEATURES if lo == 2}
    assert lot2 == {"F46", "F47", "F48", "F49", "F51", "F52", "F60", "F61"}
    assert all(e == COV.M for i, _, _, e, lo in COV.FEATURES if lo == 2)
    lot1 = {i for i, _, _, e, lo in COV.FEATURES if lo == 1}
    assert lot1 == {"F25", "F26", "F31", "F34", "F35", "F36", "F37", "F39", "F40", "F43"}
    assert all(e == COV.M for i, _, _, e, lo in COV.FEATURES if lo == 1)            # lot 1 entierement livre
    sp = {e["espace"]: (e["total"], e["M"], e["P"], e["X"]) for e in s["espaces"]}
    assert sp == {"Accueil et param\u00e8tres": (4, 4, 0, 0), "HAKIM": (14, 13, 1, 0), "Factory": (10, 10, 0, 0),
                  "Workspace": (12, 12, 0, 0), "RUN": (22, 22, 0, 0), "Transformation et Skills": (18, 18, 0, 0),
                  "Agent Mesh": (3, 3, 0, 0), "Maker Studio": (18, 18, 0, 0), "Team Builder et \u00c9quipes": (14, 14, 0, 0),
                  "Knowledge Center": (7, 7, 0, 0), "Marketplace": (2, 2, 0, 0), "Gouvernance": (8, 8, 0, 0)}
    for i, _, _, etat, lot in COV.FEATURES:            # chaque ecart a son lot ; le lot 0 est livre
        assert (etat == COV.M) or (lot in range(1, 10)), i
        assert lot != 0 or etat == COV.M, i
    assert sum(x["fonctionnalites"] for x in s["restant_par_lot"]) == 1
    assert not {1, 2, 3, 4} & {x["lot"] for x in s["restant_par_lot"]}


def test_coverage_route_and_home():
    import pytest
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from backend.security import UserIdentity
    from react_poc.api import host as H
    from react_poc.api import main as M
    sess = H.UserSession("k", None, None, UserIdentity(email="dev@test.local", mode="developpement"))
    orig = H.session_for
    H.session_for = lambda headers: sess
    try:
        r = TestClient(M.app).get("/api/coverage").json()
    finally:
        H.session_for = orig
    assert r["resume"]["total"] == 132 and len(r["fonctionnalites"]) == 132
    f13 = next(f for f in r["fonctionnalites"] if f["id"] == "F13")
    assert f13["etat"] == "M" and f13["lot"] == 0 and f13["etat_libelle"] == "migr\u00e9e"


# --- Plus aucun renvoi vers Streamlit dans l'interface React ni dans l'API ------------------------------------------
def _strip_comments(src: str) -> str:
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return "\n".join(re.sub(r"(^|\s)//.*$", "", line) for line in src.splitlines())


def test_no_streamlit_in_react_ui():
    web = ROOT / "react_poc" / "web" / "src"
    hits = [p.name for p in list(web.rglob("*.tsx")) + list(web.rglob("*.ts"))
            if re.search(r"streamlit", _strip_comments(p.read_text(encoding="utf-8")), re.I)]
    assert hits == []


def test_no_streamlit_link_in_api():
    api = ROOT / "react_poc" / "api"
    hits = [p.name for p in api.glob("*.py")
            if re.search(r"DISCOVERY_STREAMLIT_URL|streamlit_url\(", p.read_text(encoding="utf-8"))]
    assert hits == []
