"""V1.1 L09 — Les 9 workflows de la Workspace Factory : proposition, validation humaine, exécution, contrôle.

Cycle d'un workflow modifiant : propose() prépare un aperçu sans rien écrire (diff, impact, refus éventuels)
-> un humain approuve (approve) -> les rôles s'exécutent -> WF-AG05 valide -> en cas d'échec, rollback.
validate et diagnose sont en lecture seule : run() les exécute directement.
Une proposition est liée à la révision du Workspace vue lors de l'aperçu : si le Workspace a changé entre-temps,
l'approbation est refusée (proposition périmée).
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from backend.factory import manifest as M
from backend.factory import templates as T
from backend.factory import validation as V
from backend.factory.engine import ActivationRefused, FactoryError
from backend.factory.team import ORG_KEYS, ROLES, WORKFLOW_ROLES

READ_ONLY = ("validate", "diagnose")
MODIFYING = ("create", "configure", "extend", "upgrade", "repair", "archive", "restore")
WORKFLOWS = ("create", "configure", "extend", "validate", "upgrade", "diagnose", "repair", "archive", "restore")
OWNER_ROLES = {"workspace_owner", "domain_admin", "platform_admin"}
LABELS = {w: f"WF-{w.upper()}" for w in WORKFLOWS}


@dataclass
class Proposal:
    proposal_id: str
    workflow: str
    workspace_id: str | None
    params: dict
    preview: dict
    roles: tuple[str, ...]
    proposed_by: str
    revision: int | None                  # révision vue à l'aperçu (None pour une création)
    status: str = "proposee"              # proposee | executee | echec | refusee | perimee
    result: dict = field(default_factory=dict)

    def blocking(self) -> list[str]:
        return list(self.preview.get("refus") or []) + list(self.preview.get("erreurs") or [])


@dataclass
class Run:
    run_id: str
    workflow: str
    workspace_id: str | None
    steps: list = field(default_factory=list)     # [(rôle, libellé, statut)]
    status: str = "en_cours"                      # reussi | echec
    detail: str = ""
    report: dict = field(default_factory=dict)
    started_at: float = field(default_factory=time.time)   # S76
    duration_ms: int = 0                                    # S76
    recovered: bool = False                                 # S76 : rollback exécuté


class WorkflowEngine:
    def __init__(self, team):
        self.team = team
        self.proposals: dict[str, Proposal] = {}
        self.runs: list[Run] = []

    # -- droits --------------------------------------------------------------------------------------------------
    def roles_for(self, workspace_id: str | None, user: str, roles: set[str]) -> set[str]:
        r = set(roles)
        if workspace_id and workspace_id in self.team.engine.store.manifests:
            if user and self.team.engine.get(workspace_id).owner == user:
                r.add("workspace_owner")
        return r

    def _authorize(self, workflow: str, workspace_id: str | None, user: str, roles: set[str]) -> set[str]:
        if not user:
            raise FactoryError("Utilisateur non identifié")
        r = self.roles_for(workspace_id, user, roles)
        if workflow != "create" and workflow in MODIFYING and not (r & OWNER_ROLES):
            raise FactoryError(f"{LABELS[workflow]} réservé au propriétaire du Workspace ou à un administrateur")
        return r

    # -- lecture seule -------------------------------------------------------------------------------------------
    def run(self, workflow: str, workspace_id: str, user: str) -> Run:
        if workflow not in READ_ONLY:
            raise FactoryError(f"{workflow} modifie le Workspace : passer par propose() puis approve()")
        self.team.engine.get(workspace_id)
        run = self._new_run(workflow, workspace_id)
        if workflow == "validate":
            rep = V.report(self.team.engine, workspace_id)
        else:
            rep = self.team.lifecycle.diagnose(workspace_id)
        self._done(run, "reussi", rep)
        return run

    # -- proposition ---------------------------------------------------------------------------------------------
    def propose(self, workflow: str, user: str, roles: set[str] | None = None, workspace_id: str | None = None,
                **params) -> Proposal:
        if workflow not in WORKFLOWS:
            raise FactoryError(f"Workflow inconnu : {workflow}")
        if workflow in READ_ONLY:
            raise FactoryError(f"{workflow} est en lecture seule : utiliser run()")
        roles = self._authorize(workflow, workspace_id, user, roles or set())
        m = self.team.engine.get(workspace_id) if workflow != "create" else None
        preview = getattr(self, f"_preview_{workflow}")(m, roles, **params)
        p = Proposal(uuid.uuid4().hex[:12], workflow, workspace_id or preview.get("workspace_id"), dict(params),
                     preview, WORKFLOW_ROLES[workflow], user, m.revision if m else None)
        self.proposals[p.proposal_id] = p
        return p

    def _preview_create(self, m, roles, name="", domain="", objectives=(), sources=(), **_):
        d = self.team.architect.design({"name": name, "domain": domain, "objectives": list(objectives),
                                        "sources": list(sources)})
        wid = M.workspace_id_for(d.name) if d.name else ""
        errs = M.validate(M.WorkspaceManifest(wid, d.name, d.domain, tuple(d.objectives)), None)
        exists = wid in self.team.engine.store.manifests
        return {"workspace_id": wid, "nom": d.name, "domaine": d.domain, "objectifs": d.objectives,
                "sources": d.sources, "composants": len(T.get().components), "configuration": d.config,
                "existe": exists, "retire_organisation": d.removed, "source_conception": d.source,
                "erreurs": errs, "refus": ["un Workspace de ce nom existe déjà"] if exists else [], "_design": d}

    def _preview_configure(self, m, roles, config=None, **_):
        cfg = {str(k): str(v) for k, v in (config or {}).items()}
        bad = [k for k, v in cfg.items() if k.lower() in ORG_KEYS or k.lower() in V.DATA_KEYS
               or len(v) > V.MAX_CONFIG_VALUE]
        new = m.evolve(config={**m.cfg(), **cfg})
        d = M.diff(m, new)
        refus = [f"paramètre refusé : {k}" for k in bad]
        if not cfg:
            refus.append("aucun paramètre fourni")
        elif not d:
            refus.append("aucune modification : valeurs déjà en place")
        return {"diff": d, "refus": refus}

    def _preview_extend(self, m, roles, capability="", version=None, **_):
        why = self.team.engine.check(m.workspace_id, capability, roles, version)
        cap = self.team.engine.caps.get(capability, version)
        return {"capacite": capability, "version": cap.version if cap else None, "refus": why,
                "menus": [e.label for e in (cap.menus if cap else ())], "assets": list(cap.assets) if cap else []}

    def _preview_upgrade(self, m, roles, version="", **_):
        tid = m.template.split("@")[0]
        try:
            tpl = T.get(tid, version)
        except KeyError as e:
            return {"refus": [str(e)], "diff": {}}
        comps = list(m.components) + [c for c in tpl.ids() if c not in m.components]
        new = m.evolve(template=f"{tid}@{tpl.version}", components=tuple(comps))
        same = new.template == m.template
        return {"de": m.template, "vers": new.template, "diff": M.diff(m, new),
                "refus": ["déjà à cette version"] if same else []}

    def _preview_repair(self, m, roles, **_):
        rep = self.team.lifecycle.diagnose(m.workspace_id)
        return {"anomalies": rep["anomalies"], "plan": rep["plan"],
                "refus": [] if rep["plan"] else ["rien à réparer"]}

    def _preview_archive(self, m, roles, **_):
        return {"impact": self.team.lifecycle.impact(m.workspace_id, "archive"),
                "refus": ["déjà archivé"] if m.status == "archive" else []}

    def _preview_restore(self, m, roles, **_):
        return {"impact": self.team.lifecycle.impact(m.workspace_id, "restore"),
                "refus": [] if m.status == "archive" else ["Workspace non archivé"]}

    # -- décision humaine ----------------------------------------------------------------------------------------
    def reject(self, proposal_id: str, by: str, reason: str = "") -> Proposal:
        p = self._get(proposal_id)
        p.status, p.result = "refusee", {"par": by, "motif": reason}
        return p

    def approve(self, proposal_id: str, approved_by: str, roles: set[str] | None = None) -> Run:
        p = self._get(proposal_id)
        if not approved_by:
            raise FactoryError("Validation humaine requise (approved_by)")
        roles = self._authorize(p.workflow, p.revision is not None and p.workspace_id or None, approved_by,
                                roles or set())
        if p.blocking():
            raise FactoryError("Proposition non exécutable : " + "; ".join(p.blocking()))
        if p.revision is not None and self.team.engine.get(p.workspace_id).revision != p.revision:
            p.status = "perimee"
            raise FactoryError("Proposition périmée : le Workspace a changé depuis l'aperçu ; refaire la proposition")
        run = self._new_run(p.workflow, p.workspace_id)
        try:
            m = getattr(self, f"_exec_{p.workflow}")(p, approved_by, roles)
            rep = V.report(self.team.engine, m.workspace_id)
            if p.workflow != "archive" and not rep["conforme"]:
                raise FactoryError("contrôle de conformité en échec : " +
                                   ", ".join(a["code"] for a in rep["anomalies"]))
        except (FactoryError, ActivationRefused, KeyError, ValueError) as e:
            run.recovered = True                # S76 : un rollback va avoir lieu
            self._recover(p, str(e))
            self._done(run, "echec", {}, str(e))
            p.status, p.result = "echec", {"erreur": str(e), "run_id": run.run_id}
            return run
        self._done(run, "reussi", rep)
        p.status, p.result = "executee", {"run_id": run.run_id, "revision": m.revision, "par": approved_by}
        p.workspace_id = m.workspace_id
        return run

    def _exec_create(self, p, by, roles):
        m, created = self.team.builder.build(p.preview["_design"], owner=p.proposed_by)
        if not created:
            raise FactoryError("Un Workspace équivalent existe déjà")
        return m

    def _exec_configure(self, p, by, roles):
        m = self.team.engine.get(p.workspace_id)
        cfg = {str(k): str(v) for k, v in (p.params.get("config") or {}).items()}
        return self.team.engine.store.save(m.evolve(config={**m.cfg(), **cfg}), "configure", f"par {by}")

    def _exec_extend(self, p, by, roles):
        return self.team.engine.activate(p.workspace_id, p.params["capability"], roles, by,
                                         p.params.get("version"))

    def _exec_upgrade(self, p, by, roles):
        return self.team.lifecycle.upgrade_template(p.workspace_id, p.params["version"], by)[0]

    def _exec_repair(self, p, by, roles):
        return self.team.lifecycle.repair(p.workspace_id, by)[0]

    def _exec_archive(self, p, by, roles):
        return self.team.lifecycle.archive(p.workspace_id, by)

    def _exec_restore(self, p, by, roles):
        return self.team.lifecycle.restore(p.workspace_id, by)

    def _recover(self, p: Proposal, reason: str) -> None:
        """Rollback : création -> Workspace archivé (jamais supprimé) ; sinon retour à la révision de l'aperçu."""
        eng, wid = self.team.engine, p.workspace_id
        if not wid or wid not in eng.store.manifests:
            return
        if p.revision is None:
            m = eng.get(wid)
            if m.status != "archive":
                eng.store.save(m.evolve(status="archive"), "create_failed", reason[:500])
            return
        while eng.get(wid).revision != p.revision and eng.store.history.get(wid):
            eng.rollback(wid, f"échec {LABELS[p.workflow]} : {reason[:300]}")

    # -- utilitaires ---------------------------------------------------------------------------------------------
    def _get(self, proposal_id: str) -> Proposal:
        p = self.proposals.get(proposal_id)
        if p is None:
            raise FactoryError(f"Proposition inconnue : {proposal_id}")
        if p.status != "proposee":
            raise FactoryError(f"Proposition déjà traitée ({p.status})")
        return p

    def _new_run(self, workflow: str, workspace_id: str | None) -> Run:
        run = Run(uuid.uuid4().hex[:12], workflow, workspace_id,
                  [(r, ROLES[r][0], "a_faire") for r in WORKFLOW_ROLES[workflow]])
        self.runs.append(run)
        return run

    @staticmethod
    def _done(run: Run, status: str, report: dict, detail: str = "") -> None:
        run.status, run.report, run.detail = status, report, detail
        run.duration_ms = max(0, int((time.time() - run.started_at) * 1000))
        st = "fait" if status == "reussi" else "interrompu"
        run.steps = [(r, lab, st) for r, lab, _ in run.steps]
        try:                                    # S76 : métriques non critiques
            from backend.runtime.metering import LEDGER, WorkflowUsage
            LEDGER.workflow_add(WorkflowUsage(run.workflow, run.workspace_id or "",
                                              duration_ms=run.duration_ms, recovered=run.recovered))
        except Exception:  # noqa: BLE001
            pass
