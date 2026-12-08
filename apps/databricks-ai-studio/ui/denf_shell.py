"""DENF UX02/UX08/UX11 — shell du POC : rail gauche compact, panneau HAKIM a droite (retractable, redimensionnable), contexte.

Streamlit 1.38 conserve. Natif : st.page_link, st.columns, st.form, st.session_state. Web custom (limite identifiee) : le
redimensionnement par glisser du panneau (script injecte via components.html, same-origin) ; sa faisabilite est a demontrer
dans le navigateur (arbitrage D3). Le moteur HAKIM n'est pas modifie : la question est transmise a views/hakim.py avec son contexte.
"""
from __future__ import annotations

import runpy
from dataclasses import dataclass, field
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from ui import denf_components as C
from ui import workspace_header as WH

ROOT = Path(__file__).resolve().parents[1]
# C01 : navigation cible (arbitrage 2). (fichier, libelle, icone) ; pages absentes ou non enregistrees (profil metier)
# ignorees : aucun lien mort. Workspaces = registre reel ; pas de section Favoris (aucun registre de favoris existant).
RAIL_TOP = [("views/poc_factory_portal.py", "Accueil", ":material/home:")]
RAIL_AFTER_WS = [("views/factory_cockpit.py", "Enterprise Cockpit", ":material/monitoring:"),
                 ("views/marketplace.py", "Marketplace", ":material/storefront:")]
RAIL_GROUPS = [("Ressources partag\u00e9es", [("views/agent_catalog.py", "Catalogue d'agents", ":material/category:"),
                                           ("views/equipes.py", "\u00c9quipes", ":material/groups:"),
                                           ("views/tool_catalog.py", "Outils", ":material/handyman:"),
                                           ("views/business_skills.py", "Business Skills", ":material/psychology:"),
                                           ("views/knowledge_center.py", "Knowledge Center", ":material/library_books:")]),
               ("Gouvernance", [("views/decisions.py", "Centre de d\u00e9cisions", ":material/gavel:"),
                                ("views/validation.py", "Validation", ":material/verified:"),
                                ("views/assessment.py", "Assessment Center", ":material/fact_check:"),
                                ("views/monitoring.py", "Monitoring", ":material/monitoring:"),
                                ("views/providers.py", "Providers", ":material/settings_input_component:"),
                                ("views/parametres.py", "Param\u00e8tres", ":material/settings:")])]
RAIL = RAIL_TOP + RAIL_AFTER_WS + [p for _, items in RAIL_GROUPS for p in items]   # liste a plat (compatibilite)
WS_PAGE = "views/poc_workspace_finance.py"
WORKSPACE_KEY = "wf_workspace"      # clé existante du Workspace actif : le contexte reste partagé avec les pages actuelles (D2)


@dataclass
class Context:
    """AS08 — contexte transmis à HAKIM : Workspace, ressource, route."""
    route: str
    workspace_id: str | None = None
    workspace_name: str | None = None
    resource: str | None = None
    suggestions: list[str] = field(default_factory=list)


def _link(page: str, label: str, icon: str | None = None, where=None) -> bool:
    """st.page_link si la page existe et est enregistree ; False sinon (l'appelant affiche un texte simple)."""
    if not (ROOT / page).is_file():
        return False
    try:
        (where or st).page_link(page, label=label, icon=icon)
        return True
    except Exception:  # noqa: BLE001 - page non enregistree (profil metier)
        return False


def open_workspace(workspace_id: str) -> None:
    """UX11 : Workspace actif en session (cle partagee avec les pages existantes), puis accueil Workspace."""
    st.session_state[WORKSPACE_KEY] = workspace_id
    st.switch_page(WS_PAGE)


def _active_workspaces() -> list[dict]:
    try:
        from ui import state  # import local : pas de dependance circulaire
        return [w for w in state.factory_service().workspaces() if w.get("statut") != "archive"]
    except Exception:  # noqa: BLE001 - registre indisponible : groupe vide
        return []


def rail() -> None:
    with st.sidebar:
        for p in RAIL_TOP:
            _link(*p)
        ws = _active_workspaces()
        with st.expander("Workspaces", expanded=True):
            if not ws:
                st.caption("Aucun Workspace")
            for w in ws:
                if st.button(w["nom"], key=f"dn_rail_ws_{w['workspace_id']}", use_container_width=True):
                    open_workspace(w["workspace_id"])
        for p in RAIL_AFTER_WS:
            _link(*p)
        for title, items in RAIL_GROUPS:
            with st.expander(title):
                for p in items:
                    _link(*p)


_RESIZER = """<script>(function(){try{
const d=window.parent.document,ls=window.parent.localStorage;
const a=d.querySelector('.dn-hakim-anchor');if(!a)return;
const col=a.closest('[data-testid="column"],[data-testid="stColumn"]');if(!col)return;
const saved=ls.getItem('dn_hakim_w');if(saved)d.documentElement.style.setProperty('--dn-hakim-w',saved+'px');
if(col.querySelector('.dn-resizer'))return;
const h=d.createElement('div');h.className='dn-resizer';h.setAttribute('role','separator');h.setAttribute('aria-label','Redimensionner HAKIM');
col.appendChild(h);let on=false;
h.addEventListener('pointerdown',e=>{on=true;h.classList.add('on');h.setPointerCapture(e.pointerId);});
h.addEventListener('pointermove',e=>{if(!on)return;const r=col.parentElement.getBoundingClientRect();
 const w=Math.max(260,Math.min(r.width*0.6,r.right-e.clientX));d.documentElement.style.setProperty('--dn-hakim-w',w+'px');ls.setItem('dn_hakim_w',String(Math.round(w)));});
h.addEventListener('pointerup',()=>{on=false;h.classList.remove('on');});
}catch(e){}})();</script>"""


# --- UX08 : HAKIM dans le panneau (arbitrage 3). Le moteur n'est pas modifie : memes briques que views/hakim.py
# (backend.hakim, hakim_guard, AgentRuntime, Platform) et meme conversation (st.session_state["hakim"]) : le plein
# ecran reprend l'echange et y traite les confirmations d'action, visuels et rapports. A garder aligne sur views/hakim.py.
def _hakim_state() -> dict:
    import uuid

    from backend.system_agents import NetworkCache
    s = st.session_state.setdefault("hakim", {"conv": uuid.uuid4().hex, "history": [], "display": [], "turns": 0,
                                              "logged": 0, "drafts": {}, "pending": None})
    for k, v in (("drafts", {}), ("visuals", {}), ("reports", {}), ("pending", None), ("work_plan", {})):
        s.setdefault(k, v)
    s.setdefault("system_cache", NetworkCache())
    return s


def _hakim_runtime(s: dict, page_ctx: dict):
    """Copie de views/hakim.runtime() (sans modification du moteur) avec le contexte de la page DENF."""
    from backend import hakim, hakim_guard
    from backend.agent_runtime import AgentRuntime
    from backend.tool_registry import ToolRegistry
    from tools.hakim_tools import Platform
    from ui import state

    _, _, ident = state.user_session()
    cfg_s, trepo = state.settings(), state.team_repository()

    def team_runner(cfg):
        from dataclasses import replace

        from ui.discovery_icons import with_presentation
        repo = state.repository()

        def log(aid, ev):
            try:
                repo.log_tool_call(s["conv"], aid, ident.email, ev)
            except Exception:  # noqa: BLE001 - la journalisation ne bloque pas la reponse
                pass
        shown = replace(cfg, instructions=with_presentation(cfg.instructions))
        return state.build_runtime_for(shown, on_tool_event=lambda ev: log(cfg.agent_id, ev), conversation_id=s["conv"],
                                       on_sub_event=log)

    plat = Platform(state.repository(), trepo, ident.email, trepo.is_admin(ident.email), page_ctx,
                    conv=s["conv"], drafts=s["drafts"], designer=state.build_designer,
                    tool_designer=state.build_tool_designer, visuals=s["visuals"], reports=s["reports"],
                    transformation=state.transformation_service(), work_plan=s["work_plan"], plan_required=True,
                    contracts=state.contracts, team_runner=team_runner, system_cache=s["system_cache"],
                    factory=state.factory_service)
    tctx = state.tool_context(max_rows=cfg_s.max_rows, platform=plat)

    def system_runner(agent):
        from backend import system_agents as SA
        return (AgentRuntime(state.user_llm(), ToolRegistry(SA.specs_for(agent, hakim.TOOLS)), tctx),
                SA.config(agent, cfg_s.default_model, hakim.TOOLS))
    plat.system_runner = system_runner
    try:
        plat.knowledge = (state.knowledge_center(), state.workspace_keys(), state.knowledge_admin(ident.email))
    except Exception:  # noqa: BLE001
        plat.knowledge = None
    try:
        aw = state.active_workspace()
        plat.learning = (state.learning_center(), state.workspace_keys(), aw.workspace.key if aw else "")
    except Exception:  # noqa: BLE001
        plat.learning = None
    guard = lambda tid, args, msgs: hakim_guard.presentation_issue(tid, args, msgs, s["drafts"])  # noqa: E731
    return (AgentRuntime(state.user_llm(), ToolRegistry(hakim.TOOLS), tctx, before_confirm=guard),
            hakim.config(cfg_s.default_model))


def _hakim_record(s: dict, res, logged_prefix: list[dict], warnings) -> None:
    """Copie de views/hakim.handle() : historique, affichage, action en attente, plan, journal."""
    from backend import hakim, hakim_guard
    from backend import hakim_plan as HP
    from ui import state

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
                             "excels": [r["_ui_excel"] for r in ok if r.get("_ui_excel")],
                             "mesh": [r["_ui_mesh"] for r in ok if r.get("_ui_mesh")]})
    write_tools = {t.tool_id for t in hakim.TOOLS if t.requires_confirmation}
    if any(e.tool_id in write_tools and e.status == "succes" for e in res.events):
        state.refresh_data()
    try:
        repo, user = state.repository(), state.user_session()[2].email
        for ev in res.events:
            repo.log_tool_call(s["conv"], hakim.AGENT_ID, user, ev)
        s["logged"] = repo.log_messages(s["conv"], hakim.config(state.settings().default_model), user,
                                        logged_prefix + list(res.new_messages), s["logged"], res.latency_ms,
                                        usage=res.usage)
    except Exception:  # noqa: BLE001
        pass


def _ask(text: str, ctx: Context) -> None:
    """Pose la question au moteur HAKIM existant, avec le contexte de la page (Workspace, ressource, route)."""
    from backend import hakim, hakim_guard
    from ui import state

    s = _hakim_state()
    if not hakim.enabled():
        s["display"].append({"role": "assistant", "content": "HakimAI est d\u00e9sactiv\u00e9 par l'administrateur."})
        return
    if s["turns"] >= hakim.max_turns():
        s["display"].append({"role": "assistant", "content": "Limite de tours atteinte : ouvrez HakimAI en plein \u00e9cran."})
        return
    st.session_state["_hakim_q"] = text
    page_ctx = {"page": ctx.route, "page_origine": {"page": ctx.route, "workspace": ctx.workspace_id,
                                                     "workspace_nom": ctx.workspace_name, "ressource": ctx.resource}}
    try:
        from backend import routing
        page_ctx["aiguillage"] = routing.qualify(text).as_dict()
    except Exception:  # noqa: BLE001
        pass
    try:
        wctx = state.workspace_context()
        if wctx.get("workspace"):
            page_ctx["workspace_actif"] = wctx
    except Exception:  # noqa: BLE001
        pass
    user_msg = {"role": "user", "content": text}
    s["display"].append({"role": "user", "content": text})
    s["turns"] += 1
    try:
        rt, cfg = _hakim_runtime(s, page_ctx)
        with st.spinner("HAKIM r\u00e9fl\u00e9chit\u2026"):
            res, warnings = hakim_guard.verify_turn(rt, cfg, rt.run(cfg, s["history"] + [user_msg]))
    except Exception as e:  # noqa: BLE001 - erreur affichee dans le panneau
        s["display"].append({"role": "assistant", "content": f"Je n'ai pas pu r\u00e9pondre : {type(e).__name__} : {e}"})
        return
    before = len(s["display"])
    try:
        _hakim_record(s, res, [user_msg], warnings)
    except Exception as e:  # noqa: BLE001 - recette D-T09 : une erreur d'enregistrement ne doit plus etre muette
        s["display"].append({"role": "assistant", "content": f"R\u00e9ponse re\u00e7ue mais non affichable : {type(e).__name__} : {e}"})
        return
    if len(s["display"]) == before:   # ni texte ni outil : le dire plutot que ne rien afficher
        why = getattr(res, "stop_reason", None) or "non pr\u00e9cis\u00e9e"
        s["display"].append({"role": "assistant", "content": "HAKIM n'a renvoy\u00e9 aucun texte pour cette question. "
                             f"(fin de tour : {why})"})


def hakim_panel(ctx: Context) -> None:
    st.markdown('<span class="dn-hakim-anchor"></span>', unsafe_allow_html=True)
    ws_ctx = C.esc(ctx.workspace_name or "global")
    # En-tete HAKIM avec star icon + sous-titre + contexte
    header_inner = (
        f'<div class="dn-hk-head">{C.icon("auto_awesome")}'
        f'<span class="dn-hk-title">HAKIM</span><span class="dn-sp"></span></div>'
        f'<div class="dn-hk-sub">Votre assistant intelligent</div>'
        f'<p style="font-size:13px;margin:0 0 10px">Bonjour, comment puis-je vous aider sur'
        f' le p\u00e9rim\u00e8tre <b>{ws_ctx}</b> ?</p>'
    )
    st.markdown(C.card(header_inner, "purple", "left"), unsafe_allow_html=True)
    # Historique (conversation partagee avec le plein ecran) ; markdown natif, sans HTML
    display = (st.session_state.get("hakim") or {}).get("display") or []
    for m in display[-6:]:
        box = st.container(border=True)
        who = "Vous" if m.get("role") == "user" else "HAKIM"
        box.markdown(f"**{who}**\n\n{m.get('content') or ''}")
        if any(m.get(k) for k in ("visuals", "reports", "excels", "mesh")):
            box.caption("Visuel, rapport ou fichier disponible dans HakimAI plein \u00e9cran.")
        if m.get("warning"):
            box.caption(m["warning"])
    if (st.session_state.get("hakim") or {}).get("pending"):
        st.markdown(C.card(f'{C.icon("warning")} Action \u00e0 confirmer : ouvrez HakimAI en plein \u00e9cran.', "orange", "left"),
                    unsafe_allow_html=True)
    # Suggestions : boutons Streamlit standard (style natif, charte OK)
    if ctx.suggestions and not display:
        st.markdown('<div class="dn-label" style="margin-bottom:6px">Suggestions</div>', unsafe_allow_html=True)
        for i, sug in enumerate(ctx.suggestions):
            if st.button(sug, key=f"dn_sug_{ctx.route}_{i}", use_container_width=True):
                _ask(sug, ctx)
                st.rerun()
    # Saisie
    with st.form("dn_hakim_form", clear_on_submit=True, border=False):
        c_q, c_go = st.columns([5, 1])
        q = c_q.text_input("Question \u00e0 HAKIM", placeholder="Posez votre question \u00e0 HAKIM\u2026",
                           label_visibility="collapsed")
        if c_go.form_submit_button("\u279c", use_container_width=True) and q.strip():
            _ask(q.strip(), ctx)
            st.rerun()
    try:
        st.page_link("views/hakim.py", label="Plein \u00e9cran", icon=":material/open_in_full:")
    except Exception:  # noqa: BLE001
        pass
    components.html(_RESIZER, height=0)


def begin(crumbs: list[str], ctx: Context, user: str = "", workspaces: list[dict] | None = None):
    """Topbar (logo | workspace | search | icons) + colonnes [contenu | HAKIM]. Renvoie le conteneur central.

    `workspaces` : liste autorisee -> selecteur de Workspace (cle WH.KEY partage avec les pages existantes).
    La page doit resoudre le Workspace actif depuis st.session_state[WH.KEY] avant l'appel."""
    # --- Topbar : logo | workspace selector | search | right icons ---
    st.session_state.setdefault("dn_hakim_open", True)
    c_logo, c_ws, c_search, c_icons, c_tog = st.columns([2, 2, 4, 1.3, 1.1])
    # Recette D-T09 : bouton HAKIM dans la barre du haut (il occupait une ligne entiere sous le fil d'Ariane)
    label = "Masquer HAKIM" if st.session_state["dn_hakim_open"] else "Afficher HAKIM"
    if c_tog.button(label, key="dn_hakim_toggle", use_container_width=True):
        st.session_state["dn_hakim_open"] = not st.session_state["dn_hakim_open"]
        st.rerun()
    with c_logo:
        st.markdown(
            f'<div class="dn-logo" style="margin-top:8px">Discovery<small>Enterprise Intelligence Platform</small></div>',
            unsafe_allow_html=True)
    with c_ws:
        if workspaces:
            WH.switcher(workspaces)
        else:
            ws_name = C.esc(ctx.workspace_name or ctx.route or "Discovery")
            st.markdown(
                f'<div class="dn-ws-pill-wrap" style="margin-top:8px">{C.icon("space_dashboard")}{ws_name}{C.icon("expand_more")}</div>',
                unsafe_allow_html=True)
    with c_search:
        query = st.text_input("Recherche globale", placeholder="Rechercher une ressource, un agent, un workspace\u2026",
                              key="dn_search", label_visibility="collapsed")
    with c_icons:
        st.markdown(
            f'<div class="dn-row" style="justify-content:flex-end;margin-top:8px;gap:12px">'
            f'{C.icon("notifications")}{C.icon("help_outline")}{C.icon("settings")}'
            f'<div class="dn-avatar">{C.esc(C.initials(user))}</div></div>',
            unsafe_allow_html=True)
    search_results(query)
    breadcrumb_links(crumbs)
    if not st.session_state["dn_hakim_open"]:
        return st.container()
    main, hk = st.columns([3, 1])
    with hk:
        hakim_panel(ctx)
    return main


def search_results(query: str) -> None:
    """UX10 : resultats sous la barre ; agents et equipes visibles = publies ou dont l'utilisateur est proprietaire."""
    from ui import denf_pages as P
    if len((query or "").strip()) < 2:
        return
    from ui import state
    try:
        email = state.current_user().email
    except Exception:  # noqa: BLE001
        email = ""

    def safe(f):
        try:
            return list(f())
        except Exception:  # noqa: BLE001 - registre indisponible : ignore
            return []
    agents = [a for a in safe(state.agents) if a.get("status") == "publie" or a.get("owner") == email]
    teams = [t for t in safe(state.teams) if t.get("status") == "publie" or t.get("owner") == email]
    hits = P.search_hits(query, _active_workspaces(), agents, teams, safe(state.cached_tools))
    box = st.container(border=True)
    if not hits:
        box.caption(f"Aucun r\u00e9sultat pour \u00ab {query.strip()} \u00bb.")
        return
    for i, h in enumerate(hits):
        label = f"{h['type']} \u00b7 {h['label']}" + (f" \u2014 {h['detail']}" if h.get("detail") else "")
        if h.get("workspace_id"):
            if box.button(label, key=f"dn_hit_{i}_{h['workspace_id']}"):
                open_workspace(h["workspace_id"])
        elif not _link(h["page"], label, None, box):
            box.markdown(C.esc(label))


def breadcrumb_links(crumbs) -> None:
    """Fil d'Ariane cliquable. crumbs : [libelle | (libelle, page)] ; le dernier niveau est la page courante."""
    norm = [(c, None) if isinstance(c, str) else (c[0], c[1]) for c in crumbs]
    if not norm:
        return
    widths = [max(len(lab), 8) for lab, _ in norm]
    cols = st.columns(widths + [max(10, 100 - sum(widths))])
    for i, (col, (label, page)) in enumerate(zip(cols, norm)):
        last = i == len(norm) - 1
        if page and not last and _link(page, f"{label} \u203a", None, col):
            continue
        sep, cls = ("", "dn-crumb cur") if last else (" \u203a", "dn-crumb")
        col.markdown(f'<div class="{cls}">{C.esc(label)}{sep}</div>', unsafe_allow_html=True)


def resource_links(title: str, items) -> None:
    """UX06 : lignes de ressources cliquables. items : [(libelle, valeur, icone, page | None)]."""
    box = st.container(border=True)
    box.markdown(f'<div class="dn-card-title">{C.esc(title)}</div>', unsafe_allow_html=True)
    for label, value, icon, page in items:
        shown = "\u2014" if value is None else value
        text = f"{label} \u00b7 {shown}"
        if not (page and _link(page, text, icon, box)):
            box.markdown(C.esc(text))


def action_links(actions) -> None:
    """Boutons Maker Studio / Business Portal : liens de page natifs (navigation reelle, contexte en session conserve)."""
    cols = st.columns(len(actions) + 2)
    cols[-1].markdown('<span class="dn-actions-anchor"></span>', unsafe_allow_html=True)   # ancre du style (CSS :has)
    for col, (page, label, icon) in zip(cols, actions):
        if (ROOT / page).is_file():
            try:
                col.page_link(page, label=label, icon=icon)
            except Exception:  # noqa: BLE001 - page non enregistree
                pass


def run_legacy(page: str) -> None:
    """Réutilise une page existante telle quelle (aucun fichier modifié) avec deux adaptations temporaires, restaurées ensuite :
    st.title neutralisé (le titre est dans la page POC) et ui.wf_status.badge remplacé par la version conforme à la charte."""
    from ui import wf_status as WS

    orig_title, orig_badge = st.title, WS.badge
    st.title = lambda *a, **k: None          # noqa: E731
    WS.badge = lambda state: C.wf_badge(state, WS.label(state))
    try:
        runpy.run_path(str(ROOT / page), run_name="__main__")
    finally:
        st.title, WS.badge = orig_title, orig_badge
