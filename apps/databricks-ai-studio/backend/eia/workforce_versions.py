"""MIG01 — Versions de la WorkforceSpec dans la colonne workforce d'eia_architectures (aucune nouvelle table).

Structure : {"spec": version ACTIVE, "skills": [...], "preparation": version en préparation ou None,
"historique": [versions archivées, la plus récente d'abord]}. "spec" reste la version active : les lecteurs
existants (routes, outils HAKIM, évaluation) sont inchangés. Une architecture déployée s'enrichit par une version
en préparation, activée seulement si elle est conforme ; le retour arrière restaure la version archivée précédente.
La migration 1.x -> 2.0 archive la 1.x avant conversion : elle est réversible par rollback.
"""
from __future__ import annotations

import datetime as dt
from typing import Iterable

from backend.eia import workforce_spec as ws

MAX_HISTORY = 10


class VersionError(ValueError):
    pass


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def normalize(wf: dict | None) -> dict:
    w = dict(wf or {})
    w.setdefault("spec", None)
    w["skills"] = list(w.get("skills") or [])
    w.setdefault("preparation", None)
    w["historique"] = list(w.get("historique") or [])
    return w


def _archive(w: dict, spec: dict | None, by: str, reason: str) -> None:
    if spec:
        w["historique"] = ([{"version": spec.get("version"), "spec_version": spec.get("spec_version"),
                             "fingerprint": spec.get("fingerprint"), "archive_le": _now(), "par": by,
                             "motif": reason, "spec": spec}] + w["historique"])[:MAX_HISTORY]


def stage(wf: dict | None, spec: dict, by: str = "") -> dict:
    """Première spec : active directement. Sinon : version en préparation (l'active continue de servir)."""
    w = normalize(wf)
    if not w["spec"]:
        w["spec"] = {**spec, "statut": "active", "active_le": _now(), "active_par": by}
    else:
        w["preparation"] = {**spec, "statut": "preparation"}
    return w


def activate(wf: dict | None, by: str, known_tools: Iterable[str] | None = None) -> dict:
    w = normalize(wf)
    new = w["preparation"]
    if not new:
        raise VersionError("Aucune version en préparation.")
    errs = ws.validate(new, known_tools)
    if errs:
        raise VersionError("Version non conforme : " + " ; ".join(errs[:5]))
    _archive(w, w["spec"], by, "remplacee")
    w["spec"] = {**new, "statut": "active", "active_le": _now(), "active_par": by}
    w["preparation"] = None
    return w


def rollback(wf: dict | None, by: str) -> dict:
    w = normalize(wf)
    if not w["historique"]:
        raise VersionError("Aucune version antérieure à restaurer.")
    prev, cur = w["historique"][0], w["spec"]
    w["historique"] = w["historique"][1:]
    _archive(w, cur, by, "retour_arriere")
    w["spec"] = {**prev["spec"], "statut": "active", "restauree_le": _now(), "restauree_par": by}
    return w


def migrate(wf: dict | None, by: str) -> tuple[dict, bool]:
    """1.x -> 2.0 : la 1.x est archivée telle quelle, la 2.0 devient active. (w, migrée ?)"""
    w = normalize(wf)
    cur = w["spec"]
    if not cur or str(cur.get("spec_version")) == ws.SPEC_VERSION:
        return w, False
    _archive(w, cur, by, "migration_" + ws.SPEC_VERSION)
    w["spec"] = {**ws.upgrade(cur), "statut": "active"}
    if w["preparation"] and str(w["preparation"].get("spec_version")) != ws.SPEC_VERSION:
        w["preparation"] = ws.upgrade(w["preparation"])
    return w, True


def summary(wf: dict | None) -> dict:
    w = normalize(wf)
    v = lambda s: {"version": s.get("version"), "spec_version": s.get("spec_version")} if s else None  # noqa: E731
    return {"active": v(w["spec"]), "preparation": v(w["preparation"]),
            "historique": [{k: h.get(k) for k in ("version", "spec_version", "archive_le", "par", "motif")}
                           for h in w["historique"]]}
