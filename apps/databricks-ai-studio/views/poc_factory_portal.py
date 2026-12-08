"""POC UX — Factory Portal : cockpit global, Workspaces, ressources partagées, activités, création et supervision.

Données : modèles existants (portal_model.factory_home, journal). Création/supervision : views/factory_portal.py réutilisé tel quel.
"""
import streamlit as st

from backend.factory import cockpits as CK
from backend.factory import portal_model as PM
from ui import denf_components as C
from ui import denf_pages as P
from ui import denf_shell as S
from ui import state
from ui import workspace_header as WH

try:
    svc, reg = state.factory_service(), state.org_registry()
    model = PM.factory_home(svc, lambda ref: reg.known(ref))
    user = state.current_user().email
except Exception as e:  # noqa: BLE001 - affichage
    st.error(f"Workspace Factory indisponible : {e}")
    st.stop()

ctx = S.Context("Factory Portal", suggestions=["Créer un Workspace", "Quels Workspaces ne sont pas conformes ?",
                                               "Résumer l'activité récente"])
main = S.begin([("Factory Portal", None)], ctx, user)
with main:
    tab_ov, tab_ops = st.tabs(["Vue d'ensemble", "Créer et superviser"])
    with tab_ov:
        # Titre + boutons action
        st.markdown(
            C.page_title("Factory Portal",
                         "Concevez, d\u00e9ployez et pilotez vos Workspaces, \u00e9quipes d'agents et jumeaux num\u00e9riques"),
            unsafe_allow_html=True)
        S.action_links(P.ACTIONS)
        # KPI + Enterprise Cockpit
        try:   # arbitrage 5 : indicateurs reels de cockpits.enterprise_cockpit uniquement
            totals = CK.enterprise_cockpit(svc, reg).get("totaux")
        except Exception:  # noqa: BLE001 - repli : synthese calculee sur les cartes du registre
            totals = None
        st.markdown(P.factory_cockpit(model, totals), unsafe_allow_html=True)
        # Workspaces
        st.markdown(C.section("Workspaces de l'entreprise") + P.factory_workspaces(model["cartes"]),
                    unsafe_allow_html=True)
        for col, w in zip(st.columns(max(len(model["cartes"]), 1)), model["cartes"]):
            if w.get("statut") != "archive" and col.button(f"Ouvrir {w['nom']}", key=f"dn_open_{w['workspace_id']}"):
                st.session_state[WH.KEY] = w["workspace_id"]
                st.switch_page("views/poc_workspace_finance.py")
        counts = []
        try:
            counts.append(("Agents", len(state.agents()), "smart_toy"))
        except Exception:  # noqa: BLE001 - registre indisponible : compteur omis, pas de valeur inventée
            pass
        try:
            counts.append(("Tools", len(state.cached_tools()), "handyman"))
        except Exception:  # noqa: BLE001
            pass
        counts.append(("Workspaces", len(model["cartes"]), "space_dashboard"))
        names = {w["workspace_id"]: w["nom"] for w in svc.workspaces()}
        events = [{"date": j[0], "action": f"{names.get(j[1], j[1])} · {j[2]}", "detail": j[3]}
                  for j in reversed(svc.engine.store.journal)][:8]
        pages = {"Agents": "views/agent_catalog.py", "Tools": "views/tool_catalog.py"}
        S.resource_links("Ressources partag\u00e9es", [(lab, val, f":material/{ic}:", pages.get(lab)) for lab, val, ic in counts])
        st.markdown(C.section("Activit\u00e9s") + C.activity_list(events), unsafe_allow_html=True)
    with tab_ops:
        S.run_legacy("views/factory_portal.py")
