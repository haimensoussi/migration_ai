"""DENF — sections de pages (HTML pur) partagees par les pages Streamlit du POC et par scripts/denf_snapshot.py.

Entrees = modeles existants (backend.factory.portal_model, cockpits) ; aucune valeur codee en dur, aucun evenement fictif.
"""
from __future__ import annotations

from ui import denf_components as C


# Icones et accents des KPI du Factory Portal (ordre : performances, workspaces, equipes, ressources)
_FACTORY_KPI_CFG = [
    ("speed",        "green",   "left"),
    ("space_dashboard", "purple", "left"),
    ("groups",       "orange",  "left"),
    ("inventory_2",  "green",   "left"),
]


def _ratio(v):
    """'3/4' -> (3.0, 4.0) ; sinon None."""
    if isinstance(v, str) and "/" in v:
        a, b = v.split("/", 1)
        try:
            return float(a), float(b)
        except ValueError:
            return None
    return None


def enterprise_synthesis(totals: list[tuple[str, object]]) -> str:
    """Enterprise Cockpit : uniquement les totaux reels de cockpits.enterprise_cockpit (arbitrage 5, aucun KPI invente)."""
    t = dict(totals)
    conf = _ratio(t.get("Workspaces conformes"))
    pct = round(100 * conf[0] / conf[1], 1) if conf and conf[1] else None
    gauge = C.gauge(pct, "Workspaces conformes", 100, "%", "green")
    rows = []
    act = t.get("Workspaces actifs")
    if isinstance(act, (int, float)) and act:
        rows.append(C.progress(t.get("Organisations li\u00e9es"), act, "Organisations li\u00e9es / Workspaces actifs", "green"))
    if conf and conf[1]:
        rows.append(C.progress(conf[0], conf[1], "Workspaces conformes", "green"))
    shown = {"Workspaces actifs", "Organisations li\u00e9es", "Workspaces conformes"}
    rows += [f'<div class="dn-res-row"><span class="dn-body">{C.esc(k)}</span><span class="dn-res-ct">{C.fmt(v)}</span></div>'
             for k, v in totals if k not in shown]
    return C.card(f'<div class="dn-card-title">Enterprise Cockpit \u2014 Synth\u00e8se</div>'
                  f'<div style="display:flex;gap:16px;align-items:flex-start;margin-top:8px">'
                  f'<div>{gauge}</div><div style="flex:1">{"".join(rows)}</div></div>', None)


def factory_cockpit(model: dict, totals: list | None = None) -> str:
    cards = model.get("cartes") or []
    active = [c for c in cards if c.get("statut") != "archive"]
    kpi_items = model.get("kpis") or []
    tiles = "".join(
        C.kpi_tile(lab, val, "", acc, side, ic)
        for i, (lab, val) in enumerate(kpi_items)
        for ic, acc, side in [_FACTORY_KPI_CFG[i % len(_FACTORY_KPI_CFG)]]
    )
    pct = round(100 * sum(1 for c in active if c.get("conforme")) / len(active), 1) if active else None
    # Jauge sante + barres indicateurs
    gauge = C.gauge(pct, "Workspaces conformes", 100, "%", "green")
    bars = ""
    if active:
        # Indicateurs d'efficacite calcules sur les donnees reelles de l'espace
        cap_counts = [(c["nom"], len(c.get("capacites") or [])) for c in active]
        max_cap = max((v for _, v in cap_counts), default=1) or 1
        bars = '<div class="dn-label">Capacit\u00e9s activ\u00e9es par Workspace</div>' + "".join(
            C.progress(v, max_cap, nom, "green") for nom, v in cap_counts)
    cockpit_card = C.card(
        f'<div class="dn-card-title">Enterprise Cockpit \u2014 Synth\u00e8se</div>'
        f'<div style="display:flex;gap:16px;align-items:flex-start;margin-top:8px">'
        f'<div>{gauge}</div><div style="flex:1">{bars}</div></div>',
        None
    )
    if totals:
        cockpit_card = enterprise_synthesis(totals)
    return f'<div class="dn-grid">{tiles}</div><div style="margin-top:12px">{cockpit_card}</div>'


def factory_workspaces(cards: list[dict]) -> str:
    if not cards:
        return C.empty_state("Aucun Workspace pour l'instant",
                             "Cr\u00e9ez-en un depuis l'onglet \u00ab Cr\u00e9er et superviser \u00bb ; la cr\u00e9ation reste valid\u00e9e par un humain.")
    return '<div class="dn-grid">' + "".join(C.workspace_card(c) for c in cards) + "</div>"


def factory_resources(counts: list[tuple[str, object, str]]) -> str:
    return '<div class="dn-grid">' + "".join(C.resource_counter(l, v, i) for l, v, i in counts) + "</div>"


def workspace_banner(b: dict) -> str:
    last = b.get("derniere_activite")
    act = f"{C.esc(last['action'])} \u00b7 {C.esc(str(last['date'])[:16])}" if last else "aucune"
    state = {"actif": "actif", "archive": "archive"}.get(b.get("statut"), b.get("statut"))
    return C.card(f'<div class="dn-row">{C.type_icon("workspace", True)}<div><div class="dn-page-title">{C.esc(b.get("nom"))}</div>'
                  f'<div class="dn-body">{C.esc(b.get("domaine"))} \u00b7 r\u00e9vision {C.esc(b.get("revision"))}</div>'
                  f'<div class="dn-label">Derni\u00e8re activit\u00e9 : {act}</div></div><span class="dn-sp"></span>{C.status_badge(state)}</div>',
                  "green", "left")


def workspace_dimensions(dims: dict) -> str:
    ic = {"Intelligence": ("smart_toy", "purple"), "Donn\u00e9es": ("database", "green"),
          "Performances": ("speed", "green"), "Collaboration": ("groups", "purple")}
    out = []
    for name, d in dims.items():
        i, acc = ic.get(name, ("widgets", "green"))
        out.append(C.kpi_tile(name, d["valeur"], f'{d["libelle"]} \u2014 {d["detail"]}', acc, "top", i))
    perf = dims.get("Performances", {}).get("valeur")
    extra = ""
    if isinstance(perf, str) and "/" in perf:
        a, b = perf.split("/", 1)
        bar = C.card(C.progress(float(a), float(b), "Contr\u00f4les conformes", "green"), None)   # Python 3.11 : pas d'echappement dans {}
        extra = f'<div style="margin-top:12px;max-width:520px">{bar}</div>'
    return '<div class="dn-grid">' + "".join(out) + "</div>" + extra


def series_points(serie: list[dict]) -> list[tuple[str, float | None]]:
    """[{periode, <valeur>}] -> [(periode, valeur)] : premiere cle numerique hors 'periode'."""
    pts = []
    for row in serie or []:
        key = next((k for k, v in row.items() if k != "periode" and isinstance(v, (int, float)) and not isinstance(v, bool)), None)
        pts.append((str(row.get("periode", "")), row.get(key) if key else None))
    return pts


def business_kpis(res: dict | None) -> str:
    """Business Cockpit local : une carte par KPI (valeur, variation, sparkline, source, statut a valider)."""
    if res is None:
        return C.empty_state("KPI non calcul\u00e9s", "Cliquez sur \u00ab Calculer les KPI \u00bb : lecture avec vos droits, sans copie de donn\u00e9es.")
    if res.get("info"):
        return C.empty_state(res["info"])
    cards, var = [], []
    for c in res.get("kpis") or []:
        v = c.get("variation_mensuelle_pct")
        var.append((c["libelle"], v))
        pts = series_points(c.get("serie"))
        errs = "".join(f'<div class="dn-label">{C.icon("warning")} {C.esc(e)}</div>' for e in c.get("erreurs") or [])
        per, tend = C.esc(c.get("periode", "\u2014")), C.esc(c.get("tendance", "\u2014"))   # Python 3.11
        cards.append(C.card(f'<div class="dn-label">{C.esc(c["libelle"])}</div><div class="dn-kpi-value">{C.fmt(c.get("valeur"))}</div>'
                            f'<div class="dn-label">P\u00e9riode {per} \u00b7 vs M-1 : {C.fmt(v)} % \u00b7 {tend}</div>'
                            f'<div style="margin:6px 0">{C.sparkline([y for _, y in pts], "green")}</div>'
                            f'<div class="dn-label">Source {C.esc(c.get("table"))} \u00b7 {C.status_badge("en_validation")} {C.esc(c.get("statut", ""))}</div>{errs}',
                            "green"))
    hist = C.histogram([(l, v) for l, v in var if v is not None], "% vs M-1", "green", title="Variation mensuelle par KPI")
    return '<div class="dn-grid">' + "".join(cards) + f'</div><div style="margin-top:12px">{hist}</div>'


def workspace_resources(m_sources: list[str], agents: int, teams: int, caps: int) -> str:
    return ('<div class="dn-grid">' + C.resource_counter("Sources de donn\u00e9es", len(m_sources), "database")
            + C.resource_counter("Agents", agents, "smart_toy") + C.resource_counter("\u00c9quipes", teams, "groups")
            + C.resource_counter("Capacit\u00e9s activ\u00e9es", caps, "extension") + "</div>")


def workspace_resources_list(m_sources: list[str], agents: int | None, teams: int | None,
                             caps: int, projets: int = 0) -> str:
    """Liste de ressources style reference (image DISCOVERY_02) : icone + libelle + compteur + fleche.

    Les valeurs absentes sont affichees comme tiret, jamais comme zero invente.
    """
    items = [
        {"icon": "database",  "label": "Sources de donn\u00e9es", "count": len(m_sources), "arrow": True},
        {"icon": "smart_toy", "label": "Agents",                "count": agents,         "arrow": True},
        {"icon": "groups",    "label": "\u00c9quipes",           "count": teams,          "arrow": True},
        {"icon": "extension", "label": "Capacit\u00e9s activ\u00e9es", "count": caps,      "arrow": True},
    ]
    if projets:  # aucune source de jumeaux numeriques dans le modele actuel : ligne omise plutot qu'inventee
        items.append({"icon": "deployed_code", "label": "Jumeaux num\u00e9riques", "count": projets, "arrow": True})
    return C.resource_rows(items, "Ressources")


ACTIONS = (("views/team_builder.py", "Maker Studio", ":material/construction:"),
           ("views/business_portal.py", "Business Portal", ":material/business_center:"))

_KPI_STYLE = [("green", "monitoring"), ("purple", "trending_up"), ("orange", "payments"), ("green", "account_balance")]


def business_kpi_tiles(res: dict | None) -> str:
    """Arbitrage 4 : KPI du Business Cockpit (valeur, tendance vs M-1), affiches dynamiquement ; statut a valider."""
    if not res:
        return C.empty_state("KPI non calcul\u00e9s", "Lecture avec vos droits, sans copie de donn\u00e9es.")
    kpis = res.get("kpis") or []
    if not kpis:
        return C.empty_state(res.get("info") or "Aucun KPI disponible pour ce Workspace.")
    tiles = []
    for i, c in enumerate(kpis):
        acc, ic = _KPI_STYLE[i % len(_KPI_STYLE)]
        v = c.get("variation_mensuelle_pct")
        trend = "" if v is None else f"{'+' if v >= 0 else ''}{C.fmt(v)} % vs M-1"
        per = c.get("periode") or "\u2014"
        hint = "Erreur de calcul" if c.get("erreurs") else f"P\u00e9riode {per} \u00b7 \u00e0 valider"
        tiles.append(C.kpi_tile(c.get("libelle", "KPI"), c.get("valeur"), hint, acc, "left", ic, trend))
    return '<div class="dn-grid">' + "".join(tiles) + "</div>"


def _txt(*xs) -> str:
    return " ".join(str(x or "") for x in xs).lower()


def search_hits(query: str, workspaces: list[dict], agents: list[dict], teams: list[dict], tools: list,
                limit: int = 12) -> list[dict]:
    """UX10 : recherche dans les registres existants (Workspaces, agents, equipes, outils). Au moins 2 caracteres.

    Les listes recues sont deja filtrees par l'appelant selon les droits (publie ou proprietaire)."""
    q = (query or "").strip().lower()
    if len(q) < 2:
        return []
    hits = [{"type": "Workspace", "label": w.get("nom", ""), "detail": w.get("domaine", ""), "workspace_id": w["workspace_id"]}
            for w in workspaces if q in _txt(w.get("nom"), w.get("domaine"))]
    hits += [{"type": "Agent", "label": a.get("name", ""), "detail": a.get("category") or "", "page": "views/agent_catalog.py"}
             for a in agents if q in _txt(a.get("name"), a.get("category"), a.get("tagline"), a.get("description"))]
    hits += [{"type": "\u00c9quipe", "label": t.get("name", ""), "detail": "", "page": "views/equipes.py"}
             for t in teams if q in _txt(t.get("name"), t.get("description"))]
    hits += [{"type": "Outil", "label": getattr(t, "name", ""), "detail": getattr(t, "category", ""), "page": "views/tool_catalog.py"}
             for t in tools if q in _txt(getattr(t, "name", ""), getattr(t, "description", ""), getattr(t, "category", ""))]
    return hits[:limit]
