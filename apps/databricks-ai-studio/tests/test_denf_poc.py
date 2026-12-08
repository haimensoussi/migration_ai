"""POC UX DENF — tests purs (sans Streamlit) : charte, composants, Agent Mesh, sections de pages sur le backend reel (donnees de test)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from backend.eia_factory import OrgRegistry
from backend.factory import demos as D
from backend.factory import portal_model as PM
from backend.factory.service import build_service
from ui import denf_components as C
from ui import denf_mesh as M
from ui import denf_pages as P
from ui import denf_theme as T

A = "alice@sncf.fr"


def _discover(tables):
    cols = [{"nom": "id", "type": "string"}, {"nom": "created_at", "type": "date"}, {"nom": "status", "type": "string"}]
    return ({"tables": [{"table": t, "lignes": 10, "colonnes": cols} for t in tables], "liens_probables": []},
            [{"id": "nb_" + t.split(".")[-1], "table": t, "previsible": True} for t in tables])


@pytest.fixture(scope="module")
def world():
    svc, reg = build_service(), OrgRegistry()
    orgs = {k: D.build(svc, reg, k, _discover, A)[1] for k in D.DEMOS}
    return svc, reg, orgs


def test_theme_only_charter_colours_and_no_gradient():
    css = T.css()
    assert {h.upper() for h in re.findall(r"#[0-9A-Fa-f]{6}", css)} <= {h.upper() for h in T.ALLOWED_HEX}
    assert "gradient" not in css and "red" not in css.lower()


def test_card_has_at_most_one_accent_and_ink_text():
    for html in (C.kpi_tile("a", 1), C.gauge(50, "g"), C.workspace_card({"nom": "x", "conforme": False, "capacites": []}),
                 C.card("x", None), C.card("x", "purple", "left")):
        assert len(re.findall(r"dn-(?:top|left)-(?:green|purple|orange)", html.split(">", 1)[0])) <= 1
    assert "color:" not in C.kpi_tile("a", 1) and "dn-top-orange" in C.workspace_card({"nom": "x", "conforme": False})


def test_absent_data_is_explicit_and_escaped():
    assert "Donnée absente" in C.gauge(None, "g") and "Donnée absente" in C.sparkline([1]) and "Donnée absente" in C.histogram([], "u")
    assert "Donnée absente" in C.line_chart([], "u") and C.fmt(None) == "—"
    assert "<script>" not in C.workspace_card({"nom": "<script>x</script>"}) and C.fmt(1234.5) == "1\u202f234,5"


def test_histogram_handles_negative_values_and_charts_use_ink_text():
    h = C.histogram([("a", -2.0), ("b", 4.0)], "%")
    assert "-2" in h and 'fill="#20251C"' in h and "Unité" in h
    assert 'stroke="#20251C"' in C.line_chart([{"label": "s", "points": [("1", 1), ("2", 2)]}], "u")


def test_status_by_icon_and_label_not_colour_only():
    b = C.status_badge("non_conforme")
    assert "warning" in b and "Non conforme" in b


def test_mesh_payload_matches_real_organisation(world):
    from backend import org_chart as OC
    _, _, orgs = world
    for org in orgs.values():
        p = M.payload(org)
        t = OC.tree(org, M.LAYERS_DEFAULT)
        assert {n["id"] for n in p["nodes"]} == set(t["noeuds"]) and p["root"] == t["racine"]
        assert all(a in t["noeuds"] and b in t["noeuds"] for a, b in p["edges"])
    assert M.render(None) is False


def test_mesh_html_escapes_script_end_and_runs_in_node(world, tmp_path):
    _, _, orgs = world
    p = M.payload(next(iter(orgs.values())))
    p["nodes"][0]["name"] = "</script><b>x"
    doc = M.html_doc(p)
    assert doc.count("</script>") == 1
    node = shutil.which("node")
    if not node:
        pytest.skip("node absent")
    js = re.search(r"<script>(.*)</script>", doc, re.S).group(1)
    stub = ("const mk=()=>new Proxy(function(){},{get:(t,k)=>k==='children'?[]:k==='getBoundingClientRect'?()=>({width:900,height:500}):"
            "k==='value'?'':(k==='appendChild'||k==='setAttribute'||k==='addEventListener')?()=>{}:mk(),set:()=>true,apply:()=>mk()});"
            "global.document={getElementById:()=>mk(),createElementNS:()=>mk(),createElement:()=>mk()};")
    f = tmp_path / "t.js"
    f.write_text(stub + js)
    r = subprocess.run([node, str(f)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


def test_pages_sections_on_real_model(world):
    svc, reg, orgs = world
    model = PM.factory_home(svc, lambda ref: ref in reg.orgs)
    html = P.factory_cockpit(model) + P.factory_workspaces(model["cartes"])
    assert html.count("dn-card") >= len(model["cartes"]) + len(model["kpis"])
    m = svc.find(D.load(next(iter(orgs)))["nom"])
    wm = PM.workspace_home(svc, m.workspace_id, orgs[next(iter(orgs))])
    sec = P.workspace_banner(wm["bandeau"]) + P.workspace_dimensions(wm["dimensions"])
    assert m.name in sec and "Performances" in sec and "dn-prog-track" in sec
    assert "Aucun Workspace" in P.factory_workspaces([]) and "KPI non calculés" in P.business_kpis(None)
    assert "Aucune activité" in C.activity_list([])


def test_series_points_reads_first_numeric_column():
    assert P.series_points([{"periode": "2025-01", "valeur": 3.0}, {"periode": "2025-02", "valeur": None}]) == [("2025-01", 3.0), ("2025-02", None)]


def test_wf_badge_is_charter_compliant_for_every_state():
    from ui import wf_status as WS
    for state in WS.STATES:
        b = C.wf_badge(state, WS.label(state))
        assert "style=" not in b and WS.label(state) in b and "dn-badge" in b
    assert "warning" in C.wf_badge("echec", WS.label("echec")) and "dn-dot-orange" in C.wf_badge("echec", "x")
    assert "red" not in C.wf_badge("echec", "x").lower()


def test_theme_overrides_native_alerts_and_shell_adapter_is_wired():
    assert 'data-testid="stAlert"' in T.css()
    src = Path(__file__).resolve().parents[1].joinpath("ui/denf_shell.py").read_text(encoding="utf-8")
    assert "WS.badge = lambda" in src and "st.title, WS.badge = orig_title, orig_badge" in src and "WH.switcher(workspaces)" in src
    page = Path(__file__).resolve().parents[1].joinpath("views/poc_workspace_finance.py").read_text(encoding="utf-8")
    assert "WH.switcher(" not in page and "ctx, user, workspaces)" in page


# --- Arbitrages DENF du 08/12/2026 -----------------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]


def test_search_hits_cover_registries_and_need_two_chars():
    class Tool:
        name, description, category = "Compteur gares", "compte les gares", "sql"
    ws = [{"workspace_id": "w1", "nom": "Finance Intelligence", "domaine": "finance"}]
    agents = [{"name": "Analyste budget", "category": "finance"}]
    teams = [{"name": "\u00c9quipe Finance"}]
    assert P.search_hits("f", ws, agents, teams, [Tool()]) == []
    types = {h["type"] for h in P.search_hits("finance", ws, agents, teams, [Tool()])}
    assert types == {"Workspace", "Agent", "\u00c9quipe"}
    hit = P.search_hits("gares", ws, agents, teams, [Tool()])
    assert [h["type"] for h in hit] == ["Outil"] and (ROOT / hit[0]["page"]).is_file()


def test_business_kpi_tiles_are_dynamic_and_only_arrow_is_coloured():
    res = {"kpis": [{"libelle": "Volume", "valeur": 125.4, "variation_mensuelle_pct": 6.8, "periode": "2026-11"},
                    {"libelle": "Co\u00fbts", "valeur": 102.7, "variation_mensuelle_pct": -3.9, "periode": "2026-11"},
                    {"libelle": "Sans tendance", "valeur": None}]}
    html = P.business_kpi_tiles(res)
    assert html.count("dn-card") == 3 and "dn-arr-up" in html and "dn-arr-dn" in html
    assert "+6,8 % vs M-1" in html and "-3,9 % vs M-1" in html and "\u2014" in html   # valeur absente : tiret
    assert 'class="dn-trend"' in html and "dn-trend-up" not in html
    assert "KPI non calcul" in P.business_kpi_tiles(None)
    assert "Organisation non li" in P.business_kpi_tiles({"kpis": [], "info": "Organisation non li\u00e9e"})


def test_enterprise_synthesis_uses_only_real_cockpit_totals(world):
    from backend.factory import cockpits as CK
    svc, reg, _ = world
    totals = CK.enterprise_cockpit(svc, reg)["totaux"]
    html = P.factory_cockpit(PM.factory_home(svc, lambda ref: ref in reg.orgs), totals)
    for label, _ in totals:
        assert C.esc(label) in html
    for invented in ("Disponibilit", "Efficacit", "Automatisation", "Sant\u00e9 de l'entreprise"):
        assert invented not in html


def test_mesh_is_clickable_comb_layout_and_component_exists(world):
    _, _, orgs = world
    css, body, js = M.parts(M.payload(next(iter(orgs.values()))))
    assert "typeof window!=='undefined'&&window.__dnPick" in js and "' V'+m+' H'+x2+' V'+y2" in js
    assert "</script>" not in css + body
    front = (M.FRONTEND / "index.html").read_text(encoding="utf-8")
    assert "streamlit:componentReady" in front and "streamlit:setComponentValue" in front and "textContent" in front
    assert all((ROOT / page).is_file() for page, _ in M.NODE_PAGES.values())


def test_no_coloured_backgrounds_and_rail_targets_exist():
    css = T.css()
    assert not re.search(r"background:\s*rgba\(\s*(118,\s*185|118,\s*75|233,\s*162)", css)
    src = (ROOT / "ui/denf_shell.py").read_text(encoding="utf-8")   # lecture du source : Streamlit non requis
    nav = src.split("RAIL_TOP =")[1].split("WORKSPACE_KEY")[0]
    pages = re.findall(r'"(views/[a-z_]+\.py)"', nav)
    assert len(pages) >= 13 and all((ROOT / p).is_file() for p in pages)
    for group in ('"Workspaces"', "Ressources partag", '"Gouvernance"', "Enterprise Cockpit", "Marketplace", '"Accueil"'):
        assert group in src
    assert "Favoris" not in src.split("def rail")[1].split("\ndef ")[0]


def test_hakim_panel_reuses_existing_engine_without_changing_it():
    src = (ROOT / "ui/denf_shell.py").read_text(encoding="utf-8")
    for piece in ("hakim_guard.verify_turn(rt, cfg, rt.run(", "hakim.config(cfg_s.default_model)", "Platform(state.repository()",
                  'st.session_state.setdefault("hakim"', "hakim.max_turns()"):
        assert piece in src
    assert "La r\u00e9ponse sur place n\u00e9cessite" not in src   # ancien message d'attente supprime
