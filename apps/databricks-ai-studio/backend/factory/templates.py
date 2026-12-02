"""V1.1 L05 — Workspace Templates : structure standard WS01-WS20 d'un Workspace.

Chaque composant est rattaché à un espace fonctionnel (Maker Studio, Business Portal ou commun) et, lorsqu'elle
existe, à la page V1 qu'il réutilise (Develop Once : aucune page n'est dupliquée par Workspace).
"""
from __future__ import annotations

from dataclasses import dataclass

COMMON, MAKER, BUSINESS = "commun", "maker_studio", "business_portal"


@dataclass(frozen=True)
class Component:
    comp_id: str
    name: str
    space: str
    page: str | None = None          # page V1 réutilisée (views/...), None = à développer (I5)
    mandatory: bool = True


COMPONENTS: tuple[Component, ...] = (
    Component("WS01", "Accueil", COMMON, "views/accueil.py"),
    Component("WS02", "HAKIM", COMMON, "views/hakim.py"),
    Component("WS03", "Maker Studio", MAKER, None),
    Component("WS04", "Business Portal", BUSINESS, None),
    Component("WS05", "Transformation Center", MAKER, "views/transformation.py"),
    Component("WS06", "EIA Factory", MAKER, "views/assessment.py"),
    Component("WS07", "Data Intelligence", MAKER, None),
    Component("WS08", "Data Mesh", MAKER, None),
    Component("WS09", "Knowledge Center", MAKER, "views/knowledge_center.py"),
    Component("WS10", "Business Skills", MAKER, "views/business_skills.py"),
    Component("WS11", "Agents & Teams", MAKER, "views/equipes.py"),
    Component("WS12", "Agent Mesh", BUSINESS, "views/agent_mesh.py"),
    Component("WS13", "AI Tools", MAKER, "views/tool_catalog.py"),
    Component("WS14", "Business Tools", BUSINESS, None),
    Component("WS15", "IA Apps", BUSINESS, None),
    Component("WS16", "Workflows", MAKER, "views/flux.py"),
    Component("WS17", "Business Cockpit", BUSINESS, "views/cockpit.py"),
    Component("WS18", "Decision Center", BUSINESS, "views/decisions.py"),
    Component("WS19", "Action Center", BUSINESS, "views/action_center.py"),
    Component("WS20", "Gouvernance", COMMON, "views/validation.py"),
)


@dataclass(frozen=True)
class WorkspaceTemplate:
    template_id: str
    version: str
    components: tuple[Component, ...]
    description: str = ""

    def ids(self) -> list[str]:
        return [c.comp_id for c in self.components]


GENERIC = WorkspaceTemplate("generic", "1.4.0", COMPONENTS, "Template générique : 20 composants, 3 espaces")
TEMPLATES = {f"{GENERIC.template_id}@{GENERIC.version}": GENERIC}


def get(template_id: str = "generic", version: str | None = None) -> WorkspaceTemplate:
    if version:
        t = TEMPLATES.get(f"{template_id}@{version}")
    else:
        cands = sorted((t for t in TEMPLATES.values() if t.template_id == template_id),
                       key=lambda t: tuple(int(x) for x in t.version.split(".")))
        t = cands[-1] if cands else None
    if t is None:
        raise KeyError(f"Template inconnu : {template_id}@{version or 'dernier'}")
    return t


def register(t: WorkspaceTemplate) -> None:
    """Publie une nouvelle version de template (utilisée par WF-UPGRADE, I3)."""
    ids = t.ids()
    if len(set(ids)) != len(ids):
        raise ValueError("Identifiants de composants en double")
    missing = [c.comp_id for c in COMPONENTS if c.mandatory and c.comp_id not in ids]
    if missing:
        raise ValueError(f"Composants obligatoires absents : {missing}")
    TEMPLATES[f"{t.template_id}@{t.version}"] = t
