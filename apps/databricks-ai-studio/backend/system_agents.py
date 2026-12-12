"""V1 L3 — Agents système du Core EIA (FB02) : @decouverte, @architecte, @builder, @gouvernance.

Règles (05_System_Agents) : I1 l'utilisateur parle à HAKIM, les agents système sont mentionnables mais jamais
obligatoires ; I2 ils lisent et proposent, seule HAKIM écrit après confirmation ; I3 limites de délégation
(défaut 6 échanges / 120 s par tour) ; I4 résultats par référence ; I5 @gouvernance avant toute publication,
déploiement ou automatisation ; I6 visibles dans le Catalogue d'agents seulement.
Contrats : OPT-11 (délégation : objectif, limites, format attendu), OPT-12 (résultat normalisé) ;
OPT-15 cache réseau (même agent, même question, même Workspace) pendant la session.
"""
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field

from backend.agent_runtime import AgentConfig

MAX_CALLS, MAX_SECONDS, CACHE_TTL, SUB_ITERATIONS = 6, 120.0, 600.0, 6
# Outils jamais confiés à un agent système : délégation (pas de second niveau) et toute écriture.
NO_DELEGATION = {"demander_a_equipe", "demander_a_agent", "consulter_agent_systeme", "aiguiller_demande", "ouvrir_page", "hakim_plan_travail"}


@dataclass(frozen=True)
class SystemAgent:
    key: str
    handle: str
    name: str
    title: str
    code: str                 # rattachement au catalogue AG01-AG10
    mission: str
    steps: str                # étapes du pipeline où il est sollicité
    tools: tuple[str, ...]
    focus: str

    @property
    def agent_id(self) -> str:
        return f"system_{self.key}"


AGENTS: dict[str, SystemAgent] = {a.key: a for a in (
    SystemAgent("decouverte", "decouverte", "@decouverte", "Discovery Agent", "AG01",
                "Découvrir données, ressources, connaissances et actifs : inventaire, profils, clés, liens, "
                "domaines candidats.", "1, 2, 3, 10",
                ("explorer_donnees", "transformation_plans", "transformation_etat", "eia_team_builder",
                 "creer_visuel", "contexte_page", "aide_plateforme"),
                "Profile les tables (complétude, unicité, clés candidates, liens) et distingue les constats "
                "statistiques des exigences métier."),
    SystemAgent("architecte", "architecte", "@architecte", "EIA Architect", "AG10",
                "Identifier domaines, Data Mesh, Agent Mesh, cible EIA et opportunités IA ; organigrammes AS-IS / "
                "TO-BE.", "3, 4, 6, 10",
                ("transformation_plans", "transformation_etat", "trouver_agents", "lister_equipes",
                 "eia_catalogue_agents", "eia_team_builder", "creer_smartart", "explorer_donnees", "contexte_page"),
                "Propose une cible par domaine (équipes, agents AG01-AG10, KPI candidats) à faire valider."),
    SystemAgent("builder", "builder", "@builder", "Engineering & Builder", "AG09",
                "Construire Skills, agents, équipes, outils, automatisations et Packs, sous forme de brouillons "
                "proposés à HAKIM.", "5, 8, 12",
                ("lister_agents", "decrire_agent", "lister_outils", "decrire_outil", "concevoir_agent",
                 "concevoir_outil", "verifier_outil", "tester_outil", "ameliorer_outil", "lister_connexions",
                 "eia_catalogue_agents", "trouver_agents"),
                "Réutilise d'abord l'existant (agents, outils) ; tout ce que tu proposes reste un brouillon que "
                "HAKIM fera confirmer."),
    SystemAgent("gouvernance", "gouvernance", "@gouvernance", "Governance & Quality", "AG08",
                "Vérifier sécurité, conformité, qualité et politiques ; évaluer agents et décisions.",
                "7, 8, 11, 12, 13",
                ("lister_agents", "decrire_agent", "comparer_versions", "lister_outils", "decrire_outil",
                 "tester_outil", "activite", "diagnostiquer_echec", "lister_equipes", "contexte_page"),
                "Rends un avis argumenté (conforme / réserves / bloquant) avec les risques ; l'arbitrage final "
                "reste humain."),
)}
HANDLES = {a.handle: a.key for a in AGENTS.values()}


def find(name: str) -> SystemAgent | None:
    n = (name or "").strip().lower().lstrip("@")
    return AGENTS.get(n) or AGENTS.get(HANDLES.get(n, "")) or next(
        (a for a in AGENTS.values() if n in (a.agent_id, a.title.lower())), None)


def specs_for(agent: SystemAgent, all_specs) -> list:
    """Outils effectifs de l'agent : uniquement lecture, sans confirmation, sans délégation (I2)."""
    by_id = {s.tool_id: s for s in all_specs}
    return [by_id[t] for t in agent.tools if t in by_id and t not in NO_DELEGATION
            and by_id[t].read_only and not by_id[t].requires_confirmation]


def instructions(agent: SystemAgent) -> str:
    return (f"Tu es {agent.name} ({agent.title}, {agent.code}), agent système du Core EIA DISCOVERY (SNCF Réseau).\n"
            f"Mission : {agent.mission}\n{agent.focus}\n"
            "Règles : tu réponds à HAKIM, pas à l'utilisateur. Tu lis et tu proposes ; tu n'écris jamais et tu ne "
            "demandes aucune confirmation. Tu n'inventes ni objet, ni règle, ni seuil propre à SNCF Réseau : ce que "
            "tu proposes est « à valider ». Cite les tables, agents ou outils consultés.\n"
            "Format de réponse (contrat de résultat) :\nSYNTHÈSE : 2 à 4 phrases.\nÉLÉMENTS :\n- un élément par ligne"
            "\nRÉFÉRENCES :\n- objet consulté par ligne\nLIMITES : ce qui n'a pas pu être vérifié.\n"
            "Réponds en français, sans emoji.")


def config(agent: SystemAgent, model_endpoint: str, all_specs) -> AgentConfig:
    return AgentConfig(agent_id=agent.agent_id, version=1, name=agent.name, model_endpoint=model_endpoint,
                       instructions=instructions(agent), tool_ids=[s.tool_id for s in specs_for(agent, all_specs)],
                       temperature=0.1, max_iterations=SUB_ITERATIONS)


# -- OPT-11 contrat de délégation -----------------------------------------------------------------------------
@dataclass(frozen=True)
class DelegationContract:
    objective: str
    question: str
    expected: str = "synthèse, éléments, références, limites"
    workspace: str = ""
    limits: str = f"lecture seule ; {SUB_ITERATIONS} étapes au plus ; aucune écriture"

    def render(self) -> str:
        head = [f"Objectif : {self.objective.strip()[:600]}"]
        if self.workspace:
            head.append(f"Workspace actif : {self.workspace}")
        head += [f"Limites : {self.limits}", f"Format attendu : {self.expected[:300]}", "",
                 f"Question : {self.question.strip()[:2000]}"]
        return "\n".join(head)


# -- OPT-12 contrat de résultat ---------------------------------------------------------------------------------
_SECTIONS = {"SYNTHÈSE": "synthese", "SYNTHESE": "synthese", "ÉLÉMENTS": "elements", "ELEMENTS": "elements",
             "RÉFÉRENCES": "references", "REFERENCES": "references", "LIMITES": "limites"}
_HEAD = re.compile(r"^\s*\**\s*(SYNTH[ÈE]SE|[ÉE]L[ÉE]MENTS|R[ÉE]F[ÉE]RENCES|LIMITES)\s*\**\s*:?\s*(.*)$", re.I)


def normalize(agent: SystemAgent, text: str, tools_used: list[str], latency_ms: int = 0) -> dict:
    """Résultat normalisé ; un texte libre devient la synthèse (aucune information perdue)."""
    out = {"synthese": "", "elements": [], "references": [], "limites": ""}
    cur = None
    for line in (text or "").splitlines():
        m = _HEAD.match(line)
        if m:
            cur = _SECTIONS.get(m.group(1).upper().replace("É", "E").replace("È", "E"))
            rest = m.group(2).strip()
            if rest:
                _put(out, cur, rest)
            continue
        if line.strip() and cur:
            _put(out, cur, line.strip())
    if not any(out.values()):
        out["synthese"] = (text or "").strip()[:3000]
    return {"agent": agent.name, "titre": agent.title, "code": agent.code, **out,
            "outils_consultes": list(dict.fromkeys(tools_used)), "latence_ms": latency_ms, "ecriture": False}


def _put(out: dict, key: str | None, value: str) -> None:
    if key in ("elements", "references"):
        out[key].append(value.lstrip("-*• ").strip())
    elif key:
        out[key] = (out[key] + " " + value).strip()


# -- OPT-15 cache réseau ------------------------------------------------------------------------------------------
@dataclass
class NetworkCache:
    ttl: float = CACHE_TTL
    items: dict = field(default_factory=dict)
    hits: int = 0

    @staticmethod
    def key(agent: str, question: str, workspace: str = "") -> str:
        norm = " ".join((question or "").lower().split())
        return hashlib.sha256(f"{agent}|{workspace}|{norm}".encode()).hexdigest()[:24]

    def get(self, k: str):
        v = self.items.get(k)
        if v and time.monotonic() - v[0] < self.ttl:
            self.hits += 1
            return v[1]
        self.items.pop(k, None)
        return None

    def put(self, k: str, value) -> None:
        self.items[k] = (time.monotonic(), value)
        if len(self.items) > 100:
            self.items.pop(next(iter(self.items)))
