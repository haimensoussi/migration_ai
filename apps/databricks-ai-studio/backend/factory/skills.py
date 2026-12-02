"""V1.1 L08 — Skills et Tools système de la Workspace Factory (WF-SK01 à WF-SK12).

Un Skill système = contrat (entrées, sorties) + rôle propriétaire + implémentation unique. Les 10 Skills Python
appellent les services déterministes ; les 2 Skills LLM (SK01, SK02) appellent les agents Leader et Architect.
Les schémas d'outils (tool_schemas) exposent ces Skills au function-calling du Runtime existant (I3).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from backend.factory import validation as V


@dataclass(frozen=True)
class SystemSkill:
    skill_id: str
    name: str
    role: str
    kind: str                            # python | llm
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    run: Callable


def _s(i, n, role, kind, ins, outs, fn):
    return SystemSkill(f"WF-SK{i:02d}", n, role, kind, tuple(ins), tuple(outs), fn)


SKILLS: tuple[SystemSkill, ...] = (
    _s(1, "analyser_demande", "WF-AG01", "llm", ["demande", "contexte"], ["plan"],
       lambda t, demande, contexte=None: t.leader.plan(demande, contexte or {})),
    _s(2, "concevoir_workspace", "WF-AG02", "llm", ["demande"], ["conception"],
       lambda t, demande: t.architect.design(demande)),
    _s(3, "generer_workspace", "WF-AG03", "python", ["conception", "proprietaire"], ["manifeste", "cree"],
       lambda t, conception, proprietaire="": t.builder.build(conception, proprietaire)),
    _s(4, "associer_assets", "WF-AG04", "python", ["workspace_id", "references"], ["manifeste"],
       lambda t, workspace_id, references: t.asset.associate(workspace_id, references)),
    _s(5, "generer_assets_initiaux", "WF-AG04", "python", ["workspace_id"], ["manifeste", "ajouts"],
       lambda t, workspace_id: t.generator.generate(workspace_id)),
    _s(6, "valider_conformite", "WF-AG05", "python", ["workspace_id"], ["rapport"],
       lambda t, workspace_id: V.report(t.engine, workspace_id)),
    _s(7, "analyser_impacts", "WF-AG06", "python", ["workspace_id", "action"], ["impact"],
       lambda t, workspace_id, action: t.lifecycle.impact(workspace_id, action)),
    _s(8, "calculer_diff", "WF-AG06", "python", ["avant", "apres"], ["diff"],
       lambda t, avant, apres: __import__("backend.factory.manifest", fromlist=["diff"]).diff(avant, apres)),
    _s(9, "mettre_a_niveau", "WF-AG06", "python", ["workspace_id", "version", "validateur"], ["manifeste", "diff"],
       lambda t, workspace_id, version, validateur: t.lifecycle.upgrade_template(workspace_id, version, validateur)),
    _s(10, "archiver_restaurer", "WF-AG06", "python", ["workspace_id", "operation", "validateur"], ["manifeste"],
       lambda t, workspace_id, operation, validateur: getattr(t.lifecycle, operation)(workspace_id, validateur)
       if operation in ("archive", "restore") else (_ for _ in ()).throw(ValueError(operation))),
    _s(11, "diagnostiquer", "WF-AG06", "python", ["workspace_id"], ["rapport", "plan"],
       lambda t, workspace_id: t.lifecycle.diagnose(workspace_id)),
    _s(12, "reparer", "WF-AG06", "python", ["workspace_id", "validateur"], ["manifeste", "rapport"],
       lambda t, workspace_id, validateur: t.lifecycle.repair(workspace_id, validateur)),
)
BY_ID = {s.skill_id: s for s in SKILLS}
BY_NAME = {s.name: s for s in SKILLS}


def tool_schemas(role: str | None = None) -> list[dict]:
    """Schémas « function » compatibles chat completions (entrées en chaînes ; validation côté service)."""
    return [{"type": "function", "function": {
        "name": s.name, "description": f"{s.skill_id} ({s.role}, {s.kind})",
        "parameters": {"type": "object", "properties": {i: {"type": "string"} for i in s.inputs},
                       "required": list(s.inputs[:1])}}}
            for s in SKILLS if role is None or s.role == role]


def invoke(team, name_or_id: str, **inputs):
    s = BY_ID.get(name_or_id) or BY_NAME.get(name_or_id)
    if s is None:
        raise KeyError(f"Skill système inconnu : {name_or_id}")
    unknown = set(inputs) - set(s.inputs)
    if unknown:
        raise ValueError(f"Entrées inconnues pour {s.skill_id} : {sorted(unknown)}")
    team.trace.append((s.skill_id, s.role, s.kind))
    return s.run(team, **inputs)
