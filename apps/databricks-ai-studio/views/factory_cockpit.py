"""V1.1 L18 — Cockpits : Business Cockpit d'un Workspace (S63) et Enterprise Cockpit transverse (S65, socle)."""
import pandas as pd
import streamlit as st

from backend.factory import cockpits as CK
from ui import state
from ui import workspace_header as WH
from ui.components import kpi

st.title("Cockpits")
try:
    svc, reg = state.factory_service(), state.org_registry()
    workspaces = svc.workspaces()
except Exception as e:  # noqa: BLE001 - affichage
    st.error(f"Workspace Factory indisponible : {e}")
    st.stop()


def fmt(v) -> str:
    if v is None:
        return "—"
    return f"{v:,.0f}".replace(",", " ") if abs(v) >= 100 or float(v).is_integer() else f"{v:,.2f}"


t_bus, t_ent = st.tabs(["Business Cockpit", "Enterprise Cockpit"])

with t_bus:
    wid = WH.switcher(workspaces)
    if not wid:
        st.info("Aucun Workspace pour l'instant : créez-en un depuis le Factory Portal.")
    else:
        m = svc.engine.get(wid)
        org = reg.find(m.org_ref)
        st.caption(f"KPI candidats de l'organisation liée, calculés avec vos droits (aucune copie de données). "
                   f"{CK.NO_THRESHOLD}.")
        key = f"wf_cockpit_{wid}"
        if st.button("Calculer les KPI", type="primary"):
            try:
                client = state.sql_result_cache(state.current_user().email, state.user_providers().data)
                with st.spinner("Calcul des KPI…"):
                    st.session_state[key] = CK.business_cockpit(m, org, client)
            except Exception as e:  # noqa: BLE001
                st.error(str(e))
        res = st.session_state.get(key) or (CK.business_cockpit(m, org, None) if not org else None)
        if res is None:
            st.caption("Cliquez sur « Calculer les KPI » pour lire les valeurs.")
        elif res["info"]:
            st.info(res["info"])
        else:
            if res["non_calcules"]:
                st.caption(f"{len(res['kpis'])} KPI affichés, {res['non_calcules']} autres non calculés (limite {CK.MAX_KPIS}).")
            cols = st.columns(2)
            for i, c in enumerate(res["kpis"]):
                with cols[i % 2].container(border=True):
                    var = c.get("variation_mensuelle_pct")
                    st.metric(c["libelle"], fmt(c.get("valeur")), delta=None if var is None else f"{var} % vs M-1",
                              delta_color="off")
                    st.caption(f"Période {c.get('periode', '—')} · tendance {c.get('tendance', '—')} · "
                               f"{c['table']} · {c['statut']}")
                    if c.get("serie"):
                        st.line_chart(pd.DataFrame(c["serie"]).set_index("periode"), height=140)
                    p = c.get("prevision") or {}
                    if p.get("methode"):
                        st.caption(f"Prévision ({p['methode']}) : {'fiable' if p.get('fiable') else 'indicative'}"
                                   + (f" — {p['note']}" if p.get("note") else ""))
                    for err in c.get("erreurs") or []:
                        st.warning(err)

with t_ent:
    ent = CK.enterprise_cockpit(svc, reg)
    for col, (label, value) in zip(st.columns(len(ent["totaux"])), ent["totaux"]):
        kpi(col, label, value)
    if ent["workspaces"]:
        st.dataframe(pd.DataFrame(ent["workspaces"]), hide_index=True, use_container_width=True)
    else:
        st.caption("Aucun Workspace.")
    if ent.get("monitoring"):                                # S77
        st.subheader("Monitoring des workflows")
        st.caption("Jetons, coût estimé et durée moyenne par type de workflow. Taux de reprise = workflows ayant déclenché un rollback.")
        st.dataframe(pd.DataFrame(ent["monitoring"]), hide_index=True, use_container_width=True)
    else:
        st.caption("Monitoring : aucun workflow exécuté depuis le dernier démarrage de l'App.")
    st.info(ent["growth_strategy"])
