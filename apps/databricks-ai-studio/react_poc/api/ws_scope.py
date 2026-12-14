"""A2 — Périmètre du Workspace courant pour les routes (filtrage serveur, jamais seulement dans l'interface).

Assemblage seulement : manifeste (Workspace Factory), plan technique (TransformationService) et architecture EIA
(identité de l'utilisateur). Le calcul est dans backend.factory.workspace_scope.
"""
from __future__ import annotations

from fastapi import HTTPException

from react_poc.api import host as H


def role(sess: H.UserSession, m) -> str | None:
    """E : rôle de l'utilisateur dans le Workspace (None = non membre)."""
    from backend.factory import workspace_members as WM
    return WM.role_of(m, sess.email, sess.is_admin())


def guard(sess: H.UserSession, wid: str) -> None:
    """E : un Workspace n'existe pas pour un non-membre (404, même message qu'un Workspace inconnu)."""
    if not wid:
        return
    try:
        m = H.factory_service().find(wid)
    except Exception:  # noqa: BLE001 - service indisponible : la route rendra son propre message
        return
    if m is not None and role(sess, m) is None:
        raise HTTPException(404, f"Workspace introuvable : {wid}")


def require(sess: H.UserSession, m, action: str) -> str:
    """E : droit d'agir selon le rôle (403 motivé) ; renvoie le rôle."""
    from backend.factory import workspace_members as WM
    r = role(sess, m)
    if not WM.can(r, action):
        raise HTTPException(403 if r else 404, WM.refusal(r, action) if r else f"Workspace introuvable : {m.workspace_id}")
    return r


def technical_plan(sess: H.UserSession, m) -> dict | None:
    """Moteur technique du Workspace, lisible par tout membre (sinon par son seul propriétaire, règle du Core)."""
    from backend.factory import workspace_factory as WF
    tc = H.transformation_service()
    member = role(sess, m) is not None
    return WF.technical_plan(tc.plan_contexts(sess.email, sess.is_admin() or member), m.workspace_id)


def scope_for(sess: H.UserSession, wid: str, refresh: bool = False) -> dict:
    """Périmètre du Workspace `wid` (404 s'il n'existe pas). Mis en cache dans la session."""
    from backend.factory import workspace_factory as WF
    from backend.factory import workspace_scope as WS
    from react_poc.api.migration_routes import _eia_repo
    try:
        svc = H.factory_service()
    except Exception as e:  # noqa: BLE001 - service indisponible : message explicite
        raise HTTPException(503, f"Workspace Factory indisponible : {e}") from e
    m = svc.find(wid)
    if m is None or role(sess, m) is None:
        raise HTTPException(404, f"Workspace introuvable : {wid}")

    def compute():
        plan = technical_plan(sess, m)
        arch = None
        if plan:
            try:
                arch = _eia_repo(sess).current_architecture(plan["plan_id"])
            except Exception:  # noqa: BLE001 - pas encore d'architecture
                arch = None
        return WS.scope(m.workspace_id, plan, arch)
    return sess.cached(f"scope:{m.workspace_id}", compute, force=refresh)


def _arch_for(sess: H.UserSession, m) -> tuple[dict | None, dict | None]:
    from react_poc.api.migration_routes import _eia_repo
    plan = technical_plan(sess, m)
    if not plan:
        return None, None
    try:
        return plan, _eia_repo(sess).current_architecture(plan["plan_id"])
    except Exception:  # noqa: BLE001
        return plan, None


def hakim_context(sess: H.UserSession, wid: str, tab: str = "") -> dict:
    """HAKIM : contexte du Workspace courant (onglet, AI Employees, missions, livrables, objectifs, KPI principal).

    Lecture seule, droits de l'utilisateur ; aucun identifiant de plan technique. Les missions ne sont jamais
    présentées comme opérationnelles tant que la version n'est pas active et l'équipe publiée."""
    svc = H.factory_service()
    m = svc.find(wid)
    if m is None or role(sess, m) is None:          # E : aucun contexte d'un Workspace dont on n'est pas membre
        return {}

    def compute():
        plan, arch = _arch_for(sess, m)
        arch = arch or {}
        spec = (arch.get("workforce") or {}).get("spec") or {}
        dep = arch.get("deployment") or {}
        handles = {a.get("cle"): a.get("handle") for a in dep.get("agents") or []}
        actif = spec.get("statut") == "active"
        kpi = ((plan or {}).get("context") or {}).get("_kpi_principal") or {}
        return {
            "workspace_id": m.workspace_id, "nom": m.name, "domaine": m.domain,
            "ai_workforce": {"statut": spec.get("statut") or "non construite", "deploiement": dep.get("statut") or "aucun",
                             "operationnelle": bool(actif and dep.get("statut")),
                             "note": "" if actif else "Version non activée : missions et livrables ne sont pas encore opérationnels."},
            "ai_employees": [{"id": e.get("id"), "intitule": (e.get("fiche_poste") or {}).get("intitule") or e.get("id"),
                              "nom_appel": handles.get(e.get("id")) or "", "fonction": e.get("fonction") or ""}
                             for e in (spec.get("employes") or [])[:30]],
            "missions": [{"id": x.get("id"), "employe": x.get("employe"), "etape": x.get("etape"), "statut": x.get("statut")}
                         for x in (spec.get("missions") or [])[:40]],
            "livrables": [{"nom": d.get("nom"), "producteur": d.get("producteur"), "statut": d.get("statut")}
                          for d in (spec.get("livrables") or [])[:40]],
            "objectifs": [{"id": o.get("id"), "libelle": o.get("libelle") or o.get("kpi_ref"), "statut": o.get("statut")}
                          for o in (spec.get("objectifs") or [])[:20]],
            "kpi_principal": {k: kpi.get(k) for k in ("id", "label", "statut")} if kpi else None,
        }
    ctx = dict(sess.cached(f"hctx:{m.workspace_id}", compute))
    ctx["onglet"] = tab or ""
    ctx["mon_role"] = role(sess, m)
    return ctx


def forget(sess: H.UserSession, wid: str) -> None:
    """À appeler après un build ou un déploiement : le périmètre change."""
    if not wid:
        return
    for k in (f"scope:{wid}", f"views:{wid}", f"dimensions:{wid}", f"hctx:{wid}", f"bcockpit:{wid}"):
        try:
            sess.values.pop(k, None)
        except Exception:  # noqa: BLE001
            pass
