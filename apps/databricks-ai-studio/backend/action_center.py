"""V1 L9 (FB17, FB62) — Action Center : missions, tâches et automatisations aux niveaux d'autonomie N0 à N3.

Règles : toute action (N1-N3) est rattachée à une décision du Centre de décisions ; N0 informe, N1 recommande,
N2 prépare (brouillon), N3 exécute après validation et sous l'identité du demandeur. N4 (exécution dans un cadre de
politique) reste en V5 : refusé. Un flux ou un job ne part qu'après validation ; chaque étape est tracée.
"""
from __future__ import annotations

import datetime as dt
import json
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from backend.providers.errors import DataNotFound, DataPermissionError, ProviderConfigError

LEVELS = {"N0": "Informer", "N1": "Recommander", "N2": "Préparer", "N3": "Exécuter après validation"}
KINDS = {"tache": "Tâche", "notification": "Notification interne", "flux": "Flux Power Automate", "job": "Job Databricks"}
WRITE_CLASS = {"tache": "M1", "notification": "M1", "flux": "M3", "job": "M3"}
STATUS = ("information", "recommandee", "preparee", "en_attente_validation", "validee", "executee", "echec", "annulee")
FINAL = ("executee", "annulee", "information")


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None)


def _j(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, default=str)[:20000]


def _load(v: Any, default: Any) -> Any:
    if isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v) if v else default
    except ValueError:
        return default


@dataclass
class ActionCenter:
    data: Any
    table: Callable[[str], str]
    decisions: Any                                   # backend.decisions.DecisionCenter
    executors: dict = field(default_factory=dict)    # kind -> fn(action, user) -> résultat (FB62)
    n4_policy: Any = None                            # MIG03 : backend.eia.autonomy.Policy ; None = N4 fermé

    # -- lecture ---------------------------------------------------------------------------------------------
    def _rows(self, t: str, where: str = "", params: Mapping | None = None, limit: int = 500) -> list[dict]:
        try:
            rows = self.data.query(f"SELECT * FROM {self.table(t)} {where} ORDER BY created_at DESC LIMIT {int(limit)}",
                                   params).get("rows") or []
        except DataNotFound:
            return []
        for r in rows:
            r["payload"] = _load(r.get("payload_json"), {})
            r["trace"] = _load(r.get("trace_json"), [])
        return rows

    def get(self, action_id: str) -> dict:
        r = self._rows("actions", "WHERE action_id = :a", {"a": action_id}, 1)
        if not r:
            raise DataNotFound(f"Action introuvable : {action_id}.")
        return r[0]

    def list(self, user: str, workspace_keys=None, may_validate: bool = False, mission_id: str = "") -> list[dict]:
        keys = set(workspace_keys or [])
        rows = self._rows("actions", "WHERE mission_id = :m" if mission_id else "", {"m": mission_id} if mission_id else None)
        return [r for r in rows if may_validate or (r.get("requested_by") or "").lower() == user.lower()
                or (r.get("workspace_key") and r.get("workspace_key") in keys)]

    def missions(self, user: str, workspace_keys=None, may_validate: bool = False) -> list[dict]:
        keys = set(workspace_keys or [])
        return [m for m in self._rows("action_missions") if may_validate or m["owner"].lower() == user.lower()
                or (m.get("workspace_key") and m["workspace_key"] in keys)]

    # -- écriture ---------------------------------------------------------------------------------------------
    def _save(self, row: dict, step: str, user: str, detail: str = "") -> dict:
        trace = list(row.get("trace") or [])
        trace.append({"etape": step, "par": user, "a": _now().isoformat(), "detail": detail[:500]})
        row = {k: v for k, v in row.items() if k not in ("payload", "trace")}
        row.update(trace_json=_j(trace), updated_at=_now())
        self.data.upsert(self.table("actions"), [row], keys=["action_id"])
        return {**row, "payload": _load(row.get("payload_json"), {}), "trace": trace}

    def propose(self, *, title: str, kind: str, level: str, user: str, decision_id: str = "", payload: Mapping | None = None,
                mission_id: str = "", workspace_key: str = "") -> dict:
        if level == "N5":
            raise ProviderConfigError("N5 (adaptation autonome) est désactivé.")
        if level == "N4":
            if self.n4_policy is None:
                raise ProviderConfigError("N4 (exécution dans un cadre de politique) n'est pas ouvert : aucune politique.")
            return self._run_n4(title=title, kind=kind, user=user, payload=payload, mission_id=mission_id,
                                workspace_key=workspace_key, decision_id=decision_id)
        if level not in LEVELS or kind not in KINDS:
            raise ProviderConfigError(f"Niveau {level!r} ou type {kind!r} inconnu.")
        if not user:
            raise DataPermissionError("Action sans demandeur identifié.")
        if level in ("N1", "N2") and not decision_id:
            raise ProviderConfigError("Une action recommandée ou préparée est rattachée à une décision (FB17).")
        if decision_id and self.decisions.get(decision_id) is None:
            raise DataNotFound(f"Décision introuvable : {decision_id}.")
        status = {"N0": "information", "N1": "recommandee", "N2": "preparee"}.get(level, "en_attente_validation")
        row = {"action_id": "A-" + uuid.uuid4().hex[:10].upper(), "mission_id": mission_id, "decision_id": decision_id,
               "kind": kind, "level": level, "title": title[:300], "status": status, "payload_json": _j(dict(payload or {})),
               "requested_by": user, "workspace_key": workspace_key, "created_at": _now()}
        if level == "N3":
            row["decision_id"] = self._submit(row, user)["decision_id"]
        return self._save(row, "proposee", user, f"{LEVELS[level]} · {KINDS[kind]}")

    def _run_n4(self, *, title: str, kind: str, user: str, payload: Mapping | None, mission_id: str,
                workspace_key: str, decision_id: str) -> dict:
        """MIG03 : action réversible préautorisée (liste fermée) exécutée sans validation unitaire, tracée en ligne.

        Le contrôle est fait par le code (Policy.authorize) : un type non réversible ou hors liste est refusé.
        """
        from backend.eia.autonomy import AutonomyError
        if kind not in KINDS:
            raise ProviderConfigError(f"Type {kind!r} inconnu.")
        if not user:
            raise DataPermissionError("Action sans demandeur identifié.")
        p = dict(payload or {})
        try:
            self.n4_policy.authorize("N4", kind, str(p.get("action") or ""))
        except AutonomyError as e:
            raise DataPermissionError(str(e)) from e
        row = {"action_id": "A-" + uuid.uuid4().hex[:10].upper(), "mission_id": mission_id, "decision_id": decision_id,
               "kind": kind, "level": "N4", "title": title[:300], "status": "validee", "payload_json": _j(p),
               "requested_by": user, "workspace_key": workspace_key, "created_at": _now()}
        row = self._save(row, "preautorisee_n4", user, f"{KINDS[kind]} · liste N4")
        fn = self.executors.get(kind)
        try:
            if fn is None:
                raise ProviderConfigError("Aucun exécuteur configuré pour ce type d'action.")
            res = fn(row, user)
        except Exception as e:  # noqa: BLE001 - échec tracé, jamais silencieux
            row.update(status="echec", error=f"{type(e).__name__}: {e}"[:2000])
            return self._save(row, "echec", user, row["error"])
        d = self.decisions.record(title=f"N4 préautorisé : {title}"[:300], write_class=WRITE_CLASS[kind], user=user,
                                  approved=True, tool_id=f"action:{kind}", args={"action_id": row["action_id"], **p},
                                  workspace_key=workspace_key, origin="Action Center N4", result=res)
        row.update(status="executee", decision_id=row.get("decision_id") or d["decision_id"], result_json=_j(res),
                   executed_at=_now(), error=None)
        return self._save(row, "executee", user, "N4")

    def _submit(self, row: dict, user: str) -> dict:
        """Décision dédiée à l'exécution (M1 tâche / notification, M3 flux / job : second regard)."""
        wc = WRITE_CLASS[row["kind"]]
        return self.decisions.propose(
            title=f"Exécuter : {row['title']}"[:300], write_class=wc, requested_by=user, kind="ACTION",
            tool_id=f"action:{row['kind']}", args={"action_id": row["action_id"], **_load(row["payload_json"], {})},
            workspace_key=row.get("workspace_key", ""), origin="Action Center",
            fiche={"quoi": row["title"], "autonomie": "N3", "type": KINDS[row["kind"]], "origine": row.get("decision_id")
                   or "Action Center", "reversibilite": "à préciser par le demandeur"})

    def promote(self, action_id: str, user: str) -> dict:
        """N1 / N2 -> N3 : le demandeur soumet l'action à validation."""
        a = self.get(action_id)
        if a["requested_by"].lower() != user.lower():
            raise DataPermissionError("Seul le demandeur soumet son action.")
        if a["status"] not in ("recommandee", "preparee"):
            raise ProviderConfigError(f"Action non soumettable (statut {a['status']}).")
        a.update(level="N3", status="en_attente_validation")
        a["decision_id"] = self._submit(a, user)["decision_id"]
        return self._save(a, "soumise", user, a["decision_id"])

    def sync(self, action_id: str, user: str = "systeme") -> dict:
        a = self.get(action_id)
        if a["level"] != "N3" or a["status"] not in ("en_attente_validation", "validee"):
            return a
        d = self.decisions.get(a["decision_id"]) or {}
        new = {"validee": "validee", "refusee": "annulee", "variante": "annulee"}.get(d.get("status"))
        if new and new != a["status"]:
            a["status"] = new
            return self._save(a, new, d.get("decided_by") or user, d.get("decision_comment") or "")
        return a

    def execute(self, action_id: str, user: str) -> dict:
        a = self.sync(action_id, user)
        if a["level"] != "N3":
            raise ProviderConfigError("Seule une action N3 s'exécute (N0-N2 n'exécutent rien).")
        if a["status"] != "validee":
            raise DataPermissionError(f"Exécution refusée : décision non validée (statut {a['status']}).")
        if a["requested_by"].lower() != user.lower():
            raise DataPermissionError("L'action est exécutée sous l'identité du demandeur.")
        fn = self.executors.get(a["kind"])
        if fn is None:
            a.update(status="echec", error="Aucun exécuteur configuré pour ce type d'action.")
            return self._save(a, "echec", user, a["error"])
        try:
            res = fn(a, user)
        except Exception as e:  # noqa: BLE001 - l'échec est tracé, jamais silencieux (RK10 : réseau bloqué)
            a.update(status="echec", error=f"{type(e).__name__}: {e}"[:2000])
            return self._save(a, "echec", user, a["error"])
        self.decisions.mark_executed(a["decision_id"], user, res)
        a.update(status="executee", result_json=_j(res), executed_at=_now(), error=None)
        return self._save(a, "executee", user, "")

    def cancel(self, action_id: str, user: str, reason: str) -> dict:
        a = self.get(action_id)
        if a["requested_by"].lower() != user.lower():
            raise DataPermissionError("Seul le demandeur annule son action.")
        if a["status"] in FINAL:
            raise ProviderConfigError(f"Action déjà close ({a['status']}).")
        if not (reason or "").strip():
            raise ProviderConfigError("Motif d'annulation obligatoire.")
        a["status"] = "annulee"
        return self._save(a, "annulee", user, reason)

    # -- mission issue d'une décision (X3) ----------------------------------------------------------------------
    def mission_from_decision(self, decision_id: str, user: str, title: str, objective: str = "",
                              tasks: list | None = None, workspace_key: str = "") -> dict:
        d = self.decisions.get(decision_id)
        if d is None:
            raise DataNotFound(f"Décision introuvable : {decision_id}.")
        if d.get("status") not in ("validee", "executee"):
            raise ProviderConfigError("Une mission naît d'une décision validée.")
        mid = "MI-" + uuid.uuid4().hex[:10].upper()
        self.data.upsert(self.table("action_missions"), [{
            "mission_id": mid, "decision_id": decision_id, "title": title[:300], "objective": objective[:2000],
            "status": "ouverte", "owner": user, "workspace_key": workspace_key or d.get("workspace_key") or "",
            "created_at": _now(), "updated_at": _now()}], keys=["mission_id"])
        acts = [self.propose(title=t, kind="tache", level="N2", user=user, decision_id=decision_id, mission_id=mid,
                             workspace_key=workspace_key) for t in (tasks or []) if str(t).strip()]
        return {"mission_id": mid, "decision_id": decision_id, "actions": [a["action_id"] for a in acts]}


# -- exécuteurs FB62 ------------------------------------------------------------------------------------------
def internal_executor(action: dict, user: str) -> dict:
    """Tâche ou notification interne : enregistrée dans l'Action Center, rien n'est envoyé à l'extérieur."""
    return {"enregistre": True, "type": action["kind"], "par": user}


def job_executor(jobs: Any, allowlist: set[int]) -> Callable[[dict, str], dict]:
    def run(action: dict, user: str) -> dict:
        p = action["payload"]
        job_id = int(p.get("job_id") or 0)
        if job_id not in allowlist:
            raise DataPermissionError(f"Job {job_id} hors de la liste blanche (AI_STUDIO_JOB_ALLOWLIST).")
        if jobs is None or not hasattr(jobs, "run_now"):
            raise ProviderConfigError("Déclenchement de job indisponible dans cette session.")
        return jobs.run_now(job_id, p.get("parameters") or {})
    return run


def flux_executor(submit: Callable[[str, dict, str], dict]) -> Callable[[dict, str], dict]:
    def run(action: dict, user: str) -> dict:
        p = action["payload"]
        if not p.get("flux_id"):
            raise ProviderConfigError("Flux non renseigné.")
        return submit(p["flux_id"], p.get("arguments") or {}, user)
    return run
