"""En-tête commun DISCOVERY (présentation uniquement)."""
from __future__ import annotations

import streamlit as st

from ui import state
from ui.components import esc
from ui.theme import APP_NAME, APP_SUBTITLE


def _display_name() -> str:
    """Nom affiché de l'utilisateur (API current-user avec son jeton), à défaut son e-mail."""
    cached = st.session_state.get("_display_name")
    if cached:
        return cached
    name = ""
    try:
        name = state.display_name()        # R8 (N3) : lecture dans la couche d'hébergement
    except Exception:  # noqa: BLE001 - affichage uniquement
        name = state.current_user().email
    st.session_state["_display_name"] = name
    return name


def initials(name: str) -> str:
    base = name.split("@")[0].replace(".", " ").replace("_", " ").replace("(", " ").split()
    letters = [p[0] for p in base if p and p[0].isalpha()][:2]
    return ("".join(letters) or "?").upper()


TYPE_LABEL = {"ENTERPRISE": "Enterprise", "DOMAIN": "Domain", "PROJECT": "Project"}


def workspaces() -> list[tuple[str, str]]:
    """V1 L2 (FB26) : Workspaces accessibles (clé, libellé) ; les parents en lecture seule sont signalés."""
    acc = state.workspace_accesses()
    if not acc:
        return [("enterprise:default", "Enterprise")]
    pad = {"ENTERPRISE": "", "DOMAIN": "  ", "PROJECT": "    "}
    return [(a.workspace.key, f"{pad[a.workspace.type]}{a.workspace.name} · {TYPE_LABEL[a.workspace.type]}"
             + (" (contexte)" if a.read_only else "")) for a in acc]


def _new_project(col) -> None:
    """Création d'un Project Workspace sous un Domain où l'utilisateur a un rôle de création."""
    from backend.workspaces import CREATE_PROJECT_ROLES, DOMAIN
    doms = [a for a in state.workspace_accesses() if a.workspace.type == DOMAIN and not a.read_only
            and set(a.roles) & CREATE_PROJECT_ROLES]
    if not doms:
        return
    with col.popover(":material/add: Nouveau Project"):   # pas de paramètre icon : refusé par le Streamlit de l'App
        with st.form("new_project", clear_on_submit=True):
            d = st.selectbox("Domain", doms, format_func=lambda a: a.workspace.name)
            name = st.text_input("Nom du Project", placeholder="ex. Jumeau Argenteuil")
            desc = st.text_area("Objet", height=70)
            if st.form_submit_button("Créer", type="primary"):
                try:
                    p = state.workspace_service().create_project(state.current_user().email, d.workspace.workspace_id,
                                                                 name, desc)
                    state.workspace_accesses(force=True)
                    st.session_state["workspace_id"] = p.key
                    st.session_state.pop("_workspace_select", None)
                    st.rerun()
                except Exception as e:  # noqa: BLE001 - message normalisé affiché à l'utilisateur
                    st.error(str(e))


def render_header():
    name = _display_name()
    ws = workspaces()
    labels = dict(ws)
    current = st.session_state.get("workspace_id", ws[0][0])
    if current not in labels:
        current = ws[0][0]
    st.markdown(
        f'<div class="dsc-top"><div><div class="dsc-top-title">{esc(APP_NAME)}</div>'
        f'<div class="dsc-top-sub">{esc(APP_SUBTITLE)}</div></div>'
        f'<div class="dsc-user"><div class="dsc-avatar">{esc(initials(name))}</div>{esc(name)}</div></div>',
        unsafe_allow_html=True)
    _, col, col2 = st.columns([5, 2, 1])
    prev = st.session_state.get("workspace_id")
    st.session_state["workspace_id"] = col.selectbox(
        "Workspace", list(labels), index=list(labels).index(current), format_func=labels.get,
        key="_workspace_select", label_visibility="collapsed",
        help="Workspace actif : contexte de HAKIM et objets affichés (équipes).")
    if prev and prev != st.session_state["workspace_id"]:
        st.session_state["workspace_changed"] = (labels.get(prev, prev).strip(), labels[st.session_state["workspace_id"]].strip())
    _new_project(col2)
