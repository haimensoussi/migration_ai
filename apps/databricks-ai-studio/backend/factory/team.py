"""V1.1 L07 — Workspace Factory Team : 6 rôles système, approche hybride (2 LLM + 4 façades Python).

* WF-AG01 Leader (LLM) : comprend la demande, choisit le workflow, sélectionne les rôles nécessaires (jamais les 6
  par principe), construit le plan. Repli déterministe si le modèle est indisponible ou sa sortie invalide.
* WF-AG02 Workspace Architect (LLM) : conçoit le Workspace (nom, domaine, objectifs, configuration). Il ne conçoit
  PAS l'organisation métier : toute clé d'organisation proposée est retirée (rôle de l'EIA Architect).
* WF-AG03 Builder, WF-AG04 Asset, WF-AG05 Validation, WF-AG06 Lifecycle : façades sur les services Python (0 LLM).
Le LLM est appelé via le contrat LLMProvider existant (aucun SDK, aucun deuxième Runtime).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from backend.factory import templates as T
from backend.factory import validation as V
from backend.factory.asset_generator import AssetGenerator
from backend.factory.engine import FactoryEngine, FactoryError, GenerationRequest
from backend.factory.lifecycle import Lifecycle
from backend.llm_calls import call_model
from backend.providers.errors import LLMError

ROLES = {
    "WF-AG01": ("Workspace Factory Leader", "llm"), "WF-AG02": ("Workspace Architect", "llm"),
    "WF-AG03": ("Workspace Builder", "python"), "WF-AG04": ("Workspace Asset Agent", "python"),
    "WF-AG05": ("Workspace Validation Agent", "python"), "WF-AG06": ("Workspace Lifecycle Agent", "python"),
}
WORKFLOW_ROLES = {
    "create": ("WF-AG01", "WF-AG02", "WF-AG04", "WF-AG03", "WF-AG05"),
    "configure": ("WF-AG01", "WF-AG02", "WF-AG06", "WF-AG03", "WF-AG05"),
    "extend": ("WF-AG01", "WF-AG02", "WF-AG04", "WF-AG03", "WF-AG05"),
    "validate": ("WF-AG05",),
    "upgrade": ("WF-AG01", "WF-AG06", "WF-AG03", "WF-AG05"),
    "diagnose": ("WF-AG01", "WF-AG05", "WF-AG06"),
    "repair": ("WF-AG06", "WF-AG03", "WF-AG05"),
    "archive": ("WF-AG06",),
    "restore": ("WF-AG06", "WF-AG05"),
}
INTENTS = tuple(WORKFLOW_ROLES)
_RULES = (("restore", r"restaur"), ("archive", r"archiv"), ("repair", r"r[ée]par|corrig"),
          ("diagnose", r"diagnos"), ("upgrade", r"(mise?|mets|mettre|met) à (jour|niveau)|upgrade|template v"),
          ("extend", r"ajout|[ée]tend|extend|capacit"), ("configure", r"configur|param[èe]tr"),
          ("validate", r"valid|conformit|contr[ôo]l"), ("create", r"cr[ée]e|nouveau workspace|cr[ée]ation"))
ORG_KEYS = ("agents", "teams", "equipes", "managers", "organisation", "organization", "org", "agent_mesh")


def classify(text: str) -> str | None:
    t = (text or "").lower()
    return next((k for k, rx in _RULES if re.search(rx, t)), None)


def _json(content: str) -> dict:
    m = re.search(r"\{.*\}", content or "", re.S)
    if not m:
        raise ValueError("aucun objet JSON")
    return json.loads(m.group(0))


@dataclass
class Usage:
    llm_calls: int = 0
    tokens: int = 0
    fallbacks: int = 0


@dataclass
class Plan:
    intent: str
    workspace_id: str | None
    roles: tuple[str, ...]
    steps: list[str]
    source: str                    # llm | regles | repli_regles
    summary: str = ""


class _LLMAgent:
    system = ""

    def __init__(self, llm, model: str, usage: Usage):
        self.llm, self.model, self.usage = llm, model, usage

    def ask(self, user: str) -> dict:
        u: dict = {}
        res = call_model(self.llm, self.model, [{"role": "system", "content": self.system},
                                                {"role": "user", "content": user}],
                         temperature=0, max_tokens=1200, usage=u)
        self.usage.llm_calls += 1
        self.usage.tokens += int(u.get("total_tokens") or 0)
        return _json((res.get("message") or {}).get("content") or "")


class FactoryLeader(_LLMAgent):
    system = ("WF-AG01 Workspace Factory Leader. Réponds uniquement en JSON : "
              '{"intent": un de ' + "/".join(INTENTS) + ', "workspace": nom ou null, "resume": phrase}.')

    def plan(self, demande: str, contexte: dict | None = None) -> Plan:
        contexte = contexte or {}
        intent, ws, summary, source = None, contexte.get("workspace_id"), "", "regles"
        if self.llm is not None:
            try:
                out = self.ask(json.dumps({"demande": demande, "contexte": contexte}, ensure_ascii=False))
                if out.get("intent") in INTENTS:
                    intent, summary, source = out["intent"], str(out.get("resume") or ""), "llm"
                    ws = ws or out.get("workspace")
                else:
                    raise ValueError(f"intent hors liste : {out.get('intent')!r}")
            except (LLMError, ValueError, json.JSONDecodeError):
                self.usage.fallbacks += 1
                source = "repli_regles"
        if intent is None:
            intent = classify(demande)
            if intent is None:
                raise FactoryError("Demande non reconnue : précisez l'opération (créer, configurer, ...)")
        roles = WORKFLOW_ROLES[intent]
        return Plan(intent, ws, roles, [f"{r} {ROLES[r][0]}" for r in roles], source, summary)


@dataclass
class Design:
    name: str
    domain: str
    objectives: list[str]
    sources: list[str] = field(default_factory=list)
    config: dict = field(default_factory=dict)
    source: str = "regles"
    removed: list[str] = field(default_factory=list)      # clés d'organisation retirées (EIA Architect)


class WorkspaceArchitect(_LLMAgent):
    system = ("WF-AG02 Workspace Architect. Conçois l'environnement d'un Workspace, jamais son organisation "
              'métier. JSON : {"name", "domain", "objectives": [..], "config": {cle: valeur}}.')

    def design(self, demande: dict) -> Design:
        base = Design(str(demande.get("name") or "").strip(), str(demande.get("domain") or "").strip(),
                      [o for o in demande.get("objectives") or [] if str(o).strip()],
                      list(demande.get("sources") or []))
        if self.llm is None:
            return base
        try:
            out = self.ask(json.dumps(demande, ensure_ascii=False))
        except (LLMError, ValueError, json.JSONDecodeError):
            self.usage.fallbacks += 1
            base.source = "repli_regles"
            return base
        removed = sorted(k for k in out if k.lower() in ORG_KEYS)
        cfg = {str(k): str(v) for k, v in (out.get("config") or {}).items()
               if str(k).lower() not in ORG_KEYS and len(str(v)) <= V.MAX_CONFIG_VALUE}
        objs = [str(o) for o in out.get("objectives") or [] if str(o).strip()] or base.objectives
        return Design(base.name or str(out.get("name") or ""), base.domain or str(out.get("domain") or ""),
                      objs, base.sources, cfg, "llm", removed)


class Builder:
    def __init__(self, engine: FactoryEngine, generator: AssetGenerator):
        self.engine, self.generator = engine, generator

    def build(self, d: Design, owner: str = "", synthetic: bool = False):
        m, created = self.engine.generate(GenerationRequest(d.name, d.domain, d.objectives, d.sources, owner,
                                                            synthetic=synthetic))
        m, _ = self.generator.generate(m.workspace_id)
        if d.config and any(m.cfg().get(k) != v for k, v in d.config.items()):
            m = self.engine.store.save(m.evolve(config={**m.cfg(), **d.config}), "configure", "conception WF-AG02")
        return m, created


class AssetAgent:
    def __init__(self, engine: FactoryEngine):
        self.engine = engine

    def associate(self, workspace_id: str, refs: list[str]):
        m = self.engine.get(workspace_id)
        add = [r for r in refs if r not in m.assets]
        for r in add:
            self.engine.assets.resolve(r, workspace_id)
        return m if not add else self.engine.store.save(m.evolve(assets=[*m.assets, *add]), "assets", str(add))


class FactoryTeam:
    """Point d'entrée unique de la Workspace Factory Team (utilisé par HAKIM et les workflows en I3)."""

    def __init__(self, engine: FactoryEngine | None = None, llm=None, model: str = "", lifecycle=None):
        self.engine = engine or FactoryEngine()
        self.usage = Usage()
        self.leader = FactoryLeader(llm, model, self.usage)
        self.architect = WorkspaceArchitect(llm, model, self.usage)
        self.generator = AssetGenerator(self.engine)
        self.builder = Builder(self.engine, self.generator)
        self.asset = AssetAgent(self.engine)
        self.lifecycle = lifecycle or Lifecycle(self.engine)
        self.trace: list = []

    @staticmethod
    def roles_for(intent: str) -> tuple[str, ...]:
        return WORKFLOW_ROLES[intent]
