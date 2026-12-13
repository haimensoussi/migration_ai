"""Recette UX (SC01-SC16) : non-regression des parcours. Liens internes vers des routes existantes, modules du
Workspace ouverts dans le bon onglet, acces a la publication et a l'activation, contexte Workspace conserve."""
import re
from pathlib import Path

from backend.factory.workspace_dimensions import dimensions

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "react_poc" / "web" / "src"


def _routes():
    app = (SRC / "App.tsx").read_text(encoding="utf-8")
    return [re.compile("^" + re.sub(r":[A-Za-z]+", "[^/]+", p) + "$")
            for p in re.findall(r'<Route path="([^"]+)"', app) if p != "*"]


def _ok(path, rx):
    path = re.sub(r"\$\{[^}]+\}", "X", path.split("?")[0].split("#")[0])
    return any(r.match(path) for r in rx)


def test_liens_internes_vers_routes_existantes():
    rx = _routes()
    pat = re.compile(r"""(?:to=\{?|navigate\(|href=\{?|route:\s*|to:\s*)[`"']((?:/)[^`"'\s]*)[`"']""")
    bad = []
    for f in list(SRC.rglob("*.tsx")) + list(SRC.rglob("*.ts")):
        for m in pat.finditer(f.read_text(encoding="utf-8")):
            p = m.group(1)
            if not p.startswith("/api") and not _ok(p, rx):
                bad.append((f.name, p))
    assert not bad, bad


def _wf():
    return {"spec_version": "2.0", "version": 1, "statut": "brouillon", "employes": 7, "managers": 1, "equipes": 1,
            "missions": 14, "livrables": 14, "objectifs_saisis": 0, "objectifs_valides": 0, "en_preparation": False}


def _mods(wid="ws-x"):
    plans = [{"plan_id": "P1", "nom": "tech", "lien": "explicite", "workforce": _wf()}]
    d = dimensions({"workspace_id": wid, "sources": ["c.s.t"], "org_ref": None}, plans)
    return {m["id"]: m for dim in d.values() for m in dim["modules"]}


def test_modules_workspace_ouverts_dans_leur_onglet():
    m = _mods()
    assert m["WORK01"]["route"] == m["WORK02"]["route"] == "/workspaces/ws-x?tab=WORK"
    assert m["MANAGE02"]["route"] == m["MANAGE03"]["route"] == "/workspaces/ws-x?tab=MANAGE"
    assert m["BUILD03"]["titre"] == "AI Workforce" and m["BUILD03"]["route"] == "/workspaces/ws-x?tab=BUILD"
    assert all(not (x["route"] or "").startswith("/transform/plans") for x in m.values())   # jamais le plan technique
    rx = _routes()
    assert all(_ok(x["route"], rx) for x in m.values() if x["route"])


def test_modules_hors_workspace_inchanges():
    plans = [{"plan_id": "P1", "nom": "p", "lien": "sources", "workforce": _wf()}]
    d = dimensions({"sources": [], "org_ref": None}, plans)
    m = {x["id"]: x for dim in d.values() for x in dim["modules"]}
    assert m["WORK01"]["route"] == "/transform/plans/P1/workforce" and m["BUILD03"]["route"] == "/transform/eia-factory"


def test_onglet_workspace_suit_le_parametre_tab():
    t = (SRC / "pages" / "WorkspaceHome.tsx").read_text(encoding="utf-8")
    assert "setParams(" in t and 'params.get("tab")' in t
    for mid in ("WORK04", "WORK05", "MANAGE01", "MANAGE05"):
        assert f"{mid}:" in t                                   # module affiche dans l'onglet (plus de carte morte)
    assert 'inWorkspace("/resources/agents"' in t and 'inWorkspace("/resources/teams"' in t


def test_mise_en_service_mene_a_la_publication_et_a_l_activation():
    f = (SRC / "components" / "workspace" / "WorkspaceFactory.tsx").read_text(encoding="utf-8")
    assert "/governance/validation?${ctx}" in f and "Ouvrir Versions et activation" in f
    mp = (SRC / "pages" / "MakerPages.tsx").read_text(encoding="utf-8")
    i = mp.index("export function PublicationValidation")
    assert "<MyTeamsPanel />" in mp[i:i + 6000]                # publication des AI Teams accessible a l'administration
    pp = (SRC / "pages" / "PartialPanels.tsx").read_text(encoding="utf-8")
    assert "Publication bloquée pour vous" in pp and 'setStatus("publie")' in pp   # bouton reserve a l'administrateur


def test_vue_embarquee_ne_renvoie_pas_au_plan_technique():
    a = (SRC / "pages" / "AiWorkforce.tsx").read_text(encoding="utf-8")
    i = a.index("function BuildTab")
    assert "x.prelude ?" in a[i:i + 2500]


def test_ai_factory_mene_aux_workspaces():
    t = (SRC / "pages" / "AiFactory.tsx").read_text(encoding="utf-8")
    assert "?tab=BUILD" in t and "/workspaces/new" in t and "/transform/eia-factory" in t
    tp = (SRC / "pages" / "TeamPages.tsx").read_text(encoding="utf-8")
    assert 'sp.get("tab")' in tp


def test_mise_en_service_expose_les_prerequis_de_publication():
    from backend.factory import workspace_factory as WF
    arch = {"status": "deployee", "deployment": {"agents": [{"agent_id": "a1"}], "equipes": [{"team_id": "t1", "handle": "x"}]},
            "workforce": {"spec": {"statut": "brouillon"}}}
    g = WF.go_live(arch, {"t1": "brouillon"}, owner=True, team_admin=False,
                   blockers={"t1": ["Le chef d'équipe doit être publié."]})
    pub = {r["id"]: r for r in g["lignes"]}["publication"]
    assert pub["blocages"] == ["Le chef d'équipe doit être publié."] and pub["peut_agir"] is False
    assert [r["id"] for r in g["lignes"]] == ["organisation", "brouillons", "publication", "activation"]
    f = (SRC / "components" / "workspace" / "WorkspaceFactory.tsx").read_text(encoding="utf-8")
    assert "/resources/agents?${ctx}" in f and "Team Designer" in f
