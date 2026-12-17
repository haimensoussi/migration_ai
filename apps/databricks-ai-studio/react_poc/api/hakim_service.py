"""HAKIM pour l'interface React : le moteur existant (backend.hakim, hakim_guard, hakim_plan, AgentRuntime, Platform)
branche comme dans views/hakim.py (runtime, handle, decide), avec diffusion du texte au fil de l'eau (SSE).

Rien n'est reecrit : memes outils (hakim.TOOLS), meme configuration (hakim.config), meme garde-fou (verify_turn,
presentation_issue, refusal_result), memes journaux (log_tool_call, log_messages). Seul l'affichage change.
"""
from __future__ import annotations

import json
import queue
import threading
import uuid
from typing import Any, Iterator

from backend import hakim, hakim_guard
from backend import hakim_plan as HP
from backend.agent_runtime import AgentRuntime
from backend.tool_registry import ToolRegistry

from react_poc.api import hakim_outputs as HO
from react_poc.api import host as H

WRITE_TOOLS = {t.tool_id for t in hakim.TOOLS if t.requires_confirmation}
KEEPALIVE_S = 10


def new_state() -> dict:
    from backend.system_agents import NetworkCache
    return {"conv": uuid.uuid4().hex, "history": [], "display": [], "turns": 0, "logged": 0, "drafts": {},
            "visuals": {}, "reports": {}, "pending": None, "work_plan": {}, "system_cache": NetworkCache()}


def state(sess: H.UserSession) -> dict:
    """Conversation HAKIM de l'utilisateur, commune au panneau droit et a la page HAKIM AI."""
    if sess.hakim is None:
        sess.hakim = new_state()
    return sess.hakim


def reset(sess: H.UserSession) -> dict:
    sess.hakim = new_state()
    return sess.hakim


def business_mentions(question: str, agents: list[dict], user: str) -> dict | None:
    """F16 — Agents métier mentionnés avec @ (les agents système restent gérés par l'aiguillage)."""
    from backend import mentions as MN
    from backend import system_agents as SA
    from tools.hakim_mesh_tools import callable_agents
    r = MN.parse_mentions(question, callable_agents(agents, user))
    system = {k.lstrip("@").lower() for k in SA.HANDLES} | {"decouverte", "d\u00e9couverte"}
    unknown = [u for u in r.unknown if str(u[0]).lower() not in system]
    if not r.agents and not unknown:
        return None
    return {"agents_mentionnes": [{"agent_id": a["agent_id"], "nom": a.get("name"), "appel": a.get("handle") or ""}
                                  for a in r.agents],
            "question_sans_mention": r.text, "inconnues": unknown, "tronque": r.truncated}


def page_context(sess: H.UserSession, origin: dict, question: str) -> dict:
    """Contexte de la page d'origine (Workspace, ressource, route), comme page_context() de views/hakim.py."""
    ctx: dict[str, Any] = {"page": origin.get("page") or "HakimAI"}
    try:
        if question:
            from backend import routing
            ctx["aiguillage"] = routing.qualify(question).as_dict()
            if "@" in question:
                m = business_mentions(question, sess.agents(), sess.email)
                if m:
                    ctx["mentions"] = m
        shown = {k: v for k, v in origin.items() if v not in (None, "", [], {})}
        if shown and shown.get("page") not in (None, "HakimAI"):
            ctx["page_origine"] = shown          # FB01 : question posee depuis une autre page (panneau)
        if origin.get("workspace"):              # Phase 1 : Workspace courant (Factory), construit côté serveur
            try:
                from react_poc.api.ws_scope import hakim_context
                wc = hakim_context(sess, str(origin["workspace"]), str(origin.get("onglet") or ""))
                if wc:
                    ctx["workspace_courant"] = wc
            except Exception:  # noqa: BLE001 - contexte facultatif : HAKIM reste utilisable
                pass
        wctx = sess.workspace_context()          # FB27 : contexte du Workspace actif (repli)
        if wctx.get("workspace"):
            ctx["workspace_actif"] = wctx
    except Exception:  # noqa: BLE001 - le contexte est facultatif
        pass
    return ctx


def _team_runner(sess: H.UserSession, s: dict):
    def run(cfg):
        from dataclasses import replace
        from react_poc.api.shell_model import with_presentation
        repo = H.repository()

        def log(aid, ev):
            try:
                repo.log_tool_call(s["conv"], aid, sess.email, ev)
            except Exception:  # noqa: BLE001 - la journalisation ne bloque pas la reponse
                pass
        shown = replace(cfg, instructions=with_presentation(cfg.instructions))
        return sess.build_runtime_for(shown, on_tool_event=lambda ev: log(cfg.agent_id, ev), conversation_id=s["conv"],
                                      on_sub_event=log)
    return run


def runtime(sess: H.UserSession, s: dict, origin: dict, question: str = "", on_tool_event=None):
    """Meme assemblage que runtime() de views/hakim.py."""
    from tools.hakim_tools import Platform
    cfg_s = H.settings()
    trepo = H.team_repository()
    plat = Platform(H.repository(), trepo, sess.email, trepo.is_admin(sess.email), page_context(sess, origin, question),
                    conv=s["conv"], drafts=s["drafts"], designer=sess.build_designer,
                    tool_designer=sess.build_tool_designer, visuals=s["visuals"], reports=s["reports"],
                    transformation=H.transformation_service(), work_plan=s["work_plan"], plan_required=True,
                    contracts=sess.contracts, team_runner=_team_runner(sess, s), system_cache=s["system_cache"],
                    factory=H.factory_service)
    ctx = sess.tool_context(max_rows=cfg_s.max_rows, platform=plat)

    def system_runner(agent):
        from backend import system_agents as SA
        specs = SA.specs_for(agent, hakim.TOOLS)
        return AgentRuntime(sess.llm(), ToolRegistry(specs), ctx), SA.config(agent, cfg_s.default_model, hakim.TOOLS)
    plat.system_runner = system_runner
    try:
        plat.knowledge = (sess.knowledge_center(), sess.workspace_keys(), H.knowledge_admin(sess.email))
    except Exception:  # noqa: BLE001 - outils documentaires indisponibles, le reste fonctionne
        plat.knowledge = None
    try:
        aw = sess.active_workspace()
        plat.learning = (sess.learning_center(), sess.workspace_keys(), aw.workspace.key if aw else "")
    except Exception:  # noqa: BLE001
        plat.learning = None
    guard = lambda tid, args, msgs: hakim_guard.presentation_issue(tid, args, msgs, s["drafts"])  # noqa: E731
    rt = AgentRuntime(sess.llm(), ToolRegistry(hakim.TOOLS), ctx, on_tool_event=on_tool_event, before_confirm=guard)
    return rt, hakim.config(cfg_s.default_model), plat


def record(sess: H.UserSession, s: dict, res, logged_prefix: list[dict], warnings: list[dict] | None = None) -> None:
    """Meme mise a jour que handle() de views/hakim.py : historique, affichage, action en attente, journal."""
    s["history"] = [m for m in res.messages if m["role"] != "system"]
    s["pending"] = {"pending": res.pending, "messages": res.messages} if res.pending else None
    events = [{"outil": e.tool_id, "statut": e.status, "arguments": e.arguments, "erreur": e.error} for e in res.events]
    text = "\n\n".join(m["content"] for m in res.new_messages if m.get("role") == "assistant" and m.get("content"))
    open_before = any(x["etat"] != "fait" for x in HP.lines(s["work_plan"]))
    HP.record(s["work_plan"], [(e.tool_id, e.status) for e in res.events])
    announced = any(e.tool_id == HP.PLAN_TOOL and e.status == "succes" for e in res.events)
    steps = HP.lines(s["work_plan"]) if (announced or (open_before and events)) else []
    if text or events:
        ok = [e.result for e in res.events if e.status == "succes" and isinstance(e.result, dict)]
        s["display"].append({"role": "assistant", "content": text, "events": events, "steps": steps,
                             "nav": hakim.navigation_targets(res.events),
                             "warning": hakim_guard.warning_text(warnings) if warnings else None,
                             "visuals": [r["visuel_id"] for r in ok if r.get("visuel_id")],
                             "reports": [r["rapport_id"] for r in ok if r.get("rapport_id")],
                             # memes champs que views/hakim.handle ; contenus lourds gardes cote serveur
                             "excels": [x for x in (HO.register_excel(s, r["_ui_excel"]) for r in ok if r.get("_ui_excel")) if x],
                             "mesh": [x for x in (HO.mesh_view(s, r["_ui_mesh"]) for r in ok if r.get("_ui_mesh")) if x]})
    elif not res.pending:
        s["display"].append({"role": "assistant", "content": "HAKIM n'a renvoy\u00e9 aucun texte pour cette question."})
    if any(e.tool_id in WRITE_TOOLS and e.status == "succes" for e in res.events):
        sess.refresh_data()
    try:
        repo = H.repository()
        for ev in res.events:
            repo.log_tool_call(s["conv"], hakim.AGENT_ID, sess.email, ev)
        s["logged"] = repo.log_messages(s["conv"], hakim.config(H.settings().default_model), sess.email,
                                        logged_prefix + list(res.new_messages), s["logged"], res.latency_ms,
                                        usage=res.usage)
    except Exception:  # noqa: BLE001
        pass


def _jsonable(v: Any) -> Any:
    return json.loads(json.dumps(v, default=str, ensure_ascii=False))


def snapshot(s: dict) -> dict:
    """Etat public de la conversation (affichage, action en attente, rapports) pour les deux interfaces."""
    pend = None
    if s.get("pending"):
        call = s["pending"]["pending"]
        args = call.get("arguments") or {}
        pend = {"outil": call.get("tool"), "arguments": args,
                "resume": hakim.describe_action(call.get("tool", ""), args, s.get("drafts"))}
    reports = {k: {"titre": r.get("titre", ""), "markdown": r.get("markdown", "")} for k, r in (s.get("reports") or {}).items()}
    visuals = {k: {"type": v.get("type", ""), "titre": v.get("titre", "")} for k, v in (s.get("visuals") or {}).items()}
    from react_poc.api import navigation as NAV
    display = [{**m, "nav": [{**n, **NAV.page_target(n.get("path", ""), n.get("title", ""))} for n in m["nav"]]}
               if m.get("nav") else m for m in s["display"]]      # F09 : route React (ou lot) de chaque page proposee
    return _jsonable({"conversation": s["conv"], "tours": s["turns"], "limite": hakim.max_turns(), "display": display,
                      "pending": pend, "rapports": reports, "visuels": visuals, "actif": hakim.enabled()})


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"


def _stream(sess: H.UserSession, s: dict, work) -> Iterator[str]:
    """Execute `work(q)` dans un fil et relaie ses evenements en SSE ; un seul tour a la fois par utilisateur."""
    if not sess.lock.acquire(blocking=False):
        yield _sse("error", {"message": "Une question est d\u00e9j\u00e0 en cours de traitement."})
        yield _sse("done", snapshot(s))
        return
    try:
        q: queue.Queue = queue.Queue()

        def target():
            try:
                work(q)
            except Exception as e:  # noqa: BLE001 - erreur affichee dans la conversation
                q.put(("error", f"{type(e).__name__} : {e}"))
            finally:
                q.put(("end", None))
        threading.Thread(target=target, daemon=True).start()
        while True:
            try:
                kind, data = q.get(timeout=KEEPALIVE_S)
            except queue.Empty:
                yield ": keepalive\n\n"
                continue
            if kind == "end":
                break
            if kind == "error":
                s["display"].append({"role": "assistant", "content": f"Je n'ai pas pu r\u00e9pondre : {data}"})
                yield _sse("error", {"message": data})
            else:
                yield _sse(kind, data)
        yield _sse("done", snapshot(s))
    finally:
        sess.lock.release()


def _tool_event(q: queue.Queue):
    return lambda ev: q.put(("tool", {"outil": ev.tool_id, "statut": ev.status, "erreur": ev.error}))


def _on_text(q: queue.Queue):
    # on_text(None) : nouvel appel du modele, le texte provisoire precedent est remplace (comme LiveText.bubble)
    return lambda d: q.put(("reset", {}) if d is None else ("delta", {"text": d}))


def ask_events(sess: H.UserSession, question: str, origin: dict | None = None) -> Iterator[str]:
    s, origin = state(sess), dict(origin or {})
    question = (question or "").strip()
    if not hakim.enabled():
        s["display"].append({"role": "assistant", "content": "HakimAI est d\u00e9sactiv\u00e9 par l'administrateur."})
        yield _sse("done", snapshot(s))
        return
    if not question:
        yield _sse("done", snapshot(s))
        return
    if s["pending"]:
        yield _sse("error", {"message": "Une action attend votre confirmation : validez-la ou refusez-la d'abord."})
        yield _sse("done", snapshot(s))
        return
    if s["turns"] >= hakim.max_turns():
        s["display"].append({"role": "assistant", "content": "Limite de tours atteinte : d\u00e9marrez une nouvelle conversation."})
        yield _sse("done", snapshot(s))
        return
    user_msg = {"role": "user", "content": question}

    def work(q):
        s["display"].append({"role": "user", "content": question})
        s["turns"] += 1
        q.put(("start", {"question": question}))
        rt, cfg, _ = runtime(sess, s, origin, question, on_tool_event=_tool_event(q))
        rt.on_text = _on_text(q)
        res, warnings = hakim_guard.verify_turn(rt, cfg, rt.run(cfg, s["history"] + [user_msg]))
        record(sess, s, res, [user_msg], warnings)
    yield from _stream(sess, s, work)


def decide_events(sess: H.UserSession, approved: bool, origin: dict | None = None) -> Iterator[str]:
    """Validation humaine d'une action d'ecriture proposee par HAKIM (meme logique que decide() de views/hakim.py)."""
    s, origin = state(sess), dict(origin or {})
    if not s["pending"]:
        yield _sse("done", snapshot(s))
        return

    def work(q):
        pend = s["pending"]
        call = pend["pending"]
        rt, cfg, plat = runtime(sess, s, origin, on_tool_event=_tool_event(q))
        if not approved:
            try:
                from tools.hakim_write_tools import audit
                audit(plat, call["tool"], "", None, call.get("arguments") or {}, None, None, "refuse")
            except Exception:  # noqa: BLE001
                pass
            lines = hakim.describe_action(call["tool"], call.get("arguments") or {}, s["drafts"])
            record(sess, s, hakim_guard.refusal_result(pend["messages"], call["call"]["id"], lines[0] if lines else None), [])
            return
        rt.on_text = _on_text(q)
        try:
            res, warnings = hakim_guard.verify_turn(rt, cfg, rt.resume(cfg, pend["messages"], {call["call"]["id"]: True}))
        except Exception:
            s["pending"] = None
            raise
        record(sess, s, res, [], warnings)
    yield from _stream(sess, s, work)


MAX_VISUAL_ROWS = 500
SMARTART_KEYS = ("id", "type", "forme", "titre", "elements", "liens", "axe_x", "axe_y")
CHART_KEYS = ("id", "type", "titre", "x", "y", "couleur", "tri", "x_temporel", "colonnes", "requete", "tronque",
              "fin", "leviers", "formule")   # fin : planning (gantt) ; leviers, formule : simulateur


def _chart_view(v: dict) -> dict:
    rows = list(v.get("lignes") or [])
    out = {k: v.get(k) for k in CHART_KEYS}
    out.update(lignes=rows[:MAX_VISUAL_ROWS], tronque=bool(v.get("tronque")) or len(rows) > MAX_VISUAL_ROWS)
    return out


def visual(sess: H.UserSession, visual_id: str) -> dict | None:
    """Contenu d'un visuel de la conversation (SmartArt, graphique, tableau, carte), tel que l'affichait views/hakim.

    Le SmartArt est transmis en structure (elements, liens) et non en DOT : React le dessine sans Graphviz.
    Lignes et points limites a MAX_VISUAL_ROWS (le visuel complet reste dans la conversation, pour les rapports).
    """
    s = state(sess)
    v = (s.get("visuals") or {}).get(visual_id) or (s.get("mesh_visuals") or {}).get(visual_id)
    if not v:
        return None
    if v.get("type") == "smartart":
        return _jsonable({k: v.get(k) for k in SMARTART_KEYS})
    if v.get("type") == "carte":
        c = v.get("carte") or {}
        pts = list(c.get("_ui_points") or [])
        return _jsonable({"id": v.get("id"), "type": "carte", "titre": v.get("titre", ""), "requete": v.get("requete", ""),
                          "nombre_points": c.get("nombre_points", len(pts)), "message": c.get("message"),
                          "infobulle": c.get("infobulle") or [], "points": pts[:MAX_VISUAL_ROWS],
                          "tronque": bool(c.get("tronque")) or len(pts) > MAX_VISUAL_ROWS})
    if v.get("type") == "dashboard":   # render_dashboard : panneaux (mêmes visuels) et indicateurs (render_kpi)
        from react_poc.api import hakim_outputs as HO
        return _jsonable({"id": v.get("id"), "type": "dashboard", "titre": v.get("titre", ""),
                          "description": v.get("description", ""), "erreurs": v.get("erreurs") or [],
                          "panneaux": [{**_chart_view(p), "id": f"{v.get('id')}.{i}"}
                                       for i, p in enumerate(v.get("panneaux") or [], 1)],
                          "kpis": [HO._kpi(k) for k in v.get("kpis") or []]})
    return _jsonable(_chart_view(v))


def excel(sess: H.UserSession, file_id: str) -> tuple[str, bytes] | None:
    """Fichier Excel de la conversation (export_excel de HAKIM ou d'un agent de l'equipe)."""
    import base64
    f = HO.file(state(sess), file_id)
    return (f["nom_fichier"], base64.b64decode(f["contenu_b64"])) if f else None


def report(sess: H.UserSession, report_id: str) -> dict | None:
    """Rapport de HAKIM (generer_rapport) ou d'un agent de l'equipe (mesh_reports)."""
    s = state(sess)
    r = (s.get("reports") or {}).get(report_id) or (s.get("mesh_reports") or {}).get(report_id)
    return _jsonable({"titre": r.get("titre", ""), "markdown": r.get("markdown", ""), "html": r.get("html", "")}) if r else None


REPORT_FORMATS = {"html": ("html", "text/html; charset=utf-8"), "md": ("markdown", "text/markdown; charset=utf-8")}


def report_file(sess: H.UserSession, report_id: str, fmt: str) -> tuple[str, bytes, str] | None:
    """Rapport a telecharger (HTML ou Markdown), meme nom de fichier que Streamlit."""
    r, f = report(sess, report_id), REPORT_FORMATS.get(fmt)
    if not r or not f:
        return None
    return f"{HO.report_file_name(r['titre'])}.{fmt}", (r.get(f[0]) or "").encode("utf-8"), f[1]
