"""V1.1 L15 — Business Portal d'un Workspace : objectifs, KPI, alertes (S54) et agents (S55)."""
import pandas as pd
import streamlit as st

from backend.factory import portal_model as PM
from backend.factory import portal_ops as PO
from ui import state
from ui import workspace_header as WH

st.title("Business Portal")
try:
    svc, reg = state.factory_service(), state.org_registry()
    workspaces = svc.workspaces()
except Exception as e:  # noqa: BLE001 - affichage
    st.error(f"Workspace Factory indisponible : {e}")
    st.stop()

wid = WH.switcher(workspaces)
if not wid:
    st.info("Aucun Workspace pour l'instant : créez-en un depuis le Factory Portal ou avec HakimAI.")
    st.stop()

m = svc.engine.get(wid)
org = reg.orgs.get(m.org_ref) if m.org_ref else None
model = PO.business_portal(svc, wid, org)
WH.header(PM.workspace_home(svc, wid, None)["bandeau"])

st.subheader("Objectifs")
for o in model["objectifs"] or ["Aucun objectif défini."]:
    st.markdown(f"- {o}")

st.subheader("Alertes")
show = {"erreur": st.error, "attention": st.warning, "info": st.info}
if not model["alertes"]:
    st.caption("Aucune alerte.")
for a in model["alertes"]:
    show[a["niveau"]](a["message"])

st.subheader("KPI du Workspace")
if model["kpis"]:
    st.caption("KPI candidats déduits de la structure des sources, à valider par le métier (valeurs calculées en I5c).")
    st.dataframe(pd.DataFrame([{"KPI": k["kpi"], "Agents": ", ".join(k["agents"])} for k in model["kpis"]]),
                 hide_index=True, use_container_width=True)
else:
    st.caption("Aucun KPI : organisation non générée.")

st.subheader("Agents du Workspace")
if not model["agents"]:
    st.caption("Aucun agent : organisation non générée.")
for a in model["agents"]:
    with st.container(border=True):
        st.markdown(f"**{a['nom']}** · {a['role']}")
        st.caption(f"{a['mission']} · {a['statut']}")
if model["agents"]:
    try:
        st.page_link("views/team_builder.py", label="Construire les agents dans Team Builder")
    except Exception:  # noqa: BLE001 - page exécutée seule (tests)
        pass
