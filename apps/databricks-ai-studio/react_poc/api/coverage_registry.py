"""Couverture fonctionnelle de DISCOVERY V1.1 : les 132 fonctionnalites de l'ancienne application, une par une.

Source : bilan fonctionnel AS IS / TO BE (2026-12-09). Etats :
- M : migree, branchee sur le service reel du Core (recette navigateur au lot 11) ;
- P : partiellement migree ;
- X : manquante dans React.
lot : lot V1.1 qui livre ou complete la fonctionnalite (0 = livree au lot 0, None = migree avant le plan).
F25 : classee M dans le bilan alors que seule la lecture etait migree ; generation et liaison livrees au lot 1.
Une fonctionnalite ne passe a M que lorsque son code est livre : ce registre remplace le comptage par page.
Completion du 12/12 (react_poc/api/completion_routes.py, pages/CompletionPanels.tsx) : 21 X -> M ; F16 -> P (liste
d'appel @, pas d'autocompletion dans la saisie HAKIM) ; F17 -> P (code livre, desactive : accord securite et cle OpenAI).
F16 -> M le 12/12 : liste @ a la saisie (HAKIM et page Chat), relais demander_a_agent ; recette navigateur validee
par l'utilisateur sur le deploiement 01f1f64b (commit 92fb698).
Partielles completees le 12/12 (completion_routes.py, pages/PartialPanels.tsx) : F12 carte ECharts lon/lat (sans fond de
carte externe), F24 frise des propositions et executions, F76 carte du mesh, F95 historique des flux, F102 organigramme,
F103 creer une equipe (brouillon), F104 mes equipes (statut, historique). F17 reste P (cle OpenAI absente).
"""
from __future__ import annotations

M, P, X = "M", "P", "X"
LABELS = {M: "migr\u00e9e", P: "partielle", X: "manquante"}

ACC, HAK, FAC, WS, RUN, TRA, MESH, MAK, TEAM, KNO, MKT, GOV = (
    "Accueil et param\u00e8tres", "HAKIM", "Factory", "Workspace", "RUN", "Transformation et Skills", "Agent Mesh",
    "Maker Studio", "Team Builder et \u00c9quipes", "Knowledge Center", "Marketplace", "Gouvernance")

# (id, espace, fonctionnalite, etat, lot)
FEATURES: tuple[tuple[str, str, str, str, int | None], ...] = (
    ("F01", ACC, "Synth\u00e8se d'accueil", M, None), ("F02", ACC, "Recherche globale", M, None),
    ("F03", ACC, "Bandeau et s\u00e9lecteur de Workspace", M, None), ("F04", ACC, "Initialisation des tables (admin)", M, 8),
    ("F05", HAK, "Conversation, historique, remise \u00e0 z\u00e9ro", M, None), ("F06", HAK, "Confirmation humaine des \u00e9critures", M, None),
    ("F07", HAK, "Plan de travail", M, None), ("F08", HAK, "Contexte de page et aiguillage", M, None),
    ("F09", HAK, "Navigation propos\u00e9e", M, 0), ("F10", HAK, "Sch\u00e9mas et organigrammes", M, None),
    ("F11", HAK, "Graphiques et tableaux", M, None), ("F12", HAK, "Cartes", M, 9),
    ("F13", HAK, "Rapports (t\u00e9l\u00e9chargement HTML et Markdown)", M, 0), ("F14", HAK, "Export Excel", M, None),
    ("F15", HAK, "D\u00e9l\u00e9gation \u00e0 une \u00e9quipe (Agent Mesh)", M, None), ("F16", HAK, "Mentions @agent", M, 7),
    ("F17", HAK, "HakimAI Voix", P, 9), ("F18", HAK, "Garde-fous, limite de tours, journalisation", M, None),
    ("F19", FAC, "Accueil Factory", M, None), ("F20", FAC, "Cr\u00e9ation guid\u00e9e d'un Workspace", M, None),
    ("F21", FAC, "D\u00e9couverte des sources avec les droits de l'utilisateur", M, 5),
    ("F22", FAC, "Supervision et validation des propositions", M, None), ("F23", FAC, "Journal des ex\u00e9cutions", M, None),
    ("F24", FAC, "Badge et frise d'\u00e9tat des workflows", M, 5), ("F25", FAC, "Organisation des agents (AG10) : g\u00e9n\u00e9ration et liaison au Workspace", M, 1),
    ("F26", FAC, "Registre des KPI d'un Workspace", M, 1), ("F27", FAC, "Workspaces de d\u00e9monstration", M, 5),
    ("F28", FAC, "Services de la Factory", M, 5),
    ("F29", WS, "Les 4 dimensions", M, None), ("F30", WS, "Organigramme : rendu, d\u00e9tail, zoom", M, None),
    ("F31", WS, "Filtre de l'organigramme", M, 1), ("F32", WS, "Travaux r\u00e9cents", M, None),
    ("F33", WS, "Ressources du Workspace", M, None), ("F34", WS, "Objectifs", M, 1), ("F35", WS, "Alertes du Workspace", M, 1),
    ("F36", WS, "KPI candidats et agents porteurs", M, 1), ("F37", WS, "Agents du Workspace", M, 1),
    ("F38", WS, "Business Cockpit : KPI r\u00e9els", M, None), ("F39", WS, "Pr\u00e9vision des KPI", M, 1),
    ("F40", WS, "Business Portal", M, 1),
    ("F41", RUN, "Enterprise Cockpit transverse", M, None), ("F42", RUN, "Suivi des workflows", M, None),
    ("F43", RUN, "Cockpit de domaine", M, 1), ("F44", RUN, "D\u00e9cisions \u00e0 traiter", M, None), ("F45", RUN, "Historique des d\u00e9cisions", M, None),
    ("F46", RUN, "Validation par lot", M, 2), ("F47", RUN, "Renvoyer ou relancer dans HAKIM", M, 2),
    ("F48", RUN, "D\u00e9cisions de politique", M, 2), ("F49", RUN, "Classes d'\u00e9criture", M, 2),
    ("F50", RUN, "Actions : promouvoir, ex\u00e9cuter, annuler", M, None), ("F51", RUN, "Cr\u00e9er une action", M, 2),
    ("F52", RUN, "Cr\u00e9er une mission", M, 2), ("F53", RUN, "Recommandations \u00e0 pr\u00e9parer", M, None),
    ("F54", RUN, "D\u00e9cision et t\u00e2ches de mission", M, None), ("F55", RUN, "Cycles", M, None), ("F56", RUN, "Bilan de mission", M, None),
    ("F57", RUN, "Suivi des alertes", M, None), ("F58", RUN, "Enseignements \u00e0 valider", M, None), ("F59", RUN, "M\u00e9moire", M, None),
    ("F60", RUN, "Calcul des bilans d'apprentissage", M, 2), ("F61", RUN, "Proposer un enseignement", M, 2),
    ("F62", RUN, "Validation des publications", M, None),
    ("F63", TRA, "Liste et consultation des plans", M, None), ("F64", TRA, "Cadrage", M, 3),
    ("F65", TRA, "Situation actuelle (AS IS)", M, 3), ("F66", TRA, "D\u00e9couverte des donn\u00e9es", M, 3),
    ("F67", TRA, "Cible (TO BE)", M, 3), ("F68", TRA, "\u00c9carts AS IS / TO BE", M, 3), ("F69", TRA, "Opportunit\u00e9s IA", M, 3),
    ("F70", TRA, "Feuille de route", M, 3), ("F71", TRA, "Suivi de la r\u00e9alisation", M, 3),
    ("F72", TRA, "Validation de chaque \u00e9tape", M, 3), ("F73", TRA, "Business Skills : consultation", M, None),
    ("F74", TRA, "Find Skills et validation VR04", M, 3), ("F126", TRA, "Partager la d\u00e9couverte dans le Workspace", M, 3),
    ("F127", TRA, "D\u00e9coupage Data Mesh propos\u00e9 par AG10", M, 3),
    ("F128", TRA, "\u00c9dition du d\u00e9coupage : d\u00e9placer, fusionner, renommer ; retrait de l'architecture", M, 3),
    ("F129", TRA, "Rouvrir le d\u00e9coupage ou l'architecture", M, 3),
    ("F130", TRA, "Architecture des agents (AG10) depuis le plan", M, 3),
    ("F131", TRA, "Agents \u00e0 construire et d\u00e9ployer depuis le plan", M, 3),
    ("F75", MESH, "Annuaire domaine, \u00e9quipes, agents", M, 6), ("F76", MESH, "Carte du mesh", M, 6),
    ("F77", MESH, "Recherche par capacit\u00e9", M, 6),
    ("F78", MAK, "Brouillon d'agent assist\u00e9 par l'IA", M, None), ("F79", MAK, "Copilote d'am\u00e9lioration", M, None),
    ("F80", MAK, "Outils et flux de l'agent", M, None), ("F81", MAK, "Persona de l'agent", M, 7),
    ("F82", MAK, "Mes agents : modifier, soumettre, annuler, d\u00e9publier", M, None), ("F83", MAK, "Fiche produit de l'agent", M, 7),
    ("F84", MAK, "Chat & Test", M, None), ("F85", MAK, "Mentions @agent dans Chat & Test", M, 7),
    ("F86", MAK, "Catalogue d'outils", M, None), ("F87", MAK, "Cr\u00e9er un outil avec l'IA", M, None),
    ("F88", MAK, "Tester et ex\u00e9cuter un outil", M, None), ("F89", MAK, "Mes outils, statut, modification", M, None),
    ("F90", MAK, "Restaurer une version d'outil", M, 7), ("F91", MAK, "Liste des flux", M, None),
    ("F92", MAK, "Cr\u00e9er et modifier un flux", M, 7), ("F93", MAK, "Banc de test des flux", M, None),
    ("F94", MAK, "Configuration Power Automate", M, 7), ("F95", MAK, "Historique des flux", M, 7),
    ("F96", TEAM, "D\u00e9couverte de la source", M, None), ("F97", TEAM, "Proposition d'architecture", M, None),
    ("F98", TEAM, "D\u00e9ploiement", M, None), ("F99", TEAM, "Organigramme d'agents IA", M, None),
    ("F100", TEAM, "\u00c9quipes con\u00e7ues", M, None), ("F101", TEAM, "Recette d'\u00e9quipe", M, None),
    ("F102", TEAM, "Organigramme des \u00e9quipes", M, 6), ("F103", TEAM, "Cr\u00e9er une \u00e9quipe", M, 6),
    ("F104", TEAM, "Mes \u00e9quipes", M, 6), ("F105", TEAM, "Fiches d'agents", M, None), ("F106", TEAM, "Mod\u00e8les d'\u00e9quipe", M, 6),
    ("F107", TEAM, "Garde-fous communs", M, 6), ("F108", TEAM, "Agents syst\u00e8me", M, 6),
    ("F132", TEAM, "Collections de connaissances d'une \u00e9quipe", M, 6),
    ("F109", KNO, "Liste des collections", M, None), ("F110", KNO, "Cr\u00e9er une collection", M, 4),
    ("F111", KNO, "D\u00e9poser et indexer des documents", M, 4), ("F112", KNO, "Recherche cit\u00e9e", M, 4),
    ("F113", KNO, "Analyse documentaire", M, 4), ("F114", KNO, "\u00c9valuation de la recherche", M, 4),
    ("F115", KNO, "Cr\u00e9er un Knowledge Agent", M, 4),
    ("F116", MKT, "Marketplace : six cat\u00e9gories et recherche", M, None), ("F117", MKT, "Sector Packs", M, None),
    ("F118", GOV, "Monitoring des appels", M, None), ("F119", GOV, "Filtre erreurs et refus", M, 8),
    ("F120", GOV, "Providers : liste, configuration, test", M, None), ("F121", GOV, "Sant\u00e9 des Providers", M, 8),
    ("F122", GOV, "Profils de Providers", M, 8), ("F123", GOV, "Consommation", M, 8), ("F124", GOV, "Audit d'identit\u00e9", M, 8),
    ("F125", GOV, "Politiques des outils", M, None),
)


def _pct(v: float, n: int) -> float:
    return round(100 * v / n, 1) if n else 0.0


def summary() -> dict:
    """Totaux par etat, couverture stricte (M / total) et ponderee (P compte pour moitie), par espace et par lot."""
    def stats(rows):
        n, m, p = len(rows), sum(r[3] == M for r in rows), sum(r[3] == P for r in rows)
        return {"total": n, "M": m, "P": p, "X": n - m - p, "stricte": _pct(m, n), "ponderee": _pct(m + p / 2, n)}
    spaces = list(dict.fromkeys(r[1] for r in FEATURES))
    lots = sorted({r[4] for r in FEATURES if r[4] is not None and r[3] != M})
    return {**stats(FEATURES),
            "espaces": [{"espace": s, **stats([r for r in FEATURES if r[1] == s])} for s in spaces],
            "restant_par_lot": [{"lot": lo, "fonctionnalites": sum(r[4] == lo and r[3] != M for r in FEATURES)} for lo in lots]}


def features() -> list[dict]:
    return [{"id": i, "espace": s, "fonctionnalite": f, "etat": e, "etat_libelle": LABELS[e], "lot": lo}
            for i, s, f, e, lo in FEATURES]
