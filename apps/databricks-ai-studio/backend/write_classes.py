"""V1 L4 (FB42) — Classification des écritures : L lecture, T traçabilité, M1 / M2 / M3 actions métiers.

Règles 17_Governance_Writes : WC1 toute action déclare sa classe, à défaut M3 ; WC2 les écritures T ne passent
jamais par le Centre de décisions ; WC3 une écriture M produit toujours une écriture T ; WC4 le reclassement relève
de @gouvernance et du Data Office (champ config.write_class d'un outil créé, revu en publication).
Niveaux d'autonomie V1 : N0 informer, N1 recommander, N2 préparer, N3 exécuter après validation.
"""
from __future__ import annotations

CLASSES = ("L", "T", "M1", "M2", "M3")
LABELS = {"L": "Lecture", "T": "Traçabilité", "M1": "Faible impact (interne, réversible)",
          "M2": "Configuration métier (agents, équipes, outils, règles, publication)",
          "M3": "Sensible (externe, personnes, sécurité, finances, données de référence)"}
AUTONOMY = {"N0": "Informer", "N1": "Recommander", "N2": "Préparer", "N3": "Exécuter après validation"}
RULES = {
    "L": {"validation": False, "second_regard": False, "autonomie_max": "N3", "centre": False},
    "T": {"validation": False, "second_regard": False, "autonomie_max": "N3", "centre": False},      # WC2
    "M1": {"validation": True, "second_regard": False, "autonomie_max": "N3", "centre": True},
    "M2": {"validation": True, "second_regard": False, "autonomie_max": "N3", "centre": True},
    "M3": {"validation": True, "second_regard": True, "autonomie_max": "N3", "centre": True},
}

# Classe explicite de chaque outil d'écriture connu (intégrés et HakimAI). Les outils en lecture sont « L ».
EXPLICIT: dict[str, str] = {
    # M1 : interne, réversible
    "hakim_plan_travail": "M1", "transformation_creer_plan": "M1", "transformation_cadrage": "M1",
    "transformation_decouvrir": "M1", "transformation_proposer": "M1", "transformation_feuille_route": "M1",
    "transformation_relier": "M1", "eia_cycle": "M1", "eia_suivi_mission": "M1",
    "soumettre_porte": "M1",
    # M2 : configuration métier
    "creer_agent": "M2", "modifier_agent": "M2", "creer_outil": "M2", "creer_equipe": "M2", "modifier_equipe": "M2",
    "soumettre_publication": "M2", "archiver": "M2", "eia_team_builder_enregistrer": "M2",
    "eia_team_builder_decision": "M2",
    "factory_executer": "M2",      # V1.1 L17 : workflows de la Workspace Factory (environnement, réversible)
    # M3 : sensible (envoi externe, déclenchement opérationnel, personnes)
    "tester_appel_http": "M3", "http_call": "M3", "office_send": "M3", "run_job": "M3", "eia_preparer_mission": "M3",
}


def is_write(spec) -> bool:
    return (not getattr(spec, "read_only", True)) or bool(getattr(spec, "requires_confirmation", False))


def classify(spec) -> tuple[str, bool]:
    """(classe, déclarée explicitement). Lecture -> L ; écriture inconnue -> M3 (WC1)."""
    declared = (getattr(spec, "config", None) or {}).get("write_class")
    if declared in CLASSES and declared != "L":
        return declared, True
    if spec.tool_id in EXPLICIT:
        return EXPLICIT[spec.tool_id], True
    if not is_write(spec):
        return "L", True
    return "M3", False
