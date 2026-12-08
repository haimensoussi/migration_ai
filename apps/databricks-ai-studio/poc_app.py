"""POC UX DISCOVERY — point d'entrée local séparé (app.py inchangé) : `streamlit run poc_app.py`.

Streamlit 1.38 conservé. Deux pages POC + les pages existantes, accessibles pour que les liens du rail restent valides.
Aucun commit, aucun déploiement : à valider avant généralisation.
"""
import streamlit as st

st.set_page_config(page_title="Discovery — POC UX", page_icon=":material/smart_toy:", layout="wide")

from ui.theme import apply_theme  # noqa: E402
from ui.denf_theme import apply_denf_theme  # noqa: E402
from ui import denf_shell as S  # noqa: E402
from ui import state  # noqa: E402
from ui.navigation import build_pages  # noqa: E402

apply_theme()
apply_denf_theme()
try:
    profile = state.user_profile()
except Exception:  # noqa: BLE001
    profile = "technique"
pages = build_pages(lambda f, title, icon, default: st.Page(f, title=title, icon=icon, default=False), profile)
poc = [st.Page("views/poc_factory_portal.py", title="Factory Portal (POC)", icon=":material/precision_manufacturing:", default=True),
       st.Page("views/poc_workspace_finance.py", title="Accueil Workspace (POC)", icon=":material/space_dashboard:")]
pg = st.navigation({"POC UX": poc, **pages})
S.rail()
pg.run()
