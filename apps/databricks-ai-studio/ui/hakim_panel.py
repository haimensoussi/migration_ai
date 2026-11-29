"""V1 L3 FB01 — Panneau HAKIM sur chaque écran : la question part vers HakimAI avec le contexte de la page."""
from __future__ import annotations

import streamlit as st

HAKIM_PAGES = {"HakimAI", "HakimAI Voix"}


def render(page_title: str) -> None:
    if page_title in HAKIM_PAGES:
        return
    with st.sidebar:
        st.markdown("**HakimAI**")
        with st.form("hakim_panel", clear_on_submit=True, border=False):
            q = st.text_area("Question à HakimAI", placeholder=f"Une question sur « {page_title} » ?", height=80,
                             label_visibility="collapsed", max_chars=2000)
            if st.form_submit_button("Demander à HakimAI", use_container_width=True) and q.strip():
                st.session_state["hakim_prefill"] = q.strip()
                st.session_state["hakim_from_page"] = {"page": page_title,
                                                       "workspace": st.session_state.get("workspace_id")}
                st.switch_page("views/hakim.py")
