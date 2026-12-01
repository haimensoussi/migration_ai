"""V1 L6 — Team Builder en trois modes (FB29, FB30, FB31), même objet équipe (TB1), organigramme (FB32).

- Mode manuel : composition libre (chef, membres, rôles, limites de délégation).
- Mode assisté par IA : équipe proposée depuis un objectif (agents publiés les plus proches) ; proposition = hypothèse.
- Mode depuis un modèle : Team Blueprint (modèles d'équipe du catalogue AG01-AG10), rôles reliés aux agents existants.
Les trois modes produisent un brouillon d'équipe (backend.teams.normalize) validé par backend.teams.validate.
L'organigramme est un modèle de données (nœuds, liens) : déplacer, ajouter, retirer, changer de chef, comparer deux
versions. Le glisser-déposer natif n'existe pas dans Streamlit (RK06) : l'écran utilise sélection + actions.
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field

from backend import provenance as PV
from backend import teams as TM
from backend.business_skills import _tok
from backend.eia import agent_catalog as AC
from backend.eia import agent_models as AM

MODES = {"ia": "Assisté par IA", "manuel": "Manuel", "modele": "Depuis un modèle"}
DEFAULT_LIMITS = {"max_echanges": 6, "max_secondes": 120}


@dataclass
class TeamDraft:
    mode: str
    team: dict                                   # forme backend.teams.normalize
    roles: dict = field(default_factory=dict)    # agent_id -> rôle
    limits: dict = field(default_factory=lambda: dict(DEFAULT_LIMITS))
    knowledge: list = field(default_factory=list)  # tables UC / collections (TB7)
    gaps: list = field(default_factory=list)       # rôles sans agent existant (à créer)
    provenance: dict = field(default_factory=dict)
    source: str = ""

    def fingerprint(self) -> str:
        return fingerprint(self.team)

    def as_dict(self) -> dict:
        return {"mode": self.mode, "mode_libelle": MODES[self.mode], "equipe": self.team, "roles": self.roles,
                "limites": self.limits, "connaissances": self.knowledge, "roles_a_creer": self.gaps,
                "provenance": self.provenance, "source": self.source, "empreinte": self.fingerprint()}


def fingerprint(team: dict) -> str:
    t = TM.normalize(team)
    key = {"lead": t["lead_agent_id"], "members": sorted(t["members"]), "primary": sorted(t["primary"])}
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]


def _base(name: str, mission: str, filiere: str, owner: str) -> dict:
    return {"name": name, "mission": mission[:TM.MAX_MISSION], "filiere": filiere, "human_owner": owner,
            "members": [], "lead_agent_id": None}


def manual(name: str, mission: str, lead: str | None, members: list[str], filiere: str = "Transverse",
           owner: str = "", roles: dict | None = None, limits: dict | None = None) -> TeamDraft:
    t = {**_base(name, mission, filiere, owner), "members": list(members), "lead_agent_id": lead}
    return TeamDraft("manuel", TM.normalize(t), dict(roles or {}), {**DEFAULT_LIMITS, **(limits or {})},
                     provenance=PV.label(["composition saisie par l'utilisateur"]), source="saisie")


def _published(agents: list[dict]) -> list[dict]:
    return [a for a in agents if a.get("status") == "publie"]


def _match(text: str, agents: list[dict], exclude: set) -> tuple[dict | None, float]:
    need, best, score = _tok(text), None, 0.0
    for a in agents:
        if a["agent_id"] in exclude:
            continue
        s = len(need & _tok(f"{a.get('name', '')} {a.get('description', '')}")) / max(1, len(need))
        if s > score:
            best, score = a, s
    return best, round(score, 2)


def assisted(objective: str, agents: list[dict], name: str = "", filiere: str = "Transverse", owner: str = "",
             max_members: int = 4) -> TeamDraft:
    """Mode IA : membres = agents publiés les plus proches de l'objectif ; chef = coordinateur publié disponible."""
    pub = _published(agents)
    leads = [a for a in pub if TM.is_coordinator(a)]
    plain = [a for a in pub if not TM.is_coordinator(a)]
    need = _tok(objective)
    scored = sorted(((len(need & _tok(f"{a.get('name', '')} {a.get('description', '')}")) / max(1, len(need)), a)
                     for a in plain), key=lambda x: -x[0])
    members = [a for s, a in scored if s > 0][:max_members]
    lead, _ = _match(objective, leads, set())
    gaps = [] if members else ["Aucun agent publié ne couvre l'objectif : agent à concevoir avec @builder"]
    if len(members) > 1 and lead is None:
        gaps.append("Chef d'équipe (agent coordinateur) à créer")
    t = {**_base(name or f"Équipe {objective[:40]}", objective, filiere, owner),
         "members": [a["agent_id"] for a in members], "lead_agent_id": lead["agent_id"] if lead else None}
    roles = {a["agent_id"]: "membre" for a in members}
    return TeamDraft("ia", TM.normalize(t), roles, gaps=gaps, source=f"objectif : {objective[:200]}",
                     provenance=PV.label([f"{len(pub)} agent(s) publié(s) consultés"],
                                         ["Proposition par proximité lexicale : à ajuster et à tester"]))


def blueprints() -> list[dict]:
    """Team Blueprints : modèles d'équipe du catalogue, rôles = modèles d'agents AG01-AG10."""
    out = []
    for tid, t in AC.TEMPLATES.items():
        roles = [{"code": c, "role": AM.CATEGORIES.get(c, {}).get("nom", c),
                  "fonctions": AM.CATEGORIES.get(c, {}).get("fonctions", "")} for c in t["modeles"]]
        out.append({"id": tid, "nom": t["nom"], "description": t["description"], "roles": roles,
                    "prerequis": t.get("prerequis", [])})
    return out


def from_blueprint(blueprint_id: str, agents: list[dict], name: str = "", filiere: str = "Transverse",
                   owner: str = "") -> TeamDraft:
    bp = next((b for b in blueprints() if b["id"] == blueprint_id), None)
    if bp is None:
        raise KeyError(f"Modèle d'équipe inconnu : {blueprint_id}")
    pub = [a for a in _published(agents) if not TM.is_coordinator(a)]
    used, members, roles, gaps = set(), [], {}, []
    for r in bp["roles"]:
        a, s = _match(f"{r['code']} {r['role']} {r['fonctions']}", pub, used)
        if a is not None and (s >= 0.2 or r["code"].lower() in (a.get("name", "") + a.get("description", "")).lower()):
            used.add(a["agent_id"])
            members.append(a["agent_id"])
            roles[a["agent_id"]] = f"{r['code']} · {r['role']}"
        else:
            gaps.append(f"{r['code']} · {r['role']} : aucun agent publié, à créer (Agent Builder)")
    lead, _ = _match(bp["nom"], [a for a in _published(agents) if TM.is_coordinator(a)], set())
    t = {**_base(name or bp["nom"], bp["description"], filiere, owner), "members": members,
         "lead_agent_id": lead["agent_id"] if lead else None}
    return TeamDraft("modele", TM.normalize(t), roles, gaps=gaps, source=f"modèle : {bp['nom']}",
                     provenance=PV.label([f"Team Blueprint {bp['id']}"],
                                         ["Correspondance rôle -> agent à vérifier"] if members else []))


def from_roles(name: str, description: str, roles: list[dict], agents: list[dict], filiere: str = "Transverse",
               owner: str = "", source: str = "") -> TeamDraft:
    """Rôles génériques (Sector Pack, modèle partagé) -> brouillon : chaque rôle relié à l'agent publié le plus proche."""
    pub = [a for a in _published(agents) if not TM.is_coordinator(a)]
    used, members, mapped, gaps = set(), [], {}, []
    for r in roles:
        a, s = _match(f"{r.get('role', '')} {r.get('fonctions', '')}", pub, used)
        if a is not None and s >= 0.2:
            used.add(a["agent_id"])
            members.append(a["agent_id"])
            mapped[a["agent_id"]] = r.get("role", "")
        else:
            gaps.append(f"{r.get('role', '?')} : aucun agent publié, à créer (Agent Builder)")
    lead, _ = _match(name, [a for a in _published(agents) if TM.is_coordinator(a)], set())
    t = {**_base(name, description, filiere, owner), "members": members,
         "lead_agent_id": lead["agent_id"] if lead else None}
    return TeamDraft("modele", TM.normalize(t), mapped, gaps=gaps, source=source,
                     provenance=PV.label([source], ["Correspondance rôle -> agent à vérifier"] if members else []))


def to_blueprint(team: dict, agents: list[dict], roles: dict | None = None) -> dict:
    """TB4 : une équipe réussie devient un modèle réutilisable (rôles et outils types, sans données)."""
    by = {a["agent_id"]: a for a in agents}
    t = TM.normalize(team)
    return {"nom": f"Modèle — {t['name']}", "mission": t["mission"], "filiere": t["filiere"],
            "chef": (by.get(t["lead_agent_id"]) or {}).get("name") if t["lead_agent_id"] else None,
            "roles": [{"role": (roles or {}).get(m) or (by.get(m) or {}).get("name", m),
                       "outils": list((by.get(m) or {}).get("tool_ids") or [])} for m in t["members"]],
            "statut": "à valider"}


# -- organigramme (FB32) ----------------------------------------------------------------------------------------
def org(team: dict, agents: list[dict], roles: dict | None = None) -> dict:
    t = TM.normalize(team)
    by = {a["agent_id"]: a for a in agents}
    nodes, edges = [], []
    if t["human_owner"]:
        nodes.append({"id": "humain", "type": "humain", "label": t["human_owner"], "niveau": 0})
    if t["lead_agent_id"]:
        nodes.append({"id": t["lead_agent_id"], "type": "chef", "niveau": 1,
                      "label": (by.get(t["lead_agent_id"]) or {}).get("name", t["lead_agent_id"])})
        if t["human_owner"]:
            edges.append(("humain", t["lead_agent_id"]))
    for i, m in enumerate(t["members"]):
        nodes.append({"id": m, "type": "membre", "niveau": 2, "position": i, "principal": m in t["primary"],
                      "role": (roles or {}).get(m, ""), "label": (by.get(m) or {}).get("name", m)})
        edges.append((t["lead_agent_id"] or ("humain" if t["human_owner"] else m), m))
    return {"noeuds": nodes, "liens": [e for e in edges if e[0] != e[1]]}


def dot(chart: dict) -> str:
    def q(s):
        return '"' + str(s).replace('"', "'") + '"'
    lines = ["digraph G {", "rankdir=TB;", 'node [shape=box, style="rounded,filled", fontname="Helvetica"];']
    color = {"humain": "#F3F8EB", "chef": "#76B900", "membre": "#FFFFFF"}
    for n in chart["noeuds"]:
        lab = n["label"] + (f"\\n{n['role']}" if n.get("role") else "") + (" (principal)" if n.get("principal") else "")
        lines.append(f'{q(n["id"])} [label={q(lab)}, fillcolor="{color[n["type"]]}"];')
    lines += [f"{q(a)} -> {q(b)};" for a, b in chart["liens"]]
    return "\n".join(lines + ["}"])


def move(team: dict, agent_id: str, delta: int) -> dict:
    t = copy.deepcopy(TM.normalize(team))
    ms = t["members"]
    if agent_id not in ms:
        raise ValueError("Membre absent de l'équipe.")
    i = ms.index(agent_id)
    j = max(0, min(len(ms) - 1, i + delta))
    ms.insert(j, ms.pop(i))
    return t


def add_member(team: dict, agent_id: str) -> dict:
    t = copy.deepcopy(TM.normalize(team))
    if agent_id and agent_id not in t["members"] and agent_id != t["lead_agent_id"]:
        t["members"].append(agent_id)
    return TM.normalize(t)


def remove_member(team: dict, agent_id: str) -> dict:
    t = copy.deepcopy(TM.normalize(team))
    t["members"] = [m for m in t["members"] if m != agent_id]
    t["primary"] = [m for m in t["primary"] if m != agent_id]
    return TM.normalize(t)


def toggle_primary(team: dict, agent_id: str) -> dict:
    t = copy.deepcopy(TM.normalize(team))
    t["primary"] = [m for m in t["primary"] if m != agent_id] if agent_id in t["primary"] else t["primary"] + [agent_id]
    return TM.normalize(t)


def set_lead(team: dict, agent_id: str | None) -> dict:
    t = copy.deepcopy(TM.normalize(team))
    t["lead_agent_id"] = agent_id or None
    t["members"] = [m for m in t["members"] if m != agent_id]
    return TM.normalize(t)


def diff(before: dict, after: dict) -> dict:
    """Comparer deux versions (brouillon / publié)."""
    a, b = TM.normalize(before or {}), TM.normalize(after or {})
    return {"ajoutes": [m for m in b["members"] if m not in a["members"]],
            "retires": [m for m in a["members"] if m not in b["members"]],
            "chef": None if a["lead_agent_id"] == b["lead_agent_id"] else {"avant": a["lead_agent_id"],
                                                                           "apres": b["lead_agent_id"]},
            "ordre_modifie": [m for m in a["members"] if m in b["members"]] != [m for m in b["members"] if m in a["members"]],
            "champs": [k for k in ("name", "mission", "filiere", "human_owner", "handle") if a[k] != b[k]]}
