"""V1.1 L11 — WF-AG06 Workspace Lifecycle (service Python, 0 LLM) : impacts, archivage, restauration,
mise à niveau de template, diagnostic et réparation. Toute opération modifiante exige un validateur humain.
"""
from __future__ import annotations

from dataclasses import replace

from backend.factory import manifest as M
from backend.factory import templates as T
from backend.factory import validation as V
from backend.factory.engine import FactoryError

DEFAULT_CONFIG = {"langue": "fr", "registre_kpi": "initialise", "registre_skills": "initialise",
                  "registre_tools": "initialise"}
DEFAULT_TOOL = "tool:execute_sql_read@latest"


def _need(approved_by: str, what: str) -> None:
    if not approved_by:
        raise FactoryError(f"Validation humaine requise avant {what} (approved_by)")


class Lifecycle:
    def __init__(self, engine):
        self.engine = engine

    def impact(self, workspace_id: str, action: str) -> dict:
        m = self.engine.get(workspace_id)
        return {"action": action, "workspace_id": workspace_id, "statut": m.status, "revision": m.revision,
                "capacites": len(m.capabilities), "assets": len(m.assets), "organisation": bool(m.org_ref),
                "perte_de_donnees": False}

    def archive(self, workspace_id: str, approved_by: str) -> M.WorkspaceManifest:
        _need(approved_by, "l'archivage")
        m = self.engine.get(workspace_id)
        if m.status == "archive":
            return m
        return self.engine.store.save(m.evolve(status="archive"), "archive",
                                      f"snapshot r{m.revision} par {approved_by}")

    def restore(self, workspace_id: str, approved_by: str) -> M.WorkspaceManifest:
        _need(approved_by, "la restauration")
        m = self.engine.get(workspace_id)
        if m.status != "archive":
            return m
        hist = self.engine.store.history.get(workspace_id) or []
        base = next((h for h in reversed(hist) if h.status == "actif"), None)
        if base is None:
            raise FactoryError("Aucun snapshot actif à restaurer")
        new = replace(base, revision=m.revision + 1)
        if new.fingerprint() != base.fingerprint():
            raise FactoryError("Restauration non identique au snapshot")
        return self.engine.store.save(new, "restore", f"depuis r{base.revision} par {approved_by}")

    def upgrade_template(self, workspace_id: str, version: str, approved_by: str) -> tuple[M.WorkspaceManifest, dict]:
        _need(approved_by, "la mise à niveau")
        m = self.engine.get(workspace_id)
        tid = m.template.split("@")[0]
        tpl = T.get(tid, version)
        if m.template == f"{tid}@{tpl.version}":
            return m, {}
        comps = list(m.components) + [c for c in tpl.ids() if c not in m.components]
        new = m.evolve(template=f"{tid}@{tpl.version}", components=tuple(comps))
        d = M.diff(m, new)
        if d.get("components", {}).get("retires"):
            raise FactoryError("Mise à niveau refusée : elle retirerait des composants")
        return self.engine.store.save(new, "upgrade", f"{m.template} -> {new.template} par {approved_by}"), d

    def diagnose(self, workspace_id: str) -> dict:
        rep = V.report(self.engine, workspace_id)
        rep["plan"] = self.plan_repair(workspace_id, rep)
        return rep

    def plan_repair(self, workspace_id: str, rep: dict | None = None) -> list[dict]:
        rep = rep or V.report(self.engine, workspace_id)
        return [{"controle": a["code"], "action": _ACTIONS.get(a["code"], "intervention manuelle"),
                 "automatique": a["repairable"]} for a in rep["anomalies"]]

    def repair(self, workspace_id: str, approved_by: str) -> tuple[M.WorkspaceManifest, dict]:
        _need(approved_by, "la réparation")
        m = self.engine.get(workspace_id)
        rep = V.report(self.engine, workspace_id)
        codes = {a["code"] for a in rep["anomalies"] if a["repairable"]}
        if not codes:
            return m, rep
        tpl = T.get(*m.template.split("@"))
        kw = {}
        if codes & {"VC01", "VC02", "VC05", "VC09", "VC10"}:
            kw["components"] = tuple(list(m.components) + [c for c in tpl.ids() if c not in m.components])
        if codes & {"VC04", "VC09"}:
            kw["config"] = {**DEFAULT_CONFIG, **m.cfg()}
        if "VC06" in codes:
            self.engine.assets.resolve(DEFAULT_TOOL)
            kw["assets"] = [*m.assets, DEFAULT_TOOL]
        if "VC07" in codes:
            kw["capabilities"] = {c: v for c, v in m.caps().items() if self.engine.caps.get(c, v) is not None}
        new = self.engine.store.save(m.evolve(**kw), "repair", f"{sorted(codes)} par {approved_by}")
        return new, V.report(self.engine, workspace_id)


_ACTIONS = {"VC01": "rétablir les composants du template", "VC02": "rétablir les composants obligatoires",
            "VC04": "appliquer la configuration standard", "VC05": "régénérer la navigation",
            "VC06": f"associer {DEFAULT_TOOL}", "VC07": "retirer les capacités absentes du registre",
            "VC09": "initialiser le Business Cockpit", "VC10": "initialiser l'Agent Mesh"}
