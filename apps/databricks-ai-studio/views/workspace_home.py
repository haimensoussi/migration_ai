"""V1.1 L13 — Accueil d'un Workspace : bandeau, 4 dimensions, organigramme, travaux récents (S47-S50, S57-S59)."""
import pandas as pd
import streamlit as st

from backend import org_chart as OC
from backend.factory import portal_model as PM
from ui import state
from ui import workspace_header as WH

try:
    svc, reg = state.factory_service(), state.org_registry()
    workspaces = svc.workspaces()
except Exception as e:  # noqa: BLE001 - affichage
    st.error(f"Workspace Factory indisponible : {e}")
    st.stop()

wid = WH.switcher(workspaces)
if not wid:
    st.info("Aucun Workspace pour l'instant : demandez à HakimAI de créer un Workspace.")
    st.stop()

m = svc.engine.get(wid)
org = reg.orgs.get(m.org_ref) if m.org_ref else None
extra = st.multiselect("Couches de l'organigramme", ["agents", "outils"], default=["agents"])
layers = ("managers",) + (("agents",) if extra else ()) + (("outils",) if "outils" in extra else ())
model = PM.workspace_home(svc, wid, org, layers)

WH.header(model["bandeau"])
for col, name in zip(st.columns(4), PM.DIMENSIONS):
    d = model["dimensions"][name]
    with col.container(border=True):
        st.metric(name, d["valeur"], help=d["libelle"])
        st.caption(d["detail"])

st.subheader("Organigramme des agents")
if model["organigramme"]:
    st.caption(f"Manager métier principal : {model['principal']} · organisation conçue par AG10, à valider")
    st.markdown(f'<div style="overflow:auto">{model["organigramme"]}</div>', unsafe_allow_html=True)
    nodes = OC.tree(org, layers)["noeuds"]
    keys = [k for k, n in nodes.items() if n["type"] != "outil"]
    key = st.selectbox("Détail", keys, format_func=lambda k: nodes[k]["nom"])
    d = OC.detail(org, key)
    with st.container(border=True):
        st.markdown(f"**{d['nom']}** · {d['role']}")
        st.write(d["mission"])
        st.caption("Skills : " + (", ".join(d["skills"]) or "—") + " · Outils : " + (", ".join(d["outils"]) or "—"))
else:
    st.info("Organisation non générée pour ce Workspace : l'EIA Architect (AG10) la conçoit à partir des données.")

st.subheader("Travaux récents")
if model["travaux"]:
    st.dataframe(pd.DataFrame(model["travaux"]), hide_index=True, use_container_width=True)
else:
    st.caption("Aucune activité.")
