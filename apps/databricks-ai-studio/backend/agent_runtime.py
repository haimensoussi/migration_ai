"""Moteur agentique : modèle -> choix d'outil -> exécution -> observation -> poursuite.

- N'expose au modèle que les outils publiés et associés à l'agent.
- Valide les arguments, journalise chaque appel (callback), borne le nombre d'itérations.
- Les outils marqués `requires_confirmation` suspendent la boucle jusqu'à une décision humaine.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from backend.llm_calls import call_model
from backend.runtime import context as _ctxopt
from backend.runtime import tool_selection as _toolsel
from backend.runtime.identity_audit import AUDIT, evaluate as _audit_eval
from backend.runtime.metering import LEDGER, TurnUsage
from backend.runtime.options import RuntimeOptions
from backend.tool_registry import ToolContext, ToolError, ToolRegistry, ToolSpec

MAX_TOOL_RESULT_CHARS = 12000
TRUNCATED_CALL = ("Appel non exécuté : ta réponse a été coupée à la limite de longueur et les arguments sont "
                  "incomplets. Découpe le travail en appels plus petits (moins de feuilles, de lignes ou de texte par "
                  "appel) ; ne renvoie pas le même appel.")


@dataclass
class AgentConfig:
    agent_id: str
    version: int
    name: str
    model_endpoint: str
    instructions: str
    tool_ids: list[str] = field(default_factory=list)
    knowledge_tables: list[str] = field(default_factory=list)
    temperature: float | None = 0.1
    max_iterations: int = 6


@dataclass
class ToolEvent:
    call_id: str
    tool_id: str
    arguments: dict
    status: str  # succes | erreur | refuse
    result: Any = None
    error: str | None = None
    duration_ms: int = 0


@dataclass
class TurnResult:
    messages: list[dict]                 # conversation complète (avec message système)
    new_messages: list[dict]             # messages ajoutés pendant ce tour
    events: list[ToolEvent]
    final_text: str | None = None
    pending: dict | None = None          # appel d'outil en attente de validation humaine
    latency_ms: int = 0
    usage: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)  # V0.2 : outils offerts, compaction, jetons des schémas, coût


# A5 (Universal Workspace) : style de réponse commun à tous les AI Employees, appliqué par le runtime (un seul endroit).
# La personnalité vient des instructions de l'agent (persona) ; ce bloc ne fait que fixer la forme.
RESPONSE_STYLE = (
    "## Style de réponse",
    "- Réponds comme un collègue expert, naturellement, avec le ton de ta personnalité décrite ci-dessus.",
    "- Ta réponse entière tient en 2 à 4 phrases : l'essentiel (réponse, chiffre ou décision) puis la suite utile.",
    "- Pas de titre, de liste à puces, de gras ni d'emoji ; ne répète pas la question ; pas de jargon technique "
    "(SQL, outil, JSON, Unity Catalog) sauf demande.",
    "- Exception : un tableau, une liste ou un document seulement si l'utilisateur le demande explicitement.",
    "- Si une donnée manque ou est refusée, dis-le en une phrase ; n'invente ni valeur ni nom de table.",
)


def system_prompt(cfg: AgentConfig, tools: dict[str, ToolSpec]) -> str:
    parts = [cfg.instructions.strip(), "", "## Cadre d'exécution (Databricks AI Studio)"]
    parts.append("- Tu agis avec les droits Unity Catalog de l'utilisateur connecté ; un refus d'accès est normal et doit être signalé tel quel.")
    if tools:
        parts.append("- Outils disponibles : " + ", ".join(sorted(tools)) + ". N'invente pas de résultat d'outil.")
    else:
        parts.append("- Aucun outil n'est disponible : réponds sans exécuter d'action.")
    if cfg.knowledge_tables:
        parts.append("- Tables autorisées (noms complets à utiliser) : " + ", ".join(cfg.knowledge_tables))
    parts.append("- SQL en lecture seule uniquement. Réponds en français, de façon concise, en citant les tables utilisées.")
    parts += ["", *RESPONSE_STYLE]
    return "\n".join(parts)


class AgentRuntime:
    def __init__(self, model, registry: ToolRegistry, ctx: ToolContext,   # model : LLMProvider (R7)
                 on_tool_event: Callable[[ToolEvent], None] | None = None,
                 before_confirm: Callable[[str, dict, list[dict]], str | None] | None = None):
        self.model, self.registry, self.ctx, self.on_tool_event = model, registry, ctx, on_tool_event
        # Contrôle facultatif avant la fiche de validation : un texte renvoyé = appel non proposé, erreur rendue au modèle.
        self.before_confirm = before_confirm
        # Affichage au fil de l'eau (facultatif) : on_text(delta) reçoit le texte du modèle pendant sa production,
        # on_text(None) signale un nouvel appel du modèle (le texte provisoire précédent est remplacé).
        self.on_text: Callable[[str | None], None] | None = None
        # V3-06 : résolution facultative du modèle (agent > équipe > Workspace > global) ; défaut = model_endpoint.
        self.model_resolver: Callable[[AgentConfig], str] | None = None
        # V0.2 (L0-B) : OPT-01 sélection d'outils, OPT-02 budget de contexte, OPT-07/08 mesure, OPT-18 audit.
        self.options: RuntimeOptions = RuntimeOptions.from_env()

    # -- API publique -------------------------------------------------------
    def run(self, cfg: AgentConfig, history: list[dict], approvals: dict[str, bool] | None = None) -> TurnResult:
        tools = self.registry.for_agent(cfg.tool_ids)
        messages = [{"role": "system", "content": system_prompt(cfg, tools)}] + list(history)
        return self._loop(cfg, messages, approvals or {})

    def resume(self, cfg: AgentConfig, messages: list[dict], approvals: dict[str, bool]) -> TurnResult:
        return self._loop(cfg, list(messages), approvals)

    # -- Boucle ---------------------------------------------------------------
    def _loop(self, cfg: AgentConfig, messages: list[dict], approvals: dict[str, bool]) -> TurnResult:
        start, t0, events, usage = len(messages), time.monotonic(), [], {}
        tools = self.registry.for_agent(cfg.tool_ids)
        opt = self.options
        schemas = {k: s.to_openai() for k, s in tools.items()}
        self.ctx.allowed_tables = list(cfg.knowledge_tables)
        self.ctx.agent_id = cfg.agent_id
        m = {"outils_disponibles": len(tools), "outils_offerts": 0, "jetons_schemas": 0, "compactes": 0,
             "appels_modele": 0}

        def offered() -> list | None:
            ids = _toolsel.select(tools, messages, k=opt.tool_k) if opt.enabled else list(tools)
            m["outils_offerts"] = max(m["outils_offerts"], len(ids))
            p = [schemas[t] for t in ids] or None
            m["jetons_schemas"] += _ctxopt.est_tokens(p or [])
            return p

        def result(**kw):
            r = TurnResult(messages=messages, new_messages=messages[start:], events=events,
                           latency_ms=int((time.monotonic() - t0) * 1000), usage=usage, metrics=m, **kw)
            if opt.meter:
                u = LEDGER.add(TurnUsage(cfg.agent_id, model_ref_used[0] or cfg.model_endpoint,
                                         getattr(self.ctx, "user_email", "") or "",
                                         getattr(self.ctx, "team_id", "") or "", m["appels_modele"],
                                         int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0),
                                         int(usage.get("total_tokens") or 0), m["jetons_schemas"], m["outils_offerts"],
                                         len(tools), len(events), m["compactes"], r.latency_ms))
                m["cout_usd"] = u.cost_usd
            return r
        model_ref_used = [""]

        model_calls = 0
        while True:
            calls = unanswered_calls(messages)
            if not calls:
                if model_calls >= cfg.max_iterations:
                    text = f"Arrêt : nombre maximal d'itérations ({cfg.max_iterations}) atteint."
                    messages.append({"role": "assistant", "content": text})
                    return result(final_text=text)
                # R7 : appel centralisé sur le contrat LLMProvider (streaming si affichage au fil de l'eau)
                stream = self.on_text if self.on_text and hasattr(self.model, "chat_stream") else None
                if stream:
                    self.on_text(None)
                model_ref = self.model_resolver(cfg) if self.model_resolver else cfg.model_endpoint   # V3-06
                model_ref_used[0] = model_ref
                sent = messages
                if opt.enabled:                                  # OPT-02 : copie compactée, historique intact
                    sent, rep = _ctxopt.compact(messages, budget_tokens=opt.context_budget, keep_last=opt.keep_last)
                    m["compactes"] += rep["compactes"]
                resp = call_model(self.model, model_ref, sent, tools=offered(),
                                  temperature=cfg.temperature, on_text=stream, usage=usage)
                model_calls += 1
                m["appels_modele"] = model_calls
                msg = resp["message"]
                messages.append(msg)
                calls = msg.get("tool_calls") or []
                if not calls:
                    return result(final_text=msg.get("content") or "")
                if resp.get("finish_reason") == "length":
                    # Réponse coupée à la limite de longueur : arguments incomplets. Aucun outil n'est exécuté (ni mis
                    # en attente de confirmation) avec des arguments tronqués ; le modèle est invité à découper.
                    for call in calls:
                        self._record(ToolEvent(call["id"], call["function"]["name"], _parse_args(call), "erreur",
                                               error=TRUNCATED_CALL), messages, events)
                    continue
            gov = getattr(self.ctx, "governance", None)          # V1 L4 : classes, politique, Centre de décisions
            if self._parallel_ok(calls, tools, gov):              # OPT-04 : lectures indépendantes en parallèle
                for ev in self._execute_parallel(calls, tools):
                    self._record(ev, messages, events)
                    sp = tools.get(ev.tool_id)
                    if gov and sp and ev.status == "succes":
                        gov.record(sp, ev.arguments, True, ev.result, None, cfg.agent_id, self.ctx.conversation_id)
                continue
            for call in calls:
                spec = tools.get(call["function"]["name"])
                validated = None
                if spec and (gov.needs_confirmation(spec) if gov else spec.requires_confirmation):
                    decision = approvals.get(call["id"])
                    if gov and gov.classify(spec) == "M3":           # second regard : décision validée requise
                        try:
                            state, validated = gov.sensitive(spec, _parse_args(call), cfg.agent_id,
                                                             self.ctx.conversation_id)
                        except ToolError as e:
                            self._record(ToolEvent(call["id"], spec.tool_id, _parse_args(call), "erreur",
                                                   error=str(e)), messages, events)
                            continue
                        if state == "soumis":
                            self._record(ToolEvent(call["id"], spec.tool_id, _parse_args(call), "soumis", error=(
                                f"Action sensible (M3) soumise au Centre de décisions : décision "
                                f"{validated['decision_id']}, second regard requis. Rien n'a été exécuté ; "
                                "l'utilisateur relancera la demande une fois la décision validée.")), messages, events)
                            continue
                    if decision is None:
                        issue = (self.before_confirm(spec.tool_id, _parse_args(call), messages)
                                 if self.before_confirm else None)
                        if issue:
                            self._record(ToolEvent(call["id"], spec.tool_id, _parse_args(call), "erreur",
                                                   error=issue), messages, events)
                            continue
                        return result(pending={"call": call, "tool": spec.tool_id,
                                               "arguments": _parse_args(call)})
                    if decision is False:
                        ev = ToolEvent(call["id"], spec.tool_id, _parse_args(call), "refuse",
                                       error="Exécution refusée par l'utilisateur.")
                        self._record(ev, messages, events)
                        if gov:
                            gov.record(spec, _parse_args(call), False, agent_id=cfg.agent_id,
                                       conversation_id=self.ctx.conversation_id)
                        continue
                ev = self._execute(call, tools)
                self._record(ev, messages, events)
                if gov and spec and ev.status == "succes":
                    gov.record(spec, ev.arguments, True, ev.result, validated, cfg.agent_id, self.ctx.conversation_id)

    def _parallel_ok(self, calls: list[dict], tools: dict[str, ToolSpec], gov) -> bool:
        """OPT-04 : seulement si activé, 2 appels ou plus, tous en lecture seule, sans confirmation ni second regard."""
        n = getattr(getattr(self, "options", None), "parallel", 0) or 0
        if n < 2 or len(calls) < 2:
            return False
        for c in calls:
            spec = tools.get(c["function"]["name"])
            if spec is None or not spec.read_only:
                return False
            if gov and (gov.needs_confirmation(spec) or gov.classify(spec) not in ("L", "T")):
                return False
            if not gov and spec.requires_confirmation:
                return False
        return True

    def _execute_parallel(self, calls: list[dict], tools: dict[str, ToolSpec]) -> list[ToolEvent]:
        from concurrent.futures import ThreadPoolExecutor
        wrap = getattr(self, "thread_wrapper", None) or (lambda f: f)   # ex. contexte Streamlit (injecté par l'UI)
        with ThreadPoolExecutor(max_workers=min(self.options.parallel, len(calls))) as ex:
            futs = [ex.submit(wrap(lambda c=c: self._execute(c, tools))) for c in calls]
            return [f.result() for f in futs]                    # ordre d'origine conservé

    def _execute(self, call: dict, tools: dict[str, ToolSpec]) -> ToolEvent:
        name, t0 = call["function"]["name"], time.monotonic()
        args: dict = {}
        try:
            args = _parse_args(call, strict=True)
            spec = tools.get(name)
            if spec is None:
                raise ToolError(f"Outil « {name} » non autorisé pour cet agent.")
            gov = getattr(self.ctx, "governance", None)
            if gov is not None:                                  # V1 L4 FB19 : politique avant chaque appel
                gov.check(spec, self.ctx.agent_id, self.ctx.conversation_id)
            try:
                out = self.registry.run(spec, self.ctx, args)
            except Exception:
                self._audit(spec, "erreur")
                raise
            self._audit(spec, "succes")
            return ToolEvent(call["id"], name, args, "succes", result=out,
                             duration_ms=int((time.monotonic() - t0) * 1000))
        except ToolError as e:
            msg = str(e)
        except Exception as e:  # noqa: BLE001 - erreur technique remontée au modèle
            msg = f"Erreur technique ({type(e).__name__}) : {e}"
        return ToolEvent(call["id"], name, args, "erreur", error=msg[:2000],
                         duration_ms=int((time.monotonic() - t0) * 1000))

    def _audit(self, spec: ToolSpec, status: str) -> None:
        if self.options.audit:                               # OPT-18 : jamais bloquant
            try:
                AUDIT.add(_audit_eval(spec, self.ctx, status))
            except Exception:  # noqa: BLE001
                pass

    def _record(self, ev: ToolEvent, messages: list[dict], events: list[ToolEvent]) -> None:
        result = ({k: v for k, v in ev.result.items() if not str(k).startswith("_ui")}   # données d'affichage exclues
                  if isinstance(ev.result, dict) else ev.result)
        payload = {"status": ev.status, "result": result} if ev.status == "succes" else {"status": ev.status, "error": ev.error}
        content = json.dumps(payload, ensure_ascii=False, default=str)
        if len(content) > MAX_TOOL_RESULT_CHARS:
            content = content[:MAX_TOOL_RESULT_CHARS] + "... [résultat tronqué]"
        messages.append({"role": "tool", "tool_call_id": ev.call_id, "content": content})
        events.append(ev)
        if self.on_tool_event:
            try:
                self.on_tool_event(ev)
            except Exception:  # noqa: BLE001 - la journalisation ne bloque pas la conversation
                pass


def _parse_args(call: dict, strict: bool = False) -> dict:
    raw = call["function"].get("arguments") or "{}"
    if isinstance(raw, dict):
        return raw
    try:
        val = json.loads(raw)
    except json.JSONDecodeError as e:
        if strict:
            raise ToolError(f"Arguments JSON invalides : {e}") from e
        return {"_brut": raw}
    return val if isinstance(val, dict) else {"_valeur": val}


def unanswered_calls(messages: list[dict]) -> list[dict]:
    """Appels d'outils du dernier message assistant sans réponse `tool`."""
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if m["role"] == "assistant":
            answered = {x.get("tool_call_id") for x in messages[i + 1:] if x["role"] == "tool"}
            return [c for c in (m.get("tool_calls") or []) if c["id"] not in answered]
        if m["role"] == "user":
            return []
    return []


def new_id() -> str:
    return uuid.uuid4().hex
