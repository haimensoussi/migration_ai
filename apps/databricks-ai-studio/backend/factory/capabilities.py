"""V1.1 Workspace Capability Framework — registre global, manifeste et contrôle des dépendances.

Une capacité est un ensemble identifiable, versionné et activable (menus, assets, contrats d'événements) développé
dans le Core puis proposé aux Workspaces. Les capacités des versions futures sont RÉSERVÉES : identifiant et
description seulement, jamais activables en V1.1 (aucune fonctionnalité V3-V5 n'est implémentée).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_ID = re.compile(r"^[A-Z][A-Z0-9_]{2,40}$")
_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
DISPONIBLE, RESERVEE, RETIREE = "disponible", "reservee", "retiree"


def semver(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


@dataclass(frozen=True)
class MenuEntry:
    label: str
    space: str                     # commun | maker_studio | business_portal
    page: str | None = None


@dataclass(frozen=True)
class CapabilityManifest:
    cap_id: str
    name: str
    version: str
    description: str = ""
    requires: tuple[str, ...] = ()            # "CAP_ID" ou "CAP_ID>=x.y.z" ; "WS07" = composant de template requis
    permissions: tuple[str, ...] = ()         # rôles autorisés à activer (vide = workspace_owner)
    menus: tuple[MenuEntry, ...] = ()
    assets: tuple[str, ...] = ()              # références au registre d'assets (L19)
    events_out: tuple[str, ...] = ()          # contrats d'événements émis (préparation, non routés en V1.1)
    events_in: tuple[str, ...] = ()
    target_version: str = "V1.1"
    status: str = DISPONIBLE
    domains: tuple[str, ...] = ()             # vide = tous domaines ; sinon domaines pour lesquels elle est pertinente


RESERVED: tuple[CapabilityManifest, ...] = (
    CapabilityManifest("ENT_TWIN", "Enterprise Twin Factory", "0.0.0", "Réservée V3 — non développée",
                       target_version="V3", status=RESERVEE),
    CapabilityManifest("GROWTH_STRATEGY", "Growth & Strategy Factory", "0.0.0", "Réservée V3 — non développée",
                       target_version="V3", status=RESERVEE),
    CapabilityManifest("PHYSICAL_CORE", "Physical Intelligence Core", "0.0.0", "Réservée V4 — non développée",
                       target_version="V4", status=RESERVEE),
    CapabilityManifest("TWIN_SYNC", "Synchronisation EDT/PDT", "0.0.0", "Réservée V5 — non développée",
                       requires=("ENT_TWIN", "PHYSICAL_CORE"), target_version="V5", status=RESERVEE),
)


def validate(m: CapabilityManifest) -> list[str]:
    errs = []
    if not _ID.match(m.cap_id or ""):
        errs.append("cap_id : majuscules, chiffres et _ (3 à 41 caractères).")
    if not _SEMVER.match(m.version or ""):
        errs.append("version : format x.y.z attendu.")
    if not m.name:
        errs.append("name obligatoire.")
    if m.cap_id in [r for r in _parse_reqs(m.requires)]:
        errs.append("Une capacité ne peut pas dépendre d'elle-même.")
    labels = [e.label for e in m.menus]
    if len(set(labels)) != len(labels):
        errs.append("menus : libellés en double.")
    return errs


def _parse_reqs(reqs) -> list[str]:
    return [r.split(">=")[0].strip() for r in reqs]


@dataclass
class CapabilityRegistry:
    """Registre global unique (Core). Conserve toutes les versions publiées."""
    versions: dict = field(default_factory=dict)      # cap_id -> {version: manifest}

    def __post_init__(self):
        for r in RESERVED:
            self.versions.setdefault(r.cap_id, {})[r.version] = r

    def publish(self, m: CapabilityManifest) -> CapabilityManifest:
        errs = validate(m)
        if errs:
            raise ValueError("; ".join(errs))
        cur = self.versions.get(m.cap_id, {})
        if any(x.status == RESERVEE for x in cur.values()) and m.status != RESERVEE:
            raise PermissionError(f"{m.cap_id} est réservée à {next(iter(cur.values())).target_version}")
        if m.version in cur:
            if cur[m.version] == m:
                return m                                   # idempotent
            raise ValueError(f"{m.cap_id} {m.version} déjà publiée avec un contenu différent")
        self.versions.setdefault(m.cap_id, {})[m.version] = m
        return m

    def get(self, cap_id: str, version: str | None = None) -> CapabilityManifest | None:
        vs = self.versions.get(cap_id) or {}
        if version:
            return vs.get(version)
        return vs[max(vs, key=semver)] if vs else None

    def list(self, include_reserved: bool = True) -> list[CapabilityManifest]:
        out = [self.get(c) for c in sorted(self.versions)]
        return [m for m in out if m and (include_reserved or m.status != RESERVEE)]

    def check(self, m: CapabilityManifest, active: dict, components: list[str], roles: set[str],
              domain: str = "") -> list[str]:
        """Dependency Manager : raisons de refus (liste vide = activable). active = {cap_id: version}."""
        why = []
        if m.status == RESERVEE:
            why.append(f"{m.cap_id} réservée à {m.target_version} : non activable en V1.1")
        if m.status == RETIREE:
            why.append(f"{m.cap_id} {m.version} retirée")
        need = set(m.permissions) or {"workspace_owner"}
        if not (need & set(roles)) and "platform_admin" not in roles:
            why.append(f"permission manquante : un des rôles {sorted(need)} est requis")
        if m.domains and domain and domain not in m.domains:
            why.append(f"capacité non prévue pour le domaine {domain}")
        for r in m.requires:
            rid, _, minv = r.partition(">=")
            rid = rid.strip()
            if re.match(r"^WS\d{2}$", rid):
                if rid not in components:
                    why.append(f"composant {rid} absent du Workspace")
            elif rid not in active:
                why.append(f"dépendance {rid} non active")
            elif minv and semver(active[rid]) < semver(minv.strip()):
                why.append(f"dépendance {rid} {active[rid]} < {minv.strip()}")
        return why

    def dependents(self, cap_id: str, active: dict) -> list[str]:
        """Capacités actives qui dépendent de cap_id (désactivation refusée tant qu'elles sont actives)."""
        return sorted(c for c, v in active.items() if c != cap_id
                      and cap_id in _parse_reqs((self.get(c, v) or CapabilityManifest(c, c, "0.0.0")).requires))
