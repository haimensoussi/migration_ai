"""V1.1 L17 — Outils HakimAI pour la Workspace Factory (HAKIM unique, aucun deuxième Runtime).

HakimAI comprend la demande et renseigne les paramètres ; la Factory prépare, exécute et contrôle.
- factory_lister, factory_contexte, factory_verifier, factory_previsualiser : lecture seule, rien n'est écrit.
- factory_executer : seule écriture ; fiche de confirmation obligatoire (décision humaine), validateur = utilisateur.
  L'aperçu est recalculé au moment de l'exécution et comparé à la révision vue par l'utilisateur.
"""
from __future__ import annotations

from backend.factory.engine import FactoryError
from backend.factory.workflows import LABELS, MODIFYING, READ_ONLY, WORKFLOWS
from backend.tool_registry import ToolContext, ToolError
from tools.hakim_tools import _p

_ALIASES = {"nom": "name", "domaine": "domain", "objectifs": "objectives", "capacite": "capability",
            "configuration": "config", "parametres": "config"}
_ALLOWED = {"name", "domain", "objectives", "sources", "capability", "version", "config"}


def _svc(p):
    f = getattr(p, "factory", None)
    svc = f() if callable(f) else f
    if svc is None:
        raise ToolError("Workspace Factory non disponible sur cette page.")
    return svc


def _roles(p) -> set[str]:
    return {"platform_admin"} if p.is_admin else set()


def _ws(svc, ref: str):
    m = svc.find(ref)
    if m is None:
        raise ToolError(f"Workspace introuvable ou ambigu : {ref!r}. Appelle factory_lister.")
    return m


def _params(parametres) -> dict:
    out = {}
    for k, v in (parametres or {}).items():
        k = _ALIASES.get(str(k), str(k))
        if k not in _ALLOWED:
            raise ToolError(f"Paramètre inconnu : {k}. Possibles : {sorted(_ALLOWED)}")
        out[k] = v
    for k in ("objectives", "sources"):
        if isinstance(out.get(k), str):
            out[k] = [x.strip() for x in out[k].split(";") if x.strip()]
    return out


def _public(preview: dict) -> dict:
    return {k: v for k, v in preview.items() if not k.startswith("_")}


def factory_lister(ctx: ToolContext) -> dict:
    svc = _svc(_p(ctx))
    return {"workspaces": svc.workspaces(), "workflows": {w: LABELS[w] for w in WORKFLOWS},
            "lecture_seule": list(READ_ONLY)}


def factory_contexte(ctx: ToolContext, workspace: str) -> dict:
    p = _p(ctx)
    svc = _svc(p)
    m = _ws(svc, workspace)
    roles = svc.workflows.roles_for(m.workspace_id, p.user, _roles(p))
    nav = svc.engine.navigation(m.workspace_id)
    return {**svc.engine.context(m.workspace_id, roles), "menus": {k: len(v) for k, v in nav.items()},
            "vos_roles": sorted(roles) or ["lecteur"]}


def factory_verifier(ctx: ToolContext, workspace: str, mode: str = "validate") -> dict:
    p = _p(ctx)
    svc = _svc(p)
    if mode not in READ_ONLY:
        raise ToolError(f"mode : {' ou '.join(READ_ONLY)}")
    run = svc.workflows.run(mode, _ws(svc, workspace).workspace_id, p.user)
    return {"workflow": LABELS[mode], "statut": run.status, "etapes": run.steps, "rapport": run.report}


def _propose(p, svc, workflow: str, workspace: str, parametres):
    if workflow not in MODIFYING:
        raise ToolError(f"workflow modifiant attendu : {', '.join(MODIFYING)} (lecture : factory_verifier)")
    wid = None if workflow == "create" else _ws(svc, workspace).workspace_id
    try:
        return svc.workflows.propose(workflow, p.user, _roles(p), wid, **_params(parametres))
    except FactoryError as e:
        raise ToolError(str(e)) from e


def factory_previsualiser(ctx: ToolContext, workflow: str, workspace: str = "", parametres: dict | None = None) -> dict:
    p = _p(ctx)
    svc = _svc(p)
    prop = _propose(p, svc, workflow, workspace, parametres)
    return {"workflow": LABELS[workflow], "workspace_id": prop.workspace_id, "revision": prop.revision,
            "roles": list(prop.roles), "apercu": _public(prop.preview), "bloquants": prop.blocking(),
            "executable": not prop.blocking(),
            "suite": "Présente l'aperçu, puis appelle factory_executer avec revision_attendue = revision."}


def factory_executer(ctx: ToolContext, workflow: str, workspace: str = "", parametres: dict | None = None,
                     revision_attendue: int | None = None) -> dict:
    p = _p(ctx)
    svc = _svc(p)
    prop = _propose(p, svc, workflow, workspace, parametres)
    if prop.revision is not None and revision_attendue is not None and int(revision_attendue) != prop.revision:
        raise ToolError(f"Le Workspace a changé (révision {prop.revision}, vue {revision_attendue}) : "
                        "refais factory_previsualiser.")
    if prop.blocking():
        raise ToolError("Non exécutable : " + "; ".join(prop.blocking()))
    try:
        run = svc.workflows.approve(prop.proposal_id, p.user, _roles(p))
    except FactoryError as e:
        raise ToolError(str(e)) from e
    out = {"workflow": LABELS[workflow], "statut": run.status, "workspace_id": prop.workspace_id,
           "etapes": run.steps, "valide_par": p.user}
    if run.status == "reussi":
        out["conformite"] = f"{run.report.get('conformes')}/{run.report.get('total')}"
        out["revision"] = prop.result.get("revision")
    else:
        out["erreur"] = run.detail
        out["retour_arriere"] = "Workspace remis dans l'état d'avant (création : Workspace archivé)."
    return out
