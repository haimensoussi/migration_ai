"""Sorties de HAKIM pour l'interface React : fichiers Excel et resultats de l'Agent Mesh (demander_a_equipe).

Equivalent de views/hakim.handle (champs excels et mesh) et de ui/chat_panel._show_event / _show_delegation.
Les contenus lourds (Excel en base64, lignes des graphiques) restent dans l'etat serveur de la conversation ;
le message affiche n'en porte que des references, chargees a la demande (/api/hakim/files, /api/hakim/visuals).
Les visuels de l'equipe sont ranges a part (mesh_visuals) : s["visuals"] reste celui de HAKIM (generer_rapport).
"""
from __future__ import annotations

from typing import Any


def register_excel(s: dict, x: dict | None) -> dict | None:
    """Conserve le fichier produit par export_excel et renvoie sa reference affichable."""
    if not x or not x.get("contenu_b64"):
        return None
    files = s.setdefault("files", {})
    fid = f"F{len(files) + 1}"
    files[fid] = {"titre": x.get("titre", ""), "nom_fichier": x.get("nom_fichier") or "export.xlsx",
                  "contenu_b64": x["contenu_b64"]}
    return {"id": fid, "titre": files[fid]["titre"], "nom_fichier": files[fid]["nom_fichier"]}


def file(s: dict, fid: str) -> dict | None:
    return (s.get("files") or {}).get(fid)


def _register_visual(s: dict, v: dict) -> str:
    vis = s.setdefault("mesh_visuals", {})
    vid = f"M{len(vis) + 1}"
    vis[vid] = {**v, "id": vid}
    return vid


def _chart(s: dict, c: dict | None) -> str | None:
    return _register_visual(s, c) if isinstance(c, dict) and c.get("type") else None


def _smartart(s: dict, sa: dict | None) -> str | None:
    if not isinstance(sa, dict) or not sa.get("elements"):
        return None
    return _register_visual(s, {**sa, "type": "smartart", "forme": sa.get("forme") or sa.get("type")})


def _map(s: dict, m: dict | None, query: str, who: str) -> str | None:
    if not isinstance(m, dict):
        return None
    return _register_visual(s, {"type": "carte", "titre": f"Carte produite par {who}" if who else "Carte",
                                "requete": query or m.get("_ui_query", ""), "carte": m})


def _kpi(k: dict | None) -> dict | None:
    if not isinstance(k, dict):
        return None
    return {"titre": k.get("titre", ""), "reference": k.get("libelle_reference") or "", "requete": k.get("requete", ""),
            "indicateurs": [{"libelle": it.get("libelle", ""), "valeur": it.get("valeur_affichee", it.get("valeur")),
                             "ecart": it.get("ecart_affiche")} for it in k.get("indicateurs") or []]}


def _report(s: dict, r: dict | None) -> dict | None:
    """Rapport produit par un agent de l'equipe : conserve cote serveur (affichage et telechargement HTML / Markdown)."""
    if not isinstance(r, dict):
        return None
    reps = s.setdefault("mesh_reports", {})
    rid = f"MR{len(reps) + 1}"
    reps[rid] = {"titre": r.get("titre", ""), "markdown": r.get("markdown", ""), "html": r.get("html", "")}
    return {"id": rid, "titre": reps[rid]["titre"]}


def report_file_name(title: str) -> str:
    """Meme nom de fichier que ui/report_view.render_report (Streamlit)."""
    return "".join(ch if ch.isalnum() else "_" for ch in title or "")[:60] or "rapport"


def register_document(s: dict, x: dict | None, producer: str = "") -> dict | None:
    """Livrable multi-formats (generate_document) : le document structuré reste côté serveur ; chaque format est
    généré à la demande (/api/hakim/documents/{id}/download), sans nouveau calcul."""
    if not isinstance(x, dict) or not isinstance(x.get("document"), dict):
        return None
    from tools import document_formats as DF
    try:
        d = DF.normalize({**x["document"], "producteur": producer or x.get("producteur") or x["document"].get("producteur")})
    except DF.DocumentError:
        return None
    docs = s.setdefault("documents", {})
    did = f"D{len(docs) + 1}"
    docs[did] = {"document": d, "formats": list(x.get("formats") or []), "ref": ""}
    return {"id": did, "titre": d["titre"], "modele": d["modele_libelle"], "producteur": d["producteur"],
            "formats": docs[did]["formats"], "disponibles": DF.available(d)}


def document(s: dict, did: str) -> dict | None:
    return (s.get("documents") or {}).get(did)


def _outputs(s: dict, step: dict, res: dict, who: str) -> None:
    """Sorties attachees a un resultat de delegation (cles _ui_* posees par backend.orchestrator)."""
    for c in res.get("_ui_charts") or []:
        step["visuels"].append(_chart(s, c))
    for sa in res.get("_ui_smartarts") or []:
        step["visuels"].append(_smartart(s, sa))
    for m in res.get("_ui_maps") or []:
        step["visuels"].append(_map(s, m, (m or {}).get("_ui_query", ""), who))
    for x in res.get("_ui_excels") or []:
        step["excels"].append(register_excel(s, x))
    for k in res.get("_ui_kpis") or []:
        step["kpis"].append(_kpi(k))
    for r in res.get("_ui_reports") or []:
        step["rapports"].append(_report(s, r))
    for x in res.get("_ui_documents") or []:
        step["documents"].append(register_document(s, x, who))


def mesh_view(s: dict, mesh: dict | None) -> dict | None:
    """Acheminement et etapes de l'equipe interrogee, sous une forme affichable (references aux contenus lourds)."""
    if not isinstance(mesh, dict):
        return None
    steps = []
    for ev in mesh.get("events") or []:
        tool, status = ev.get("tool_id", ""), ev.get("status", "")
        args = ev.get("arguments") or {}
        res = ev.get("result") if isinstance(ev.get("result"), dict) else {}
        step: dict[str, Any] = {"outil": tool, "statut": status, "erreur": ev.get("error"), "duree_ms": ev.get("duration_ms"),
                                "visuels": [], "excels": [], "kpis": [], "rapports": [], "documents": []}
        ok = status == "succes"
        if tool == "ask_agent":
            who = res.get("agent_affiche") or str(args.get("agent", "") or "?")
            step.update(agent=who, question=str(args.get("question", "")), echange=res.get("echange"),
                        validation_requise=res.get("statut") == "validation_requise",
                        reponse=(res.get("reponse") or res.get("message") or "") if ok else "",
                        outils=[{"outil": o.get("outil"), "statut": o.get("statut")} for o in res.get("outils") or []])
            _outputs(s, step, res, who)
        elif ok and tool in ("render_chart", "render_dashboard"):
            step["visuels"].append(_chart(s, res.get("_ui_chart")))
        elif ok and tool == "render_smartart":
            step["visuels"].append(_smartart(s, res.get("_ui_smartart")))
        elif ok and tool == "render_map":
            step["visuels"].append(_map(s, res, str(args.get("query", "")), ""))
        elif ok and tool == "render_kpi":
            step["kpis"].append(_kpi(res.get("_ui_kpi")))
        elif ok and tool == "export_excel":
            step["excels"].append(register_excel(s, res.get("_ui_excel")))
        elif ok and tool == "generate_report":
            step["rapports"].append(_report(s, res.get("_ui_report")))
        elif ok and tool == "generate_document":
            step["documents"].append(register_document(s, res.get("_ui_document"), str(mesh.get("producteur") or "")))
        for k in ("visuels", "excels", "kpis", "rapports", "documents"):
            step[k] = [x for x in step[k] if x]
        steps.append(step)
    return {"acheminement": mesh.get("acheminement", ""), "etapes": steps}
