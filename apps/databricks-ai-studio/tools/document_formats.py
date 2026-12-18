"""Livrables multi-formats : un résultat structuré (« document ») rendu en Word, PowerPoint, PDF, CSV, JSON, Markdown,
SVG, HTML et Excel, sans relancer ni les calculs ni le modèle.

Même principe que tools/excel_tools (bibliothèque standard seulement : zipfile + XML, aucun paquet externe, décision
utilisateur du 15/12). HTML et Excel réutilisent les générateurs existants (hakim_report_tools.build_report,
excel_tools.build_workbook). Charte DISCOVERY : blanc, vert #76B900, violet #764BA2, orange #E9A23B, noir doux #20251C.

Document : {titre, sous_titre, modele, producteur, utilisateur, date, workspace, introduction, conclusion, sources,
sections: [{titre, texte, tableau {colonnes, lignes}, graphique (visuel render_chart), smartart, kpis}]}.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import re
import zipfile
from xml.sax.saxutils import escape

GREEN, VIOLET, ORANGE, INK, WHITE, HAIR = "76B900", "764BA2", "E9A23B", "20251C", "FFFFFF", "D9DCD3"
MODELES = {
    "rapport_analytique": "Rapport analytique", "rapport_prevision": "Rapport de prévision",
    "presentation_executive": "Présentation exécutive", "rapport_strategique": "Rapport stratégique",
    "plan_action": "Plan d'action", "bilan_performance": "Bilan de performance",
}
# Lot 3 : structure attendue de chaque modèle (sections recommandées, mots repérés dans les titres de section).
# Indicative : une section absente est signalée, jamais ajoutée ni inventée par l'application.
STRUCTURES = {
    "rapport_analytique": [("Contexte et périmètre", ("contexte", "périmètre", "perimetre")),
                           ("Analyse des données", ("analyse", "données", "donnees")),
                           ("Constats", ("constat", "résultat", "resultat", "enseignement")),
                           ("Recommandations", ("recommandation", "préconisation", "preconisation"))],
    "rapport_prevision": [("Historique", ("historique", "passé", "tendance")),
                          ("Hypothèses", ("hypothèse", "hypothese", "levier", "scénario", "scenario")),
                          ("Projection", ("projection", "prévision", "prevision", "simulation")),
                          ("Limites et risques", ("limite", "risque", "incertitude"))],
    "presentation_executive": [("Message clé", ("message", "synthèse", "synthese", "essentiel")),
                               ("Indicateurs clés", ("indicateur", "kpi", "chiffre")),
                               ("Points d'attention", ("attention", "risque", "alerte")),
                               ("Décisions attendues", ("décision", "decision", "arbitrage", "prochaine"))],
    "rapport_strategique": [("Diagnostic", ("diagnostic", "situation", "état des lieux", "etat des lieux")),
                            ("Enjeux", ("enjeu", "opportunité", "opportunite", "menace")),
                            ("Orientations", ("orientation", "option", "stratégie", "strategie")),
                            ("Feuille de route", ("feuille de route", "jalon", "planning", "étape", "etape"))],
    "plan_action": [("Objectifs", ("objectif", "cible")),
                    ("Actions", ("action", "chantier", "tâche", "tache")),
                    ("Responsables et échéances", ("responsable", "échéance", "echeance", "planning", "jalon")),
                    ("Suivi", ("suivi", "indicateur", "kpi", "mesure"))],
    "bilan_performance": [("Indicateurs", ("indicateur", "kpi", "performance")),
                          ("Écarts à l'objectif", ("écart", "ecart", "objectif", "cible")),
                          ("Analyse des causes", ("cause", "analyse", "explication")),
                          ("Actions correctives", ("action", "correcti", "amélioration", "amelioration"))],
}


def structure(d: dict) -> dict:
    """Sections attendues du modèle et sections absentes du document (repérées par mots dans les titres)."""
    titles = " | ".join(str(s.get("titre") or "").lower() for s in d.get("sections") or [])
    expected = STRUCTURES.get(d.get("modele") or "", [])
    return {"structure_attendue": [n for n, _ in expected],
            "sections_manquantes": [n for n, words in expected if not any(w in titles for w in words)]}


def models() -> list[dict]:
    """Catalogue des modèles de document (libellé et structure recommandée)."""
    return [{"id": k, "libelle": v, "sections": [n for n, _ in STRUCTURES.get(k, [])]} for k, v in MODELES.items()]
FORMATS = {   # format -> (extension, type MIME)
    "docx": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "pptx": ("pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    "pdf": ("pdf", "application/pdf"),
    "xlsx": ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "csv": ("csv", "text/csv; charset=utf-8"),
    "json": ("json", "application/json"),
    "md": ("md", "text/markdown; charset=utf-8"),
    "html": ("html", "text/html; charset=utf-8"),
    "svg": ("svg", "image/svg+xml"),
}
LABELS = {"docx": "Word", "pptx": "PowerPoint", "pdf": "PDF", "xlsx": "Excel", "csv": "CSV", "json": "JSON",
          "md": "Markdown", "html": "HTML", "svg": "SVG"}
MAX_SECTIONS, MAX_ROWS, MAX_COLS = 12, 200, 30
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class DocumentError(ValueError):
    pass


# --- Normalisation -------------------------------------------------------------------------------------------------
def _s(v, limit: int = 20000) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return ""
        return f"{v:,.2f}".replace(",", "\u202f").replace(".", ",") if not v.is_integer() else f"{int(v):,}".replace(",", "\u202f")
    if isinstance(v, int) and not isinstance(v, bool):
        return f"{v:,}".replace(",", "\u202f")
    return _CTRL.sub("", str(v))[:limit]


def _x(v, limit: int = 20000) -> str:
    return escape(_s(v, limit))


def _table(t) -> dict | None:
    if not isinstance(t, dict):
        return None
    cols = [str(c) for c in (t.get("colonnes") or [])][:MAX_COLS]
    rows = [r for r in (t.get("lignes") or []) if isinstance(r, dict)][:MAX_ROWS]
    if not cols and rows:
        cols = list(rows[0].keys())[:MAX_COLS]
    return {"colonnes": cols, "lignes": [{c: r.get(c) for c in cols} for r in rows]} if cols else None


def normalize(doc: dict) -> dict:
    """Document validé et borné (sections, lignes, colonnes) ; aucune valeur n'est recalculée."""
    if not isinstance(doc, dict) or not _s(doc.get("titre")).strip():
        raise DocumentError("Document sans titre.")
    secs = []
    for i, s in enumerate((doc.get("sections") or [])[:MAX_SECTIONS], 1):
        if not isinstance(s, dict):
            raise DocumentError(f"Section {i} invalide : objet attendu.")
        g = s.get("graphique") if isinstance(s.get("graphique"), dict) else None
        tab = _table(s.get("tableau")) or (_table(g) if g else None)
        secs.append({"titre": _s(s.get("titre"), 200) or f"Section {i}", "texte": _s(s.get("texte"), 8000),
                     "tableau": tab, "graphique": g,
                     "smartart": s.get("smartart") if isinstance(s.get("smartart"), dict) else None,
                     "kpis": [k for k in (s.get("kpis") or []) if isinstance(k, dict)][:12]})
    if not secs:
        raise DocumentError("Le document doit contenir au moins une section.")
    modele = doc.get("modele") if doc.get("modele") in MODELES else "rapport_analytique"
    return {"titre": _s(doc.get("titre"), 200), "sous_titre": _s(doc.get("sous_titre"), 300), "modele": modele,
            "modele_libelle": MODELES[modele], "producteur": _s(doc.get("producteur"), 200) or "DISCOVERY",
            "utilisateur": _s(doc.get("utilisateur"), 200), "workspace": _s(doc.get("workspace"), 200),
            "date": _s(doc.get("date")) or dt.datetime.now().strftime("%d/%m/%Y %H:%M"),
            "introduction": _s(doc.get("introduction"), 8000), "conclusion": _s(doc.get("conclusion"), 8000),
            "sources": [_s(x, 300) for x in (doc.get("sources") or [])][:30], "sections": secs}


def file_name(title: str, fmt: str) -> str:
    base = re.sub(r"[^A-Za-z0-9À-ÿ_-]+", "_", title or "livrable").strip("_")[:60] or "livrable"
    return f"{base}.{FORMATS[fmt][0]}"


def _meta(d: dict) -> str:
    parts = [d["modele_libelle"], f"produit par {d['producteur']}"]
    if d["utilisateur"]:
        parts.append(f"pour {d['utilisateur']}")
    if d["workspace"]:
        parts.append(f"Workspace {d['workspace']}")
    return " · ".join(parts) + f" · {d['date']}"


def _kpi_line(k: dict) -> str:
    v = k.get("valeur_affichee", k.get("valeur"))
    e = k.get("ecart_affiche") or k.get("ecart")
    return f"{_s(k.get('libelle'))} : {_s(v)}" + (f" ({_s(e)})" if e else "")


def _sa_items(sa: dict) -> list[dict]:
    return [e for e in (sa.get("elements") or []) if isinstance(e, dict)]


# --- Markdown, JSON, CSV -------------------------------------------------------------------------------------------
def _md_table(t: dict) -> list[str]:
    cols = t["colonnes"]
    out = ["| " + " | ".join(c.replace("|", "/") for c in cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(_s(r.get(c), 200).replace("|", "/").replace("\n", " ") for c in cols) + " |"
            for r in t["lignes"]]
    return out


def to_markdown(d: dict) -> bytes:
    m = [f"# {d['titre']}"] + ([f"**{d['sous_titre']}**"] if d["sous_titre"] else []) + [f"_{_meta(d)}_"]
    if d["introduction"]:
        m += ["", d["introduction"]]
    for s in d["sections"]:
        m += ["", f"## {s['titre']}"]
        if s["texte"]:
            m += ["", s["texte"]]
        if s["kpis"]:
            m += [""] + [f"- {_kpi_line(k)}" for k in s["kpis"]]
        if s["smartart"]:
            m += [""] + [f"- {_s(e.get('texte'))}" + (f" — {_s(e.get('detail'))}" if e.get("detail") else "")
                         + (f" (sous {_s(e.get('parent'))})" if e.get("parent") else "") for e in _sa_items(s["smartart"])]
        if s["tableau"]:
            m += [""] + _md_table(s["tableau"])
    if d["conclusion"]:
        m += ["", "## Conclusion", "", d["conclusion"]]
    if d["sources"]:
        m += ["", "## Sources", ""] + [f"- {x}" for x in d["sources"]]
    return ("\n".join(m) + "\n").encode("utf-8")


def to_json(d: dict) -> bytes:
    return json.dumps(d, ensure_ascii=False, indent=2, default=str).encode("utf-8")


def to_csv(d: dict) -> bytes:
    """Tableaux du document (séparateur « ; », UTF-8 avec BOM : ouverture directe dans Excel en français).
    Plusieurs tableaux : une colonne « section » en tête, un bloc d'en-tête par tableau."""
    tabs = [(s["titre"], s["tableau"]) for s in d["sections"] if s["tableau"]]
    if not tabs:
        raise DocumentError("Aucun tableau dans ce livrable : export CSV impossible.")
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    many = len(tabs) > 1
    for n, (title, t) in enumerate(tabs):
        if n:
            w.writerow([])
        w.writerow((["section"] if many else []) + t["colonnes"])
        for r in t["lignes"]:
            vals = ["" if r.get(c) is None else str(r.get(c)) for c in t["colonnes"]]
            w.writerow(([title] if many else []) + [("'" + v) if v[:1] in "=+-@" and not _isnum(v) else v for v in vals])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _isnum(v: str) -> bool:
    try:
        float(v)
        return True
    except ValueError:
        return False


# --- SVG (graphiques, SmartArt, organigrammes) ---------------------------------------------------------------------
def _num(v):
    try:
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return None


def _svg_text(x, y, t, size=12, color=INK, anchor="start", bold=False) -> str:
    weight = ' font-weight="bold"' if bold else ""   # hors f-string : Python < 3.12 (runtime de l'App)
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="Arial, Helvetica, sans-serif" font-size="{size}" '
            f'fill="#{color}" text-anchor="{anchor}"{weight}>{_x(t, 80)}</text>')


def svg_gantt(v: dict, width: int = 760) -> str:
    """Planning : une barre par tâche entre début (y) et fin (fin), axe des dates."""
    from tools.chart_tools import _date
    x, a, b = v.get("x") or "", v.get("y") or "", v.get("fin") or ""
    tasks = [(_s(r.get(x), 40), _date(r.get(a)), _date(r.get(b))) for r in list(v.get("lignes") or [])[:40]]
    tasks = [t for t in tasks if t[1] and t[2] and t[2] >= t[1]]
    height = 70 + 26 * max(len(tasks), 1)
    body = [f'<rect width="{width}" height="{height}" fill="#FFFFFF"/>',
            _svg_text(16, 24, v.get("titre") or "Planning", 15, INK, bold=True)]
    if not tasks:
        body.append(_svg_text(16, 60, "Aucune tâche datée à représenter.", 12))
        return _svg_wrap(body, width, height)
    left, right, top = 190, 20, 48
    t0, t1 = min(t[1] for t in tasks), max(t[2] for t in tasks)
    span = max((t1 - t0).total_seconds(), 86400.0)
    sx = lambda d: left + (d - t0).total_seconds() / span * (width - left - right)  # noqa: E731
    for k in range(5):
        d = t0 + (t1 - t0) * (k / 4)
        px = sx(d)
        body.append(f'<line x1="{px:.1f}" y1="{top - 6}" x2="{px:.1f}" y2="{height - 16}" stroke="#{HAIR}" stroke-width="0.5"/>')
        body.append(_svg_text(px, height - 4, d.date().isoformat(), 10, INK, "middle"))
    for i, (lab, d0, d1) in enumerate(tasks):
        yy = top + 26 * i
        body.append(_svg_text(left - 8, yy + 14, lab, 11, INK, "end"))
        body.append(f'<rect x="{sx(d0):.1f}" y="{yy + 3}" width="{max(sx(d1) - sx(d0), 3):.1f}" height="16" rx="3" '
                    f'fill="#{GREEN if i % 2 == 0 else VIOLET}"/>')
    return _svg_wrap(body, width, height)


def svg_chart(v: dict, width: int = 760, height: int = 380) -> str:
    """Barres, courbes, aires et nuages (camembert rendu en barres) ; tableau : rendu en grille ; planning (gantt)."""
    if v.get("type") == "gantt":
        return svg_gantt(v, width)
    x, y, rows = v.get("x") or "", v.get("y") or "", list(v.get("lignes") or [])[:60]
    pts = [(str(_s(r.get(x), 40)), _num(r.get(y))) for r in rows if _num(r.get(y)) is not None]
    body = [f'<rect width="{width}" height="{height}" fill="#FFFFFF"/>',
            _svg_text(16, 24, v.get("titre") or "Graphique", 15, INK, bold=True)]
    if not pts:
        body.append(_svg_text(16, 60, "Aucune valeur numérique à représenter.", 12))
        return _svg_wrap(body, width, height)
    left, right, top, bottom = 64, 16, 44, 64
    pw, ph = width - left - right, height - top - bottom
    lo, hi = min(0.0, min(p[1] for p in pts)), max(0.0, max(p[1] for p in pts)) or 1.0
    sy = lambda val: top + ph - (val - lo) / ((hi - lo) or 1) * ph  # noqa: E731
    body.append(f'<line x1="{left}" y1="{sy(0):.1f}" x2="{left + pw}" y2="{sy(0):.1f}" stroke="#{INK}" stroke-width="1"/>')
    for k in range(5):
        val = lo + (hi - lo) * k / 4
        body.append(f'<line x1="{left}" y1="{sy(val):.1f}" x2="{left + pw}" y2="{sy(val):.1f}" stroke="#{HAIR}" stroke-width="0.5"/>')
        body.append(_svg_text(left - 6, sy(val) + 4, _s(round(val, 2)), 10, INK, "end"))
    n, kind = len(pts), v.get("type") or "barres"
    step = pw / n
    if kind in ("courbe", "aire", "nuage"):
        xy = [(left + step * (i + 0.5), sy(p[1])) for i, p in enumerate(pts)]
        if kind == "aire":
            poly = " ".join(f"{a:.1f},{b:.1f}" for a, b in xy)
            body.append(f'<polygon points="{xy[0][0]:.1f},{sy(0):.1f} {poly} {xy[-1][0]:.1f},{sy(0):.1f}" fill="#{GREEN}" fill-opacity="0.25"/>')
        if kind != "nuage":
            body.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in xy)}" fill="none" stroke="#{GREEN}" stroke-width="2"/>')
        body += [f'<circle cx="{a:.1f}" cy="{b:.1f}" r="3" fill="#{VIOLET}"/>' for a, b in xy]
    else:
        for i, (_, val) in enumerate(pts):
            y0, y1 = sorted((sy(0), sy(val)))
            body.append(f'<rect x="{left + step * i + step * 0.15:.1f}" y="{y0:.1f}" width="{step * 0.7:.1f}" '
                        f'height="{max(y1 - y0, 0.5):.1f}" fill="#{GREEN if i % 2 == 0 else VIOLET}"/>')
    every = max(1, n // 12)
    for i, (lab, _) in enumerate(pts):
        if i % every == 0:
            cx = left + step * (i + 0.5)
            body.append(f'<text x="{cx:.1f}" y="{top + ph + 14}" font-family="Arial" font-size="10" fill="#{INK}" '
                        f'text-anchor="end" transform="rotate(-35 {cx:.1f} {top + ph + 14})">{_x(lab, 18)}</text>')
    body.append(_svg_text(left, height - 6, f"{x} → {y}", 10, INK))
    return _svg_wrap(body, width, height)


def _box(x, y, w, h, title, detail, fill) -> list[str]:
    out = [f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8" fill="#{fill}"/>']
    words, lines, cur = _s(title, 60).split(), [], ""
    for wd in words:
        if cur and len(cur) + len(wd) + 1 > max(8, int(w / 7.5)):
            lines.append(cur)
            cur = wd
        else:
            cur = f"{cur} {wd}".strip()
    lines = (lines + [cur])[:3]
    for i, ln in enumerate(lines):
        out.append(_svg_text(x + w / 2, y + 20 + i * 15, ln, 12, WHITE, "middle", True))
    if detail:
        out.append(_svg_text(x + w / 2, y + h - 10, _s(detail, 40), 9, WHITE, "middle"))
    return out


def svg_smartart(sa: dict) -> str:
    """Organigramme (éléments avec parent) en arbre ; matrice en 2 x 2 ; processus, cycle, relations en chaîne."""
    items = _sa_items(sa)
    kind = sa.get("forme") or sa.get("type") or ""
    W, H, GAPX, GAPY = 170, 64, 24, 46
    fills = [GREEN, VIOLET, ORANGE, INK]
    body, title = [], _s(sa.get("titre") or "Schéma", 80)
    names = {_s(e.get("texte")) for e in items}
    if any(e.get("parent") and _s(e.get("parent")) in names for e in items):
        kids: dict[str, list[dict]] = {}
        roots = []
        for e in items:
            p = _s(e.get("parent"))
            (kids.setdefault(p, []) if p in names else roots).append(e)
        levels, cur, seen = [], roots, set()
        while cur and len(levels) < 8:
            levels.append(cur)
            seen |= {_s(e.get("texte")) for e in cur}
            cur = [k for e in cur for k in kids.get(_s(e.get("texte")), []) if _s(k.get("texte")) not in seen]
        width = max(len(lv) for lv in levels) * (W + GAPX) + GAPX
        height = len(levels) * (H + GAPY) + 50
        pos = {}
        for li, lv in enumerate(levels):
            off = (width - len(lv) * (W + GAPX) + GAPX) / 2
            for i, e in enumerate(lv):
                pos[_s(e.get("texte"))] = (off + i * (W + GAPX), 44 + li * (H + GAPY))
        for e in items:
            a, b = pos.get(_s(e.get("parent"))), pos.get(_s(e.get("texte")))
            if a and b:
                body.append(f'<line x1="{a[0] + W / 2:.1f}" y1="{a[1] + H:.1f}" x2="{b[0] + W / 2:.1f}" y2="{b[1]:.1f}" stroke="#{INK}" stroke-width="1.2"/>')
        for li, lv in enumerate(levels):
            for e in lv:
                x0, y0 = pos[_s(e.get("texte"))]
                body += _box(x0, y0, W, H, e.get("texte"), e.get("detail"), fills[li % len(fills)])
    elif kind == "matrice" and len(items) == 4:
        width, height = 2 * (W + 40) + 40, 2 * (H + 50) + 60
        for i, e in enumerate(items):
            body += _box(40 + (i % 2) * (W + 40), 50 + (i // 2) * (H + 50), W + 20, H + 30, e.get("texte"), e.get("detail"), fills[i])
    else:
        per = 4
        width = min(len(items), per) * (W + GAPX + 20) + GAPX
        height = math.ceil(len(items) / per) * (H + GAPY) + 50
        for i, e in enumerate(items):
            x0, y0 = GAPX + (i % per) * (W + GAPX + 20), 44 + (i // per) * (H + GAPY)
            body += _box(x0, y0, W, H, e.get("texte"), e.get("detail"), fills[i % 2])
            if i + 1 < len(items) and (i + 1) % per:
                body.append(f'<path d="M{x0 + W + 4:.1f},{y0 + H / 2:.1f} l{GAPX + 8},0" stroke="#{INK}" stroke-width="1.5" marker-end="url(#arr)"/>')
    body.insert(0, _svg_text(16, 24, title, 15, INK, bold=True))
    body.insert(0, f'<rect width="{width}" height="{height}" fill="#FFFFFF"/>')
    return _svg_wrap(body, int(width), int(height))


def _svg_wrap(body: list[str], w: int, h: int) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<defs><marker id="arr" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto">'
            f'<path d="M0,0 L6,3 L0,6 z" fill="#{INK}"/></marker></defs>' + "".join(body) + "</svg>")


def to_svg(d: dict) -> bytes:
    """Visuels du document (graphiques, SmartArt, organigrammes) empilés dans un seul SVG."""
    parts = []
    for s in d["sections"]:
        if s["smartart"]:
            parts.append(svg_smartart(s["smartart"]))
        if s["graphique"] and (s["graphique"].get("type") or "tableau") != "tableau":
            parts.append(svg_chart(s["graphique"]))
    if not parts:
        raise DocumentError("Aucun graphique ni schéma dans ce livrable : export SVG impossible.")
    if len(parts) == 1:
        return parts[0].encode("utf-8")
    sizes = [tuple(int(v) for v in re.search(r'width="(\d+)" height="(\d+)"', p).groups()) for p in parts]
    W, y, inner = max(w for w, _ in sizes), 0, []
    for p, (_, h) in zip(parts, sizes):
        inner.append(f'<g transform="translate(0,{y})">{p}</g>')
        y += h + 16
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{y}" viewBox="0 0 {W} {y}">'
            + "".join(inner) + "</svg>").encode("utf-8")


# --- Word (.docx) --------------------------------------------------------------------------------------------------
_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _wp(text: str, style: str = "", color: str = "", bold: bool = False, size: int = 0) -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    rpr = "".join(x for x in ("<w:b/>" if bold else "", f'<w:color w:val="{color}"/>' if color else "",
                              f'<w:sz w:val="{size}"/>' if size else ""))
    runs = []
    for i, line in enumerate(_s(text).split("\n")):
        runs.append(("<w:r><w:br/></w:r>" if i else "") +
                    f'<w:r>{"<w:rPr>" + rpr + "</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{escape(line)}</w:t></w:r>')
    return f"<w:p>{ppr}{''.join(runs)}</w:p>"


def _wtable(t: dict) -> str:
    cols = t["colonnes"]
    w = max(600, 9600 // max(1, len(cols)))

    def cell(v, head=False):
        shd = f'<w:shd w:val="clear" w:color="auto" w:fill="{GREEN}"/>' if head else ""
        rpr = f'<w:rPr><w:b/><w:color w:val="{WHITE}"/><w:sz w:val="18"/></w:rPr>' if head else '<w:rPr><w:sz w:val="18"/></w:rPr>'
        return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{shd}</w:tcPr><w:p><w:r>{rpr}'
                f'<w:t xml:space="preserve">{_x(v, 500)}</w:t></w:r></w:p></w:tc>')
    border = "".join(f'<w:{b} w:val="single" w:sz="4" w:color="{HAIR}"/>' for b in ("top", "left", "bottom", "right", "insideH", "insideV"))
    rows = ["<w:tr>" + "".join(cell(c, True) for c in cols) + "</w:tr>"]
    rows += ["<w:tr>" + "".join(cell(r.get(c)) for c in cols) + "</w:tr>" for r in t["lignes"]]
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for _ in cols)
    return (f'<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>{border}</w:tblBorders></w:tblPr>'
            f'<w:tblGrid>{grid}</w:tblGrid>{"".join(rows)}</w:tbl>' + _wp(""))


def _core(title: str, creator: str) -> str:
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{_x(title, 200)}</dc:title><dc:creator>{_x(creator, 200)}</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created></cp:coreProperties>')


_DOCX_STYLES = (
    f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {_W}>'
    '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
    f'<w:sz w:val="21"/><w:color w:val="{INK}"/><w:lang w:val="fr-FR"/></w:rPr></w:rPrDefault>'
    '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
    '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/>'
    f'<w:pPr><w:pBdr><w:bottom w:val="single" w:sz="18" w:space="4" w:color="{GREEN}"/></w:pBdr></w:pPr>'
    f'<w:rPr><w:b/><w:sz w:val="44"/><w:color w:val="{INK}"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>'
    f'<w:pPr><w:keepNext/><w:spacing w:before="280" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:sz w:val="30"/><w:color w:val="{VIOLET}"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Subtitle"><w:name w:val="Subtitle"/><w:basedOn w:val="Normal"/>'
    f'<w:rPr><w:i/><w:sz w:val="20"/><w:color w:val="{INK}"/></w:rPr></w:style></w:styles>')


def to_docx(d: dict) -> bytes:
    b = [_wp(d["titre"], "Title")]
    if d["sous_titre"]:
        b.append(_wp(d["sous_titre"], "Subtitle"))
    b.append(_wp(_meta(d), "Subtitle"))
    if d["introduction"]:
        b.append(_wp(d["introduction"]))
    for s in d["sections"]:
        b.append(_wp(s["titre"], "Heading1"))
        if s["texte"]:
            b.append(_wp(s["texte"]))
        for k in s["kpis"]:
            b.append(_wp("■ " + _kpi_line(k), color=GREEN, bold=True))
        if s["smartart"]:
            for e in _sa_items(s["smartart"]):
                b.append(_wp(("    " if e.get("parent") else "") + "• " + _s(e.get("texte"))
                             + (f" — {_s(e.get('detail'))}" if e.get("detail") else "")))
        if s["tableau"]:
            b.append(_wtable(s["tableau"]))
    if d["conclusion"]:
        b += [_wp("Conclusion", "Heading1"), _wp(d["conclusion"])]
    if d["sources"]:
        b += [_wp("Sources", "Heading1")] + [_wp("• " + x) for x in d["sources"]]
    body = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {_W}><w:body>{"".join(b)}'
            '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" '
            'w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                   '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                   '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
        z.writestr("word/_rels/document.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("word/document.xml", body)
        z.writestr("word/styles.xml", _DOCX_STYLES)
        z.writestr("docProps/core.xml", _core(d["titre"], d["producteur"]))
    return buf.getvalue()


# --- PowerPoint (.pptx) --------------------------------------------------------------------------------------------
_NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
       'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
_EMU = 12700  # 1 pt
SW, SH = 12192000, 6858000
_GRP = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'


def _run(text, size, color=INK, bold=False) -> str:
    b = ' b="1"' if bold else ""   # hors f-string : Python < 3.12 (runtime de l'App)
    return (f'<a:r><a:rPr lang="fr-FR" sz="{size}"{b} dirty="0"><a:solidFill>'
            f'<a:srgbClr val="{color}"/></a:solidFill><a:latin typeface="Calibri"/></a:rPr><a:t>{_x(text, 1500)}</a:t></a:r>')


def _sp(sid, x, y, w, h, paras: list[str], fill: str = "") -> str:
    f = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="Zone {sid}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{f}</p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square" lIns="91440" tIns="45720" rIns="91440" bIns="45720"><a:normAutofit/></a:bodyPr><a:lstStyle/>'
            + "".join(f"<a:p>{p}</a:p>" for p in (paras or [""])) + "</p:txBody></p:sp>")


def _ptable(sid, x, y, w, t: dict, max_rows: int = 10) -> str:
    cols = t["colonnes"][:6]
    rows = t["lignes"][:max_rows]
    cw = w // max(1, len(cols))

    def tc(v, head):
        fill = f'<a:solidFill><a:srgbClr val="{GREEN if head else WHITE}"/></a:solidFill>'
        ln = "".join(f'<a:{b} w="6350"><a:solidFill><a:srgbClr val="{HAIR}"/></a:solidFill></a:{b}>' for b in ("lnL", "lnR", "lnT", "lnB"))
        return (f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p>{_run(_s(v, 60), 1100, WHITE if head else INK, head)}</a:p></a:txBody>'
                f'<a:tcPr>{ln}{fill}</a:tcPr></a:tc>')
    trs = [f'<a:tr h="320040">{"".join(tc(c, True) for c in cols)}</a:tr>']
    trs += [f'<a:tr h="320040">{"".join(tc(r.get(c), False) for c in cols)}</a:tr>' for r in rows]
    h = 320040 * len(trs)
    return (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{sid}" name="Tableau {sid}"/><p:cNvGraphicFramePr>'
            '<a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></p:xfrm><a:graphic>'
            '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr firstRow="1"/>'
            f'<a:tblGrid>{"".join(f"<a:gridCol w={chr(34)}{cw}{chr(34)}/>" for _ in cols)}</a:tblGrid>{"".join(trs)}</a:tbl>'
            '</a:graphicData></a:graphic></p:graphicFrame>')


def _slide(shapes: list[str]) -> str:
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sld {_NS}><p:cSld><p:spTree>{_GRP}'
            f'{"".join(shapes)}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


def _bar(sid) -> str:   # bandeau vert DISCOVERY en tête de diapositive
    return _sp(sid, 0, 0, SW, 120000, [""], GREEN)


def _slides(d: dict) -> list[str]:
    m = 457200
    out = [_slide([_sp(2, 0, 0, SW, SH, [""], INK), _sp(3, 0, 0, 228600, SH, [""], GREEN),
                   _sp(4, m * 2, 2000000, SW - m * 4, 1300000, [_run(d["titre"], 4000, WHITE, True)]),
                   _sp(5, m * 2, 3400000, SW - m * 4, 700000, [_run(d["sous_titre"] or d["modele_libelle"], 2000, GREEN)]),
                   _sp(6, m * 2, 5600000, SW - m * 4, 600000, [_run(_meta(d), 1200, WHITE)])])]
    if d["introduction"]:
        out.append(_slide([_bar(2), _sp(3, m, 300000, SW - 2 * m, 700000, [_run("Synthèse", 2800, VIOLET, True)]),
                           _sp(4, m, 1100000, SW - 2 * m, 5200000, [_run(x, 1600) for x in d["introduction"][:1800].split("\n") if x.strip()])]))
    for s in d["sections"]:
        shapes = [_bar(2), _sp(3, m, 300000, SW - 2 * m, 700000, [_run(s["titre"], 2800, VIOLET, True)])]
        paras = [_run(x, 1400) for x in s["texte"][:900].split("\n") if x.strip()]
        paras += [_run("■ " + _kpi_line(k), 1400, GREEN, True) for k in s["kpis"][:6]]
        if s["smartart"]:
            paras += [_run(("   " if e.get("parent") else "") + "• " + _s(e.get("texte")), 1300) for e in _sa_items(s["smartart"])[:12]]
        y = 1100000
        if paras:
            hh = 1700000 if s["tableau"] else 5200000
            shapes.append(_sp(4, m, y, SW - 2 * m, hh, paras))
            y += hh + 100000
        if s["tableau"]:
            shapes.append(_ptable(5, m, y, SW - 2 * m, s["tableau"], 10 if paras else 14))
            if len(s["tableau"]["lignes"]) > (10 if paras else 14) or len(s["tableau"]["colonnes"]) > 6:
                shapes.append(_sp(6, m, SH - 450000, SW - 2 * m, 350000,
                                  [_run("Extrait du tableau : données complètes dans l'export Excel ou CSV.", 1000, ORANGE)]))
        out.append(_slide(shapes))
    if d["conclusion"]:
        out.append(_slide([_bar(2), _sp(3, m, 300000, SW - 2 * m, 700000, [_run("Conclusion", 2800, VIOLET, True)]),
                           _sp(4, m, 1100000, SW - 2 * m, 5200000, [_run(x, 1600) for x in d["conclusion"][:1800].split("\n") if x.strip()])]))
    return out


_THEME = (
    f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="DISCOVERY">'
    '<a:themeElements><a:clrScheme name="DISCOVERY">'
    f'<a:dk1><a:srgbClr val="{INK}"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
    f'<a:dk2><a:srgbClr val="{INK}"/></a:dk2><a:lt2><a:srgbClr val="F4F5F1"/></a:lt2>'
    f'<a:accent1><a:srgbClr val="{GREEN}"/></a:accent1><a:accent2><a:srgbClr val="{VIOLET}"/></a:accent2>'
    f'<a:accent3><a:srgbClr val="{ORANGE}"/></a:accent3><a:accent4><a:srgbClr val="4D7A00"/></a:accent4>'
    '<a:accent5><a:srgbClr val="5A3A80"/></a:accent5><a:accent6><a:srgbClr val="9AA092"/></a:accent6>'
    f'<a:hlink><a:srgbClr val="{VIOLET}"/></a:hlink><a:folHlink><a:srgbClr val="5A3A80"/></a:folHlink></a:clrScheme>'
    '<a:fontScheme name="DISCOVERY"><a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
    '<a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
    '<a:fmtScheme name="DISCOVERY"><a:fillStyleLst>' + '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3 +
    '</a:fillStyleLst><a:lnStyleLst>' + '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>' * 3 +
    '</a:lnStyleLst><a:effectStyleLst>' + '<a:effectStyle><a:effectLst/></a:effectStyle>' * 3 +
    '</a:effectStyleLst><a:bgFillStyleLst>' + '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3 +
    '</a:bgFillStyleLst></a:fmtScheme></a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/></a:theme>')
_CLRMAP = ('bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" '
           'accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"')
_RELS = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
_RT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"


def to_pptx(d: dict) -> bytes:
    slides = _slides(d)
    pml = "application/vnd.openxmlformats-officedocument.presentationml."
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   f'<Override PartName="/ppt/presentation.xml" ContentType="{pml}presentation.main+xml"/>'
                   f'<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="{pml}slideMaster+xml"/>'
                   f'<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="{pml}slideLayout+xml"/>'
                   '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
                   + "".join(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="{pml}slide+xml"/>' for i in range(1, len(slides) + 1))
                   + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
        z.writestr("_rels/.rels", _RELS + f'<Relationship Id="rId1" Type="{_RT}officeDocument" Target="ppt/presentation.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
        z.writestr("ppt/presentation.xml",
                   f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:presentation {_NS} saveSubsetFonts="1">'
                   '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>'
                   + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, len(slides) + 1))
                   + f'</p:sldIdLst><p:sldSz cx="{SW}" cy="{SH}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
        z.writestr("ppt/_rels/presentation.xml.rels", _RELS
                   + f'<Relationship Id="rId1" Type="{_RT}slideMaster" Target="slideMasters/slideMaster1.xml"/>'
                   + "".join(f'<Relationship Id="rId{i + 1}" Type="{_RT}slide" Target="slides/slide{i}.xml"/>' for i in range(1, len(slides) + 1))
                   + f'<Relationship Id="rId{len(slides) + 2}" Type="{_RT}theme" Target="theme/theme1.xml"/></Relationships>')
        z.writestr("ppt/slideMasters/slideMaster1.xml",
                   f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sldMaster {_NS}><p:cSld><p:bg><p:bgPr>'
                   '<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
                   f'<p:spTree>{_GRP}</p:spTree></p:cSld><p:clrMap {_CLRMAP}/>'
                   '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
        z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", _RELS
                   + f'<Relationship Id="rId1" Type="{_RT}slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
                   f'<Relationship Id="rId2" Type="{_RT}theme" Target="../theme/theme1.xml"/></Relationships>')
        z.writestr("ppt/slideLayouts/slideLayout1.xml",
                   f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sldLayout {_NS} type="blank" preserve="1">'
                   f'<p:cSld name="Vide"><p:spTree>{_GRP}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
        z.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", _RELS
                   + f'<Relationship Id="rId1" Type="{_RT}slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>')
        z.writestr("ppt/theme/theme1.xml", _THEME)
        for i, s in enumerate(slides, 1):
            z.writestr(f"ppt/slides/slide{i}.xml", s)
            z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", _RELS
                       + f'<Relationship Id="rId1" Type="{_RT}slideLayout" Target="../slideLayouts/slideLayout1.xml"/></Relationships>')
        z.writestr("docProps/core.xml", _core(d["titre"], d["producteur"]))
    return buf.getvalue()


# --- PDF -----------------------------------------------------------------------------------------------------------
def _rgb(h: str) -> str:
    return " ".join(f"{int(h[i:i + 2], 16) / 255:.3f}" for i in (0, 2, 4))


def _pdf_str(t: str) -> str:
    b = _s(t).replace("\u202f", " ").replace("\u2212", "-").encode("cp1252", "replace")
    return "(" + b.decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


class _Pdf:
    """Mise en page A4 minimale : titres, paragraphes justifiés à gauche, tableaux, sauts de page automatiques."""
    W, H, M = 595, 842, 50

    def __init__(self, footer: str):
        self.pages: list[list[str]] = []
        self.footer = footer
        self.new_page()

    def new_page(self):
        self.pages.append([])
        self.y = self.H - self.M

    def need(self, h):
        if self.y - h < self.M + 20:
            self.new_page()

    def rect(self, x, y, w, h, color):
        self.pages[-1].append(f"{_rgb(color)} rg {x:.1f} {y:.1f} {w:.1f} {h:.1f} re f")

    def text(self, x, y, t, size=10, bold=False, color=INK):
        self.pages[-1].append(f"BT /{'F2' if bold else 'F1'} {size} Tf {_rgb(color)} rg {x:.1f} {y:.1f} Td {_pdf_str(t)} Tj ET")

    @staticmethod
    def width(t, size):
        return len(_s(t)) * size * 0.5

    def para(self, t, size=10, bold=False, color=INK, gap=4):
        maxw = self.W - 2 * self.M
        for raw in _s(t).split("\n"):
            words, line = raw.split(), ""
            lines = []
            for w in words:
                if line and self.width(line + " " + w, size) > maxw:
                    lines.append(line)
                    line = w
                else:
                    line = f"{line} {w}".strip()
            lines.append(line)
            for ln in lines:
                self.need(size + 3)
                self.y -= size + 3
                self.text(self.M, self.y, ln, size, bold, color)
        self.y -= gap

    def heading(self, t):
        self.need(40)
        self.y -= 10
        self.para(t, 14, True, VIOLET, 2)
        self.pages[-1].append(f"{_rgb(GREEN)} RG 1.2 w {self.M} {self.y:.1f} m {self.M + 60} {self.y:.1f} l S")
        self.y -= 6

    def table(self, t: dict, max_rows: int = 60):
        cols = t["colonnes"][:8]
        cw = (self.W - 2 * self.M) / max(1, len(cols))
        chars = max(4, int(cw / (8 * 0.5)) - 1)

        def row(vals, head):
            self.need(16)
            self.y -= 15
            if head:
                self.rect(self.M, self.y - 3, self.W - 2 * self.M, 15, GREEN)
            for i, v in enumerate(vals):
                self.text(self.M + i * cw + 3, self.y + 1, _s(v)[:chars], 8, head, WHITE if head else INK)
            if not head:
                self.pages[-1].append(f"{_rgb(HAIR)} RG 0.4 w {self.M} {self.y - 3:.1f} m {self.W - self.M} {self.y - 3:.1f} l S")
        row(cols, True)
        for r in t["lignes"][:max_rows]:
            row([r.get(c) for c in cols], False)
        if len(t["lignes"]) > max_rows or len(t["colonnes"]) > 8:
            self.y -= 4
            self.para(f"Extrait : {min(len(t['lignes']), max_rows)} ligne(s) sur {len(t['lignes'])}, "
                      f"{len(cols)} colonne(s) sur {len(t['colonnes'])} ; données complètes dans l'export Excel ou CSV.", 8, False, ORANGE)
        self.y -= 6

    def build(self) -> bytes:
        objs = ["<< /Type /Catalog /Pages 2 0 R >>", None,
                "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
                "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
        kids = []
        n = len(self.pages)
        for i, ops in enumerate(self.pages, 1):
            foot = (f"BT /F1 8 Tf {_rgb(INK)} rg {self.M} 25 Td {_pdf_str(self.footer[:110])} Tj ET "
                    f"BT /F1 8 Tf {self.W - self.M - 40} 25 Td {_pdf_str(f'{i} / {n}')} Tj ET")
            stream = (f"{_rgb(GREEN)} rg 0 {self.H - 8} {self.W} 8 re f " + "\n".join(ops) + "\n" + foot).encode("latin-1")
            objs.append(f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream")
            content_id = len(objs)
            objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.W} {self.H}] "
                        f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>")
            kids.append(len(objs))
        objs[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>"
        out, offs = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
        for i, o in enumerate(objs, 1):
            offs.append(len(out))
            body = o if isinstance(o, bytes) else o.encode("latin-1")
            out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
        out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
        out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        return bytes(out)


def to_pdf(d: dict) -> bytes:
    p = _Pdf(f"{d['titre']} — {d['modele_libelle']} — DISCOVERY")
    p.y -= 10
    p.para(d["titre"], 22, True, INK, 2)
    if d["sous_titre"]:
        p.para(d["sous_titre"], 12, False, VIOLET, 2)
    p.para(_meta(d), 9, False, INK, 10)
    if d["introduction"]:
        p.para(d["introduction"], 10)
    for s in d["sections"]:
        p.heading(s["titre"])
        if s["texte"]:
            p.para(s["texte"], 10)
        for k in s["kpis"]:
            p.para("■ " + _kpi_line(k), 10, True, GREEN, 1)
        if s["smartart"]:
            for e in _sa_items(s["smartart"]):
                p.para(("     " if e.get("parent") else "") + "• " + _s(e.get("texte"))
                       + (f" — {_s(e.get('detail'))}" if e.get("detail") else ""), 10, False, INK, 1)
        if s["tableau"]:
            p.table(s["tableau"])
    if d["conclusion"]:
        p.heading("Conclusion")
        p.para(d["conclusion"], 10)
    if d["sources"]:
        p.heading("Sources")
        for x in d["sources"]:
            p.para("• " + x, 9, False, INK, 1)
    return p.build()


# --- HTML et Excel : générateurs existants réutilisés --------------------------------------------------------------
def to_html(d: dict) -> bytes:
    from tools.hakim_report_tools import build_report
    visuals, secs = {}, []
    for i, s in enumerate(d["sections"], 1):
        txt = s["texte"] + ("\n" + "\n".join(_kpi_line(k) for k in s["kpis"]) if s["kpis"] else "")
        sec = {"titre": s["titre"], "texte": txt}
        v = s["graphique"] or ({"type": "tableau", "titre": s["titre"], **s["tableau"], "x": "", "y": "",
                                 "requete": "", "tronque": False} if s["tableau"] else None)
        if v:
            visuals[f"S{i}"], sec["visuel_id"] = v, f"S{i}"
        secs.append(sec)
    r = build_report(d["titre"], secs, visuals, d["utilisateur"] or "utilisateur", d["introduction"], d["conclusion"],
                     auteur=d["producteur"])
    return r["html"].encode("utf-8")


def to_xlsx(d: dict) -> bytes:
    from tools import excel_tools as XT
    used, sheets = set(), []
    for s in d["sections"]:
        t = s["tableau"]
        if t:
            sheets.append({"nom": XT.sheet_name(s["titre"], used), "colonnes": t["colonnes"],
                           "lignes": [[XT._draft_value(r.get(c)) for c in t["colonnes"]] for r in t["lignes"]]})
    if not sheets:
        raise DocumentError("Aucun tableau dans ce livrable : export Excel impossible.")
    info = [["Titre", d["titre"]], ["Modèle", d["modele_libelle"]], ["Producteur", d["producteur"]],
            ["Utilisateur", d["utilisateur"]], ["Date", d["date"]]] + [["Source", x] for x in d["sources"]]
    return XT.build_workbook(sheets, info)


RENDERERS = {"docx": to_docx, "pptx": to_pptx, "pdf": to_pdf, "xlsx": to_xlsx, "csv": to_csv, "json": to_json,
             "md": to_markdown, "html": to_html, "svg": to_svg}


def available(d: dict) -> list[str]:
    """Formats possibles pour ce document (CSV et Excel : au moins un tableau ; SVG : un graphique ou un schéma)."""
    tab = any(s["tableau"] for s in d["sections"])
    vis = any(s["smartart"] or (s["graphique"] and (s["graphique"].get("type") or "tableau") != "tableau") for s in d["sections"])
    return [f for f in FORMATS if (f not in ("csv", "xlsx") or tab) and (f != "svg" or vis)]


def render(doc: dict, fmt: str) -> tuple[str, str, bytes]:
    """(nom de fichier, type MIME, contenu) ; le document n'est jamais recalculé."""
    if fmt not in RENDERERS:
        raise DocumentError(f"Format inconnu : {fmt}. Formats possibles : {', '.join(FORMATS)}.")
    d = normalize(doc)
    return file_name(d["titre"], fmt), FORMATS[fmt][1], RENDERERS[fmt](d)
