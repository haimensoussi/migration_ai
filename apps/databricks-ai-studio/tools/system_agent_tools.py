"""V1 L3 — Outils HAKIM : aiguiller une demande (FB41) et consulter un agent système (FB02), en lecture seule."""
from __future__ import annotations

import time

from backend import routing
from backend import system_agents as SA
from backend.tool_registry import ToolContext, ToolError
from tools.hakim_tools import _p


def aiguiller_demande(ctx: ToolContext, demande: str) -> dict:
    _p(ctx)
    r = routing.qualify(demande)
    return {**r.as_dict(), "regle": "Annonce le parcours en une ligne dans ton plan de travail (R5). Une simulation "
            "n'est jamais imposée (R2) ; toute écriture passe par une fiche de validation (R3)."}


def consulter_agent_systeme(ctx: ToolContext, agent: str, question: str, objectif: str = "",
                            format_attendu: str = "") -> dict:
    p = _p(ctx)
    a = SA.find(agent)
    if a is None:
        raise ToolError("Agent système inconnu. Agents : " + ", ".join(x.name for x in SA.AGENTS.values()))
    question = (question or "").strip()
    if not question:
        raise ToolError("Question vide : formulez une question autonome pour l'agent système.")
    if p.system_runner is None:
        raise ToolError("Les agents système ne sont disponibles que sur la page HakimAI.")
    st = p.system_state
    st.setdefault("calls", 0)
    st.setdefault("t0", time.monotonic())
    if st["calls"] >= SA.MAX_CALLS:
        raise ToolError(f"Limite de {SA.MAX_CALLS} consultations d'agents système atteinte pour cette demande (I3).")
    if time.monotonic() - st["t0"] > SA.MAX_SECONDS:
        raise ToolError(f"Temps maximal de {int(SA.MAX_SECONDS)} s atteint pour les agents système (I3).")
    ws = ((p.page or {}).get("workspace_actif") or {}).get("workspace") or {}
    contract = SA.DelegationContract(objective=objectif or question, question=question,
                                     expected=format_attendu or SA.DelegationContract.expected,
                                     workspace=ws.get("chemin", ""))
    key = SA.NetworkCache.key(a.key, question + "|" + (objectif or ""), ws.get("chemin", ""))
    cache = p.system_cache
    if cache is not None:
        hit = cache.get(key)
        if hit is not None:
            return {**hit, "cache": True, "contrat": contract.render().splitlines()[:3]}
    st["calls"] += 1
    rt, cfg = p.system_runner(a)
    res = rt.run(cfg, [{"role": "user", "content": contract.render()}])
    if res.pending:            # garde-fou I2 : un agent système ne doit jamais demander d'écriture
        raise ToolError(f"{a.name} a demandé une action d'écriture ({res.pending.get('tool')}) : refusée (I2).")
    out = SA.normalize(a, res.final_text or "", [e.tool_id for e in res.events if e.status == "succes"],
                       res.latency_ms)
    out["statut"] = "succes"
    out["acheminement"] = f"HakimAI → {a.name} ({a.title})"
    if cache is not None:
        cache.put(key, out)
    return {**out, "cache": False}
