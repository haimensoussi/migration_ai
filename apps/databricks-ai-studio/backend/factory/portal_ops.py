"""V1.1 I5b — Opérations du Factory Portal (L12, S51) et modèle du Business Portal (L15), sans Streamlit.

Droits (mêmes règles que HakimAI) : rôle platform_admin pour les administrateurs ; propriétaire du Workspace
déduit du manifeste. Toute modification passe par proposition -> validation humaine (WorkflowEngine, I3).
- Décider d'une proposition : son auteur, le propriétaire du Workspace ou un administrateur ; refus motivé.
- Organisation (EIA Factory) : génération par AG10 (lecture seule), puis liaison par le propriétaire ou un admin.
- Démonstrations : les 4 Workspaces de data/demos, sources « à valider », découverte aux droits de l'utilisateur.
"""
from __future__ import annotations

from backend import eia_factory as EF
from backend.factory import demos as D
from backend.factory import validation as V
from backend.factory.workflows import LABELS, OWNER_ROLES

STATUS_FILTERS = ("proposee", "executee", "echec", "refusee", "perimee")


class PortalError(ValueError):
    pass


def roles(is_admin: bool) -> set[str]:
    return {"platform_admin"} if is_admin else set()


def lines(text: str) -> list[str]:
    return [x.strip() for x in (text or "").replace(";", "\n").splitlines() if x.strip()]


def table_list(text: str) -> list[str]:
    """A11 (recette) : tables saisies une par ligne OU séparées par virgule, point-virgule ou espace (un nom
    catalogue.schéma.table ne contient aucun de ces caractères). Évite qu'une liste à virgules devienne une seule source."""
    import re
    return [x for x in re.split(r"[\s,;]+", text or "") if x]


def _is_owner(svc, workspace_id, user, r) -> bool:
    return bool(svc.workflows.roles_for(workspace_id, user, r) & OWNER_ROLES)


# -- S44 création guidée ------------------------------------------------------------------------------------------
def propose_create(svc, user: str, r: set[str], name: str, domain: str, objectives: str, sources: str):
    if not (name or "").strip() or not (domain or "").strip():
        raise PortalError("Nom et domaine obligatoires")
    return svc.workflows.propose("create", user, r, None, name=name.strip(), domain=domain.strip(),
                                 objectives=lines(objectives), sources=table_list(sources))


# -- S45 supervision ----------------------------------------------------------------------------------------------
def supervision(svc, status: str | None = None) -> list[dict]:
    names = {w["workspace_id"]: w["nom"] for w in svc.workspaces()}
    rows = []
    for p in svc.workflows.proposals.values():
        if status and p.status != status:
            continue
        rows.append({"proposition": p.proposal_id, "workflow": LABELS[p.workflow],
                     "workspace": names.get(p.workspace_id) or p.params.get("name") or p.workspace_id or "",
                     "statut": p.status, "propose_par": p.proposed_by, "blocages": "; ".join(p.blocking()),
                     "motif": (p.result or {}).get("motif", "")})
    return rows


def runs(svc) -> list[dict]:
    names = {w["workspace_id"]: w["nom"] for w in svc.workspaces()}
    return [{"execution": r.run_id, "code": r.workflow, "workflow": LABELS[r.workflow], "workspace": names.get(r.workspace_id, ""),
             "statut": r.status, "detail": r.detail, "etapes": r.steps} for r in reversed(svc.workflows.runs)]


# -- S46 validation humaine inline --------------------------------------------------------------------------------
def can_decide(svc, proposal_id: str, user: str, r: set[str]) -> bool:
    p = svc.workflows.proposals[proposal_id]
    if p.status != "proposee" or not user:
        return False
    if user == p.proposed_by or r & OWNER_ROLES:
        return True
    return bool(p.revision is not None and _is_owner(svc, p.workspace_id, user, r))


def decide(svc, proposal_id: str, user: str, r: set[str], approve: bool, reason: str = ""):
    if proposal_id not in svc.workflows.proposals:
        raise PortalError("Proposition inconnue")
    if not can_decide(svc, proposal_id, user, r):
        raise PortalError("Décision réservée à l'auteur, au propriétaire du Workspace ou à un administrateur")
    if approve:
        return svc.workflows.approve(proposal_id, user, r)
    if not (reason or "").strip():
        raise PortalError("Motif de refus obligatoire")
    return svc.workflows.reject(proposal_id, user, reason.strip())


# -- S51-S53 organisation (EIA Factory) ---------------------------------------------------------------------------
def generate_org(svc, workspace_id: str, discover) -> dict:
    m = svc.engine.get(workspace_id)
    if not m.sources:
        raise PortalError("Aucune source référencée : ajoutez des sources au Workspace avant de générer l'organisation")
    found = discover(list(m.sources))
    disc, cands = found if isinstance(found, tuple) else (found, None)      # même contrat que demos.build
    return EF.generate_org(workspace_id, disc, cands, objectives=m.objectives, enterprise=m.name, owner=m.owner)


def link_org(svc, registry, workspace_id: str, org: dict, user: str, r: set[str]):
    if not _is_owner(svc, workspace_id, user, r):
        raise PortalError("Liaison réservée au propriétaire du Workspace ou à un administrateur")
    return EF.apply_org(svc.engine, registry, workspace_id, org, user)


def register_kpis(kpis, workspace_id: str, org: dict, user: str) -> str:
    """S64 : KPI candidats de l'organisation liée -> wf_kpi_registry (à valider). Renvoie un message, "" si rien à signaler.

    Étape distincte de la liaison : un échec d'écriture du registre ne remet jamais en cause une liaison réussie."""
    if kpis is None:
        return ""
    try:
        kpis.register(workspace_id, org, user)
        return ""
    except Exception as e:  # noqa: BLE001 - signalé, la liaison reste acquise
        return f"Registre des KPI non mis à jour : {str(e)[:200]}"


# -- démonstrations -----------------------------------------------------------------------------------------------
def generate_demos(svc, registry, discover, user: str, keys=D.DEMOS, kpis=None) -> list[dict]:
    """Crée (ou reprend) chaque Workspace de démonstration et lie son organisation ; une erreur n'arrête pas les autres."""
    out, bad = [], []

    def tracked(sources):
        d = discover(sources)
        found = d[0] if isinstance(d, tuple) else d
        bad[:] = [f"{t['table']} ({t['erreur']})" for t in found.get("tables") or [] if "erreur" in t]
        return d

    for k in keys:
        bad.clear()
        try:
            m, org = D.build(svc, registry, k, tracked, user, owner=user)
            notes = (["Tables non lues : " + "; ".join(bad)] if bad else []) + \
                [n for n in [register_kpis(kpis, m.workspace_id, org, user)] if n]
            out.append({"demo": k, "workspace": m.name, "statut": "reussi", "agents": len(EF.agent_keys(org)),
                        "kpi": len(org.get("kpi_candidats") or []), "detail": " ; ".join(notes)})
        except Exception as e:  # noqa: BLE001 - restitué à l'utilisateur, démo suivante
            detail = str(e)[:300] + ((" — tables non lues : " + "; ".join(bad)) if bad else "")
            out.append({"demo": k, "workspace": "", "statut": "echec", "agents": 0, "kpi": 0, "detail": detail})
    return out


# -- L15 Business Portal ------------------------------------------------------------------------------------------
def business_portal(svc, workspace_id: str, org: dict | None) -> dict:
    m = svc.engine.get(workspace_id)
    rep = V.report(svc.engine, workspace_id)
    eia = (org or {}).get("eia") or {}
    agents = eia.get("agents") or {}
    kpis: dict[str, dict] = {}
    for key, a in agents.items():
        for k in a.get("kpis") or []:
            kpis.setdefault(k, {"kpi": k, "agents": []})["agents"].append(a.get("nom") or key)
    alerts = [{"niveau": "erreur", "message": f"{a['code']} : {a.get('message') or a.get('detail') or ''}".strip()}
              for a in rep["anomalies"]]
    pending = [p for p in svc.workflows.proposals.values() if p.workspace_id == workspace_id and p.status == "proposee"]
    alerts += [{"niveau": "attention", "message": f"{LABELS[p.workflow]} en attente de validation"} for p in pending]
    alerts += [{"niveau": "attention", "message": str(w)} for w in (org or {}).get("avertissements") or []]
    if not org:
        alerts.append({"niveau": "info", "message": "Organisation non générée (Factory Portal, onglet Organisation)"})
    return {"workspace": m.name, "objectifs": list(m.objectives), "kpis": sorted(kpis.values(), key=lambda x: x["kpi"]),
            "alertes": alerts,
            "agents": [{"cle": k, "nom": a.get("nom") or k, "role": a.get("categorie_nom") or "",
                        "mission": a.get("mission") or "", "statut": "à construire (AG09)"}
                       for k, a in sorted(agents.items())]}
