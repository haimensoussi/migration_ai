"""DENF — bibliothèque de composants graphiques de la plateforme (fonctions pures, sans Streamlit).

Chaque fonction renvoie du HTML/SVG échappé, à afficher avec st.markdown(..., unsafe_allow_html=True). Les couleurs viennent
de ui/denf_theme (charte) ; les textes, axes et légendes sont en #20251C ; une donnée absente est dite explicitement.
Composants : C01 registre de types, C03 fil d'Ariane, C04 en-tête de ressource, C06 cartes, C07 listes liées,
C12 états vides, jauge, barre de progression, sparkline, courbes, histogramme, activités.
"""
from __future__ import annotations

import html
import math

from ui.denf_theme import HAIRLINE, INK, PALETTE


def esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


def fmt(v, nd: int = 1) -> str:
    """Nombre au format français ; None -> tiret (jamais 0 inventé)."""
    if v is None or isinstance(v, bool):
        return "—"
    if isinstance(v, str):
        return esc(v)
    f = float(v)
    s = f"{f:,.0f}" if f.is_integer() else f"{f:,.{nd}f}"
    return s.replace(",", "\u202f").replace(".", ",")


def _acc(a: str | None) -> str:
    return a if a in PALETTE else "green"


def icon(name: str) -> str:
    return f'<span class="dn-mi" aria-hidden="true">{esc(name)}</span>'


# C01 — registre des types de ressources (classeur, onglet 06) : icônes noires, aucune couleur par type.
RESOURCE_TYPES: dict[str, dict] = {
    "workspace": {"label": "Workspace", "plural": "Workspaces", "icon": "space_dashboard"},
    "agent": {"label": "Agent", "plural": "Agents", "icon": "smart_toy"},
    "equipe": {"label": "Équipe", "plural": "Équipes", "icon": "groups"},
    "skill": {"label": "Skill", "plural": "Skills", "icon": "psychology"},
    "tool": {"label": "Tool", "plural": "Tools", "icon": "handyman"},
    "source": {"label": "Source de données", "plural": "Sources de données", "icon": "database"},
    "workflow": {"label": "Workflow", "plural": "Workflows", "icon": "account_tree"},
    "app": {"label": "IA App", "plural": "IA Apps", "icon": "apps"},
    "kpi": {"label": "KPI", "plural": "KPI", "icon": "speed"},
    "projet": {"label": "Jumeau / projet", "plural": "Jumeaux / projets", "icon": "deployed_code"},
}
FALLBACK_TYPE = {"label": "Ressource", "plural": "Ressources", "icon": "widgets"}

# statut -> (libellé, icône, point d'accent) ; la gravité passe par l'icône et le libellé, pas par la couleur seule.
STATUS = {
    "publie": ("Publié", "check_circle", "green"),
    "actif": ("Actif", "check_circle", "green"),
    "conforme": ("Conforme", "check_circle", "green"),
    "brouillon": ("Brouillon", "edit_note", None),
    "en_validation": ("En validation", "hourglass_top", "orange"),
    "non_conforme": ("Non conforme", "warning", "orange"),
    "alerte": ("Alerte", "warning", "orange"),
    "archive": ("Archivé", "inventory_2", None),
}
LIFECYCLE = ("brouillon", "en_validation", "publie")


# états des workflows de la Factory (ui/wf_status) -> (icône, point d'accent) ; le libellé vient de wf_status.label
WF_STATE = {"proposee": ("hourglass_top", "orange"), "en_cours": ("autorenew", None), "executee": ("check_circle", "green"),
            "reussi": ("check_circle", "green"), "echec": ("warning", "orange"), "refusee": ("cancel", None),
            "perimee": ("schedule", None)}


def wf_badge(state: str, label_text: str) -> str:
    """Remplace wf_status.badge dans le POC : fond blanc, texte #20251C, point vert/orange, icône + libellé (jamais de rouge)."""
    ic, dot = WF_STATE.get(state, ("help", None))
    d = f'<span class="dn-dot dn-dot-{dot}"></span>' if dot else '<span class="dn-dot dn-dot-none"></span>'
    return f'<span class="dn-badge">{d}{icon(ic)}{esc(label_text)}</span>'


def rtype(key: str) -> dict:
    return RESOURCE_TYPES.get(key, FALLBACK_TYPE)


def type_icon(key: str, large: bool = False) -> str:
    return f'<span class="dn-ti{" dn-ti-lg" if large else ""}">{icon(rtype(key)["icon"])}</span>'


def status_badge(status: str) -> str:
    label, ic, dot = STATUS.get(status, (str(status), "help", None))
    d = f'<span class="dn-dot dn-dot-{dot}"></span>' if dot else '<span class="dn-dot dn-dot-none"></span>'
    return f'<span class="dn-badge">{d}{icon(ic)}{esc(label)}</span>'


# --- Structure de page --------------------------------------------------------------------------------------------------
def page_title(title: str, subtitle: str = "") -> str:
    sub = f'<div class="dn-page-sub">{esc(subtitle)}</div>' if subtitle else ""
    return f'<div class="dn-page-title">{esc(title)}</div>{sub}'


def section(title: str, subtitle: str = "") -> str:
    sub = f'<div class="dn-page-sub">{esc(subtitle)}</div>' if subtitle else ""
    return f'<div class="dn-section">{esc(title)}</div>{sub}'


def initials(name: str) -> str:
    base = str(name).split("@")[0].replace(".", " ").replace("_", " ").split()
    return ("".join(p[0] for p in base if p and p[0].isalpha())[:2] or "?").upper()


def topbar(crumbs: list[str], user: str = "") -> str:
    """AS01 + AS06 — en-tête commun : logo, fil d'Ariane, utilisateur."""
    return (f'<div class="dn-top"><div class="dn-logo">Discovery<small>SNCF Réseau</small></div>{breadcrumb(crumbs)}'
            f'<span class="dn-sp"></span><div class="dn-avatar" title="{esc(user)}">{esc(initials(user))}</div></div>')


def breadcrumb(parts: list[str]) -> str:
    if not parts:
        return ""
    items = [esc(p) for p in parts[:-1]] + [f"<b>{esc(parts[-1])}</b>"]
    return '<div class="dn-crumb">' + " › ".join(items) + "</div>"


def lifecycle(status: str) -> str:
    if status not in LIFECYCLE:
        return ""
    cur = LIFECYCLE.index(status)
    return '<div class="dn-life">' + "".join(
        f'<span class="dn-step {"cur" if i == cur else "done" if i < cur else ""}">{esc(STATUS[s][0])}</span>'
        for i, s in enumerate(LIFECYCLE)) + "</div>"


def resource_header(rkey: str, name: str, status: str, owner: str = "", version: str = "", modified: str = "") -> str:
    """C04 — en-tête de ressource commun à tous les types."""
    facts = [(rtype(rkey)["label"], "type"), (None, "statut")] + [(v, l) for v, l in
                                                                  ((owner, "propriétaire"), (version, "version"), (modified, "modifié")) if v]
    cells = "".join(f'<div><div class="dn-card-title">{status_badge(status) if v is None else esc(v)}</div>'
                    f'<div class="dn-label">{l}</div></div>' for v, l in facts)
    return (f'<div class="dn-row" style="align-items:flex-start;gap:14px">{type_icon(rkey, True)}<div>'
            f'<div class="dn-page-title">{esc(name)}</div><div class="dn-row" style="gap:24px;flex-wrap:wrap">{cells}</div>'
            f'</div></div>{lifecycle(status)}')


# --- Cartes -------------------------------------------------------------------------------------------------------------
def card(inner: str, accent: str | None = "green", side: str = "top") -> str:
    """Une carte = au plus un lisere (haut OU gauche). accent=None : carte sans lisere."""
    cls = "dn-card" + (f" dn-{'left' if side == 'left' else 'top'}-{_acc(accent)}" if accent else "")
    return f'<div class="{cls}">{inner}</div>'


def kpi_tile(label: str, value, hint: str = "", accent: str | None = "green", side: str = "top", ic: str = "",
             trend: str = "") -> str:
    """Carte KPI. `trend` : '+6,8 %' (vert ↗) ou '-3,9 %' (orange ↙) ; vide = pas d'indicateur."""
    head = f'<div class="dn-row">{icon(ic) if ic else ""}<div class="dn-label">{esc(label)}</div></div>'
    trend_html = ""
    if trend:
        t = str(trend).strip()
        is_up = t[:1] not in ("-", "\u2199")  # ↙
        cls = "dn-arr-up" if is_up else "dn-arr-dn"
        arr = "\u2197" if is_up else "\u2199"   # ↗ / ↙ : seule la fleche est coloree (arbitrage 9)
        trend_html = f'<div class="dn-trend"><span class="{cls}" aria-hidden="true">{arr}</span> {esc(t)}</div>'
    return card(f'{head}<div class="dn-kpi-value">{fmt(value)}</div>{trend_html}<div class="dn-label">{esc(hint)}</div>',
                accent, side)


def resource_card(rkey: str, title: str, description: str = "", status: str = "", accent: str | None = "green") -> str:
    badge = status_badge(status) if status else ""
    return card(f'<div class="dn-row">{type_icon(rkey)}<span class="dn-card-title">{esc(title)}</span><span class="dn-sp"></span>{badge}</div>'
                f'<p>{esc(description)}</p>', accent)


def workspace_card(c: dict) -> str:
    """Carte d'un Workspace du registre (champs de portal_model.factory_home) ; lisere vert si conforme, orange sinon."""
    archived = c.get("statut") == "archive"
    state = "archive" if archived else ("conforme" if c.get("conforme") else "non_conforme")
    accent = None if archived else ("green" if c.get("conforme") else "orange")
    caps = len(c.get("capacites") or [])
    org = "organisation générée" if c.get("organisation") else "organisation non générée"
    return card(f'<div class="dn-row">{type_icon("workspace")}<span class="dn-card-title">{esc(c.get("nom"))}</span></div>'
                f'<p>{esc(c.get("domaine"))} · révision {esc(c.get("revision"))}</p>'
                f'<p>Conformité {esc(c.get("conformite"))} · {caps} capacité(s) · {org}</p>'
                f'<div style="margin-top:8px">{status_badge(state)}</div>', accent)


def resource_counter(label: str, count, ic: str, hint: str = "") -> str:
    return kpi_tile(label, count, hint, accent=None, ic=ic)


def related_list(title: str, items: list[tuple[str, str]]) -> str:
    body = "".join(f'<li class="dn-row" style="padding:6px 0;border-bottom:1px solid {HAIRLINE}">{esc(lab)}'
                   f'<span class="dn-sp"></span>{status_badge(st) if st else ""}</li>' for lab, st in items)
    body = body or '<li class="dn-absent">Aucun élément</li>'
    return card(f'<div class="dn-card-title">{esc(title)} ({len(items)})</div><ul class="dn-act">{body}</ul>', None)


def empty_state(message: str, hint: str = "") -> str:
    """C12 — état vide explicite (aucun élément fictif)."""
    return card(f'<div class="dn-card-title">{esc(message)}</div><p>{esc(hint)}</p>', None)


def activity_list(events: list[dict]) -> str:
    """Événements réels uniquement ; liste vide -> état vide."""
    if not events:
        return empty_state("Aucune activité enregistrée", "Les événements apparaissent au fil des actions réelles.")
    items = "".join(f'<li>{icon("history")}<div><div class="dn-card-title">{esc(e.get("action"))}</div>'
                    f'<div class="dn-label">{esc(str(e.get("date", ""))[:16])} {esc(e.get("detail", ""))}</div></div></li>'
                    for e in events)
    return card(f'<ul class="dn-act">{items}</ul>', None)


def chat_bubble(role: str, text: str) -> str:
    return f'<div class="dn-chat {"u" if role == "user" else "a"}">{esc(text)}</div>'


def resource_rows(items: list[dict], title: str = "") -> str:
    """C06 \u2014 liste de ressources avec compteur et fl\u00e8che.  Chaque item\u00a0: {icon, label, count, arrow?}."""
    _arr = '<span class="dn-res-arr">&#8250;</span>'
    hdr = f'<div class="dn-card-title" style="margin-bottom:8px">{esc(title)}</div>' if title else ""
    rows = "".join(
        '<div class="dn-res-row">' + icon(it.get("icon", "widgets"))
        + '<span class="dn-body">' + esc(it["label"]) + '</span>'
        + '<span class="dn-res-ct">' + fmt(it.get("count")) + '</span>'
        + (_arr if it.get("arrow") else "") + '</div>'
        for it in items
    )
    return card(hdr + rows, None)


def action_buttons(*pairs: tuple[str, str]) -> str:
    """Boutons Maker Studio / Business Portal. Chaque paire : (libelle, style_class)."""
    btns = "".join(
        f'<span class="dn-action-btn {cls}">{esc(label)}</span>'
        for label, cls in pairs
    )
    return f'<div class="dn-action-row">{btns}</div>'


# --- Graphiques SVG (axes, unités et légendes en noir ; données absentes explicites) ------------------------------------
def _absent(msg: str = "Donnée absente") -> str:
    return f'<span class="dn-absent">{esc(msg)}</span>'


def _num(v) -> float | None:
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def gauge(value, label: str, vmax: float = 100, unit: str = "%", accent: str = "green") -> str:
    """Jauge circulaire."""
    v = _num(value)
    if v is None or not vmax:
        return card(f'<div class="dn-label">{esc(label)}</div>{_absent()}', None)
    frac = max(0.0, min(1.0, v / vmax))
    r = 46.0
    circ = 2 * math.pi * r
    txt = f"{fmt(v)}{esc(unit)}"
    svg = (f'<svg class="dn-chart" width="130" height="130" viewBox="0 0 120 120" role="img" aria-label="{esc(label)} : {txt}">'
           f'<circle cx="60" cy="60" r="{r}" fill="none" stroke="{HAIRLINE}" stroke-width="10"/>'
           f'<circle cx="60" cy="60" r="{r}" fill="none" stroke="{PALETTE[_acc(accent)]}" stroke-width="10" stroke-linecap="round" '
           f'stroke-dasharray="{frac * circ:.1f} {circ:.1f}" transform="rotate(-90 60 60)"/>'
           f'<text x="60" y="66" text-anchor="middle" font-size="20" font-weight="700" fill="{INK}">{txt}</text></svg>')
    return card(f'<div class="dn-label">{esc(label)}</div><div style="text-align:center">{svg}</div>', accent)


def progress(value, vmax: float, label: str, accent: str = "green", unit: str = "") -> str:
    v = _num(value)
    if v is None or not vmax:
        return f'<div class="dn-prog-head"><span>{esc(label)}</span></div>{_absent()}'
    pct = max(0.0, min(100.0, 100.0 * v / vmax))
    return (f'<div class="dn-prog-head"><span>{esc(label)}</span><b>{fmt(v)}{esc(unit)} / {fmt(vmax)}{esc(unit)}</b></div>'
            f'<div class="dn-prog-track" role="progressbar" aria-valuemin="0" aria-valuemax="{fmt(vmax)}" aria-valuenow="{fmt(v)}" '
            f'aria-label="{esc(label)}"><div class="dn-prog-fill dn-bg-{_acc(accent)}" style="width:{pct:.1f}%"></div></div>')


def sparkline(points, accent: str = "green", w: int = 140, h: int = 36) -> str:
    ys = [y for y in (_num(p) for p in (points or [])) if y is not None]
    if len(ys) < 2:
        return _absent()
    lo, hi = min(ys), max(ys)
    span = (hi - lo) or 1.0
    pts = " ".join(f"{2 + i * (w - 4) / (len(ys) - 1):.1f},{h - 3 - (y - lo) / span * (h - 6):.1f}" for i, y in enumerate(ys))
    return (f'<svg class="dn-chart" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Tendance">'
            f'<polyline points="{pts}" fill="none" stroke="{PALETTE[_acc(accent)]}" stroke-width="2" stroke-linejoin="round"/></svg>')


def line_chart(series: list[dict], unit: str = "", w: int = 560, h: int = 230, title: str = "") -> str:
    """series = [{label, points:[(x_label, y)], accent}] ; axes et légende en noir."""
    cleaned = []
    for s in series or []:
        pts = [(str(x), _num(y)) for x, y in (s.get("points") or []) if _num(y) is not None]
        if len(pts) >= 2:
            cleaned.append((s.get("label", ""), pts, s.get("accent")))
    if not cleaned:
        return card(f'<div class="dn-card-title">{esc(title)}</div>{_absent()}', None)
    ys = [y for _, p, _ in cleaned for _, y in p]
    lo, hi = min(ys), max(ys)
    span = (hi - lo) or 1.0
    L, R, T, B = 52, 12, 10, 34
    pw, ph = w - L - R, h - T - B
    n = max(len(p) for _, p, _ in cleaned)
    X = lambda i, m: L + (i * pw / (m - 1) if m > 1 else 0)          # noqa: E731
    Y = lambda y: T + ph - (y - lo) / span * ph                        # noqa: E731
    g = [f'<line x1="{L}" y1="{T}" x2="{L}" y2="{T + ph}" stroke="{INK}"/><line x1="{L}" y1="{T + ph}" x2="{L + pw}" y2="{T + ph}" stroke="{INK}"/>']
    for frac in (0, .5, 1):
        yv = lo + frac * span
        g.append(f'<line x1="{L - 4}" y1="{Y(yv):.1f}" x2="{L}" y2="{Y(yv):.1f}" stroke="{INK}"/>'
                 f'<text x="{L - 7}" y="{Y(yv) + 4:.1f}" text-anchor="end" font-size="11" fill="{INK}">{fmt(yv)}</text>')
    ref = max(cleaned, key=lambda c: len(c[1]))[1]
    for i in sorted({0, len(ref) // 2, len(ref) - 1}):
        g.append(f'<text x="{X(i, len(ref)):.1f}" y="{h - 16}" text-anchor="middle" font-size="11" fill="{INK}">{esc(ref[i][0])}</text>')
    legend = []
    for k, (lab, pts, acc) in enumerate(cleaned):
        col = PALETTE[_acc(acc or list(PALETTE)[k % 3])]
        d = " ".join(f"{X(i, len(pts)):.1f},{Y(y):.1f}" for i, (_, y) in enumerate(pts))
        g.append(f'<polyline points="{d}" fill="none" stroke="{col}" stroke-width="2.5" stroke-linejoin="round"/>')
        legend.append(f'<span class="dn-row" style="gap:6px"><span class="dn-dot" style="background:{col}"></span>{esc(lab)}</span>')
    unit_txt = f'<text x="{L}" y="{h - 2}" font-size="11" fill="{INK}">Unité : {esc(unit) or "—"}</text>'
    svg = (f'<svg class="dn-chart" width="100%" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title or "Courbe")}">'
           f'{"".join(g)}{unit_txt}</svg>')
    return card(f'<div class="dn-card-title">{esc(title)}</div>{svg}<div class="dn-row" style="gap:16px;flex-wrap:wrap">{"".join(legend)}</div>', None)


def histogram(items: list[tuple[str, float]], unit: str = "", accent: str = "green", w: int = 560, h: int = 220,
              title: str = "") -> str:
    """Histogramme vertical ; valeurs négatives gérées ; valeur écrite au-dessus de chaque barre."""
    data = [(str(l), _num(v)) for l, v in (items or [])]
    data = [(l, v) for l, v in data if v is not None]
    if not data:
        return card(f'<div class="dn-card-title">{esc(title)}</div>{_absent()}', None)
    vmax, vmin = max([v for _, v in data] + [0.0]), min([v for _, v in data] + [0.0])
    span = (vmax - vmin) or 1.0
    L, R, T, B = 40, 10, 18, 40
    pw, ph = w - L - R, h - T - B
    zero = T + ph * vmax / span
    bw = pw / len(data)
    col = PALETTE[_acc(accent)]
    g = [f'<line x1="{L}" y1="{T}" x2="{L}" y2="{T + ph}" stroke="{INK}"/><line x1="{L}" y1="{zero:.1f}" x2="{L + pw}" y2="{zero:.1f}" stroke="{INK}"/>',
         f'<text x="{L - 6}" y="{T + 4}" text-anchor="end" font-size="11" fill="{INK}">{fmt(vmax)}</text>',
         f'<text x="{L - 6}" y="{T + ph + 4}" text-anchor="end" font-size="11" fill="{INK}">{fmt(vmin)}</text>']
    for i, (lab, v) in enumerate(data):
        bh = abs(v) / span * ph
        y = zero - bh if v >= 0 else zero
        x = L + i * bw + bw * 0.18
        g.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw * 0.64:.1f}" height="{max(bh, 1):.1f}" fill="{col}"><title>{esc(lab)} : {fmt(v)}</title></rect>'
                 f'<text x="{x + bw * 0.32:.1f}" y="{(y - 4) if v >= 0 else (y + bh + 12):.1f}" text-anchor="middle" font-size="11" fill="{INK}">{fmt(v)}</text>'
                 f'<text x="{x + bw * 0.32:.1f}" y="{h - 22}" text-anchor="middle" font-size="10" fill="{INK}">{esc(lab[:14])}</text>')
    g.append(f'<text x="{L}" y="{h - 4}" font-size="11" fill="{INK}">Unité : {esc(unit) or "—"}</text>')
    svg = f'<svg class="dn-chart" width="100%" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title or "Histogramme")}">{"".join(g)}</svg>'
    return card(f'<div class="dn-card-title">{esc(title)}</div>{svg}', None)
