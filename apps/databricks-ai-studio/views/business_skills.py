"""V1 L5 (FB05) — Écran Business Skills : savoir-faire métier réutilisable, outils masqués en vue métier."""
import streamlit as st

from ui import transformation_center_ui as TCU

st.title("Business Skills")
st.caption("Compétences métier de l'Enterprise Intelligence Framework. Les Skills listées sont des propositions à "
           "valider ; Find Skills propose de réutiliser, adapter ou créer, puis la décision passe par la porte VR04 "
           "du Transformation Center.")
TCU.skills_section("page")
