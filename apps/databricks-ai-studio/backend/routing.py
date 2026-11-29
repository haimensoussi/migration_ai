"""V1 L3 — Aiguillage des demandes par parcours A à I (FB41, OPT-06, OPT-17 ; règles R1 à R5).

Qualification déterministe (sans appel au modèle) : intention, parcours, besoin de simulation, écriture,
agents système pertinents, mode mono / multi-agents et annonce d'une ligne pour le plan de travail.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

PATHS = {
    "A": "Transformation complète", "B": "Question / analyse", "C": "Alerte à traiter", "D": "Simulation ad hoc",
    "D'": "Simulation non physique", "E": "Construire un composant", "F": "Étendre un domaine",
    "G": "Demande hors droits ou refusée", "H": "Apprentissage", "I": "Workspace et collaboration",
}
PATH_AGENTS = {"A": ["decouverte", "architecte", "builder", "gouvernance"], "B": [], "C": ["gouvernance"],
               "D": [], "D'": [], "E": ["builder", "gouvernance"], "F": ["decouverte", "architecte"],
               "G": ["gouvernance"], "H": ["gouvernance"], "I": []}


def _n(text: str) -> str:
    t = unicodedata.normalize("NFKD", (text or "").lower())
    return " " + "".join(c for c in t if not unicodedata.combining(c)) + " "


def _any(t: str, words) -> bool:
    return any(re.search(w, t) for w in words)


_WRITE = [r"\b(cree|creer|creez|construi|concevoir|concois|developp|ajoute|modifi|publie|publier|archive|supprim|"
          r"deploi|deploy|automatis|enregistr|met[s]? en service|lance[rz]? (le|la|un|une) (cycle|mission))"]
_COMPONENT = [r"\b(agent|outil|skill|flux|equipe|automatisation|pack|connecteur|tool)s?\b"]
_SIM = [r"\bet si\b", r"\bsimul", r"\bscenario", r"\bsi (on|nous|l'on)\b", r"\bque se passe", r"\bimpact d"]
_PHYSICAL = [r"\b(gare|voie|quai|train|ligne|aiguillage|ouvrage|pont|tunnel|actif|infrastructure|caten|signal)s?\b",
             r"\bretard"]
_ALERT = [r"\balerte", r"\banomalie", r"\bderive", r"\bincident", r"\bdepassement", r"\bbaisse (de|du|des)",
          r"\bchute (de|du|des)", r"\bseuil depasse"]
_RIGHTS = [r"\b(acces|droit|habilitation|autorisation|permission)s?\b.*\b(table|donnee|schema|catalogue|domaine)",
           r"\bpas (le )?droit", r"\bacces refuse", r"\bnon autorise", r"\bpermission denied"]
_LEARN = [r"\bbilan\b", r"\bretour d'experience", r"\benseignement", r"\bcloture", r"\bprevu (vs|versus|et) realise",
          r"\blecons? apprise"]
_EXTEND = [r"\betendre\b", r"\bnouvelle source", r"\bnouveau cas d'usage", r"\bajouter (la|le|les|une|un) .{0,40}"
           r"\b(au|a la|dans le) domaine", r"\benrichir le domaine"]
_TRANSFORM = [r"\btransform", r"\bfeuille de route", r"\bcible eia", r"\bplan de transformation", r"\bnouvelle entreprise",
              r"\bnouveau perimetre"]
_WORKSPACE = [r"\b(project|projet) workspace", r"\bcree[rz]? (un|le) (project|projet)\b", r"\bautre (workspace|domaine)",
              r"\binterroger (l'equipe|le domaine)"]
_SKILLS = {"decouverte": [r"\bprofil", r"\btables?\b", r"\bcolonnes?\b", r"\bcles?\b", r"\binventaire", r"\bdecouvr",
                          r"\bsources?\b", r"\bschema"],
           "architecte": [r"\bmesh\b", r"\borganigramme", r"\bdomaines?\b", r"\bcible\b", r"\bopportunit",
                          r"\barchitecture", r"\bto-be\b", r"\bas-is\b"],
           "builder": [r"\bagent", r"\boutil", r"\bskill", r"\bflux\b", r"\bpack\b", r"\bbrouillon"],
           "gouvernance": [r"\bconformit", r"\bpolitique", r"\bsecurit", r"\brisque", r"\bqualite", r"\brgpd",
                           r"\bevaluer\b", r"\baudit", r"\bpublication", r"\bpublier", r"\bdeploi", r"\bautomatis"]}
_MENTION = re.compile(r"@(decouverte|découverte|architecte|builder|gouvernance)\b", re.I)


@dataclass
class Route:
    path: str
    label: str
    intent: str                     # lecture | ecriture
    simulation: str                 # non | proposee | oui
    validation: bool                # R3 : fiche de validation requise
    agents: list[str] = field(default_factory=list)
    mode: str = "mono"              # OPT-17 : mono | multi
    reasons: list[str] = field(default_factory=list)
    suggestion: str = ""            # R4

    @property
    def announcement(self) -> str:
        """R5 : une ligne pour le plan de travail."""
        who = ", ".join("@" + a for a in self.agents) or "HAKIM seul"
        sim = {"non": "sans simulation", "proposee": "simulation proposée (jamais imposée)", "oui": "avec simulation"}
        return (f"Parcours {self.path} — {self.label} : {who} ; {sim[self.simulation]} ; "
                + ("écriture sous fiche de validation." if self.validation else "lecture seule."))

    def as_dict(self) -> dict:
        return {"parcours": self.path, "libelle": self.label, "intention": self.intent, "simulation": self.simulation,
                "validation_requise": self.validation, "agents_systeme": self.agents, "mode": self.mode,
                "raisons": self.reasons, "suggestion": self.suggestion, "annonce": self.announcement}


def qualify(request: str, transformed_domains=None, known_domains=None) -> Route:
    """Qualifie une demande. transformed_domains / known_domains : noms de domaines (R4), facultatifs."""
    t = _n(request)
    write = _any(t, _WRITE)
    reasons = []
    if _any(t, _RIGHTS):
        path = "G"
    elif _any(t, _SIM):
        path = "D" if _any(t, _PHYSICAL) else "D'"
    elif _any(t, _LEARN):
        path = "H"
    elif _any(t, _ALERT):
        path = "C"
    elif _any(t, _WORKSPACE):
        path = "I"
    elif _any(t, _TRANSFORM):
        path = "A"
    elif _any(t, _EXTEND):
        path = "F"
    elif write and _any(t, _COMPONENT):
        path = "E"
    else:
        path = "B"
    reasons.append(f"parcours {path} : {PATHS[path].lower()}")
    # R1 / R2 : simulation seulement si hypothèse + actif physique + impact ; proposée, jamais imposée
    simulation = "non"
    if path in ("D", "D'"):
        simulation = "proposee"
        reasons.append("hypothèse « et si » : simulation proposée (R2)")
    elif path == "C" and _any(t, _PHYSICAL):
        simulation = "proposee"
        reasons.append("alerte avec impact physique : simulation optionnelle")
    agents = list(PATH_AGENTS[path])
    for key, pats in _SKILLS.items():                      # OPT-06 : compétences citées
        if _any(t, pats) and key not in agents and path not in ("B", "G", "I"):
            agents.append(key)
    if write and path not in ("G",) and "gouvernance" not in agents and \
            _any(t, [r"\bpubli", r"\bdeploi", r"\bdeploy", r"\bautomatis", r"\bmet[s]? en service"]):
        agents.append("gouvernance")                       # I5
        reasons.append("publication / déploiement / automatisation : @gouvernance consulté (I5)")
    for m in _MENTION.findall(request or ""):              # I1 : mention explicite respectée
        k = "decouverte" if m.lower().startswith("d") else m.lower()
        if k not in agents:
            agents.insert(0, k)
        reasons.append(f"@{k} mentionné par l'utilisateur")
    validation = write and path not in ("B", "G")          # R3
    if validation:
        reasons.append("demande d'écriture : fiche de validation selon le niveau d'autonomie (R3)")
    suggestion = ""
    if known_domains is not None and transformed_domains is not None:   # R4
        for d in known_domains:
            if _n(d).strip() and _n(d).strip() in t and d not in set(transformed_domains) and path in ("B", "C", "E"):
                suggestion = (f"Le domaine « {d} » n'est pas encore transformé : parcours F (étendre) ou A "
                              "(transformation complète) proposé.")
                reasons.append("domaine non transformé (R4)")
                break
    return Route(path, PATHS[path], "ecriture" if write else "lecture", simulation, validation, agents,
                 "multi" if len(agents) > 1 else "mono", reasons, suggestion)
