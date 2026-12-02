"""V1.1 L03 — Accueil DISCOVERY Factory : indicateurs, cartes des Workspaces, 13 services (S08, S09)."""
import streamlit as st

from backend.factory import portal_model as PM
from ui import state
from ui.components import esc, hero, kpi

hero("DISCOVERY Factory", "Créez, pilotez et faites évoluer les Workspaces intelligents")

try:
    svc, reg = state.factory_service(), state.org_registry()
    model = PM.factory_home(svc, lambda ref: ref in reg.orgs)
except Exception as e:  # noqa: BLE001 - affichage
    st.error(f"Workspace Factory indisponible : {e}")
    st.stop()

for col, (label, value) in zip(st.columns(len(model["kpis"])), model["kpis"]):
    kpi(col, label, value)

st.subheader("Workspaces")
if not model["cartes"]:
    st.info("Aucun Workspace pour l'instant : demandez à HakimAI de créer un Workspace.")
else:
    cols = st.columns(2)
    for i, c in enumerate(model["cartes"]):
        with cols[i % 2].container(border=True):
            st.markdown(f"#### {esc(c['nom'])}")
            st.caption(f"{c['domaine']} · {'Actif' if c['statut'] == 'actif' else 'Archivé'} · révision {c['revision']}")
            st.write(f"Conformité : {c['conformite']} · Capacités : {len(c['capacites'])} · "
                     f"Organisation : {'générée' if c['organisation'] else 'non générée'}")

st.subheader("Services de la Factory")
cols = st.columns(3)
for i, (label, page, desc) in enumerate(model["services"]):
    with cols[i % 3]:
        try:
            st.page_link(page, label=label)
        except Exception:  # noqa: BLE001 - page exécutée seule (tests) : libellé sans lien
            st.markdown(f"**{esc(label)}**")
        st.caption(desc)
