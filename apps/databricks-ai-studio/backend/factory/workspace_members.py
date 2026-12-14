"""Phase 3 — E : membres et rôles d'un Workspace (propriétaire, contributeur, lecteur).

Décisions (utilisateur, 12/12) : un Workspace n'est visible que par ses membres et par les administrateurs ; le
propriétaire ajoute un membre directement (tracé dans le journal du Workspace) ; un contributeur propose objectifs et
missions et peut lancer Discovery et l'architecture, sans valider, construire, publier ni activer.

Stockage : entrées `member:<email>` -> rôle dans `WorkspaceManifest.config` (format existant, aucune nouvelle table).
Les données restent toujours lues avec les droits de chaque utilisateur : un rôle n'ouvre aucun accès aux données.
"""
from __future__ import annotations

import re

PREFIX = "member:"
OWNER, CONTRIB, READER, ADMIN = "proprietaire", "contributeur", "lecteur", "administrateur"
ROLES = (CONTRIB, READER)                       # rôles attribuables (le propriétaire est celui du manifeste)
LABELS = {OWNER: "Propriétaire", CONTRIB: "Contributeur", READER: "Lecteur", ADMIN: "Administrateur"}
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Droits par action (le propriétaire et l'administrateur ont tous les droits du Workspace ; les validations
# propres à la plateforme — publication des équipes par un administrateur des équipes — restent inchangées).
RIGHTS = {
    "voir": {OWNER, ADMIN, CONTRIB, READER},
    "proposer": {OWNER, ADMIN, CONTRIB},          # objectifs et missions proposés (statut « à valider »)
    "discovery": {OWNER, ADMIN, CONTRIB},
    "architecture": {OWNER, ADMIN, CONTRIB},      # proposer / modifier le découpage, concevoir l'AI Workforce
    "valider": {OWNER, ADMIN},
    "construire": {OWNER, ADMIN},
    "activer": {OWNER, ADMIN},
    "kpi_principal": {OWNER, ADMIN},
    "initialiser": {OWNER, ADMIN},
    "gerer_membres": {OWNER, ADMIN},
}
WHY = {"proposer": "contributeur ou propriétaire", "discovery": "contributeur ou propriétaire",
       "architecture": "contributeur ou propriétaire"}


class MemberError(ValueError):
    pass


def _norm(email: str) -> str:
    return (email or "").strip().lower()


def members(m) -> list[dict]:
    """Propriétaire puis membres déclarés (triés par e-mail)."""
    out = [{"email": m.owner, "role": OWNER}] if m.owner else []
    out += sorted(({"email": k[len(PREFIX):], "role": v} for k, v in m.config if k.startswith(PREFIX)),
                  key=lambda x: x["email"])
    return out


def role_of(m, email: str, is_admin: bool = False) -> str | None:
    """Rôle de l'utilisateur ; None = non membre (Workspace invisible).

    Compatibilité : un Workspace sans propriétaire (démonstration historique) reste visible en lecture."""
    e = _norm(email)
    if e and _norm(m.owner) == e:
        return OWNER
    if is_admin:
        return ADMIN
    r = dict(m.config).get(PREFIX + e) if e else None
    if r in ROLES:
        return r
    return READER if not m.owner else None


def can(role: str | None, action: str) -> bool:
    return bool(role) and role in RIGHTS.get(action, set())


def refusal(role: str | None, action: str) -> str:
    need = WHY.get(action, "propriétaire du Workspace ou administrateur")
    return f"Action réservée : {need} (votre rôle : {LABELS.get(role or '', 'non membre')})."


def visible(manifests, email: str, is_admin: bool = False) -> list:
    return [m for m in manifests if role_of(m, email, is_admin) is not None]


def with_member(m, email: str, role: str) -> dict:
    """Nouvelle configuration avec le membre ajouté ou son rôle modifié."""
    e = _norm(email)
    if not _EMAIL.match(e):
        raise MemberError(f"Adresse e-mail invalide : {email}")
    if role not in ROLES:
        raise MemberError(f"Rôle inconnu : {role} (attendu : {', '.join(ROLES)}).")
    if e == _norm(m.owner):
        raise MemberError("Le propriétaire a déjà tous les droits du Workspace.")
    cfg = dict(m.config)
    cfg[PREFIX + e] = role
    return cfg


def without_member(m, email: str) -> dict:
    e = _norm(email)
    cfg = dict(m.config)
    if PREFIX + e not in cfg:
        raise MemberError(f"{email} n'est pas membre de ce Workspace.")
    cfg.pop(PREFIX + e)
    return cfg


def rights(role: str | None) -> dict:
    """Droits affichables (boutons actifs ou désactivés avec motif)."""
    return {a: can(role, a) for a in RIGHTS}
