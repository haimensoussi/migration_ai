"""V1 L4 (FB19, FB42, FB43) — Gouvernance appliquée par le runtime à chaque appel d'outil.

- Classe d'écriture de l'outil (backend.write_classes) ; toute action M exige une validation humaine.
- Moteur de politiques branché (backend.policy_engine.PolicyGate) : mode off | audit (défaut) | enforce ;
  refus toujours journalisés, décisions des actions M journalisées aussi (policy_decisions).
- M3 : second regard obligatoire. Sans décision validée dans le Centre de décisions, l'action est soumise
  (statut « soumis ») au lieu d'être proposée à la confirmation ; une décision validée autorise UNE exécution,
  sous l'identité du demandeur, après sa confirmation.
- WC3 : chaque écriture M confirmée ou refusée laisse une trace attribuée dans le Centre de décisions.
Aucune erreur de traçabilité ne bloque une action autorisée ; une action M3 est bloquée si le Centre est indisponible.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend import write_classes as WC
from backend.policy_engine import Request
from backend.tool_registry import ToolError


@dataclass
class Governance:
    principal: str
    gate: Any = None                 # PolicyGate (None = moteur non configuré)
    center: Any = None               # DecisionCenter (None = pas de Centre : M3 bloquées)
    workspace_key: str = ""
    origin: str = ""
    trace: list = field(default_factory=list)      # traces T locales (tests, repli)

    def classify(self, spec) -> str:
        return WC.classify(spec)[0]

    def needs_confirmation(self, spec) -> bool:
        return bool(spec.requires_confirmation) or WC.RULES[self.classify(spec)]["validation"]

    # -- FB19 : politique ----------------------------------------------------------------------------------------
    def check(self, spec, agent_id: str = "", conversation_id: str = "") -> None:
        if self.gate is None:
            return
        cls = self.classify(spec)
        req = Request(principal=self.principal, action="tool.invoke", resource=f"tool:{spec.tool_id}",
                      attrs={"status": spec.status, "owner": spec.owner, "read_only": spec.read_only,
                             "write_class": cls}, agent_id=agent_id, conversation_id=conversation_id)
        if cls in ("L", "T") and getattr(self.gate, "mode", "") == "audit":
            return                                          # lecture en audit : ni coût ni bruit dans le journal
        d = self.gate.check(req)
        if d.allowed and cls.startswith("M") and not getattr(self.gate, "log_allows", False):
            try:                                            # décisions des actions M journalisées
                self.gate.store.log(req, d)
            except Exception:  # noqa: BLE001
                pass
        if d.enforced:
            raise ToolError(f"Action refusée par la politique : {d.reason}")

    # -- M3 : second regard ----------------------------------------------------------------------------------------
    def sensitive(self, spec, args: dict, agent_id: str = "", conversation_id: str = "") -> tuple[str, dict | None]:
        """('validee', décision) si une décision validée existe ; sinon ('soumis', décision créée)."""
        if self.center is None:
            raise ToolError("Action sensible (M3) : Centre de décisions indisponible, action non exécutée.")
        got = self.center.validated_for(self.principal, spec.tool_id, args)
        if got:
            return "validee", got
        d = self.center.propose(
            title=f"{spec.name} ({spec.tool_id})", write_class="M3", requested_by=self.principal,
            tool_id=spec.tool_id, args=args, agent_id=agent_id, workspace_key=self.workspace_key,
            conversation_id=conversation_id, origin=self.origin,
            fiche={"quoi": spec.description[:500], "classe": WC.LABELS["M3"], "autonomie": "N3",
                   "reversibilite": "à préciser par le demandeur", "risques": "envoi externe, personnes ou "
                   "déclenchement opérationnel", "arguments": args})
        return "soumis", d

    # -- WC3 : trace des écritures M -----------------------------------------------------------------------------
    def record(self, spec, args: dict, approved: bool, result: Any = None, decision: dict | None = None,
               agent_id: str = "", conversation_id: str = "") -> None:
        cls = self.classify(spec)
        if not cls.startswith("M"):
            return
        entry = {"tool_id": spec.tool_id, "classe": cls, "approuve": approved, "utilisateur": self.principal}
        self.trace.append(entry)
        if self.center is None:
            return
        try:
            if decision is not None and approved:
                self.center.mark_executed(decision["decision_id"], self.principal, _short(result))
            else:
                self.center.record(title=f"{spec.name} ({spec.tool_id})", write_class=cls, user=self.principal,
                                   approved=approved and cls != "M3", tool_id=spec.tool_id, args=args,
                                   agent_id=agent_id, workspace_key=self.workspace_key,
                                   conversation_id=conversation_id, origin=self.origin, result=_short(result))
        except Exception:  # noqa: BLE001 - la traçabilité ne bloque pas une action déjà autorisée
            pass


def _short(result: Any) -> Any:
    if isinstance(result, dict):
        return {k: v for k, v in list(result.items())[:12] if not str(k).startswith("_")}
    return str(result)[:500] if result is not None else None
