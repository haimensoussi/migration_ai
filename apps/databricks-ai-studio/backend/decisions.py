"""V1 L4 (FB09) — Centre de décisions unique : proposer, valider / refuser / demander une variante, exécuter.

Règles 18_Validation_Rules : RV1 une seule boîte ; RV2 fiche standard ; RV3 pas d'auto-validation quand un second
regard est requis ; RV4 relance puis escalade, jamais d'acceptation tacite ; RV5 horodatage et attribution ;
RV6 variante renvoyée à HAKIM avec le commentaire ; RV7 validation par lot pour un même type à faible risque (M1).
Écritures par l'identité de l'App (table de configuration) ; les actions restent exécutées sous l'identité de
l'utilisateur demandeur, par le runtime, après validation.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping

from backend.providers.errors import DataNotFound, DataPermissionError, ProviderConfigError

OPEN = ("en_attente", "variante")
FINAL = ("refusee", "executee", "cloturee")
VERDICTS = ("validee", "refusee", "variante")
DUE_DAYS = {"M1": 5, "M2": 5, "M3": 2}
PRIORITY = {"M3": 0, "M2": 1, "M1": 2}


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None)


def args_hash(tool_id: str, args: Mapping | None) -> str:
    return hashlib.sha256(f"{tool_id}|{json.dumps(args or {}, sort_keys=True, ensure_ascii=False, default=str)}"
                          .encode()).hexdigest()[:32]


def escalation(row: Mapping, now: dt.datetime | None = None) -> dict:
    """RV4 : niveau 0 dans les délais ; 1 relance ; 2 escalade au propriétaire du domaine ; 3 Data Office."""
    now, due = now or _now(), row.get("due_at")
    if row.get("status") not in OPEN or not due:
        return {"niveau": 0, "libelle": ""}
    if isinstance(due, str):
        due = dt.datetime.fromisoformat(due.replace("Z", ""))
    late = (now - due).total_seconds() / 86400
    if late <= 0:
        return {"niveau": 0, "libelle": "dans les délais"}
    lvl = 1 if late <= 2 else 2 if late <= 5 else 3
    return {"niveau": lvl, "libelle": {1: "relance", 2: "escalade au propriétaire du domaine",
                                       3: "escalade au Data Office"}[lvl], "retard_jours": round(late, 1)}


_TS = ("created_at", "due_at", "decided_at", "executed_at", "updated_at")


def _norm(row: Mapping) -> dict:
    """Types relus par l'entrepôt (chaînes) : booléen et horodatages remis en types Python."""
    r = dict(row)
    sr = r.get("second_regard")
    r["second_regard"] = sr if isinstance(sr, bool) else str(sr).strip().lower() in ("true", "1")
    for k in _TS:
        v = r.get(k)
        if isinstance(v, str) and v:
            r[k] = dt.datetime.fromisoformat(v.replace("Z", "").split("+")[0])
    return r


@dataclass
class DecisionCenter:
    data: Any
    table: Callable[[str], str]

    @property
    def t(self) -> str:
        return self.table("decisions")

    def _rows(self, where: str = "", params: Mapping | None = None, limit: int = 500) -> list[dict]:
        try:
            rows = self.data.query(f"SELECT * FROM {self.t} {where} ORDER BY created_at DESC LIMIT {int(limit)}",
                                   params).get("rows") or []
            return [_norm(r) for r in rows]
        except DataNotFound:
            return []

    def _save(self, row: dict) -> dict:
        row = {**row, "updated_at": _now()}
        self.data.upsert(self.t, [row], keys=["decision_id"])
        return row

    def get(self, decision_id: str) -> dict | None:
        r = self._rows("WHERE decision_id = :d", {"d": decision_id}, 1)
        return r[0] if r else None

    # -- proposition --------------------------------------------------------------------------------------------
    def propose(self, *, title: str, write_class: str, requested_by: str, kind: str = "ACTION", tool_id: str = "",
                args: Mapping | None = None, fiche: Mapping | None = None, agent_id: str = "", workspace_key: str = "",
                conversation_id: str = "", origin: str = "", second_regard: bool | None = None) -> dict:
        if write_class not in ("M1", "M2", "M3"):
            raise ProviderConfigError("Seules les actions M1, M2 et M3 passent par le Centre de décisions (WC2).")
        if not requested_by:
            raise DataPermissionError("Décision sans demandeur identifié (RV5).")
        h = args_hash(tool_id, args) if tool_id else ""
        if h:
            same = [r for r in self._rows("WHERE requested_by = :u AND args_hash = :h", {"u": requested_by, "h": h})
                    if r.get("status") in OPEN + ("validee",)]
            if same:
                return same[0]                                       # pas de doublon pour la même action
        now = _now()
        return self._save({
            "decision_id": "D-" + uuid.uuid4().hex[:10].upper(), "kind": kind, "title": title[:300],
            "write_class": write_class, "tool_id": tool_id, "args_hash": h,
            "payload_json": json.dumps(args or {}, ensure_ascii=False, default=str)[:20000],
            "fiche_json": json.dumps(dict(fiche or {}), ensure_ascii=False, default=str)[:20000],
            "status": "en_attente", "requested_by": requested_by,
            "second_regard": write_class == "M3" if second_regard is None else bool(second_regard or write_class == "M3"),
            "agent_id": agent_id, "workspace_key": workspace_key, "conversation_id": conversation_id,
            "origin": origin, "created_at": now, "due_at": now + dt.timedelta(days=DUE_DAYS[write_class])})

    def record(self, *, title: str, write_class: str, user: str, approved: bool, tool_id: str = "",
               args: Mapping | None = None, agent_id: str = "", workspace_key: str = "", conversation_id: str = "",
               origin: str = "", result: Any = None) -> dict:
        """Validation en ligne (M1 / M2, sans second regard) historisée dans la boîte unique (RV1, RV5, WC3)."""
        if write_class == "M3" and approved:
            raise DataPermissionError("Une action M3 exige un second regard : elle ne s'enregistre pas en ligne (RV3).")
        now = _now()
        return self._save({
            "decision_id": "D-" + uuid.uuid4().hex[:10].upper(), "kind": "ACTION", "title": title[:300],
            "write_class": write_class, "tool_id": tool_id, "args_hash": args_hash(tool_id, args) if tool_id else "",
            "payload_json": json.dumps(args or {}, ensure_ascii=False, default=str)[:20000], "fiche_json": "{}",
            "status": "executee" if approved else "refusee", "second_regard": False, "requested_by": user,
            "agent_id": agent_id, "workspace_key": workspace_key, "conversation_id": conversation_id, "origin": origin,
            "decided_by": user, "decision_comment": "Validation en ligne" if approved else "Refus en ligne",
            "result_json": json.dumps(result, ensure_ascii=False, default=str)[:4000] if result is not None else None,
            "created_at": now, "due_at": now, "decided_at": now, "executed_at": now if approved else None})

    # -- décision -----------------------------------------------------------------------------------------------
    def decide(self, decision_id: str, user: str, verdict: str, comment: str = "", may_validate: bool = False) -> dict:
        if verdict not in VERDICTS:
            raise ProviderConfigError(f"Décision inconnue : {verdict!r} (validee | refusee | variante).")
        row = self.get(decision_id)
        if row is None:
            raise DataNotFound(f"Décision introuvable : {decision_id}.")
        if row.get("status") not in OPEN:
            raise ProviderConfigError(f"Décision déjà traitée (statut {row.get('status')}).")
        if row.get("second_regard") and (user or "").lower() == str(row.get("requested_by") or "").lower():
            raise DataPermissionError("Second regard requis : le demandeur ne valide pas sa propre décision (RV3).")
        if not may_validate and (user or "").lower() != str(row.get("requested_by") or "").lower():
            raise DataPermissionError("Validation réservée aux valideurs du domaine ou de la plateforme.")
        if verdict in ("refusee", "variante") and not (comment or "").strip():
            raise ProviderConfigError("Un motif est obligatoire pour refuser ou demander une variante.")
        return self._save({**row, "status": verdict, "decided_by": user, "decision_comment": (comment or "")[:2000],
                           "decided_at": _now()})

    def decide_batch(self, ids: Iterable[str], user: str, verdict: str, comment: str = "",
                     may_validate: bool = False) -> list[dict]:
        rows = [self.get(i) for i in ids]
        if any(r is None for r in rows) or not rows:
            raise DataNotFound("Décision introuvable dans le lot.")
        if len({(r["kind"], r["write_class"]) for r in rows}) != 1 or rows[0]["write_class"] != "M1":
            raise ProviderConfigError("Validation par lot : décisions de même type et de faible risque (M1) seulement (RV7).")
        return [self.decide(r["decision_id"], user, verdict, comment, may_validate) for r in rows]

    def validated_for(self, user: str, tool_id: str, args: Mapping | None) -> dict | None:
        h = args_hash(tool_id, args)
        return next((r for r in self._rows("WHERE requested_by = :u AND args_hash = :h AND status = 'validee'",
                                           {"u": user, "h": h})), None)

    def mark_executed(self, decision_id: str, user: str, result: Any = None) -> dict:
        row = self.get(decision_id)
        if row is None or row.get("status") != "validee":
            raise ProviderConfigError("Seule une décision validée peut être exécutée.")
        if (user or "").lower() != str(row.get("requested_by") or "").lower():
            raise DataPermissionError("L'action est exécutée sous l'identité du demandeur.")
        return self._save({**row, "status": "executee", "executed_at": _now(),
                           "result_json": json.dumps(result, ensure_ascii=False, default=str)[:4000]})

    # -- boîte ---------------------------------------------------------------------------------------------------
    def inbox(self, user: str, may_validate: bool = False, workspace_keys: Iterable[str] | None = None) -> list[dict]:
        """Décisions ouvertes visibles, priorisées : M3, retard, échéance."""
        keys = set(workspace_keys) if workspace_keys is not None else None
        out = []
        for r in self._rows("WHERE status IN ('en_attente', 'variante', 'validee')"):
            if r.get("status") == "validee" and str(r.get("tool_id") or "").startswith("porte:"):
                continue                                             # porte validée : rien à exécuter
            mine = (r.get("requested_by") or "").lower() == (user or "").lower()
            if not (mine or may_validate):
                continue
            if keys is not None and r.get("workspace_key") and r["workspace_key"] not in keys and not mine:
                continue
            out.append({**r, "escalade": escalation(r), "moi_demandeur": mine,
                        "je_peux_valider": r.get("status") in OPEN and (may_validate or mine)
                        and not (r.get("second_regard") and mine)})
        return sorted(out, key=lambda r: (PRIORITY.get(r.get("write_class"), 3), -r["escalade"]["niveau"],
                                          str(r.get("due_at") or "")))

    def history(self, limit: int = 200) -> list[dict]:
        return self._rows("", None, limit)
