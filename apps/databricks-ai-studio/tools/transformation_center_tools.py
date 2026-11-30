"""V1 L5 (TC5) — HAKIM pilote le Transformation Center par conversation : état, Find Skills, soumission de porte."""
from __future__ import annotations

from backend import business_skills as BS
from backend import transformation_center as TC
from backend.eia import mesh_architect as MA
from backend.tool_registry import ToolContext, ToolError
from tools.hakim_tools import _p, _visible_agents
from tools.hakim_transformation_tools import _svc


def _arch(p, plan_id: str):
    try:
        from backend.eia import store as es
        return es.EiaRepository(es.SqlEiaStore(p.repo.sql, p.t)).current_architecture(plan_id)
    except Exception:  # noqa: BLE001 - pas encore d'architecture
        return None


def _center(ctx: ToolContext):
    gov = getattr(ctx, "governance", None)
    return getattr(gov, "center", None)


def _states(ctx, p, plan_id: str):
    plan = _svc(p).get(plan_id, p.user, p.is_admin)
    stages = MA.stages(plan, _arch(p, plan_id))
    center = _center(ctx)
    return plan, TC.tab_states(stages, TC.gate_statuses(center, plan_id) if center else {}), center


def transformation_center_etat(ctx: ToolContext, plan_id: str) -> dict:
    p = _p(ctx)
    plan, states, center = _states(ctx, p, plan_id)
    return {"plan": plan.get("name"), "proprietaire": plan.get("owner"), "onglets": states,
            "centre_de_decisions": "disponible" if center else "indisponible",
            "regle": "Consultation libre, validation séquentielle (TC2) ; une porte se soumet au Centre de décisions."}


def rechercher_skills(ctx: ToolContext, besoin: str) -> dict:
    p = _p(ctx)
    if not (besoin or "").strip():
        raise ToolError("Décrivez le besoin métier.")
    from tools.catalog import BUILTIN_TOOLS
    try:
        specs = list(p.repo.list_tools())
    except Exception:  # noqa: BLE001
        specs = []
    known = {s.tool_id for s in specs}
    specs += [t for t in BUILTIN_TOOLS if t.tool_id not in known]
    try:
        teams = p.teams.list_teams() if hasattr(p.teams, "list_teams") else []
    except Exception:  # noqa: BLE001
        teams = []
    return BS.find_skills(besoin, specs, _visible_agents(p), teams)


def soumettre_porte(ctx: ToolContext, plan_id: str, porte: str, motif: str = "") -> dict:
    p = _p(ctx)
    plan, states, center = _states(ctx, p, plan_id)
    if center is None:
        raise ToolError("Centre de décisions indisponible : porte non soumise.")
    ws = ((p.page or {}).get("workspace_actif") or {}).get("workspace") or {}
    try:
        d = TC.submit_gate(center, plan, states, porte.upper().strip(), p.user,
                           fiche={"pourquoi": motif[:1000]} if motif else None, workspace_key=ws.get("cle") or ws.get("key") or "")
    except (PermissionError, ValueError) as e:
        raise ToolError(str(e)) from e
    return {"statut": "soumise", "decision_id": d["decision_id"], "porte": porte, "second_regard": d["second_regard"],
            "message": "Porte soumise au Centre de décisions (Piloter) ; la validation reste humaine."}
