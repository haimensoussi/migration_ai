"""V1.1 L19 — Mutualisation (Develop Once — Use Everywhere) : registre central d'assets versionnés.

Les Workspaces référencent les assets (Skill, Tool, modèle, moteur, composant) par identifiant et contrainte de
version ; ils n'en copient jamais le contenu. Une nouvelle version publiée est visible immédiatement par tous les
Workspaces qui suivent « latest », sans redéploiement ni duplication.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend.factory.capabilities import semver

KINDS = ["skill", "tool", "model", "engine", "component", "blueprint"]   # extensible (Asset Generator, L10)


def register_kind(kind: str) -> None:
    """Déclare un nouveau type d'asset (ex. apporté par une capacité) ; idempotent."""
    if not re.match(r"^[a-z]{3,20}$", kind or ""):
        raise ValueError(f"Type d'asset invalide : {kind!r}")
    if kind not in KINDS:
        KINDS.append(kind)


_REF = re.compile(r"^(?P<kind>[a-z]+):(?P<id>[a-z0-9_.-]+)(?:@(?P<v>latest|\d+\.\d+\.\d+))?$")


@dataclass(frozen=True)
class Asset:
    kind: str
    asset_id: str
    version: str
    name: str
    owner: str = "DISCOVERY Core"
    payload_ref: str = ""            # pointeur vers l'implémentation unique (module Python, outil, endpoint)

    @property
    def ref(self) -> str:
        return f"{self.kind}:{self.asset_id}@{self.version}"


def parse_ref(ref: str) -> tuple[str, str, str]:
    m = _REF.match(ref or "")
    if not m:
        raise ValueError(f"Référence d'asset invalide : {ref!r} (attendu kind:id[@version|latest])")
    if m["kind"] not in KINDS:
        raise ValueError(f"Type d'asset inconnu : {m['kind']}")
    return m["kind"], m["id"], m["v"] or "latest"


@dataclass
class AssetRegistry:
    items: dict = field(default_factory=dict)            # (kind, id) -> {version: Asset}
    usage: list = field(default_factory=list)           # (workspace_id, ref résolue) : traçabilité de réutilisation

    def publish(self, a: Asset) -> Asset:
        if a.kind not in KINDS:
            raise ValueError(f"Type d'asset inconnu : {a.kind}")
        semver(a.version)
        vs = self.items.setdefault((a.kind, a.asset_id), {})
        if a.version in vs and vs[a.version] != a:
            raise ValueError(f"{a.ref} déjà publié avec un contenu différent (publier une nouvelle version)")
        vs[a.version] = a
        return a

    def resolve(self, ref: str, workspace_id: str | None = None) -> Asset:
        kind, aid, v = parse_ref(ref)
        vs = self.items.get((kind, aid))
        if not vs:
            raise KeyError(f"Asset non publié : {kind}:{aid}")
        a = vs[max(vs, key=semver)] if v == "latest" else vs.get(v)
        if a is None:
            raise KeyError(f"Version non publiée : {ref}")
        if workspace_id:
            self.usage.append((workspace_id, a.ref))
        return a

    def users(self, kind: str, asset_id: str) -> set[str]:
        return {w for w, r in self.usage if r.startswith(f"{kind}:{asset_id}@")}

    def count(self) -> int:
        return sum(len(v) for v in self.items.values())
