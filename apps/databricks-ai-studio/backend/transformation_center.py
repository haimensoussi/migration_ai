"""V1 L5 (FB03, FB04) — Transformation Center : exactement quatre onglets et leurs portes de validation.

TC1 quatre onglets ; la validation est une porte vers le Centre de décisions. TC2 consultation libre, validation
séquentielle. TC3 parcours F en mode delta (le plan existant est repris). TC4 le Team Builder reste indépendant
(l'onglet 4 l'ouvre pré-rempli). TC5 HAKIM peut piloter le Centre par conversation (outils dédiés).
"""
from __future__ import annotations

from backend.decisions import args_hash

TABS = (
    {"key": "decouverte", "label": "Connexions & Découverte", "cycle": "Découvrir", "steps": (1, 2),
     "agents": ("decouverte",), "result": "Inventaire validé",
     "gates": (("VR01", "Périmètre de données connecté", "M1", False),)},
    {"key": "domaines", "label": "Domaines & Opportunités", "cycle": "Comprendre", "steps": (3, 4),
     "agents": ("architecte",), "result": "Domaines -> Domain Workspaces",
     "gates": (("VR02", "Domaines et propriétaires", "M2", True), ("VR03", "Opportunités IA", "M2", False))},
    {"key": "architecture", "label": "Skills & Architecture EIA", "cycle": "Concevoir", "steps": (5,),
     "agents": ("architecte", "builder"), "result": "Architecture EIA validée",
     "gates": (("VR04", "Skills à créer / réutiliser", "M2", False), ("VR05", "Architecture EIA cible", "M2", True))},
    {"key": "deploiement", "label": "Validation & Déploiement", "cycle": "Valider + Déployer", "steps": (6, 7),
     "agents": ("builder", "gouvernance"), "result": "Équipes publiées",
     "gates": (("VR06", "Publication d'équipes, agents, outils", "M2", True),)},
)
PASSED = ("validee", "executee", "cloturee")


def gate_ref(plan_id: str, vr: str) -> tuple[str, dict]:
    return f"porte:{vr}", {"plan_id": plan_id}


def gate_statuses(center, plan_id: str) -> dict[str, str]:
    """Statut de chaque porte VRxx du plan (dernière décision) ; « a_soumettre » si aucune."""
    out = {}
    rows = center.history(500) if center is not None else []
    for tab in TABS:
        for vr, *_ in tab["gates"]:
            tid, args = gate_ref(plan_id, vr)
            h = args_hash(tid, args)
            hit = next((r for r in rows if r.get("args_hash") == h), None)    # history : plus récent d'abord
            out[vr] = hit["status"] if hit else "a_soumettre"
    return out


def tab_states(stages: list[dict], gates: dict[str, str]) -> list[dict]:
    """Un état par onglet : avancement du travail, portes, validé, soumission possible (TC2)."""
    out, prev_ok = [], True
    for i, tab in enumerate(TABS):
        avanc = (stages[i]["statut"] if i < len(stages) else "a_faire")
        portes = [{"vr": vr, "titre": t, "classe": c, "second_regard": sr, "statut": gates.get(vr, "a_soumettre")}
                  for vr, t, c, sr in tab["gates"]]
        valide = all(p["statut"] in PASSED for p in portes)
        for p in portes:
            p["soumission_possible"] = prev_ok and avanc != "a_faire" and p["statut"] in ("a_soumettre", "refusee",
                                                                                         "variante")
            p["raison"] = ("" if p["soumission_possible"] else
                           "onglet précédent non validé" if not prev_ok else
                           "travail de l'onglet non commencé" if avanc == "a_faire" else
                           "décision en cours ou déjà validée")
        out.append({"index": i + 1, "key": tab["key"], "label": tab["label"], "cycle": tab["cycle"],
                    "agents": ["@" + a for a in tab["agents"]], "resultat": tab["result"], "avancement": avanc,
                    "portes": portes, "valide": valide})
        prev_ok = prev_ok and valide
    return out


def submit_gate(center, plan: dict, states: list[dict], vr: str, user: str, fiche: dict | None = None,
                workspace_key: str = "") -> dict:
    """Soumet une porte au Centre de décisions (propriétaire du plan, ordre des onglets respecté)."""
    if center is None:
        raise PermissionError("Centre de décisions indisponible.")
    if plan.get("owner") and plan["owner"].lower() != (user or "").lower():
        raise PermissionError("Seul le propriétaire du plan soumet ses portes de validation.")
    porte = next((p for s in states for p in s["portes"] if p["vr"] == vr), None)
    if porte is None:
        raise ValueError(f"Porte inconnue : {vr}.")
    if not porte["soumission_possible"]:
        raise ValueError(f"Porte {vr} non soumissible : {porte['raison']} (TC2).")
    tid, args = gate_ref(plan["plan_id"], vr)
    return center.propose(title=f"{vr} — {porte['titre']} · {plan.get('name', plan['plan_id'])}", kind=vr,
                          write_class=porte["classe"], requested_by=user, tool_id=tid, args=args,
                          fiche={"plan": plan.get("name"), "porte": vr, **(fiche or {})},
                          second_regard=porte["second_regard"], workspace_key=workspace_key,
                          origin="Transformation Center")
