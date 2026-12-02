"""V1.1 L05 — Manifeste de Workspace : description déclarative, versionnée et comparable d'un Workspace.

Le manifeste est la seule source de vérité de l'environnement d'un Workspace (composants, capacités actives,
références d'assets, configuration). Il ne contient aucune donnée métier (Zero Data Ingestion) : seulement des
noms de sources autorisées. L'organisation métier (Agent Mesh) n'y figure que par référence : elle est produite
par l'EIA Factory (I4), jamais par la Workspace Factory.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field, replace

_NAME = re.compile(r"^[\w À-ÿ'’&().,:/-]{3,80}$")
STATUSES = ("actif", "archive")


@dataclass(frozen=True)
class WorkspaceManifest:
    workspace_id: str
    name: str
    domain: str
    objectives: tuple[str, ...]
    sources: tuple[str, ...] = ()
    template: str = "generic@1.4.0"
    components: tuple[str, ...] = ()
    capabilities: tuple[tuple[str, str], ...] = ()     # (cap_id, version) actives, triées
    assets: tuple[str, ...] = ()                       # références kind:id@version|latest
    config: tuple[tuple[str, str], ...] = ()           # paramètres (clé, valeur), triés
    org_ref: str = ""                                  # référence de l'organisation publiée par l'EIA Factory
    status: str = "actif"
    revision: int = 1
    owner: str = ""
    synthetic: bool = False                            # données de démonstration

    def caps(self) -> dict:
        return dict(self.capabilities)

    def cfg(self) -> dict:
        return dict(self.config)

    def to_dict(self) -> dict:
        return asdict(self)

    def fingerprint(self) -> str:
        """Empreinte du contenu, hors révision : deux manifestes équivalents ont la même empreinte."""
        d = self.to_dict()
        d.pop("revision")
        return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]

    def evolve(self, **kw) -> "WorkspaceManifest":
        for k in ("capabilities", "config"):
            if k in kw:
                kw[k] = tuple(sorted(dict(kw[k]).items()))
        if "assets" in kw:
            kw["assets"] = tuple(sorted(set(kw["assets"])))
        return replace(self, revision=self.revision + 1, **kw)


def workspace_id_for(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "ws"
    return f"ws-{slug}-{hashlib.sha256(name.strip().lower().encode()).hexdigest()[:6]}"


def validate(m: WorkspaceManifest, template_components: list[str] | None = None) -> list[str]:
    errs = []
    if not _NAME.match(m.name or ""):
        errs.append("name : 3 à 80 caractères (lettres, chiffres, ponctuation simple).")
    if not m.domain:
        errs.append("domain obligatoire.")
    if not m.objectives or any(not o.strip() for o in m.objectives):
        errs.append("au moins un objectif métier non vide.")
    if m.status not in STATUSES:
        errs.append(f"status inconnu : {m.status}.")
    if template_components is not None:
        miss = [c for c in template_components if c not in m.components]
        if miss:
            errs.append(f"composants manquants : {miss}.")
    if len(set(m.components)) != len(m.components):
        errs.append("composants en double.")
    return errs


def diff(a: WorkspaceManifest, b: WorkspaceManifest) -> dict:
    """Différences structurées a -> b (WF-CONFIGURE / WF-UPGRADE affichent ce diff avant validation)."""
    out = {}
    for k in ("name", "domain", "template", "status", "org_ref"):
        if getattr(a, k) != getattr(b, k):
            out[k] = (getattr(a, k), getattr(b, k))
    for k in ("components", "assets", "objectives", "sources"):
        x, y = set(getattr(a, k)), set(getattr(b, k))
        if x != y:
            out[k] = {"ajoutes": sorted(y - x), "retires": sorted(x - y)}
    for k, getter in (("capabilities", WorkspaceManifest.caps), ("config", WorkspaceManifest.cfg)):
        x, y = getter(a), getter(b)
        if x != y:
            out[k] = {"ajoutes": sorted(set(y) - set(x)), "retires": sorted(set(x) - set(y)),
                      "modifies": sorted(c for c in set(x) & set(y) if x[c] != y[c])}
    return out
