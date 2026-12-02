"""V1.1 L06 — Workspace Factory Engine : génération déterministe et cycle de vie des capacités.

* generate() : même demande -> même Workspace (idempotent), 0 appel LLM ; le manifeste est validé avant stockage.
* Capability Manager : propose / activate / deactivate / upgrade, avec contrôle des dépendances et permissions,
  snapshot avant chaque changement et rollback automatique si la vérification post-activation échoue.
  Aucune activation ne recrée le Workspace : seuls ses capacités, menus et références d'assets évoluent ;
  objectifs, sources, organisation (org_ref), configuration et historique sont conservés.
* navigation() : menus générés depuis le template + capacités actives (Dynamic Navigation).
* context() : ce que HAKIM peut découvrir pour un Workspace (HAKIM Context Manager) — consommé en I3.
Le stockage est un dépôt en mémoire (FactoryStore) ; la persistance Delta est branchée en I2 via DataProvider.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Callable

from backend.factory import manifest as M
from backend.factory import templates as T
from backend.factory.assets import AssetRegistry
from backend.factory.capabilities import CapabilityManifest, CapabilityRegistry


class FactoryError(Exception):
    """Erreur technique ou refus (distinct d'une anomalie métier)."""


class ActivationRefused(FactoryError):
    def __init__(self, cap_id: str, reasons: list[str]):
        super().__init__(f"Activation de {cap_id} refusée : " + "; ".join(reasons))
        self.cap_id, self.reasons = cap_id, reasons


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class FactoryStore:
    manifests: dict = field(default_factory=dict)        # workspace_id -> manifeste courant
    history: dict = field(default_factory=dict)          # workspace_id -> [manifestes] (snapshots)
    journal: list = field(default_factory=list)          # (horodatage, workspace_id, action, détail)

    def save(self, m: M.WorkspaceManifest, action: str, detail: str = "") -> M.WorkspaceManifest:
        prev = self.manifests.get(m.workspace_id)
        if prev is not None:
            self.history.setdefault(m.workspace_id, []).append(prev)
        self.manifests[m.workspace_id] = m
        self.journal.append((_now(), m.workspace_id, action, detail))
        return m

    def restore(self, m: M.WorkspaceManifest, reason: str = "") -> M.WorkspaceManifest:
        """Repositionne l'état courant sur un snapshot existant (rollback) sans créer de révision."""
        self.manifests[m.workspace_id] = m
        self.journal.append((_now(), m.workspace_id, "rollback", reason))
        return m


@dataclass
class GenerationRequest:
    name: str
    domain: str
    objectives: list[str]
    sources: list[str] = field(default_factory=list)
    owner: str = ""
    template: str = "generic"
    assets: list[str] = field(default_factory=list)
    synthetic: bool = False


class FactoryEngine:
    def __init__(self, caps: CapabilityRegistry | None = None, assets: AssetRegistry | None = None,
                 store: FactoryStore | None = None):
        self.caps = caps or CapabilityRegistry()
        self.assets = assets or AssetRegistry()
        self.store = store or FactoryStore()
        self.llm_calls = 0                                # Python First : doit rester à 0 dans ce moteur

    # -- génération (WS01-WS20) ---------------------------------------------------------------------------------
    def generate(self, req: GenerationRequest) -> tuple[M.WorkspaceManifest, bool]:
        """Retourne (manifeste, cree). cree=False si un Workspace équivalent existe déjà (idempotence)."""
        tpl = T.get(req.template)
        for ref in req.assets:
            self.assets.resolve(ref)                       # refuse une référence non publiée avant toute écriture
        m = M.WorkspaceManifest(
            workspace_id=M.workspace_id_for(req.name), name=req.name.strip(), domain=req.domain.strip(),
            objectives=tuple(o.strip() for o in req.objectives if o.strip()),
            sources=tuple(s.strip() for s in req.sources if s.strip()),
            template=f"{tpl.template_id}@{tpl.version}", components=tuple(tpl.ids()),
            assets=tuple(sorted(set(req.assets))), owner=req.owner, synthetic=req.synthetic)
        errs = M.validate(m, tpl.ids())
        if errs:
            raise FactoryError("; ".join(errs))
        cur = self.store.manifests.get(m.workspace_id)
        if cur is not None:
            same = (cur.domain, cur.objectives, cur.sources) == (m.domain, m.objectives, m.sources)
            if not same:
                raise FactoryError(f"Le nom « {m.name} » est déjà utilisé par un Workspace différent")
            return cur, False
        for ref in m.assets:
            self.assets.resolve(ref, m.workspace_id)
        return self.store.save(m, "create", m.template), True

    def get(self, workspace_id: str) -> M.WorkspaceManifest:
        m = self.store.manifests.get(workspace_id)
        if m is None:
            raise FactoryError(f"Workspace inconnu : {workspace_id}")
        return m

    def set_org_ref(self, workspace_id: str, org_ref: str) -> M.WorkspaceManifest:
        """Point d'accroche de l'EIA Factory (I4) : seule la référence de l'organisation publiée est stockée."""
        m = self.get(workspace_id)
        return m if m.org_ref == org_ref else self.store.save(m.evolve(org_ref=org_ref), "org_ref", org_ref)

    # -- Capability Manager -------------------------------------------------------------------------------------
    def check(self, workspace_id: str, cap_id: str, roles: set[str], version: str | None = None) -> list[str]:
        m, cap = self.get(workspace_id), self.caps.get(cap_id, version)
        if cap is None:
            return [f"capacité {cap_id} non publiée dans le registre"]
        why = self.caps.check(cap, m.caps(), list(m.components), roles, m.domain)
        if m.status != "actif":
            why.append("Workspace archivé")
        for ref in cap.assets:
            try:
                self.assets.resolve(ref)
            except (KeyError, ValueError) as e:
                why.append(str(e))
        return why

    def propose(self, workspace_id: str, roles: set[str]) -> list[dict]:
        """Capacités compatibles et non actives : ce que HAKIM peut proposer (proposition, jamais activation)."""
        m = self.get(workspace_id)
        out = []
        for cap in self.caps.list(include_reserved=False):
            if cap.cap_id in m.caps():
                continue
            why = self.check(workspace_id, cap.cap_id, roles)
            out.append({"cap_id": cap.cap_id, "name": cap.name, "version": cap.version,
                        "activable": not why, "raisons": why})
        return out

    def activate(self, workspace_id: str, cap_id: str, roles: set[str], approved_by: str,
                 version: str | None = None, verify: Callable[[M.WorkspaceManifest], list[str]] | None = None
                 ) -> M.WorkspaceManifest:
        """Active après validation humaine (approved_by obligatoire). Rollback si verify() signale un problème."""
        if not approved_by:
            raise FactoryError("Validation humaine requise avant activation (approved_by)")
        why = self.check(workspace_id, cap_id, roles, version)
        if why:
            raise ActivationRefused(cap_id, why)
        m, cap = self.get(workspace_id), self.caps.get(cap_id, version)
        if m.caps().get(cap_id) == cap.version:
            return m                                                       # idempotent
        caps = {**m.caps(), cap_id: cap.version}
        new = m.evolve(capabilities=caps, assets=[*m.assets, *cap.assets])
        self.store.save(new, "activate", f"{cap_id}@{cap.version} par {approved_by}")
        problems = verify(new) if verify else self.verify(new)
        if problems:
            self.rollback(workspace_id, f"échec vérification {cap_id} : {'; '.join(problems)}")
            raise FactoryError(f"Activation de {cap_id} annulée (rollback) : {'; '.join(problems)}")
        for ref in cap.assets:
            self.assets.resolve(ref, workspace_id)
        return new

    def deactivate(self, workspace_id: str, cap_id: str, approved_by: str) -> M.WorkspaceManifest:
        if not approved_by:
            raise FactoryError("Validation humaine requise avant désactivation (approved_by)")
        m = self.get(workspace_id)
        if cap_id not in m.caps():
            return m                                                       # idempotent
        deps = self.caps.dependents(cap_id, m.caps())
        if deps:
            raise ActivationRefused(cap_id, [f"capacités dépendantes encore actives : {deps}"])
        cap = self.caps.get(cap_id, m.caps()[cap_id])
        others = {r for c, v in m.caps().items() if c != cap_id for r in (self.caps.get(c, v).assets or ())}
        keep = [a for a in m.assets if a not in set(cap.assets) - others]
        caps = {c: v for c, v in m.caps().items() if c != cap_id}
        return self.store.save(m.evolve(capabilities=caps, assets=keep), "deactivate", f"{cap_id} par {approved_by}")

    def upgrade(self, workspace_id: str, cap_id: str, version: str, roles: set[str], approved_by: str
                ) -> M.WorkspaceManifest:
        m = self.get(workspace_id)
        if cap_id not in m.caps():
            raise FactoryError(f"{cap_id} n'est pas active")
        return self.activate(workspace_id, cap_id, roles, approved_by, version)

    def rollback(self, workspace_id: str, reason: str = "") -> M.WorkspaceManifest:
        hist = self.store.history.get(workspace_id) or []
        if not hist:
            raise FactoryError("Aucun snapshot disponible")
        prev = hist.pop()
        return self.store.restore(prev, reason)

    def verify(self, m: M.WorkspaceManifest) -> list[str]:
        tpl = T.get(*m.template.split("@"))
        errs = M.validate(m, tpl.ids())
        for c, v in m.caps().items():
            if self.caps.get(c, v) is None:
                errs.append(f"capacité {c}@{v} absente du registre")
        return errs

    # -- Dynamic Navigation et contexte HAKIM -------------------------------------------------------------------
    def navigation(self, workspace_id: str) -> dict:
        m = self.get(workspace_id)
        tpl = T.get(*m.template.split("@"))
        nav = {T.COMMON: [], T.MAKER: [], T.BUSINESS: []}
        for c in tpl.components:
            if c.comp_id in m.components:
                nav[c.space].append({"id": c.comp_id, "label": c.name, "page": c.page, "source": "template"})
        for cid, v in sorted(m.caps().items()):
            cap = self.caps.get(cid, v)
            if cap is None:                                # capacité absente du registre : signalée par VC07
                continue
            for e in cap.menus:
                nav.setdefault(e.space, []).append({"id": f"{cid}:{e.label}", "label": e.label, "page": e.page,
                                                    "source": f"{cid}@{v}"})
        return nav

    def context(self, workspace_id: str, roles: set[str]) -> dict:
        m = self.get(workspace_id)
        return {"workspace_id": m.workspace_id, "name": m.name, "domain": m.domain, "status": m.status,
                "objectives": list(m.objectives), "capabilities": m.caps(), "revision": m.revision,
                "proposables": [p for p in self.propose(workspace_id, roles) if p["activable"]],
                "org_ref": m.org_ref, "synthetic": m.synthetic}
