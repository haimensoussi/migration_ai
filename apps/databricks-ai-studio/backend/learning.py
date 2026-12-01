"""V1 L10 (FB18) — Learning Center : bilans prévu / réalisé, enseignements à valider, mémoire par Workspace.

Règles : un enseignement est proposé (HAKIM, agent ou utilisateur) puis validé par un autre que son auteur, valideur du
domaine ou Data Office (VR11) ; refus et retrait exigent un motif. Seuls les enseignements validés alimentent la
mémoire, et chaque réutilisation est tracée (critère « enseignement validé réutilisé »). Un bilan constate des écarts :
il ne prouve pas de causalité et ne modifie aucune règle, aucun seuil ni aucun Skill (mise à jour après validation,
hors de ce module).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping

from backend.providers.errors import DataNotFound, DataPermissionError, ProviderConfigError

SOURCES = {"mission_action": "Mission Action Center", "mission_eia": "Mission EIA", "decision": "Décision",
           "evaluation_kc": "Évaluation documentaire", "libre": "Retour d'expérience"}
KINDS = {"pattern": "Pattern réutilisable", "hypothese": "Hypothèse à confirmer", "regle": "Règle à faire évoluer",
         "skill": "Skill à améliorer", "seuil": "Seuil à recalibrer", "constat": "Constat"}
SCOPES = ("projet", "domaine", "entreprise")
STATUS = ("propose", "valide", "refuse", "retire")
LIMIT = "Écarts observés, sans causalité démontrée ; aucune règle, aucun seuil ni Skill modifié automatiquement."


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None)


def _tok(s: str) -> set[str]:
    t = unicodedata.normalize("NFKD", (s or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {w[:6] for w in re.findall(r"[a-z0-9]{3,}", t)}


# -- bilans prévu / réalisé ----------------------------------------------------------------------------------
def bilan_action_mission(mission: Mapping, actions: Iterable[Mapping]) -> dict:
    """Mission de l'Action Center : tâches prévues vs exécutées, échecs, annulations, délais."""
    acts = list(actions)
    n = len(acts)
    by = {s: sum(1 for a in acts if a.get("status") == s) for s in ("executee", "echec", "annulee")}
    pending = n - sum(by.values())
    delays = []
    for a in acts:
        c, e = a.get("created_at"), a.get("executed_at")
        if c and e:
            c = dt.datetime.fromisoformat(str(c).replace("Z", "").split("+")[0])
            e = dt.datetime.fromisoformat(str(e).replace("Z", "").split("+")[0])
            delays.append((e - c).total_seconds() / 3600)
    constats = []
    if n and by["executee"] == n:
        constats.append("Toutes les actions prévues ont été exécutées.")
    if by["echec"]:
        errs = sorted({(a.get("error") or "")[:80] for a in acts if a.get("status") == "echec"})
        constats.append(f"{by['echec']} action(s) en échec : {'; '.join(errs)}.")
    if by["annulee"]:
        constats.append(f"{by['annulee']} action(s) annulée(s).")
    if pending:
        constats.append(f"{pending} action(s) non terminée(s).")
    return {"source_kind": "mission_action", "source_id": mission.get("mission_id"), "titre": mission.get("title"),
            "decision_id": mission.get("decision_id"), "prevu": n, "realise": by["executee"], "echecs": by["echec"],
            "annulees": by["annulee"], "en_cours": pending,
            "taux_realisation": round(by["executee"] / n, 3) if n else None,
            "delai_moyen_h": round(sum(delays) / len(delays), 1) if delays else None,
            "evaluable": n > 0 and pending == 0, "constats": constats, "limite": LIMIT}


def bilan_eia_mission(learn: Mapping) -> dict:
    """Mission EIA : réutilise engine.learn_mission (référence figée vs observation) ; aucune nouvelle mesure."""
    rows = learn.get("comparaisons") or []
    ev = [r for r in rows if r.get("evaluable")]
    constats = [f"{r['metric']}{' - ' + r['dimension'] if r.get('dimension') else ''} : écart {r['ecart']:+} "
                f"{r.get('unite_ecart', '')} ({'favorable' if r.get('favorable') else 'défavorable' if r.get('favorable') is False else 'sens non défini'})"
                for r in ev]
    if not learn.get("evaluable"):
        constats.append(f"Non évaluable : {learn.get('motif') or 'aucune comparaison exploitable'}.")
    return {"source_kind": "mission_eia", "source_id": learn.get("mission_id"), "titre": f"Mission {learn.get('mission_id')}",
            "prevu": learn.get("taches_total"), "realise": learn.get("taches_faites"),
            "kpi_evalues": len(ev), "kpi_favorables": sum(1 for r in ev if r.get("favorable")),
            "evaluable": bool(learn.get("evaluable")), "constats": constats,
            "limite": learn.get("limite") or LIMIT}


@dataclass
class LearningCenter:
    data: Any
    table: Callable[[str], str]

    def _rows(self, where: str = "", params: Mapping | None = None, limit: int = 500) -> list[dict]:
        try:
            return self.data.query(f"SELECT * FROM {self.table('lessons')} {where} ORDER BY created_at DESC "
                                   f"LIMIT {int(limit)}", params).get("rows") or []
        except DataNotFound:
            return []

    def get(self, lesson_id: str) -> dict:
        r = self._rows("WHERE lesson_id = :l", {"l": lesson_id}, 1)
        if not r:
            raise DataNotFound(f"Enseignement introuvable : {lesson_id}.")
        return r[0]

    def _save(self, row: dict) -> dict:
        row = {**row, "updated_at": _now()}
        row["version"] = int(row.get("version") or 1)               # relu en texte depuis le SQL Warehouse
        for c in ("created_at", "validated_at"):                    # horodatages relus en ISO : retypés
            v = row.get(c)
            if isinstance(v, str) and v:
                row[c] = dt.datetime.fromisoformat(v.replace("Z", "").split("+")[0]).replace(microsecond=0)
        self.data.upsert(self.table("lessons"), [row], keys=["lesson_id"])
        return row

    def propose(self, *, title: str, enseignement: str, kind: str, user: str, source_kind: str = "libre",
                source_id: str = "", constat: str = "", bilan: Mapping | None = None, scope: str = "projet",
                workspace_key: str = "") -> dict:
        if kind not in KINDS or source_kind not in SOURCES or scope not in SCOPES:
            raise ProviderConfigError("Type, source ou portée d'enseignement inconnu.")
        if len((enseignement or "").strip()) < 20:
            raise ProviderConfigError("Enseignement trop court : formulez-le en une phrase réutilisable (20 caractères).")
        if not user:
            raise DataPermissionError("Enseignement sans auteur identifié.")
        if scope != "entreprise" and not workspace_key:
            raise ProviderConfigError("Un enseignement de projet ou de domaine est rattaché à un Workspace.")
        return self._save({
            "lesson_id": "L-" + uuid.uuid4().hex[:10].upper(), "source_kind": source_kind, "source_id": source_id or "—",
            "title": title[:300], "constat": (constat or "")[:4000], "enseignement": enseignement.strip()[:4000],
            "kind": kind, "scope": scope, "workspace_key": workspace_key, "status": "propose",
            "bilan_json": json.dumps(dict(bilan or {}), ensure_ascii=False, default=str)[:20000],
            "proposed_by": user, "version": 1, "created_at": _now()})

    def decide(self, lesson_id: str, user: str, verdict: str, comment: str = "", may_validate: bool = False) -> dict:
        r = self.get(lesson_id)
        if verdict not in ("valide", "refuse"):
            raise ProviderConfigError("Verdict : valide ou refuse.")
        if r["status"] != "propose":
            raise ProviderConfigError(f"Enseignement déjà traité ({r['status']}).")
        if not may_validate:
            raise DataPermissionError("Validation réservée aux valideurs du domaine ou au Data Office (VR11).")
        if user.lower() == (r["proposed_by"] or "").lower():
            raise DataPermissionError("Second regard : l'auteur ne valide pas son propre enseignement.")
        if verdict == "refuse" and not (comment or "").strip():
            raise ProviderConfigError("Motif obligatoire pour refuser.")
        return self._save({**r, "status": verdict, "validated_by": user, "decision_comment": (comment or "")[:2000],
                           "validated_at": _now()})

    def retire(self, lesson_id: str, user: str, reason: str, may_validate: bool = False) -> dict:
        r = self.get(lesson_id)
        if not may_validate:
            raise DataPermissionError("Retrait réservé aux valideurs.")
        if not (reason or "").strip():
            raise ProviderConfigError("Motif de retrait obligatoire.")
        return self._save({**r, "status": "retire", "decision_comment": reason[:2000], "validated_by": user})

    def promote(self, lesson_id: str, user: str, may_validate: bool = False) -> dict:
        """Remontée au périmètre parent (projet -> domaine -> entreprise) : nouvelle proposition, à revalider."""
        r = self.get(lesson_id)
        if r["status"] != "valide":
            raise ProviderConfigError("Seul un enseignement validé remonte au périmètre parent.")
        i = SCOPES.index(r["scope"])
        if i == len(SCOPES) - 1:
            raise ProviderConfigError("Déjà au périmètre entreprise.")
        new = self.propose(title=r["title"], enseignement=r["enseignement"], kind=r["kind"], user=user,
                           source_kind=r["source_kind"], source_id=r["source_id"], constat=r.get("constat") or "",
                           scope=SCOPES[i + 1], workspace_key="" if SCOPES[i + 1] == "entreprise" else r["workspace_key"])
        return self._save({**new, "version": int(r.get("version") or 1) + 1,
                           "constat": f"Remontée de {lesson_id}. " + (r.get("constat") or "")})

    def inbox(self, user: str, workspace_keys: Iterable[str] = (), may_validate: bool = False) -> list[dict]:
        keys = set(workspace_keys)
        return [r for r in self._rows("WHERE status = 'propose'") if r["proposed_by"].lower() == user.lower()
                or (may_validate and (r["scope"] == "entreprise" or r.get("workspace_key") in keys or not keys))]

    # -- mémoire -------------------------------------------------------------------------------------------------
    def memory(self, workspace_keys: Iterable[str], query: str = "", k: int = 10) -> list[dict]:
        """Enseignements validés visibles : entreprise + Workspaces de l'utilisateur, classés par pertinence."""
        keys = set(workspace_keys)
        rows = [r for r in self._rows("WHERE status = 'valide'")
                if r["scope"] == "entreprise" or (r.get("workspace_key") and r["workspace_key"] in keys)]
        q = _tok(query)
        if q:
            scored = [(len(q & _tok(f"{r['title']} {r['enseignement']} {r.get('constat') or ''}")), r) for r in rows]
            rows = [r for s, r in sorted(scored, key=lambda x: -x[0]) if s]
        return rows[:k]

    def reuse(self, lesson_id: str, user: str, context: str, workspace_keys: Iterable[str] = (),
              workspace_key: str = "") -> str:
        r = self.get(lesson_id)
        if r["status"] != "valide":
            raise ProviderConfigError("Seul un enseignement validé est réutilisable.")
        if r["scope"] != "entreprise" and r.get("workspace_key") not in set(workspace_keys):
            raise DataPermissionError("Enseignement d'un Workspace dont vous n'êtes pas membre.")
        rid = uuid.uuid4().hex[:12]
        self.data.execute(f"INSERT INTO {self.table('lesson_reuse')} (reuse_id, lesson_id, used_by, context, "
                          "workspace_key, used_at) VALUES (:r, :l, :u, :c, :w, current_timestamp())",
                          {"r": rid, "l": lesson_id, "u": user, "c": (context or "")[:500], "w": workspace_key})
        return rid

    def reuse_counts(self) -> dict:
        try:
            rows = self.data.query(f"SELECT lesson_id, count(*) AS n FROM {self.table('lesson_reuse')} "
                                   "GROUP BY lesson_id").get("rows") or []
        except DataNotFound:
            return {}
        return {r["lesson_id"]: int(r["n"]) for r in rows}
