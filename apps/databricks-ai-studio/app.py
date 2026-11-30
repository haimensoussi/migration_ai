"""Databricks AI Studio - point d'entrée Streamlit (Databricks Apps)."""
import streamlit as st

st.set_page_config(page_title="Discovery — SNCF Réseau", page_icon=":material/smart_toy:", layout="wide")

from ui.theme import apply_theme  # noqa: E402

from ui.layout import render_header  # noqa: E402
from ui import hakim_panel  # noqa: E402
from ui import state  # noqa: E402
from ui.navigation import build_pages, nav_position  # noqa: E402

apply_theme()

# V1 L1 : 6 espaces (Accueil · Transformer · Construire · Piloter · Jumeaux · Gouverner) ; pages inchangées.
try:
    profile = state.user_profile()          # V1 L2 FB22 : pages techniques masquées au profil métier
except Exception:  # noqa: BLE001
    profile = "technique"
pages = build_pages(lambda f, title, icon, default: st.Page(f, title=title, icon=icon, default=default), profile)
position = nav_position(st.__version__)
pg = st.navigation(pages, position=position) if position == "top" else st.navigation(pages)
st.session_state["_page_title"] = pg.title   # V1 L4 : écran d'origine des décisions
render_header()
hakim_panel.render(pg.title)   # V1 L3 FB01 : panneau HakimAI contextuel (hors pages HakimAI)
pg.run()
