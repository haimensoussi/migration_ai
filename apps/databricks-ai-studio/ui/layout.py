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


def workspaces() -> list[tuple[str, str]]:
    """V1 L1 T1.6 : Workspaces affichés (lecture seule, aucun filtrage en L1) : Enterprise puis domaines actifs."""
    cached = st.session_state.get("_workspaces")
    if cached:
        return cached
    out = [("enterprise", "Enterprise")]
    try:
        s = state.settings()
        rows = state.app_providers().data.query(
            f"SELECT domain_id, name FROM {s.full_name('domains')} WHERE coalesce(status, 'actif') <> 'archive' "
            "ORDER BY name", row_limit=50).get("rows") or []
        out += [(str(r["domain_id"]), str(r["name"])) for r in rows if r.get("domain_id")]
    except Exception:  # noqa: BLE001 - affichage uniquement : l'en-tête ne bloque jamais la page
        pass
    st.session_state["_workspaces"] = out
    return out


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
    _, col = st.columns([4, 1])
    st.session_state["workspace_id"] = col.selectbox(
        "Workspace", list(labels), index=list(labels).index(current), format_func=labels.get,
        key="_workspace_select", label_visibility="collapsed",
        help="Workspace affiché (le filtrage des objets par Workspace arrive avec le lot L2).")
