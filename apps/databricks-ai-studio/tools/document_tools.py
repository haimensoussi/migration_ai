"""Outil generate_document (catalogue, tous les agents) : livrable multi-formats (Word, PowerPoint, PDF, Excel, CSV,
JSON, Markdown, HTML, SVG) à partir d'un résultat structuré.

- Mêmes règles que generate_report : chaque tableau ou graphique vient d'une requête SELECT contrôlée
  (build_chart : lecture seule, tables autorisées, droits de l'utilisateur) ; les chiffres sont calculés par
  l'application. Un tableau rédigé (colonnes, lignes) ou un schéma (SmartArt, organigramme) est marqué « rédigé ».
- Le document structuré est conservé (clé « _ui_document ») : chaque format est généré à la demande, sans relancer
  les requêtes ni le modèle (tools.document_formats).
"""
from __future__ import annotations

import re

from backend.tool_registry import ToolContext, ToolError
from tools import document_formats as DF
from tools.chart_tools import CHART_KINDS, build_chart

DRAFT = "Contenu rédigé par l'assistant, non issu des données : à relire et valider"
_FROM = re.compile(r"\b(?:from|join)\s+([`\w.]+)", re.I)


def _sources(queries: list[str], given) -> list[str]:
    out = [str(x) for x in (given or []) if str(x).strip()]
    for q in queries:
        for t in _FROM.findall(q or ""):
            t = t.strip("`")
            if "." in t and t not in out:
                out.append(t)
    return out[:30]


def build_document(ctx: ToolContext, titre: str, sections: list, modele: str = "rapport_analytique", sous_titre: str = "",
                   introduction: str = "", conclusion: str = "", sources: list | None = None) -> dict:
    if not str(titre or "").strip():
        raise ToolError("Titre du livrable manquant.")
    if not sections or not isinstance(sections, list):
        raise ToolError("Le livrable doit contenir au moins une section.")
    if len(sections) > DF.MAX_SECTIONS:
        raise ToolError(f"{DF.MAX_SECTIONS} sections au plus.")
    if modele and modele not in DF.MODELES:
        raise ToolError(f"Modèle inconnu : {modele}. Modèles : {', '.join(DF.MODELES)}.")
    secs, queries = [], []
    for i, sec in enumerate(sections, 1):
        if not isinstance(sec, dict):
            raise ToolError(f"Section {i} invalide : objet attendu (titre, texte, requete, tableau, smartart).")
        s = {"titre": sec.get("titre") or f"Section {i}", "texte": sec.get("texte") or ""}
        q = str(sec.get("requete") or "").strip()
        if q:
            kind = sec.get("type") or "tableau"
            if kind not in CHART_KINDS:
                raise ToolError(f"Section {i} : type inconnu « {kind} » ({', '.join(CHART_KINDS)}).")
            try:
                s["graphique"] = build_chart(ctx, s["titre"], q, kind, sec.get("x") or "", sec.get("y") or "",
                                             sec.get("couleur") or "", sec.get("limite") or 200, sec.get("fin") or "")
            except ToolError as e:
                raise ToolError(f"Section {i} « {s['titre']} » : {e}") from e
            queries.append(q)
        elif isinstance(sec.get("tableau"), dict):
            t = DF._table(sec["tableau"])
            if not t:
                raise ToolError(f"Section {i} : tableau sans colonnes.")
            s["tableau"] = t
            s["texte"] = (s["texte"] + "\n" if s["texte"] else "") + f"({DRAFT}.)"
        if isinstance(sec.get("smartart"), dict):
            sa = sec["smartart"]
            els = [e if isinstance(e, dict) else {"texte": e} for e in (sa.get("elements") or [])][:30]
            if not els:
                raise ToolError(f"Section {i} : schéma sans éléments.")
            s["smartart"] = {"type": "smartart", "forme": sa.get("forme") or "processus", "titre": sa.get("titre") or s["titre"],
                             "elements": [{"texte": str(e.get("texte") or "")[:60], "detail": str(e.get("detail") or "")[:140],
                                           "parent": str(e.get("parent") or "")[:60]} for e in els if e.get("texte")],
                             "liens": []}
        secs.append(s)
    doc = {"titre": titre, "sous_titre": sous_titre, "modele": modele or "rapport_analytique",
           "producteur": ctx.agent_id or "DISCOVERY", "utilisateur": ctx.user_email or "",
           "introduction": introduction, "conclusion": conclusion, "sources": _sources(queries, sources), "sections": secs}
    try:
        return DF.normalize(doc)
    except DF.DocumentError as e:
        raise ToolError(str(e)) from e


def generate_document(ctx: ToolContext, titre: str, sections: list, formats: list | None = None,
                      modele: str = "rapport_analytique", sous_titre: str = "", introduction: str = "",
                      conclusion: str = "", sources: list | None = None) -> dict:
    fmts = [str(f).lower().lstrip(".") for f in (formats or ["docx"])]
    fmts = [{"word": "docx", "powerpoint": "pptx", "excel": "xlsx", "markdown": "md"}.get(f, f) for f in fmts]
    bad = [f for f in fmts if f not in DF.FORMATS]
    if bad:
        raise ToolError(f"Format(s) inconnu(s) : {', '.join(bad)}. Formats : {', '.join(DF.FORMATS)}.")
    d = build_document(ctx, titre, sections, modele, sous_titre, introduction, conclusion, sources)
    possible = DF.available(d)
    refused = [f for f in fmts if f not in possible]
    if refused:
        raise ToolError(f"Format(s) non applicable(s) à ce contenu : {', '.join(refused)} (CSV et Excel : un tableau ; "
                        f"SVG : un graphique ou un schéma). Formats possibles : {', '.join(possible)}.")
    sizes = {}
    for f in fmts:                       # contrôle : chaque format demandé se génère réellement
        try:
            sizes[f] = len(DF.render(d, f)[2])
        except DF.DocumentError as e:
            raise ToolError(str(e)) from e
    return {"titre": d["titre"], "modele": d["modele_libelle"], "formats": fmts, "autres_formats": possible,
            "sections": [{"titre": s["titre"], "lignes": len((s["tableau"] or {}).get("lignes") or [])} for s in d["sections"]],
            "sources": d["sources"],
            "affichage": "Les boutons de téléchargement et l'aperçu s'affichent sous la réponse ; tous les autres formats "
                         "sont disponibles sans nouveau calcul.",
            "note": "Les tableaux viennent des requêtes exécutées par l'application : ne citer que ces chiffres.",
            "_ui_document": {"document": d, "formats": fmts, "tailles": sizes}}
