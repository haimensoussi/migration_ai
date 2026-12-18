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


# --- A9 : AI Workforce Builder (évolution d'une organisation existante, sur la version en préparation) -------------
OPS = ("ajouter_agent", "modifier", "deplacer", "changer_manager", "retirer")
EDITABLE = ("nom", "handle", "description", "responsabilites", "autonomie")


def _copy(x):
    import copy
    return copy.deepcopy(x)


def _apply(spec: dict, op: dict) -> str:
    """Applique une opération sur la spec (modifiée en place). Renvoie la description du changement."""
    kind = op.get("op")
    emp = {e["id"]: e for e in spec["employes"]}
    teams = {t["id"]: t for t in spec["equipes"]}

    def team(tid):
        if tid not in teams:
            raise VersionError(f"Équipe inconnue : {tid}")
        return teams[tid]

    def employee(eid):
        if eid not in emp:
            raise VersionError(f"AI Employee inconnu : {eid}")
        return emp[eid]

    def place(e, t):
        for x in spec["equipes"]:
            if e["id"] in x["membres"]:
                x["membres"].remove(e["id"])
        if e["id"] != t["manager"] and e["id"] not in t["membres"]:
            t["membres"].append(e["id"])
        e["equipes"], e["manager"] = [t["id"]], ("" if e["id"] == t["manager"] else t["manager"])

    if kind == "ajouter_agent":
        a = op.get("agent") or {}
        aid = str(a.get("agent_id") or "").strip()
        if not aid:
            raise VersionError("agent_id obligatoire : choisissez un AI Employee du catalogue.")
        if any(e.get("agent_id") == aid for e in spec["employes"]):
            raise VersionError("Cet AI Employee fait déjà partie de l'organisation.")
        code = a.get("template") or ""
        if code not in ws.am.CATEGORIES:
            raise VersionError(f"Modèle d'AI Employee inconnu : {code or '(vide)'}")
        t = team(op.get("equipe"))
        key = f"agent-{aid}"[:64]
        e = ws._employee(key, {"categorie": code, "nom": a.get("nom") or aid, "handle": a.get("handle") or "",
                               "mission": a.get("description") or "", "domaines": [t.get("domaine")],
                               "equipes": [t["id"]], "deployable": False,
                               "raison": "agent existant du catalogue (publication propre)"})
        e.update({"agent_id": aid, "origine": "saisi", "justification": op.get("justification") or "ajout par l'AI Workforce Builder"})
        e["fiche_poste"] = {**ws.job_description(e), "origine": "saisi"}
        spec["employes"].append(e)
        place(e, t)
        return f"ajout de {e['identite']['nom']} dans {t['nom']}"
    if kind == "modifier":
        e = employee(op.get("employe"))
        ch = {k: v for k, v in (op.get("champs") or {}).items() if k in EDITABLE}
        if not ch:
            raise VersionError("Aucun champ modifiable : " + ", ".join(EDITABLE))
        if "autonomie" in ch and ch["autonomie"] not in ws.AUTONOMY:
            raise VersionError(f"Autonomie hors contrat : {ch['autonomie']} (N5 désactivé)")
        for k in ("nom", "handle", "description"):
            if k in ch:
                e["identite"][k] = str(ch[k])
        if "nom" in ch:
            e["role_metier"] = str(ch["nom"])
        if "responsabilites" in ch:
            e["responsabilites"] = [str(x) for x in ch["responsabilites"] or [] if str(x).strip()]
        if "autonomie" in ch:
            e["autonomie"] = ch["autonomie"]
        e["fiche_poste"] = {**ws.job_description(e), "origine": (e.get("fiche_poste") or {}).get("origine", "deduit")}
        return f"modification de {e['id']} ({', '.join(sorted(ch))})"
    if kind == "deplacer":
        e, t = employee(op.get("employe")), team(op.get("equipe"))
        if e.get("role") == "manager":
            raise VersionError("Un AI Manager ne se déplace pas : changez d'abord le manager de son équipe.")
        place(e, t)
        return f"déplacement de {e['id']} vers {t['nom']}"
    if kind == "changer_manager":
        t, e = team(op.get("equipe")), employee(op.get("manager"))
        old = emp.get(t["manager"])
        if e["id"] == t["manager"]:
            raise VersionError("Cet AI Employee est déjà le manager de l'équipe.")
        t["manager"] = e["id"]
        e["role"] = "manager"
        place(e, t)
        if old:
            old.pop("role", None)
            place(old, t)
        for x in spec["employes"]:
            if t["id"] in x.get("equipes", []) and x["id"] != e["id"]:
                x["manager"] = e["id"]
        for x in (e, old):
            if x:
                x["fiche_poste"] = {**ws.job_description(x), "origine": (x.get("fiche_poste") or {}).get("origine", "deduit")}
        return f"{e['id']} devient manager de {t['nom']}"
    if kind == "retirer":
        e = employee(op.get("employe"))
        if e.get("role") == "manager":
            raise VersionError("Un AI Manager ne se retire pas : changez d'abord le manager de son équipe.")
        busy = [m["id"] for m in spec["missions"] if m["employe"] == e["id"]]
        busy += [d["id"] for d in spec["livrables"] if d["producteur"] == e["id"]]
        if busy:
            raise VersionError(f"{e['id']} porte encore {len(busy)} mission(s) ou livrable(s) : réaffectez-les d'abord.")
        spec["employes"].remove(e)
        for x in spec["equipes"]:
            if e["id"] in x["membres"]:
                x["membres"].remove(e["id"])
        for d in spec["livrables"]:
            d["consommateurs"] = [c for c in d["consommateurs"] if c != e["id"]]
        for x in spec["employes"]:
            x["collaboration"] = [c for c in x.get("collaboration") or [] if (c.get("avec") if isinstance(c, dict) else c) != e["id"]]
        return f"retrait de {e['id']} de la nouvelle version (conservé dans la version active et l'historique)"
    raise VersionError(f"Opération inconnue : {kind} (attendu : {', '.join(OPS)})")


def evolve(wf: dict | None, ops: list[dict], by: str, known_tools: Iterable[str] | None = None) -> dict:
    """A9 — applique des opérations à la version en préparation (créée depuis l'active au besoin).

    Tout ou rien : la spec obtenue doit rester conforme (ws.validate), sinon rien n'est enregistré. La version active
    n'est jamais modifiée ; l'activation reste une décision séparée (activate)."""
    w = normalize(wf)
    if not w["spec"]:
        raise VersionError("Aucune organisation active : construisez d'abord l'AI Workforce (EIA Factory).")
    if not ops:
        raise VersionError("Aucune opération.")
    base = _copy(w["preparation"] or w["spec"])
    if not w["preparation"]:
        base.update({"version": int(w["spec"].get("version") or 0) + 1, "parent_version": w["spec"].get("version"),
                     "cree_le": _now()})
        base["evolution"] = {"parent_version": w["spec"].get("version"), "changements": []}
        for k in ("active_le", "active_par", "restauree_le", "restauree_par"):
            base.pop(k, None)
    done = [_apply(base, dict(op)) for op in ops]
    errs = ws.validate(base, known_tools)
    if errs:
        raise VersionError("Version non conforme : " + " ; ".join(errs[:5]))
    ev = base.setdefault("evolution", {"parent_version": w["spec"].get("version"), "changements": []})
    ev.setdefault("changements", []).extend({"le": _now(), "par": by, "changement": c} for c in done)
    return stage(w, base, by)


def diff(wf: dict | None) -> dict:
    """Écart version en préparation / version active (lecture seule)."""
    w = normalize(wf)
    a, p = w["spec"] or {}, w["preparation"]
    if not p:
        return {"preparation": False, "ajoutes": [], "retires": [], "modifies": [], "equipes": [], "changements": []}
    ea, ep = ({e["id"]: e for e in s.get("employes") or []} for s in (a, p))
    keys = ("identite", "responsabilites", "autonomie", "equipes", "manager", "role")
    ta = {t["id"]: (t["manager"], sorted(t["membres"])) for t in a.get("equipes") or []}
    tp = {t["id"]: (t["manager"], sorted(t["membres"])) for t in p.get("equipes") or []}
    return {"preparation": True, "version_active": a.get("version"), "version_preparation": p.get("version"),
            "ajoutes": sorted(set(ep) - set(ea)), "retires": sorted(set(ea) - set(ep)),
            "modifies": sorted(k for k in set(ea) & set(ep) if any(ea[k].get(x) != ep[k].get(x) for x in keys)),
            "equipes": sorted(k for k in set(ta) | set(tp) if ta.get(k) != tp.get(k)),
            "changements": list((p.get("evolution") or {}).get("changements") or [])}


def summary(wf: dict | None) -> dict:
    w = normalize(wf)
    v = lambda s: {"version": s.get("version"), "spec_version": s.get("spec_version")} if s else None  # noqa: E731
    return {"active": v(w["spec"]), "preparation": v(w["preparation"]),
            "historique": [{k: h.get(k) for k in ("version", "spec_version", "archive_le", "par", "motif")}
                           for h in w["historique"]]}
