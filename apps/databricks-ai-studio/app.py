"""Databricks AI Studio - point d'entrée Streamlit (Databricks Apps)."""
import streamlit as st

st.set_page_config(page_title="Discovery — SNCF Réseau", page_icon=":material/smart_toy:", layout="wide")

from ui.theme import apply_theme  # noqa: E402

from ui.layout import render_header  # noqa: E402
from ui.navigation import build_pages, nav_position  # noqa: E402

apply_theme()

# V1 L1 : 6 espaces (Accueil · Transformer · Construire · Piloter · Jumeaux · Gouverner) ; pages inchangées.
pages = build_pages(lambda f, title, icon, default: st.Page(f, title=title, icon=icon, default=default))
position = nav_position(st.__version__)
pg = st.navigation(pages, position=position) if position == "top" else st.navigation(pages)
render_header()
pg.run()
