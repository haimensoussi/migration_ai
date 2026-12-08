"""Rendu statique des deux pages du POC (memes fonctions de composants et memes CSS que l'application Streamlit).

`python scripts/denf_snapshot.py [sortie.html]` — donnees de TEST du backend reel (demos), jamais des donnees de production.
Ne rend PAS le chrome Streamlit (rail natif, colonnes, widgets) : la recette navigateur 1.38 (D-T09) reste a faire.
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.eia_factory import OrgRegistry  # noqa: E402
from backend.factory import demos as D  # noqa: E402
from backend.factory import portal_model as PM  # noqa: E402
from backend.factory.service import build_service  # noqa: E402
from ui import denf_components as C  # noqa: E402
from ui import denf_mesh as M  # noqa: E402
from ui import denf_pages as P  # noqa: E402
from ui import denf_theme as T  # noqa: E402

A = "alice@sncf.fr"


def _discover(tables):
    cols = [{"nom": "id", "type": "string"}, {"nom": "created_at", "type": "date"}, {"nom": "status", "type": "string"}]
    return ({"tables": [{"table": t, "lignes": 10, "colonnes": cols} for t in tables], "liens_probables": []},
            [{"id": "nb_" + t.split(".")[-1], "table": t, "previsible": True} for t in tables])


def frame(crumbs, body, ctx_label, suggestions, active):
    rail = "".join(f'<div class="rl{" on" if l == active else ""}"><span class="dn-mi">{i}</span><br>{l}</div>'
                   for i, l in (("precision_manufacturing", "Factory"), ("space_dashboard", "Workspace"), ("construction", "Maker Studio"),
                                ("business_center", "Business"), ("gavel", "Décisions"), ("smart_toy", "HAKIM")))
    sug = "".join(f'<div class="dn-chat u">{C.esc(s)}</div>' for s in suggestions)
    hk = (C.card(f'<div class="dn-row">{C.icon("smart_toy")}<span class="dn-card-title">HAKIM</span></div><p>Contexte : {C.esc(ctx_label)}</p>',
                 "purple", "left") + sug)
    return (f'<div class="shell"><div class="rail">{rail}</div><div class="main">{C.topbar(crumbs, "alice@sncf.fr")}{body}</div>'
            f'<div class="hk">{hk}</div></div>')


def build() -> str:
    svc, reg = build_service(), OrgRegistry()
    orgs = {k: D.build(svc, reg, k, _discover, A)[1] for k in D.DEMOS}
    fm = PM.factory_home(svc, lambda ref: ref in reg.orgs)
    names = {w["workspace_id"]: w["nom"] for w in svc.workspaces()}
    ev = [{"date": j[0], "action": f"{names.get(j[1], j[1])} · {j[2]}", "detail": j[3]} for j in reversed(svc.engine.store.journal)][:6]
    p1 = (C.page_title("Factory Portal", "Cockpit global, Workspaces, ressources partagées et activités") + C.section("Cockpit")
          + P.factory_cockpit(fm) + C.section("Workspaces") + P.factory_workspaces(fm["cartes"])
          + C.section("Ressources partagées") + P.factory_resources([("Workspaces", len(fm["cartes"]), "space_dashboard")])
          + C.section("Activités") + C.activity_list(ev))
    key = next(k for k in D.DEMOS if "fin" in k.lower()) if any("fin" in k.lower() for k in D.DEMOS) else next(iter(D.DEMOS))
    m = svc.find(D.load(key)["nom"])
    org = orgs[key]
    wm = PM.workspace_home(svc, m.workspace_id, org)
    mesh = f'<iframe style="width:100%;height:540px;border:0" srcdoc="{html.escape(M.html_doc(M.payload(org), 520), quote=True)}"></iframe>'
    sample = {"kpis": [{"libelle": "Exemple de KPI (donnée de test)", "valeur": 120.0, "variation_mensuelle_pct": 4.2, "periode": "2025-10",
                        "tendance": "hausse", "table": "catalogue.schema.table", "statut": "à valider",
                        "serie": [{"periode": f"2025-{i:02d}", "valeur": 100 + i * 2.0} for i in range(1, 11)]}], "info": ""}
    p2 = (P.workspace_banner(wm["bandeau"]) + C.section("Les 4 dimensions") + P.workspace_dimensions(wm["dimensions"])
          + C.section("Business Cockpit", "Exemple illustratif : le calcul réel est lancé par le bouton « Calculer les KPI »")
          + P.business_kpis(sample) + C.section("Agent Mesh", f"Manager principal : {wm['principal']}") + mesh
          + C.section("Ressources") + P.workspace_resources(list(m.sources), wm["dimensions"]["Intelligence"]["valeur"],
                                                           wm["dimensions"]["Collaboration"]["valeur"], len(m.caps()))
          + C.section("Activités") + C.activity_list(wm["travaux"]))
    css = T.css() + ("<style>body{margin:0}.shell{display:flex;min-height:100vh}.rail{width:92px;border-right:1px solid #E3E5DF;padding:8px 4px;"
                     "text-align:center;font-size:11px}.rl{padding:8px 2px;border-left:3px solid transparent}.rl.on{border-left:3px solid #76B900;font-weight:700}"
                     ".main{flex:1;padding:12px 20px;min-width:0}.hk{width:26%;min-width:260px;border-left:1px solid #E3E5DF;padding:14px}h2.pg{margin:40px 20px 0}</style>")
    pages = [("Factory Portal", frame(["Factory", "Factory Portal"], p1, "global › Factory Portal",
                                       ["Créer un Workspace", "Quels Workspaces ne sont pas conformes ?"], "Factory")),
             ("Accueil Workspace", frame(["Factory", m.name, "Vue d'ensemble"], p2, f"{m.name} › Accueil Workspace",
                                         ["Résumer ce Workspace", "Quels KPI suivre ?"], "Workspace"))]
    body = "".join(f'<h2 class="pg dn-section">{t}</h2>{b}' for t, b in pages)
    return f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>DISCOVERY POC UX</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded">{css}</head><body>{body}</body></html>'


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/denf_snapshot.html")
    out.write_text(build(), encoding="utf-8")
    print(out, out.stat().st_size)
