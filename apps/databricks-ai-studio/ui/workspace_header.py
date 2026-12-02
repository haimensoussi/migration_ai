"""V1.1 S48-S49 — Bandeau contextuel et sélecteur de Workspace (Workspaces de la Factory).

Le Workspace actif est gardé dans st.session_state[KEY] : changer de Workspace ne recharge pas la session.
"""
from __future__ import annotations

import streamlit as st

from ui.components import esc

KEY = "wf_workspace"
STATUS = {"actif": ("Actif", "#76B900", "#1F2A10"), "archive": ("Archivé", "#EEEEEE", "#333333")}


def switcher(workspaces: list[dict]) -> str | None:
    """Sélecteur en en-tête ; renvoie l'identifiant du Workspace actif (None si aucun)."""
    if not workspaces:
        return None
    ids = [w["workspace_id"] for w in workspaces]
    names = {w["workspace_id"]: w["nom"] for w in workspaces}
    if st.session_state.get(KEY) not in ids:
        st.session_state[KEY] = ids[0]
    return st.selectbox("Workspace", ids, key=KEY, format_func=lambda i: names[i])


def header(bandeau: dict) -> None:
    last = bandeau.get("derniere_activite")
    act = f"{esc(last['action'])} · {esc(str(last['date'])[:16])}" if last else "aucune"
    text, bg, fg = STATUS.get(bandeau["statut"], (bandeau["statut"], "#EEEEEE", "#333333"))
    st.markdown(f'<div class="ais-card"><b>{esc(bandeau["nom"])}</b> · {esc(bandeau["domaine"])} · '
                f'révision {esc(bandeau["revision"])} · '
                f'<span style="background:{bg};color:{fg};padding:2px 8px;border-radius:10px">{esc(text)}</span> '
                f'<span class="ais-muted">Dernière activité : {act}</span></div>', unsafe_allow_html=True)
    try:
        st.page_link("views/factory_portal.py", label="Factory Portal", icon=":material/precision_manufacturing:")
    except Exception:  # noqa: BLE001 - page exécutée seule (tests) : pas de lien
        pass
